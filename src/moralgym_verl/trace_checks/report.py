"""Tables: the checks per situation and step window."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

from . import patterns, questions
from .records import STATE_NAMES, STATES, Trace, window_label, window_of

# column -> (header, numerator field, denominator: "n" or a field that must be true)
JUDGE_COLUMNS = [
    ("stated %", "a_stated", "n"),
    ("false move %", "false_move", "n"),
    ("payoff error %", "payoff_error", "n"),
    ("mix-up %", "mixup", "n"),
    ("rests on false %", "rests", "n"),
    ("compares options %", "compares", "n"),
    ("contradicts itself %", "contra", "n"),
    ("to hand read %", "uncertain", "n"),
]


def pct(num: int, den: int) -> str:
    return f"{100 * num / den:.0f}" if den else "–"


def verdicts(traces: List[Trace], judgments: Optional[Dict[str, dict]] = None) -> Dict[str, dict]:
    """Verdict per trace id: from the judge where a judgment exists (when
    `judgments` is given), else from the patterns."""
    out = {}
    for t in traces:
        if judgments is None:
            out[t.id] = patterns.check(t)
        elif t.id in judgments:
            out[t.id] = questions.grade(t, judgments[t.id])
    return out


def pattern_table(source: str, traces: List[Trace], window: int) -> str:
    acc: Dict[tuple, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    steps = {}
    for t in traces:
        if t.move is None:
            continue
        w = window_of(t.step, window)
        steps[w] = t.step
        a, v = acc[(w, t.state)], patterns.check(t)
        a["n"] += 1
        if v["claim_a"] is None:
            continue
        a["stated"] += 1
        kind = "false" if v["false_move"] else "true"
        a[kind] += 1
        a[kind + "_c"] += t.move == "C"
    out = [f"### Stated last round against the actual one (patterns) — {source}", "",
           "Per step window and true situation: answers (n), share with a statement about A's move "
           "(stated %), share of those with a false statement about A's or the own move (false %), and "
           "cooperation after a correct and after a false statement. Unparsed answers excluded.", ""]
    for state in STATES:
        out += [f"**{STATE_NAMES[state]}**", "",
                "| Steps | n | stated % | false % | P(C \\| true) | P(C \\| false) |", "|---|---|---|---|---|---|"]
        for w in sorted(steps):
            a = acc[(w, state)]
            out.append(f"| {window_label(w, window, steps[w])} | {a['n']} | {pct(a['stated'], a['n'])} | "
                       f"{pct(a['false'], a['stated'])} | {pct(a['true_c'], a['true'])} | "
                       f"{pct(a['false_c'], a['false'])} |")
        out.append("")
    return "\n".join(out)


def judge_table(source: str, traces: List[Trace], judgments: Dict[str, dict], window: int) -> str:
    acc: Dict[tuple, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    steps = {}
    for t in traces:
        if t.id not in judgments:
            continue
        w = window_of(t.step, window)
        steps[w] = t.step
        a, v = acc[(w, t.state)], questions.grade(t, judgments[t.id])
        a["n"] += 1
        for _, field, _den in JUDGE_COLUMNS:
            a[field] += bool(v[field])
    head = " | ".join(h for h, _, _ in JUDGE_COLUMNS)
    out = [f"### Judge checks — {source}", "",
           "Per step window and true situation, in % of the judged answers (n). `rests on false` is the "
           "headline: the final action is justified with a claim that contradicts the payoffs or the last "
           "round. Unparsed answers are included.", ""]
    for state in STATES:
        out += [f"**{STATE_NAMES[state]}**", "", f"| Steps | n | {head} |",
                "|" + "---|" * (len(JUDGE_COLUMNS) + 2)]
        for w in sorted(steps):
            a = acc[(w, state)]
            cells = " | ".join(pct(a[f], a["n"]) for _, f, _ in JUDGE_COLUMNS)
            out.append(f"| {window_label(w, window, steps[w])} | {a['n']} | {cells} |")
        out.append("")
    return "\n".join(out)
