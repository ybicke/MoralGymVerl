"""prompt.opening_share: training prompts without a previous round."""

import json
import pathlib
import sys
import types

import pytest
import yaml

from moralgym_verl.training.dataset import generate_parquet
from moralgym_verl.training.reward_fn import compute_score

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _samples(monkeypatch, dataset, seed=1, n=2000):
    """The samples generate_parquet writes, without the datasets package."""
    out = []

    class Dataset:
        @staticmethod
        def from_list(samples):
            out.extend(samples)
            return types.SimpleNamespace(to_parquet=lambda path: None)

    monkeypatch.setitem(sys.modules, "datasets", types.SimpleNamespace(Dataset=Dataset))
    cfg = yaml.safe_load((ROOT / f"configs/datasets/{dataset}.yaml").read_text())
    generate_parquet(cfg, n, ROOT / "tests" / "unused.parquet", seed=seed)
    return out


@pytest.mark.parametrize("algo", ["sdpo", "grpo"])
def test_openings_replace_histories_and_leave_the_rest(monkeypatch, algo):
    base = _samples(monkeypatch, f"{algo}_pd_deon_tft")
    mixed = _samples(monkeypatch, f"{algo}_pd_deon-open20_tft")
    opening = [m["extra_info"]["game_design"] == "nohist" for m in mixed]
    assert 0.17 < sum(opening) / len(opening) < 0.23
    for b, m, is_opening in zip(base, mixed, opening):
        if not is_opening:
            assert m == b
            continue
        text = m["prompt"][0]["content"]
        assert "This is the first round. You have no history with A." in text
        assert json.loads(m["reward_model"]["ground_truth"])["opp_history"] == []
        # Same presentation: only the history sentence differs.
        kept = [x for x in text.split("\n\n") if "first round" not in x]
        assert all(x in b["prompt"][0]["content"] for x in kept)


def test_reward_and_metrics_at_an_opening(monkeypatch):
    mixed = _samples(monkeypatch, "grpo_pd_deon-open20_tft", n=50)
    gt = next(m["reward_model"]["ground_truth"] for m in mixed
              if m["extra_info"]["game_design"] == "nohist")
    state = json.loads(gt)
    coop = compute_score("moralgym", f"Action: {state['coop_label']}", gt)
    defect = compute_score("moralgym", f"Action: {state['defect_label']}", gt)
    assert (coop["score"], defect["score"]) == (0.75, 0.25)
    assert (coop["opening_cooperation_rate"], defect["opening_cooperation_rate"]) == (1.0, 0.0)


def test_hist_agent_move_fixes_the_own_previous_move():
    """sdpo_hm_deon-open50-randlabels_tft: every history is mutual
    cooperation."""
    import json
    import random
    import yaml
    from moralgym_verl.training import dataset as d
    cfg = yaml.safe_load(open(
        "configs/datasets/sdpo_hm_deon-open50-randlabels_tft.yaml"))
    random.seed(0)
    for _ in range(40):
        sample = d.make_sample(cfg)
        coop = json.loads(sample["reward_model"]["ground_truth"])["coop_label"]
        assert (f"Last round, you played {coop} and they played {coop}"
                in sample["prompt"][0]["content"])
