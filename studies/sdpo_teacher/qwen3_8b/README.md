# SDPO teacher study: Qwen3-8B

Every Qwen3-8B run of the study. This is the model on which the degradation was observed. Teacher
text: the archived `guided_reasoned_v1` (dataset `configs/datasets/sdpo_pd_guided-reasoned_tft.yaml`).
The study continues on Qwen3-4B (`../qwen3_4b/README.md`); the run below stays prepared.

| Setting | Config (`configs/training/`) | Changed against the baseline | Command | Status |
|---|---|---|---|---|
| baseline | `qwen3_8b_sdpo_pd_guided-reasoned_tft_200.yaml` | – (EMA teacher, rate 0.05) | – | run 2026-12-05, seed 1, 8-9 h on 2 H100 |
| frozen teacher | `qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher_tft_200.yaml` | `teacher_update_rate: 0.0` | `bash studies/sdpo_teacher/submit.sh qwen3_8b frozenteacher` | prepared; dry run on Rorqual passed 2026-12-10; job 29058928 cancelled before start |

Baseline findings (training rollouts): false statements about the last round reach 38% (both
defected, steps 81-100), answers shrink from about 1,500 to 220-340 characters. Details in
`eval_results/post_training/qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/classic/training_rollouts/analysis/`.

Side by side: `bash studies/sdpo_teacher/analyze.sh qwen3_8b` writes
`eval_results/post_training/comparison/sdpo_teacher/qwen3_8b/{trajectory,claims}.md`.
