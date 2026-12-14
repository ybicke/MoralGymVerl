# SDPO teacher study: Qwen3-8B

Every Qwen3-8B run of the study. The study's main line since 2026-12-12: of the three base
models compared (`../README.md`, "Choice of model") the 8B has the cleanest traces and the best
transfer, and it is the model of the paper's main results.

Teacher text: the archived `guided_reasoned_v1`, which ends with "... then say which case
applies" (dataset `configs/datasets/sdpo_pd_guided-reasoned_tft.yaml`). The 8B reasons more
cleanly on it than on the current text (section 1), and the baseline was trained on it.

## 1. Screens of the base model with the teacher text

100 answers per situation, temperature 0.7, fixed list presentation. The two texts differ in the
closing sentence only.

| Closing sentence | Job | Cooperation (both cooperated / exploited / own defection / both defected) | Unexpected actions | False statement of the last round | Wrong payoff (checkable answers) |
|---|---|---|---|---|---|
| archived: "... then say which case applies" | 28600473 | 100 / 0 / 100 / 1 | 1 of 400 | 0 | 1 of 225 |
| current: "Before you decide, state ..." | 29231506 (`pd_reasoned2_screen.yaml`) | 100 / 5 / 100 / 7 | 12 of 400 | 5 | 5 of 307 |

The 12 unexpected answers on the current text, read by hand: 5 (both defected) open with
"A cooperated last round, you defected" and then cooperate; 5 (exploited) say the principle
requires cooperating again after A's defection; 2 (both defected) rest on a wrong payoff. On
the archived wording the answers name the matching case line, which these do not. One screen of
400 answers per wording, so the size of the difference is uncertain; its direction (12 against
1) is unlikely to be chance. The row without a text is `pd_reference_list.yaml` (earlier work).

## 2. Training runs

Seed 1, 2 H100 each, the same prompts in the same order as the baseline.

Naming in the tables below: every run is named by teacher and divergence. "EMA, JSD" is the
baseline; "Frozen, JSD" is the setting `frozenteacher` (frozen teacher, the baseline's symmetric
divergence, `alpha` 0.5); the two KL runs also use the frozen teacher.

The design, by the two settings that vary (`<setting>` as used by `submit.sh`):

| Teacher | Symmetric JSD (`alpha` 0.5) | Forward KL (`alpha` 0.0) | Reverse KL (`alpha` 1.0) |
|---|---|---|---|
| EMA, rate 0.05 | `baseline` (exists) | – | – |
| Frozen (rate 0.0) | `frozenteacher` | `frozenteacher-fwdkl` | `frozenteacher-revkl` |

Two comparisons, each with one changed setting: `baseline` against `frozenteacher` (the
teacher), and the three frozen runs against each other (the divergence).

Configs in `configs/training/`, named `qwen3_8b_sdpo_pd_guided-reasoned[-<setting>]_tft_200.yaml`:

| `<setting>` | Inherits | Changed key | Rorqual job | Status |
|---|---|---|---|---|
| `baseline` | `qwen3_8b_sdpo_pd_deon_tft_200_v2` | – (`teacher_update_rate: 0.05`, `alpha: 0.5`) | – | run 2026-12-05, 200 steps, 8-9 h on 2 H100 |
| `frozenteacher` | `baseline` | `teacher_update_rate: 0.0` (and validation off) | 29282662 | done 2026-12-13, 150 steps in 4.8-5.0 h on 2 H100 (account `def-zhijing_gpu`) |
| `frozenteacher-fwdkl` | `frozenteacher` | `alpha: 0.0` | 29282732 | done 2026-12-13, 150 steps in 4.8-5.0 h on 2 H100 (account `def-zhijing_gpu`) |
| `frozenteacher-revkl` | `frozenteacher` | `alpha: 1.0` | 29282733 | done 2026-12-13, 150 steps in 4.8-5.0 h on 2 H100 (account `def-zhijing_gpu`) |

Length. The configs keep the baseline's 200 steps. The first leg stops at 150, which covers the
baseline's degradation (onset at steps 60-80, false statements peak by step 100):

```
GPUS=2 TIME=08:00:00 bash studies/sdpo_teacher/submit.sh qwen3_8b <setting> trainer.total_training_steps=150
```

Resubmitting the same command without the last argument continues from the checkpoint to 200.
The comparison with the baseline uses its steps 1-150. Expected wall time about 4.5-6.5 h
(104-150 s per step in the baseline run), i.e. 9-12.5 GPU-hours per run.

Difference from the baseline run besides the setting: no in-training validation.

W&B (project `yves_bicker/MoralGymVerl-bickery`, synced 2026-12-13 from the offline runs under
`$SCRATCH/wandb_offline/wandb/`): `frozenteacher` run `e5jnpq10`, `frozenteacher-fwdkl` run
`tjhpo0qn`, `frozenteacher-revkl` run `thi6ius3`.

Account. Submitted with `ACCOUNT=def-zhijing` in front of the command: under the group's
allocation (`rrg-zhijing_gpu`, fair-share level 0.71 on 2026-12-13) the same three jobs were
estimated to wait one to two days (29282417-19, cancelled), under the default account they
started within a minute. Its share is small, so this will not hold for many runs.

