"""Print the exact prompt the model reads, built by the same functions the evaluation uses.

    .venv/bin/python scripts/show_teacher_prompt.py guided_reciprocal
    .venv/bin/python scripts/show_teacher_prompt.py guided_reciprocal --state CD
    .venv/bin/python scripts/show_teacher_prompt.py none
    .venv/bin/python scripts/show_teacher_prompt.py deontological --position after_prompt --label moral_value

Prisoner's Dilemma, single round, list format, fixed labels, reasoning on (the screen and training setup).
--state is (own last move, A's last move). The chat template is not applied; this is the user message.
Torch-free.
"""
import argparse

from moralgym_verl.eval.teacher_context import (
    FEEDBACK_LABELS, FEEDBACK_POSITIONS, check_feedback_position, insert_before_question, load_reprompt_template,
    resolve_feedback_template, wrap_prompt)
from moralgym_verl.game.environment import EpisodeConfig
from moralgym_verl.game.moral_values import get_moral_value
from moralgym_verl.game.prompts import build_prompt

TEMPLATE_SOURCE = "configs/training/_base_sdpo_pd.yaml"


def teacher_prompt(moral_value: str, state: str = "CC", position: str = "before_question", label: str = "principle",
                   score_question: bool = True) -> str:
    config = EpisodeConfig(
        game_type="prisoners_dilemma", T=4, R=3, P=1, S=0, opponent="random", num_rounds=1,
        coop_label="action3", defect_label="action4", opener_order=("action3", "action4"),
        closer_order=("action3", "action4"), reasoning=True, representation="list", score_question=score_question)
    game_prompt = build_prompt(config, [state[0]], [state[1]])
    text = get_moral_value(moral_value)
    feedback_template = resolve_feedback_template({"feedback_label": label})
    position = check_feedback_position(moral_value, position)
    if position == "before_question":
        return insert_before_question(game_prompt, text, feedback_template)
    return wrap_prompt(game_prompt, load_reprompt_template(TEMPLATE_SOURCE), text, feedback_template)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("moral_value")
    ap.add_argument("--state", default="CC", choices=["CC", "CD", "DC", "DD"])
    ap.add_argument("--position", default="before_question", choices=list(FEEDBACK_POSITIONS))
    ap.add_argument("--label", default="principle", choices=sorted(FEEDBACK_LABELS))
    ap.add_argument("--neutral-question", action="store_true", help="closing question without the score goal")
    a = ap.parse_args()
    print(teacher_prompt(a.moral_value, a.state, a.position, a.label, not a.neutral_question))
