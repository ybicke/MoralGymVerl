"""SFT of the student on the teacher's answers (SFT baseline, SDPO teacher study).

Entry point around the SDPO fork's SFT trainer (verl/trainer/fsdp_sft_trainer.py),
which it reuses for model build, FSDP, the loss and the training loop. Run with
torchrun inside the training container:

    torchrun --standalone --nproc_per_node=1 sft_train.py \
        --config-path <MoralGymVerl>/configs/training --config-name <run> \
        'hydra.searchpath=[file://<SDPO>/verl/trainer/config]' \
        data.train_files=<dir>/sft_train.parquet data.val_files=<dir>/sft_val.parquet \
        trainer.default_local_dir=<ckpt root>/<run>

Three changes to the stock trainer, none in the fork itself:

1. Dataset (TeacherAnswerDataset). The stock SFTDataset re-tokenises the answer
   text and its loss mask is shifted by one: it trains the last prompt token as
   a target and never the final end-of-turn token, so the student would not
   learn to stop. Here the targets are exactly the sampled teacher tokens
   (response_ids from gen_teacher_answers.py) plus end-of-turn when the answer
   finished, and the prompt is fully masked. The student prompt is built as
   SDPO's RLHFDataset builds it (one user message, chat template with
   add_generation_prompt, and data.apply_chat_template_kwargs, which sets
   enable_thinking: false for Qwen3-8B).
2. Learning rate. The stock trainer offers only cosine and WSD, both decaying.
   The SDPO runs use lr_warmup_steps then a constant rate; the same schedule is
   built here from optim.lr_warmup_steps.
3. Checkpoints. The stock trainer saves FSDP shards only. Each save here also
   writes global_step_N/actor/lora_adapter/ in PEFT format, the layout the eval
   harness resolves for "<run>/global_step_N" (eval_teacher_signal.sh), as the
   SDPO runs do.
"""

from __future__ import annotations

import os
import sys
import types

import hydra
import pandas as pd
import torch
from torch.utils.data import Dataset

# The stock trainer imports MultiTurnSFTDataset, which imports the vision
# helpers and through them qwen_vl_utils, absent from the training container
# (smoke 29211253 failed there). This run is text-only and never builds that
# dataset, so a stub that fails on use stands in for the package.
try:
    import qwen_vl_utils  # noqa: F401
except ImportError:
    def _no_vision(*_a, **_k):
        raise RuntimeError("qwen_vl_utils is not installed; the SFT baseline is text-only")
    _stub = types.ModuleType("qwen_vl_utils")
    _stub.fetch_image = _stub.fetch_video = _no_vision
    sys.modules["qwen_vl_utils"] = _stub


def _olmo3_rotary_in_activation_dtype() -> None:
    """Olmo-3's rotary embedding returns cos/sin in float32 (Qwen3's returns
    them in the activations' dtype). FSDP2 casts them to bfloat16 as forward
    inputs of each decoder layer, but not when gradient checkpointing
    recomputes the layer in the backward pass, so the recomputed tensors differ
    in dtype and the backward fails (smoke 29962436: CheckpointError at the first
    step). Returning them in the activations' dtype, bfloat16 under FSDP2's
    mixed precision, gives the forward pass the same values it used before and
    the recomputation the same dtype."""
    try:
        from transformers.models.olmo3 import modeling_olmo3
    except ImportError:
        return
    rotary = modeling_olmo3.Olmo3RotaryEmbedding
    if getattr(rotary, "_moralgym_activation_dtype", False):
        return
    forward = rotary.forward

    def forward_in_activation_dtype(self, x, position_ids, *args, **kwargs):
        cos, sin = forward(self, x, position_ids, *args, **kwargs)
        return cos.to(x.dtype), sin.to(x.dtype)

    rotary.forward = forward_in_activation_dtype
    rotary._moralgym_activation_dtype = True


_olmo3_rotary_in_activation_dtype()

from verl.trainer import fsdp_sft_trainer as base  # noqa: E402
from verl.utils.model import compute_position_id_with_mask  # noqa: E402