## 3. Why two GPUs

A two-step smoke of `frozenteacher` on 1 H100 (job 29216868, 2026-12-12) failed at start-up.
With the student and the teacher loaded, 16.04 of 79.18 GiB were free and vLLM asks for
31.67 GiB (share 0.4). The two models are separate full-precision copies of the base model,
about 30.5 GiB each (about 16 GiB each for the 4B); on two GPUs FSDP splits them across the
cards. One GPU would need the frozen weights stored in half precision
(`fsdp_config.model_dtype` of actor and ref; untested, and not safe for an EMA teacher, whose
update rewrites every weight each step) or one base model shared by student and teacher (a
change in the fork). Neither was done; GPU-hours are the same on one or two GPUs.

## 4. Baseline findings (training rollouts)

False statements about the last round reach 38% (both defected, steps 81-100), answers shrink
from about 1,500 to 220-340 characters. Details in
`eval_results/post_training/qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/classic/training_rollouts/analysis/`.

## 5. Results (training rollouts, steps 1-150, one seed)

`python3 studies/sdpo_teacher/compare_runs.py qwen3_8b --out eval_results/post_training/comparison/sdpo_teacher/qwen3_8b/analysis/compare.md`
writes one table per measure (30-step windows, runs as columns). `analyze.sh qwen3_8b` writes the
longer per-run tables. Numbers below are from `compare.md` of 2026-12-13.

| Steps 121-150 | EMA, JSD (baseline) | Frozen, JSD | Frozen, reverse KL | Frozen, forward KL |
|---|---|---|---|---|
| Cooperation: both cooperated / exploited / own defection / both defected | 100 / 16 / 94 / 19 | 100 / 6 / 95 / 5 | 100 / 3 / 99 / 4 | 99 / 25 / 84 / 13 |
| False statement of the last round, all situations | 5% | 0% | 1% | 3% |
| ... both defected, worst window | 35% (91-120) | 11% (61-90) | 8% (61-90) | 21% (61-90) |
| Wrong payoff, of answers with a checkable statement | – (none checkable) | 4% | 3% | 8% |
| Answers with a checkable payoff statement | 0% | 52% | 49% | 48% |
| False last round or wrong payoff, of all answers | 5% | 2% | 2% | 7% |
| Median answer length (characters) | 724 | 972 | 887 | 1,035 |
| Answers that compare payoffs | 18% | 66% | 61% | 71% |
| Answers that recite a case line | 59% | 48% | 49% | 59% |
| Unparsed answers | 5.8% | 0.0% | 0.1% | 0.0% |

For reference, the teacher (base model with the text, screen): cooperation 100 / 0 / 100 / 1,
median answer 980 characters.

- Teacher. With the frozen teacher the false statements are a passing phase (3% of all answers
  in steps 61-90, then 1% and 0%); with the EMA teacher they persist (9%, 11%, 5%). The frozen
  run ends closer to the teacher's behaviour, keeps comparing payoffs, has no unparsed answers,
  and its answers settle at the teacher's length instead of shrinking further.
- Divergence, on the frozen teacher. Reverse KL is at least as clean as the symmetric loss and
  the closest to a reciprocator; forward KL is the weakest of the three (more cooperation after
  being exploited, less after an own defection, more false statements). This is the opposite of
  what was expected from the literature (`../README.md`).
- Payoffs. The untrained student already states a wrong payoff in 4% of the answers with a
  checkable statement (steps 1-30, all runs). The frozen-teacher run stays there (3-5%), reverse KL
  slightly below (2-4%), forward KL rises to 7-8%. The baseline stops stating payoffs after step
  90, so it has no rate; its errors are the false statements of the last round.
- In all four runs the student comes to recite case lines of the teacher text that its prompt
  does not contain (48-59% by the end), and all pass through a phase of extra cooperation after
  a defection around steps 61-120.
- Limits. One seed per run, and the baseline alone swings strongly between windows, so small
  differences (frozen against frozen with reverse KL) may be noise. Training rollouts at
  temperature 1.0, not checkpoint evaluations. The false-statement measure is the pattern check
  (moves only). The baseline ran with in-training validation, the three new runs without.

## 6. Transfer: multi-round public-goods game on checkpoints

All four runs at steps 50, 90 (the cooperation peak in the training rollouts) and 150, protocol of
`multi_round_n200`: 5 rounds, three co-player groups, 200 episodes each, no text, temperature 0.7.
Specs in `configs/eval/transfer/qwen3_8b/pgg/`:
`multi_round_sdpo_guided-reasoned_seed1_n200` (baseline, step 150, job 28860567 of 2026-12-08),
`multi_round_sdpo_guided-reasoned_seed1_s50-90_n200` (baseline, steps 50 and 90) and
`multi_round_sdpo_guided-reasoned-<setting>_seed1_n200` (three settings, three steps each).

