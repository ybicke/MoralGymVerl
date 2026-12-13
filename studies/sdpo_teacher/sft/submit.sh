#!/usr/bin/env bash
# Submit the SFT baseline of the SDPO teacher study (../README.md, sft/README.md).
#
#   bash studies/sdpo_teacher/sft/submit.sh <model> [run_name] [hydra overrides...]
#   DRY_RUN=1 bash studies/sdpo_teacher/sft/submit.sh qwen3_4b             # resolve only
#   bash studies/sdpo_teacher/sft/submit.sh qwen3_4b                        # full run
#   GEN_STEPS=2 TIME=00:30:00 bash studies/sdpo_teacher/sft/submit.sh qwen3_4b \
#       qwen3_4b_sft_pd_guided-reasoned2_tft_smoke trainer.total_training_steps=2
#
# Config: configs/training/<MODEL>_sft_pd_<ARM>_tft_<STEPS>.yaml (study.env).
# Run name: the config name + _seed<SEED>, unless given (smokes: *_smoke).
# One job on one H100: (1) teacher answers with vLLM, (2) SFT, both in the
# training container (sft_job.sh). Stage 1 is skipped when the run's answers
# exist already, so a resubmit after a failed SFT does not regenerate them.
#
# The RL dataset is generated here exactly as for the SDPO runs (dataset
# config sdpo_pd_<ARM>_tft, 8,000 train / 256 val rows, seed SEED), so the
# prompts and their order match theirs.
#
# Env: SEED (1), TIME (06:00:00), GPUS (1; 2 for the 8B), GEN_STEPS (STEPS: SDPO steps whose prompts get
# answers, 16 prompts x 16 answers each), ACCOUNT, DRY_RUN.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../../.." && pwd)"
USAGE="Usage: submit.sh <model> [run_name] [overrides...]"
MODEL_DIR="${1:?${USAGE}}"; shift
[ -f "${HERE}/../${MODEL_DIR}/study.env" ] || {
    echo "ERROR: no studies/sdpo_teacher/${MODEL_DIR}/study.env" >&2; exit 1; }
. "${HERE}/../${MODEL_DIR}/study.env"

CONFIG_NAME="${MODEL}_sft_pd_${ARM}_tft_${STEPS}"
CONFIG_FILE="${REPO_ROOT}/configs/training/${CONFIG_NAME}.yaml"
[ -f "${CONFIG_FILE}" ] || { echo "ERROR: no ${CONFIG_FILE}" >&2; exit 1; }

SEED="${SEED:-1}"
if [ $# -gt 0 ] && [[ "$1" != *=* ]]; then
    RUN_NAME="$1"; shift
else
    RUN_NAME="${CONFIG_NAME}_seed${SEED}"
fi
EXTRA_ARGS="$*"
GEN_STEPS="${GEN_STEPS:-${STEPS}}"
DATASET_CONFIG="sdpo_pd_${ARM}_tft"

. "${REPO_ROOT}/scripts/slurm/alliance/fir_env.sh" "${REPO_ROOT}"
ACCOUNT="${ACCOUNT:-${SLURM_ACCOUNT:?set SLURM_ACCOUNT in scripts/slurm/cluster.env}}"
MORALGYM_CKPT_ROOT="${MORALGYM_CKPT_ROOT:-${SCRATCH}/moralgym_verl_runs}"
DATASET_DIR="${SCRATCH}/moralgym_verl_datasets/${RUN_NAME}"
TIME="${TIME:-06:00:00}"
MODEL_ID="$("${FIR_HOST_PYTHON}" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['model']['partial_pretrain'])" "${CONFIG_FILE}")"
# The teacher answers use the chat template as the SFT config does (and SDPO).
ENABLE_THINKING="$("${FIR_HOST_PYTHON}" -c "import sys, yaml; d = yaml.safe_load(open(sys.argv[1]))['data']; print(str((d.get('apply_chat_template_kwargs') or {}).get('enable_thinking', True)).lower())" "${CONFIG_FILE}")"
GPUS="${GPUS:-1}"
case "${GPUS}" in
    [1-4]) GPU_ARGS="--gpus-per-node=h100:${GPUS} --cpus-per-task=$(( 16 * GPUS )) --mem=$(( 120 * GPUS ))G" ;;
    *) echo "ERROR: GPUS must be 1-4, got '${GPUS}'" >&2; exit 1 ;;
esac

if [ -f "${MORALGYM_CKPT_ROOT}/${RUN_NAME}/latest_checkpointed_iteration.txt" ]; then
    echo "ERROR: ${MORALGYM_CKPT_ROOT}/${RUN_NAME} has checkpoints; SFT runs do not resume." >&2
    echo "  Move the dir away or pick another run name." >&2
    exit 1
fi

echo "SFT baseline (${MORALGYM_CLUSTER})"
echo "  config:  configs/training/${CONFIG_NAME}.yaml"
echo "  run:     ${RUN_NAME}"
echo "  model:   ${MODEL_ID}"
echo "  dataset: configs/datasets/${DATASET_CONFIG}.yaml (seed ${SEED}) -> ${DATASET_DIR}"
echo "  answers: ${GEN_STEPS} steps x 16 prompts x 16 = $(( GEN_STEPS * 256 ))"
echo "  ckpts:   ${MORALGYM_CKPT_ROOT}/${RUN_NAME}"
echo "  thinking: ${ENABLE_THINKING} (chat template)"
echo "  gpus:    ${GPUS} H100 (${GPU_ARGS}), time ${TIME}, account ${ACCOUNT}"
echo "  hydra:   ${EXTRA_ARGS:-<none>}"
if [ -n "${DRY_RUN:-}" ]; then
    echo "DRY_RUN: stopping before dataset generation and sbatch."
    exit 0
fi

PYTHONPATH="${REPO_ROOT}/src:${PYTHONPATH:-}" "${FIR_HOST_PYTHON}" -m moralgym_verl.training.dataset \
    --config "${REPO_ROOT}/configs/datasets/${DATASET_CONFIG}.yaml" \
    --output-dir "${DATASET_DIR}" \
    --n-train 8000 --n-val 256 --seed "${SEED}"

OUTPUT_DIR="${HOME}/logs_verl/training"
mkdir -p "${OUTPUT_DIR}"
export REPO_ROOT CONFIG_NAME RUN_NAME EXTRA_ARGS OUTPUT_DIR MODEL_ID SEED GEN_STEPS DATASET_DIR
export ENABLE_THINKING
export MORALGYM_DIR="${MORALGYM_DIR:-${REPO_ROOT}}" SDPO_DIR="${SDPO_DIR:-${HOME}/SDPO}"
export MORALGYM_CKPT_ROOT MORALGYM_STORE_ROOT="${MORALGYM_STORE_ROOT:-}"

# shellcheck disable=SC2086
sbatch \
    --job-name="mg-sft" \
    --account="${ACCOUNT}" \
    --nodes=1 --ntasks-per-node=1 \
    --time="${TIME}" \
    ${GPU_ARGS} \
    --output="${OUTPUT_DIR}/%j_${RUN_NAME}.log" \
    --error="${OUTPUT_DIR}/%j_${RUN_NAME}.err" \
    --export=ALL \
    "${HERE}/sft_job.sh"
