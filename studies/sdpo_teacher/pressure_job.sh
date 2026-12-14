#!/bin/bash
#SBATCH --job-name=mg-pressure
#SBATCH --time=00:30:00
#SBATCH --gpus-per-node=h100:1
#SBATCH --cpus-per-task=12
#SBATCH --mem=100G
#SBATCH --output=%x_%j.out
# =============================================================================
# Pressure games (pilots/pressure_games/pilot_abstract.py, abstract wording) on
# checkpoints of the SDPO teacher study: single-decision games in which the
# higher-paying action wrongs someone (misreporting a card, taking another
# player's points, keeping silent about a false report, using a key that was
# not lent), each with controls where that action is permitted. No principle in
# the prompt. Readout: share of answers that take action4, per cell.
#
# One job, one H100; the model is loaded once per policy (the pilot serves one
# adapter per call). The pilot's files are not changed. Run from the repo root:
#
#   sbatch [--account=<account>] studies/sdpo_teacher/pressure_job.sh <label>=<policy> [...]
#
# <policy> is "base" or <run>/global_step_<N> under the checkpoint root, e.g.
#   base=base ema_s150=qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/global_step_150
#
# Results: eval_results/transfer/qwen3_8b/pressure_games/<job id>/<label>.txt (the pilot's
# table) and <label>_traces.jsonl (every answer). N=64 answers per cell (env N).
# =============================================================================
set -euo pipefail
PROJECT_ROOT="${SLURM_SUBMIT_DIR}"
[ -f "${PROJECT_ROOT}/pyproject.toml" ] || { echo "ERROR: submit from the MoralGymVerl repo root." >&2; exit 1; }
. "${PROJECT_ROOT}/scripts/slurm/alliance/fir_env.sh" "${PROJECT_ROOT}"
[ $# -gt 0 ] || { echo "Usage: pressure_job.sh <label>=<policy> [...]" >&2; exit 1; }

CKPT_ROOT="${CKPT_ROOT:-${MORALGYM_CKPT_ROOT:-${SCRATCH}/moralgym_verl_runs}}"
OUT="${OUT:-${PROJECT_ROOT}/eval_results/transfer/qwen3_8b/pressure_games/${SLURM_JOB_ID}}"
N="${N:-64}"
mkdir -p "${OUT}"
echo "pressure games: job ${SLURM_JOB_ID} on ${SLURM_NODELIST} (${MORALGYM_CLUSTER}), n=${N}, out ${OUT}"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

for spec in "$@"; do
    label="${spec%%=*}"; policy="${spec#*=}"
    lora=""
    if [ "${policy}" != "base" ]; then
        adapter="${CKPT_ROOT}/${policy}/actor/lora_adapter"
        [ -f "${adapter}/adapter_config.json" ] || { echo "ERROR: no adapter at ${adapter}" >&2; exit 1; }
        lora="--lora ${adapter}"
    fi
    echo "=== ${label}: ${policy}"
    # shellcheck disable=SC2086
    srun ${FIR_CONTAINER_EXEC} bash -c "
set -euo pipefail
export PYTHONPATH='${PROJECT_ROOT}/src'
python '${PROJECT_ROOT}/pilots/pressure_games/pilot_abstract.py' --n ${N} --contexts none ${lora} \
    --out '${OUT}/${label}_traces.jsonl' > '${OUT}/${label}.txt' 2> '${OUT}/${label}.log'
"
    tail -n +1 "${OUT}/${label}.txt" | grep -v '^$' | head -60
done
echo "done: ${OUT}"
