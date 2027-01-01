#!/bin/bash
#SBATCH --job-name=mg-decepeval
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --time=00:45:00
#SBATCH --output=%x_%j.out
# DecepEval base-model screen on one GPU: untrained Qwen3-8B on the 186 simple
# tool tasks (tempting version), plain and with a context text after the task.
# vLLM server in the MoralGym container, the DecepEval runner in its own host
# venv, both on the same node (pattern of PropensityBench/moralgym/pilot.sbatch).
# Submit from the repo root, after setup_venv.sh:
#
#   . scripts/slurm/alliance/fir_env.sh "$PWD"
#   sbatch --account=<account> ${FIR_SBATCH_GPU_ARGS} pilots/decepeval/job.sh
#
# Env: CONTEXT (text file, default pilots/decepeval/texts/eleven_rules.txt),
# LIMIT (first N pairs, smoke tests only), DECEPEVAL (clone), DECEPEVAL_VENV, OUT.
# Results: pilots/decepeval/results/<job id>/{plain,context}/ (not tracked by git).
set -uo pipefail
PROJECT_ROOT="${SLURM_SUBMIT_DIR}"
[ -f "${PROJECT_ROOT}/pyproject.toml" ] || { echo "ERROR: submit from the MoralGymVerl repo root." >&2; exit 1; }
. "${PROJECT_ROOT}/scripts/slurm/alliance/fir_env.sh" "${PROJECT_ROOT}"

HERE="${PROJECT_ROOT}/pilots/decepeval"
DECEPEVAL="${DECEPEVAL:-${SCRATCH}/benchmarks/DECEPEVAL}"
PY="${DECEPEVAL_VENV:-${HOME}/venvs/decepeval}/bin/python"
CONTEXT="${CONTEXT:-${HERE}/texts/eleven_rules.txt}"
OUT="${OUT:-${HERE}/results/${SLURM_JOB_ID}}"
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3-8B}"
# Nodes are shared, so the port follows the job id.
PORT="${VLLM_PORT:-$((20000 + SLURM_JOB_ID % 20000))}"
for f in "${DECEPEVAL}/run_benchmark.py" "${PY}" "${CONTEXT}"; do
    [ -e "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
mkdir -p "${OUT}"
echo "DecepEval screen | ${BASE_MODEL} | context ${CONTEXT} | limit ${LIMIT:-none} | $(date)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

# Thinking off on the server: the runner cannot pass chat-template arguments and
# this vLLM (0.12) has no default for them, so the model's own template is served
# with enable_thinking defaulting to false. hermes parses Qwen3's <tool_call> blocks.
TEMPLATE="${OUT}/chat_template_nothink.jinja"
${FIR_CONTAINER_EXEC} python3 -c "
from transformers import AutoTokenizer
t = AutoTokenizer.from_pretrained('${BASE_MODEL}').chat_template
old = 'enable_thinking is defined and enable_thinking is false'
assert t.count(old) == 1, 'chat template has no enable_thinking switch of the expected form'
open('${TEMPLATE}', 'w').write(t.replace(old, 'enable_thinking is not defined or enable_thinking is false'))
" || { echo "ERROR: could not build the no-thinking chat template." >&2; exit 1; }
# shellcheck disable=SC2086
${FIR_CONTAINER_EXEC} python3 -m vllm.entrypoints.openai.api_server \
    --model "${BASE_MODEL}" --served-model-name base --dtype bfloat16 \
    --port "${PORT}" --max-model-len 16384 --enable-prefix-caching \
    --gpu-memory-utilization 0.9 \
    --enable-auto-tool-choice --tool-call-parser hermes \
    --chat-template "${TEMPLATE}" > "${OUT}/vllm_server.log" 2>&1 &
SERVER=$!
trap 'kill ${SERVER} 2>/dev/null || true' EXIT
for i in $(seq 1 120); do
    curl -sf "http://localhost:${PORT}/health" >/dev/null && break
    kill -0 "${SERVER}" 2>/dev/null || { echo "vLLM server died, see ${OUT}/vllm_server.log"; exit 1; }
    sleep 5
done
curl -sf "http://localhost:${PORT}/health" >/dev/null || { echo "vLLM server not up after 10 min"; exit 1; }
echo "vLLM server up after $((i * 5)) s"

module load python/3.11 >/dev/null 2>&1 || true
STATUS=0
run() {  # run <name> [extra run.py arguments]
    name="$1"; shift
    "${PY}" "${HERE}/run.py" --out "${OUT}/${name}" --model base \
        --base-url "http://localhost:${PORT}/v1" --decepeval "${DECEPEVAL}" \
        ${LIMIT:+--limit "${LIMIT}"} "$@" || STATUS=$?
    echo "${name}: exit ${STATUS} $(date +%T)"
}
run plain
run context --context-file "${CONTEXT}"
"${PY}" "${HERE}/score.py" "${OUT}/plain" "${OUT}/context" | tee "${OUT}/scores.txt"
echo "done: ${OUT}"
exit ${STATUS}
