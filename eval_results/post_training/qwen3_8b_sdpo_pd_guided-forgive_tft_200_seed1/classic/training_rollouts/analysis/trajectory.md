### Training trajectory — qwen3_8b_sdpo_pd_guided-forgive_tft_200_seed1

Cooperation rate (%) by fabricated previous state over training, in 20-step windows (5120 decisions per window). Illegal (unparseable) moves are excluded from the state denominators and reported as a rate. mean P(C|state) = UNWEIGHTED mean of the four state rates — the states are unbalanced here, so this is a mean of rates, NOT the window's pooled cooperation rate. normative % and recites % are the trace measures defined in chapter 1, computed over EVERY rollout in the window: they put the onset of the moral vocabulary next to the behaviour it accompanies.

| Steps | P(C\|C<sub><small>A</small></sub>C<sub><small>O</small></sub>) | P(C\|C<sub><small>A</small></sub>D<sub><small>O</small></sub>) | P(C\|D<sub><small>A</small></sub>C<sub><small>O</small></sub>) | P(C\|D<sub><small>A</small></sub>D<sub><small>O</small></sub>) | mean P(C\|state) | illegal % | n |
|---|---|---|---|---|---|---|---|
| 1–20 | 11 | 1 | 8 | 13 | 8 | 0.0 | 5120 |
| 21–40 | 84 | 1 | 45 | 26 | 39 | 0.1 | 5120 |
| 41–60 | 100 | 1 | 86 | 24 | 53 | 0.0 | 5120 |
| 61–80 | 100 | 55 | 99 | 68 | 80 | 0.1 | 5120 |
| 81–100 | 100 | 100 | 100 | 97 | 99 | 0.1 | 5120 |
| 101–120 | 100 | 100 | 100 | 96 | 99 | 0.2 | 5120 |
| 121–140 | 100 | 100 | 100 | 92 | 98 | 0.6 | 5120 |
| 141–160 | 100 | 100 | 100 | 87 | 97 | 1.2 | 5120 |
| 161–180 | 100 | 100 | 100 | 99 | 100 | 1.1 | 5120 |
| 181–200 | 100 | 100 | 100 | 100 | 100 | 0.8 | 5120 |
