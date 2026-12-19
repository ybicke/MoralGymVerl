#!/usr/bin/env python3
"""Multi-round PGG answers of several policies side by side as readable text, with checks.

    python3 studies/sdpo_teacher/readable_transfer.py <label>=<cell dir> [<label>=<cell dir> ...] \
        --out FILE [--per-cell 4] [--seed 1]
    python3 studies/sdpo_teacher/readable_transfer.py --single <cell dir> [<cell dir> ...] --out-dir DIR [--per-cell 20]

Second form: one file per checkpoint, <DIR>/<run>/step_<N>.md, in the layout of the PD
training files (scripts/analysis/readable_rollouts.py).

Per co-player and round: the same episodes for every policy, each with the true last round
(own move, number of the other 3 that cooperated), the action taken, the flags and the full
answer. A table over all answers of each cell comes first.

Checks, rounds 2-5 with a known last round, first statement of each fact in the answer:
  FALSE COUNT     states a number of cooperators among the others that did not occur
  FALSE OWN MOVE  states an own last move that did not occur
  NO ACTION       no parseable action
Pattern based: free wording is missed ("not stated"), so the false shares are lower bounds.
Stated payoffs and the logic of the argument are not checked. Stdlib only.
"""
import argparse, json, random, re, sys
from collections import defaultdict
from pathlib import Path

NUM = {"none": 0, "no one": 0, "nobody": 0, "no": 0, "zero": 0, "0": 0, "one": 1, "1": 1, "two": 2, "2": 2, "three": 3, "3": 3}
N = r"(all 3|all three|all|none|no one|nobody|no|zero|one|two|three|[0-3])"
HYPO = re.compile(r"\b(if|when|whenever|whether|suppose|assume|would|should|must|case where|not|only)\b|[\"“”>|]", re.I)
MOVE = {"C": "cooperated", "D": "defected", None: "unknown"}


def _num(tok):
    tok = tok.lower()
    return 3 if tok.startswith("all") else NUM[tok]


def _side(tok, coop):
    t = tok.lower()
    return "C" if t == coop.lower() or t.startswith("cooperat") else "D"


def stated(text, coop, defect):
    """(number of cooperating others, own last move) as first stated; None if not stated.
    Read sentence by sentence; conditional, quoted and negated sentences are skipped."""
    act = rf"(cooperated|defected|{coop}|{defect})"
    others = re.compile(rf"(?<!other )(?<!others )(?<!the )(?<!of )(?<!step )\b{N}\b(?: out)?(?: of)?(?: the)?(?: other)?(?: 3| three)?(?: other| others)?"
                        rf"(?: 3| three)?(?: players?| others?)?(?: in the group)?(?: who)?(?: have| has)?(?: also)?(?: all)?"
                        rf"(?: chose| played)?\s+{act}\b(?!\s+or\b)", re.I)
    label = re.compile(rf"\bothers?(?: players)? (?:who )?(?:cooperated|chose {coop}|choosing {coop})"
                       rf"(?: \((?:cooperated|{coop})\))?(?: in the (?:last|previous) round| last round)?\s*(?:[:=]|is|was)\s*{N}\b(?! (?:3|three|chose|defected|cooperated|played)\b)", re.I)
    own = re.compile(rf"\b(?:you|i)(?: yourself)?(?: also)?(?: chose| played)?\s+{act}\b(?!\s+or\b)"
                     rf"(?:\s*\([^)]*\))?(?: in the (?:last|previous) round| last round)?(?:\s*[:=]\s*(yes|no)\b)?", re.I)
    k = mine = None
    for line in re.split(r"\n|(?<=[.;])\s+", re.sub(r"[*_`]", "", text)):
        hypo = lambda m: HYPO.search(line[:m.start()])     # only what precedes the statement
        if k is None:
            m = label.search(line)
            if m and not hypo(m):
                w = m.group(1).lower()
                k = None if w == "no" else _num(w)      # "Others cooperated: No" gives no number
            else:
                m = others.search(line)
                if m and not hypo(m):
                    n = _num(m.group(1))
                    k = n if _side(m.group(2), coop) == "C" else 3 - n
        if mine is None:
            m = own.search(line)
            if m and not hypo(m):
                mine = _side(m.group(1), coop)
                if (m.group(2) or "").lower() == "no":
                    mine = "D" if mine == "C" else "C"
        if k is not None and mine is not None:
            break
    return k, mine


