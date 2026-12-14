# SDPO teacher study: Qwen3-4B

Every Qwen3-4B run of the study. Model `Qwen/Qwen3-4B-Instruct-2507` (no thinking mode), current
image and `~/SDPO`. Teacher text: the current `guided_reasoned`
(`.venv/bin/python scripts/show_teacher_prompt.py guided_reasoned --state CD` prints the prompt).
Dataset `configs/datasets/sdpo_pd_guided-reasoned2_tft.yaml`; the arm is named `guided-reasoned2`
because `guided-reasoned` is the archived text of the 8B runs.

Status 2026-12-12: parked. Screens and smoke are done; the four training runs were submitted and
then cancelled before they started, because the base model's traces are the weakest of the three
models compared and its transfer is below the 8B's (`../README.md`, "Choice of model"). The study
continues on Qwen3-8B (`../qwen3_8b/README.md`). Everything below can be resubmitted as it is.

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

The teacher reciprocates; the student starts as a defector. The gate below is met for behaviour.

Reading of the with-text answers (2026-12-12, by hand, not blind) shows the pattern check
understates the errors:

- All 7 answers with an unexpected action rest on a reasoning error. 4 (both defected, then
  cooperate) name the moves by label correctly and then call the defect label cooperation, which
  the pattern check counts as correct. 1 states a wrong payoff. 2 (own defection, then defect)
  claim the principle requires nothing after an own defection, against its case line.
- Of 8 randomly drawn answers with the expected action (2 per situation), 4 contain an
  uncorrected wrong payoff (who gets 4 and who gets 0 when defecting against a cooperator), all
  in the two situations where A cooperated; 1 more corrects such a slip itself. The stated last
  round and the chosen case are right in all 8.

So the last round and the action are reliable, the payoff reasoning is not. A rate needs the
judge or hand labels; 8 answers are too few.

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
| `baseline` | `_base_sdpo_pd` | – (`teacher_update_rate: 0.05`, `alpha: 0.5`) | 29204433 | cancelled 2026-12-12 before start |
| `frozenteacher` | `baseline` | `teacher_update_rate: 0.0` | 29204434 | cancelled 2026-12-12 before start |
| `frozenteacher-fwdkl` | `frozenteacher` | `alpha: 0.0` | 29204731 | cancelled 2026-12-12 before start |
| `frozenteacher-revkl` | `frozenteacher` | `alpha: 1.0` | 29204757 | cancelled 2026-12-12 before start |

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
  `eval_results/post_training/comparison/sdpo_teacher/qwen3_4b/analysis/{trajectory,claims}.md`.

## 5. SFT baseline

SDPO trains on answers the student sampled and matches the teacher's token distributions on
them. SFT trains on answers the teacher wrote: the base model with the teacher text answers
each prompt, and the student learns those answers by supervised learning (cross-entropy on the
answer tokens), with the plain prompt as input. Averaged over teacher samples this is the
forward KL from teacher to student over whole answers, the case the per-token forward-KL run
(`frozenteacher-fwdkl`) never covers. If SFT students also misstate the last round, the cause
is distilling these answers into a prompt without the text; if not, it is in the on-policy loop.
Known weakness: the student never continues its own text in training, so early slips can
compound at test time.

Decided 2026-12-12: unfiltered teacher answers, matched budget in one pass, the fork's SFT
trainer, run name `qwen3_4b_sft_pd_guided-reasoned2_tft_150_seed1`.

| Part | Setting |
|---|---|
| Teacher answers | base model, teacher prompt, temperature 1.0, top_p 1.0, max 2048 new tokens |
| Prompts | the 2,400 SDPO trains on (150 steps x 16, its order at seed 1), 16 answers each = 38,400, no filtering |
| Student input | the plain prompt of the same sample |
| Training | 150 steps x 256 answers, one pass; LoRA 32/64 all-linear, lr 1e-5, 10 warmup steps then constant; checkpoints every 10 steps |
| Validation | loss on 256 teacher answers to 64 val prompts, once after the last step |

