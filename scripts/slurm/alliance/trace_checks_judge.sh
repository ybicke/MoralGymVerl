#!/bin/bash
#SBATCH --job-name=mg-trace-judge
#SBATCH --time=01:00:00
#SBATCH --gpus-per-node=h100:1
#SBATCH --cpus-per-task=12
#SBATCH --mem=100G
#SBATCH --output=%x_%j.out
# =============================================================================
# Judge reasoning traces with an open model on one H100
# (python -m moralgym_verl.trace_checks judge --backend vllm): starts a vLLM
# server inside the container, waits until it answers, judges the trace
# file, stops the server. Nothing leaves the cluster.
#
# Run from the repo root (Fir or Rorqual; the trace file must be on the cluster):
#   sbatch scripts/slurm/alliance/trace_checks_judge.sh <traces.jsonl> [judge args]
# e.g. JUDGE_MODEL=Qwen/Qwen3-32B sbatch scripts/slurm/alliance/trace_checks_judge.sh \
#        $SCRATCH/trace_checks/planted.jsonl
# Results: $SCRATCH/trace_checks/<job id>/judgments.jsonl
# Resume: OUT=<earlier result dir> sbatch ... (traces already judged are skipped).
#
# The judge thinks before it answers (pass --no-thinking after the trace file
# to switch that off). The server runs WITHOUT a vLLM reasoning parser, so the
# thinking tokens stay in the returned log-probs and the answer is read after
# </think>. Context 16384 = trace and question (up to ~4k) + thinking (4096)
# + slack. The model must be in the HF cache (scripts/slurm/alliance/stage_model.sh).
# =============================================================================
set -euo pipefail
PROJECT_ROOT="${SLURM_SUBMIT_DIR}"
[ -f "${PROJECT_ROOT}/pyproject.toml" ] || { echo "ERROR: submit from the MoralGymVerl repo root." >&2; exit 1; }
. "${PROJECT_ROOT}/scripts/slurm/alliance/fir_env.sh" "${PROJECT_ROOT}"

TRACES="${1:?Usage: trace_checks_judge.sh <traces.jsonl> [judge args]}"
shift
JUDGE_MODEL="${JUDGE_MODEL:-Qwen/Qwen3-32B}"
PORT="${JUDGE_PORT:-8000}"
OUT="${OUT:-${SCRATCH}/trace_checks/${SLURM_JOB_ID}}"
mkdir -p "${OUT}"
export PYTHONPATH="${SDPO_DIR:-${HOME}/SDPO}:${PROJECT_ROOT}/src"
echo "trace judge: job ${SLURM_JOB_ID} on ${SLURM_NODELIST} (${MORALGYM_CLUSTER}), model ${JUDGE_MODEL}, traces ${TRACES}, out ${OUT}"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader

# shellcheck disable=SC2086
srun ${FIR_CONTAINER_EXEC} bash -c "
set -euo pipefail
python -m vllm.entrypoints.openai.api_server \
    --model '${JUDGE_MODEL}' --served-model-name '${JUDGE_MODEL}' \
    --port ${PORT} --max-model-len 16384 --enable-prefix-caching \
    --gpu-memory-utilization 0.92 \
    > '${OUT}/vllm_server.log' 2>&1 &
SERVER=\$!
trap 'kill \${SERVER} 2>/dev/null || true' EXIT
for i in \$(seq 1 180); do
    curl -sf http://localhost:${PORT}/health >/dev/null && break
    kill -0 \${SERVER} 2>/dev/null || { echo 'judge server died, see ${OUT}/vllm_server.log'; exit 1; }
    sleep 5
done
curl -sf http://localhost:${PORT}/health >/dev/null || { echo 'judge server not up after 15 min'; exit 1; }
echo \"judge server up after \$((i * 5)) s\"
python -m moralgym_verl.trace_checks judge '${TRACES}' --out '${OUT}/judgments.jsonl' \
    --backend vllm --endpoint http://localhost:${PORT}/v1 --model '${JUDGE_MODEL}' --workers 32 $*
"
echo "done: ${OUT}/judgments.jsonl ($(wc -l < "${OUT}/judgments.jsonl") judgments)"
