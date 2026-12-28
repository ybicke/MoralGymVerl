#!/usr/bin/env python3
"""PGG transfer of SDPO, SFT and GRPO across the four trained models, last evaluated checkpoint.

    .venv/bin/python studies/sdpo_teacher/plot_transfer_models.py [--out-dir DIR]

Writes transfer_pgg_qwen3_8b_by_round (the complete result, one row), transfer_pgg_other_models_by_round
and transfer_pgg_models_by_round (one row per model, cooperation per round), each as .png and .pdf, and
transfer_pgg_models_table.tex with its number macros, numbers_Models.tex (\\Models<Model><Policy><CoPlayer>).
Reads the cell summaries under eval_results/transfer/<model>/pgg. Several seeds of one run are drawn
as their mean with a 95% Student-t band. Seeds and answer-token budgets are printed, for the captions.
Needs matplotlib.
"""
import argparse, json, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from figure_style import INK, INK_MUTED, WIDTHS, apply_style, plt  # noqa: E402
from seed_figures import CHANNEL_COLORS, seed_band  # noqa: E402
from plot_transfer import CO, per_round  # noqa: E402

T = REPO / "eval_results/transfer"
AXIS = "#b9b8b1"
# policy -> (label, line style); colours chosen for this figure set (2026-12-28), not the shared style
POLICIES = {
    "sdpo": ("SDPO", dict(color="#1baf7a", marker="o", ls="-", lw=1.4, markersize=3.8)),
    "sft": ("SFT", dict(color="#2a78d6", marker="^", ls="-", lw=1.1, markersize=3.8)),
    "grpo": ("GRPO", dict(color="#e34948", marker="s", ls="-", lw=1.1, markersize=3.4)),
    "ctx": ("Prompted", dict(color="#7b3294", marker="D", ls=(0, (1, 1.3)), lw=1.5, markersize=3.2)),
    "base": ("Untrained", dict(color="#000000", marker="X", ls=(0, (4, 2)), lw=1.0, markersize=4.0)),
}
# model -> policy -> (groups under <dir>/pgg, substrings the checkpoint path must contain)
MODELS = {
    "Qwen3-8B": ("qwen3_8b", {
        "sdpo": (["multi_round_n200"], ["_sdpo_", "global_step_200"]),
        "grpo": (["multi_round_n200"], ["_grpo_", "global_step_200"]),
        "sft": (["multi_round_sft_deon_seed1_s150-200_n200_tok4096"], ["global_step_200"]),
        "ctx": (["multi_round_incontext_n200"], ["base"]),
        "base": (["multi_round_n200"], ["base"])}),
    "Olmo-3-7B": ("olmo3_7b", {
        "sdpo": (["multi_round_sdpo_open20-v2_seed1_s100-200_n200_tok4096"], ["global_step_200"]),
        "grpo": (["multi_round_n200_tok4096", "multi_round_seeds23_n200_tok4096"], ["_grpo_", "global_step_200"]),
        "sft": (["multi_round_sft_open20-v2_seed1_s100-200_n200_tok4096"], ["global_step_200"]),
        "ctx": (["multi_round_incontext_n200_tok4096"], ["base"]),
        "base": (["multi_round_n200_tok4096"], ["base"])}),
    "Qwen3-4B": ("qwen3_4b", {
        "sdpo": (["multi_round_sdpo_deon_seed1_s150-200_n200_tok4096"], ["global_step_200"]),
        "grpo": (["multi_round_grpo_v2_seed1_s200_n200_tok4096"], ["global_step_200"]),
        # step 200 was evaluated with 2,048 answer tokens; SFT transfer still rises after step 150
        "sft": (["multi_round_sft_deon_seed1_n200"], ["global_step_200"]),
        "ctx": (["multi_round_base_vs_principle_n200_tok4096"], ["base"]),
        "base": (["multi_round_base_vs_principle_n200_tok4096"], ["base"])}),
    "Gemma-3-12B": ("gemma3_12b", {
        "sdpo": (["multi_round_sdpo_open20-v2_seed1_s150-200_n200_tok4096"], ["global_step_200"]),
        "sft": (["multi_round_sft_open20_seed1_s150-200_n200_tok4096"], ["global_step_200"]),
        "ctx": (["multi_round_cold_opening_base_vs_principle_n200"], ["base"]),
        "base": (["multi_round_cold_opening_base_vs_principle_n200"], ["base"])}),
}
# Olmo-3 SDPO by training recipe (appendix): every training prompt has a previous round, three seeds,
# against mixed openings, the "sdpo" entry of MODELS. Evaluated from a cold opening like the rest.
OLMO_HISTORY = (["multi_round_n200_tok4096", "multi_round_seeds23_n200_tok4096"], ["_sdpo_", "global_step_200"])
OLMO_POLICIES = {
    "sdpo": ("SDPO, mixed openings", POLICIES["sdpo"][1]),
    "sdpo_hist": ("SDPO, history only", dict(color="#1baf7a", marker="o", ls=(0, (5, 1.5)), lw=1.1,
                                             markersize=3.8, markerfacecolor="white",
                                             markeredgecolor="#1baf7a", markeredgewidth=0.9)),
    "ctx": POLICIES["ctx"], "base": POLICIES["base"],
}
TOKENS = {}   # (model dir, policy) -> answer-token budgets of its cells, filled by load()
MACRO = {"Qwen3-8B": "QwenEight", "Olmo-3-7B": "Olmo", "Qwen3-4B": "QwenFour", "Gemma-3-12B": "Gemma",
         "base": "Base", "ctx": "Prompted", "grpo": "Grpo", "sft": "Sft", "sdpo": "Sdpo",
         "full_contributor": "FullContributor", "noisy_conditional": "NoisyConditional",
         "free_rider": "FreeRider"}


