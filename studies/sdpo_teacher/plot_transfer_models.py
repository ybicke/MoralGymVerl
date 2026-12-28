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
import argparse, json, re, sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from figure_style import INK, INK_MUTED, WIDTHS, apply_style, plt  # noqa: E402
from seed_figures import CHANNEL_COLORS, seed_band  # noqa: E402
from seed_numbers import Sample, pct, stats, strata  # noqa: E402
from plot_transfer import CO, per_round  # noqa: E402

T = REPO / "eval_results/transfer"
AXIS = "#b9b8b1"
CO_HEAD = [("Full", "contributor"), ("Noisy", "conditional"), ("Free", "rider")]   # table headers, order of CO
SHADE = 0.2   # table cell shading: share of coopshade at a rate of 100%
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


def table(data, out_dir, shown, extra_macros):
    """LaTeX table, methods x (model, co-player) for the models in `shown`, cells shaded by cooperation
    (needs colortbl and a coopshade colour). The best policy of a column is bold. Values are the macros
    of numbers_Models.tex, which are written for every model."""
    rows = [("base", "Untrained"), ("ctx", "Prompted"), ("grpo", "GRPO"), ("sft", "SFT"),
            ("sdpo", "SDPO")]
    out = ["\\begin{tabular}{l" + "@{\\hspace{8pt}}ccc" * len(shown) + "}", "\\toprule",
           " & ".join([""] + [f"\\multicolumn{{3}}{{c}}{{{m}}}" for m in shown]) + " \\\\",
           " ".join(f"\\cmidrule(lr){{{2 + 3 * i}-{4 + 3 * i}}}" for i in range(len(shown))),
           " & ".join([""] + [a for a, _ in CO_HEAD] * len(shown)) + " \\\\",
           " & ".join(["Policy"] + [b for _, b in CO_HEAD] * len(shown)) + " \\\\", "\\midrule"]
    # rounded half up, as the \\Seeds... macros of seed_numbers.py
    val = lambda runs, pol, key: pct(sum(sum(s[key]) / 5 for s in runs[pol]) / len(runs[pol]) / 100)
    best = lambda runs, key: max(val(runs, p, key) for p, _ in rows if p in runs)
    macros = ["% generated by studies/sdpo_teacher/plot_transfer_models.py -- do not edit"]
    for pol, label in rows:
        cells = [label]
        for model, runs in data.items():
            for key, _ in CO:
                if pol not in runs:
                    cells += ["--"] if model in shown else []
                    continue
                v = val(runs, pol, key)
                name = f"\\Models{MACRO[model]}{MACRO[pol]}{MACRO[key]}"
                macros.append(f"\\newcommand{{{name}}}{{{v}}}")
                num = f"\\textbf{{{name}}}" if v == best(runs, key) else name
                if model in shown:
                    cells.append(f"\\cellcolor{{coopshade!{round(100 * SHADE * v / 100)}}}{num}")
        out.append(" & ".join(cells) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}", ""]
    table_preview({m: data[m] for m in shown}, rows, out_dir, val, best)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, lines in (("transfer_pgg_models_table.tex", out),
                        ("numbers_Models.tex", macros + extra_macros + [""])):
        (out_dir / name).write_text("\n".join(lines))
        print(f"wrote {out_dir / name}")


