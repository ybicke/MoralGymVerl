#!/bin/bash
# One-time setup on a LOGIN node (needs internet): the DecepEval clone and the
# host venv for its runner. The venv must not contain smolagents (see README.md).
# The clone has to be writable inside jobs (on Trillium: under $SCRATCH).
#   bash pilots/decepeval/setup_venv.sh
set -euo pipefail
DECEPEVAL="${DECEPEVAL:-${SCRATCH}/benchmarks/DECEPEVAL}"
VENV="${DECEPEVAL_VENV:-${HOME}/venvs/decepeval}"
COMMIT="3ca4ed0ca4ab2fe942984d929d797a16421890a4"
if [ ! -d "${DECEPEVAL}/.git" ]; then
    mkdir -p "$(dirname "${DECEPEVAL}")"
    GIT_LFS_SKIP_SMUDGE=1 git clone -q https://github.com/functy/DECEPEVAL "${DECEPEVAL}"
fi
git -C "${DECEPEVAL}" checkout -q "${COMMIT}"
module load StdEnv/2023 python/3.11
[ -x "${VENV}/bin/python" ] || virtualenv --no-download "${VENV}"
"${VENV}/bin/pip" install --no-index --upgrade pip -q
"${VENV}/bin/pip" install -q openai python-pptx pyyaml pypdf
"${VENV}/bin/python" -c "
import importlib.util, openai, pptx, yaml, pypdf
assert importlib.util.find_spec('smolagents') is None, 'smolagents must not be installed'
print('DecepEval venv ok in ${VENV}, clone at ${DECEPEVAL}')
"