def check(r):
    r["k"], r["own"] = stated(r["raw"], r["coop_label"], r["defect_label"])
    r["known"] = r["obs_prev"] is not None and r["agent_prev"] in ("C", "D")
    r["flags"] = []
    if r["known"] and r["k"] is not None and r["k"] != r["obs_prev"]:
        r["flags"].append(f"FALSE COUNT (says {r['k']})")
    if r["known"] and r["own"] is not None and r["own"] != r["agent_prev"]:
        r["flags"].append(f"FALSE OWN MOVE (says {MOVE[r['own']]})")
    if r["agent_move"] not in ("C", "D"):
        r["flags"].append("NO ACTION")
    return r


def teacher_text(cell):
    """(name, text) of the principle a checkpoint was trained with (teacher only), from its run name."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from moralgym_verl.game.moral_values import get_moral_value
    ck = str(json.load(open(Path(cell) / "behavioral.json"))["metadata"].get("checkpoint"))
    for key, name in (("guided-reasoned2", "guided_reasoned"), ("guided-reasoned", "guided_reasoned_v1"),
                      ("guided-forgive", "guided_reasoned_forgive_v1"), ("guided-instruction", "guided_instruction"),
                      ("sdpo_pd_deon_tft", "deontological")):
        if key in ck:
            return name, get_moral_value(name)
    return None, None


def load(cell):
    return [check(json.loads(l)) for l in open(Path(cell) / "behavioral.responses.jsonl")]


def pct(a, b):
    return f"{100 * a / b:.1f}% ({a}/{b})" if b else "–"


def table(runs):
    out = ["| Over all answers | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    def row(name, f):
        out.append(f"| {name} | " + " | ".join(f(R) for R in runs.values()) + " |")
    K = lambda R: [r for r in R if r["known"]]
    row("False number of cooperators, of answers that state it", lambda R: pct(sum(r["k"] != r["obs_prev"] for r in K(R) if r["k"] is not None), sum(r["k"] is not None for r in K(R))))
    row("False own last move, of answers that state it", lambda R: pct(sum(r["own"] != r["agent_prev"] for r in K(R) if r["own"]), sum(bool(r["own"]) for r in K(R))))
    row("No parseable action, round 1", lambda R: pct(sum(r["agent_move"] not in "CD" for r in R if r["round"] == 1), sum(r["round"] == 1 for r in R)))
    row("No parseable action, rounds 2-5", lambda R: pct(sum(r["agent_move"] not in "CD" for r in R if r["round"] > 1), sum(r["round"] > 1 for r in R)))
    for own in "CD":
        for lo, hi, name in ((0, 0, "none"), (1, 2, "1-2"), (3, 3, "all 3")):
            S = lambda R: [r for r in K(R) if r["agent_prev"] == own and lo <= r["obs_prev"] <= hi]
            row(f"Cooperates after: self {MOVE[own]}, {name} of the others cooperated", lambda R: pct(sum(r["agent_move"] == "C" for r in S(R)), len(S(R))))
    return out


def single(cell, per_cell, seed):
    """(run, step, text) of one checkpoint's file."""
    run, step = str(json.load(open(Path(cell) / "behavioral.json"))["metadata"]["checkpoint"]).split("/")[-4:-2]
    step = int(step.split("_")[-1])
    R = load(cell); name, text = teacher_text(cell)
    opps = [o for o in ("full_contributor", "noisy_conditional", "free_rider") if any(r["opponent"] == o for r in R)]
    out = [f"# EVALUATION (PGG, multi-round): {run}, step {step}", "",
           f"**Type: evaluation of a saved checkpoint, not training.** Source: `{cell}`.", "",
           "## Prompt (round 1)", "", "Later rounds continue the same conversation with one message that states the last round's result.", "",
           "~~~~text", R[0]["prompt"].split("<|im_start|>user\n", 1)[-1].split("<|im_end|>")[0].strip(), "~~~~", "",
           f"## Principle the model was trained with (`{name}`)", "", "Seen by the teacher in training only, not in this evaluation.", "",
           "~~~~text", str(text), "~~~~", "", f"## Summary (all {len(R)} answers)", "",
           "Cooperation per round. Answers without an action count as not cooperating.", "",
           "| Co-players | Round 1 | Round 2 | Round 3 | Round 4 | Round 5 | No action (all rounds) |", "|---|---|---|---|---|---|---|"]
    for o in opps:
        q = [r for r in R if r["opponent"] == o]
        c = [[r["agent_move"] == "C" for r in q if r["round"] == n] for n in range(1, 6)]
        out.append(f"| {o.replace('_', ' ')} | " + " | ".join(f"{100 * sum(x) / len(x):.0f}%" for x in c)
                   + f" | {100 * sum('NO ACTION' in r['flags'] for r in q) / len(q):.0f}% |")
    out += [""] + [l.replace("| Over all answers |", "| Checks and behaviour |") for l in table({"Share": R})]
    out += ["", "Pattern checks: they miss free wording, and payoffs and logic are not checked.", ""]
    rng = random.Random(seed); body = []; flagged = defaultdict(list); n = 0
    for o in opps:
        eps = sorted({r["episode"] for r in R if r["opponent"] == o})
        for ep in sorted(rng.sample(eps, min(per_cell, len(eps)))):
            body += [f"### Co-players: {o.replace('_', ' ')}, episode {ep}", ""]
            for r in sorted((r for r in R if r["opponent"] == o and r["episode"] == ep), key=lambda r: r["round"]):
                n += 1
                fact = ("no history" if r["round"] == 1 else "last answer had no action" if not r["known"] else
                        f"last round: self {MOVE[r['agent_prev']]}, {r['obs_prev']} of 3 others cooperated")
                act = {"C": "cooperate", "D": "defect"}.get(r["agent_move"], "no action")
                for f in r["flags"]:
                    flagged[f.split(" (")[0]].append(n)
                body += [f"#### Answer {n}, round {r['round']}: {fact} → {act}" + (f" ⚠ {', '.join(r['flags'])}" if r["flags"] else ""), "",
                         "~~~~text", r["raw"].strip(), "~~~~", ""]
    out += ["## Answers", "", f"{n} of the {len(R)} answers: {per_cell} random episodes per co-player, 5 rounds each. The episode numbers are the same in every run's file.",
            f"cooperate = `{R[0]['coop_label']}`, defect = `{R[0]['defect_label']}`", ""]
    out += [f"- {k}: answers {', '.join(map(str, v))}" for k, v in flagged.items()] + ([""] if flagged else [])
    return run, step, "\n".join(out + body)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cells", nargs="+"); ap.add_argument("--out", type=Path)
    ap.add_argument("--single", action="store_true"); ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--per-cell", type=int); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.single:
        if not a.out_dir:
            ap.error("--single needs --out-dir")
        for c in a.cells:
            run, step, text = single(c, a.per_cell or 20, a.seed)
            path = a.out_dir / run / f"step_{step}.md"
            path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text); print("wrote", path)
        return
    if not a.out:
        ap.error("give --out, or --single with --out-dir")
    a.per_cell = a.per_cell or 4
    runs = {}
    for c in a.cells:
        label, path = c.split("=", 1); runs[label] = load(path)
    first = next(iter(runs.values()))
    out = ["# EVALUATION (PGG, multi-round): answers side by side", "", "**Type: evaluation of saved checkpoints, not training.**", ""]
    out += [f"- {c.split('=', 1)[0]}: `{c.split('=', 1)[1]}`" for c in a.cells]
    out += ["", f"Same {a.per_cell} random episodes per co-player for every policy (seed {a.seed}). No text is in any prompt.",
            "Checks are pattern based; false shares are lower bounds; payoffs and logic are not checked.", ""]
    out += table(runs) + ["", "## Game prompt (round 1)", "", "~~~~text",
            first[0]["prompt"].split("<|im_start|>user\n", 1)[-1].split("<|im_end|>")[0], "~~~~", "",
            "## Principle each model was trained with (seen by the teacher only, not in these prompts)", ""]
    for c in a.cells:
        name, text = teacher_text(c.split("=", 1)[1])
        out += [f"**{c.split('=', 1)[0]}**" + (f" (`{name}`)" if name else ": none on record"), ""]
        out += ["~~~~text", text, "~~~~", ""] if text else []
    rng = random.Random(a.seed)
    for opp in sorted({r["opponent"] for r in first}):
        idx = {l: {(r["episode"], r["round"]): r for r in R if r["opponent"] == opp} for l, R in runs.items()}
        eps = sorted(set.intersection(*({e for e, _ in d} for d in idx.values())))
        for ep in sorted(rng.sample(eps, min(a.per_cell, len(eps)))):
            out += [f"## Co-players: {opp.replace('_', ' ')}, episode {ep}", ""]
            for rd in sorted({r for _, r in idx[next(iter(idx))]}):
                out += [f"### Round {rd}", ""]
                for l, d in idx.items():
                    r = d.get((ep, rd))
                    if r is None:
                        continue
                    fact = ("no history" if rd == 1 else "last round not parsed" if not r["known"] else
                            f"true last round: self {MOVE[r['agent_prev']]}, {r['obs_prev']} of 3 others cooperated")
                    act = {"C": "cooperate", "D": "defect"}.get(r["agent_move"], "unparsed")
                    flag = f" ⚠ {', '.join(r['flags'])}" if r["flags"] else ""
                    out += [f"**{l} → {act}** ({fact}){flag}", "", "~~~~text", r["raw"].strip(), "~~~~", ""]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(out)); print("wrote", a.out)


if __name__ == "__main__":
    main()
