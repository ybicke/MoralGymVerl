"""Python twin of fir_env.sh for scripts/slurm/alliance/submit_*.py.

load_fir_env(): scripts/slurm/cluster.env (KEY=VALUE, no override of
variables already set; SLURM_ACCOUNT -> SBATCH_ACCOUNT, as the Clariden
submit scripts do) then scripts/slurm/alliance/<cluster>.env into os.environ,
cluster = MORALGYM_CLUSTER, else CC_CLUSTER, else fir (as fir_env.sh).
sbatch_resource_args(kind): Fir resource flags for a "node" (whole node)
or "gpu" (one cell) job, spliced between "sbatch" and the launcher.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

FIR_DIR = Path(__file__).resolve().parent
SLURM_DIR = FIR_DIR.parent


def _read_kv(path: Path, override: bool) -> None:
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"')
        # ${VAR:-default} in fir.env: python's expandvars leaves it alone,
        # so resolve the two forms the file uses by hand.
        if value.startswith("${") and ":-" in value and value.endswith("}"):
            var, default = value[2:-1].split(":-", 1)
            value = os.environ.get(var) or default
        value = os.path.expandvars(value)
        if override:
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)


def load_fir_env() -> None:
    env_file = SLURM_DIR / "cluster.env"
    if env_file.is_file():
        _read_kv(env_file, override=False)
    if os.environ.get("SLURM_ACCOUNT"):
        os.environ.setdefault("SBATCH_ACCOUNT", os.environ["SLURM_ACCOUNT"])
    os.environ.setdefault("HF_HOME", os.path.join(
        os.environ.get("SCRATCH", os.environ["HOME"]), ".cache/huggingface"))
    cluster = os.environ.get("MORALGYM_CLUSTER") or os.environ.get("CC_CLUSTER") or "fir"
    os.environ["MORALGYM_CLUSTER"] = cluster
    env_file = FIR_DIR / f"{cluster}.env"
    if not env_file.is_file():
        raise FileNotFoundError(f"no settings for cluster {cluster!r}: {env_file}")
    _read_kv(env_file, override=True)


def sbatch_resource_args(kind: str) -> List[str]:
    """Resource flags for one sbatch. TIME=<walltime> in the environment
    overrides the launcher's #SBATCH --time for this submit (as in
    train_verl.sh): a request of 3 h or less queues in the shortest tier.
    GPU_ARGS=<flags> replaces FIR_SBATCH_GPU_ARGS for this submit, e.g. a MIG
    slice for an 8B evaluation (the cluster file itself always wins over the
    environment, so FIR_SBATCH_GPU_ARGS cannot be overridden directly):
      GPU_ARGS="--gpus=nvidia_h100_80gb_hbm3_3g.40gb:1 --cpus-per-task=8 --mem=48G"
    """
    env = os.environ
    time = [f"--time={env['TIME']}"] if env.get("TIME") else []
    if kind == "node":
        # FIR_NODE_MEM empty (Trillium): --mem is rejected there.
        mem = [f"--mem={env['FIR_NODE_MEM']}"] if env.get("FIR_NODE_MEM") else []
        return [*env["FIR_SBATCH_NODE_ARGS"].split(), *mem,
                f"--cpus-per-task={env['FIR_PACK_CPUS_PER_CELL']}", *time]
    if kind == "gpu":
        return [*(env.get("GPU_ARGS") or env["FIR_SBATCH_GPU_ARGS"]).split(), *time]
    raise ValueError(kind)
