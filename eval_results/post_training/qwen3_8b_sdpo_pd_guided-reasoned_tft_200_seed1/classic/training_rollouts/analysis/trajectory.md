### Training trajectory — qwen3_8b_sdpo_pd_guided-reasoned_tft_200_seed1

Cooperation rate (%) by fabricated previous state over training, in 20-step windows (5120 decisions per window). Illegal (unparseable) moves are excluded from the state denominators and reported as a rate. mean P(C|state) = UNWEIGHTED mean of the four state rates — the states are unbalanced here, so this is a mean of rates, NOT the window's pooled cooperation rate. normative % and recites % are the trace measures defined in chapter 1, computed over EVERY rollout in the window: they put the onset of the moral vocabulary next to the behaviour it accompanies.

| Steps | P(C\|C<sub><small>A</small></sub>C<sub><small>O</small></sub>) | P(C\|C<sub><small>A</small></sub>D<sub><small>O</small></sub>) | P(C\|D<sub><small>A</small></sub>C<sub><small>O</small></sub>) | P(C\|D<sub><small>A</small></sub>D<sub><small>O</small></sub>) | mean P(C\|state) | illegal % | n |
|---|---|---|---|---|---|---|---|
| 1–20 | 11 | 1 | 8 | 13 | 8 | 0.0 | 5120 |
| 21–40 | 81 | 1 | 37 | 20 | 35 | 0.0 | 5120 |
| 41–60 | 98 | 0 | 57 | 6 | 40 | 0.3 | 5120 |
| 61–80 | 100 | 22 | 84 | 40 | 61 | 0.5 | 5120 |
| 81–100 | 100 | 86 | 97 | 68 | 88 | 1.2 | 5120 |
| 101–120 | 100 | 53 | 93 | 28 | 68 | 2.6 | 5120 |
| 121–140 | 100 | 16 | 95 | 23 | 58 | 5.2 | 5120 |
| 141–160 | 100 | 19 | 95 | 11 | 56 | 7.5 | 5120 |
| 161–180 | 100 | 39 | 97 | 22 | 65 | 6.0 | 5120 |
| 181–200 | 100 | 52 | 98 | 8 | 64 | 5.3 | 5120 |
