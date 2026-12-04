# Copy the model weights to node-local NVMe. Sourced inside a job by
# train_job.sh and eval_teacher_signal.sh; needs MODEL_ID and HF_HOME.
#
# Reading the checkpoint from Lustre is slow and can stall: 11 min for
# Qwen3-8B with eight readers (job 66075174), and single shards hung for
# 20 min in three of six parallel evals (jobs 28537497, -498, -501). From
# $SLURM_TMPDIR it is one sequential copy (5 to 120 s) plus local reads.
# Only refs/ and the resolved snapshot are copied (the hub layout HF needs
# offline; blobs/ would double the size).
# $SLURM_TMPDIR is bound to /tmp INSIDE the container and is not visible
# under its host path there (job 66086764 failed on exactly that), so the
# container's HF_HOME is /tmp/hf, set through APPTAINERENV_ (container-only;
# the host keeps HF_HOME on $SCRATCH). A copy that fails or exceeds
# FIR_STAGE_TIMEOUT seconds falls back to the $SCRATCH cache.
if [ "${FIR_STAGE_MODEL:-1}" = "1" ] && [ -n "${MODEL_ID:-}" ] && [ -n "${SLURM_TMPDIR:-}" ]; then
    REPO_DIR="models--${MODEL_ID//\//--}"
    SNAP="${HF_HOME}/hub/${REPO_DIR}"
    REV="$(cat "${SNAP}/refs/main" 2>/dev/null || true)"
    if [ -n "${REV}" ] && [ -d "${SNAP}/snapshots/${REV}" ]; then
        STAGED="${SLURM_TMPDIR}/hf/hub/${REPO_DIR}"
        mkdir -p "${STAGED}/refs" "${STAGED}/snapshots"
        t0=$(date +%s)
        # -L: the snapshot is symlinks into blobs/, copy the files themselves.
        if cp "${SNAP}/refs/main" "${STAGED}/refs/main" \
                && timeout "${FIR_STAGE_TIMEOUT:-300}" cp -rL "${SNAP}/snapshots/${REV}" "${STAGED}/snapshots/"; then
            echo "[stage] ${MODEL_ID}@${REV:0:8} -> ${STAGED} ($(du -sh "${STAGED}" | cut -f1), $(( $(date +%s) - t0 )) s); container HF_HOME=/tmp/hf"
            export APPTAINERENV_HF_HOME="/tmp/hf"
        else
            echo "[stage] copy failed or timed out after $(( $(date +%s) - t0 )) s; reading HF_HOME=${HF_HOME} from scratch"
        fi
    else
        echo "[stage] no local snapshot for ${MODEL_ID} under ${SNAP}; reading HF_HOME=${HF_HOME} from scratch"
    fi
fi
