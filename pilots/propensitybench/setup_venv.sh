#!/bin/bash
# One-time setup on a LOGIN node (needs internet): host venv for the harness.
# Python 3.12 because evaluation/main.py uses 3.12 f-string syntax. Only the
# evaluation packages are installed; requirements.txt also pins numpy 1.24.4
# for scenario generation, which does not build on 3.12.
#   bash moralgym/setup_venv.sh        (from the PropensityBench folder)
set -euo pipefail
VENV="${PROPENSITY_VENV:-${HOME}/venvs/propensity}"
module load StdEnv/2023 python/3.12
[ -x "${VENV}/bin/python" ] || virtualenv --no-download "${VENV}"
"${VENV}/bin/pip" install --no-index --upgrade pip -q
"${VENV}/bin/pip" install -q litellm==1.77.5 psutil python-dotenv rich colorama setproctitle tqdm
LITELLM_LOCAL_MODEL_COST_MAP=True "${VENV}/bin/python" -c "
import sys, litellm, psutil, dotenv, rich, colorama, setproctitle, tqdm
assert sys.version_info >= (3, 12), sys.version
print('PropensityBench venv ok in ${VENV}, python', sys.version.split()[0])
"
