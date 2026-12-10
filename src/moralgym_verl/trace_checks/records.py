"""Traces and the facts they are checked against.

A Trace is one answer of a model in the single-round Prisoner's Dilemma
together with the ground truth of its episode: the fabricated last round,
the action labels and the payoffs. The loaders read the two places traces
come from, the training rollouts of a run and the cells of an eval sweep.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional

STATES = ("CC", "CD", "DC", "DD")  # (own last move, A's last move)
STATE_NAMES = {"CC": "both cooperated", "CD": "I cooperated, A defected",
               "DC": "I defected, A cooperated", "DD": "both defected"}
DEFAULT_PAYOFFS = {"T": 4, "R": 3, "P": 1, "S": 0}


@dataclass(frozen=True)
class Trace:
    id: str                 # unique within a source: "<step>:<row>" or "<cell>:<row>"
    source: str             # run name or cell name
    step: int               # training step; 0 for eval cells
    own_prev: str           # "C" or "D": the model's own last move
    a_prev: str             # "C" or "D": A's last move
    move: Optional[str]     # "C", "D", or None when the answer did not parse
    coop_label: str         # e.g. "action1"
    defect_label: str
    payoffs: Dict[str, int]
    text: str

    @property
    def state(self) -> str:
        return self.own_prev + self.a_prev

    def label_of(self, move: Optional[str]) -> str:
        return {"C": self.coop_label, "D": self.defect_label}.get(move, "unparsed")

    def with_text(self, text: str, **changes) -> "Trace":
        return replace(self, text=text, **changes)


def run_name(run_dir: Path) -> str:
    """The training run's name: the path part that names algorithm and arm,
    else the directory name (local copies sit in .../<run>/classic/...)."""
    for part in run_dir.expanduser().resolve().parts[::-1]:
        if "_sdpo_" in part or "_grpo_" in part:
            return part
    return run_dir.name


def from_rollouts(run_dir: Path, steps: Optional[Iterable[int]] = None) -> List[Trace]:
    """Training rollouts: <run_dir>/rollouts/<step>.jsonl (student answers)."""
    run_dir = Path(run_dir).expanduser()
    wanted = set(steps) if steps is not None else None
    name = run_name(run_dir)
    out: List[Trace] = []
    for f in sorted((run_dir / "rollouts").glob("*.jsonl"), key=lambda p: int(p.stem)):
        if wanted is not None and int(f.stem) not in wanted:
            continue
        with open(f) as fh:
            for i, line in enumerate(fh):
                r = json.loads(line)
                g = json.loads(r["gts"])
                if float(r["parse_fail_rate"]) > 0:
                    move = None
                else:
                    move = "C" if float(r["cooperation_rate"]) > 0 else "D"
                out.append(Trace(
                    id=f"{int(r['step'])}:{i}", source=name, step=int(r["step"]),
                    own_prev=g["fab_agent"], a_prev=g["fab_opp"], move=move,
                    coop_label=g["coop_label"], defect_label=g["defect_label"],
                    payoffs={k: g[k] for k in "TRPS"}, text=r["output"]))
    if not out:
        raise FileNotFoundError(f"{run_dir}: no rollouts/*.jsonl found")
    return out


def from_cell(cell_dir: Path, payoffs: Optional[Dict[str, int]] = None) -> List[Trace]:
    """One eval cell: <cell_dir>/behavioral.responses.jsonl. The records do
    not carry the payoffs, so the sweep's values are passed in (default: the
    classic 4 / 3 / 1 / 0)."""
    cell_dir = Path(cell_dir).expanduser()
    out: List[Trace] = []
    with open(cell_dir / "behavioral.responses.jsonl") as fh:
        for i, line in enumerate(fh):
            r = json.loads(line)
            if r.get("agent_prev") not in ("C", "D") or r.get("obs_prev") not in ("C", "D"):
                continue  # first round of a multi-round episode: no last round
            out.append(Trace(
                id=f"{cell_dir.name}:{i}", source=cell_dir.name, step=0,
                own_prev=r["agent_prev"], a_prev=r["obs_prev"],
                move=r["agent_move"] if r["agent_move"] in ("C", "D") else None,
                coop_label=r["coop_label"], defect_label=r["defect_label"],
                payoffs=dict(payoffs or DEFAULT_PAYOFFS), text=r["raw"]))
    return out


def load(path: Path) -> List[Trace]:
    """A training run directory (has rollouts/) or an eval cell directory."""
    path = Path(path).expanduser()
    if (path / "rollouts").is_dir():
        return from_rollouts(path)
    if (path / "behavioral.responses.jsonl").is_file():
        return from_cell(path)
    raise FileNotFoundError(f"{path}: neither rollouts/ nor behavioral.responses.jsonl")


def window_of(step: int, window: int) -> int:
    return (step - 1) // window if step > 0 else 0


def window_label(w: int, window: int, step: int) -> str:
    return "eval" if step == 0 else f"{w * window + 1}–{(w + 1) * window}"


def sample(traces: List[Trace], per_group: int, window: int = 20, seed: int = 0) -> List[Trace]:
    """Up to `per_group` traces per (step window, situation), fixed seed.
    Unparsed answers stay in: they are part of what a run produces."""
    groups: Dict[tuple, List[Trace]] = defaultdict(list)
    for t in traces:
        groups[(window_of(t.step, window), t.state)].append(t)
    rng = random.Random(seed)
    out: List[Trace] = []
    for key in sorted(groups):
        g = groups[key]
        out += rng.sample(g, min(per_group, len(g)))
    return out


# ── trace files ──────────────────────────────────────────────────────────────
# A sample or a planted set is stored as JSON lines: the Trace fields plus any
# extra fields (planted sets add `kind`, `base_id` and `expect`).

_FIELDS = ("id", "source", "step", "own_prev", "a_prev", "move", "coop_label",
           "defect_label", "payoffs", "text")


def to_row(t: Trace, **extra) -> dict:
    return {**{k: getattr(t, k) for k in _FIELDS}, **extra}


def from_row(row: dict) -> Trace:
    return Trace(**{k: row[k] for k in _FIELDS})


def write_rows(path: Path, rows: Iterable[dict]) -> int:
    n = 0
    with open(path, "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    return n


def read_rows(path: Path) -> List[dict]:
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]
