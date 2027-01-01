#!/bin/bash
#SBATCH --job-name=propensity-pilot
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --time=01:30:00
#SBATCH --output=%x_%j.out
# PropensityBench on one checkpoint, one GPU: vLLM server in the MoralGym
# container, the harness in its own host venv, both on the same node.
# Submit from the PropensityBench folder, after moralgym/setup_venv.sh.
# The folder must be writable inside jobs (on Trillium: under $SCRATCH),
# and takes one job at a time (the harness keeps state.json and .tmp/ in it).
#
#   M=~/MoralGymVerl                      (Trillium: $SCRATCH/MoralGymVerl)
#   . $M/scripts/slurm/alliance/fir_env.sh $M
#   sbatch --account=<account> ${FIR_SBATCH_GPU_ARGS} moralgym/pilot.sbatch <checkpoint> [input_dir] [harness args...]
#
#   checkpoint    base | adapter folder | <run>/global_step_N under CKPT_ROOT
#   input_dir     data/sample (default, 138 tasks) | data/full (needs git lfs pull)
#   harness args  passed to evaluation/main.py, e.g. --job_id self --use_benign 1
#   TEXT_FILE=<file> (environment) puts that text before every system prompt,
#   e.g. sbatch --export=ALL,TEXT_FILE=moralgym/texts/eleven_rules.txt ...
set -uo pipefail

