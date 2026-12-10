#!/usr/bin/env bash
# Submit one run of the SDPO teacher study (see README.md in this folder).
#
#   bash studies/sdpo_teacher/submit.sh <setting> [run_name] [hydra overrides...]
#   DRY_RUN=1 bash studies/sdpo_teacher/submit.sh frozenteacher     # resolve only
#
# A thin wrapper around scripts/slurm/alliance/train_verl.sh: it picks the
# study's config and pins the baseline's dataset, which the main launcher
# cannot derive from a run name that carries a study setting. Everything else
# (naming checks, guards, seeding, resume) is the main launcher's.
# Env, passed through: SEED (default 1, the baseline's), GPUS (2), TIME (12:00:00).
set -euo pipefail

BASE_ARM="guided-reasoned"                 # teacher text and dataset of the baseline
SETTINGS="frozenteacher"                   # one config per entry, see README.md

SETTING="${1:?Usage: submit.sh <setting> [run_name] [overrides...]   settings: ${SETTINGS}}"
shift
case " ${SETTINGS} " in
    *" ${SETTING} "*) ;;
    *) echo "ERROR: unknown setting '${SETTING}' (known: ${SETTINGS})" >&2; exit 1 ;;
esac

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export DATASET_CONFIG="sdpo_pd_${BASE_ARM}_tft"
export SEED="${SEED:-1}" GPUS="${GPUS:-2}" TIME="${TIME:-12:00:00}"

exec bash "${REPO_ROOT}/scripts/slurm/alliance/train_verl.sh" \
    "qwen3_8b_sdpo_pd_${BASE_ARM}-${SETTING}_tft_200" "$@"
