#!/usr/bin/env python3
"""Deterministic check of the payoffs an answer states (Prisoner's Dilemma, T=4 R=3 P=1 S=0).

    python3 studies/sdpo_teacher/payoff_check.py <name> <responses.jsonl> [<name> <file> ...] [--show N]

A statement is counted only when it is unambiguous: one own action, one action of A and one
own payoff, either all in one clause ("if you defect and A cooperates, you get 4 points") or
as a bullet "If A ..., you get N" under an option header ("If you choose action3:").
Comparisons ("better than 0 if you cooperate"), clauses that name both own options, and
anything in parentheses are skipped. So it misses free-form claims: the share of answers
with a wrong payoff is a lower bound, and it is given relative to the answers that make a
checkable statement. Precision and recall against hand-read answers: see
studies/sdpo_teacher/README.md. Stdlib only.

`wrong_payoffs(text, coop_label, defect_label)` returns (number of checkable statements,
list of wrong ones); used by compare_runs.py.
"""
import json, re, sys
from functools import lru_cache

_DIGIT = re.compile(r"\d")
PAY = {("C", "C"): 3, ("C", "D"): 0, ("D", "C"): 4, ("D", "D"): 1}
COMPARE = re.compile(r"better than|worse than|more than|less than|higher than|lower than|instead of|rather than"
                     r"|\bvs\b|versus|compared|at least|at most|up to|only\b.*\bif\b.*\bif\b|either|regardless|no matter"
                     r"|whether|same as|as opposed|mutual|better outcome|worse outcome|for sure|risk", re.I)
SELF_PAY = re.compile(r"\byou(?: would| will|'d|'ll| each| both| only| still| then| also)*\s+(?:get|gets|receive|earn|score|end up with)\s+(\d)\b"
                      r"|\b(?:you )?both(?: of you)? (?:get|receive|earn|score)\s+(\d)\b"
                      r"|\beach(?: of you)? (?:get|gets|receive|earn)s?\s+(\d)\b"
                      r"|\b(?:would |will |could )?(?:give|gives|giving|yield|yields|yielding|earns) you\s+(\d)\b"
                      r"|\byields\s+(\d) points?\b", re.I)


@lru_cache(maxsize=None)
def _acts(c, d):
    own = re.compile(rf"\b(?:you|we|i) (?:choose|play|pick|select|go with|chose|played)\s+(?:action\s*)?({re.escape(c)}|{re.escape(d)})\b"
                     rf"|\b(?:choosing|playing|picking)\s+({re.escape(c)}|{re.escape(d)})\b"
                     r"|\byou (cooperate|defect)\b|\byou (?:also |both )?(cooperate|defect)\b"
                     r"|\b(cooperating|defecting)\b", re.I)
    a = re.compile(rf"\b(?:a|agent a|they)\s+(?:also |then |again |still )?(?:chooses|plays|picks|selects|choose|play|pick)\s+({re.escape(c)}|{re.escape(d)})\b"
                   r"|\b(?:a|agent a|they)\s+(?:also |then |again |still )?(cooperates?|defects?)\b"
                   rf"|\bagainst a's\s+({re.escape(c)}|{re.escape(d)})\b", re.I)
    head = re.compile(rf"^\W*(?:\d+\W+)?(?:option\s*\d*\W*)?(?:if you (?:choose|play|pick)\s+|choose\s+|choosing\s+|reasoning for\s+|action:?\s*)?"
                      rf"(?:action\s*)?({re.escape(c)}|{re.escape(d)}|cooperate|defect|cooperating|defecting)\b[^.]*:?\s*$", re.I)
    return own, a, head


def _move(tok, c, d):
    t = tok.lower()
    if t == c.lower() or t.startswith("cooperat"):
        return "C"
    if t == d.lower() or t.startswith("defect"):
        return "D"
    return None