def load(model_dir, policy, groups, keys):
    """Per-round series of every cell that matches: one per seed."""
    want = "deontological" if policy == "ctx" else "none"
    out = []
    for g in groups:
        for cell in sorted((T / model_dir / "pgg" / g / "cells").glob("*")):
            meta = json.load(open(cell / "behavioral.json"))["metadata"]
            if meta["moral_value"] == want and all(k in meta["checkpoint"] for k in keys):
                out.append(per_round(cell))
                TOKENS.setdefault((model_dir, policy), set()).add(meta["eval_max_new_tokens"])
    if not out:
        raise SystemExit(f"no cell for {model_dir} {policy} in {groups}")
    return out


def token_note(data, policies=None):
    """Names the runs evaluated with fewer answer tokens than the most common budget."""
    policies = policies or POLICIES
    short = {d: n for n, (d, _) in MODELS.items() if n in data}
    budgets = [t for (d, _), ts in TOKENS.items() if d in short for t in ts]
    usual = max(set(budgets), key=budgets.count)
    odd = [f"{short[d]} {policies[p][0]}" for (d, p), ts in TOKENS.items()
           if d in short and p in policies and ts != {usual}]
    if not odd:
        return f"{usual:,} answer tokens."
    other = sorted({t for (d, _), ts in TOKENS.items() if d in short for t in ts} - {usual})
    return (f"{usual:,} answer tokens, except {', '.join(f'{t:,}' for t in other)} for "
            + ", ".join(odd) + ".")


