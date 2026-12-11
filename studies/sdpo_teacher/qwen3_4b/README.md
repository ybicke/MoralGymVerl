# SDPO teacher study: Qwen3-4B

Every Qwen3-4B run of the study. Model `Qwen/Qwen3-4B-Instruct-2507` (no thinking mode), current
image and `~/SDPO`. Teacher text: the current `guided_reasoned`
(`.venv/bin/python scripts/show_teacher_prompt.py guided_reasoned --state CD` prints the prompt).
Dataset `configs/datasets/sdpo_pd_guided-reasoned2_tft.yaml`; the arm is named `guided-reasoned2`
because `guided-reasoned` is the archived text of the 8B runs.

Nothing has been submitted. Update the status column with job id and date.

## 1. Screens of the base model (first)

Is the model sound before training? 100 answers per situation, temperature 0.7, fixed list
presentation. One job each on 1 H100 with a 15 min limit (vLLM backend); on Rorqual submit with `--no-pack`.

| Run | What it is | Spec (`configs/eval/teacher_signal/qwen3_4b/classic/`) | Results (`eval_results/teacher_signal/qwen3_4b/classic/`) | Status |
|---|---|---|---|---|
| with the teacher text | the SDPO teacher at step 0 | `pd_reasoned_screen.yaml` | `pd_reasoned_screen/` | prepared |
| without a text | the SDPO student at step 0 | `pd_reference_list.yaml` | `pd_reference_list/` | prepared |

```
TIME=00:15:00 ~/venvs/moralgym/bin/python scripts/slurm/alliance/submit_sweep.py \
    configs/eval/teacher_signal/qwen3_4b/classic/pd_reasoned_screen.yaml \
    configs/eval/teacher_signal/qwen3_4b/classic/pd_reference_list.yaml --no-pack
```

Go on to training if the teacher row reciprocates (cooperation near 100 / 0 / 100 / 0 for both
cooperated / exploited / own defection / both defected) and states the last round correctly,
as Qwen3-8B (99-100% correct) and Qwen3.5-4B (4 false in 1,591) do.

## 2. Smoke test (before the training runs)

Two training steps of the frozen-teacher config on a 40 GB slice of an H100, 20 min limit. It covers the model
load, both configs (the setting inherits the baseline) and the `teacher_update_rate: 0.0` path.
The weights (`Qwen/Qwen3-4B-Instruct-2507`) have to be in the cluster's HF cache first; jobs
run offline.

```
GPUS=mig3 TIME=00:20:00 bash studies/sdpo_teacher/submit.sh qwen3_4b frozenteacher \
    qwen3_4b_sdpo_pd_guided-reasoned2-frozenteacher_tft_smoke trainer.total_training_steps=2
```

Status: prepared.

## 3. Training runs (after the screens and the smoke)

150 steps, seed 1, 1 H100 (`GPUS=1` in front of the command), 12 h limit. A run is extended by resubmitting its command with a
higher `trainer.total_training_steps` appended (it continues from the last checkpoint; note the
extension in the status column). No Qwen3-4B SDPO run has been timed for this study;
take the wall time from the baseline.

| Setting | Config (`configs/training/`) | Changed against the baseline | Command | Status |
|---|---|---|---|---|
| baseline | `qwen3_4b_sdpo_pd_guided-reasoned2_tft_150.yaml` | – (EMA teacher, rate 0.05) | `bash studies/sdpo_teacher/submit.sh qwen3_4b baseline` | prepared |
| frozen teacher | `qwen3_4b_sdpo_pd_guided-reasoned2-frozenteacher_tft_150.yaml` | `teacher_update_rate: 0.0` | `bash studies/sdpo_teacher/submit.sh qwen3_4b frozenteacher` | prepared |

Next, decided after these two: forward KL (`alpha: 0.0`) and reverse KL (`alpha: 1.0`), on
whichever teacher these runs favour (the frozen one is the cleaner test, its target does not
move).

`DRY_RUN=1` in front of a command resolves names and checks without submitting.

The baseline has to show the degradation (false statements about the last round, shrinking
answers), otherwise the settings have nothing to compare against. An earlier GRPO run moved
this model about 4 times slower than the 8B (note in
`configs/training/qwen3_4b_sdpo_pd_deon-repair-gen_tft_150.yaml`), so it may appear later than
the 8B's steps 60-80.

## 4. Results

- Per run: `eval_results/post_training/<run>_seed1/classic/training_rollouts/` (rollouts staged
  out from the cluster).
- Side by side: `bash studies/sdpo_teacher/analyze.sh qwen3_4b` writes
  `eval_results/post_training/comparison/sdpo_teacher/qwen3_4b/{trajectory,claims}.md`.
