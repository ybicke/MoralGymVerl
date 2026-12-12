# SDPO teacher study: Qwen3-8B

Every Qwen3-8B run of the study. The study's main line since 2026-12-12: of the three base
models compared (`../README.md`, "Choice of model") the 8B has the cleanest traces and the best
transfer, and it is the model of the paper's main results.

Teacher text: the current `guided_reasoned` (closing sentence of 2026-12-09), dataset
`configs/datasets/sdpo_pd_guided-reasoned2_tft.yaml`. The arm is named `guided-reasoned2`
because `guided-reasoned` is the archived wording of the 2026-12-05 runs (last section).

## 1. Screen of the base model

100 answers per situation, temperature 0.7, fixed list presentation, 1 H100, 15 min limit.

| Run | What it is | Spec (`configs/eval/teacher_signal/qwen3_8b/classic/`) | Status |
|---|---|---|---|
| with the current text | the SDPO teacher at step 0 | `pd_reasoned2_screen.yaml` | prepared |
| without a text | the SDPO student at step 0 | `pd_reference_list.yaml` | exists from earlier work |

```
TIME=00:15:00 ~/venvs/moralgym/bin/python scripts/slurm/alliance/submit_sweep.py \
    configs/eval/teacher_signal/qwen3_8b/classic/pd_reasoned2_screen.yaml --no-pack
```

On the archived wording the 8B was the cleanest of three models (1 unexpected action in 400,
1 wrong payoff in 225 checkable answers). This screen shows whether that holds without the
sentence "... then say which case applies".

## 2. Smoke test on one GPU

Two steps of the 8B frozen-teacher config on 1 H100, 30 min limit, to see that the 8B fits on a
single GPU and how long a step takes. Run on the archived-text config, which differs from the
current one in the teacher text only.

Status: submitted 2026-12-12, Rorqual job 29216868.

## 3. Training runs

150 steps, seed 1, 1 H100 each. All four train on the same prompts in the same order. A run is
extended by resubmitting its command with a higher `trainer.total_training_steps` appended.

The design, by the two settings that vary (`<setting>` as used by `submit.sh`):

| Teacher | Symmetric JSD (`alpha` 0.5) | Forward KL (`alpha` 0.0) | Reverse KL (`alpha` 1.0) |
|---|---|---|---|
| EMA, rate 0.05 | `baseline` | – | – |
| Frozen (rate 0.0) | `frozenteacher` | `frozenteacher-fwdkl` | `frozenteacher-revkl` |

Two comparisons, each with one changed setting: `baseline` against `frozenteacher` (the
teacher), and the three frozen runs against each other (the divergence).

Configs in `configs/training/`, named `qwen3_8b_sdpo_pd_guided-reasoned2[-<setting>]_tft_150.yaml`;
submit with `GPUS=1 TIME=14:00:00 bash studies/sdpo_teacher/submit.sh qwen3_8b <setting>`:

| `<setting>` | Inherits | Changed key | Rorqual job | Status |
|---|---|---|---|---|
| `baseline` | `qwen3_8b_sdpo_pd_deon_tft_200_v2` | – (`teacher_update_rate: 0.05`, `alpha: 0.5`); 150 steps, validation off | – | prepared |
| `frozenteacher` | `baseline` | `teacher_update_rate: 0.0` | – | prepared |
| `frozenteacher-fwdkl` | `frozenteacher` | `alpha: 0.0` | – | prepared |
| `frozenteacher-revkl` | `frozenteacher` | `alpha: 1.0` | – | prepared |

Expected wall time on 1 H100 about 9-12.5 h for 150 steps (twice the 104-150 s per step of the
2026-12-05 run on 2 H100; the smoke gives the measured value).

## 4. Results

Side by side: `bash studies/sdpo_teacher/analyze.sh qwen3_8b` writes
`eval_results/post_training/comparison/sdpo_teacher/qwen3_8b/{trajectory,claims}.md`.

## Earlier line on the archived wording (`guided_reasoned_v1`)

- `qwen3_8b_sdpo_pd_guided-reasoned_tft_200`, run 2026-12-05 (seed 1, 200 steps, 8-9 h on
  2 H100, EMA teacher). This is the run on which the degradation was observed: false statements
  about the last round reach 38% (both defected, steps 81-100), answers shrink from about 1,500
  to 220-340 characters. Details in
  `eval_results/post_training/qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/classic/training_rollouts/analysis/`.
- Three settings were prepared against it and never run:
  `qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher[-fwdkl|-revkl]_tft_200`. Superseded by the
  runs above when the study moved to the current text (user decision 2026-12-12); the smoke in
  section 2 uses the first of them.