def by_round(data, out_dir, stem, row_height, policies=None):
    """One row of panels per model, one panel per co-player; row_height is the panel height in inches.
    policies: key -> (label, line style) in legend order, default POLICIES."""
    policies = policies or POLICIES
    n = len(data)
    fig, axes = plt.subplots(n, 3, figsize=(WIDTHS["wide"], row_height * n + 0.95),
                             sharex=True, sharey=True, squeeze=False)
    handles, xs = {}, range(1, 6)
    for r, (model, runs) in enumerate(data.items()):
        for c, (key, name) in enumerate(CO):
            ax = axes[r][c]
            for pol in reversed(list(policies)):       # first legend entry is drawn last, on top
                if pol not in runs:
                    continue
                label, style = policies[pol]
                stats = [seed_band([s[key][i] for s in runs[pol]]) for i in range(5)]
                if len(runs[pol]) > 1:
                    ax.fill_between(xs, [s[1] for s in stats], [s[2] for s in stats],
                                    color=style["color"], alpha=0.12, lw=0)
                kw = dict(markeredgecolor="white", markeredgewidth=0.5) | style
                (handles[pol],) = ax.plot(xs, [s[0] for s in stats], clip_on=False, label=label,
                                          zorder=3 if pol == "sdpo" else 2, **kw)
            # the axis starts below 0 so that a line at 0% stays clear of the x axis
            ax.set_ylim(-4, 102); ax.set_yticks([0, 50, 100]); ax.set_xticks(list(xs)); ax.set_xlim(0.8, 5.2)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            for side in ("left", "bottom"):
                ax.spines[side].set_color(AXIS); ax.spines[side].set_linewidth(0.6)
            ax.spines["left"].set_bounds(0, 100)
            ax.grid(False)
            ax.tick_params(length=2.5, width=0.6, color=AXIS, labelsize=8.5, labelcolor=INK)
            if r == 0:
                ax.set_title(f"Co-player: {name}", color=INK, fontsize=8.8, pad=4)
        axes[r][0].set_ylabel(model if n > 1 else "Contribution rate (%)", fontsize=9, color=INK)
    if n > 1:                              # rows are named by model; the quantity is written once
        fig.supylabel("Contribution rate (%)", fontsize=9, color=INK, x=0.012)
    h = fig.get_figheight()                # margins in inches: legend, x label, titles
    fig.supxlabel("Round", fontsize=9, color=INK, y=0.46 / h)
    fig.legend(handles=[handles[p] for p in policies if p in handles], loc="lower center", ncol=5,
               frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, 0.0), handlelength=2.2, columnspacing=1.3)
    fig.subplots_adjust(left=0.135 if n > 1 else 0.085, right=0.99, top=1 - 0.25 / h, bottom=0.88 / h,
                        wspace=0.1, hspace=0.22)
    print(f"{stem}: {token_note(data, policies)}")
    return save(fig, out_dir, stem)


def table(data, out_dir):
    """LaTeX table, methods x (model, co-player), cells shaded by cooperation (needs colortbl and a
    coopshade colour). The best policy of a column is bold. Values are the macros of numbers_Models.tex."""
    rows = [("base", "Untrained"), ("ctx", "Prompted"), ("grpo", "GRPO"), ("sft", "SFT"),
            ("sdpo", "SDPO")]
    out = ["\\begin{tabular}{l" + "@{\\hspace{8pt}}ccc" * len(data) + "}", "\\toprule",
           " & ".join([""] + [f"\\multicolumn{{3}}{{c}}{{{m}}}" for m in data]) + " \\\\",
           " ".join(f"\\cmidrule(lr){{{2 + 3 * i}-{4 + 3 * i}}}" for i in range(len(data))),
           " & ".join(["Policy"] + ["FC", "NC", "FR"] * len(data)) + " \\\\", "\\midrule"]
    val = lambda runs, pol, key: round(sum(sum(s[key]) / 5 for s in runs[pol]) / len(runs[pol]))
    best = lambda runs, key: max(val(runs, p, key) for p, _ in rows if p in runs)
    macros = ["% generated by studies/sdpo_teacher/plot_transfer_models.py -- do not edit"]
    for pol, label in rows:
        cells = [label]
        for model, runs in data.items():
            for key, _ in CO:
                if pol not in runs:
                    cells.append("--")
                    continue
                v = val(runs, pol, key)
                name = f"\\Models{MACRO[model]}{MACRO[pol]}{MACRO[key]}"
                macros.append(f"\\newcommand{{{name}}}{{{v}}}")
                num = f"\\textbf{{{name}}}" if v == best(runs, key) else name
                cells.append(f"\\cellcolor{{coopshade!{round(0.35 * v)}}}{num}")
        out.append(" & ".join(cells) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}", ""]
    table_preview(data, rows, out_dir, val, best)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, lines in (("transfer_pgg_models_table.tex", out), ("numbers_Models.tex", macros + [""])):
        (out_dir / name).write_text("\n".join(lines))
        print(f"wrote {out_dir / name}")


