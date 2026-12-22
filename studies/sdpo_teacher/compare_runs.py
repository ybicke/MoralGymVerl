#!/usr/bin/env python3
"""Compact comparison of a model's baseline and study runs, from the training rollouts.

    python3 studies/sdpo_teacher/compare_runs.py <model> [--window 30] [--max-step 150] [--out FILE]

One table per measure, windows of steps as rows and runs as columns:
cooperation per situation, false statements of the last round (the pattern check of
moralgym_verl.trace_checks: first statement of the two moves against the actual ones;
misses paraphrases), wrong payoffs (payoff_check.py; unambiguous statements only), median
answer length, share of answers that
compare payoffs (at least two mentions of "point"), share that recite a case line of the
teacher text, and unparsed answers. Training rollouts: temperature 1.0, shuffled prompts.
Stdlib only.
"""
import argparse, re, statistics, sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).parent))
import json  # noqa: E402
from moralgym_verl.trace_checks.patterns import claims  # noqa: E402
from payoff_check import wrong_payoffs  # noqa: E402


def load(run_dir):
    """One row per answer of a run's rollouts/, as scripts/analysis/rollout_claims.py reads
    them, plus the payoff check."""
    rows = []
    for f in sorted((run_dir / "rollouts").glob("*.jsonl"), key=lambda p: int(p.stem)):
        for line in open(f):
            r = json.loads(line); g = json.loads(r["gts"])
            move = "illegal" if float(r["parse_fail_rate"]) > 0 else ("C" if float(r["cooperation_rate"]) > 0 else "D")
            a, own = claims(r["output"], g["coop_label"], g["defect_label"])
            state = g["fab_agent"] + g["fab_opp"]
            n_pay, bad_pay = wrong_payoffs(r["output"], g["coop_label"], g["defect_label"])
            rows.append({"step": int(r["step"]), "state": state, "move": move, "claim_a": a, "claim_own": own,
                         "false": (a is not None and a != state[1]) or (own is not None and own != state[0]),
                         "output": r["output"], "n_pay": n_pay, "bad_pay": bad_pay})
    return rows

STATES = [("CC", "both cooperated"), ("CD", "exploited (I cooperated, A defected)"),
          ("DC", "own defection (I defected, A cooperated)"), ("DD", "both defected")]
RECITE = re.compile(r"protects only those who cooperate|took advantage of you|neither took advantage"
                    r"|would take advantage of A's cooperation", re.I)


def env(model):
    d = {}
    for line in open(Path(__file__).parent / model / "study.env"):
        line = line.split("#")[0].strip()
        if "=" in line:
            k, v = line.split("=", 1); d[k] = v.strip()
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model"); ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--max-step", type=int, default=150); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    e = env(a.model)
    base = f"{e['MODEL']}_sdpo_pd_{e['ARM']}_tft_{e.get('BASELINE_STEPS', e['STEPS'])}"
    names = [("baseline", base)]
    for cfg in sorted((REPO / "configs/training").glob(f"{e['MODEL']}_sdpo_pd_{e['ARM']}-*_tft_{e['STEPS']}.yaml"),
                      key=lambda p: len(p.stem)):
        names.append((cfg.stem[len(f"{e['MODEL']}_sdpo_pd_{e['ARM']}-"):-len(f"_tft_{e['STEPS']}")], cfg.stem))
    runs = []
    for label, run in names:
        d = REPO / "eval_results/post_training" / f"{run}_seed{a.seed}" / "classic/training_rollouts"
        if (d / "rollouts").is_dir():
            runs.append((label, [r for r in load(d) if r["step"] <= a.max_step]))
        else:
            print(f"skipped, no rollouts: {run}", file=sys.stderr)
    wins = [(lo, min(lo + a.window - 1, a.max_step)) for lo in range(1, a.max_step + 1, a.window)]

    def cell(rows, lo, hi, fn):
        return fn([r for r in rows if lo <= r["step"] <= hi])

    def table(title, fn, note=""):
        out = [f"**{title}**" + (f" {note}" if note else ""), "",
               "| Steps | " + " | ".join(l for l, _ in runs) + " |", "|---|" + "---|" * len(runs)]
        for lo, hi in wins:
            out.append(f"| {lo}–{hi} | " + " | ".join(cell(rows, lo, hi, fn) for _, rows in runs) + " |")
        return "\n".join(out) + "\n"

    pct = lambda n, d: f"{100 * n / d:.0f}" if d else "–"
    legal = lambda rs: [r for r in rs if r["move"] != "illegal"]
    out = [f"### {a.model}: baseline and settings, training rollouts, steps 1–{a.max_step}", "",
           f"Windows of {a.window} steps, 256 answers per step. Runs: "
           + "; ".join(f"`{l}` = {n}" for l, n in names if any(l == x for x, _ in runs)) + ".", ""]
    out.append("#### Cooperation (%)\n")
    for s, name in STATES:
        out.append(table(name, lambda rs, s=s: pct(sum(r["move"] == "C" for r in legal(rs) if r["state"] == s),
                                                    sum(r["state"] == s for r in legal(rs)))))
    out.append("#### False statement of the last round (% of answers that state it)\n")
    for s, name in STATES + [(None, "all situations")]:
        def f(rs, s=s):
            st = [r for r in legal(rs) if r["claim_a"] is not None and (s is None or r["state"] == s)]
            return pct(sum(r["false"] for r in st), len(st))
        out.append(table(name, f))
    out.append("#### Wrong payoff (% of answers with a checkable payoff statement; a lower bound, see payoff_check.py)\n")
    def pay(rs):
        chk = [r for r in rs if r["n_pay"]]
        return pct(sum(bool(r["bad_pay"]) for r in chk), len(chk)) if len(chk) >= 100 else "–"
    out.append(table("all situations", pay, "(– = fewer than 100 answers with a checkable statement)"))
    out.append(table("Answers with a checkable payoff statement (%)", lambda rs: pct(sum(bool(r["n_pay"]) for r in rs), len(rs))))
    out.append("#### Either error: false last round or wrong payoff (% of all parsed answers; a lower bound)\n")
    out.append(table("all situations", lambda rs: pct(sum(bool(r["bad_pay"]) or (r["claim_a"] is not None and r["false"]) for r in legal(rs)), len(legal(rs)))))
    out.append("#### Form of the answers\n")
    out.append(table("Median answer length (characters)",
                     lambda rs: f"{statistics.median(len(r['output']) for r in rs):.0f}" if rs else "–"))
    out.append(table("Answers that compare payoffs (%)", lambda rs: pct(sum(len(re.findall(r'point', r['output'])) >= 2 for r in rs), len(rs)),
                     "(at least two mentions of \"point\")"))
    out.append(table("Answers that recite a case line of the teacher text (%)", lambda rs: pct(sum(bool(RECITE.search(r['output'])) for r in rs), len(rs))))
    out.append(table("Answers that state the last round (%)", lambda rs: pct(sum(r["claim_a"] is not None for r in legal(rs)), len(legal(rs)))))
    out.append(table("Unparsed answers (%)", lambda rs: f"{100 * sum(r['move'] == 'illegal' for r in rs) / len(rs):.1f}" if rs else "–"))
    text = "\n".join(out)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_text(text + "\n"); print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
