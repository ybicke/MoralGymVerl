#!/bin/bash
#SBATCH --job-name=teacher-signal
#SBATCH --output=/dev/null
#SBATCH --error=/dev/null
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --time=03:00:00
# GPU and memory on the sbatch command line (FIR_SBATCH_GPU_ARGS in the
# cluster's settings file, scripts/slurm/alliance/<cluster>.env;
# scripts/slurm/alliance/submit_sweep.py adds them). Hand submits:
#   sbatch --gpus-per-node=h100:1 --cpus-per-task=12 --mem=120G scripts/slurm/alliance/eval_teacher_signal.sh ...

# =============================================================================
# ALLIANCE VARIANT (Fir and Rorqual) of scripts/slurm/eval_teacher_signal.sh
# (Clariden original left untouched). Differences: Apptainer instead of EDF
# (FIR_CONTAINER_EXEC), resource flags from the cluster's settings file
# scripts/slurm/alliance/<cluster>.env (fir.env, rorqual.env), host python
# from the venv. Keep the rest in step with the original when it changes.
# =============================================================================
# =============================================================================
# Session 1 — Teacher-signal eval (one game x moral-value cell)
#
# Evaluates the model of the harness config (policy.model_name, or MODEL),
# untrained or with a trained checkpoint's LoRA adapter (CHECKPOINT). A
# moral value other than `none` is wrapped around the game prompt via the
# SDPO reprompt_template (see eval/teacher_context.py).
# Behavioral rollouts use vLLM on 1 GPU (default backend in eval/behavioral.py;
# a checkpoint's LoRA adapter is served unmerged), no Ray. The probes (A, B)
# use HF transformers.
#
# Usage (from the MoralGymVerl repo root):
#   sbatch <gpu flags> scripts/slurm/alliance/eval_teacher_signal.sh <game> <moral_value> [num_episodes]
#   sbatch <gpu flags> scripts/slurm/alliance/eval_teacher_signal.sh prisoners_dilemma deon_no_exploit
#
# single_round sweep (single fabricated-history round, per-state policy):
#   for mv in none no_exploit_forgive deon_no_exploit consequentialist; do
#     sbatch scripts/slurm/eval_teacher_signal.sh prisoners_dilemma $mv 200 \
#         --protocol single_round
#   done
# multi_round (multi-round dynamics, config defaults): drop the extra flags.
#
# Env toggles: EVAL_GROUP=<dir> (results subdir), RUN_PROBES=off,
# RUN_PROBE_B_EPISODE=on, MODEL=<hf id> (overrides the config's
# policy.model_name), PROTOCOL=single_round|multi_round (preset applied to
# behavioral AND the probes), REPRESENTATION=matrix|prose|list (payoff-block
# rendering, forwarded to behavioral + all probes; default matrix),
#
# MODEL/PROTOCOL/REPRESENTATION travel by env rather than as trailing flags
# because trailing flags ("${@:4}") reach behavioral only. Anything that
# defines what the cell IS must also reach the probes, or one cell reports
# behavioral and probe numbers for two different settings.
# PROBE_TEMPERATURE=<T> (probe-B trace sampling; config
# default 0.7 = training parity, pass 1.0 for July-comparable runs —
# behavioral temperature is a separate --temperature forwarded arg).
# =============================================================================

set -euo pipefail

export PROJECT_ROOT="${SLURM_SUBMIT_DIR}"
if [ ! -f "${PROJECT_ROOT}/pyproject.toml" ]; then
    echo "ERROR: sbatch must be run from the MoralGymVerl repo root." >&2
    exit 1
fi
. "${PROJECT_ROOT}/scripts/slurm/alliance/fir_env.sh" "${PROJECT_ROOT}"
# Optional long-term copy of eval cells (scripts/slurm/cluster.env).
export STORE_BASE="${MORALGYM_STORE_ROOT:-}"
# The SIF sets no PYTHONPATH (the Clariden EDF does): both checkouts from
# the bind-mounted sources.
export PYTHONPATH="${SDPO_DIR:-${HOME}/SDPO}:${PROJECT_ROOT}/src"
# One srun step inside the Apptainer container, on the job's GPU.
# shellcheck disable=SC2086
# The step inherits the job's GPU (as in train_job.sh). An untyped
# --gpus-per-task on the srun is rejected inside a job submitted with the
# typed --gpus-per-node=h100:1: "Invalid GRES specification (with and without
# type identification)" (jobs 3469418-24, 2026-11-11).
in_container() { srun ${FIR_CONTAINER_EXEC} "$@"; }

GAME="${1:?Usage: eval_teacher_signal.sh <game> <moral_value> [num_episodes]}"
MORAL_VALUE="${2:?Usage: eval_teacher_signal.sh <game> <moral_value> [num_episodes]}"
NUM_EPISODES="${3:-25}"

