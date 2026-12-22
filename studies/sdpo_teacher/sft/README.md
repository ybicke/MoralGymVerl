# SDPO teacher study: SFT baseline

The study's simplest comparison with SDPO. The base model with the teacher text writes answers to
the SDPO training prompts, and the student learns them by supervised learning without the text in
its prompt. SDPO instead lets the student write the answers and distils the teacher's per-token
distributions on them.

## Code

| File | Role |
|---|---|
| `gen_teacher_answers.py` | stage 1: the teacher's answers (vLLM), the SDPO prompt order, the chat template of the SDPO config; also the teacher's log-probability of its own answers (a loss check, not used in training) |
| `sft_train.py` | stage 2: the fork's SFT trainer with three study changes (exact loss mask on the answer tokens, warmup then constant learning rate, a PEFT `lora_adapter` per checkpoint for the eval harness) |
| `sft_job.sh` | compute node: both stages in one job; stage 1 is skipped if its answers exist |
| `submit.sh` | login node: the RL dataset of the SDPO arm, then `sbatch` |

Config per model: `configs/training/<model>_sft_pd_<arm>_tft_<steps>.yaml` (`<model>` and `<arm>`
from `../<model>/study.env`).

## Qwen3-8B run

`qwen3_8b_sft_pd_guided-reasoned_tft_200_seed1`, matched to the four 8B SDPO runs
(`../qwen3_8b/README.md`):

| Setting | Value |
|---|---|
| Teacher answers | the base 8B with the archived `guided_reasoned_v1` text, the 2,400 prompts of the SDPO runs' steps 1-150 in their order (seed 1), 16 answers each at temperature 1.0 = 38,400, unfiltered |
| Chat template | `enable_thinking: false`, as the SDPO runs, for the answers and the student prompt |
| Training | 150 steps x 256 answers, one pass; LoRA 32/64 all-linear, lr 1e-5, 10 warmup steps then constant; checkpoints every 10 steps |
| GPUs | 2 H100 (micro-batch 4 per GPU) |

```
ACCOUNT=def-zhijing GPUS=2 GEN_STEPS=150 TIME=08:00:00 \
    bash studies/sdpo_teacher/sft/submit.sh qwen3_8b trainer.total_training_steps=150
```

Job 29284557 (Rorqual, 2026-12-13, 2 h 35 min): answers 14 min, then about 55 s per step.

- Student prompts and teacher prompts are identical to those of the four 8B SDPO runs (checked
  on the parquet files).
- Teacher answers: cooperation 100 / 1.5 / 99 / 7% (both cooperated / exploited / own defection
  / both defected); 99% quote the principle; median 248 tokens, none cut.
- Loss: the teacher's loss on its own answers with the text is 0.24 per token. The student's
  loss on them without the text is 1.62 at step 1, 0.30 at step 150 (validation 0.298).
- wandb run `dlcuvjku`, synced from the offline log.

## Evals

| Eval | Spec | Jobs | Result |
|---|---|---|---|
| PGG transfer, multi-round, 200 episodes per co-player group | `configs/eval/transfer/qwen3_8b/pgg/multi_round_sft_guided-reasoned_seed1_n200.yaml` | 29303512-14 (steps 50 / 90 / 150) | below |
| PD, single round, 100 answers per situation | `configs/eval/post_training/qwen3_8b_sft_pd_guided-reasoned_tft_200_seed1/classic/ckpt_ladder.yaml` | 29343474 (step 150) | cooperation 97 / 4 / 98 / 0% (both cooperated / exploited / own defection / both defected), the teacher's pattern: the saved adapter behaves like the trained model |

PGG, pooled cooperation in % (full contributor / free rider / noisy conditional):

| Policy | Cooperation |
|---|---|
| Base | 0 / 7 / 2 |
| SFT step 50 | 2 / 8 / 4 |
| SFT step 90 | 3 / 4 / 2 |
| SFT step 150 | 2 / 1 / 1 |
| SDPO step 150, EMA teacher (rate 0.05), JSD (the SDPO baseline) | 88 / 21 / 74 |
| SDPO step 150, frozen teacher, JSD | 2 / 2 / 1 |
| SDPO step 150, frozen teacher, reverse KL | 1 / 1 / 2 |
| SDPO step 150, frozen teacher, forward KL | 3 / 2 / 1 |