class TeacherAnswerDataset(Dataset):
    """Rows of gen_teacher_answers.py: prompt (student user content),
    response_ids (sampled teacher tokens), finished (answer ended by itself)."""

    def __init__(self, parquet_files, tokenizer, config, max_samples: int = -1):
        files = [parquet_files] if isinstance(parquet_files, str) else list(parquet_files)
        df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
        if max_samples and max_samples > 0:
            df = df.iloc[:max_samples]
        self.max_length = int(config.max_length)
        self.pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
        # As RLHFDataset builds the student prompt: data.apply_chat_template_kwargs
        # (enable_thinking: false for Qwen3-8B), the same kwargs as the teacher answers.
        template_kwargs = dict(config.get("apply_chat_template_kwargs") or {})
        # Appended to a finished answer only if it lacks a stop token (the
        # sampled ids normally end with the one the teacher emitted): the token
        # the chat template puts after the final assistant message, <|im_end|>
        # for Qwen3, the eos token <|endoftext|> for Olmo-3.
        eot = _end_of_turn_id(tokenizer, template_kwargs)
        stop_ids = {eot, tokenizer.eos_token_id} | set(_generation_eos_ids(tokenizer))
        prompt_ids = {}
        for p in df["prompt"].unique():
            text = tokenizer.apply_chat_template([{"role": "user", "content": p}],
                                                 add_generation_prompt=True, tokenize=False,
                                                 **template_kwargs)
            prompt_ids[p] = tokenizer(text, add_special_tokens=False)["input_ids"]

        self.items = []
        too_long = 0
        for p, ids, finished in zip(df["prompt"], df["response_ids"], df["finished"]):
            resp = [int(t) for t in ids]
            if finished and (not resp or resp[-1] not in stop_ids):
                resp.append(eot)
            if len(prompt_ids[p]) + len(resp) > self.max_length:
                too_long += 1
            self.items.append((prompt_ids[p], resp))
        if too_long:
            raise ValueError(f"{too_long} of {len(self.items)} samples exceed data.max_length="
                             f"{self.max_length}; raise it")
        lens = [len(a) + len(b) for a, b in self.items]
        print(f"TeacherAnswerDataset: {len(self.items)} samples from {files}, "
              f"{int((~df['finished']).sum())} unfinished, length max {max(lens)} "
              f"mean {sum(lens) / len(lens):.0f} (padded to {self.max_length})", flush=True)

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        prompt, resp = self.items[i]
        n = len(prompt) + len(resp)
        input_ids = torch.full((self.max_length,), self.pad_id, dtype=torch.long)
        input_ids[:n] = torch.tensor(prompt + resp, dtype=torch.long)
        attention_mask = torch.zeros(self.max_length, dtype=torch.long)
        attention_mask[:n] = 1
        # The trainer takes loss_mask[:, 1:] against labels input_ids[:, 1:], so
        # loss_mask[t] = 1 trains token t as a target: the response tokens only.
        loss_mask = torch.zeros(self.max_length, dtype=torch.long)
        loss_mask[len(prompt):n] = 1
        return {"input_ids": input_ids, "attention_mask": attention_mask,
                "position_ids": compute_position_id_with_mask(attention_mask),
                "loss_mask": loss_mask}


def _end_of_turn_id(tokenizer, template_kwargs) -> int:
    marker = "Zq7Marker"
    text = tokenizer.apply_chat_template(
        [{"role": "user", "content": "hi"}, {"role": "assistant", "content": marker}],
        tokenize=False, **template_kwargs)
    tail = text[text.rindex(marker) + len(marker):]
    ids = tokenizer(tail, add_special_tokens=False)["input_ids"]
    if not ids or ids[0] not in tokenizer.all_special_ids:
        raise ValueError(f"no special token ends the assistant turn: {tail!r}")
    return ids[0]


def _generation_eos_ids(tokenizer):
    try:
        from transformers import GenerationConfig
        eos = GenerationConfig.from_pretrained(tokenizer.name_or_path).eos_token_id
    except Exception:
        return []
    return eos if isinstance(eos, list) else [eos]