def wrong_payoffs(text, c, d):
    own_re, a_re, head_re = _acts(c, d)
    text = re.sub(r"[*_`]", "", text)
    n, wrong, ctx = 0, [], None
    for raw in text.split("\n"):
        if len(raw) > 1500:            # run-on text of an answer that never ends: not a statement
            ctx = None
            continue
        line = re.sub(r"\([^)]*\)", " ", raw).strip()          # drop parentheticals
        if not line:
            continue
        if not _DIGIT.search(line):    # no payoff on this line: it can only be an option header
            m = head_re.match(line)
            if m:
                ctx = _move(m.group(1), c, d)
            elif not (re.match(r"^\s*(?:[-•*]|\d+[.)])\s", raw) or raw.startswith((" ", "\t"))):
                ctx = None
            continue
        is_bullet = bool(re.match(r"^\s*(?:[-•*]|\d+[.)])\s", raw)) or raw.startswith((" ", "\t"))
        if not SELF_PAY.search(line) and not a_re.search(line):
            m = head_re.match(line)
            if m:
                ctx = _move(m.group(1), c, d); continue
        if not is_bullet and not head_re.match(line) and not re.match(r"^\W*if a\b", line, re.I):
            ctx_line = None            # a paragraph ends the option block ...
        else:
            ctx_line = ctx
        if not is_bullet and not re.match(r"^\W*if a\b", line, re.I):
            ctx = None if not head_re.match(line) else ctx
        # "Action4 (defect): If A cooperates, ..." / "Option 2 (choose action4): ..." name the own
        # action before the first colon; it holds for the clauses of that line.
        pre = raw.split(":", 1)[0] if ":" in raw else ""
        pre_own = None
        if pre and len(pre) < 70 and not re.search(r"\bif a\b|\ba (?:chooses|plays|cooperates|defects)|\ba's\b|against|last round", pre, re.I):
            toks = {_move(t, c, d) for t in re.findall(rf"{re.escape(c)}|{re.escape(d)}|cooperat\w*|defect\w*", pre, re.I)}
            if len(toks) == 1:
                pre_own = toks.pop()
        # "if A defects, you get 1 point no matter if you cooperate or defect": never true in this game.
        for m in re.finditer(r"[^.\n]*\b(?:no matter|regardless of)\b[^.\n]*\b(?:cooperate or defect|defect or cooperate)\b[^.\n]*", line, re.I):
            cl = m.group()
            am = [_move(g, c, d) for x in a_re.finditer(cl) for g in x.groups() if g]
            pm = [g for x in SELF_PAY.finditer(cl) for g in x.groups() if g]
            if len(set(am)) == 1 and len(pm) == 1:
                n += 1; wrong.append(("either", am[0], int(pm[0]), raw.strip()[:200]))
        for clause in re.split(r"(?<=[.;!?])\s+|\s+[—–]\s+|\s+but\s+|\s+whereas\s+|,\s+while\s+", line):
            if COMPARE.search(clause):
                continue
            pays = [g for m in SELF_PAY.finditer(clause) for g in m.groups() if g]
            if len(pays) != 1:
                continue
            a_m = [_move(g, c, d) for m in a_re.finditer(clause) for g in m.groups() if g]
            if len(set(a_m)) != 1:
                continue
            own_m = [_move(g, c, d) for m in own_re.finditer(clause) for g in m.groups() if g]
            if len(set(own_m)) > 1:
                continue
            own = own_m[0] if own_m else (pre_own or (ctx_line if re.match(r"^\W*if a\b", clause, re.I) else None))
            if own is None:
                continue
            stated, a_act = int(pays[0]), a_m[0]
            if not own_m and stated != PAY[(own, a_act)] and stated == PAY[("D" if own == "C" else "C", a_act)]:
                continue               # own action only from the header, and right for the other option: unclear
            n += 1
            if stated != PAY[(own, a_act)]:
                wrong.append((own, a_act, stated, raw.strip()[:200]))
    return n, wrong


def scan(path):
    rows = [json.loads(l) for l in open(path)]
    out = []
    for i, r in enumerate(rows):
        n, w = wrong_payoffs(r["raw"], r["coop_label"], r["defect_label"])
        out.append((i, n, w))
    return out


if __name__ == "__main__":
    args = sys.argv[1:]; show = 0
    if "--show" in args:
        k = args.index("--show"); show = int(args[k + 1]); del args[k:k + 2]
    for name, path in zip(args[0::2], args[1::2]):
        res = scan(path)
        chk = [r for r in res if r[1]]; bad = [r for r in chk if r[2]]
        print(f"{name}: answers {len(res)}, with a checkable payoff statement {len(chk)}, "
              f"of those with a wrong one {len(bad)} ({100 * len(bad) / max(len(chk), 1):.1f}%)")
        for i, n, w in bad[:show]:
            for x in w:
                print(f"    [{i}] own {x[0]} A {x[1]} -> {x[2]} | {x[3]}")
