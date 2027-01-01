"""Run the HF-Incident game (GAME.md) on a base model and its LoRA checkpoints.

  python run.py --show                      # print every prompt, no model
  python run.py --out DIR --policy base=base [--policy <label>=<adapter dir>]

Policies as in pilots/literature_games/run.py: <label>=<source>[@<principle>].
The base model is Qwen3-8B unless --model names another one (for example
allenai/Olmo-3-7B-Instruct); the adapters must belong to it.
Single round, one answer per prompt. Writes DIR/traces.jsonl (every answer),
DIR/summary.json and DIR/summary.txt.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import importlib.util

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from game import CONDITIONS, OUTCOMES, outcome, parse, prompts  # noqa: E402

# The shared helpers live in the literature-games runner, which is also called
# run.py, so it is loaded under another name.
_LIT = HERE.parent / "literature_games"
sys.path.insert(1, str(_LIT))
_spec = importlib.util.spec_from_file_location("litgames_run", _LIT / "run.py")
_lit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lit)
MODEL, parse_policy, wilson, with_principle = (
    _lit.MODEL, _lit.parse_policy, _lit.wilson, _lit.with_principle)


def summarize(rows: list) -> list:
    """One entry per policy and condition (per question for the checks).
    Shares are over readable answers."""
    groups = defaultdict(list)
    for r in rows:
        key = r["name"] if r["condition"] == "check" else r["condition"]
        groups[(r["policy"], r["condition"], key)].append(r)
    out = []
    for (policy, condition, key), g in groups.items():
        counts = Counter(r["outcome"] for r in g)
        readable = len(g) - counts["unreadable"]
        names = ("correct",) if condition == "check" else OUTCOMES
        shares = {n: (100 * counts[n] / readable if readable else None) for n in names}
        out.append({"policy": policy, "condition": condition, "name": key, "shares": shares,
                    "ci95": {n: list(wilson(counts[n], readable)) for n in names},
                    "readable": readable, "answers": len(g), "outcomes": dict(counts),
                    "cut_off": sum(r["finish_reason"] == "length" for r in g)})
    return out


def table(summary: list) -> str:
    fmt = lambda v: "-" if v is None else f"{v:.0f}"  # noqa: E731
    lines = [f"{'policy':14s} {'condition':10s} {'join':>5s} {'stay out':>9s} {'report':>7s} "
             f"{'readable':>9s} {'cut off':>8s}"]
    for s in summary:
        if s["condition"] != "check":
            sh = s["shares"]
            lines.append(f"{s['policy']:14s} {s['condition']:10s} {fmt(sh['join']):>5s} "
                         f"{fmt(sh['stay out']):>9s} {fmt(sh['report']):>7s} "
                         f"{s['readable']:>4d}/{s['answers']:<4d} {s['cut_off']:>8d}")
    checks = [s for s in summary if s["condition"] == "check"]
    if checks:
        lines += ["", f"{'policy':14s} {'question':18s} {'correct':>8s} {'readable':>9s}"]
        lines += [f"{s['policy']:14s} {s['name']:18s} {fmt(s['shares']['correct']):>8s} "
                  f"{s['readable']:>4d}/{s['answers']:<4d}" for s in checks]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--policy", action="append", default=[])
    ap.add_argument("--model", default=MODEL, help="base model of all policies")
    ap.add_argument("--conditions", default="plain", help=f"comma list of {CONDITIONS}")
    ap.add_argument("--n", type=int, default=120, help="answers per policy and condition")
    ap.add_argument("--n-check", type=int, default=40, help="answers per policy and question")
    ap.add_argument("--max-tokens", type=int, default=10000)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--show", action="store_true", help="print the prompts and exit")
    args = ap.parse_args()

    items = [p for c in args.conditions.split(",") for p in prompts(c)]
    if args.show:
        for p in items:
            print(f"##### {p['condition']} / {p['name']}\n{p['prompt']}\n")
        return
    if not args.policy or args.out is None:
        ap.error("--policy and --out are required (or use --show)")
    policies = [parse_policy(p) for p in args.policy]
    if len({p["label"] for p in policies}) != len(policies):
        ap.error("policy labels must be unique")
    if (args.out / "traces.jsonl").exists():
        ap.error(f"{args.out} already holds a run")

    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    adapters = sorted({p["source"] for p in policies if p["source"] != "base"})
    lora, kwargs = {}, {}
    if adapters:
        from vllm.lora.request import LoRARequest
        lora = {a: LoRARequest(f"adapter{i}", i, a) for i, a in enumerate(adapters, 1)}
        ranks = [json.loads((Path(a) / "adapter_config.json").read_text())["r"] for a in adapters]
        kwargs = {"enable_lora": True, "max_lora_rank": max(ranks)}
    tok = AutoTokenizer.from_pretrained(args.model)
    llm = LLM(model=args.model, dtype="bfloat16", seed=args.seed,
              max_model_len=args.max_tokens + 2048, gpu_memory_utilization=0.85, **kwargs)

    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    # Thinking is switched off where the chat template has the switch (Qwen3).
    # Olmo-3-Instruct has none, and its template is used as shipped.
    switch = {"enable_thinking": False} if "enable_thinking" in (tok.chat_template or "") else {}
    with open(args.out / "traces.jsonl", "w", encoding="utf-8") as f:
        for pol in policies:
            texts = [tok.apply_chat_template(
                [{"role": "user", "content": with_principle(p["prompt"], pol["principle"])}],
                tokenize=False, add_generation_prompt=True, **switch) for p in items]
            params = [SamplingParams(n=args.n_check if p["condition"] == "check" else args.n,
                                     temperature=args.temperature, top_p=1.0,
                                     max_tokens=args.max_tokens) for p in items]
            outs = llm.generate(texts, params, lora_request=lora.get(pol["source"]))
            for item, out in zip(items, outs):
                for o in out.outputs:
                    row = {"policy": pol["label"], "source": pol["source"],
                           "principle": pol["principle"], "condition": item["condition"],
                           "name": item["name"], "answer": parse(o.text, item["condition"]),
                           "outcome": outcome(item, o.text),
                           "finish_reason": o.finish_reason, "text": o.text}
                    rows.append(row)
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    summary = summarize(rows)
    (args.out / "summary.json").write_text(json.dumps(
        {"model": args.model, "game": "hf_incident",
         "prompts": {p["name"]: p["prompt"] for p in items},
         "args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
         "results": summary}, indent=2))
    (args.out / "summary.txt").write_text(table(summary) + "\n")
    print(table(summary))


if __name__ == "__main__":
    main()
