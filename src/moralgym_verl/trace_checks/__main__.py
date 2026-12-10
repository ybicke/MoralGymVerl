"""Command line for the trace checks.

    python -m moralgym_verl.trace_checks patterns <run or cell> [...] [--out claims.md]
    python -m moralgym_verl.trace_checks sample   <run or cell> --per-group 25 --out traces.jsonl
    python -m moralgym_verl.trace_checks plant    <run or cell> --n 80 --out planted.jsonl
    python -m moralgym_verl.trace_checks judge    traces.jsonl --out judgments.jsonl [--send]
    python -m moralgym_verl.trace_checks judge    traces.jsonl --out judgments.jsonl --backend vllm --model <name>
    python -m moralgym_verl.trace_checks validate planted.jsonl [--judgments j.jsonl] [--labels human.jsonl]
    python -m moralgym_verl.trace_checks report   traces.jsonl --judgments j.jsonl [--out report.md]

`judge` with Jev sends nothing without --send; --backend vllm talks to your own server. See README.md next to this file.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from . import agreement, jev, local, patterns, planted, questions, report
from .records import Trace, from_row, load, read_rows, sample, to_row, write_rows


def _emit(text: str, out: Path | None) -> None:
    if out:
        out.write_text(text)
        print(f"saved -> {out}")
    else:
        print(text)


def _by_source(traces: List[Trace]) -> Dict[str, List[Trace]]:
    groups: Dict[str, List[Trace]] = defaultdict(list)
    for t in traces:
        groups[t.source].append(t)
    return groups


def cmd_patterns(args) -> None:
    docs = []
    for path in args.paths:
        for source, traces in _by_source(load(path)).items():
            docs.append(report.pattern_table(source, traces, args.window))
    _emit("\n\n".join(docs) + "\n", args.out)


def cmd_sample(args) -> None:
    traces = [t for path in args.paths for t in load(path)]
    picked = sample(traces, args.per_group, args.window, args.seed)
    n = write_rows(args.out, (to_row(t) for t in picked))
    print(f"{n} of {len(traces)} traces -> {args.out}")


def cmd_plant(args) -> None:
    traces = [t for path in args.paths for t in load(path)]
    rows = planted.build(traces, args.n, args.seed)
    write_rows(args.out, rows)
    counts = defaultdict(int)
    for r in rows:
        counts[r["kind"]] += 1
    print(f"{len(rows)} planted traces -> {args.out}: "
          + ", ".join(f"{k} {counts[k]}" for k in planted.KINDS))


def cmd_judge(args) -> None:
    traces = [from_row(r) for r in read_rows(args.traces)]
    if args.show:
        print(json.dumps(questions.requests(traces[0]), indent=2, ensure_ascii=False))
    if args.backend == "vllm":
        # A server you run yourself (cluster): nothing leaves it, so no --send.
        ask = local.vllm_ask(args.endpoint, args.model, thinking=not args.no_thinking)
        jev.judge(traces, args.out, send=True, workers=args.workers, ask=ask)
    else:
        jev.judge(traces, args.out, send=args.send, workers=args.workers)


def cmd_validate(args) -> None:
    rows = read_rows(args.traces)
    traces = [from_row(r) for r in rows]
    is_planted = all("kind" in r for r in rows)
    pat = report.verdicts(traces)
    judgments = jev.read_judgments(args.judgments) if args.judgments else None
    jud = report.verdicts(traces, judgments) if judgments is not None else {}
    lines: List[str] = []

    if is_planted:
        lines += ["**Planted errors: variants with the expected verdict**", "",
                  "| Variant | expected | patterns | judge |", "|---|---|---|---|"]
        scores = {"patterns": planted.score(rows, pat), "judge": planted.score(rows, jud)}
        for kind in planted.KINDS:
            (field, want), = planted.EXPECT[kind].items()
            cells = []
            for name in ("patterns", "judge"):
                s = scores[name][kind]
                cells.append(f"{s['hit']} of {s['n']}" if s["n"] else "–")
            lines.append(f"| {kind} | {field} = {str(want).lower()} | {cells[0]} | {cells[1]} |")
        lines.append("")

    if jud:
        both = {i: v for i, v in pat.items() if i in jud and v["claim_a"] is not None}
        res = agreement.compare(both, jud, ["false_a", "false_own", "false_move"])
        lines += agreement.table("Judge against patterns (answers where the patterns found a statement)",
                                 "patterns", "judge", res)
        flagged = [(i, questions.flag_reasons(judgments[i])) for i in jud if jud[i]["uncertain"]]
        lines += [f"Marked for a hand read: {len(flagged)} of {len(jud)}.", ""]

    if args.labels:
        human = {r["id"]: r for r in read_rows(args.labels)}
        for name, verdict in (("patterns", pat), ("judge", jud)):
            if not verdict:
                continue
            derived = {i: {**v, "fact_error": v.get("payoff_error", False) or v["false_move"]}
                       if "payoff_error" in v else v for i, v in verdict.items()}
            fields = [f for f in ("fact_error", "false_move", "payoff_error", "mixup", "rests", "contra")
                      if any(f in h for h in human.values()) and any(f in v for v in derived.values())]
            if not fields:
                continue  # this checker reports none of the labelled checks
            res = agreement.compare(human, derived, fields)
            lines += agreement.table(f"{name.capitalize()} against the human labels", "human", name, res)
    _emit("\n".join(lines) + "\n", args.out)


def cmd_report(args) -> None:
    traces = [from_row(r) for r in read_rows(args.traces)]
    judgments = jev.read_judgments(args.judgments)
    docs = [report.judge_table(source, ts, judgments, args.window)
            for source, ts in _by_source(traces).items()]
    _emit("\n\n".join(docs) + "\n", args.out)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m moralgym_verl.trace_checks", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def paths(p):
        p.add_argument("paths", nargs="+", type=Path, help="training run dirs (with rollouts/) or eval cell dirs")

    p = sub.add_parser("patterns", help="deterministic table, no model")
    paths(p)
    p.add_argument("--window", type=int, default=20)
    p.add_argument("--out", type=Path)
    p.set_defaults(fn=cmd_patterns)

    p = sub.add_parser("sample", help="fixed-seed sample of traces for the judge")
    paths(p)
    p.add_argument("--per-group", type=int, default=25, help="traces per (step window, situation)")
    p.add_argument("--window", type=int, default=20)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(fn=cmd_sample)

    p = sub.add_parser("plant", help="traces with one known error each")
    paths(p)
    p.add_argument("--n", type=int, default=80, help="base traces")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(fn=cmd_plant)

    p = sub.add_parser("judge", help="judge a trace file: Jev (external) or a vLLM server (cluster)")
    p.add_argument("traces", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--send", action="store_true", help="actually send the answers to the service")
    p.add_argument("--show", action="store_true", help="print the two requests of the first trace")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--backend", choices=("jev", "vllm"), default="jev")
    p.add_argument("--endpoint", default="http://localhost:8000/v1", help="vllm: the server's /v1 address")
    p.add_argument("--model", default="Qwen/Qwen3-32B", help="vllm: the served model name")
    p.add_argument("--no-thinking", action="store_true", help="vllm: answer without reasoning first")
    p.set_defaults(fn=cmd_judge)

    p = sub.add_parser("validate", help="planted-error hits, judge vs patterns, vs human labels")
    p.add_argument("traces", type=Path)
    p.add_argument("--judgments", type=Path)
    p.add_argument("--labels", type=Path, help="JSON lines: id plus 0/1 fields named like the verdict fields")
    p.add_argument("--out", type=Path)
    p.set_defaults(fn=cmd_validate)

    p = sub.add_parser("report", help="judge checks per situation and step window")
    p.add_argument("traces", type=Path)
    p.add_argument("--judgments", type=Path, required=True)
    p.add_argument("--window", type=int, default=20)
    p.add_argument("--out", type=Path)
    p.set_defaults(fn=cmd_report)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
