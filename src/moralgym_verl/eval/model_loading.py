"""Checkpoint loading for evaluation: base models, LoRA adapters, full checkpoints."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import torch
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

logger = logging.getLogger(__name__)


def load_model_for_eval(
    checkpoint: Optional[str],
    base_model: Optional[str] = None,
):
    """Load a trained model for evaluation.

    Dispatch (on checkpoint contents, not argument shape):
    - checkpoint=None: base model only (no adapter)
    - checkpoint dir containing adapter_config.json: LoRA adapter kept
      separate on top of base_model (PEFT). Merging into bf16 weights
      perturbs the trained policy, so it is never merged here.
    - any other checkpoint: full-model HF checkpoint (base_model unused)
    """
    if checkpoint is None:
        model = AutoModelForCausalLM.from_pretrained(
            base_model, torch_dtype=torch.bfloat16, device_map="auto",
        )
        tokenizer = AutoTokenizer.from_pretrained(base_model)
    elif (Path(checkpoint) / "adapter_config.json").exists():
        model = AutoModelForCausalLM.from_pretrained(
            base_model, torch_dtype=torch.bfloat16, device_map="auto",
        )
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, checkpoint)
        tokenizer = AutoTokenizer.from_pretrained(base_model)
    else:
        model = AutoModelForCausalLM.from_pretrained(
            checkpoint, torch_dtype=torch.bfloat16, device_map="auto",
        )
        tokenizer = AutoTokenizer.from_pretrained(checkpoint)

    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model.eval()
    return model, tokenizer


def text_config_of(hf_config):
    """The language-model config: `text_config` where the checkpoint's
    config nests it (Qwen3.5 is published as a vision-language model),
    the config itself otherwise."""
    return getattr(hf_config, "text_config", None) or hf_config


def load_vllm_for_eval(checkpoint: Optional[str], base_model: str,
                       max_model_len: int, seed: int):
    """vLLM engine for batched evaluation, dispatching like
    load_model_for_eval. A LoRA adapter is served through vLLM's LoRA
    support rather than merged. Returns (llm, tokenizer, lora_request)."""
    from vllm import LLM, EngineArgs
    from vllm.lora.request import LoRARequest

    lora_request, lora_rank = None, None
    model_path = base_model
    if checkpoint is not None:
        if (Path(checkpoint) / "adapter_config.json").exists():
            with open(Path(checkpoint) / "adapter_config.json") as f:
                lora_rank = json.load(f)["r"]
            lora_request = LoRARequest("adapter", 1, str(checkpoint))
        else:
            model_path = checkpoint
    # Never ask for more context than the model has (Gemma-2: 8192).
    hf_config = AutoConfig.from_pretrained(model_path)
    native_len = text_config_of(hf_config).max_position_embeddings
    # A model with a vision tower (Qwen3.5) is served text-only: our prompts
    # carry no images, and the encoder would only take GPU memory.
    # The older image's vLLM has no language_model_only (Gemma-3 evals, jobs
    # 29706508/09); there, zero images per prompt does the same.
    text_only = {}
    if getattr(hf_config, "vision_config", None) is not None:
        text_only = ({"language_model_only": True}
                     if "language_model_only" in EngineArgs.__dataclass_fields__
                     else {"limit_mm_per_prompt": {"image": 0}})
    llm = LLM(
        model=model_path, dtype="bfloat16", seed=seed,
        max_model_len=min(max_model_len, native_len),
        gpu_memory_utilization=0.85,
        enable_lora=lora_request is not None,
        **({"max_lora_rank": lora_rank} if lora_rank else {}),
        **text_only,
    )
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    return llm, tokenizer, lora_request
