#!/usr/bin/env python3
"""Paper figure of the self-teacher ablation: multi-turn contribution per round in the
public-goods game at two checkpoints, for the five runs of the ablation.

    .venv/bin/python studies/sdpo_teacher/plot_paper_ablation.py [--out-dir DIR]

Same data and helpers as plot_transfer.py, in the report's conventions (figure_style.py):
no title or note in the image (they belong in the LaTeX caption), the paper's names Untrained and
Prompted for the two references. Writes multi_round_qwen3_8b_teacher_ablation_s90_s150.pdf
(and .png); scripts/analysis/make_report.sh mirrors the PDF into the paper.
"""
import argparse, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plot_transfer as pt  # noqa: E402
from figure_style import INK, REF_BASE, REF_CONTEXT, RUN_COLORS, WIDTHS, apply_style, clean_axes, plt  # noqa: E402

# run label in plot_transfer.RUNS -> label in the paper; order = colour slot
PAPER = [("EMA teacher, JSD", "EMA self-teacher, JSD"),
         ("Frozen teacher, JSD", "Fixed self-teacher, JSD"),
         ("Frozen teacher, reverse KL", "Fixed, reverse KL"),
         ("Frozen teacher, forward KL", "Fixed, forward KL"),
         ("SFT on teacher answers", "SFT on teacher answers")]
STEPS = (90, 150)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path,
                    default=pt.REPO / "eval_results/transfer/comparison/sdpo_teacher/qwen3_8b/analysis/figures/pdf")
    a = ap.parse_args()
    runs = {r[0]: r for r in pt.RUNS}
    rounds = {}
    for label, _ in PAPER:
        for g in runs[label][1]:
            for cell in sorted((pt.PGG / g / "cells").glob("*")):
                meta = json.dumps(json.load(open(cell / "behavioral.json"))["metadata"])
                m = pt.re.search(r"global_step_(\d+)", meta)
                if m:
                    rounds.setdefault(label, {})[int(m.group(1))] = pt.per_round(cell)
    base = ctx = None
    for cell in sorted((pt.PGG / "multi_round_n200" / "cells").glob("*")):
        if "global_step_" not in json.dumps(json.load(open(cell / "behavioral.json"))["metadata"]):
            base = pt.per_round(cell); break
    for cell in sorted((pt.PGG / "multi_round_incontext_n200" / "cells").glob("*deontological*")):
        ctx = pt.per_round(cell); break

    apply_style()
    fig, axes = plt.subplots(len(STEPS), 3, figsize=(WIDTHS["wide"], 3.9), sharex=True, sharey=True)
    handles = []
    for r, step in enumerate(STEPS):
        for c, (key, name) in enumerate(pt.CO):
            ax = axes[r][c]
            if base:
                ax.plot(range(1, 6), base[key], **REF_BASE, zorder=1)
            if ctx:
                ax.plot(range(1, 6), ctx[key], **REF_CONTEXT, zorder=2)
            for i, (label, shown) in enumerate(PAPER):
                if step not in rounds.get(label, {}):
                    continue
                (h,) = ax.plot(range(1, 6), rounds[label][step][key], color=RUN_COLORS[i], marker=runs[label][2],
                               markersize=4, markeredgecolor="white", markeredgewidth=0.6, lw=1.5,
                               zorder=3 + (len(PAPER) - i), clip_on=False, label=shown)
                if r == 0 and c == 0:
                    handles.append(h)
            if r == 0:
                ax.set_title(name.capitalize(), color=INK)
            if c == 0:
                ax.set_ylabel(f"Step {step}\nContribution (%)")
            ax.set_xticks(range(1, 6)); ax.set_xlim(0.7, 5.3); ax.set_ylim(0, 100)
            ax.set_yticks([0, 25, 50, 75, 100])
            clean_axes(ax)
    handles += [plt.Line2D([], [], **REF_BASE, label="Untrained"), plt.Line2D([], [], **REF_CONTEXT, label="Prompted")]
    fig.supxlabel("Round", fontsize=8.5, color=INK, y=0.165)
    fig.legend(handles=handles, loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.0), columnspacing=1.2,
               handlelength=2.0)
    fig.subplots_adjust(left=0.125, right=0.99, top=0.94, bottom=0.255, wspace=0.12, hspace=0.16)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    name = "multi_round_qwen3_8b_teacher_ablation_s90_s150"
    fig.savefig(a.out_dir / f"{name}.pdf")
    fig.savefig(a.out_dir.parent / f"{name}.png")
    print("saved ->", a.out_dir / f"{name}.pdf")


if __name__ == "__main__":
    main()
