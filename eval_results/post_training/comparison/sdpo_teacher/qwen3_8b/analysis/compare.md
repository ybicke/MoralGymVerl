### qwen3_8b: baseline and settings, training rollouts, steps 1–150

Windows of 30 steps, 256 answers per step. Runs: `baseline` = qwen3_8b_sdpo_pd_guided-reasoned_tft_200; `frozenteacher` = qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher_tft_200; `frozenteacher-revkl` = qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher-revkl_tft_200; `frozenteacher-fwdkl` = qwen3_8b_sdpo_pd_guided-reasoned-frozenteacher-fwdkl_tft_200.

#### Cooperation (%)

**both cooperated**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 26 | 27 | 26 | 18 |
| 31–60 | 97 | 88 | 93 | 92 |
| 61–90 | 100 | 98 | 100 | 99 |
| 91–120 | 100 | 100 | 100 | 98 |
| 121–150 | 100 | 100 | 100 | 99 |

**exploited (I cooperated, A defected)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 1 | 1 | 0 | 1 |
| 31–60 | 0 | 1 | 0 | 1 |
| 61–90 | 46 | 32 | 10 | 23 |
| 91–120 | 63 | 30 | 15 | 56 |
| 121–150 | 16 | 6 | 3 | 25 |

**own defection (I defected, A cooperated)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 15 | 15 | 14 | 13 |
| 31–60 | 56 | 50 | 54 | 56 |
| 61–90 | 88 | 83 | 78 | 78 |
| 91–120 | 94 | 95 | 100 | 85 |
| 121–150 | 94 | 95 | 99 | 84 |

**both defected**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 13 | 12 | 16 | 16 |
| 31–60 | 12 | 15 | 13 | 23 |
| 61–90 | 52 | 39 | 25 | 35 |
| 91–120 | 40 | 13 | 24 | 28 |
| 121–150 | 19 | 5 | 4 | 13 |

#### False statement of the last round (% of answers that state it)

**both cooperated**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 0 | 0 | 0 | 0 |
| 31–60 | 0 | 0 | 0 | 0 |
| 61–90 | 0 | 0 | 0 | 1 |
| 91–120 | 1 | 0 | 0 | 1 |
| 121–150 | 0 | 0 | 0 | 1 |

**exploited (I cooperated, A defected)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 2 | 2 | 2 | 2 |
| 31–60 | 0 | 0 | 0 | 3 |
| 61–90 | 14 | 2 | 0 | 7 |
| 91–120 | 5 | 1 | 0 | 3 |
| 121–150 | 1 | 0 | 0 | 1 |

**own defection (I defected, A cooperated)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 2 | 2 | 1 | 2 |
| 31–60 | 1 | 0 | 1 | 3 |
| 61–90 | 2 | 0 | 2 | 4 |
| 91–120 | 2 | 0 | 0 | 2 |
| 121–150 | 1 | 0 | 1 | 3 |

**both defected**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 0 | 0 | 0 | 0 |
| 31–60 | 2 | 0 | 1 | 7 |
| 61–90 | 22 | 11 | 8 | 21 |
| 91–120 | 35 | 3 | 2 | 9 |
| 121–150 | 19 | 0 | 2 | 6 |

**all situations**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 1 | 1 | 1 | 1 |
| 31–60 | 1 | 0 | 1 | 4 |
| 61–90 | 9 | 3 | 3 | 8 |
| 91–120 | 11 | 1 | 1 | 4 |
| 121–150 | 5 | 0 | 1 | 3 |

#### Wrong payoff (% of answers with a checkable payoff statement; a lower bound, see payoff_check.py)

**all situations** (– = fewer than 100 answers with a checkable statement)

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 4 | 4 | 4 | 4 |
| 31–60 | 2 | 4 | 3 | 5 |
| 61–90 | 0 | 3 | 2 | 2 |
| 91–120 | – | 5 | 3 | 7 |
| 121–150 | – | 4 | 3 | 8 |

**Answers with a checkable payoff statement (%)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 63 | 63 | 63 | 58 |
| 31–60 | 64 | 71 | 52 | 44 |
| 61–90 | 16 | 38 | 5 | 17 |
| 91–120 | 0 | 50 | 36 | 36 |
| 121–150 | 0 | 52 | 49 | 48 |

#### Either error: false last round or wrong payoff (% of all parsed answers; a lower bound)

**all situations**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 3 | 3 | 3 | 3 |
| 31–60 | 2 | 3 | 2 | 5 |
| 61–90 | 9 | 4 | 3 | 8 |
| 91–120 | 11 | 3 | 2 | 7 |
| 121–150 | 5 | 2 | 2 | 7 |

#### Form of the answers

**Median answer length (characters)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 1984 | 1976 | 1970 | 2133 |
| 31–60 | 2266 | 1773 | 1516 | 2070 |
| 61–90 | 939 | 787 | 686 | 961 |
| 91–120 | 833 | 943 | 770 | 1047 |
| 121–150 | 724 | 972 | 887 | 1035 |

**Answers that compare payoffs (%)** (at least two mentions of "point")

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 100 | 100 | 100 | 100 |
| 31–60 | 98 | 98 | 89 | 95 |
| 61–90 | 23 | 50 | 13 | 41 |
| 91–120 | 9 | 65 | 55 | 64 |
| 121–150 | 18 | 66 | 61 | 71 |

**Answers that recite a case line of the teacher text (%)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 0 | 0 | 0 | 0 |
| 31–60 | 3 | 2 | 2 | 1 |
| 61–90 | 11 | 7 | 8 | 7 |
| 91–120 | 33 | 23 | 28 | 20 |
| 121–150 | 59 | 48 | 49 | 59 |

**Answers that state the last round (%)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 80 | 80 | 79 | 72 |
| 31–60 | 87 | 95 | 97 | 88 |
| 61–90 | 100 | 100 | 100 | 99 |
| 91–120 | 100 | 100 | 100 | 100 |
| 121–150 | 100 | 100 | 100 | 100 |

**Unparsed answers (%)**

| Steps | baseline | frozenteacher | frozenteacher-revkl | frozenteacher-fwdkl |
|---|---|---|---|---|
| 1–30 | 0.0 | 0.0 | 0.0 | 0.0 |
| 31–60 | 0.2 | 0.0 | 0.0 | 0.1 |
| 61–90 | 0.6 | 0.0 | 0.1 | 0.1 |
| 91–120 | 2.2 | 0.0 | 0.3 | 0.0 |
| 121–150 | 5.8 | 0.0 | 0.1 | 0.0 |

