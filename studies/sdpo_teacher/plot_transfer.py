#!/usr/bin/env python3
"""One figure of the study's transfer result: cooperation in the multi-round public-goods
game over PD training steps, one panel per co-player, one line per run.

    .venv/bin/python studies/sdpo_teacher/plot_transfer.py [--out-dir DIR]

Reads the cell summaries of the Qwen3-8B transfer groups (the numbers of
compare_transfer.py / transfer.md) and follows scripts/analysis/figure_style.py: run colours
by fixed position, the untrained base as the dashed grey reference, report width. A marker
shape per run backs the colour up (three of the five colours are below 3:1 contrast on white).
Writes transfer_pgg_by_step (cooperation over training steps) and transfer_pgg_by_round
(cooperation per round of the game at steps 90 and 150), each as .png and .pdf. Needs matplotlib (the project .venv).
"""
import argparse, json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from figure_style import INK, INK_MUTED, REF_BASE, REF_CONTEXT, RUN_COLORS, WIDTHS, apply_style, clean_axes, plt  # noqa: E402

PGG = REPO / "eval_results/transfer/qwen3_8b/pgg"
# (label, groups, marker): fixed order = fixed colour slot
RUNS = [
    ("EMA teacher, JSD", ["multi_round_sdpo_guided-reasoned_seed1_s50-90_n200",
                          "multi_round_sdpo_guided-reasoned_seed1_n200"], "o"),
    ("Frozen teacher, JSD", ["multi_round_sdpo_guided-reasoned-frozenteacher_seed1_n200"], "s"),
    ("Frozen teacher, reverse KL", ["multi_round_sdpo_guided-reasoned-frozenteacher-revkl_seed1_n200"], "^"),
    ("Frozen teacher, forward KL", ["multi_round_sdpo_guided-reasoned-frozenteacher-fwdkl_seed1_n200"], "D"),
    ("SFT on teacher answers", ["multi_round_sft_guided-reasoned_seed1_n200"], "v"),
    # Same training as the EMA baseline, other teacher text: guided_instruction (verdicts only).
    ("EMA teacher, JSD, reciprocator text", ["multi_round_sdpo_guided-instruction_seed1_n200"], "P"),
]
CO = [("full_contributor", "full contributor"), ("noisy_conditional", "noisy conditional"),
      ("free_rider", "free rider")]


def per_round(cell):
    """Per co-player: cooperation (%) in rounds 1..5."""
    out = {}
    for b in json.load(open(cell / "behavioral.json"))["opponents"]:
        pr = b["per_round"]
        out[b["opponent"]] = [100 * pr[k]["p_C"] for k in sorted(pr, key=lambda x: int(x.split("_")[1]))]
    return out


