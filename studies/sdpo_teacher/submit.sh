#!/usr/bin/env bash
# Submit one training run of the SDPO teacher study (see README.md in this folder).
#
#   bash studies/sdpo_teacher/submit.sh <model> <setting> [run_name] [hydra overrides...]
#   DRY_RUN=1 bash studies/sdpo_teacher/submit.sh qwen3_4b baseline        # resolve only
#   bash studies/sdpo_teacher/submit.sh qwen3_4b frozenteacher
#
# <model> is a subfolder with a study.env (MODEL, ARM, STEPS). <setting> is
# "baseline" or the suffix of a study config:
#   baseline   configs/training/<MODEL>_sdpo_pd_<ARM>_tft_<STEPS>.yaml
#   <setting>  configs/training/<MODEL>_sdpo_pd_<ARM>-<setting>_tft_<STEPS>.yaml
#
# A thin wrapper around scripts/slurm/alliance/train_verl.sh: it resolves the
# config and pins the baseline's dataset, which the main launcher cannot
# derive from a run name that carries a setting. Everything else (naming
# checks, guards, seeding, resume) is the main launcher's.
# Env, passed through: SEED (default 1), GPUS (2), TIME (12:00:00).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
USAGE="Usage: submit.sh <model> <setting> [run_name] [overrides...]"
MODEL_DIR="${1:?${USAGE}}"; SETTING="${2:?${USAGE}}"; shift 2

[ -f "${HERE}/${MODEL_DIR}/study.env" ] || {
    echo "ERROR: no ${HERE}/${MODEL_DIR}/study.env (models: $(cd "${HERE}" && ls -d */ | tr -d / | xargs))" >&2; exit 1; }
. "${HERE}/${MODEL_DIR}/study.env"

if [ "${SETTING}" = "baseline" ]; then
    CONFIG="${MODEL}_sdpo_pd_${ARM}_tft_${BASELINE_STEPS:-${STEPS}}"
else
    CONFIG="${MODEL}_sdpo_pd_${ARM}-${SETTING}_tft_${STEPS}"
fi
[ -f "${REPO_ROOT}/configs/training/${CONFIG}.yaml" ] || {
    echo "ERROR: no configs/training/${CONFIG}.yaml for setting '${SETTING}'" >&2; exit 1; }

export DATASET_CONFIG="sdpo_pd_${ARM}_tft"
export SEED="${SEED:-1}" GPUS="${GPUS:-2}" TIME="${TIME:-12:00:00}"

exec bash "${REPO_ROOT}/scripts/slurm/alliance/train_verl.sh" "${CONFIG}" "$@"
