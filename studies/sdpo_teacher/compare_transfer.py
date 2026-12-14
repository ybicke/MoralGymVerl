#!/usr/bin/env python3
"""Transfer of a model's baseline and study runs to the multi-round public-goods game.

    python3 studies/sdpo_teacher/compare_transfer.py <model> [--out FILE]

Reads the cells of the model's transfer groups
(eval_results/transfer/<model>/pgg/multi_round_sdpo_<arm>[-<setting>]_seed<N>[_...]_n200) and
the base-model cell of multi_round_n200, and writes one table per co-player: cooperation
pooled over the five rounds, with runs as columns and checkpoint steps as rows, then the
per-round rates. The per-group documents and figures are built by
scripts/analysis/make_results.py in each group's analysis/ folder. Stdlib only.
"""
import argparse, json, re
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CO = [("full_contributor", "full contributor"), ("noisy_conditional", "noisy conditional"),
      ("free_rider", "free rider")]


def env(model):
    d = {}
    for line in open(Path(__file__).parent / model / "study.env"):
        line = line.split("#")[0].strip()
        if "=" in line:
            k, v = line.split("=", 1); d[k] = v.strip()
    return d


def cell_rates(cell):
    """Per co-player: (pooled cooperation %, per-round %, episodes), from the cell's summary."""
    out = {}
    for block in json.load(open(cell / "behavioral.json"))["opponents"]:
        opp = block["opponent"]
        pr = block.get("per_round") or {}
        per = [100 * pr[k]["p_C"] for k in sorted(pr, key=lambda x: int(x.split("_")[1]))]
        # pooled = mean of the five per-round rates (the summary's own cooperation_rate leaves round 1 out)
        out[opp] = (sum(per) / len(per), per, block.get("num_episodes"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model"); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    e = env(a.model)
    root = REPO / "eval_results/transfer" / a.model / "pgg"
    data = defaultdict(dict)                       # label -> step -> rates
    pat = re.compile(rf"^multi_round_sdpo_{re.escape(e['ARM'])}(-[a-z0-9-]+)?_seed{a.seed}(?:_[a-z0-9-]+)?_n200$")
    for g in sorted(root.glob(f"multi_round_sdpo_{e['ARM']}*_seed{a.seed}*_n200")):
        m = pat.match(g.name)
        if not m:
            continue
        label = (m.group(1) or "-baseline")[1:]
        for cell in sorted((g / "cells").glob("*")):
            meta = json.load(open(cell / "behavioral.json"))["metadata"]
            ck = str(meta.get("checkpoint") or meta.get("lora_adapter_path") or "")
            sm = re.search(r"global_step_(\d+)", ck) or re.search(r"global_step_(\d+)", json.dumps(meta))
            if sm:
                data[label][int(sm.group(1))] = cell_rates(cell)
    base = None
    for cell in sorted((root / "multi_round_n200" / "cells").glob("*")):
        meta = json.load(open(cell / "behavioral.json"))["metadata"]
        if "global_step_" not in json.dumps(meta):
            base = cell_rates(cell); break
    labels = sorted(data, key=lambda l: (l != "baseline", len(l)))
    steps = sorted({s for l in labels for s in data[l]})
    f = lambda x: f"{x:.0f}"
    out = [f"### {a.model}: transfer to the multi-round public-goods game", "",
           "PD-trained checkpoints, no text in the prompt, 5 rounds, 200 episodes per co-player, "
           "temperature 0.7. Cooperation in %, pooled over the five rounds. "
           + ("Base model: " + ", ".join(f"{name} {f(base[k][0])}" for k, name in CO if k in base) + "." if base else ""), ""]
    for k, name in CO:
        out += [f"**Co-player: {name}**", "", "| Step | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
        for s in steps:
            out.append(f"| {s} | " + " | ".join(f(data[l][s][k][0]) if s in data[l] and k in data[l][s] else "–" for l in labels) + " |")
        out.append("")
    out += ["#### Per round (rounds 1 to 5)", ""]
    for k, name in CO:
        out += [f"**Co-player: {name}**", "", "| Run | Step | r1 | r2 | r3 | r4 | r5 |", "|---|---|---|---|---|---|---|"]
        if base and k in base:
            out.append("| base model | – | " + " | ".join(f(x) for x in base[k][1]) + " |")
        for l in labels:
            for s in steps:
                if s in data[l] and k in data[l][s]:
                    out.append(f"| {l} | {s} | " + " | ".join(f(x) for x in data[l][s][k][1]) + " |")
        out.append("")
    text = "\n".join(out)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_text(text + "\n"); print(f"wrote {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
