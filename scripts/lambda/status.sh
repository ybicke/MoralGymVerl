#!/bin/bash
# Look at Lambda instances from the local machine.
#   status.sh                 running instances (each one is billed)
#   status.sh types           instance types, prices, regions with capacity
#   status.sh log <name>      follow the instance log, then the job's log
#   status.sh ssh <name> [command...]
#   status.sh result [name]   logs of finished instances, from HF into ~/lambda_logs
#   status.sh kill <name>     terminate (the instance disk is lost; the filesystem stays)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
set -a; . "${HERE}/settings.env"; . "${LAMBDA_SECRETS:-${HOME}/.config/moralgym/lambda_secrets.env}"; set +a
API=(python3 "${HERE}/lambda_api.py")
on() {
    local ip; ip="$("${API[@]}" ip "$1")"; shift
    ssh -i "${LAMBDA_SSH_KEY_FILE}" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "ubuntu@${ip}" "$@"
}
case "${1:-list}" in
    list) "${API[@]}" list ;;
    types) "${API[@]}" types ;;
    kill) "${API[@]}" terminate "${2:?instance name}" ;;
    ssh) name="${2:?instance name}"; shift 2; on "${name}" "$@" ;;
    # Setup and hand-off are in node_run.log; once a job runs, its own log and .err.
    log) on "${2:?instance name}" 'tail -n 40 ~/node_run.log; f=$(cat ~/lambda_jobs/*.out 2>/dev/null | tail -1);
             [ -n "$f" ] && { echo "--- $f"; tail -n 30 -F "$f" "${f%.log}.err"; }' ;;
    result)
        HF_TOKEN="${HF_TOKEN}" uvx --quiet --from huggingface_hub hf download "${LAMBDA_LOG_REPO}" --repo-type dataset \
            --include "lambda_logs/*${2:-}*" --local-dir "${HOME}/lambda_logs" >/dev/null
        for d in "${HOME}/lambda_logs/lambda_logs/"*"${2:-}"*/; do
            echo "${d}: exit codes $(cat "${d}"*.exit_code 2>/dev/null | tr '\n' ' ')"
        done ;;
    *) sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 1 ;;
esac
