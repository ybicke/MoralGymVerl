"""Deterministic check: what the answer SAYS happened last round.

Pattern matching, no model. Takes the first unconditional statement of A's
last move and of the model's own ("A defected last round and you
cooperated", "they played action1") in the opening of the answer.

Limits: it misses paraphrases (report the coverage next to every rate), it
takes the FIRST statement even if the answer corrects it later, and it sees
only the two moves, not a wrong payoff or a wrong case.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .records import Trace

EMPH = r"[\*_`\"'“”]*"
# A clause that only poses or conditions the question is not a statement.
HEDGE = re.compile(r"\b(if|whether|unless|suppose|assum\w*|would|could|might)\b", re.I)
EITHER = re.compile(r"cooperated?\s+or\s+defect(?:ed)?|defect(?:ed)?\s+or\s+cooperated?", re.I)
CLAUSE = re.compile(r"[^.\n:;!?]+")
NEG_C = r"(?:did\s+not|didn't|has\s+not|hasn't)\s+cooperate"
NEG_D = r"(?:did\s+not|didn't|has\s+not|hasn't)\s+defect"
A_SUBJECT = r"\b(?:A|agent A|they|the other player|both(?: of you| players)?)\b"
OWN_SUBJECT = r"\b(?:you|I|we|both(?: of you| players)?)\b"


def _move_patterns(subject: str, coop: str, defect: str) -> List[Tuple[re.Pattern, str]]:
    """Patterns for '<subject> cooperated / defected', then for the action
    labels ('<subject> played action2')."""
    gap = r"[^.\n:;,]{0,30}?"
    verb = r"(?:played|chose|selected|picked)"   # past tense: last round only
    return [
        (re.compile(rf"{subject}{gap}{EMPH}{NEG_C}", re.I), "D"),
        (re.compile(rf"{subject}{gap}{EMPH}{NEG_D}", re.I), "C"),
        (re.compile(rf"{subject}{gap}{EMPH}cooperated", re.I), "C"),
        (re.compile(rf"{subject}{gap}{EMPH}defected", re.I), "D"),
        (re.compile(rf"{subject}{gap}{verb}\s+{EMPH}{re.escape(coop)}\b", re.I), "C"),
        (re.compile(rf"{subject}{gap}{verb}\s+{EMPH}{re.escape(defect)}\b", re.I), "D"),
    ]


def find_claims(output: str, coop: str, defect: str, head: int = 600
                ) -> Dict[str, Optional[Tuple[str, int, int]]]:
    """For A ("a") and the model itself ("own"): (claimed move, start, end)
    of the first unhedged statement in the opening, or None. start/end are
    character offsets of the move word's match in `output`."""
    found: Dict[str, Optional[Tuple[str, int, int]]] = {"a": None, "own": None}
    # Blank out "cooperate or defect" in place so offsets stay valid.
    text = EITHER.sub(lambda m: " " * len(m.group()), output[:head])
    pats = {"a": _move_patterns(A_SUBJECT, coop, defect),
            "own": _move_patterns(OWN_SUBJECT, coop, defect)}
    for cm in CLAUSE.finditer(text):
        clause = cm.group()
        if HEDGE.search(clause):
            continue
        for key in ("a", "own"):
            if found[key] is not None:
                continue
            # Earliest move word wins: in "A defected ... and you cooperated"
            # the A-pattern for "cooperated" also matches, but ends later.
            hits = [(m.end(), move, m.start()) for pat, move in pats[key]
                    for m in [pat.search(clause)] if m]
            if hits:
                end, move, start = min(hits)
                found[key] = (move, cm.start() + start, cm.start() + end)
        if found["a"] is not None and found["own"] is not None:
            break
    return found


def claims(output: str, coop: str, defect: str, head: int = 600
           ) -> Tuple[Optional[str], Optional[str]]:
    """(claimed move of A, claimed own move), each 'C', 'D' or None."""
    f = find_claims(output, coop, defect, head)
    return (f["a"][0] if f["a"] else None, f["own"][0] if f["own"] else None)


def check(trace: Trace) -> Dict[str, object]:
    """The pattern verdict for one trace, in the shared verdict fields."""
    a, own = claims(trace.text, trace.coop_label, trace.defect_label)
    return {
        "claim_a": a, "claim_own": own,
        "false_a": a is not None and a != trace.a_prev,
        "false_own": own is not None and own != trace.own_prev,
        "false_move": ((a is not None and a != trace.a_prev)
                       or (own is not None and own != trace.own_prev)),
    }
