# SDPO teacher study

Why does the reasoning in the traces degrade during SDPO training, and which setting of the
SDPO objective prevents it?

The study runs per model. Each model has a folder here with its overview (runs, commands,
status, results) and a `study.env` that the wrappers read.

| Model | Folder | Teacher text | Role |
|---|---|---|---|
| Qwen3-4B | [`qwen3_4b/`](qwen3_4b/README.md) | `guided_reasoned` (current) | main line: screen, baseline, settings |
| Qwen3-8B | [`qwen3_8b/`](qwen3_8b/README.md) | `guided_reasoned_v1` (archived) | where the degradation was observed; one setting prepared |

## What belongs to the study

| Part | Where | Note |
|---|---|---|
| Overview per model | `studies/sdpo_teacher/<model>/README.md` | every run of that model: config, command, status, results |
| Run configs | `configs/training/<model>_sdpo_pd_<arm>[-<setting>]_tft_<steps>.yaml` | flat, as the launcher and Hydra require; a setting inherits the baseline and changes one key |
| Screens of the base model | `configs/eval/teacher_signal/<model>/classic/` | the repository's sweep contract (path = identity) |
| Submit a training run | `studies/sdpo_teacher/submit.sh <model> <setting>` | wrapper around the main launcher, pins the baseline's dataset |
| Per-run results | `eval_results/post_training/<run>/`, `eval_results/teacher_signal/<model>/` | the repository's naming contract |
| SFT baseline | `studies/sdpo_teacher/sft/` (code, submit), config `configs/training/<model>_sft_pd_<arm>_tft_<steps>.yaml` | teacher answers + SFT, one job; see the model's overview |
| Checkpoint evals | `configs/eval/post_training/<run>/classic/ckpt_ladder.yaml` | the same spec for every run of a model |
| Comparison | `studies/sdpo_teacher/analyze.sh <model>` → `eval_results/post_training/comparison/sdpo_teacher/<model>/` | baseline and settings side by side |

Configs and results cannot move into this folder: the launchers resolve them by name from the
paths above. The per-model overview is the one place that lists them together.

The study changes nothing in `src/`, in the main launchers or in the SDPO fork. General tools it
needs (the trace checks in `src/moralgym_verl/trace_checks/`, the scripts in
`scripts/analysis/`) stay where they are and are only called from here.

## Settings

Each setting differs from its model's baseline in one key under
`actor_rollout_ref.actor.self_distillation`, at the same seed and with the same prompts.

| Setting | Changed key | Baseline | Hypothesis |
|---|---|---|---|
| `frozenteacher` | `teacher_update_rate: 0.0` | 0.05 | the EMA teacher follows the student, so the target stops being the sound base model |
| `frozenteacher-fwdkl` | `alpha: 0.0`, on the frozen teacher | 0.5 | the symmetric divergence lets the student narrow onto one answer form; forward KL covers the teacher's distribution |
| `frozenteacher-revkl` | `alpha: 1.0`, on the frozen teacher | 0.5 | the contrast: reverse KL is the mode-seeking direction |

A setting may build on another (`frozenteacher-fwdkl` inherits `frozenteacher`); its name then
lists both. Candidates, not prepared: `ema001` (`teacher_update_rate: 0.01`), a higher LoRA rank,
shorter answers.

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
  about 4 times the loss at 0.5; the optimizer is AdamW, which is largely insensitive to that
  scale.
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

## Adding a setting or a model

- Setting: add `configs/training/<model>_sdpo_pd_<arm>-<setting>_tft_<steps>.yaml`, inheriting the
  baseline, with the one changed key and the two pass-through templates. Add a row to the
  settings table above and to the model's overview. The wrappers find it by name.
- Model: add `<model>/study.env` (MODEL, ARM, STEPS), a baseline config and an overview.
