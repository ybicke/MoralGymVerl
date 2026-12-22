#!/usr/bin/env bash
# Baseline and study runs of one model side by side, from the training rollouts.
#
#   bash studies/sdpo_teacher/analyze.sh <model> [--window 20]
#
# Runs the two deterministic analyses of scripts/analysis/ (cooperation per
# situation; stated last round against the actual one) on the model's baseline
# and on every setting that has a config, as far as rollouts are present
# locally, and writes
#   eval_results/post_training/comparison/sdpo_teacher/<model>/analysis/{trajectory,claims}.md
# No model, no GPU. Rollouts are expected where the stage-out puts them:
#   eval_results/post_training/<run>/classic/training_rollouts/rollouts/<step>.jsonl
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
MODEL_DIR="${1:?Usage: analyze.sh <model> [--window N]}"; shift
[ -f "${HERE}/${MODEL_DIR}/study.env" ] || { echo "ERROR: no ${HERE}/${MODEL_DIR}/study.env" >&2; exit 1; }
. "${HERE}/${MODEL_DIR}/study.env"
PYTHON="${PYTHON:-python3}"
SEED="${SEED:-1}"

RUNS=("${MODEL}_sdpo_pd_${ARM}_tft_${BASELINE_STEPS:-${STEPS}}")   # BASELINE_STEPS: baseline with another length
for cfg in "${REPO_ROOT}/configs/training/${MODEL}_sdpo_pd_${ARM}-"*"_tft_${STEPS}.yaml"; do
    [ -f "${cfg}" ] && RUNS+=("$(basename "${cfg}" .yaml)")
done

DIRS=()
for run in "${RUNS[@]}"; do
    d="${REPO_ROOT}/eval_results/post_training/${run}_seed${SEED}/classic/training_rollouts"
    if [ -d "${d}/rollouts" ]; then DIRS+=("${d}"); else echo "skipped, no rollouts: ${run}_seed${SEED}" >&2; fi
done
[ "${#DIRS[@]}" -gt 0 ] || { echo "ERROR: no rollouts found for ${MODEL_DIR}" >&2; exit 1; }

OUT="${REPO_ROOT}/eval_results/post_training/comparison/sdpo_teacher/${MODEL_DIR}/analysis"
mkdir -p "${OUT}"
"${PYTHON}" "${REPO_ROOT}/scripts/analysis/training_trajectory.py" "${DIRS[@]}" "$@" --out "${OUT}/trajectory.md"
"${PYTHON}" "${REPO_ROOT}/scripts/analysis/rollout_claims.py" "${DIRS[@]}" "$@" --out "${OUT}/claims.md"
echo "wrote ${OUT}/trajectory.md and claims.md"
