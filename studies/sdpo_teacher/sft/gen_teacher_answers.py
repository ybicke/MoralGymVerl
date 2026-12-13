"""Teacher answers for the SFT baseline of the SDPO teacher study.

The base model reads the TEACHER prompt (game prompt + principle text, as SDPO's
teacher sees it) and writes answers. Each answer is stored next to the PLAIN
prompt of the same sample, the student's input in SFT.

    python gen_teacher_answers.py --model <hf id or dir> --data-dir <dir> \
        --out-dir <dir> --steps 150 --prompts-per-step 16 --n 16 --seed 1

Runs inside the training container (vLLM, torch, torchdata). Reads the RL
parquets that moralgym_verl.training.dataset wrote (train.parquet,
val.parquet) and writes sft_train.parquet, sft_val.parquet and summary.json.

What is matched to the SDPO runs (studies/sdpo_teacher/README.md):
- Prompts. SDPO with data.seed=S draws its prompts through torchdata's
  RandomSampler with a torch.Generator seeded S (verl main_ppo
  create_rl_sampler). The same sampler gives the same order here, so the first
  steps x prompts_per_step indices are the prompts SDPO trains on.
- Teacher prompt. ground_truth["teacher_prompt"] as the only user message,
  chat template with add_generation_prompt=True and enable_thinking as in the
  SDPO config (--enable-thinking; false for Qwen3-8B), as
  ray_trainer._build_teacher_message does with the pass-through templates
  ("{feedback}", "{feedback_raw}"); capped at max_reprompt_len 2048.
- Sampling. n answers per prompt, temperature 1.0, top_p 1.0, at most 2048
  new tokens: the rollout settings of _base_sdpo_pd.yaml.

The answer is stored as the token ids vLLM sampled (response_ids), so the SFT
target is exactly the sampled tokens, not a re-tokenisation of the text.
finished=False marks an answer cut at the token limit; it is kept (no
filtering) and the SFT dataset adds no end-of-turn token to it.

Diagnostic only: vLLM also returns each sampled token's log-probability under
the teacher prompt (logprobs=0). The summary reports the teacher's mean
negative log-likelihood per token on its own answers, to compare with the
SFT loss at step 1 (the base model on the same answers with the plain
prompt). It plays no part in training.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter

import pandas as pd


def sdpo_prompt_order(n_rows: int, seed: int) -> list[int]:
    """Dataset indices in the order SDPO's dataloader reads them."""
    import torch
    from torchdata.stateful_dataloader.sampler import RandomSampler

    g = torch.Generator()
    g.manual_seed(seed)
    return list(iter(RandomSampler(data_source=range(n_rows), generator=g)))


def chat_ids(tokenizer, content: str, enable_thinking: bool = True) -> list[int]:
    """Token ids of one user message with the assistant header, as verl builds
    both the student prompt (RLHFDataset) and the teacher prompt. enable_thinking
    is data.apply_chat_template_kwargs.enable_thinking of the SDPO config (false
    for Qwen3-8B; ignored by Qwen3-4B-Instruct-2507's template)."""
    text = tokenizer.apply_chat_template(
        [{"role": "user", "content": content}],
        add_generation_prompt=True,
        tokenize=False,
        enable_thinking=enable_thinking,
    )
    return tokenizer(text, add_special_tokens=False)["input_ids"]


def action_of(answer: str, ground_truth: str) -> str | None:
    """'C', 'D' or None, by the training reward's parser."""
    from moralgym_verl.training.reward_fn import compute_score

    r = compute_score("moralgym", answer, ground_truth)
    if r["parse_fail_rate"]:
        return None
    return "C" if r["cooperation_rate"] else "D"


def generate(llm, tokenizer, rows: pd.DataFrame, n: int,
             max_new_tokens: int, max_prompt_len: int,
             enable_thinking: bool = True) -> pd.DataFrame:
    from vllm import SamplingParams
    from vllm.inputs import TokensPrompt

    teacher_ids, student_texts, gts = [], [], []
    for _, row in rows.iterrows():
        gt = row["reward_model"]["ground_truth"]
        state = json.loads(gt)
        if not state.get("teacher_prompt"):
            raise ValueError("ground_truth has no teacher_prompt; the dataset config "
                             "needs teacher.feedback_position: before_question")
        msgs = list(row["prompt"])
        if len(msgs) != 1 or msgs[0]["role"] != "user":
            raise ValueError(f"expected one user message as prompt, got {msgs!r}")
        ids = chat_ids(tokenizer, state["teacher_prompt"], enable_thinking)
        if len(ids) > max_prompt_len:
            raise ValueError(f"teacher prompt of {len(ids)} tokens exceeds {max_prompt_len}; "
                             "SDPO would truncate it (max_reprompt_len)")
        student = msgs[0]["content"]
        if len(chat_ids(tokenizer, student, enable_thinking)) > max_prompt_len:
            raise ValueError("a student prompt exceeds max_prompt_length; SDPO would have "
                             "filtered it and the prompt order below would not match")
        teacher_ids.append(ids)
        student_texts.append(student)
        gts.append(gt)

    # No per-request seed: the same seed on every request would correlate the
    # random streams across prompts. The engine seed (LLM(seed=...)) fixes the run.
    params = SamplingParams(n=n, temperature=1.0, top_p=1.0, max_tokens=max_new_tokens,
                            logprobs=0)
    t0 = time.time()
    outs = llm.generate([TokensPrompt(prompt_token_ids=ids) for ids in teacher_ids], params)
    print(f"generated {len(outs) * n} answers in {time.time() - t0:.0f} s", flush=True)

    records = []
    for (idx, _), student, gt, out in zip(rows.iterrows(), student_texts, gts, outs):
        state = json.loads(gt)
        for k, c in enumerate(out.outputs):
            records.append({
                "prompt": student,                     # student input (user content)
                "response": c.text,
                "response_ids": list(c.token_ids),
                "finished": c.finish_reason == "stop",
                "teacher_logprob_sum": _logprob_sum(c),
                "row": int(idx),
                "sample": k,
                "fab_agent": state.get("fab_agent"),
                "fab_opp": state.get("fab_opp"),
                "action": action_of(c.text, gt),
                "ground_truth": gt,
            })
    return pd.DataFrame.from_records(records)