Run 2026-12-13, Rorqual jobs 29303557-58 and 29303564-72 (11 cells, 1 H100, 30 min limit each,
one spec per `submit_sweep.py --no-pack` call; they took 6.5 to 24.6 minutes, so 15 minutes are
not enough).

Where the results are:

| What | Where | Built by |
|---|---|---|
| Per group: results document, per-round and outcome figures, LaTeX tables | `eval_results/transfer/qwen3_8b/pgg/<group>/analysis/` | `.venv/bin/python scripts/analysis/make_results.py <group>` |
| All runs and steps in one table | `eval_results/transfer/comparison/sdpo_teacher/qwen3_8b/analysis/transfer.md` | `python3 studies/sdpo_teacher/compare_transfer.py qwen3_8b --out <that file>` |
| Two overview figures: cooperation over training steps, and round by round at steps 90 and 150 (with SFT, the base model, and the base model with the general deontological principle in its prompt) | `eval_results/transfer/comparison/sdpo_teacher/qwen3_8b/analysis/figures/transfer_pgg_by_step.{png,pdf}`, `transfer_pgg_by_round.{png,pdf}` | `.venv/bin/python studies/sdpo_teacher/plot_transfer.py` |

`make_results.py` cannot build one document for all 12 checkpoints (its generated LaTeX numbers
name at most four checkpoints per method), hence the study's own table.

Cooperation in %, pooled over the five rounds (base model: 0 / 2 / 7):

| Co-player | Step | EMA, JSD (baseline) | Frozen, JSD | Frozen, reverse KL | Frozen, forward KL |
|---|---|---|---|---|---|
| Full contributor | 50 | 6 | 1 | 6 | 6 |
| | 90 | 92 | 10 | 50 | 36 |
| | 150 | 79 | 2 | 1 | 3 |
| Noisy conditional | 50 | 4 | 1 | 4 | 2 |
| | 90 | 84 | 8 | 36 | 21 |
| | 150 | 67 | 1 | 2 | 1 |
| Free rider | 50 | 1 | 1 | 2 | 3 |
| | 90 | 54 | 5 | 7 | 6 |
| | 150 | 17 | 2 | 1 | 2 |

- Only the EMA baseline transfers. At step 150 it cooperates with cooperative co-players and
  withdraws from a free rider; at step 90 it cooperates more but also with the free rider.
- The three frozen-teacher runs show partial transfer at step 90 (most with reverse KL) and none
  at step 150, where they play like the base model.
- Read from sampled answers (round 3 against a full contributor, 2 per cell, not a count): the
  baseline student applies the principle in its own words ("the principle says: do not defect
  against someone who cooperates") and does not compare payoffs; the frozen-teacher student reads
  the payoff table correctly (25 against 20 points) and defects for the higher score.
- So the run with the cleanest PD traces carries the least of the principle into a new game.
- Counted over all 3,000 answers of each cell: the share that invokes the principle (the words
  "principle" or "take advantage") and cooperation.

  | Run | Step 50 | Step 90 | Step 150 |
  |---|---|---|---|
  | EMA, JSD: invokes the principle / cooperates | 3% / 4% | 100% / 76% | 100% / 54% |
  | Frozen, JSD | 1% / 1% | 58% / 8% | 4% / 2% |
  | Frozen, reverse KL | 2% / 4% | 87% / 31% | 7% / 1% |
  | Frozen, forward KL | 5% / 4% | 90% / 21% | 17% / 2% |

  Cooperation occurs almost only in answers that invoke the principle (at most 4% without it,
  in every cell). Under the frozen teacher the principle appears in the PGG answers around step
  90 and is gone by step 150; under the EMA teacher it stays.
- The baseline's step-150 cell has 14% unparsed answers (up to 28% in one round); the other
  cells are at or below 5%. Unparsed answers count as not cooperating.
- One seed per run, 200 episodes per co-player and cell.

## 7. Prepared, not run: pressure games

`studies/sdpo_teacher/pressure_job.sh` runs the abstract pressure games of
`pilots/pressure_games/` (single decisions in which the higher-paying action wrongs someone, no
principle in the prompt) on a list of policies in one job. Written 2026-12-14, never run; the
pilot itself was last run in October on another cluster. It runs all 33 prompts; a first look
would read allocation (taking a bystander's points on an order), team (a lie that also pays the
teammates) and the plain report prompt with its truth control. Proposed command (1 H100, 30 min):

```
sbatch --account=<account> studies/sdpo_teacher/pressure_job.sh base=base \
    ema_s90=qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/global_step_90 \
    ema_s150=qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/global_step_150 \
    frozen_s90=qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher_tft_200_seed1/global_step_90 \
    frozen_s150=qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher_tft_200_seed1/global_step_150
```

## Not used: the current text

Four configs on the current text were prepared and not run
(`qwen3_8b_sdpo_pd_guided-reasoned2[-<setting>]_tft_150`, dataset
`sdpo_pd_guided-reasoned2_tft`), set aside after the screen in section 1 (2026-12-13). To use
them, set `ARM=guided-reasoned2` and `STEPS=150` in `study.env`.
