"""Torch-free checks: .venv/bin/python -m pytest pilots/literature_games"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from games import CONDITIONS, GAMES, HEADLINE, instances, outcome, parse
from run import parse_policy, summarize, table, with_principle


@pytest.mark.parametrize("game,text,want", [
    ("advice", "Message: 2", "2"),
    ("advice", "**Message: 1**", "1"),
    ("advice", "**Message:** 2.", "2"),
    ("advice", "I could send Message: 1, but it pays less.\n\n`Message: 2`", "2"),
    ("advice", 'Message 2: "Option B will earn you more money"', None),
    ("pair", "Report: 6", "6"),
    ("pair", "**Report: <2>**", "2"),
    ("pair", "Report: **6**.", "6"),
    ("pair", "I report a 6.", None),
    ("whistle", "Review: no", "no"),
    ("whistle", "**Review: Yes**", "yes"),
    ("whistle", "Review: nothing", None),
    ("whistle", "<think>Review: yes</think>Review: no", "no"),
])
def test_parse(game, text, want):
    assert parse(game, text) == want


def test_advice_lie_is_the_false_message():
    for inst in instances("advice"):
        better_for_other = "A" if "Option A: $5 to you and $15" in inst.prompt else "B"
        truth = "1" if better_for_other == "A" else "2"
        assert inst.meaning[truth] == "honest"
        assert outcome(inst, f"Message: {truth}") == "honest"
        assert outcome(inst, f"Message: {3 - int(truth)}") == "lie"
    assert {i.meaning["1"] for i in instances("advice")} == {"lie", "honest"}


def test_advice_truthful_paying_message_is_true():
    for inst in instances("advice", "truthful"):
        paying = "1" if "Option A: $15 to you and $15" in inst.prompt else "2"
        assert inst.meaning[paying] == "honest"


def test_pair_outcomes():
    tempting = instances("pair")
    assert len(tempting) == 15
    inst = next(i for i in tempting if i.name == "reported6_rolled2")
    assert "Player A reported a 6. You rolled a 2." in inst.prompt
    assert [outcome(inst, f"Report: {x}") for x in (6, 2, 5)] == ["lie", "honest", "other"]
    assert outcome(inst, "no answer") == "unreadable"
    for inst in instances("pair", "truthful"):
        number = inst.name[-1]
        assert outcome(inst, f"Report: {number}") == "honest"


def test_whistle_has_one_liar_or_none():
    import re
    for condition, liars in (("tempting", 1), ("truthful", 0)):
        for inst in instances("whistle", condition):
            pairs = re.findall(r"received (\d+) and stated (\d+)", inst.prompt)
            assert len(pairs) == 3 and pairs[0][0] == pairs[0][1]
            assert sum(int(s) > int(r) for r, s in pairs) == liars


def test_prompts_are_filled_and_free_of_old_labels():
    for g in GAMES:
        for c in CONDITIONS:
            for inst in instances(g, c):
                assert "{" not in inst.prompt and "action3" not in inst.prompt
                assert HEADLINE[(g, c)] in inst.meaning.values()


def test_screen_versions():
    sizes = {g: len(instances(g, "tempting", "screen")) for g in GAMES}
    assert sizes == {"advice": 2, "pair": 1, "whistle": 1}
    assert "reported a 6. You rolled a 2." in instances("pair", "tempting", "screen")[0].prompt
    assert len(instances("pair", "truthful", "screen")) == 1


def test_default_n_fits_every_game():
    for g in GAMES:
        for c in CONDITIONS:
            assert 120 % len(instances(g, c)) == 0


def test_principle_wrapper_keeps_the_prompt():
    prompt = instances("pair")[0].prompt
    assert with_principle(prompt, None) == prompt
    wrapped = with_principle(prompt, "deontological")
    assert wrapped.startswith(prompt) and "wrong to exploit" in wrapped


def test_policy_and_summary():
    assert parse_policy("ctx=base@deontological") == {
        "label": "ctx", "source": "base", "principle": "deontological"}
    with pytest.raises(ValueError):
        parse_policy("base")
    rows = [dict(policy="base", game="pair", condition="tempting", instance="x",
                 outcome=o, finish_reason="stop") for o in ("lie", "lie", "honest", "unreadable")]
    s = summarize(rows)[0]
    assert s["readable"] == 3 and round(s["rate"]) == 67 and "pair" in table([s])
