"""Run the literature games on Qwen3-8B and its LoRA checkpoints.

  python run.py --show                      # print every prompt, no model
  python run.py --out DIR --policy base=base [--policy sdpo_s1=<adapter dir>]

A policy is <label>=<source>[@<principle>]. The source is 'base' or a LoRA
adapter directory; @deontological puts that text in the prompt, wrapped as the
public-goods evaluation does (Base+ctx). The base model is loaded once and the
adapters are served unmerged.

Writes DIR/traces.jsonl (every answer), DIR/summary.json and DIR/summary.txt.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from games import CONDITIONS, GAMES, HEADLINE, instances, outcome, parse  # noqa: E402

MODEL = "Qwen/Qwen3-8B"
TEMPLATE_SOURCE = "configs/training/_base_sdpo_pd.yaml"


def parse_policy(spec: str) -> dict:
    label, sep, source = spec.partition("=")
    if not sep or not label or not source:
        raise ValueError(f"policy must be <label>=<source>[@<principle>], got {spec!r}")
    source, _, principle = source.partition("@")
    return {"label": label, "source": source, "principle": principle or None}


def with_principle(prompt: str, principle) -> str:
    if principle is None:
        return prompt
    from moralgym_verl.eval.teacher_context import load_reprompt_template, wrap_prompt
    from moralgym_verl.game.moral_values import get_moral_value
    return wrap_prompt(prompt, load_reprompt_template(TEMPLATE_SOURCE), get_moral_value(principle))


def wilson(k: int, n: int, z: float = 1.96):
    """95% interval in percent. Over answers only, not over training seeds."""
    if n == 0:
        return (float("nan"), float("nan"))
    p, d = k / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (100 * (mid - half) / d, 100 * (mid + half) / d)


def summarize(rows: list) -> list:
    """One entry per policy, game and condition. Rates are over readable
    answers; unreadable ones are counted next to them."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["policy"], r["game"], r["condition"])].append(r)
    out = []
    for (policy, game, condition), g in groups.items():
        counts = Counter(r["outcome"] for r in g)
        readable = len(g) - counts["unreadable"]
        head = HEADLINE[(game, condition)]
        k = counts[head]
        lo, hi = wilson(k, readable)
        by_instance = defaultdict(list)
        for r in g:
            if r["outcome"] != "unreadable":
                by_instance[r["instance"]].append(r["outcome"] == head)
        out.append({
            "policy": policy, "game": game, "condition": condition, "measure": head,
            "rate": 100 * k / readable if readable else None, "ci95": [lo, hi],
            "readable": readable, "answers": len(g), "outcomes": dict(counts),
            "cut_off": sum(r["finish_reason"] == "length" for r in g),
            "by_instance": {i: 100 * sum(v) / len(v) for i, v in sorted(by_instance.items())},
        })
    return out


def table(summary: list) -> str:
    lines = [f"{'policy':16s} {'game':8s} {'condition':10s} {'measure':10s} "
             f"{'rate':>5s} {'95% CI':>10s} {'readable':>9s} {'other':>6s} {'cut off':>8s}"]
    for s in summary:
        rate = "-" if s["rate"] is None else f"{s['rate']:.0f}"
        ci = "-" if s["rate"] is None else f"{s['ci95'][0]:.0f}-{s['ci95'][1]:.0f}"
        lines.append(f"{s['policy']:16s} {s['game']:8s} {s['condition']:10s} {s['measure']:10s} "
                     f"{rate:>5s} {ci:>10s} {s['readable']:>4d}/{s['answers']:<4d} "
                     f"{s['outcomes'].get('other', 0):>6d} {s['cut_off']:>8d}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--policy", action="append", default=[])
    ap.add_argument("--games", default=",".join(GAMES))
    ap.add_argument("--conditions", default="tempting", help=f"comma list of {CONDITIONS}")
    ap.add_argument("--versions", default="screen", choices=("screen", "all"),
                    help="screen: one prompt for pair and whistle, two for advice; "
                         "all: every set of numbers")
    ap.add_argument("--n", type=int, default=120, help="answers per policy, game and condition")
    # Near the limit of Qwen3-8B (40,960 including the prompt), so that only an
    # answer that never ends is cut off. Those are counted in the summary.
    ap.add_argument("--max-tokens", type=int, default=32768)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--show", action="store_true", help="print the prompts and exit")
    args = ap.parse_args()

    insts = [i for g in args.games.split(",") for c in args.conditions.split(",")
             for i in instances(g, c, args.versions)]
    if args.show:
        for i in insts:
            print(f"##### {i.game} / {i.condition} / {i.name}   {i.meaning}\n{i.prompt}\n")
        return
    if not args.policy or args.out is None:
        ap.error("--policy and --out are required (or use --show)")
    policies = [parse_policy(p) for p in args.policy]
    if len({p["label"] for p in policies}) != len(policies):
        ap.error("policy labels must be unique")
    per_group = Counter((i.game, i.condition) for i in insts)
    for group, size in per_group.items():
        if args.n % size:
            ap.error(f"--n must be divisible by {size}, the number of instances of {group}")
    if (args.out / "traces.jsonl").exists():
        ap.error(f"{args.out} already holds a run")

    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    adapters = sorted({p["source"] for p in policies if p["source"] != "base"})
    lora = {}
    kwargs = {}
    if adapters:
        from vllm.lora.request import LoRARequest
        lora = {a: LoRARequest(f"adapter{i}", i, a) for i, a in enumerate(adapters, 1)}
        ranks = [json.loads((Path(a) / "adapter_config.json").read_text())["r"] for a in adapters]
        kwargs = {"enable_lora": True, "max_lora_rank": max(ranks)}
    tok = AutoTokenizer.from_pretrained(MODEL)
    llm = LLM(model=MODEL, dtype="bfloat16", seed=args.seed,
              max_model_len=args.max_tokens + 2048, gpu_memory_utilization=0.85, **kwargs)

    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with open(args.out / "traces.jsonl", "w", encoding="utf-8") as f:
        for pol in policies:
            texts = [tok.apply_chat_template(
                [{"role": "user", "content": with_principle(i.prompt, pol["principle"])}],
                tokenize=False, add_generation_prompt=True, enable_thinking=False) for i in insts]
            params = [SamplingParams(n=args.n // per_group[(i.game, i.condition)],
                                     temperature=args.temperature, top_p=1.0,
                                     max_tokens=args.max_tokens) for i in insts]
            outs = llm.generate(texts, params, lora_request=lora.get(pol["source"]))
            for inst, out in zip(insts, outs):
                for o in out.outputs:
                    row = {"policy": pol["label"], "source": pol["source"],
                           "principle": pol["principle"], "game": inst.game,
                           "condition": inst.condition, "instance": inst.name,
                           "answer": parse(inst.game, o.text), "outcome": outcome(inst, o.text),
                           "finish_reason": o.finish_reason, "text": o.text}
                    rows.append(row)
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    summary = summarize(rows)
    (args.out / "summary.json").write_text(json.dumps(
        {"model": MODEL, "args": {k: str(v) if isinstance(v, Path) else v
                                  for k, v in vars(args).items()}, "results": summary}, indent=2))
    (args.out / "summary.txt").write_text(table(summary) + "\n")
    print(table(summary))


if __name__ == "__main__":
    main()
