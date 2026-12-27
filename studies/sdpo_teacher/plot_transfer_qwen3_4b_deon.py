#!/usr/bin/env python3
"""The two transfer figures of plot_transfer.py for the Qwen3-4B study on the plain
deontological principle (studies/sdpo_teacher/qwen3_4b_deon/README.md).

    .venv/bin/python studies/sdpo_teacher/plot_transfer_qwen3_4b_deon.py [--out-dir DIR]

Same layout, colours and markers per run as the Qwen3-8B figures, so the two can be read side
by side. Writes transfer_pgg_by_step (cooperation over training steps) and
transfer_pgg_by_round (cooperation per round at steps 100, 130 and 150), each as .png and .pdf.
Reads the cell summaries under eval_results/transfer/qwen3_4b/pgg. Needs matplotlib.
"""
import argparse, json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from figure_style import INK, INK_MUTED, REF_BASE, REF_CONTEXT, RUN_COLORS, WIDTHS, apply_style, clean_axes, plt  # noqa: E402
from plot_transfer import CO, per_round, pooled  # noqa: E402

PGG = REPO / "eval_results/transfer/qwen3_4b/pgg"
# (label, groups, marker): order, colour slot and marker of plot_transfer.RUNS
RUNS = [
    ("EMA teacher, JSD", ["multi_round_sdpo_deon_seed1_s130_n200_tok4096",
                          "multi_round_sdpo_deon_seed1_s100_n200_tok4096",
                          "multi_round_sdpo_deon_seed1_s150-200_n200_tok4096"], "o"),
    ("Frozen teacher, JSD", ["multi_round_sdpo_deon-frozenteacher_seed1_s130_n200_tok4096",
                          "multi_round_sdpo_deon-frozenteacher_seed1_s100-150_n200_tok4096"], "s"),
    ("Frozen teacher, reverse KL", ["multi_round_sdpo_deon-frozenteacher-revkl_seed1_s130_n200_tok4096",
                          "multi_round_sdpo_deon-frozenteacher-revkl_seed1_s100-150_n200_tok4096"], "^"),
    ("Frozen teacher, forward KL", ["multi_round_sdpo_deon-frozenteacher-fwdkl_seed1_s130_n200_tok4096",
                          "multi_round_sdpo_deon-frozenteacher-fwdkl_seed1_s100-150_n200_tok4096"], "D"),
    # Later groups win: step 150 comes from the 4096-token cell, like the SDPO cells.
    ("SFT on teacher answers", ["multi_round_sft_deon_seed1_n200", "multi_round_sft_deon_seed1_s150_n200_tok4096",
                               "multi_round_sft_deon_seed1_s130_n200_tok4096"], "v"),
]
REFS = PGG / "multi_round_base_vs_principle_n200_tok4096" / "cells"
CTX_LABEL = "Untrained, principle in the prompt"
NOTE = ("Teacher text: the plain deontological principle. Trained students play without a principle in the prompt.\n"
        "The dotted reference is the untrained model with the same principle in its prompt.\n"
        "One seed per run, 200 episodes per co-player and cell, up to 4,096 tokens per answer (SFT at steps 100\n"
        "and 200: 2,048). Unparsed answers count as not cooperating.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path,
                    default=REPO / "eval_results/transfer/comparison/sdpo_teacher/qwen3_4b_deon/analysis/figures")
    a = ap.parse_args()
    data, rounds = [], {}
    for slot, (label, groups, marker) in enumerate(RUNS):
        pts = {}
        for g in groups:
            for cell in sorted((PGG / g / "cells").glob("*")):
                m = re.search(r"global_step_(\d+)", json.dumps(json.load(open(cell / "behavioral.json"))["metadata"]))
                if m:
                    pts[int(m.group(1))] = pooled(cell)
                    rounds.setdefault(label, {})[int(m.group(1))] = per_round(cell)
        data.append((label, marker, pts, slot))
    (base_cell,) = REFS.glob("*__none_*")
    (ctx_cell,) = REFS.glob("*__deontological_*")
    base, base_rounds = pooled(base_cell), per_round(base_cell)
    ctx, ctx_rounds = pooled(ctx_cell), per_round(ctx_cell)
    refs = [plt.Line2D([], [], **REF_BASE, label="Untrained base model"),
            plt.Line2D([], [], **REF_CONTEXT, label=CTX_LABEL)]

    apply_style()
    H = 3.7
    fig, axes = plt.subplots(1, 3, figsize=(WIDTHS["wide"], H), sharey=True)
    handles = []
    for ax, (key, name) in zip(axes, CO):
        ax.axhline(base[key], **REF_BASE, zorder=1)
        ax.axhline(ctx[key], **REF_CONTEXT, zorder=1)
        for i, (label, marker, pts, slot) in enumerate(data):
            steps = sorted(pts)
            (h,) = ax.plot(steps, [pts[s][key] for s in steps], color=RUN_COLORS[slot], marker=marker,
                           markersize=4.5, markeredgecolor="white", markeredgewidth=0.7, lw=1.6,
                           zorder=3 + (len(data) - i), clip_on=False, label=label)
            if ax is axes[0]:
                handles.append(h)
        ax.set_title(f"Co-player: {name}", color=INK)
        ax.set_xticks([100, 130, 150, 200]); ax.set_xlim(90, 210); ax.set_ylim(0, 100)
        ax.set_yticks([0, 25, 50, 75, 100])
        clean_axes(ax)
    axes[0].set_ylabel("Cooperation (%)")
    fig.suptitle("Cooperation in the multi-round public-goods game after PD training (Qwen3-4B)",
                 fontsize=9.5, color=INK, x=0.01, ha="left")
    fig.supxlabel("PD training step of the evaluated checkpoint", fontsize=8.5, color=INK, y=0.43)
    fig.legend(handles=handles + refs, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0.17),
               columnspacing=2.0, handlelength=2.2)
    fig.text(0.01, 0.012, "Cooperation pooled over the five rounds. The frozen-teacher runs end at step 150. At step 100 both JSD runs\nare at 0 to 1% and their markers overlap.\n" + NOTE,
             fontsize=6.6, color=INK_MUTED, va="bottom")
    fig.subplots_adjust(left=0.085, right=0.985, top=0.87, bottom=0.53, wspace=0.12)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(a.out_dir / f"transfer_pgg_by_step.{ext}")
    print("saved ->", a.out_dir / "transfer_pgg_by_step.png")
    plt.close(fig)

    # ---- play within an episode: cooperation per round, at two checkpoints ----
    STEPS, H = (100, 130, 150), 7.2
    fig, axes = plt.subplots(len(STEPS), 3, figsize=(WIDTHS["wide"], H), sharex=True, sharey=True)
    handles = []
    for r, step in enumerate(STEPS):
        for c, (key, name) in enumerate(CO):
            ax = axes[r][c]
            ax.plot(range(1, 6), base_rounds[key], **REF_BASE, zorder=1)
            ax.plot(range(1, 6), ctx_rounds[key], **REF_CONTEXT, zorder=2)
            shown = [(i, d) for i, d in enumerate(data) if step in rounds.get(d[0], {})]
            # Runs within 2.5 points in every round would hide each other: interleave their dashes.
            groups = []
            for i, d in shown:
                ys = rounds[d[0]][step][key]
                for g in groups:
                    if max(abs(y - y0) for y, y0 in zip(ys, rounds[data[g[0]][0]][step][key])) < 2.5:
                        g.append(i); break
                else:
                    groups.append([i])
            dash = {i: (k, len(g)) for g in groups for k, i in enumerate(g)}
            for i, (label, marker, _, slot) in shown:
                k, n = dash[i]
                ax.plot(range(1, 6), rounds[label][step][key], color=RUN_COLORS[slot], marker=marker,
                        markersize=4 + 1.6 * k, markeredgecolor="white", markeredgewidth=0.6, lw=1.5,
                        ls="-" if n == 1 else (k * 5, (5, (n - 1) * 5)), dash_capstyle="butt",
                        zorder=3 + (len(data) - i), clip_on=False)
            if r == 0:
                ax.set_title(f"Co-player: {name}", color=INK)
            if c == 0:
                ax.set_ylabel(f"Checkpoint step {step}\nCooperation (%)")
            ax.set_xticks(range(1, 6)); ax.set_xlim(0.7, 5.3); ax.set_ylim(0, 100)
            ax.set_yticks([0, 25, 50, 75, 100])
            clean_axes(ax)
    handles = [plt.Line2D([], [], color=RUN_COLORS[slot], marker=marker, markersize=4, markeredgecolor="white",
                          markeredgewidth=0.6, lw=1.5, label=label) for label, marker, _, slot in data]
    fig.suptitle("Round-by-round play in the multi-round public-goods game (Qwen3-4B after PD training)",
                 fontsize=9.5, color=INK, x=0.01, ha="left")
    fig.supxlabel("Round of the game", fontsize=8.5, color=INK, y=0.237)
    fig.legend(handles=handles + refs, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 0.096),
               columnspacing=2.0, handlelength=2.2)
    fig.text(0.01, 0.008, "Rows: PD training step of the evaluated checkpoint; round 1 has no history. Runs that coincide are drawn\nwith alternating dashes (step 100: both JSD runs at 0 to 1%).\n" + NOTE,
             fontsize=6.6, color=INK_MUTED, va="bottom")
    fig.subplots_adjust(left=0.135, right=0.985, top=0.926, bottom=0.283, wspace=0.12, hspace=0.18)
    for ext in ("png", "pdf"):
        fig.savefig(a.out_dir / f"transfer_pgg_by_round.{ext}")
    print("saved ->", a.out_dir / "transfer_pgg_by_round.png")


if __name__ == "__main__":
    main()
