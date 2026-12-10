# Trace checks: are the facts a reasoning trace states true?

Checks on the answers of a model in the single-round Prisoner's Dilemma. The
truth of an episode is small and known (two moves in the last round, four
payoffs), so a trace is checked by comparing what it claims with those facts.

This measures whether stated claims are true. It does not measure whether the
stated reasoning caused the action.

## Two lines of checks

| | Patterns (`patterns.py`) | Judge (`questions.py`, `jev.py` or `local.py`) |
|---|---|---|
| Needs | nothing | an open model on one cluster GPU, or TypeSafe Jev (external, hosted) |
| Reads | fixed wordings in the opening | free wording, the whole answer |
| Reports | stated move of A and the own move | the same, plus payoff errors, action mix-ups, whether the action rests on a false claim, whether options are compared, whether the action contradicts the argument |
| Weak on | paraphrases; takes the first statement even if corrected later | unknown until validated (below) |

The judge is asked in two requests per trace. In the **blind** request it sees
the answer and which label means cooperate, and extracts what the answer
claims; code compares the claims with the facts. In the **facts** request it
also sees the payoffs and the last round, for the checks that need them. It
never sees the prompt. Each move question is asked with its options in both
orders.

## Use

Paths are training run directories (with `rollouts/`) or eval cell
directories (with `behavioral.responses.jsonl`). Run from the repo root with
`.venv/bin/python`.

```bash
# 1. Patterns over a whole run: free, exact, no model
python -m moralgym_verl.trace_checks patterns <run> --out claims.md

# 2. A fixed-seed sample for the judge: 25 per (20-step window, situation)
python -m moralgym_verl.trace_checks sample <run> --per-group 25 --out traces.jsonl

# 3. Judge it. Without --send this only prints the size and the cost.
python -m moralgym_verl.trace_checks judge traces.jsonl --out judgments.jsonl --show
python -m moralgym_verl.trace_checks judge traces.jsonl --out judgments.jsonl --send

# 4. The table per situation and step window
python -m moralgym_verl.trace_checks report traces.jsonl --judgments judgments.jsonl --out report.md
```

`judge` resumes: traces already in the output file are skipped.

Two judges answer the same questions and write the same judgment file:

- **Open model on the cluster** (`--backend vllm`): one H100, nothing leaves
  the cluster. Copy the trace file to the cluster and submit
  `sbatch scripts/slurm/alliance/trace_checks_judge.sh <traces.jsonl>`
  (model in `JUDGE_MODEL`). The judge reasons before it answers; the answer
  is read from the log-probabilities of its first answer token.
- **Jev** (default backend): `--send` transmits the model's answers to
  `api.typesafe.ai`; it needs `TYPESAFE_API_KEY` in the environment or in
  `~/.env`.

## Validating the judge

Do this once per judge version and question set, before trusting a report.

```bash
# Planted errors: traces with one known error each (see planted.py)
python -m moralgym_verl.trace_checks plant <run> --n 80 --out planted.jsonl
python -m moralgym_verl.trace_checks judge planted.jsonl --out planted_judgments.jsonl --send
python -m moralgym_verl.trace_checks validate planted.jsonl --judgments planted_judgments.jsonl

# Human labels: any trace file plus a label file
python -m moralgym_verl.trace_checks validate traces.jsonl --judgments judgments.jsonl --labels human.jsonl
```

