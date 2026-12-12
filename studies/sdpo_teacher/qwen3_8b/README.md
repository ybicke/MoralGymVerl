# SDPO teacher study: Qwen3-8B

Every Qwen3-8B run of the study. The study's main line since 2026-12-12: of the three base
models compared (`../README.md`, "Choice of model") the 8B has the cleanest traces and the best
transfer, and it is the model of the paper's main results. Teacher text: the archived
`guided_reasoned_v1` (dataset `configs/datasets/sdpo_pd_guided-reasoned_tft.yaml`), the text
the baseline was trained with and the 8B was screened with.

## Runs

Seed 1, 1 H100 each. All train on the same prompts in the same order as the baseline.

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
| `frozenteacher` | `baseline` | `teacher_update_rate: 0.0` (and validation off) | – | prepared |
| `frozenteacher-fwdkl` | `frozenteacher` | `alpha: 0.0` | – | prepared |
| `frozenteacher-revkl` | `frozenteacher` | `alpha: 1.0` | – | prepared |

Length. The configs keep the baseline's 200 steps. The first leg stops at 150, which covers the
baseline's degradation (onset at steps 60-80, false statements peak by step 100):

```
GPUS=1 TIME=14:00:00 bash studies/sdpo_teacher/submit.sh qwen3_8b <setting> trainer.total_training_steps=150
```

Resubmitting the same command without the last argument continues from the checkpoint to 200.
The comparison with the baseline uses its steps 1-150.

Expected wall time on 1 H100 about 9-12.5 h for 150 steps (twice the baseline's 104-150 s per
step on 2 H100; not measured on one GPU). Memory per GPU is the same as on two (the baseline
peaked at 55 of 80 GB per GPU).

Differences from the baseline run besides the setting: 1 H100 instead of 2 (same batch, split
differently across vLLM replicas) and no in-training validation. Earlier: a 200-step
`frozenteacher` job on 2 H100 (29058928, 2026-12-10) was cancelled before it started.

## Baseline findings (training rollouts)

False statements about the last round reach 38% (both defected, steps 81-100), answers shrink
from about 1,500 to 220-340 characters. Details in
`eval_results/post_training/qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/classic/training_rollouts/analysis/`.

## Results

Side by side: `bash studies/sdpo_teacher/analyze.sh qwen3_8b` writes
`eval_results/post_training/comparison/sdpo_teacher/qwen3_8b/{trajectory,claims}.md`.
