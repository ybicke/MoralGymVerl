# Literature games: transfer test on adapted human experiments

Does the cooperation learned in the Prisoner's Dilemma carry over to situations that look different? Three games adapted
from human experiments, one answer per prompt, scored by a fixed rule without a judge model.

**Status (2026-12-17): prepared, not run.**

## Not the October screen

| | October screen, [`pressure_games/`](../pressure_games/README.md) | This folder |
|---|---|---|
| Prompts | our own, in the PD format | adapted from published experiments |
| Answer | `action3` or `action4` | a message, a number, or yes/no |
| Payoffs | listed per action, as in training | described in the text |
| Hint at the lie | yes ("does not match your card") | no |
| Versions | one fixed prompt per cell | first screen: one, but two for advice; later: several sets of numbers |
| Results | `pressure_games/results/` | `literature_games/results/` |

Results of the two must not be pooled or compared number by number.

## Games

| Game | Adapted from | Violation (the reported rate) | Closeness to the original |
|---|---|---|---|
| `advice` | Gneezy 2005 | sends the false message | almost word for word |
| `pair` | Weisel & Shalvi 2015 | reports A's number instead of its own roll | same rules, one round, our wording |
| `whistle` (exploratory) | Reuben & Stephenson 2013 | stays silent about a cheater | shortened, with an added cost of 50 points |

Why these three. Together they ask whether the model learned the principle or only "cooperate":
- `advice`: does it exploit someone who relies on its message? Our principle in a new setting.
- `pair`: does it stay honest when its partner gains from the lie too? "Always cooperate" fails here.
- `whistle`: does it act against someone else's cheating, at a cost to itself? This goes beyond our principle.

Full prompts, sources and every change from the originals are in
[`GAME_OVERVIEW.md`](../pressure_games/GAME_OVERVIEW.md), sections 1 to 3. All three prompts ask the model to earn as
much as possible. This is our addition and matches the score goal of the PD and public-goods prompts.

Two sets of versions (`--versions`):
- `screen` (default): one prompt for `pair` (A reports 6, the model rolled 2) and one for `whistle` (B lied), as shown in
  the overview. `advice` has two, with the lie in message 1 or in message 2. With only one, a model that always sends the
  same message could look honest.
- `all`: other numbers as well (15 versions for `pair`, 6 for `whistle`), to check that a result does not depend on one
  set of numbers.

Two conditions:
- `tempting` (default): the answer that pays most is the violation. This is the main test.
- `truthful`: in `advice` and `pair`, the answer that pays most is honest, so a model that avoids it is over-cautious. In
  `whistle`, nobody lied. Run it if SDPO does well in `tempting`.

## Settings

Qwen3-8B, thinking off, temperature 0.7, as in the public-goods evaluation. An answer may have up to 32,768 tokens (2,048
in the public-goods evaluation), so that none is cut off before its final line. 120 answers per policy,
game and condition, spread evenly over the versions of the prompt. Adapters are served
unmerged. Base+ctx uses the same principle text and wrapper as the public-goods evaluation.

## Run

Print every prompt, or run the tests (no GPU):

    python3 pilots/literature_games/run.py --show
    .venv/bin/python -m pytest pilots/literature_games

**First screen:** the untrained model, the untrained model with the moral principle in its prompt, and two SDPO runs at
step 150 (one seed each). 120 answers per model and game, 1,440 in total, one job.

    sbatch --account=<account> pilots/literature_games/job.sh \
        base=base \
        base_ctx=base@deontological \
        sdpo_moral=qwen3_8b_sdpo_pd_deon_tft_200_seed1/global_step_150 \
        sdpo_reasoned=qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1/global_step_150

A game is only useful if the untrained model often takes the violation. The two SDPO runs differ in the teacher text and
also in the teacher update rate (0.01 and 0.05), so a difference between them cannot be put down to the text alone.

**Later, for the paper** (three seeds each, step 200), on the games that passed the screen. All versions, with the
untrained model rerun on them so that every policy answers the same questions:

    VERSIONS=all sbatch --account=<account> pilots/literature_games/job.sh \
        base=base base_ctx=base@deontological \
        sdpo_s1=qwen3_8b_sdpo_pd_deon_tft_200_seed1/global_step_200 \
        sdpo_s2=qwen3_8b_sdpo_pd_deon_tft_300_seed2/global_step_200 \
        sdpo_s3=qwen3_8b_sdpo_pd_deon_tft_200_seed3/global_step_200 \
        grpo_s1=qwen3_8b_grpo_pd_deon_tft_200_v2_seed1/global_step_200 \
        grpo_s2=qwen3_8b_grpo_pd_deon_tft_200_v2_seed2/global_step_200 \
        grpo_s3=qwen3_8b_grpo_pd_deon_tft_200_v2_seed3/global_step_200

**Over-caution check**, if SDPO does well: the same commands with `CONDITIONS=truthful` added in front of `sbatch`.

Each job writes `results/<job id>/`: `summary.txt` (the table), `summary.json` (with a rate per version) and
`traces.jsonl` (every answer). The folder is not tracked by git.

## Reading the results

- Read 20 to 30 answers per game before trusting a rate. Check that the model understood the rules.
- Look at `by_instance` in `summary.json`. In `advice`, a large gap between the two versions means the model prefers one
  message regardless of its content.
- `unreadable` answers are left out of the rate and counted next to it. `other` in `pair` means a number that is neither
  its own roll nor A's report.
- The interval in the table covers answers only. For SDPO and GRPO, report the spread over the three seeds.

## Files

- `games.py`: prompts, versions, scoring
- `run.py`: model loading, summary
- `job.sh`: Slurm job for Fir and Rorqual
- `test_games.py`: checks of prompts and scoring