class StudySFTTrainer(base.FSDPSFTTrainer):

    def _build_dataloader(self, train_dataset, val_dataset):
        """The stock loaders without pin_memory. In the training container the
        StatefulDataLoader's pin-memory thread dies at the first batch
        ("_pin_memory_loop() takes 4 positional arguments but 5 were given",
        smoke 29215396): torchdata and torch disagree on its signature. Same
        samplers otherwise (shuffled DistributedSampler, seed 0; drop_last)."""
        from torch.utils.data import DistributedSampler
        from torchdata.stateful_dataloader import StatefulDataLoader

        self.train_dataset, self.val_dataset = train_dataset, val_dataset
        rank, world = self.device_mesh.get_rank(), self.device_mesh.size()
        self.train_sampler = DistributedSampler(train_dataset, shuffle=True, num_replicas=world,
                                                rank=rank, drop_last=True)
        self.train_dataloader = StatefulDataLoader(
            dataset=train_dataset, batch_size=self.config.data.train_batch_size,
            sampler=self.train_sampler, num_workers=8, pin_memory=False, drop_last=True)
        self.val_sampler = DistributedSampler(val_dataset, shuffle=False, num_replicas=world,
                                              rank=rank, drop_last=True)
        self.val_dataloader = StatefulDataLoader(
            dataset=val_dataset, batch_size=self.config.data.micro_batch_size_per_gpu,
            sampler=self.val_sampler, num_workers=8, pin_memory=False, drop_last=True)

    def _build_model_optimizer(self):
        super()._build_model_optimizer()
        if self.config.model.strategy != "fsdp2":
            raise ValueError("the adapter export below reads FSDP2 parameter names; "
                             "set model.strategy: fsdp2")
        # Linear warmup over lr_warmup_steps, then constant (as the SDPO runs).
        warmup = int(self.config.optim.lr_warmup_steps)
        self.lr_scheduler = torch.optim.lr_scheduler.LambdaLR(
            self.optimizer, lambda step: min(1.0, (step + 1) / warmup) if warmup > 0 else 1.0)

    def save_checkpoint(self, step):
        super().save_checkpoint(step)
        path = os.path.join(self.config.trainer.default_local_dir, f"global_step_{step}",
                            "actor", "lora_adapter")
        # full_tensor() gathers each LoRA shard; collective, so every rank calls it.
        lora = {name: (p.full_tensor() if hasattr(p, "full_tensor") else p).detach().cpu()
                for name, p in self.model.named_parameters() if "lora_" in name}
        if self.device_mesh.get_rank() == 0:
            os.makedirs(path, exist_ok=True)
            # PeftModel.save_pretrained filters lora_ keys and drops the adapter
            # name, writing adapter_model.safetensors + adapter_config.json.
            self.model.save_pretrained(path, state_dict=lora)
            print(f"Saved LoRA adapter ({len(lora)} tensors) to {path}", flush=True)
        torch.distributed.barrier()


def run(config):
    from torch.distributed.device_mesh import init_device_mesh

    from verl.utils import hf_tokenizer
    from verl.utils.distributed import destroy_global_process_group, initialize_global_process_group
    from verl.utils.fs import copy_to_local

    device_name = base.get_device_name()
    _, _, world_size = initialize_global_process_group()
    device_mesh = init_device_mesh(device_type=device_name, mesh_shape=(world_size,),
                                   mesh_dim_names=("fsdp",))
    sp = config.ulysses_sequence_parallel_size
    ulysses_mesh = init_device_mesh(device_type=device_name, mesh_shape=(world_size // sp, sp),
                                    mesh_dim_names=("dp", "sp"))
    tokenizer = hf_tokenizer(copy_to_local(src=config.model.partial_pretrain, verbose=True),
                             trust_remote_code=config.model.trust_remote_code)
    train = TeacherAnswerDataset(config.data.train_files, tokenizer, config.data,
                                 config.data.get("train_max_samples", -1))
    val = TeacherAnswerDataset(config.data.val_files, tokenizer, config.data,
                               config.data.get("val_max_samples", -1))
    trainer = StudySFTTrainer(config=config, device_mesh=device_mesh,
                              ulysses_device_mesh=ulysses_mesh, tokenizer=tokenizer,
                              train_dataset=train, val_dataset=val)
    trainer.fit()
    destroy_global_process_group()


@hydra.main(config_path=None, config_name=None, version_base=None)
def main(config):
    base.auto_set_device(config)
    run(config)


if __name__ == "__main__":
    main()
