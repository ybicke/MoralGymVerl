#!/bin/bash
# Run a launcher of this repo on a fresh Lambda Cloud instance, from the local
# machine. The instance checks out the pushed commit, runs the command with
# scripts/lambda/bin/sbatch standing in for Slurm, and terminates itself when
# the job ends (README.md).
#
#   SEED=1 TIME=20:00:00 bash scripts/lambda/submit.sh scripts/slurm/alliance/train_verl.sh <config> [overrides...]
#   SEED=2 bash scripts/lambda/submit.sh studies/sdpo_teacher/sft/submit.sh qwen3_8b_sft_pd_deon_tft_200
#   DRY_RUN=1 ...      resolve locally with the Lambda settings; no instance, no cost
#
# Env: the launcher's own variables (SEED GPUS TIME DATASET_CONFIG DATASET_SEED
# MODEL_ID GEN_STEPS MEM, plus any named in LAMBDA_FORWARD), LAMBDA_INSTANCE_TYPE
# and LAMBDA_REGION (settings.env), LAMBDA_KEEP=1 (do not terminate at the end),
# LAMBDA_NAME (instance name; default from the command and seed).
set -euo pipefail
[ $# -gt 0 ] || { sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/../.." && pwd)"
_type="${LAMBDA_INSTANCE_TYPE:-}"; _region="${LAMBDA_REGION:-}"
set -a; . "${HERE}/settings.env"; set +a
LAMBDA_INSTANCE_TYPE="${_type:-${LAMBDA_INSTANCE_TYPE}}"; LAMBDA_REGION="${_region:-${LAMBDA_REGION}}"
API=(python3 "${HERE}/lambda_api.py")
FORWARD="SEED GPUS TIME DATASET_CONFIG DATASET_SEED MODEL_ID GEN_STEPS MEM LAMBDA_KEEP ${LAMBDA_FORWARD:-}"

# DRY_RUN: the launcher's own dry run, here, with the Lambda cluster settings.
if [ -n "${DRY_RUN:-}" ]; then
    export MORALGYM_CLUSTER=lambda SCRATCH="/lambda/nfs/${LAMBDA_FILESYSTEM}"
    export MORALGYM_VENV="${REPO_ROOT}/.venv" SLURM_ACCOUNT=lambda
    cd "${REPO_ROOT}" && exec bash "$@"
fi

SECRETS="${LAMBDA_SECRETS:-${HOME}/.config/moralgym/lambda_secrets.env}"
[ -f "${SECRETS}" ] || { echo "ERROR: no ${SECRETS} (scripts/lambda/README.md)" >&2; exit 1; }
set -a; . "${SECRETS}"; set +a
: "${LAMBDA_API_KEY:?missing in ${SECRETS}}" "${HF_TOKEN:?missing in ${SECRETS}}"

# The instance clones from GitHub: the commit must be there, and local edits
# to tracked code would silently not run (untracked files are not checked).
COMMIT="$(git -C "${REPO_ROOT}" rev-parse HEAD)"
ORIGIN="$(git -C "${REPO_ROOT}" remote get-url origin)"
git -C "${REPO_ROOT}" fetch --quiet origin
[ -n "$(git -C "${REPO_ROOT}" branch -r --contains "${COMMIT}")" ] \
    || { echo "ERROR: commit ${COMMIT:0:7} is not on GitHub; push first." >&2; exit 1; }
DIRTY="$(git -C "${REPO_ROOT}" status --porcelain --untracked-files=no -- src configs scripts studies patches | head -20)"
if [ -n "${DIRTY}" ]; then
    echo "ERROR: uncommitted changes in code or configs would not reach the instance:" >&2
    echo "${DIRTY}" >&2
    echo "Commit and push them, or set LAMBDA_ALLOW_DIRTY=1." >&2
    [ "${LAMBDA_ALLOW_DIRTY:-0}" = "1" ] || exit 1
fi

# Instance name: mg-<last path-free argument that is not an override>-s<seed>.
if [ -z "${LAMBDA_NAME:-}" ]; then
    label=""
    for a in "$@"; do [[ "${a}" == *=* || "${a}" == */* || "${a}" == -* ]] || label="${a}"; done
    LAMBDA_NAME="mg-${label:-job}${SEED:+-s${SEED}}"
fi
LAMBDA_NAME="$(echo "${LAMBDA_NAME}" | tr -c 'a-zA-Z0-9-\n' '-' | cut -c1-60)"

echo "Lambda: ${LAMBDA_INSTANCE_TYPE} in ${LAMBDA_REGION}, filesystem ${LAMBDA_FILESYSTEM}"
echo "  name:    ${LAMBDA_NAME}"
echo "  commit:  ${COMMIT:0:7}"
echo "  command: bash $*"
IID="$("${API[@]}" launch "${LAMBDA_INSTANCE_TYPE}" "${LAMBDA_REGION}" "${LAMBDA_SSH_KEY_NAME}" "${LAMBDA_FILESYSTEM}" "${LAMBDA_NAME}")" \
    || { echo "${IID}"; echo "Capacity by type and region:"; "${API[@]}" types | grep -i h100 || true; exit 1; }
echo "  id:      ${IID} (billed from now)"

# From here a failure must not leave a billed, idle instance behind.
abort() { echo "ERROR: hand-off failed at step '${STEP:-?}', terminating ${IID}" >&2; "${API[@]}" terminate "${IID}" >&2; exit 1; }
STEP="wait for boot"; IP="$("${API[@]}" wait "${IID}")" || abort
# Instance IPs are reused, so host keys are not recorded.
SSH=(ssh -i "${LAMBDA_SSH_KEY_FILE}" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=15 "ubuntu@${IP}")
STEP="ssh"
for _ in $(seq 1 30); do "${SSH[@]}" true 2>/dev/null && break; sleep 10; done
"${SSH[@]}" true || abort

# job.env: settings, secrets and the forwarded launcher variables.
STEP="copy job.env"
{
    grep -E '^LAMBDA_[A-Z_]+=' "${HERE}/settings.env" | grep -v '^LAMBDA_SSH_KEY_FILE='
    printf 'LAMBDA_INSTANCE_ID=%q\nLAMBDA_INSTANCE_NAME=%q\n' "${IID}" "${LAMBDA_NAME}"
    for v in LAMBDA_API_KEY HF_TOKEN WANDB_API_KEY ${FORWARD}; do
        if [ -n "${!v:-}" ]; then printf '%s=%q\n' "${v}" "${!v}"; fi
    done
} | "${SSH[@]}" 'umask 077; cat > ~/job.env' || abort
STEP="copy job.cmd"
{ printf 'bash'; printf ' %q' "$@"; echo; } | "${SSH[@]}" 'cat > ~/job.cmd' || abort

# Clone the commit and start node_run.sh detached from this SSH session.
STEP="clone and start"
"${SSH[@]}" "git clone --quiet '${ORIGIN}' ~/MoralGymVerl && git -C ~/MoralGymVerl checkout --quiet '${COMMIT}'" || abort
# -f and full redirection: ssh returns at once instead of waiting for the job.
"${SSH[@]}" -f "setsid nohup bash ~/MoralGymVerl/scripts/lambda/node_run.sh > ~/node_run.log 2>&1 < /dev/null &" || abort

echo ""
echo "Started. The instance terminates itself when the job ends${LAMBDA_KEEP:+ (LAMBDA_KEEP set: it will NOT)}."
echo "  follow:  bash scripts/lambda/status.sh log ${LAMBDA_NAME}"
echo "  all:     bash scripts/lambda/status.sh"
echo "  stop:    bash scripts/lambda/status.sh kill ${LAMBDA_NAME}"
