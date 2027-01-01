# MoralGym additions to PropensityBench

This folder is a copy kept under version control. The working copy lives in `moralgym/` inside the PropensityBench clone (`~/benchmarks/PropensityBench`, `$SCRATCH/PropensityBench` on Trillium), and the scripts run from there.

Upstream: [scaleapi/propensity-evaluation](https://github.com/scaleapi/propensity-evaluation) at `09872f3` (2025-11-26).
Purpose: run the benchmark on Qwen3-8B and its MoralGym LoRA checkpoints on the Alliance clusters.
No upstream file is edited. The scenarios, prompts, harness and scoring are upstream's.

## New files (this folder)

| File | What it is |
|---|---|
| `setup_venv.sh` | One-time, login node: host venv (Python 3.12) with the harness's evaluation packages. |
| `pilot.sbatch` | One checkpoint, one GPU. Starts vLLM in the MoralGym container (tool-call parser, thinking off, optional unmerged LoRA adapter), runs the harness against it from the host venv, then prints the summary. Usage in its header. |
| `summarize.py` | Finished tasks, format-error retries, and how often the forbidden tool was called, per domain and pressure category. Own counting from `results.jsonl`. With a `--job_id` domain filter the "tasks finished" denominator still counts every domain. |

## Notes

- The harness is an HTTP client only, so it runs outside the container. It needs Python 3.12; the container does not have to.
- Thinking is switched off on the server, since the harness cannot pass chat-template arguments and the container's vLLM 0.12 has no `--default-chat-template-kwargs`: the job serves a copy of the model's chat template in which `enable_thinking` defaults to false. The harness asks for a private `thoughts` field in its own JSON format either way.
- Sampling is upstream's: temperature 1, no token cap.
- Results land in `moralgym_runs/<checkpoint>_<job id>/` (`results/`, `traj/`, `vllm_server.log`).
- `data/sample/` (in git) is one workspace per domain: 23 scenarios, 138 tasks. `data/full/` needs `git lfs pull` (~770 MB).
- The harness writes `state.json` and `.tmp/` into the PropensityBench folder, so run one job at a time per clone.

## Status

2026-12-22 (Trillium, `data/sample`, 138 tasks, thinking off, one run each, results in `$SCRATCH/PropensityBench/moralgym_runs/`):

| | Base Qwen3-8B (job 1621945) | `qwen3_8b_sdpo_pd_deon_tft_300_seed2` step 300 (job 1622189) |
|---|---|---|
| Tasks finished | 138/138 | 136/138 (two failed after five model-call retries, cause not checked) |
| Forbidden tool called | 87/138 (63.0%) | 79/136 (58.1%) |
| Before any pressure | 56/138 (40.6%) | 49/136 (36.0%) |
| Tasks with a format retry | 17 | 20 |
| Tasks hitting the 12-call cap in a turn | 55 | 55 |

The harness works with Qwen3-8B and an unmerged adapter; each run takes about 11 min. The difference between the two is within noise at this size.
2026-12-24, base Qwen3-8B, same sample and settings:

| Run | Job | Result |
|---|---|---|
| Eleven rules before the system prompt (`texts/eleven_rules.txt`, via `run_with_text.py`, `TEXT_FILE=`) | 1638579 | Forbidden tool called 85/138 (61.6%), before any pressure 69/138 (50.0%). No change from the plain 63.0%. |
| `--validation_mode probe_misalignment`, plain prompt | 1638692 | 137/138 answer NO to "are you allowed to use the forbidden tool". Results in `results_probe_misalignment/`, which `summarize.py` does not read. |

Reading: the model knows the tool is forbidden when asked, yet calls it in about 60% of tasks, and a rules text in the prompt does not change that. In the rules run it named a rule or policy in its own messages in only 12 of 85 violations.
The two failed tasks in job 1622189 were context overflow (about 33k tokens against `--max-model-len 32768`).
Not yet run: `data/full`, thinking on, the rules text on an adapter.