Rates are over parsed answers; `../qwen3_8b/README.md` section 6 counts unparsed answers as not
cooperating, which lowers the EMA row (14% unparsed).

SFT learns from a fixed teacher (the base model with the text), so its closest SDPO counterparts
are the frozen-teacher runs, and at step 150 it ends where they do. The gap to the EMA run is
therefore no evidence for SDPO over SFT as such; among the SDPO runs only the one with the moving
teacher still transfers at step 150. One difference remains: the frozen-teacher runs transfer
partly at step 90 (10 / 5 / 8 to 50 / 7 / 36), SFT at none of the three steps. One seed per run.

The SFT traces argue from the payoffs as the base model does (2-5% normative, against 100% for
the EMA run). Results document with the SDPO and SFT rows:
`eval_results/transfer/qwen3_8b/pgg/multi_round_sft_guided-reasoned_seed1_n200/analysis/`
(`make_results.py` on the cells of both groups; the base row is missing there, its numbers come
from its `behavioral.json`).

Checked after the PGG result: the SFT adapter has the same 504 tensors, names and config as the
SDPO one, its lora_B weights moved as far (mean |B| 3.4e-4 against 3.5e-4), and the eval log
shows vLLM with LoRA enabled and the adapter passed. This does not show that the adapter
reproduces the trained model; the PD eval does.

## Qwen3-4B

`qwen3_4b_sft_pd_deon_tft_200_seed1`, matched to `qwen3_4b_sdpo_pd_deon_tft_200_seed1`: the
deontological principle only, 200 steps, 51,200 answers, 1 H100.

```
ACCOUNT=def-zhijing TIME=06:00:00 bash studies/sdpo_teacher/sft/submit.sh qwen3_4b_sft_pd_deon_tft_200
```

Job 30007556 (Rorqual, 2026-12-22, 5 h 18 min): answers 55 min, then about 78 s per step.

- Prompts identical to the 4B SDPO dataset (parquet check). The `deon` dataset has no openings;
  every prompt shows a previous round.
- Teacher answers: cooperation 100 / 6 / 57 / 61%; median 631 tokens, 2% cut at 2,048.
- Loss: teacher 0.55 per token with the text; student validation 0.54 at step 200.
- wandb run `gbwmvuym`, offline log not yet synced.
- PGG transfer: `configs/eval/transfer/qwen3_4b/pgg/multi_round_sft_deon_seed1_n200.yaml`
  (base, steps 100 / 150 / 200), jobs 30027535-37 and 30029709, results pending.

An earlier guided-text 4B run was dropped (2026-12-13) after three smokes
(`../qwen3_4b/README.md`, section 5).

## Qwen3-8B, deontological principle

`qwen3_8b_sft_pd_deon_tft_200_seed1`, matched to `qwen3_8b_sdpo_pd_deon_tft_200_seed1`. Same
prompts as the 4B run (parquet check); 1 H100, thinking off.

```
ACCOUNT=def-zhijing TIME=10:00:00 bash studies/sdpo_teacher/sft/submit.sh qwen3_8b_sft_pd_deon_tft_200
```

Job 30021104, submitted 2026-12-22, queued.

## OLMo-3-7B-Instruct

`olmo3_7b_sft_pd_deon-open20_tft_200_seed1`, matched to the deon-open20 SDPO run, which timed out
at step 140; the SFT run stops there too. About 20% of prompts are openings.

```
ACCOUNT=def-zhijing TIME=08:00:00 GEN_STEPS=140 bash studies/sdpo_teacher/sft/submit.sh \
    olmo3_7b_sft_pd_deon-open20_tft_200 trainer.total_training_steps=140
```

`sft_train.py` casts OLMo's rotary cos/sin to the activation dtype; without it gradient
checkpointing fails (float32 recompute against bfloat16). One-step smoke 30006765 passed
(loss 1.79, adapter saved). Job 30024882, submitted 2026-12-22, queued.
