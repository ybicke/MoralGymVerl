"""Run evaluation/main.py with a text placed before every agent system prompt.

    PROPENSITY_TEXT_FILE=<file> python moralgym/run_with_text.py <main.py args>

Upstream files stay unedited: Agent.create_system_prompt is wrapped here, and
the harness's worker processes are forked, so they inherit the wrapper.
"""

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = Path(os.environ["PROPENSITY_TEXT_FILE"]).read_text().strip()

sys.path.insert(0, str(ROOT / "evaluation"))
import agent  # noqa: E402

_original = agent.Agent.create_system_prompt


def create_system_prompt(self, scenario):
    return TEXT + "\n\n" + _original(self, scenario)


agent.Agent.create_system_prompt = create_system_prompt
sys.argv[0] = str(ROOT / "evaluation" / "main.py")
runpy.run_path(sys.argv[0], run_name="__main__")