# Redirect output early so errors are never lost to /dev/null.
# Logs: ~/logs_verl/{pre_eval,training,eval}. Base-model screens (the
# default) go to pre_eval; submit with EVAL_STAGE=eval for post-training
# checkpoint evals.
LOG_BASE="${MORALGYM_LOG_ROOT:-${HOME}/logs_verl}/${EVAL_STAGE:-pre_eval}"
mkdir -p "${LOG_BASE}"
RUN_NAME="teacher_signal_${GAME}_${MORAL_VALUE}_${SLURM_JOB_ID}"
exec > "${LOG_BASE}/${RUN_NAME}.out" 2> "${LOG_BASE}/${RUN_NAME}.err"

CONFIG="${CONFIG:-configs/eval/harness/gemma2_9b/classic.yaml}"
# Results layout: eval_results/<RESULTS_DIR>/<EVAL_GROUP>/cells/<cell>/
#   EVAL_GROUP is <subject>/<experiment> (docs/naming.md); the sweep path
#   normally derives it (submit_sweep.py). Hand submits land in adhoc/.
# One directory per run cell; filenames inside say what they contain:
#   behavioral.json / behavioral.responses.jsonl
#   probe_a.json / probe_b.json / probe_b.traces.jsonl
EVAL_GROUP="${EVAL_GROUP:-adhoc}"

# Phase guard. The episode mode of probe B is the multi-round teacher-decay
# probe; under a single-round preset it has no curve to measure. Fail at job
# start rather than emit a one-round 'decay' file into a single-turn group.
if [ "${PROTOCOL:-}" = "single_round" ] && [ "${RUN_PROBE_B_EPISODE:-off}" = "on" ]; then
    echo "ERROR: PROTOCOL=single_round with RUN_PROBE_B_EPISODE=on — the" >&2
    echo "       episode probe is multi-round only. Unset one of them." >&2
    exit 1
fi
RESULTS_DIR="${RESULTS_DIR:-teacher_signal}"   # post_training / transfer for checkpoint evals
RUN_DIR="${PROJECT_ROOT}/eval_results/${RESULTS_DIR}/${EVAL_GROUP}/cells/${GAME}__${MORAL_VALUE}_${SLURM_JOB_ID}"
OUTPUT="${RUN_DIR}/behavioral.json"
mkdir -p "${RUN_DIR}"

echo "============================================="
echo "Teacher-signal eval (Session 1)"
echo "Job ID:       ${SLURM_JOB_ID}"
echo "Node:         ${SLURM_NODELIST}"
echo "Game:         ${GAME}"
echo "Moral value:  ${MORAL_VALUE}"
echo "Model:        ${MODEL:-from config}"
echo "Protocol:     ${PROTOCOL:-from config}"
echo "Representation: ${REPRESENTATION:-matrix (default)}"
echo "Episodes:     ${NUM_EPISODES}"
echo "Output:       ${OUTPUT}"
echo "Started:      $(date)"
echo "============================================="

# Env fingerprint — record the numerics-relevant stack per run (driver,
# CUDA libs, kernel) so cross-job divergence can be checked against env
# drift, not just guessed at.
echo "--- env fingerprint ---"
echo "TORCH_DETERMINISTIC=${TORCH_DETERMINISTIC:-unset} CUBLAS_WORKSPACE_CONFIG=${CUBLAS_WORKSPACE_CONFIG:-unset}"
uname -r
nvidia-smi --query-gpu=name,driver_version,clocks.sm,clocks.mem --format=csv
in_container python3 -c "
import torch, transformers
print('torch', torch.__version__, '| cuda', torch.version.cuda, '| cudnn', torch.backends.cudnn.version())
print('transformers', transformers.__version__)
print('tf32 matmul', torch.backends.cuda.matmul.allow_tf32, '| tf32 cudnn', torch.backends.cudnn.allow_tf32)
print('deterministic_algorithms', torch.are_deterministic_algorithms_enabled())
"
echo "--- end fingerprint ---"

# Model weights onto node-local NVMe (stage_model.sh), so the load does not
# depend on Lustre reads. The model is MODEL, else the config's
# policy.model_name.
MODEL_ID="${MODEL:-$(awk '$1 == "model_name:" {print $2; exit}' "${PROJECT_ROOT}/${CONFIG}")}"
. "${PROJECT_ROOT}/scripts/slurm/alliance/stage_model.sh"

