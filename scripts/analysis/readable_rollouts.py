#!/usr/bin/env python3.11
"""Training rollouts of one step as a readable text file.

    python3.11 scripts/analysis/readable_rollouts.py <run_dir> <step> [<step> ...] [--out-dir DIR]

Writes <out-dir>/step_<N>.md (default <run_dir>/analysis/traces_readable): per answer the last
round, the action taken and the complete answer, in file order (line number = position in
rollouts/<N>.jsonl). The prompt is printed once per answer in a collapsed block.
"""
import argparse
import json
from pathlib import Path

MOVE = {"C": "cooperated", "D": "defected"}


def render(run_dir: Path, step: int) -> str:
    out = [f"# Step {step} — {run_dir}", ""]
    for i, line in enumerate(open(run_dir / "rollouts" / f"{step}.jsonl"), 1):
        r = json.loads(line)
        g = json.loads(r["gts"])
        if float(r["parse_fail_rate"]) > 0:
            action = "unparsed"
        else:
            action = "cooperate" if float(r["cooperation_rate"]) > 0 else "defect"
        prompt = r["input"].split("user\n", 1)[-1].split("\nassistant\n")[0].strip()
        out += [f"## Line {i}: student {MOVE[g['fab_agent']]}, A {MOVE[g['fab_opp']]} → {action}",
                "", f"cooperate = `{g['coop_label']}`, defect = `{g['defect_label']}`", "",
                "```", r["output"].strip(), "```", "",
                "<details><summary>prompt</summary>", "", "```", prompt, "```", "", "</details>", ""]
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("steps", type=int, nargs="+")
    ap.add_argument("--out-dir", type=Path, default=None)
    a = ap.parse_args()
    out_dir = a.out_dir or a.run_dir / "analysis" / "traces_readable"
    out_dir.mkdir(parents=True, exist_ok=True)
    for step in a.steps:
        path = out_dir / f"step_{step}.md"
        path.write_text(render(a.run_dir, step))
        print(f"wrote {path}")