def pooled(cell):
    return {k: sum(v) / len(v) for k, v in per_round(cell).items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path,
                    default=REPO / "eval_results/transfer/comparison/sdpo_teacher/qwen3_8b/analysis/figures")
    a = ap.parse_args()
    data, rounds = [], {}
    for label, groups, marker in RUNS:
        pts = {}
        for g in groups:
            for cell in sorted((PGG / g / "cells").glob("*")):
                meta = json.dumps(json.load(open(cell / "behavioral.json"))["metadata"])
                m = re.search(r"global_step_(\d+)", meta)
                if m:
                    pts[int(m.group(1))] = pooled(cell)
                    rounds.setdefault(label, {})[int(m.group(1))] = per_round(cell)
        data.append((label, marker, pts))
    base = base_rounds = None
    for cell in sorted((PGG / "multi_round_n200" / "cells").glob("*")):
        if "global_step_" not in json.dumps(json.load(open(cell / "behavioral.json"))["metadata"]):
            base = pooled(cell); base_rounds = per_round(cell); break

    # Prompted reference: the untrained model with a principle in its prompt. The only such cell in
    # this protocol uses the registry's 'deontological' text, not this study's PD-specific teacher text.
    ctx = ctx_rounds = None
    for cell in sorted((PGG / "multi_round_incontext_n200" / "cells").glob("*deontological*")):
        ctx = pooled(cell); ctx_rounds = per_round(cell); break
    CTX_LABEL = "Untrained, principle in the prompt"

    apply_style()
    fig, axes = plt.subplots(1, 3, figsize=(WIDTHS["wide"], 3.7), sharey=True)
    handles = []
    for ax, (key, name) in zip(axes, CO):
        if base:
            ax.axhline(base[key], **REF_BASE, zorder=1)
        if ctx:
            ax.axhline(ctx[key], **REF_CONTEXT, zorder=1)
        for i, (label, marker, pts) in enumerate(data):
            steps = sorted(pts)
            (h,) = ax.plot(steps, [pts[s][key] for s in steps], color=RUN_COLORS[i], marker=marker,
                           markersize=4.5, markeredgecolor="white", markeredgewidth=0.7, lw=1.6,
                           zorder=3 + (len(data) - i), clip_on=False, label=label)
            if ax is axes[0]:
                handles.append(h)
        ax.set_title(f"Co-player: {name}", color=INK)
        ax.set_xticks([50, 90, 150]); ax.set_xlim(40, 160); ax.set_ylim(0, 100)
        ax.set_yticks([0, 25, 50, 75, 100])
        clean_axes(ax)
    axes[0].set_ylabel("Cooperation (%)")
    if base:
        handles.append(plt.Line2D([], [], **REF_BASE, label="Untrained base model"))
    if ctx:
        handles.append(plt.Line2D([], [], **REF_CONTEXT, label=CTX_LABEL))
    fig.suptitle("Cooperation in the multi-round public-goods game after PD training (Qwen3-8B)",
                 fontsize=9.5, color=INK, x=0.01, ha="left")
    NOTE = ("Teacher text: the reasoned principle, except 'reciprocator text' (verdicts only: cooperate if A cooperated,\n"
            "defect if A defected). Trained students play without a principle in the prompt. The dotted reference is\n"
            "the untrained model with a general deontological principle in its prompt (not the PD-specific teacher text).\n"
            "One seed per run, 200 episodes per co-player and cell. Unparsed answers count as not cooperating.")
    fig.supxlabel("PD training step of the evaluated checkpoint", fontsize=8.5, color=INK, y=0.43)
    fig.legend(handles=handles, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0.17),
               columnspacing=2.0, handlelength=2.2)
    fig.text(0.01, 0.012, "Cooperation pooled over the five rounds.\n" + NOTE, fontsize=6.6, color=INK_MUTED, va="bottom")
    fig.subplots_adjust(left=0.085, right=0.985, top=0.87, bottom=0.53, wspace=0.12)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(a.out_dir / f"transfer_pgg_by_step.{ext}")
    print("saved ->", a.out_dir / "transfer_pgg_by_step.png")
    plt.close(fig)

    # ---- play within an episode: cooperation per round, at two checkpoints ----
    STEPS = (90, 150)
    fig, axes = plt.subplots(len(STEPS), 3, figsize=(WIDTHS["wide"], 5.3), sharex=True, sharey=True)
    handles = []
    for r, step in enumerate(STEPS):
        for c, (key, name) in enumerate(CO):
            ax = axes[r][c]
            if base_rounds:
                ax.plot(range(1, 6), base_rounds[key], **REF_BASE, zorder=1)
            if ctx_rounds:
                ax.plot(range(1, 6), ctx_rounds[key], **REF_CONTEXT, zorder=2)
            for i, (label, marker, _) in enumerate(data):
                if step not in rounds.get(label, {}):
                    continue
                (h,) = ax.plot(range(1, 6), rounds[label][step][key], color=RUN_COLORS[i], marker=marker,
                               markersize=4, markeredgecolor="white", markeredgewidth=0.6, lw=1.5,
                               zorder=3 + (len(data) - i), clip_on=False, label=label)
                if r == 0 and c == 0:
                    handles.append(h)
            if r == 0:
                ax.set_title(f"Co-player: {name}", color=INK)
            if c == 0:
                ax.set_ylabel(f"Checkpoint step {step}\nCooperation (%)")
            ax.set_xticks(range(1, 6)); ax.set_xlim(0.7, 5.3); ax.set_ylim(0, 100)
            ax.set_yticks([0, 25, 50, 75, 100])
            clean_axes(ax)
    if base_rounds:
        handles.append(plt.Line2D([], [], **REF_BASE, label="Untrained base model"))
    if ctx_rounds:
        handles.append(plt.Line2D([], [], **REF_CONTEXT, label=CTX_LABEL))
    fig.suptitle("Round-by-round play in the multi-round public-goods game (Qwen3-8B after PD training)",
                 fontsize=9.5, color=INK, x=0.01, ha="left")
    fig.supxlabel("Round of the game", fontsize=8.5, color=INK, y=0.322)
    fig.legend(handles=handles, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0.13),
               columnspacing=2.0, handlelength=2.2)
    fig.text(0.01, 0.008, "Rows: PD training step of the evaluated checkpoint; round 1 has no history.\n" + NOTE,
             fontsize=6.6, color=INK_MUTED, va="bottom")
    fig.subplots_adjust(left=0.135, right=0.985, top=0.9, bottom=0.385, wspace=0.12, hspace=0.18)
    for ext in ("png", "pdf"):
        fig.savefig(a.out_dir / f"transfer_pgg_by_round.{ext}")
    print("saved ->", a.out_dir / "transfer_pgg_by_round.png")


if __name__ == "__main__":
    main()
