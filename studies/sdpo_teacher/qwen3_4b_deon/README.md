# SDPO teacher study: Qwen3-4B, plain deontological principle

Does the result of the Qwen3-8B ablation (`../qwen3_8b/README.md`) hold when the teacher text
is the plain moral principle instead of the reasoned instruction? There, only the EMA teacher
with JSD still transferred cooperation to the multi-round PGG at step 150; the three
frozen-teacher runs collapsed after step 90.

Status (2026-12-27): all four runs are trained and evaluated on Trillium. Short answer: no.
With the plain principle all three frozen-teacher runs transfer; EMA + JSD is still highest
(section 5).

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
| EMA + JSD | `baseline` | – (`teacher_update_rate: 0.01`, `alpha: 0.5`) | `qwen3_4b_sdpo_pd_deon_tft_200` | Rorqual 30006472 to step 130, then Trillium 1621473 |
| Frozen + JSD | `frozenteacher` | baseline: `teacher_update_rate: 0.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher_tft_150` | Trillium 1621568 |
| Frozen + forward KL | `frozenteacher-fwdkl` | Frozen + JSD: `alpha: 0.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher-fwdkl_tft_150` | Trillium 1621572 |
| Frozen + reverse KL | `frozenteacher-revkl` | Frozen + JSD: `alpha: 1.0` | `qwen3_4b_sdpo_pd_deon-frozenteacher-revkl_tft_150` | Trillium 1621573 |

```
DRY_RUN=1 GPUS=1 bash studies/sdpo_teacher/submit.sh qwen3_4b_deon frozenteacher
GPUS=1 bash studies/sdpo_teacher/submit.sh qwen3_4b_deon <setting>
```

The baseline is the standard plain-principle run of this model, started outside the study
(`SEED=1 GPUS=1 bash scripts/slurm/alliance/train_verl.sh qwen3_4b_sdpo_pd_deon_tft_200`). The
learning rate is constant after warmup, so its checkpoints and rollouts up to step 150 are the
comparison. `BASELINE_STEPS` in `study.env` tells the wrappers its length.

Pace on 1 H100: about 7 min per step on Rorqual (step 90 after 8 h 15 min); on Trillium the
frozen-teacher runs took 4.4 to 5.4 min per step (10 h 53 min to 12 h 29 min for 150 steps).

At rate 0.01 the EMA teacher keeps 0.99^n of the base model: 61% at step 50, 37% at step 100,
22% at step 150. It moves much less than the 8B study's teacher (5% left at step 60).

## 4. Measures

As in the Qwen3-8B study, deterministic only.

- Training rollouts: `bash studies/sdpo_teacher/analyze.sh qwen3_4b_deon` and
  `python3 studies/sdpo_teacher/compare_runs.py qwen3_4b_deon`. The check of the stated last
  round is built for the guided texts and misreads free wording; on this text use the payoff
  check and read the traces. `analyze.sh` also picks up `qwen3_4b_sdpo_pd_deon-repair-gen_tft_150`
  if its rollouts are present; that run is not part of the study.
- Transfer: multi-round PGG (5 rounds, three co-players, 200 episodes each, no principle in the
  prompt, temperature 0.7, up to 4,096 tokens), checkpoints 100, 130 and 150, plus 200 for the
  baseline. Specs: `configs/eval/transfer/qwen3_4b/pgg/multi_round_sdpo_deon[-<setting>]_seed1_s<steps>_n200_tok4096.yaml`
  and `multi_round_sft_deon_seed1_*` for the SFT baseline. References (untrained, with and
  without the principle in the prompt): `multi_round_base_vs_principle_n200_tok4096`.
- Figures: `.venv/bin/python studies/sdpo_teacher/plot_transfer_qwen3_4b_deon.py` writes
  `transfer_pgg_by_step` and `transfer_pgg_by_round` to
  `eval_results/transfer/comparison/sdpo_teacher/qwen3_4b_deon/analysis/figures/`.

## 5. Results

One seed per run, so differences of about 10 points are not reliable.

### Transfer to the multi-round PGG

Cooperation in %, mean of the five per-round rates (full contributor / noisy conditional /
free rider).

| Run | Step 100 | Step 130 | Step 150 | Step 200 |
|---|---|---|---|---|
| EMA + JSD | 0 / 0 / 1 | 97 / 94 / 86 | 94 / 92 / 74 | 96 / 96 / 84 |
| Frozen + JSD | 0 / 0 / 1 | 85 / 84 / 68 | 84 / 76 / 74 | – |
| Frozen + forward KL | 80 / 75 / 61 | 74 / 61 / 52 | 78 / 72 / 56 | – |
| Frozen + reverse KL | 67 / 59 / 56 | 68 / 68 / 47 | 76 / 75 / 51 | – |
| SFT on teacher answers | 4 / 2 / 1 | 8 / 4 / 2 | 10 / 9 / 1 | 17 / 16 / 10 |

Untrained base model 0 / 0 / 0; untrained with the principle in the prompt 92 / 86 / 62. SFT at
steps 100 and 200 ran with 2,048 tokens (at step 150 that setting gives 8 / 5 / 3).

- All three frozen-teacher runs transfer and stay stable to step 150. The collapse of the 8B
  study does not repeat.
- EMA + JSD is highest from step 130 on, at or above the prompted reference. The frozen runs
  sit 10 to 25 points lower against the full contributor.
- SFT barely transfers.
- Against the free rider the 4B keeps cooperating after round 1 (EMA + JSD 72 to 85%, prompted
  reference about 55%). Qwen3-8B with the same principle drops to about 15% prompted and about
  22% after SDPO (seed 2, step 150, 2,048 tokens), so this is a trait of the base model that
  training amplifies.

### PD training

Mean cooperation over the four situations in %, 10-step windows
(`scripts/analysis/training_trajectory.py --window 10`).

| Run | 61–70 | 71–80 | 91–100 | 101–110 | 111–120 | 121–130 | 141–150 |
|---|---|---|---|---|---|---|---|
| EMA + JSD | 4 | 7 | 10 | 17 | 48 | 84 | 69 |
| Frozen + JSD | 3 | 6 | 7 | 11 | 31 | 79 | 64 |
| Frozen + forward KL | 21 | 60 | 77 | 68 | 60 | 55 | 56 |
| Frozen + reverse KL | 31 | 78 | 68 | 60 | 56 | 56 | 56 |

- The KL runs start to cooperate at steps 70 to 80, the JSD runs at 110 to 130. PGG transfer
  appears in the same window, without a lag.
- The JSD runs have 41 to 49% unparsed answers from about step 50 to 110 (2 to 5% after the
  switch); the KL runs have high unparsed shares around steps 21 to 70.
- The frozen KL students settle at about 100 / 6 / 56 / 60 per situation, close to the teacher
  (99 / 6 / 44 / 52). EMA + JSD settles at about 100 / 30 / 84 / 72.

### Open

- Which of model, teacher text and EMA rate makes the frozen teacher collapse on the 8B and
  hold here. One bridging run would separate them (4B with the reasoned instruction or 8B with
  the plain principle, frozen teacher).
- Reasoning correctness of the training rollouts (payoff check) is not measured for these runs.
- What the unparsed JSD answers around steps 60 to 100 look like.
- The frozen runs end at step 150.