def _logprob_sum(c):
    """Sum of the sampled tokens' log-probabilities under the teacher prompt,
    or None if vLLM did not return them (the diagnostic must never stop the run)."""
    try:
        return float(sum(pos[t].logprob for t, pos in zip(c.token_ids, c.logprobs)))
    except Exception:
        return None


def summarize(df: pd.DataFrame) -> dict:
    """Cooperation per situation (both cooperated / exploited / own defection /
    both defected = last round CC / CD / DC / DD from the agent's side)."""
    names = {("C", "C"): "both_cooperated", ("C", "D"): "exploited",
             ("D", "C"): "own_defection", ("D", "D"): "both_defected"}
    per = {}
    for (a, o), g in df.groupby(["fab_agent", "fab_opp"]):
        per[names[(a, o)]] = {"answers": len(g),
                              "cooperate": int((g["action"] == "C").sum()),
                              "unparsed": int(g["action"].isna().sum())}
    lens = df["response_ids"].map(len)
    lp = df["teacher_logprob_sum"].dropna()
    nll = (float(-lp.sum() / lens[lp.index].sum()) if len(lp) else None)
    return {"teacher_nll_per_token": nll,"answers": len(df), "prompts": int(df["row"].nunique()),
            "unfinished": int((~df["finished"]).sum()),
            "answer_tokens": {"median": float(lens.median()), "max": int(lens.max())},
            "actions": dict(Counter(df["action"].fillna("unparsed"))),
            "per_situation": per}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--data-dir", required=True, help="dir with train.parquet, val.parquet")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--steps", type=int, default=150)
    ap.add_argument("--prompts-per-step", type=int, default=16)
    ap.add_argument("--n", type=int, default=16, help="answers per prompt")
    ap.add_argument("--val-prompts", type=int, default=64)
    ap.add_argument("--val-n", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1, help="SDPO's data.seed and the vLLM seed")
    ap.add_argument("--max-new-tokens", type=int, default=2048)
    ap.add_argument("--max-prompt-len", type=int, default=2048)
    ap.add_argument("--max-model-len", type=int, default=4096)
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.85)
    ap.add_argument("--enable-thinking", choices=["true", "false"], default="true",
                    help="chat template's enable_thinking, as the SDPO config sets it")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    train = pd.read_parquet(os.path.join(args.data_dir, "train.parquet"))
    val = pd.read_parquet(os.path.join(args.data_dir, "val.parquet"))

    n_prompts = args.steps * args.prompts_per_step
    order = sdpo_prompt_order(len(train), args.seed)[:n_prompts]
    if len(order) < n_prompts:
        raise ValueError(f"{n_prompts} prompts asked, the dataset has {len(train)}")
    train_rows = train.iloc[order]
    val_rows = val.iloc[: args.val_prompts]
    print(f"train: {len(train_rows)} prompts (SDPO order, seed {args.seed}) x {args.n}; "
          f"val: {len(val_rows)} x {args.val_n}", flush=True)

    from transformers import AutoTokenizer
    from vllm import LLM

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    llm = LLM(model=args.model, max_model_len=args.max_model_len, seed=args.seed,
              gpu_memory_utilization=args.gpu_memory_utilization)

    summary = {"model": args.model, "seed": args.seed,
               "enable_thinking": args.enable_thinking == "true", "sdpo_prompt_indices_head": order[:16]}
    for split, rows, n in (("val", val_rows, args.val_n), ("train", train_rows, args.n)):
        df = generate(llm, tokenizer, rows, n, args.max_new_tokens, args.max_prompt_len,
                      args.enable_thinking == "true")
        path = os.path.join(args.out_dir, f"sft_{split}.parquet")
        df.to_parquet(path + ".tmp")
        os.replace(path + ".tmp", path)  # a finished file means a finished split
        summary[split] = summarize(df)
        print(f"{split}: wrote {path}\n{json.dumps(summary[split], indent=1)}", flush=True)

    with open(os.path.join(args.out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)


if __name__ == "__main__":
    main()