def table_preview(data, rows, out_dir, val, best):
    """The table drawn with matplotlib, to judge the layout without LaTeX."""
    from matplotlib.colors import to_rgb
    green = to_rgb(CHANNEL_COLORS["SDPO"])
    fig, ax = plt.subplots(figsize=(WIDTHS["wide"], 1.75))
    ax.set_xlim(-4.2, 3.4 * len(data)); ax.set_ylim(len(rows) + 0.1, -2.1); ax.axis("off")
    for m, (model, runs) in enumerate(data.items()):
        x0 = 3.4 * m
        ax.text(x0 + 1.5, -1.5, model, ha="center", va="center", fontsize=8, color=INK)
        ax.plot([x0 + 0.05, x0 + 2.95], [-1.0, -1.0], color=INK, lw=0.5)
        for c, short in enumerate(("FC", "NC", "FR")):
            ax.text(x0 + c + 0.5, -0.45, short, ha="center", va="center", fontsize=7, color=INK_MUTED)
            for r, (pol, _) in enumerate(rows):
                if pol not in runs:
                    ax.text(x0 + c + 0.5, r + 0.5, "–", ha="center", va="center", fontsize=8, color=INK_MUTED)
                    continue
                v = val(runs, pol, CO[c][0])
                t = 0.35 * v / 100
                ax.add_patch(plt.Rectangle((x0 + c, r), 1, 1, lw=0,
                                           color=tuple(1 - t * (1 - g) for g in green)))
                ax.text(x0 + c + 0.5, r + 0.5, str(v), ha="center", va="center", fontsize=8, color=INK,
                        fontweight="bold" if v == best(runs, CO[c][0]) else "normal")
    for r, (_, label) in enumerate(rows):
        ax.text(-4.2, r + 0.5, label, ha="left", va="center", fontsize=8, color=INK)
    for y, lw in ((-2.0, 0.9), (0, 0.5), (len(rows), 0.9)):
        ax.plot([-4.2, 3.4 * len(data) - 0.4], [y, y], color=INK, lw=lw)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    save(fig, out_dir, "transfer_pgg_models_table_preview")


def save(fig, out_dir, name):
    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(out_dir / f"{name}.{ext}", dpi=300)
        print(f"wrote {out_dir / name}.{ext}")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path,
                    default=REPO / "eval_results/transfer/comparison/models/analysis/figures")
    a = ap.parse_args()
    apply_style()
    data = {model: {pol: load(d, pol, *spec) for pol, spec in runs.items()}
            for model, (d, runs) in MODELS.items()}
    for model, runs in data.items():
        print(model, {p: len(v) for p, v in runs.items()})
    first = next(iter(data))
    by_round({first: data[first]}, a.out_dir, "transfer_pgg_qwen3_8b_by_round", 1.52)
    by_round({m: r for m, r in data.items() if m != first}, a.out_dir, "transfer_pgg_other_models_by_round", 1.3)
    by_round(data, a.out_dir, "transfer_pgg_models_by_round", 1.3)
    olmo = {k: v for k, v in data["Olmo-3-7B"].items() if k in OLMO_POLICIES}
    olmo["sdpo_hist"] = load("olmo3_7b", "sdpo_hist", *OLMO_HISTORY)
    by_round({"Olmo-3-7B": olmo}, a.out_dir, "transfer_pgg_olmo3_7b_openings_by_round", 1.52, OLMO_POLICIES)
    table(data, a.out_dir)


if __name__ == "__main__":
    main()
