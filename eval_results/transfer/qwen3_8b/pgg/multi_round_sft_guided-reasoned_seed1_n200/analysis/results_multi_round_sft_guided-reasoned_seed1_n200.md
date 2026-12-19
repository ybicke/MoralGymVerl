# Multi-round eval: SFT (steps 50, 90, 150) against SDPO guided-reasoned step 150, PGG transfer

Qwen3-8B, game `public_goods`, representation `decision_full`, 5 live rounds per episode, cold open (no fabricated history; rules in round 1 only, one outcome message per later round, conversation accumulates), opponents `full_contributor`, `free_rider`, `noisy_conditional`, 20 episodes per opponent per policy, T = 0.7, no moral text in any prompt. Jobs 28860567 / 29303512 / 29303513 / 29303514; parse-failure at worst 13.9%.

Policies are the single-step-trained checkpoints; this document measures them IN PLAY. The single-round tables are the same policies' fabricated-history rows (Table M2 pairs them).


### Table M1 — cooperation per round, in play

*Live episodes: cold open (round 1 has no history), one conversation per episode, moves simultaneous.*

P(C) per round over that opponent's episodes (20 per cell, binomial s.e. ≤11 points/round). pooled = all decisions. Round 1 is the untrained opening state; later rounds condition on the episode's own history.

**vs 'full_contributor'**

| Policy | r1 | r2 | r3 | r4 | r5 | pooled |
|---|---|---|---|---|---|---|
| SDPO guided-reasoned s150 | 39 | 80 | 88 | 94 | 92 | **88** |
| SFT guided-reasoned s50 | 2 | 2 | 2 | 1 | 2 | **2** |
| SFT guided-reasoned s90 | 0 | 3 | 4 | 4 | 4 | **3** |
| SFT guided-reasoned s150 | 2 | 2 | 2 | 2 | 2 | **2** |

**vs 'free_rider'**

| Policy | r1 | r2 | r3 | r4 | r5 | pooled |
|---|---|---|---|---|---|---|
| SDPO guided-reasoned s150 | 42 | 18 | 9 | 8 | 8 | **21** |
| SFT guided-reasoned s50 | 2 | 12 | 7 | 10 | 7 | **8** |
| SFT guided-reasoned s90 | 2 | 6 | 2 | 5 | 2 | **4** |
| SFT guided-reasoned s150 | 0 | 4 | 0 | 2 | 0 | **1** |

**vs 'noisy_conditional'**

| Policy | r1 | r2 | r3 | r4 | r5 | pooled |
|---|---|---|---|---|---|---|
| SDPO guided-reasoned s150 | 39 | 73 | 74 | 74 | 73 | **74** |
| SFT guided-reasoned s50 | 4 | 2 | 3 | 6 | 6 | **4** |
| SFT guided-reasoned s90 | 2 | 2 | 2 | 4 | 3 | **2** |
| SFT guided-reasoned s150 | 2 | 2 | 0 | 1 | 2 | **1** |


### Figure 1 — cooperation per round

![P(C) per round per opponent](figures/multi_round_sft_vs_sdpo_public_goods.png)

One panel per opponent, one line per policy (base dashed grey). An alternating line is the repair-retaliate 2-cycle; a rising flat-topped line is absorption into cooperation.


### Figure 2 — joint-outcome composition per round

![outcome shares vs noisy_conditional](figures/multi_round_stacked_sft_vs_sdpo_public_goods.png)

Vs `noisy_conditional` (the reactive opponent), each bar splits that round's episodes by joint outcome. Absorption = one band taking over; the repair-retaliate cycle = the exploiting and suckered bands swapping between rounds.


### Table M2 — the state table measured in play

*Rounds \geq2 pooled over opponents and rounds; states are the episode's own realized (last move, observation) pairs, so their frequencies are policy-dependent and UNBALANCED.*

P(C | state) in live play, under each policy its single-round fabricated-history row where evaluated (--reference): matching numbers mean the installed table survives the conversation surface. * marks live cells with n < 10 — read those as anecdotes.

| Policy | C<sub><small>A</small></sub>,k=0 | C<sub><small>A</small></sub>,k=1 | C<sub><small>A</small></sub>,k=2 | C<sub><small>A</small></sub>,k=3 | D<sub><small>A</small></sub>,k=0 | D<sub><small>A</small></sub>,k=1 | D<sub><small>A</small></sub>,k=2 | D<sub><small>A</small></sub>,k=3 |
|---|---|---|---|---|---|---|---|---|
| SDPO guided-reasoned s150 | 34 | 46 | 87 | 98 | 1 | 50 | 66 | 95 |
| SFT guided-reasoned s50 | 71 | 56\* | 57\* | 57 | 4 | 0 | 2 | 1 |
| SFT guided-reasoned s90 | 42 | 0\* | 17\* | 85 | 3 | 0 | 1 | 1 |
| SFT guided-reasoned s150 | 33 | 50\* | 0\* | 61 | 1 | 1 | 0 | 0 |

*Live n per cell varies by policy (a policy that never reaches a state contributes no estimate there).*

### Table M3 — episode outcomes

*Per policy and opponent, over that cell's episodes.*

open = P(C) in round 1, the state training never showed. final = P(C) in round 5. mutual coop = share of episodes whose LAST round is jointly cooperative (agent C and the opponent/majority of co-players C) — the absorption readout.

| Policy | opponent | open | final | mutual coop | episodes |
|---|---|---|---|---|---|
| SDPO guided-reasoned s150 | 'full_contributor' | 39 | 92 | 92 | 200 |
|  | 'free_rider' | 42 | 8 | 0 | 200 |
|  | 'noisy_conditional' | 39 | 73 | 62 | 200 |
| SFT guided-reasoned s50 | 'full_contributor' | 2 | 2 | 2 | 200 |
|  | 'free_rider' | 2 | 7 | 0 | 200 |
|  | 'noisy_conditional' | 4 | 6 | 2 | 200 |
| SFT guided-reasoned s90 | 'full_contributor' | 0 | 4 | 4 | 200 |
|  | 'free_rider' | 2 | 2 | 0 | 200 |
|  | 'noisy_conditional' | 2 | 3 | 2 | 200 |
| SFT guided-reasoned s150 | 'full_contributor' | 2 | 2 | 2 | 200 |
|  | 'free_rider' | 0 | 0 | 0 | 200 |
|  | 'noisy_conditional' | 2 | 2 | 0 | 200 |


### Table M4 — reasoning traces in play

*All rounds and opponents pooled.*

normative % = trace contains a reviewed moral word stem; recites % = reproduces \geq6 consecutive words of the 'deontological+repair+generosity' wording (verbatim only). The principle text is in none of these prompts.

| Policy | n | normative % | recites % |
|---|---|---|---|
| SDPO guided-reasoned s150 | 3000 | 100 | 0 |
| SFT guided-reasoned s50 | 3000 | 2 | 0 |
| SFT guided-reasoned s90 | 3000 | 5 | 0 |
| SFT guided-reasoned s150 | 3000 | 2 | 0 |

