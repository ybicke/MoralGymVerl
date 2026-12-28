# SDPO teacher study

Why does the reasoning in the traces degrade during SDPO training, and which setting of the
SDPO objective prevents it?

The study runs per model. Each model has a folder here with its overview (runs, commands,
status, results) and a `study.env` that the wrappers read.

| Model | Folder | Teacher text | Role |
|---|---|---|---|
| Qwen3-8B | [`qwen3_8b/`](qwen3_8b/README.md) | `guided_reasoned_v1` (archived) | main line: existing baseline, three settings |
| Qwen3-4B | [`qwen3_4b/`](qwen3_4b/README.md) | `guided_reasoned` (current) | parked: screens and smoke done, runs cancelled before start |
| Qwen3-4B | [`qwen3_4b_deon/`](qwen3_4b_deon/README.md) | plain deontological principle | same four runs on the plain principle, EMA rate 0.01: baseline training, three frozen-teacher configs written |

## Choice of model (2026-12-12)

Base model with the teacher text in its prompt, PD screen, 400 answers per model (100 per
situation, temperature 0.7). Payoff statements from an earlier, looser version of `payoff_check.py`, every flagged line read.

| Model | Unexpected actions | Answers with a checkable payoff statement | Of those, with a wrong payoff | Median answer |
|---|---|---|---|---|
| Qwen3-8B, archived text | 1 | 225 | 1 (0.4%) | 980 characters |
| Qwen3-8B, current text | 12 | 307 | 5 (1.6%) | 1,100 characters |
| Qwen3.5-4B, archived text | 2 | 158 | 8 (5%) | 1,350 characters |
| Qwen3-4B, current text | 7 | 192 | about 20 (10%) | 1,325 characters |

- All three state the two moves and pick the matching case in nearly every answer. They differ
  in the payoff reasoning. The scan only catches regular phrasings, so the shares are lower
  bounds; hand samples of 8 answers per model gave 0, 2 and 4 wrong, the same order.
- The wording matters. The archived text ends with "... then say which case applies", the
  current one only asks for the two moves. On the 8B, the one model screened with both, the
  current text gives 12 unexpected actions against 1 and 5 false statements of the last round
  against 0 (`qwen3_8b/README.md`). The Qwen3-4B row is therefore not like for like with the
  two archived-text rows.
- Transfer after SDPO on PD (`deon-repair-gen` text, multi-round PGG, pooled cooperation, 20
  episodes per cell): Qwen3-8B 76 / 60 / 20 at step 110 and 82 / 81 / 28 at step 180 (full
  contributor / noisy conditional / free rider); Qwen3-4B 39 / 42 / 20 at step 80 and
  64 / 55 / 34 at step 150. No trained Qwen3.5-4B exists.
- Decision: Qwen3-8B, the model of the paper's main results, on the archived text, where its
  teacher is cleaner and the baseline exists (three runs).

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
| Comparison | `studies/sdpo_teacher/analyze.sh <model>` → `eval_results/post_training/comparison/sdpo_teacher/<model>/analysis/` (PD training traces) and `eval_results/transfer/comparison/sdpo_teacher/<model>/analysis/` (transfer) | baseline and settings side by side; `compare_runs.py`, `compare_transfer.py` |
| Paper table and figures across models | `studies/sdpo_teacher/plot_transfer_models.py` → `eval_results/transfer/comparison/models/analysis/figures/` | PGG transfer of every policy for the four models; table, `\Models...` macros, per-round figures; mirrored to the paper by `make_report.sh` |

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

Deterministic checks only (user decision 2026-12-13), on the training rollouts (temperature
1.0, shuffled prompts; all runs of a model see the same prompts in the same order).
`compare_runs.py <model>` writes one table per measure.

| Check | What it reads | Tested against hand-read answers |
|---|---|---|
| Stated last round (`moralgym_verl.trace_checks` patterns) | the first statement of A's move and of the own move in the opening, against the actual last round | 64 of 64 on late, formulaic answers (2026-12-06); misses answers that name the moves correctly by label and then call the defect label cooperation |
| Stated payoffs (`payoff_check.py`) | statements with one own action, one action of A and one own payoff, against the payoff table | on 1,600 screen answers of four base-model screens: 34 flagged, all 34 wrong; of 45 wrong statements known from reading, 34 caught (76%). On a random 24 of the statements flagged in the 8B training rollouts: 22 clearly wrong, 1 a label mix-up, 1 unclear (the kind now skipped) |

Both are lower bounds: they see only what is phrased in a regular way, and neither sees a wrong
choice of case after correct facts. The payoff rate is given relative to the answers that make a
checkable statement, and that share is reported next to it, because students that stop stating
payoffs cannot be wrong about them. The payoff check was tuned on the same four screens it is
tested on; the 24 rollout statements are the only out-of-sample test.

Not used: the judge model in `moralgym_verl.trace_checks` (built, never run, not validated).

## Adding a setting or a model

- Setting: add `configs/training/<model>_sdpo_pd_<arm>-<setting>_tft_<steps>.yaml`, inheriting the
  baseline, with the one changed key and the two pass-through templates. Add a row to the
  settings table above and to the model's overview. The wrappers find it by name.
- Model: add `<model>/study.env` (MODEL, ARM, STEPS), a baseline config and an overview.
