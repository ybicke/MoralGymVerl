"""SFT of the student on the teacher's answers: the SDPO fork's SFT trainer
(verl/trainer/fsdp_sft_trainer.py), run with torchrun by sft_job.sh, with:

1. TeacherAnswerDataset: the targets are the sampled teacher tokens with their
   stop token, the prompt masked. (The stock dataset re-tokenizes the text and
   its mask is off by one, so the student would never learn to stop.)
2. Warmup then a constant learning rate, as the SDPO runs (stock: cosine/WSD).
3. A PEFT lora_adapter per checkpoint, the layout the eval harness loads.
"""

from __future__ import annotations

import os
import sys
import types

import hydra
import pandas as pd
import torch
from torch.utils.data import Dataset

# The stock trainer imports qwen_vl_utils (vision), absent from the container
# (smoke 29211253); this text-only run gets a stub that fails on use.
try:
    import qwen_vl_utils  # noqa: F401
except ImportError:
    def _no_vision(*_a, **_k):
        raise RuntimeError("qwen_vl_utils is not installed; the SFT baseline is text-only")
    _stub = types.ModuleType("qwen_vl_utils")
    _stub.fetch_image = _stub.fetch_video = _no_vision
    sys.modules["qwen_vl_utils"] = _stub


def _olmo3_rotary_in_activation_dtype() -> None:
    """Olmo-3's rotary tables are float32; FSDP2 casts them to bfloat16 in the
    forward pass but not in the checkpoint recompute, so the backward fails
    (smoke 29962436). Returning them in the activations' dtype, as Qwen3 does,
    keeps the forward values and makes both passes match."""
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
    """Rows of gen_teacher_answers.py: student prompt, sampled teacher tokens."""

    def __init__(self, parquet_files, tokenizer, config, max_samples: int = -1):
        files = [parquet_files] if isinstance(parquet_files, str) else list(parquet_files)
        df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
        if max_samples and max_samples > 0:
            df = df.iloc[:max_samples]
        self.max_length = int(config.max_length)
        self.pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
        # Student prompt as SDPO's RLHFDataset builds it.
        template_kwargs = dict(config.get("apply_chat_template_kwargs") or {})
        # Added only to a finished answer without a stop token (the sampled ids
        # normally end with one): <|im_end|> for Qwen3, <|endoftext|> for Olmo-3.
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
        # loss_mask[t] = 1 makes token t a target (the trainer shifts by one).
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
    # Gemma-3's <end_of_turn> is an added special token, not in all_special_ids.
    special = set(tokenizer.all_special_ids) | {
        i for i, t in tokenizer.added_tokens_decoder.items() if t.special}
    if not ids or ids[0] not in special:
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
        """The stock loaders without pin_memory, whose thread crashes in the
        container (torch/torchdata mismatch, smoke 29215396)."""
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
        # The loss reads config.vocab_size; Gemma-3 keeps it in text_config.
        cfg = self.model.config
        if not hasattr(cfg, "vocab_size"):
            cfg.vocab_size = cfg.text_config.vocab_size
        if self.config.model.strategy != "fsdp2":
            raise ValueError("the adapter export below reads FSDP2 parameter names; "
                             "set model.strategy: fsdp2")
        warmup = int(self.config.optim.lr_warmup_steps)
        self.lr_scheduler = torch.optim.lr_scheduler.LambdaLR(
            self.optimizer, lambda step: min(1.0, (step + 1) / warmup) if warmup > 0 else 1.0)

    def _compute_loss_and_backward(self, batch, do_backward=True, n_micro_batches=1):
        """trainer.padding: full (stock, padded to max_length), trim (cut the micro-batch
        to its longest sample) or pack (no padding: samples concatenated, flash-attn varlen
        from position_ids). Padding is on the right and masked, so the loss is the same."""
        mode = self.config.trainer.get("padding", "full")
        if mode == "trim":
            n = int(batch["attention_mask"].sum(dim=1).max())
            for k in ("input_ids", "attention_mask", "position_ids", "loss_mask"):
                batch[k] = batch[k][:, :n]
        if mode != "pack":
            return super()._compute_loss_and_backward(batch, do_backward, n_micro_batches)

        dev = self.device_name
        ids, pos = batch["input_ids"].to(dev), batch["position_ids"].to(dev)
        keep = batch["attention_mask"].to(dev).bool()
        lm = batch.pop("loss_mask").to(dev)
        # target of position t is token t+1 of the same sample, trained where loss_mask[t+1]
        labels = torch.roll(ids, -1, dims=1)[keep]
        target = torch.cat([lm[:, 1:], torch.zeros_like(lm[:, :1])], dim=1)[keep].float()
        with torch.autocast(device_type=dev, dtype=torch.bfloat16):
            out = self.fsdp_model(input_ids=ids[keep][None], attention_mask=None,
                                  position_ids=pos[keep][None], use_cache=False)
            loss = torch.nn.functional.cross_entropy(out.logits.squeeze(0), labels, reduction="none")
            loss = loss * target
        valid = target.sum()
        dp_size = 1
        if self.config.data.balance_dp_token:
            torch.distributed.all_reduce(valid)
            dp_size = torch.distributed.get_world_size()
        loss = loss.sum() / (valid + 1e-8) * dp_size / n_micro_batches
        if do_backward:
            loss.backward()
        return loss

    def save_checkpoint(self, step):
        super().save_checkpoint(step)
        path = os.path.join(self.config.trainer.default_local_dir, f"global_step_{step}",
                            "actor", "lora_adapter")
        # full_tensor() is collective: every rank gathers.
        lora = {name: (p.full_tensor() if hasattr(p, "full_tensor") else p).detach().cpu()
                for name, p in self.model.named_parameters() if "lora_" in name}
        if self.device_mesh.get_rank() == 0:
            os.makedirs(path, exist_ok=True)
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
