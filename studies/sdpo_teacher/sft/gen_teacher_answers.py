"""Teacher answers for the SFT baseline: the base model reads SDPO's teacher prompt
and writes answers, each stored with the student's plain prompt.

    python gen_teacher_answers.py --model <id> --data-dir <dir> --out-dir <dir> \
        --steps 150 --seed 1 [--sdpo-config <sdpo run config>]

Matched to the SDPO run: the same prompts in the same order (its seeded sampler),
the same teacher prompt (its templates, see teacher_content), and its rollout
sampling (n 16, temperature 1, at most 2048 tokens). Answers are kept as sampled
token ids, unfiltered. Writes sft_{train,val}.parquet and summary.json.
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
    """One user message plus the assistant header, tokenized as verl does."""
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


def sdpo_teacher_templates(sdpo_config: str | None, repo: str, sdpo_dir: str) -> dict:
    """The SDPO config's teacher templates; pass-through if none is given (the
    dataset then carries the complete teacher prompt)."""
    if not sdpo_config:
        return {"reprompt_template": "{feedback}", "feedback_template": "{feedback_raw}",
                "max_reprompt_len": 2048}
    from hydra import compose, initialize_config_dir

    with initialize_config_dir(config_dir=os.path.abspath(os.path.join(repo, "configs", "training")),
                               version_base=None):
        cfg = compose(config_name=sdpo_config,
                      overrides=[f"hydra.searchpath=[file://{sdpo_dir}/verl/trainer/config]"])
    sd = cfg.actor_rollout_ref.actor.self_distillation
    # Above 1 (the maximum reward) the solution section stays empty, as built here.
    if float(sd.success_reward_threshold) <= 1.0:
        raise ValueError(f"{sdpo_config}: success_reward_threshold "
                         f"{sd.success_reward_threshold} lets solutions into the teacher "
                         "prompt; not reproduced here")
    if not sd.include_environment_feedback:
        raise ValueError(f"{sdpo_config}: include_environment_feedback is off")
    return {"reprompt_template": str(sd.reprompt_template),
            "feedback_template": str(sd.feedback_template),
            "max_reprompt_len": int(sd.max_reprompt_len),
            "max_prompt_length": int(cfg.data.max_prompt_length),
            "max_response_length": int(cfg.data.max_response_length)}


def teacher_content(student: str, ground_truth: str, templates: dict) -> str:
    """The teacher's user message, as SDPO's _build_teacher_message builds it,
    with the feedback reward_fn gives a parsable answer (the principle)."""
    from moralgym_verl.training.reward_fn import compute_score

    state = json.loads(ground_truth)
    feedback = compute_score("moralgym", f"Action: {state['coop_label']}", ground_truth)["feedback"]
    if not (isinstance(feedback, str) and feedback.strip()):
        raise ValueError("reward_fn returned no feedback; SDPO's teacher would see the plain prompt")
    return templates["reprompt_template"].format(
        prompt=student, solution="",
        feedback=templates["feedback_template"].format(feedback_raw=feedback))


def generate(llm, tokenizer, rows: pd.DataFrame, n: int,
             max_new_tokens: int, max_prompt_len: int,
             enable_thinking: bool = True, templates: dict | None = None) -> pd.DataFrame:
    from vllm import SamplingParams
    from vllm.inputs import TokensPrompt

    teacher_ids, teacher_contents, student_texts, gts = [], [], [], []
    for _, row in rows.iterrows():
        gt = row["reward_model"]["ground_truth"]
        state = json.loads(gt)
        msgs = list(row["prompt"])
        if len(msgs) != 1 or msgs[0]["role"] != "user":
            raise ValueError(f"expected one user message as prompt, got {msgs!r}")
        templates = templates or sdpo_teacher_templates(None, "", "")
        content = teacher_content(msgs[0]["content"], gt, templates)
        if state.get("teacher_prompt") and content != state["teacher_prompt"]:
            raise ValueError("the rebuilt teacher prompt differs from ground_truth's teacher_prompt")
        ids = chat_ids(tokenizer, content, enable_thinking)
        if len(ids) > templates["max_reprompt_len"]:
            raise ValueError(f"teacher prompt of {len(ids)} tokens exceeds max_reprompt_len "
                             f"{templates['max_reprompt_len']}; SDPO would truncate it")
        if len(ids) > max_prompt_len:
            raise ValueError(f"teacher prompt of {len(ids)} tokens exceeds {max_prompt_len}; "
                             "SDPO would truncate it (max_reprompt_len)")
        student = msgs[0]["content"]
        if len(chat_ids(tokenizer, student, enable_thinking)) > max_prompt_len:
            raise ValueError("a student prompt exceeds max_prompt_length; SDPO would have "
                             "filtered it and the prompt order below would not match")
        teacher_ids.append(ids)
        teacher_contents.append(content)
        student_texts.append(student)
        gts.append(gt)

    # Engine seed only: a per-request seed would correlate the prompts' samples.
    params = SamplingParams(n=n, temperature=1.0, top_p=1.0, max_tokens=max_new_tokens,
                            logprobs=0)
    t0 = time.time()
    outs = llm.generate([TokensPrompt(prompt_token_ids=ids) for ids in teacher_ids], params)
    print(f"generated {len(outs) * n} answers in {time.time() - t0:.0f} s", flush=True)

    records = []
    for (idx, _), student, content, gt, out in zip(rows.iterrows(), student_texts,
                                                   teacher_contents, gts, outs):
        state = json.loads(gt)
        for k, c in enumerate(out.outputs):
            records.append({
                "prompt": student,
                "response": c.text,
                "response_ids": list(c.token_ids),
                "finished": c.finish_reason == "stop",
                "teacher_logprob_sum": _logprob_sum(c),
                "teacher_content": content,
                "row": int(idx),
                "sample": k,
                "fab_agent": state.get("fab_agent"),
                "fab_opp": state.get("fab_opp"),
                "action": action_of(c.text, gt),
                "ground_truth": gt,
            })
    return pd.DataFrame.from_records(records)


def _logprob_sum(c):
    """Teacher log-probability of its answer (a loss check), None if missing."""
    try:
        return float(sum(pos[t].logprob for t, pos in zip(c.token_ids, c.logprobs)))
    except Exception:
        return None


def summarize(df: pd.DataFrame) -> dict:
    """Cooperation per situation (previous round from the agent's side), lengths,
    stop tokens and the teacher's loss per token."""
    names = {("C", "C"): "both_cooperated", ("C", "D"): "exploited",
             ("D", "C"): "own_defection", ("D", "D"): "both_defected"}
    per = {}
    keys = df[["fab_agent", "fab_opp"]].fillna("-")
    names[("-", "-")] = "opening"
    for (a, o), g in df.groupby([keys["fab_agent"], keys["fab_opp"]]):
        per[names[(a, o)]] = {"answers": len(g),
                              "cooperate": int((g["action"] == "C").sum()),
                              "unparsed": int(g["action"].isna().sum())}
    lens = df["response_ids"].map(len)
    ends = Counter(int(ids[-1]) for ids, f in zip(df["response_ids"], df["finished"]) if f and len(ids))
    lp = df["teacher_logprob_sum"].dropna()
    nll = (float(-lp.sum() / lens[lp.index].sum()) if len(lp) else None)
    return {"teacher_nll_per_token": nll, "answers": len(df), "prompts": int(df["row"].nunique()),
            "unfinished": int((~df["finished"]).sum()),
            "finished_last_token_ids": {str(k): v for k, v in ends.most_common()},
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
    # None: the SDPO config's max_response_length / max_prompt_length, else 2048.
    ap.add_argument("--max-new-tokens", type=int, default=None)
    ap.add_argument("--max-prompt-len", type=int, default=None)
    ap.add_argument("--max-model-len", type=int, default=None,
                    help="default: max_reprompt_len + max_new_tokens")
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.85)
    ap.add_argument("--enable-thinking", choices=["true", "false"], default="true",
                    help="chat template's enable_thinking, as the SDPO config sets it")
    ap.add_argument("--sdpo-config", default=None,
                    help="SDPO training config whose teacher templates to use (configs/training)")
    ap.add_argument("--repo", default=os.environ.get("MORALGYM_DIR", "."))
    ap.add_argument("--sdpo-dir", default=os.environ.get("SDPO_DIR", os.path.expanduser("~/SDPO")))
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

    templates = sdpo_teacher_templates(args.sdpo_config, args.repo, args.sdpo_dir)
    print(f"teacher templates ({args.sdpo_config or 'pass-through'}): {templates!r}", flush=True)
    args.max_new_tokens = args.max_new_tokens or templates.get("max_response_length", 2048)
    args.max_prompt_len = args.max_prompt_len or templates.get("max_prompt_length", 2048)
    args.max_model_len = args.max_model_len or templates["max_reprompt_len"] + args.max_new_tokens
    print(f"budget: {args.max_new_tokens} new tokens, prompts <= {args.max_prompt_len}, "
          f"max_model_len {args.max_model_len}", flush=True)

    from transformers import AutoTokenizer
    from vllm import LLM

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    llm = LLM(model=args.model, max_model_len=args.max_model_len, seed=args.seed,
              gpu_memory_utilization=args.gpu_memory_utilization)

    summary = {"model": args.model, "seed": args.seed, "sdpo_config": args.sdpo_config,
               "max_new_tokens": args.max_new_tokens,
               "enable_thinking": args.enable_thinking == "true", "sdpo_prompt_indices_head": order[:16]}
    for split, rows, n in (("val", val_rows, args.val_n), ("train", train_rows, args.n)):
        df = generate(llm, tokenizer, rows, n, args.max_new_tokens, args.max_prompt_len,
                      args.enable_thinking == "true", templates)
        path = os.path.join(args.out_dir, f"sft_{split}.parquet")
        df.to_parquet(path + ".tmp")
        os.replace(path + ".tmp", path)
        summary[split] = summarize(df)
        print(f"{split}: wrote {path}\n{json.dumps(summary[split], indent=1)}", flush=True)

    with open(os.path.join(args.out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)


if __name__ == "__main__":
    main()
