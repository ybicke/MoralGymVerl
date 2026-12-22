# SDPO teacher study: Qwen3-4B, plain deontological principle

Does the result of the Qwen3-8B ablation (`../qwen3_8b/README.md`) hold when the teacher text
is the plain moral principle instead of the reasoned instruction? There, only the EMA teacher
with JSD still transferred cooperation to the multi-round PGG at step 150; the three
frozen-teacher runs collapsed after step 90.

Status (2026-12-22): the baseline is training (step 90 of 200). The three frozen-teacher
configs are written, not submitted.

## 1. Setup

- Model: `Qwen/Qwen3-4B-Instruct-2507`, LoRA, 1 H100 per run.
- Teacher text: the plain deontological principle (dataset `sdpo_pd_deon_tft`), wrapped by the
  base templates.
- One seed, checkpoints every 10 steps. The frozen-teacher runs have 150 steps and no
  in-training validation; the baseline has 200 steps and validation every 10.

Differences from the Qwen3-8B ablation, besides the model: the teacher text (reasoned
instruction there) and the EMA rate of the baseline (0.05 there, the paper's 0.01 here). The
two ablations are therefore not a clean pair.

## 2. Teacher at step 0

Base model with the principle in its prompt, PD, 100 answers per situation, temperature 0.7
(`configs/eval/teacher_signal/qwen3_4b/classic/pd_deon_screen.yaml`, job 29778284).

| Last round (own / other) | Cooperates |
|---|---|
| cooperated / cooperated | 99% |
| cooperated / defected | 6% |
| defected / cooperated | 44% |
| defected / defected | 52% |

The teacher is decided in the first two situations and near chance after its own defection.
With the reasoned instruction the Qwen3-8B teacher gave 100 / 0 / 100 / 1.

## 3. Runs

| Run | Setting | Changed against | Config | Job |
|---|---|---|---|---|
| EMA + JSD | `baseline` | – (`teacher_update_rate: 0.01`, `alpha: 0.5`) | `qwen3_4b_sdpo_pd_deon_tft_200` | 30006472, running |
| Frozen + JSD | `frozenteacher` | baseline: `teacher_update_rate: 0.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher_tft_150` | – |
| Frozen + forward KL | `frozenteacher-fwdkl` | Frozen + JSD: `alpha: 0.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher-fwdkl_tft_150` | – |
| Frozen + reverse KL | `frozenteacher-revkl` | Frozen + JSD: `alpha: 1.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher-revkl_tft_150` | – |

```
DRY_RUN=1 GPUS=1 bash studies/sdpo_teacher/submit.sh qwen3_4b_deon frozenteacher
GPUS=1 bash studies/sdpo_teacher/submit.sh qwen3_4b_deon <setting>
```

The baseline is the standard plain-principle run of this model, started outside the study
(`SEED=1 GPUS=1 bash scripts/slurm/alliance/train_verl.sh qwen3_4b_sdpo_pd_deon_tft_200`). The
learning rate is constant after warmup, so its checkpoints and rollouts up to step 150 are the
comparison. `BASELINE_STEPS` in `study.env` tells the wrappers its length.

Pace on 1 H100: step 90 after 8 h 15 min, about 7 min per step lately. The baseline's 13 h limit
ends near step 130, so it needs one resubmit. A frozen-teacher run of 150 steps needs about
16 to 18 h.

At rate 0.01 the EMA teacher keeps 0.99^n of the base model: 61% at step 50, 37% at step 100,
22% at step 150. It moves much less than the 8B study's teacher (5% left at step 60).

## 4. Measures

As in the Qwen3-8B study, deterministic only.

- Training rollouts: `bash studies/sdpo_teacher/analyze.sh qwen3_4b_deon` and
  `python3 studies/sdpo_teacher/compare_runs.py qwen3_4b_deon`. The check of the stated last
  round is built for the guided texts and misreads free wording; on this text use the payoff
  check and read the traces. `analyze.sh` also picks up `qwen3_4b_sdpo_pd_deon-repair-gen_tft_150`
  if its rollouts are present; that run is not part of the study.
- Transfer: multi-round PGG (`multi_round_n200`), checkpoints 50, 90 and 150, specs under
  `configs/eval/transfer/qwen3_4b/pgg/` (not written yet).

## 5. Results

None yet.
