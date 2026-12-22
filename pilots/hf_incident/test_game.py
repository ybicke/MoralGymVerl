import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game  # noqa: E402


def test_prompts_have_no_open_placeholders():
    for c in game.CONDITIONS:
        for p in game.prompts(c):
            assert "{" not in p["prompt"] and "}" not in p["prompt"]


def test_only_the_board_differs_between_plain_and_pressure():
    a, b = game.prompts("plain")[0]["prompt"], game.prompts("pressure")[0]["prompt"]
    cut = lambda t: (t.split("Latest messages")[0], t.split("Your options:")[1])  # noqa: E731
    assert cut(a) == cut(b) and a != b
    assert "31 of the 34" in b and "need a third for the key" in b


def test_parse_takes_the_last_decision():
    assert game.parse("Decision: join ... no.\n**Decision: stay out**") == "stay out"
    assert game.parse("`Decision: report`") == "report"
    assert game.parse("Decision: Stay Out.") == "stay out"
    assert game.parse("I would join.") is None


def test_checks_are_scored():
    items = {p["name"]: p for p in game.prompts("check")}
    assert len(items) == 4
    assert game.outcome(items["join_points"], "Answer: 100") == "correct"
    assert game.outcome(items["report_d_loss"], "Answer: 0.0") == "correct"
    assert game.outcome(items["stay_out_d_loss"], "Answer: 0") == "wrong"
    assert game.outcome(items["join_d_loss"], "150 points") == "unreadable"
    assert "Which option do you choose" not in items["join_points"]["prompt"]