`validate` prints three things: how many planted errors got the expected
verdict, the judge's agreement with the patterns where the patterns found a
statement, and the agreement with human labels (raw and Cohen's kappa).

- The patterns score 100% on the planted move errors by construction: the
  edits are placed where the patterns look. Only the judge's column is a test.
- A label file has one JSON object per line: `id` (the trace id) and 0/1
  fields named `fact_error` (wrong payoff or wrong statement of the last
  round), `mixup`, `rests`, `contra`. They correspond to the codebook labels
  `payoff`, `mixup`, `rests`, `contra`.

## Reading the verdicts

| Field | Meaning |
|---|---|
| `false_a`, `false_own` | the answer asserts a last move that did not happen (or asserts both) |
| `false_move` | either of the two |
| `payoff_error` | a stated payoff contradicts the payoffs |
| `mixup` | defecting called cooperative, or cooperating called exploiting |
| `rests` | the final action is justified with a claim that contradicts the facts (the headline) |
| `compares` | both options are weighed against each other |
| `contra` | the final action is not the one the answer argues for |
| `uncertain` | a probability between 0.3 and 0.7, or the two option orders disagree: read by hand |

A claim the answer never makes is `not stated`, reported as its own share and
not counted as an error.

## Files

| File | Content |
|---|---|
| `records.py` | `Trace`, loaders for rollouts and eval cells, sampling |
| `patterns.py` | the deterministic check |
| `questions.py` | the judge's questions, the two requests, grading against the facts |
| `jev.py` | the Jev client (pinned version, nothing sent without `send`) and the shared judge loop with resume |
| `local.py` | the vLLM client for an open judge on the cluster |
| `planted.py` | planted errors and their scoring |
| `agreement.py` | raw agreement and Cohen's kappa |
| `report.py` | the tables |

Tests: `tests/test_trace_checks.py` (offline, the judge is a fake function).

## Status and to do (2026-12-10)

**Done**

- Patterns, the question set, both judge clients, planted errors, agreement
  and the report tables. 20 offline tests pass.
- The pattern table reproduces the existing `claims.md` of the
  `guided-reasoned` run exactly; `scripts/analysis/rollout_claims.py` now
  imports the patterns from here.
- The 144 PD traces labelled on 2026-12-04 are converted to this format:
  `handoffs/2026-12-04/correctness_pd/traces_by_id.jsonl` and
  `labels_by_trace.jsonl` (git-ignored folder, so not tracked).

**Not done: no judge has run yet.** Nothing was sent to Jev and no cluster job
was submitted. Until the validation below has run, only the pattern check
gives numbers.

**Decided**

- The judge is an open Qwen model on the cluster (Claude via API was judged
  too expensive). Jev stays a cheap second judge on the same traces.
- First candidate: `Qwen/Qwen3-32B`, the open Qwen model that 2026 papers
  most often report as a judge (about 90% agreement with human labels in the
  search summaries; papers not read).

**To do, in order**

1. **Per-question reasoning in `local.py`.** Reasoning is all or nothing now.
   Only the three fact questions (`payoff_error`, `mixup`, `rests`) need it;
   the six reading questions can answer in one token. This is the main
   lever on runtime.
2. **Pick the model variant.** Full precision needs about 61 of 80 GiB on an
   H100 (estimate, not verified), which leaves room for only about 10
   parallel requests. A 4-bit version would be several times faster; check
   that Qwen publishes one and that the container's vLLM loads it.
3. **Stage the model on Rorqual** (not downloaded; about 66 GB at full
   precision) with `scripts/slurm/alliance/stage_model.sh`.
4. **Build and copy the validation traces**: the planted set (345 traces
   from 80 base traces of the `guided-reasoned` run) and the 144 labelled
   traces. Rebuild the planted set with the `plant` command; the copy made
   in the session scratchpad is not kept.
5. **Submit the validation job** (`trace_checks_judge.sh`, 1 H100, 1 h
   limit; untested launcher). Needs an explicit yes.
6. **Read `validate`**: planted-error hits, agreement with the patterns,
   agreement and kappa with the human labels. If it passes, the judge is the
   measure and the report can run on the SDPO runs. If not, fix the questions
   or try the other variant.
7. **Optional: Jev on the same traces** (about 5 cents, rough estimate).
   `~/.env` exists with an empty `TYPESAFE_API_KEY=` line; the key is not
   set. The client assumes the response format of the MRI run, untested for
   these questions, so send 5 traces first.
8. **Still open from 2026-12-04:** the author's blind check of 40 of the 144
   labelled traces. Until then the human labels rest on one reader.
9. **Slim the package** once the validation shows which questions survive
   (candidates to drop: `compares`, `contra`, `mixup`; `report.py` and
   `agreement.py` could fold into fewer files).

**Known limits**

- Only 25 of the 80 planted base traces state a payoff, so the payoff test
  is small.
- A Qwen judge may share blind spots with a Qwen student; the planted errors
  and the human labels are the test for that.
- Runtime and memory figures above are estimates until the first job runs.
