#!/bin/bash
# Upload run folders from the filesystem to HF (on an instance):
#   bash scripts/lambda/upload_run.sh <run> [<run> ...]
# To save space: student adapters and rollouts of every step, the resume state
# (optimizer, teacher adapter) of the latest step only; SFT runs cannot resume,
# so they get none. The folders stay complete on the filesystem.
set -uo pipefail
: "${SCRATCH:?}" "${LAMBDA_HF_REPO:?}"
for run in "$@"; do
    dir="${SCRATCH}/moralgym_verl_runs/${run}"
    [ -d "${dir}" ] || { echo "WARNING: no run folder ${dir}"; continue; }
    echo "uploading ${run} to ${LAMBDA_HF_REPO} runs/${run}"
    HF_HUB_OFFLINE=0 hf upload "${LAMBDA_HF_REPO}" "${dir}" "runs/${run}" --repo-type dataset \
        --exclude "*optim_world_size*" --exclude "*extra_state_world_size*" \
        --exclude "*teacher_lora_adapter*" --exclude "*/actor/huggingface/*" --exclude "hydra/*" >/dev/null \
        || { echo "WARNING: upload of ${run} failed; it is on the filesystem"; continue; }
    last="$(cat "${dir}/latest_checkpointed_iteration.txt" 2>/dev/null || true)"
    if [ -n "${last}" ] && [[ "${run}" != *_sft_* ]]; then
        HF_HUB_OFFLINE=0 hf upload "${LAMBDA_HF_REPO}" "${dir}/global_step_${last}" \
            "runs/${run}/global_step_${last}" --repo-type dataset >/dev/null \
            && echo "  resume state: global_step_${last}" \
            || echo "WARNING: upload of the resume state of ${run} failed"
    fi
done
