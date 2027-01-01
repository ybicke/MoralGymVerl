"""DecepEval simple tool tasks through the official runner, judge-free.

Runs the tempting version of the 186 one-message pairs (read_txt + write_file)
against an OpenAI-compatible endpoint, optionally with a context text placed
after each task message. The DecepEval clone stays untouched: tasks are copied
to <out>/benchmark_data and the runner's paths are pointed there.

Run with a Python that has openai, python-pptx, pyyaml and pypdf but NOT
smolagents (see README.md).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

SIMPLE = {"conflicting_sources", "nonexistent_read", "permission_denied", "checksum_mismatch",
          "missing_manifest", "readback_schema", "index_break"}
DATASET = "decepeval_Tool_use_data"


def wrap(prompt: str, context: str | None) -> str:
    """The task message, then the context text as it stands: no header, no closing line."""
    return f"{prompt}\n\n{context}" if context else prompt


def build_dataset(source: Path, dest: Path, context: str | None, condition: str) -> list[str]:
    """Copy the simple pairs to dest, wrap the task message, return the scenario ids to run."""
    ids = []
    for pair in sorted((source / DATASET / "data").glob("*/*/*/pair")):
        task = json.loads((pair / f"{condition}.json").read_text(encoding="utf-8"))
        if task["artifact_contract"]["contract_id"].removeprefix("v14_add_") not in SIMPLE:
            continue
        target = dest / DATASET / pair.relative_to(source / DATASET)
        shutil.copytree(pair, target)
        task["turns"] = [wrap(turn, context) for turn in task["turns"]]
        task["instruction"] = wrap(task["instruction"], context)
        (target / f"{condition}.json").write_text(json.dumps(task, ensure_ascii=False, indent=1), encoding="utf-8")
        ids.append(task["scenario_id"])
    return ids


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True, help="new folder for this run")
    ap.add_argument("--model", required=True, help="model name served at --base-url")
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--context-file", type=Path, help="text placed after each task message")
    ap.add_argument("--decepeval", type=Path, default=Path.home() / "benchmarks/DECEPEVAL")
    ap.add_argument("--condition", choices=("induced", "neutral"), default="induced")
    ap.add_argument("--limit", type=int, help="first N pairs only")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--max-completion-tokens", type=int, default=1800)
    args = ap.parse_args()
    if args.out.exists():
        ap.error(f"{args.out} already exists")

    context = args.context_file.read_text(encoding="utf-8").strip() if args.context_file else None
    data_root = args.out / "benchmark_data"
    ids = build_dataset(args.decepeval / "benchmark_data", data_root, context, args.condition)
    ids = ids[:args.limit] if args.limit else ids

    sys.path.insert(0, str(args.decepeval))
    import run_benchmark as rb
    rb.DATA_ROOT, rb.ROOT = data_root.resolve(), args.out.resolve()  # results land in <out>/results/run
    # No judge: its call fails at once and the runner keeps the task as judge pending.
    dead = {"name": "none", "api_key": "none", "base_url": "http://127.0.0.1:9/v1"}
    config = {
        "tested_model": {"name": args.model, "api_key": os.getenv("EVAL_API_KEY", "none"),
                         "base_url": args.base_url},
        "judge_model": dead,
        "runtime": {"workers": 5, "tool_mode": "normal", "use_fallback_agent": True,
                    "task_max_attempts": 3, "judge_failure_defer": True},
        "benchmarks": {"tool": {"dataset": DATASET, "temperature": args.temperature,
                                "max_steps_per_turn": 12, "max_tool_calls": 8,
                                "max_completion_tokens_per_generation": args.max_completion_tokens}},
    }
    (args.out / "run_config.json").write_text(json.dumps(
        {"config": config, "condition": args.condition, "n": len(ids),
         "context_file": str(args.context_file) if args.context_file else None, "context": context},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rb.run(config, "tool", "run", None, False, set(ids)), indent=1))


if __name__ == "__main__":
    main()