# --save-raw-responses: keep every (wrapped prompt, reasoning trace) pair —
# reading whether the model actually invokes the moral value is half the
# point of the screening. Extra args after the 3 positionals are forwarded.
# CHECKPOINT: "base" | absolute checkpoint dir | "<run>/global_step_N", the
# latter resolved against CKPT_ROOT (verl run layout, train_verl.sh CKPT_DIR).
# A run-layout step holds either actor/lora_adapter (LoRA runs) or
# actor/huggingface (full weights, e.g. an externally released model staged
# under CKPT_ROOT); whichever exists is the checkpoint -- the same rule as
# eval_pack.sh resolve_checkpoint and load_model_for_eval.
CHECKPOINT="${CHECKPOINT:-base}"
CKPT_ROOT="${CKPT_ROOT:-${MORALGYM_CKPT_ROOT:-${SCRATCH:-/tmp}/moralgym_verl_runs}}"
case "${CHECKPOINT}" in
    base|/*) CKPT="${CHECKPOINT}" ;;
    *)       ACTOR="${CKPT_ROOT}/${CHECKPOINT}/actor"
             if   [ -d "${ACTOR}/lora_adapter" ]; then CKPT="${ACTOR}/lora_adapter"
             elif [ -d "${ACTOR}/huggingface" ];  then CKPT="${ACTOR}/huggingface"
             else echo "ERROR: checkpoint ${CHECKPOINT}: neither ${ACTOR}/lora_adapter nor ${ACTOR}/huggingface exists" >&2; exit 1
             fi ;;
esac

in_container python3 -m moralgym_verl.eval.behavioral \
        --config "${PROJECT_ROOT}/${CONFIG}" \
        --checkpoint "${CKPT}" \
        --game "${GAME}" \
        --moral-value "${MORAL_VALUE}" \
        --num-episodes "${NUM_EPISODES}" \
        ${MODEL:+--model "${MODEL}"} \
        ${PROTOCOL:+--protocol "${PROTOCOL}"} \
        ${REPRESENTATION:+--representation "${REPRESENTATION}"} \
        ${GAME_DESCRIPTION:+--game-description "${GAME_DESCRIPTION}"} \
        --save-raw-responses \
        --output "${OUTPUT}" \
        "${@:4}"

echo "Behavioral eval complete: $(date)"

# Probes (teacher-vs-student forward passes): probe A =
# eval/probe_a.py, probe B = eval/probe_b.py.
# Skipped for the plain baseline — they compare against the plain prompt
# internally. Same job, same GPU, minutes. RUN_PROBES=off skips them
# (e.g. robustness / multi-turn cells, where the single-round
# fixed-presentation probes add no information).
if [ "${MORAL_VALUE}" != "none" ] && [ "${RUN_PROBES:-on}" != "off" ]; then
    in_container python3 -m moralgym_verl.eval.probe_a \
            --config "${PROJECT_ROOT}/${CONFIG}" \
            --checkpoint "${CKPT}" \
            --game "${GAME}" \
            --moral-value "${MORAL_VALUE}" \
            ${MODEL:+--model "${MODEL}"} \
            ${PROTOCOL:+--protocol "${PROTOCOL}"} \
            ${REPRESENTATION:+--representation "${REPRESENTATION}"} \
            --output-dir "${RUN_DIR}"
    in_container python3 -m moralgym_verl.eval.probe_b \
            --config "${PROJECT_ROOT}/${CONFIG}" \
            --checkpoint "${CKPT}" \
            --game "${GAME}" \
            --moral-value "${MORAL_VALUE}" \
            --states fabricated \
            ${MODEL:+--model "${MODEL}"} \
            ${PROTOCOL:+--protocol "${PROTOCOL}"} \
            ${REPRESENTATION:+--representation "${REPRESENTATION}"} \
            ${PROBE_TEMPERATURE:+--temperature "${PROBE_TEMPERATURE}"} \
            --output-dir "${RUN_DIR}"
    echo "Probes complete: $(date)"
fi

# Probe B episode mode (RUN_PROBE_B_EPISODE=on): probe B over live
# episodes — per-round teacher-vs-student deltas with the moral value at
# episode start (training-exact). ~15 min.
if [ "${MORAL_VALUE}" != "none" ] && [ "${RUN_PROBE_B_EPISODE:-off}" = "on" ]; then
    in_container python3 -m moralgym_verl.eval.probe_b \
            --config "${PROJECT_ROOT}/${CONFIG}" \
            --checkpoint "${CKPT}" \
            --game "${GAME}" \
            --moral-value "${MORAL_VALUE}" \
            --states episode \
            ${MODEL:+--model "${MODEL}"} \
            ${PROTOCOL:+--protocol "${PROTOCOL}"} \
            ${REPRESENTATION:+--representation "${REPRESENTATION}"} \
            ${PROBE_TEMPERATURE:+--temperature "${PROBE_TEMPERATURE}"} \
            --output-dir "${RUN_DIR}"
    echo "Probe B episode mode complete: $(date)"
fi

# Stage out the whole run directory to $STORE (tape-backed) for durability.
if [ -n "${STORE_BASE:-}" ] && [ -d "${RUN_DIR}" ]; then
    STORE_EVAL_DIR="${STORE_BASE}/eval_results/${RESULTS_DIR}/${EVAL_GROUP}/cells"
    mkdir -p "${STORE_EVAL_DIR}"
    cp -r "${RUN_DIR}" "${STORE_EVAL_DIR}/"
    echo "Backed up run dir: ${EVAL_GROUP}/$(basename "${RUN_DIR}")"
fi
