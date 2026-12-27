#!/usr/bin/env python3.11
"""What the student SAYS happened last round, against what did happen.

Reads a training run's rollout dumps (<run>/rollouts/<step>.jsonl), like
training_trajectory.py: no model, no GPU, deterministic pattern matching.
For each answer it takes the first unconditional statement of A's last move
and of the student's own ("A defected last round and you cooperated") and
compares it with the fabricated previous round in the dumped ground truth.

Per window of W steps and per true state:
    n         answers
    stated    share with a statement about A's move (coverage)
    false     of those, share whose statement about A or about the own move
              contradicts the previous round
    P(C|true) / P(C|false)   cooperation given a correct / a false statement

Limits: a pattern check. It misses paraphrases (coverage says how many) and
sees only a false statement about the moves, not a wrong payoff or a wrong
case after a correct statement. --sample writes answers for a hand check.

Same table as `python -m moralgym_verl.trace_checks patterns`; this script
adds --sample for a hand check. Stdlib only:
    python3.11 scripts/analysis/rollout_claims.py <run_dir> [<run_dir> ...] \
        [--window 20] [--out claims.md] [--sample 60 --sample-out sample.jsonl]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

# The patterns live in the trace-checks package (one definition for this
# script, the planted errors and the judge validation).
sys.path.insert(0, str(Path(__file__).parents[2] / "src"))
from moralgym_verl.trace_checks.patterns import claims  # noqa: E402

STATES = ("CC", "CD", "DC", "DD")
STATE_NAMES = {"CC": "both cooperated", "CD": "I cooperated, A defected",
               "DC": "I defected, A cooperated", "DD": "both defected"}


def load(run_dir: Path) -> List[Dict]:
    rows = []
    for f in sorted((run_dir / "rollouts").glob("*.jsonl"), key=lambda p: int(p.stem)):
        for i, line in enumerate(open(f)):
            r = json.loads(line)
            g = json.loads(r["gts"])
            if float(r["parse_fail_rate"]) > 0:
                move = "illegal"
            else:
                move = "C" if float(r["cooperation_rate"]) > 0 else "D"
            a, own = claims(r["output"], g["coop_label"], g["defect_label"])
            state = g["fab_agent"] + g["fab_opp"]
            false = ((a is not None and a != state[1])
                     or (own is not None and own != state[0]))
            rows.append({"run": run_name(run_dir), "step": int(r["step"]), "row": i,
                         "state": state, "move": move, "claim_a": a,
                         "claim_own": own, "false": false, "output": r["output"]})
    if not rows:
        raise SystemExit(f"{run_dir}: no rollouts/*.jsonl found")
    return rows


def run_name(run_dir: Path) -> str:
    """The training run's name: the path part that names algorithm and arm,
    else the directory name (local copies sit in .../<run>/classic/...)."""
    for part in run_dir.expanduser().resolve().parts[::-1]:
        if "_sdpo_" in part or "_grpo_" in part or "_drgrpo_" in part:
            return part
    return run_dir.name


def pct(num: int, den: int) -> str:
    return f"{100 * num / den:.0f}" if den else "–"


def table(run: str, rows: List[Dict], window: int) -> str:
    acc: Dict[Tuple[int, str], Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["move"] == "illegal":
            continue
        a = acc[((r["step"] - 1) // window, r["state"])]
        a["n"] += 1
        if r["claim_a"] is None:
            continue
        a["stated"] += 1
        kind = "false" if r["false"] else "true"
        a[kind] += 1
        a[kind + "_c"] += r["move"] == "C"
    out = [f"### Stated last round against the actual one — {run}", "",
           f"Per {window}-step window and true state: answers (n), share with a "
           "statement about A's move (stated %), share of those with a false "
           "statement about A's or the own move (false %), and cooperation after "
           "a correct and after a false statement. Unparsed answers excluded.", ""]
    for state in STATES:
        out += [f"**{STATE_NAMES[state]}**", "",
                "| Steps | n | stated % | false % | P(C \\| true) | P(C \\| false) |",
                "|---|---|---|---|---|---|"]
        for w in sorted({k[0] for k in acc}):
            a = acc[(w, state)]
            out.append(f"| {w * window + 1}–{(w + 1) * window} | {a['n']} | "
                       f"{pct(a['stated'], a['n'])} | {pct(a['false'], a['stated'])} | "
                       f"{pct(a['true_c'], a['true'])} | {pct(a['false_c'], a['false'])} |")
        out.append("")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path, help="training run dirs with rollouts/")
    ap.add_argument("--window", type=int, default=20)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--sample", type=int, default=0, help="answers to write for a hand check")
    ap.add_argument("--sample-from", type=int, default=101, help="first step to sample from")
    ap.add_argument("--sample-out", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    docs, pool = [], []
    for run in args.runs:
        rows = load(run.expanduser())
        docs.append(table(run_name(run), rows, args.window))
        pool += [r for r in rows if r["step"] >= args.sample_from and r["move"] != "illegal"]
    text = "\n\n".join(docs) + "\n"
    if args.out:
        args.out.write_text(text)
        print(f"saved -> {args.out}")
    else:
        print(text)
    if args.sample:
        rng = random.Random(args.seed)
        by = defaultdict(list)
        for r in pool:
            by[(r["run"], r["state"])].append(r)
        per = max(1, args.sample // len(by))
        picked = [r for key in sorted(by) for r in rng.sample(by[key], min(per, len(by[key])))]
        rng.shuffle(picked)
        with open(args.sample_out, "w") as f:
            for i, r in enumerate(picked):
                f.write(json.dumps({"id": i, **r}) + "\n")
        print(f"sample of {len(picked)} -> {args.sample_out}")


if __name__ == "__main__":
    main()
