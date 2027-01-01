#!/bin/bash
# Life of one Lambda instance (started by submit.sh, runs on the instance):
# set up, run the submitted command, wait for the jobs it handed to the sbatch
# stand-in, upload, terminate the instance. Reads ~/job.env (settings, secrets,
# forwarded variables) and ~/job.cmd (the command, run from the repo root).
# The instance is terminated whatever happens, unless LAMBDA_KEEP=1: an idle
# instance costs as much as a working one.
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
set -a; . "${HOME}/job.env"; set +a
export SCRATCH="/lambda/nfs/${LAMBDA_FILESYSTEM}"
export MORALGYM_CLUSTER="lambda"
export USER="${LAMBDA_RUN_USER:-${USER}}"
export LAMBDA_JOB_DIR="${HOME}/lambda_jobs"
export PATH="${REPO_ROOT}/scripts/lambda/bin:${HOME}/venvs/moralgym/bin:${HOME}/.local/bin:${PATH}"

LOG_DIR="${SCRATCH}/logs_verl/lambda"
mkdir -p "${LOG_DIR}" "${LAMBDA_JOB_DIR}"
LOG_TAG="$(date +%y%m%d-%H%M)_${LAMBDA_INSTANCE_NAME}"
exec > >(tee -a "${LOG_DIR}/${LOG_TAG}.log") 2>&1
echo "instance ${LAMBDA_INSTANCE_NAME} (${LAMBDA_INSTANCE_ID}) $(date -u +%FT%TZ)"
echo "command: $(cat "${HOME}/job.cmd")"

finish() {
    # Logs to HF first: the filesystem cannot be read once no instance is up.
    if [ -n "${LAMBDA_LOG_REPO:-}" ]; then
        out="$(mktemp -d)"
        cp "${HOME}/node_run.log" "${out}/" 2>/dev/null
        for f in "${LAMBDA_JOB_DIR}"/*.out; do
            [ -f "${f}" ] || continue
            j="$(cat "${f}")"; id="$(basename "${f}" .out)"
            cp "${j}" "${j%.log}.err" "${j%.log}.cmd.sh" "${j%.log}.mem" "${out}/" 2>/dev/null
            echo "$(cat "${LAMBDA_JOB_DIR}/${id}.rc" 2>/dev/null || echo none)" > "${out}/${id}.exit_code"
        done
        HF_HUB_OFFLINE=0 hf upload "${LAMBDA_LOG_REPO}" "${out}" "lambda_logs/${LOG_TAG}" --repo-type dataset >/dev/null 2>&1 \
            && echo "logs: ${LAMBDA_LOG_REPO} lambda_logs/${LOG_TAG}" || echo "WARNING: log upload failed"
    fi
    if [ "${LAMBDA_KEEP:-0}" = "1" ]; then
        echo "LAMBDA_KEEP=1: instance left running. Terminate: bash scripts/lambda/status.sh kill ${LAMBDA_INSTANCE_NAME}"
        return
    fi
    sync
    for _ in $(seq 1 20); do
        python3 "${REPO_ROOT}/scripts/lambda/lambda_api.py" terminate "${LAMBDA_INSTANCE_ID}" && return
        sleep 30
    done
    echo "ERROR: could not terminate ${LAMBDA_INSTANCE_ID}; terminate it in the console" >&2
}
trap finish EXIT

timeout "${LAMBDA_SETUP_TIMEOUT:-3600}" bash "${REPO_ROOT}/scripts/lambda/node_setup.sh" \
    || { echo "ERROR: setup failed"; exit 1; }

cd "${REPO_ROOT}"
bash "${HOME}/job.cmd"
RC=$?
echo "command exit ${RC}"

# Wait for the background jobs; their exit codes are in <id>.rc.
for pidfile in "${LAMBDA_JOB_DIR}"/*.pid; do
    [ -f "${pidfile}" ] || continue
    id="$(basename "${pidfile}" .pid)"
    echo "waiting for job ${id} (log $(cat "${LAMBDA_JOB_DIR}/${id}.out"))"
    while kill -0 "$(cat "${pidfile}")" 2>/dev/null; do sleep 30; done
    jrc="$(cat "${LAMBDA_JOB_DIR}/${id}.rc" 2>/dev/null || echo unknown)"
    echo "job ${id} exit ${jrc} (124 = time limit)"
    [ "${jrc}" = "0" ] || RC=1
done

# Run folders touched on this instance -> HF (optional; they stay on the filesystem too).
if [ -n "${LAMBDA_HF_REPO:-}" ] && [ "${RC}" -eq 0 ]; then
    find "${SCRATCH}/moralgym_verl_runs" -mindepth 2 -maxdepth 2 -name code_version.txt -newer "${HOME}/job.env" \
        | while read -r f; do
            run="$(basename "$(dirname "${f}")")"
            echo "uploading ${run} to ${LAMBDA_HF_REPO}"
            hf upload "${LAMBDA_HF_REPO}" "$(dirname "${f}")" "runs/${run}" --private >/dev/null \
                || echo "WARNING: upload of ${run} failed; it is on the filesystem"
        done
fi
echo "done, exit ${RC} $(date -u +%FT%TZ)"
exit ${RC}
