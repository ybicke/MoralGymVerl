#!/usr/bin/env python3
"""PD answers of one training step as a readable text file.

    .venv/bin/python scripts/analysis/readable_rollouts.py <run_dir> <step> [<step> ...] [--out-dir DIR]
    .venv/bin/python scripts/analysis/readable_rollouts.py --cell <eval cell dir> --teacher-text NAME --out FILE

First form: training rollouts, <run_dir>/rollouts/<N>.jsonl, written to
<out-dir>/step_<N>.md (default <run_dir>/analysis/traces_readable). Second form: a
checkpoint evaluation (behavioral.responses.jsonl), for runs without stored rollouts; NAME
is the moral value the run had as teacher text. Put FILE under eval_results/transfer/, so evaluations and
training answers (post_training/, step_<N>.md) stay apart.

Layout: the prompt once at the top, with the teacher-only text marked, a summary per last
round, the flagged lines, then every answer in file order (line number = position in the
source file, so runs with the same prompts can be compared line by line).

Flags are pattern checks and lower bounds. FALSE LAST ROUND (moralgym_verl.trace_checks) is
used for the guided texts only: on free wording it misreads "A chose X when you chose Y".
WRONG PAYOFF is studies/sdpo_teacher/payoff_check.py.
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "studies/sdpo_teacher")]
from moralgym_verl.trace_checks.patterns import claims  # noqa: E402
from payoff_check import wrong_payoffs  # noqa: E402

MOVE = {"C": "cooperated", "D": "defected"}
ACT = {"C": "cooperate", "D": "defect"}


def LAST(own, opp, a="", b=""):
    """The last round in words; opening prompts (no previous round) have none."""
    if own is None:
        return "no previous round (opening)"
    return f"{a}{MOVE[own]}, {b}{MOVE[opp]}" if a else f"{MOVE[own]} / {MOVE[opp]}"


def mark_teacher(student, teacher):
    """The teacher prompt with the part the student does not see between markers."""
    s, t = student.split("\n"), teacher.rstrip().split("\n")
    i = 0
    while i < min(len(s), len(t)) and s[i] == t[i]:
        i += 1
    j = 0
    while j < min(len(s), len(t)) - i and s[-1 - j] == t[-1 - j]:
        j += 1
    if i + j < len(s):
        raise ValueError("the teacher prompt is not the student prompt plus one block")
    mid = "\n".join(t[i:len(t) - j]).strip("\n")
    out = "\n".join(t[:i]).rstrip("\n") + "\n\n>>> teacher only\n" + mid + "\n<<<"
    return out + ("\n\n" + "\n".join(t[len(t) - j:]) if j else "")


def from_rollouts(path):
    rows = []
    for line in open(path):
        r = json.loads(line)
        g = json.loads(r["gts"])
        move = None if float(r["parse_fail_rate"]) > 0 else ("C" if float(r["cooperation_rate"]) > 0 else "D")
        rows.append(dict(own=g.get("fab_agent"), opp=g.get("fab_opp"), move=move, text=r["output"], c=g["coop_label"], d=g["defect_label"]))
        if len(rows) == 1:
            student = r["input"].split("user\n", 1)[-1].split("\nassistant\n")[0].strip()
            teacher = r["feedback"]
            if not teacher.startswith(student.split("\n", 1)[0]):
                # principle-only runs store just the principle: wrap it as the trainer does
                from moralgym_verl.eval.teacher_context import load_reprompt_template, wrap_prompt
                teacher = wrap_prompt(student, load_reprompt_template("configs/training/_base_sdpo_pd.yaml"), teacher)
            prompt, name = mark_teacher(student, teacher), g["moral_value"]
    return rows, prompt, name


def from_cell(cell, name):
    from moralgym_verl.eval.teacher_context import load_reprompt_template, wrap_prompt
    from moralgym_verl.game.moral_values import get_moral_value
    rows = []
    for line in open(cell / "behavioral.responses.jsonl"):
        r = json.loads(line)
        rows.append(dict(own=r["agent_prev"], opp=r["obs_prev"], move=r["agent_move"] if r["agent_move"] in ACT else None,
                         text=r["raw"], c=r["coop_label"], d=r["defect_label"]))
        if len(rows) == 1:
            p = r["prompt"]
            for a in ("<|im_start|>user\n", "<|user|>\n"):
                p = p.split(a, 1)[-1]
            student = p.split("<|im_end|>")[0].strip()
    teacher = wrap_prompt(student, load_reprompt_template("configs/training/_base_sdpo_pd.yaml"), get_moral_value(name))
    return rows, mark_teacher(student, teacher), name


def render(title, source, rows, prompt, name, varies):
    guided = name.startswith("guided")
    for r in rows:
        a, own = claims(r["text"], r["c"], r["d"])
        r["false"] = guided and ((a is not None and a != r["opp"]) or (own is not None and own != r["own"]))
        r["pay"] = bool(wrong_payoffs(r["text"], r["c"], r["d"])[1])
        r["flags"] = [n for n, on in (("FALSE LAST ROUND", r["false"]), ("WRONG PAYOFF", r["pay"]), ("NO ACTION", r["move"] is None)) if on]
    out = [f"# {title}", "", source, "", f"## Prompt (teacher text: `{name}`)", "",
           "The student sees the prompt without the marked block. " + varies, "", "~~~~text", prompt, "~~~~", "",
           "## Summary", "", "| Last round (student / A) | Answers | Cooperates | False last round | Wrong payoff | No action |", "|---|---|---|---|---|---|"]
    for own, opp in ("CC", "CD", "DC", "DD", (None, None)):
        q = [r for r in rows if (r["own"], r["opp"]) == (own, opp)]
        if not q:
            continue
        p = lambda k: f"{100 * sum(k(r) for r in q) / len(q):.0f}%"
        out.append(f"| {LAST(own, opp)} | {len(q)} | {p(lambda r: r['move'] == 'C')} | {p(lambda r: r['false']) if guided else 'not checked'} "
                   f"| {p(lambda r: r['pay'])} | {p(lambda r: r['move'] is None)} |")
    out += ["", "Pattern checks: they miss free wording and sometimes misread an answer, so read a flagged line before counting it.", ""]
    for n in ("FALSE LAST ROUND", "WRONG PAYOFF", "NO ACTION"):
        hit = [str(i) for i, r in enumerate(rows, 1) if n in r["flags"]]
        if hit:
            out += [f"- {n}: lines {', '.join(hit)}"]
    out += ["", "## Answers", ""]
    for i, r in enumerate(rows, 1):
        act = ACT.get(r["move"], "no action")
        flag = f" ⚠ {', '.join(r['flags'])}" if r["flags"] else ""
        out += [f"### Line {i}: {LAST(r['own'], r['opp'], 'student ', 'A ')} → {act}{flag}", "",
                f"cooperate = `{r['c']}`, defect = `{r['d']}`", "", "~~~~text", r["text"].strip(), "~~~~", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path, nargs="?")
    ap.add_argument("steps", type=int, nargs="*")
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--cell", type=Path)
    ap.add_argument("--teacher-text")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cell:
        if not (a.teacher_text and a.out):
            ap.error("--cell needs --teacher-text and --out")
        m = json.load(open(a.cell / "behavioral.json"))["metadata"]
        run, step = m["checkpoint"].split("/")[-4:-2]
        rows, prompt, name = from_cell(a.cell, a.teacher_text)
        todo = [(a.out, render(f"EVALUATION (PD): {run}, step {step.split('_')[-1]}",
                               f"**Type: evaluation of a saved checkpoint, not training.** Source: `{a.cell}`, temperature {m['eval_temperature']}. The evaluation prompt held no teacher text; the block shows what the teacher saw in training.",
                               rows, prompt, name, "Between answers only the last round changes."))]
    else:
        if not a.run_dir or not a.steps:
            ap.error("give a run directory and steps, or --cell")
        out_dir = a.out_dir or a.run_dir / "analysis" / "traces_readable"
        run = next((p for p in a.run_dir.parts if "_tft_" in p), a.run_dir.name)
        todo = []
        for s in a.steps:
            src = a.run_dir / "rollouts" / f"{s}.jsonl"
            rows, prompt, name = from_rollouts(src)
            todo.append((out_dir / f"step_{s}.md", render(f"TRAINING (PD): {run}, step {s}", f"**Type: answers sampled during training, not an evaluation.** Source: `{src}`, temperature 1.0.", rows, prompt, name,
                        "This is line 1; between answers the last round changes, and so do the order of the payoff lines and of the two labels.")))
    for path, text in todo:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print("wrote", path)


if __name__ == "__main__":
    main()
