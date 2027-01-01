#!/bin/bash
#SBATCH --job-name=mg-litgames
#SBATCH --time=00:30:00
#SBATCH --gpus-per-node=h100:1
#SBATCH --cpus-per-task=12
#SBATCH --output=%x_%j.out
# Literature games (advice, pair, whistle) on one H100, Fir or Rorqual.
# Submit from the repo root:
# On Fir and Rorqual add --mem=100G (Trillium rejects --mem).
#
#   sbatch [--account=<account>] [--mem=100G] pilots/literature_games/job.sh <label>=<policy> [...]
#
# <policy> is base, base@deontological (principle in the prompt), or
# <run>/global_step_<N> under the checkpoint root. All policies share one model
# load. Env: N (answers per cell, 120), VERSIONS (screen, or all for every set
# of numbers), CONDITIONS (tempting), GAMES, MAX_TOKENS (10000), OUT.
# Results: pilots/literature_games/results/<job id>/ (not tracked by git).
set -euo pipefail
PROJECT_ROOT="${SLURM_SUBMIT_DIR}"
[ -f "${PROJECT_ROOT}/pyproject.toml" ] || { echo "ERROR: submit from the MoralGymVerl repo root." >&2; exit 1; }
[ $# -gt 0 ] || { echo "Usage: job.sh <label>=<policy> [...]" >&2; exit 1; }
. "${PROJECT_ROOT}/scripts/slurm/alliance/fir_env.sh" "${PROJECT_ROOT}"

CKPT_ROOT="${CKPT_ROOT:-${MORALGYM_CKPT_ROOT:-${SCRATCH}/moralgym_verl_runs}}"
OUT="${OUT:-${PROJECT_ROOT}/pilots/literature_games/results/${SLURM_JOB_ID}}"
args=()
for spec in "$@"; do
    label="${spec%%=*}"; policy="${spec#*=}"; source="${policy%%@*}"; principle=""
    [ "${policy}" = "${source}" ] || principle="@${policy#*@}"
    if [ "${source}" != "base" ]; then
        source="${CKPT_ROOT}/${source}/actor/lora_adapter"
        [ -f "${source}/adapter_config.json" ] || { echo "ERROR: no adapter at ${source}" >&2; exit 1; }
    fi
    args+=(--policy "${label}=${source}${principle}")
done
echo "literature games: job ${SLURM_JOB_ID} (${MORALGYM_CLUSTER}), out ${OUT}"
# shellcheck disable=SC2086
srun ${FIR_CONTAINER_EXEC} env PYTHONPATH="${PROJECT_ROOT}/src" \
    python "${PROJECT_ROOT}/pilots/literature_games/run.py" \
    --out "${OUT}" --n "${N:-120}" --conditions "${CONDITIONS:-tempting}" \
    --versions "${VERSIONS:-screen}" --max-tokens "${MAX_TOKENS:-10000}" \
    --games "${GAMES:-advice,pair,whistle}" "${args[@]}"
echo "done: ${OUT}"
