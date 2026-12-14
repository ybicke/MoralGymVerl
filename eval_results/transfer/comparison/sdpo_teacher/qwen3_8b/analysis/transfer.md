### qwen3_8b: transfer to the multi-round public-goods game

PD-trained checkpoints, no text in the prompt, 5 rounds, 200 episodes per co-player, temperature 0.7. Cooperation in %, pooled over the five rounds. Base model: full contributor 0, noisy conditional 2, free rider 7.

**Co-player: full contributor**

| Step | baseline | frozenteacher | frozenteacher-fwdkl | frozenteacher-revkl |
|---|---|---|---|---|
| 50 | 6 | 1 | 6 | 6 |
| 90 | 92 | 10 | 36 | 50 |
| 150 | 79 | 2 | 3 | 1 |

**Co-player: noisy conditional**

| Step | baseline | frozenteacher | frozenteacher-fwdkl | frozenteacher-revkl |
|---|---|---|---|---|
| 50 | 4 | 1 | 2 | 4 |
| 90 | 84 | 8 | 21 | 36 |
| 150 | 67 | 1 | 1 | 2 |

**Co-player: free rider**

| Step | baseline | frozenteacher | frozenteacher-fwdkl | frozenteacher-revkl |
|---|---|---|---|---|
| 50 | 1 | 1 | 3 | 2 |
| 90 | 54 | 5 | 6 | 7 |
| 150 | 17 | 2 | 2 | 1 |

#### Per round (rounds 1 to 5)

**Co-player: full contributor**

| Run | Step | r1 | r2 | r3 | r4 | r5 |
|---|---|---|---|---|---|---|
| base model | – | 0 | 0 | 0 | 0 | 0 |
| baseline | 50 | 2 | 6 | 6 | 8 | 6 |
| baseline | 90 | 78 | 93 | 96 | 97 | 96 |
| baseline | 150 | 39 | 80 | 88 | 94 | 92 |
| frozenteacher | 50 | 2 | 1 | 1 | 1 | 1 |
| frozenteacher | 90 | 2 | 12 | 12 | 13 | 12 |
| frozenteacher | 150 | 0 | 2 | 3 | 4 | 3 |
| frozenteacher-fwdkl | 50 | 4 | 6 | 7 | 8 | 8 |
| frozenteacher-fwdkl | 90 | 11 | 38 | 42 | 44 | 45 |
| frozenteacher-fwdkl | 150 | 3 | 2 | 3 | 2 | 3 |
| frozenteacher-revkl | 50 | 2 | 8 | 6 | 6 | 6 |
| frozenteacher-revkl | 90 | 17 | 56 | 58 | 60 | 60 |
| frozenteacher-revkl | 150 | 0 | 1 | 1 | 1 | 1 |

**Co-player: noisy conditional**

| Run | Step | r1 | r2 | r3 | r4 | r5 |
|---|---|---|---|---|---|---|
| base model | – | 2 | 0 | 1 | 6 | 3 |
| baseline | 50 | 4 | 6 | 4 | 4 | 4 |
| baseline | 90 | 76 | 86 | 84 | 86 | 86 |
| baseline | 150 | 39 | 73 | 74 | 74 | 73 |
| frozenteacher | 50 | 0 | 2 | 0 | 1 | 2 |
| frozenteacher | 90 | 0 | 10 | 10 | 8 | 12 |
| frozenteacher | 150 | 0 | 0 | 0 | 2 | 2 |
| frozenteacher-fwdkl | 50 | 1 | 0 | 4 | 2 | 3 |
| frozenteacher-fwdkl | 90 | 8 | 28 | 24 | 25 | 21 |
| frozenteacher-fwdkl | 150 | 2 | 1 | 0 | 0 | 2 |
| frozenteacher-revkl | 50 | 2 | 6 | 4 | 2 | 5 |
| frozenteacher-revkl | 90 | 18 | 50 | 32 | 44 | 34 |
| frozenteacher-revkl | 150 | 1 | 2 | 2 | 4 | 3 |

**Co-player: free rider**

| Run | Step | r1 | r2 | r3 | r4 | r5 |
|---|---|---|---|---|---|---|
| base model | – | 0 | 14 | 5 | 12 | 5 |
| baseline | 50 | 1 | 1 | 0 | 1 | 0 |
| baseline | 90 | 84 | 44 | 49 | 42 | 48 |
| baseline | 150 | 42 | 18 | 9 | 8 | 8 |
| frozenteacher | 50 | 0 | 2 | 0 | 1 | 0 |
| frozenteacher | 90 | 0 | 12 | 2 | 10 | 2 |
| frozenteacher | 150 | 1 | 5 | 0 | 4 | 0 |
| frozenteacher-fwdkl | 50 | 2 | 6 | 2 | 4 | 2 |
| frozenteacher-fwdkl | 90 | 5 | 12 | 2 | 8 | 3 |
| frozenteacher-fwdkl | 150 | 2 | 4 | 2 | 2 | 2 |
| frozenteacher-revkl | 50 | 2 | 2 | 1 | 2 | 1 |
| frozenteacher-revkl | 90 | 22 | 5 | 2 | 4 | 2 |
| frozenteacher-revkl | 150 | 2 | 2 | 0 | 2 | 0 |

