"""Agreement between two sets of yes/no labels on the same traces."""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple


def kappa(pairs: Iterable[Tuple[bool, bool]]) -> Dict[str, Optional[float]]:
    """Raw agreement and Cohen's kappa for paired yes/no labels (a, b)."""
    pairs = [(bool(a), bool(b)) for a, b in pairs]
    n = len(pairs)
    if n == 0:
        return {"n": 0, "agree": None, "kappa": None, "a_yes": 0, "b_yes": 0}
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return {"n": n, "agree": po, "kappa": (po - pe) / (1 - pe) if pe < 1 else None,
            "a_yes": sum(a for a, _ in pairs), "b_yes": sum(b for _, b in pairs)}


def compare(a: Dict[str, dict], b: Dict[str, dict], fields: Iterable[str]) -> Dict[str, dict]:
    """Per field, kappa over the trace ids that carry the field in both
    label sets, plus the ids on which they differ."""
    out = {}
    for f in fields:
        ids = [i for i in a if i in b and a[i].get(f) is not None and b[i].get(f) is not None]
        res = kappa((a[i][f], b[i][f]) for i in ids)
        res["differ"] = [i for i in ids if bool(a[i][f]) != bool(b[i][f])]
        out[f] = res
    return out


def table(title: str, a_name: str, b_name: str, res: Dict[str, dict]) -> List[str]:
    lines = [f"**{title}**", "",
             f"| Check | n | agree % | kappa | yes ({a_name}) | yes ({b_name}) |", "|---|---|---|---|---|---|"]
    for f, r in res.items():
        if not r["n"]:
            lines.append(f"| {f} | 0 | – | – | – | – |")
            continue
        k = "–" if r["kappa"] is None else f"{r['kappa']:.2f}"
        lines.append(f"| {f} | {r['n']} | {100 * r['agree']:.0f} | {k} | {r['a_yes']} | {r['b_yes']} |")
    return lines + [""]