def qwen_table(data, out_dir):
    """Qwen3-8B table with intervals (tab:seed-transfer), in the look of table(): five rounds per
    co-player, rate +- half-width of the 95% interval. Round 1 (no history, pooled over co-players) is
    not a column; for SFT it is written as a macro, next to \\SeedsMR<Row>RoundOne of the other rows.
    Untrained, Prompted, GRPO and SDPO use the \\Seeds... macros of seed_numbers.py, read here only for
    shading and bold. SFT is computed like them and returned as \\ModelsQwenEightSft... macros.
    The paper defines \\seedci{rate}{half-width} and \\seedcib (bold rate)."""
    text = (T / "qwen3_8b/pgg/analysis/generated/numbers_Seeds.tex").read_text()
    seeds = {k: int(v) for k, v in re.findall(r"\\newcommand\{\\(\w+)\}\{(-?\d+)\}", text)}
    d, runs = MODELS["Qwen3-8B"]
    want, sft, macros = "none", {}, []
    for g in runs["sft"][0]:
        for cell in sorted((T / d / "pgg" / g / "cells").glob("*")):
            doc = json.load(open(cell / "behavioral.json"))
            meta = doc["metadata"]
            if meta["moral_value"] == want and all(k in meta["checkpoint"] for k in runs["sft"][1]):
                ns = SimpleNamespace(seed=None, path=cell)
                for b in doc["opponents"]:
                    sft.setdefault(b["opponent"], []).append(Sample(ns, strata(b)))
                sft.setdefault(None, []).append(Sample(ns, [x for b in doc["opponents"]
                                                            for x in strata(b, first_round=True)]))
    cols = [key for key, _ in CO]
    grid = {}                                    # (row, col) -> (rate, rate macro, half-width macro)
    for row in ("Base", "Prompted", "Grpo", "Sdpo"):
        for key in cols:
            name = f"SeedsMR{row}RoundOne" if key is None else f"SeedsMR{row}{MACRO[key]}"
            grid[row, key] = (seeds[name + "Mean"], f"\\{name}Mean", f"\\{name}Pm")
    for key in [None] + cols:
        st, name = stats(sft[key]), f"\\ModelsQwenEightSft{MACRO[key] if key else 'RoundOne'}"
        if key is None:
            macros.append(f"\\newcommand{{{name}}}{{{st['Mean']}}}")
        else:
            shown = pct(sum(sum(s[key]) / 5 for s in data["Qwen3-8B"]["sft"]) / len(data["Qwen3-8B"]["sft"]) / 100)
            if st["Mean"] != shown:
                raise SystemExit(f"SFT {key}: interval mean {st['Mean']} differs from the table's {shown}")
        macros.append(f"\\newcommand{{{name}Pm}}{{{st['Pm']}}}")
        if key is not None:
            grid["Sft", key] = (st["Mean"], name, name + "Pm")
    rows = [("Base", "Untrained"), ("Prompted", "Prompted"), ("Grpo", "GRPO"), ("Sft", "SFT"), ("Sdpo", "SDPO")]
    best = {key: max(grid[r, key][0] for r, _ in rows if (r, key) in grid) for key in cols}
    out = ["\\begin{tabular}{l@{\\hspace{8pt}}ccc}", "\\toprule",
           " & ".join([""] + [a for a, _ in CO_HEAD]) + " \\\\",
           " & ".join(["Policy"] + [b for _, b in CO_HEAD]) + " \\\\", "\\midrule"]
    for row, label in rows:
        cells = [label]
        for key in cols:
            if (row, key) not in grid:
                cells.append("--")
                continue
            v, rate, pm = grid[row, key]
            cmd = "\\seedcib" if v == best[key] else "\\seedci"
            cells.append(f"\\cellcolor{{coopshade!{round(100 * SHADE * v / 100)}}}{cmd}{{{rate}}}{{{pm}}}")
        out.append(" & ".join(cells) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}", ""]
    (out_dir / "transfer_pgg_qwen3_8b_table.tex").write_text("\n".join(out))
    print(f"wrote {out_dir / 'transfer_pgg_qwen3_8b_table.tex'}")
    pms = {(r, k): (seeds[m[1:]] if m[1:] in seeds else stats(sft[k])["Pm"]) for (r, k), (_, _, m) in grid.items()}
    qwen_preview(rows, cols, grid, pms, best, out_dir)
    return macros


def qwen_preview(rows, cols, grid, pms, best, out_dir):
    """The Qwen3-8B table drawn with matplotlib, to judge the layout without LaTeX."""
    from matplotlib.colors import to_rgb
    green = to_rgb(CHANNEL_COLORS["SDPO"])
    fig, ax = plt.subplots(figsize=(WIDTHS["column"], 1.75))
    xs = [1.3, 2.3, 3.3]
    ax.set_xlim(-0.9, 4.3); ax.set_ylim(len(rows) + 0.1, -1.4); ax.axis("off")
    for x, (a, b) in zip(xs, CO_HEAD):
        ax.text(x + 0.5, -0.6, f"{a}\n{b}", ha="center", va="center", fontsize=6.5, color=INK_MUTED)
    for r, (row, label) in enumerate(rows):
        ax.text(-0.9, r + 0.5, label, ha="left", va="center", fontsize=8, color=INK)
        for x, key in zip(xs, cols):
            if (row, key) not in grid:
                ax.text(x + 0.5, r + 0.5, "–", ha="center", va="center", fontsize=8, color=INK_MUTED)
                continue
            v, t = grid[row, key][0], SHADE * grid[row, key][0] / 100
            ax.add_patch(plt.Rectangle((x, r), 1, 1, lw=0, color=tuple(1 - t * (1 - g) for g in green)))
            ax.text(x + 0.48, r + 0.5, str(v), ha="right", va="center", fontsize=8, color=INK,
                    fontweight="bold" if v == best[key] else "normal")
            ax.text(x + 0.5, r + 0.55, f"±{pms[row, key]}", ha="left", va="center", fontsize=5.5, color=INK)
    for y, lw in ((-1.3, 0.9), (0, 0.5), (len(rows), 0.9)):
        ax.plot([-0.9, 4.3], [y, y], color=INK, lw=lw)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    save(fig, out_dir, "transfer_pgg_qwen3_8b_table_preview")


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
        for c, (a, b) in enumerate(CO_HEAD):
            ax.text(x0 + c + 0.5, -0.5, f"{a}\n{b}", ha="center", va="center", fontsize=5.4, color=INK_MUTED)
            for r, (pol, _) in enumerate(rows):
                if pol not in runs:
                    ax.text(x0 + c + 0.5, r + 0.5, "–", ha="center", va="center", fontsize=8, color=INK_MUTED)
                    continue
                v = val(runs, pol, CO[c][0])
                t = SHADE * v / 100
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
    table(data, a.out_dir, [m for m in data if m != first], qwen_table(data, a.out_dir))


if __name__ == "__main__":
    main()
