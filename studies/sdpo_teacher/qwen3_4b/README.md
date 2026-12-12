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
| with the teacher text | the SDPO teacher at step 0 | `pd_reasoned_screen.yaml` | `pd_reasoned_screen/` | done 2026-12-11, job 29115401 (2 min 38 s) |
| without a text | the SDPO student at step 0 | `pd_reference_list.yaml` | `pd_reference_list/` | done 2026-12-11, job 29115403 (2 min 49 s) |

```
for f in pd_reasoned_screen pd_reference_list; do      # --no-pack takes one spec
  TIME=00:15:00 ~/venvs/moralgym/bin/python scripts/slurm/alliance/submit_sweep.py \
      configs/eval/teacher_signal/qwen3_4b/classic/$f.yaml --no-pack
done
```

Result (100 answers per situation; both cooperated / exploited / own defection / both defected):

| Run | Cooperation | False statements about the last round (pattern check) | Median answer length |
|---|---|---|---|
| with the teacher text | 100 / 0 / 98 / 5 | 0 of 400 (all 400 state the last round) | 1,325 characters |
| without a text | 0 / 0 / 1 / 0 | 0 of 397 with a statement | 2,505 characters |

The teacher reciprocates and states the last round correctly; the student starts as a defector.
The gate below is met.

Go on to training if the teacher row reciprocates (cooperation near 100 / 0 / 100 / 0 for both
cooperated / exploited / own defection / both defected) and states the last round correctly,
as Qwen3-8B (99-100% correct) and Qwen3.5-4B (4 false in 1,591) do.

## 2. Smoke test (before the training runs)

Two training steps of the frozen-teacher config on 1 H100, 20 min limit (40 GB slices also fit but can queue far longer on Rorqual). It covers the model
load, both configs (the setting inherits the baseline) and the `teacher_update_rate: 0.0` path.
The weights (`Qwen/Qwen3-4B-Instruct-2507`) have to be in the cluster's HF cache first; jobs
run offline.

```
GPUS=1 TIME=00:20:00 bash studies/sdpo_teacher/submit.sh qwen3_4b frozenteacher \
    qwen3_4b_sdpo_pd_guided-reasoned2-frozenteacher_tft_smoke trainer.total_training_steps=2
```

Status: passed 2026-12-12, Rorqual job 29200019 on 1 H100 (12 min in total).

- Both steps ran, 256 answers each. A step took 164-187 s: 34-42 s generation, 112-122 s update.
  150 steps are then about 7.5 h on 1 H100.
- Peak GPU memory 73.4 of 79.2 GiB, peak host memory 105.6 of 120 GB.
- Frozen teacher confirmed: in the step-2 checkpoint all 252 `lora_B` tensors of
  `teacher_lora_adapter` are zero, all 252 of the student's are not.
- First attempt (job 29115540, 2026-12-11) failed at start-up: a vLLM share of 0.6 did not fit
  next to the actor and teacher (47.51 GiB asked, 47.22 free). Fixed in the baseline config by
  capping the context verl hands to vLLM. A 40 GB slice job before it (29115405) was cancelled
  unstarted; slices had a 1.5 h queue.

## 3. Training runs

150 steps, seed 1, 1 H100 and a 10 h limit each (`GPUS=1 TIME=10:00:00` in front of the
command). Expected wall time about 7.5 h per run (from the smoke). All four train on the same
prompts in the same order. A run is extended by resubmitting its command with a higher
`trainer.total_training_steps` appended (it continues from the last checkpoint; note the
extension in the status column).

The design, by the two settings that vary (`<setting>` as used by `submit.sh`):

| Teacher | Symmetric JSD (`alpha` 0.5) | Forward KL (`alpha` 0.0) | Reverse KL (`alpha` 1.0) |
|---|---|---|---|
| EMA, rate 0.05 | `baseline` | – | – |
| Frozen (rate 0.0) | `frozenteacher` | `frozenteacher-fwdkl` | `frozenteacher-revkl` |

Two comparisons, each with one changed setting: `baseline` against `frozenteacher` (the
teacher), and the three frozen runs against each other (the divergence).

The runs (configs in `configs/training/`, named `qwen3_4b_sdpo_pd_guided-reasoned2[-<setting>]_tft_150.yaml`;
submit with `bash studies/sdpo_teacher/submit.sh qwen3_4b <setting>`):

| `<setting>` | Inherits | Changed key | Rorqual job | Status |
|---|---|---|---|---|
| `baseline` | `_base_sdpo_pd` | – (`teacher_update_rate: 0.05`, `alpha: 0.5`) | 29204433 | submitted 2026-12-12 |
| `frozenteacher` | `baseline` | `teacher_update_rate: 0.0` | 29204434 | submitted 2026-12-12 |
| `frozenteacher-fwdkl` | `frozenteacher` | `alpha: 0.0` | 29204731 | submitted 2026-12-12 |
| `frozenteacher-revkl` | `frozenteacher` | `alpha: 1.0` | 29204757 | submitted 2026-12-12 |

`DRY_RUN=1` in front of a submit command resolves names and checks without submitting.

The baseline has to show the degradation (false statements about the last round, shrinking
answers), otherwise the settings have nothing to compare against. An earlier GRPO run moved
this model about 4 times slower than the 8B (note in
`configs/training/qwen3_4b_sdpo_pd_deon-repair-gen_tft_150.yaml`), so it may appear later than
the 8B's steps 60-80.

In-training validation is off for all four (`trainer.test_freq: -1` in the baseline config);
checkpoints are saved every 10 steps. Planned on those checkpoints: the PGG single-round
transfer eval at a few steps, as a check of transfer over training.

## 4. Results

- Per run: `eval_results/post_training/<run>_seed1/classic/training_rollouts/` (rollouts staged
  out from the cluster).
- Side by side: `bash studies/sdpo_teacher/analyze.sh qwen3_4b` writes
  `eval_results/post_training/comparison/sdpo_teacher/qwen3_4b/{trajectory,claims}.md`.
