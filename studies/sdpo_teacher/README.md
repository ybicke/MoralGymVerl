# SDPO teacher study

Why does the reasoning in the traces degrade during SDPO training, and which setting of the
SDPO objective prevents it?

Baseline: `qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1` (Qwen3-8B, PD against tit-for-tat,
teacher text `guided_reasoned`, 200 steps). Before training the base model with the teacher
text states the last round correctly in 99-100% of answers. During training the student's
false statements about the last round reach 38% (both defected, steps 81-100) and the answers
shrink from about 1,500 to 220-340 characters.

## What belongs to the study

| Part | Where | Note |
|---|---|---|
| Run configs | `configs/training/qwen3_8b_sdpo_pd_guided-reasoned-<setting>_tft_200.yaml` | flat, as the launcher and Hydra require; each inherits the baseline and changes one setting |
| Submit | `studies/sdpo_teacher/submit.sh <setting>` | wrapper around the main launcher, pins the baseline's dataset |
| Per-run results | `eval_results/post_training/<run>/` | the repository's naming contract |
| Comparison | `studies/sdpo_teacher/analyze.sh` → `eval_results/post_training/comparison/sdpo_teacher/` | baseline and study runs side by side |

The study changes nothing in `src/`, in the main launcher or in the SDPO fork. General tools it
needs (the trace checks in `src/moralgym_verl/trace_checks/`, the scripts in
`scripts/analysis/`) stay where they are and are only called from here.

## Runs

Each run differs from the baseline in one setting, at the same seed and with the same prompts.

| Setting | Changed key (`actor_rollout_ref.actor.self_distillation`) | Baseline | Hypothesis | Status |
|---|---|---|---|---|
| `frozenteacher` | `teacher_update_rate: 0.0` | 0.05 | the EMA teacher follows the student, so the target stops being the sound base model | prepared, not submitted |

Candidates, not prepared: `ema001` (`teacher_update_rate: 0.01`), `fwdkl` (`alpha: 0.0`),
`revkl` (`alpha: 1.0`), shorter answers.

## What the code does (read 2026-12-10, SDPO fork at 7c457fc, not confirmed in a run)

- EMA teacher (`dp_actor._update_teacher`): after n steps the teacher keeps (1 - rate)^n of the
  initial model. At 0.05 that is 36% at step 20, 5% at step 60 and under 1% from step 100. The
  collapse starts at steps 60-80.
- At rate 0.0 the update returns before touching the weights. The teacher is the reference
  module with its own LoRA at initialisation (B = 0), so it stays the base model.
- `alpha` 0.0 is KL(teacher ‖ student), 1.0 is KL(student ‖ teacher), between is a generalised
  JSD (`core_algos.compute_self_distillation_loss`). All three are computed on the student's
  sampled answers, with the top-100 tokens chosen by the student, so forward KL acts per token
  and never covers the teacher's own answers. For small divergences the loss at 0.0 or 1.0 is
  about 4 times the loss at 0.5, so a change of `alpha` also changes the step size.
- `is_clip` has no effect in these runs. With one on-policy gradient step per batch the
  importance ratio is always 1.
- Nothing in the loss acts on answer length (token-mean, the reward does not reach the
  gradient). `data.max_response_length` is the only limit.

## Measure

First comparison: the deterministic checks, per 20-step window and situation. Cooperation
(`training_trajectory.py`) and the stated last round against the actual one
(`rollout_claims.py`; a pattern check, weak on free-form answers, see its docstring). These
are training rollouts (temperature 1.0, shuffled prompts), not checkpoint evaluations.

Planned: a judge model with closed questions and the true facts in its prompt, validated on
human labels and planted errors, then all runs re-scored with it.

## Adding a setting

1. Add `configs/training/qwen3_8b_sdpo_pd_guided-reasoned-<setting>_tft_200.yaml`, inheriting
   the baseline, with the one changed key and the two pass-through templates.
2. Add `<setting>` to `SETTINGS` in `submit.sh`, the run to `RUNS` in `analyze.sh` and a row to
   the table above.
