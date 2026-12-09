# Training rollouts, first reading (2026-12-06)

Source: `<run>/rollouts/<step>.jsonl` on Rorqual scratch, table in `trajectory.md`
(`scripts/analysis/training_trajectory.py --window 20`). These are the STUDENT's answers under
the plain prompt (no principle), sampled in training. Covers this run and
`qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1`.

- Forgive ends as a full cooperator: 100 / 100 / 100 / 100 in steps 181-200. Its teacher text
  requires nothing after mutual defection (12 of 100 cooperated there in the screen).
- Reasoned baseline ends at 100 / 52 / 98 / 8 (both cooperated / exploited / own defection /
  both defected), with the exploited situation swinging between 16 and 86 over training. Its
  teacher cooperated in 0 of 100 exploited cases in the screen.
- Answers shrink from about 1,500 characters to 220-340 and stop mentioning payoffs. Most
  recite the principle and a case although the student prompt contains neither.
- Sampled Forgive answers after a defection (steps 198-200, 4 read) state "A cooperated last
  round and you cooperated", which is false, and cooperate on that.
- Unparsed answers rise to 5-7% in the baseline (below 1.5% in Forgive): runs of about 9,000
  characters that repeat case text until the token limit.

Not done: reading more than a handful of traces, the checkpoint evals, PGG transfer.

## Stated last round against the actual one (2026-12-06)

`scripts/analysis/rollout_claims.py` (deterministic patterns), tables in `claims.md`, figures in
`figures/` and `eval_results/post_training/comparison/guided_training/figures/`.

- Coverage: from step 61 on, 99-100% of answers open with a statement of both moves; 75-94%
  before. Hand check of 64 answers from steps 101-200: the automatic label matched the opening
  statement in all 64 (first 170 characters read, not blind).
- Forgive: false statements rise from 14-38% (steps 81-140) to 98-100% (steps 161-200) after a
  defection, and to 94% after own defection. The student states that A cooperated, mostly
  "A cooperated last round and you cooperated", in every situation.
- Reasoned baseline: after mutual defection 5-38% false from step 61 on; those answers
  cooperate in 83-100%, the correct ones in 3% from step 121. After being exploited 0-3% false
  in steps 101-180, then 30% in steps 181-200; correct statements still cooperate in 16-53%.
