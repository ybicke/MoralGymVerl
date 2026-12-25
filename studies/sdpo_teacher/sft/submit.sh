#!/usr/bin/env bash
# Submit an SFT baseline run (sft/README.md).
#
#   bash studies/sdpo_teacher/sft/submit.sh <study model dir | sft config> [run_name] [overrides...]
#   ACCOUNT=def-zhijing TIME=08:00:00 GEN_STEPS=140 bash studies/sdpo_teacher/sft/submit.sh \
#       olmo3_7b_sft_pd_deon-open20_tft_200 trainer.total_training_steps=140
#
# Builds the RL dataset as for the matched SDPO run (same config and seed, so the
# same prompts), then submits sft_job.sh. Run name: <config>_seed<SEED>.
# Env: SEED (1), TIME (06:00:00), GPUS (1), GEN_STEPS (STEPS), ACCOUNT, DRY_RUN.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../../.." && pwd)"
USAGE="Usage: submit.sh <model | sft config> [run_name] [overrides...]"
TARGET="${1:?${USAGE}}"; shift
if [ -f "${HERE}/../${TARGET}/study.env" ]; then
    . "${HERE}/../${TARGET}/study.env"
    CONFIG_NAME="${MODEL}_sft_pd_${ARM}_tft_${STEPS}"
elif [[ "${TARGET}" =~ ^(.+)_sft_pd_(.+)_tft_([0-9]+)(_v[0-9]+)?$ ]]; then
    CONFIG_NAME="${TARGET}"
    MODEL="${BASH_REMATCH[1]}"; ARM="${BASH_REMATCH[2]}"; STEPS="${BASH_REMATCH[3]}"
else
    echo "ERROR: ${TARGET} is neither studies/sdpo_teacher/<model> nor an SFT config name" >&2
    exit 1
fi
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
SDPO_CONFIG="$("${FIR_HOST_PYTHON}" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1])).get('sdpo_config') or '')" "${CONFIG_FILE}")"
if [ -n "${SDPO_CONFIG}" ] && [ ! -f "${REPO_ROOT}/configs/training/${SDPO_CONFIG}.yaml" ]; then
    echo "ERROR: sdpo_config ${SDPO_CONFIG} not in configs/training" >&2; exit 1
fi
ENABLE_THINKING="$("${FIR_HOST_PYTHON}" -c "import sys, yaml; d = yaml.safe_load(open(sys.argv[1]))['data']; print(str((d.get('apply_chat_template_kwargs') or {}).get('enable_thinking', True)).lower())" "${CONFIG_FILE}")"
GPUS="${GPUS:-1}"
case "${GPUS}" in
    [1-4]) GPU_ARGS="--gpus-per-node=h100:${GPUS} --cpus-per-task=$(( 16 * GPUS )) --mem=$(( 120 * GPUS ))G"
           # Trillium (trillium.env): no --mem, cores follow the GPU share.
           [ "${FIR_NO_MEM:-0}" = "1" ] && GPU_ARGS="--gpus-per-node=h100:${GPUS} --cpus-per-task=$(( GPUS * FIR_NODE_CPUS / FIR_NODE_GPUS ))" ;;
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
echo "  teacher: ${SDPO_CONFIG:-pass-through templates (teacher prompt from the dataset)}"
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

OUTPUT_DIR="${MORALGYM_LOG_ROOT:-${HOME}/logs_verl}/training"
mkdir -p "${OUTPUT_DIR}"
export REPO_ROOT CONFIG_NAME RUN_NAME EXTRA_ARGS OUTPUT_DIR MODEL_ID SEED GEN_STEPS DATASET_DIR
export ENABLE_THINKING SDPO_CONFIG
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