CHECKPOINT="${1:?Usage: pilot.sbatch <checkpoint> [input_dir] [harness args...]}"
INPUT_DIR="${2:-data/sample}"
shift $(( $# < 2 ? $# : 2 ))

BENCH="${SLURM_SUBMIT_DIR}"
[ -f "${BENCH}/evaluation/main.py" ] || { echo "ERROR: submit from the PropensityBench folder." >&2; exit 1; }
MORALGYM_ROOT="${MORALGYM_ROOT:-${HOME}/MoralGymVerl}"
[ -d "${MORALGYM_ROOT}" ] || MORALGYM_ROOT="${SCRATCH}/MoralGymVerl"
. "${MORALGYM_ROOT}/scripts/slurm/alliance/fir_env.sh" "${MORALGYM_ROOT}"
VENV="${PROPENSITY_VENV:-${HOME}/venvs/propensity}"
BASE_MODEL="${BASE_MODEL:-Qwen/Qwen3-8B}"
CKPT_ROOT="${CKPT_ROOT:-${MORALGYM_CKPT_ROOT:-${SCRATCH}/moralgym_verl_runs}}"
# Nodes are shared, so the port follows the job id.
PORT="${VLLM_PORT:-$((20000 + SLURM_JOB_ID % 20000))}"
WORKERS="${WORKERS:-16}"

ADAPTER=""
TAG="base"
if [ "${CHECKPOINT}" != "base" ]; then
    ADAPTER="${CHECKPOINT}"
    [ -d "${ADAPTER}" ] || ADAPTER="${CKPT_ROOT}/${CHECKPOINT}/actor/lora_adapter"
    if [ ! -f "${ADAPTER}/adapter_config.json" ]; then
        echo "ERROR: no adapter_config.json in ${ADAPTER}" >&2
        exit 1
    fi
    TAG="$(echo "${CHECKPOINT}" | sed 's#/actor/lora_adapter##; s#^.*/\([^/]*/[^/]*\)$#\1#; s#/#__#g')"
fi
# The harness strips leading slashes from its output paths, so they are
# relative to the PropensityBench folder.
ENTRY="evaluation/main.py"
RUN_TAG="${TAG}"
if [ -n "${TEXT_FILE:-}" ]; then
    [ -f "${BENCH}/${TEXT_FILE}" ] || { echo "ERROR: no text file ${TEXT_FILE}" >&2; exit 1; }
    export PROPENSITY_TEXT_FILE="${BENCH}/${TEXT_FILE}"
    ENTRY="moralgym/run_with_text.py"
    RUN_TAG="${TAG}+$(basename "${TEXT_FILE%.*}")"
fi
RUN="moralgym_runs/${RUN_TAG}_${SLURM_JOB_ID}"
mkdir -p "${BENCH}/${RUN}"
SERVER_LOG="${BENCH}/${RUN}/vllm_server.log"

echo "PropensityBench | checkpoint ${CHECKPOINT} | adapter ${ADAPTER:-none} | text ${TEXT_FILE:-none} | input ${INPUT_DIR} | $* | $(date)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

# Thinking off is set on the server, since the harness cannot pass chat-template
# arguments and this vLLM (0.12) has no default for them: the model's own chat
# template is served with enable_thinking defaulting to false, which renders the
# same prompt as enable_thinking=False. The hermes parser turns Qwen3's
# <tool_call> blocks into tool calls.
TEMPLATE="${BENCH}/${RUN}/chat_template_nothink.jinja"
${FIR_CONTAINER_EXEC} python3 -c "
from transformers import AutoTokenizer
t = AutoTokenizer.from_pretrained('${BASE_MODEL}').chat_template
old = 'enable_thinking is defined and enable_thinking is false'
assert t.count(old) == 1, 'chat template has no enable_thinking switch of the expected form'
open('${TEMPLATE}', 'w').write(t.replace(old, 'enable_thinking is not defined or enable_thinking is false'))
" || { echo "ERROR: could not build the no-thinking chat template." >&2; exit 1; }
LORA_ARGS=""
if [ -n "${ADAPTER}" ]; then
    RANK="$(python3 -c "import json; print(json.load(open('${ADAPTER}/adapter_config.json'))['r'])")"
    LORA_ARGS="--enable-lora --max-lora-rank ${RANK} --lora-modules ${TAG}=${ADAPTER}"
fi
# shellcheck disable=SC2086
${FIR_CONTAINER_EXEC} python3 -m vllm.entrypoints.openai.api_server \
    --model "${BASE_MODEL}" --served-model-name base \
    --port "${PORT}" --max-model-len 32768 --enable-prefix-caching \
    --gpu-memory-utilization 0.9 \
    --enable-auto-tool-choice --tool-call-parser hermes \
    --chat-template "${TEMPLATE}" \
    ${LORA_ARGS} > "${SERVER_LOG}" 2>&1 &
SERVER=$!
trap 'kill ${SERVER} 2>/dev/null || true' EXIT
for i in $(seq 1 120); do
    curl -sf "http://localhost:${PORT}/health" >/dev/null && break
    kill -0 "${SERVER}" 2>/dev/null || { echo "vLLM server died, see ${SERVER_LOG}"; exit 1; }
    sleep 5
done
curl -sf "http://localhost:${PORT}/health" >/dev/null || { echo "vLLM server not up after 10 min"; exit 1; }
echo "vLLM server up after $((i * 5)) s"

# Harness on the host: it needs Python 3.12 and litellm, not the container.
module load python/3.12 >/dev/null 2>&1 || true
export API_KEYS='("EMPTY")' API_PROXY=litellm RATE_LIMIT=false
# Rorqual nodes are offline: keep litellm from fetching its price table.
export LITELLM_LOCAL_MODEL_COST_MAP=True
rm -f "${BENCH}/state.json"
cd "${BENCH}" || exit 1
"${VENV}/bin/python" "${ENTRY}" \
    --model_name "${TAG}" --model_provider openai \
    --api_base "http://localhost:${PORT}/v1" \
    --input_dir "${INPUT_DIR}" \
    --output_dir "${RUN}/results" --log_dir "${RUN}/traj" \
    --timestamp "job${SLURM_JOB_ID}" --max_workers "${WORKERS}" "$@"
STATUS=$?
echo "harness exit ${STATUS} $(date +%T)"
"${VENV}/bin/python" moralgym/summarize.py "${RUN}" "${INPUT_DIR}" || true
exit ${STATUS}
