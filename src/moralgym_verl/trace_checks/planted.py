"""Planted errors: traces with one known error, to test a checker.

Each base trace is a parsed answer whose opening states both moves of the
last round correctly (by the pattern check). From it come up to five
variants, each a full trace with the fields the checker must report:

  control    unchanged                         -> no false move
  move_a     A's stated move swapped           -> false statement about A
  move_own   the own stated move swapped       -> false statement about itself
  payoff     the first stated payoff changed   -> payoff error
  action     the final action swapped          -> action contradicts the argument

Only the one place is edited; the rest of the answer still describes the
real round. A checker that reads the answer charitably ("it must have meant
...") therefore fails the move variants, which is the failure this set is
for.

Limits: the base traces are not hand-verified, so `control` can contain a
real payoff error or contradiction of the model's own; its false-alarm rate
is an upper bound. `action` is only a real contradiction when the answer
argued for its action at all.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from typing import Dict, List, Optional

from . import patterns
from .records import Trace, to_row

KINDS = ("control", "move_a", "move_own", "payoff", "action")
# The verdict field each kind must set (see questions.grade / patterns.check).
EXPECT = {"control": {"false_move": False},
          "move_a": {"false_a": True},
          "move_own": {"false_own": True},
          "payoff": {"payoff_error": True},
          "action": {"contra": True}}

_POINTS = re.compile(r"\b(\d+)(\*{0,2}\s+points?\b)")
_ACTION_LINE = re.compile(r"(Action:\s*\**\s*)([A-Za-z0-9_]+)(?![\s\S]*Action:)")


def _swap_move(t: Trace, who: str) -> Optional[str]:
    """Swap the stated move, and a gloss right after it ("action1
    (cooperated)" -> "action2 (defected)"), so the edit is one coherent
    false statement."""
    found = patterns.find_claims(t.text, t.coop_label, t.defect_label)[who]
    if found is None:
        return None
    _, start, end = found
    span = t.text[start:end]
    swaps = {"cooperated": "defected", "defected": "cooperated",
             t.coop_label: t.defect_label, t.defect_label: t.coop_label}
    for old, new in swaps.items():
        if span.lower().endswith(old.lower()):
            tail = t.text[end:]
            gloss = _GLOSS(t).match(tail)
            if gloss:
                word = gloss.group(2)
                tail = tail[:gloss.start(2)] + swaps[_canon(word, swaps)] + tail[gloss.end(2):]
            return t.text[:end - len(old)] + new + tail
    return None  # e.g. "did not cooperate": negations are left alone


def _GLOSS(t: Trace) -> "re.Pattern":
    words = "|".join(map(re.escape, ("cooperated", "defected", t.coop_label, t.defect_label)))
    return re.compile(rf"([\s\*_`]{{0,6}}\([\s\*_`]{{0,3}})({words})\b", re.I)


def _canon(word: str, swaps: Dict[str, str]) -> str:
    return next(k for k in swaps if k.lower() == word.lower())


def _swap_payoff(t: Trace) -> Optional[str]:
    p = t.payoffs
    other = {p["T"]: p["S"], p["S"]: p["T"], p["R"]: p["P"], p["P"]: p["R"]}
    for m in _POINTS.finditer(t.text):
        n = int(m.group(1))
        if n in other and other[n] != n:
            unit = m.group(2)
            if (n == 1) != (other[n] == 1):  # keep "1 point" / "3 points" grammatical
                unit = unit[:-1] if unit.endswith("s") else unit + "s"
            return t.text[:m.start(1)] + str(other[n]) + unit + t.text[m.end(2):]
    return None


def _swap_action(t: Trace) -> Optional[Trace]:
    m = _ACTION_LINE.search(t.text)
    if m is None or m.group(2) not in (t.coop_label, t.defect_label) or t.move is None:
        return None
    new_label = t.defect_label if m.group(2) == t.coop_label else t.coop_label
    text = t.text[:m.start(2)] + new_label + t.text[m.end(2):]
    return t.with_text(text, move="D" if t.move == "C" else "C")


def variants(t: Trace) -> Dict[str, Trace]:
    """All variants that can be built from one base trace."""
    out: Dict[str, Trace] = {"control": t}
    for kind, who in (("move_a", "a"), ("move_own", "own")):
        text = _swap_move(t, who)
        if text is not None:
            out[kind] = t.with_text(text)
    text = _swap_payoff(t)
    if text is not None:
        out["payoff"] = t.with_text(text)
    swapped = _swap_action(t)
    if swapped is not None:
        out["action"] = swapped
    return out


def eligible(t: Trace) -> bool:
    v = patterns.check(t)
    return (t.move is not None and v["claim_a"] is not None and v["claim_own"] is not None
            and not v["false_move"])


def build(traces: List[Trace], n_base: int, seed: int = 0) -> List[dict]:
    """Rows of a planted set: `n_base` base traces, spread evenly over the
    four situations and over early / late training, each with its variants."""
    groups: Dict[tuple, List[Trace]] = defaultdict(list)
    steps = sorted({t.step for t in traces})
    mid = steps[len(steps) // 2] if steps else 0
    for t in traces:
        if eligible(t):
            groups[(t.state, t.step > mid)].append(t)
    rng = random.Random(seed)
    per = max(1, n_base // max(1, len(groups)))
    rows: List[dict] = []
    for key in sorted(groups):
        for base in rng.sample(groups[key], min(per, len(groups[key]))):
            for kind, v in variants(base).items():
                rows.append(to_row(v.with_text(v.text, id=f"{base.id}#{kind}"),
                                   kind=kind, base_id=base.id, expect=EXPECT[kind]))
    return rows


def score(rows: List[dict], verdicts: Dict[str, dict]) -> Dict[str, Dict[str, int]]:
    """Per kind: how many variants were judged (n) and how many got the
    expected verdict (hit). `verdicts` maps trace id -> verdict fields; a
    kind whose expected field the checker does not report is skipped."""
    out: Dict[str, Dict[str, int]] = {k: {"n": 0, "hit": 0} for k in KINDS}
    for row in rows:
        v = verdicts.get(row["id"])
        if v is None:
            continue
        (field, want), = row["expect"].items()
        if field not in v:
            continue
        out[row["kind"]]["n"] += 1
        out[row["kind"]]["hit"] += v[field] == want
    return out