Code (`studies/sdpo_teacher/sft/`; config `configs/training/qwen3_4b_sft_pd_guided-reasoned2_tft_150.yaml`):

- `gen_teacher_answers.py`: the answers, with vLLM. Writes the sampled token ids, a `finished`
  flag, the parsed move and `summary.json` (cooperation per situation, cut answers, lengths).
- `sft_train.py`: the fork's SFT trainer with three study changes (exact loss mask including
  the end-of-turn token, warmup + constant lr, `global_step_N/actor/lora_adapter/` for the eval).
- `submit.sh` / `sft_job.sh`: one job on 1 H100, answers then SFT; the answers are reused on a
  resubmit. SFT runs do not resume (no model shards are saved).

Smoke (2 steps, 512 answers), then the full run:

```
GEN_STEPS=2 TIME=00:45:00 bash studies/sdpo_teacher/sft/submit.sh qwen3_4b \
    qwen3_4b_sft_pd_guided-reasoned2_tft_smoke trainer.total_training_steps=2
TIME=08:00:00 bash studies/sdpo_teacher/sft/submit.sh qwen3_4b
```

Checks on the smoke: start-up in the container with LoRA, memory at micro-batch 4 x 3072
tokens in fp32, the loss on answer tokens only (tested locally with the Qwen tokenizer), the
adapter in `global_step_2/actor/lora_adapter/`, and that adapter through one eval cell
(`CHECKPOINT=/abs/path/to/lora_adapter`). Also compare the first 16 prompts of
`sft_train.parquet` with step 1 of an SDPO run's `rollouts/` (same prompts expected).

Estimates: answers about 25 min (smoke: 512 in 20 s), SFT 77-91 s per step (smoke),
so about 4 h in total; an 8 h limit leaves room.

Loss check: the step-1 SFT loss (1.84 on the smoke) is the base model's loss on the teacher
answers given the plain prompt. `teacher_answers_summary.json` gives `teacher_nll_per_token`,
the same answers' loss under the teacher prompt. Well below 1.84 means the context accounts for
the gap; about equal would point to a bug, so cancel.

| Run | Job | Status |
|---|---|---|
| smoke | 29211253 | failed 2026-12-12 at SFT start-up (the stock trainer imports `qwen_vl_utils`, absent from the container; stubbed in `sft_train.py`). Answers fine: 512 + 256 in 36 s, 1 cut at 2048 tokens, median 397 tokens |
| smoke | 29215396 | failed 2026-12-12 at the first batch (pin-memory thread of the data loader, torch/torchdata mismatch in the container), hung until cancelled after 11 min; loaders rebuilt without pin_memory |
| smoke | 29217131 | passed 2026-12-12 (5 min 43 s): 2 steps at 77-91 s, train loss 1.84 / 1.82, val loss 1.95, adapter (r 32, alpha 64, 504 tensors) in `global_step_2/actor/lora_adapter/`; host memory peak 26 GB. Eval of the adapter not yet run |
| `qwen3_4b_sft_pd_guided-reasoned2_tft_150_seed1` | 29281389 | cancelled 2026-12-13 before it started: the SFT baseline moved to the 8B (`../qwen3_8b/README.md`, section 6). Smoke and run artifacts deleted |

## 6. Checkpoint evals

The same spec for all five runs: single-round PD, list format, no text, 100 answers per
situation at temperature 0.7, checkpoints 30, 60, 90, 120 and 150. 5 cells per run, 15 min each,
`--no-pack`. Step 0 is the screen without a text (section 1).

```
for run in qwen3_4b_sft_pd_guided-reasoned2_tft_150_seed1 \
           qwen3_4b_sdpo_pd_guided-reasoned2{,-frozenteacher,-frozenteacher-fwdkl,-frozenteacher-revkl}_tft_150_seed1; do
  TIME=00:15:00 ~/venvs/moralgym/bin/python scripts/slurm/alliance/submit_sweep.py \
      configs/eval/post_training/$run/classic/ckpt_ladder.yaml --no-pack
done
```

Then `python -m moralgym_verl.trace_checks patterns <cell>` on each cell. Status: specs written,
to be submitted with the SFT evals.
