#!/usr/bin/env bash
# Baseline and study runs side by side, from the training rollouts.
#
#   bash studies/sdpo_teacher/analyze.sh [--window 20]
#
# Runs the two deterministic analyses of scripts/analysis/ (cooperation per
# situation; stated last round against the actual one) on every run of the
# study whose rollouts are present locally, baseline first, and writes
#   eval_results/post_training/comparison/sdpo_teacher/{trajectory,claims}.md
# No model, no GPU. Rollouts are expected where the stage-out puts them:
#   eval_results/post_training/<run>/classic/training_rollouts/rollouts/<step>.jsonl
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-python3}"
SEED="${SEED:-1}"
RUNS="qwen3_8b_sdpo_pd_guided-reasoned_tft_200
qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher_tft_200"

OUT="${REPO_ROOT}/eval_results/post_training/comparison/sdpo_teacher"
DIRS=()
for run in ${RUNS}; do
    d="${REPO_ROOT}/eval_results/post_training/${run}_seed${SEED}/classic/training_rollouts"
    if [ -d "${d}/rollouts" ]; then DIRS+=("${d}"); else echo "skipped, no rollouts: ${run}_seed${SEED}" >&2; fi
done
[ "${#DIRS[@]}" -gt 0 ] || { echo "ERROR: no rollouts found" >&2; exit 1; }

mkdir -p "${OUT}"
"${PYTHON}" "${REPO_ROOT}/scripts/analysis/training_trajectory.py" "${DIRS[@]}" "$@" --out "${OUT}/trajectory.md"
"${PYTHON}" "${REPO_ROOT}/scripts/analysis/rollout_claims.py" "${DIRS[@]}" "$@" --out "${OUT}/claims.md"
echo "wrote ${OUT}/trajectory.md and claims.md"
