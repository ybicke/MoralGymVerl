#!/bin/bash
# Prepare a fresh Lambda instance (run by node_run.sh, on the instance).
# Idempotent; what is on the filesystem ($SCRATCH) is done once, the rest
# (Apptainer, venv, SDPO) is rebuilt per instance in about two minutes.
#   1. Apptainer (the version of the Alliance clusters)
#   2. host venv for the submit-time scripts, pinned to Trillium's versions so
#      a regenerated dataset is the one a resumed run was trained on
#   3. SDPO at the pinned commit + patches
#   4. container image from HF, onto the filesystem
#   5. scripts/slurm/cluster.env
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${SCRATCH:?}" "${LAMBDA_SIF_REPO:?}"
VENV="${HOME}/venvs/moralgym"
SIF="${SCRATCH}/containers/moralgym-verl-fir.sif"

echo "[1/5] Apptainer"
if ! command -v apptainer >/dev/null; then
    curl -fsSL -o /tmp/apptainer.deb \
        https://github.com/apptainer/apptainer/releases/download/v1.3.5/apptainer_1.3.5_amd64.deb
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q /tmp/apptainer.deb >/dev/null
fi
apptainer --version

echo "[2/5] Host venv: ${VENV}"
if [ ! -x "${VENV}/bin/python" ]; then
    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1
    export PATH="${HOME}/.local/bin:${PATH}"
    uv venv --quiet --python 3.11 "${VENV}"
    uv pip install --quiet --python "${VENV}/bin/python" \
        numpy==2.4.2 pandas==3.0.5 pyarrow==25.0.0 pyyaml==6.0.3 scipy==1.17.1 \
        datasets==5.0.1 huggingface_hub==1.33.0 matplotlib
fi
"${VENV}/bin/python" -c "import yaml, pandas, pyarrow, numpy; print('      venv ok, pandas', pandas.__version__)"

echo "[3/5] SDPO"
bash "${REPO_ROOT}/scripts/setup/checkout_sdpo.sh" "${HOME}/SDPO"

echo "[4/5] Container image: ${SIF}"
if [ ! -f "${SIF}" ]; then
    mkdir -p "$(dirname "${SIF}")"
    "${VENV}/bin/hf" download "${LAMBDA_SIF_REPO}" moralgym-verl-fir.sif \
        --repo-type dataset --local-dir "$(dirname "${SIF}")" >/dev/null
fi
ls -lh "${SIF}"

echo "[5/5] cluster.env"
cat > "${REPO_ROOT}/scripts/slurm/cluster.env" <<'EOF'
# Lambda Cloud, written by scripts/lambda/node_setup.sh.
SLURM_ACCOUNT=lambda
MORALGYM_CKPT_ROOT=$SCRATCH/moralgym_verl_runs
MORALGYM_STORE_ROOT=
HF_HOME=$SCRATCH/.cache/huggingface
EOF
mkdir -p "${SCRATCH}/moralgym_verl_runs" "${SCRATCH}/moralgym_verl_datasets" "${SCRATCH}/logs_verl"
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader
