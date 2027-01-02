# Running on Lambda Cloud

Lambda rents plain Ubuntu GPU machines by the minute, with no scheduler. These
scripts make one instance behave like one Slurm job: submitted from the local
machine, it checks out the pushed commit, runs an unchanged launcher of this
repo, and terminates itself when the job ends.

Diagram and short overview: `WORKFLOW.md`.

```bash
# resolve only, locally, free
SEED=1 TIME=20:00:00 DRY_RUN=1 bash scripts/lambda/submit.sh scripts/slurm/alliance/train_verl.sh gemma3_12b_grpo_pd_deon-open20_tft_200_v4
# the same without DRY_RUN launches an instance (billed until it terminates)
SEED=2 bash scripts/lambda/submit.sh studies/sdpo_teacher/sft/submit.sh qwen3_8b_sft_pd_deon_tft_200

bash scripts/lambda/status.sh              # running instances = what is billed
bash scripts/lambda/status.sh log <name>   # follow setup, then the job log
bash scripts/lambda/status.sh kill <name>
```

The launcher's variables (`SEED`, `GPUS`, `TIME`, ...) and trailing Hydra
overrides work as on the clusters. `TIME` is enforced as the walltime.

## How it works

- `submit.sh` (local) refuses unpushed or uncommitted code, launches the
  instance through the API with the filesystem attached, copies settings and
  secrets to it and starts `node_run.sh`.
- `node_run.sh` (instance) runs `node_setup.sh`, then the command with
  `MORALGYM_CLUSTER=lambda`, waits for the job, optionally uploads the run
  folder to HF, and terminates the instance (also after a failure;
  `LAMBDA_KEEP=1` keeps it for debugging).
- `bin/sbatch`, `bin/srun` stand in for Slurm: the batch script runs in the
  background on the instance. That is why `train_verl.sh`, `train_job.sh` and
  the SFT scripts are used unchanged. Not covered: `JUDGE=1` (two-component
  jobs) and packed eval sweeps (use `--no-pack`).
- `scripts/slurm/alliance/lambda.env`, `configs/training/cluster/lambda.yaml`:
  the cluster settings, as for Fir, Rorqual and Trillium.
- The filesystem (`/lambda/nfs/<name>`) is `$SCRATCH`: container image, HF
  cache, datasets, checkpoints and logs (`logs_verl/`) persist there. It is
  only reachable from an instance in its region. The instance disk (repo,
  venv, SDPO, staged weights) is lost at termination.

## Evaluation

Jobs submitted on one instance run one after another, so a sweep and the
key game can share an instance (one base model per instance). Results written
into the checkout (`eval_results/`, `pilots/hf_incident/results/`) are packed
into `results.tar.gz` next to the logs on HF; unpack it in the local repo root.

```bash
TIME=01:00:00 LAMBDA_FORWARD="MODEL N N_CHECK CONDITIONS" MODEL=Qwen/Qwen3-8B N=200 CONDITIONS=plain,check \
bash scripts/lambda/submit.sh -c 'python scripts/slurm/alliance/submit_sweep.py <spec> --no-pack \
    && sbatch --time=01:00:00 pilots/hf_incident/job.sh <label>=<run>/global_step_200 \
    && bash scripts/lambda/upload_run.sh <run>'
bash scripts/lambda/status.sh result <name>    # then: tar xzf ~/lambda_logs/lambda_logs/<tag>/results.tar.gz -C .
```

The base model must already be in the filesystem's HF cache (a training run
of that model puts it there).

## One-time setup

1. Lambda console: add the SSH public key, create an API key, create a
   filesystem in a region where the instance type has capacity
   (`status.sh types`). Put the names in `settings.env`.
2. `~/.config/moralgym/lambda_secrets.env` (mode 600, outside the repo):

   ```
   LAMBDA_API_KEY=...
   HF_TOKEN=...          # read access to the gated models and the image repo; write for uploads
   WANDB_API_KEY=...
   ```
3. The container image `moralgym-verl-fir.sif` must be in the HF dataset repo
   `LAMBDA_SIF_REPO`; the first instance copies it to the filesystem.

## Cost

An instance is billed from launch to termination, idle or not
(`gpu_1x_h100_pcie`: $3.79/h on 2027-01-01). Setup takes a few minutes, the
first run longer (image 5.8 GB, model weights). Check `status.sh` after a run:
it should list nothing. The filesystem is billed per GiB stored.

## Resuming a run from another cluster

Put the run folder (`latest_checkpointed_iteration.txt`, the last
`global_step_N/`) under `$SCRATCH/moralgym_verl_runs/<run>/` before the
launcher runs, e.g. from HF in the same command:

```bash
SEED=1 bash scripts/lambda/submit.sh -c 'hf download <repo> --include "runs/<run>/*" --local-dir $SCRATCH/restore \
    && mkdir -p $SCRATCH/moralgym_verl_runs && cp -r $SCRATCH/restore/runs/<run> $SCRATCH/moralgym_verl_runs/ \
    && bash scripts/slurm/alliance/train_verl.sh <config>'
```

The dataset is regenerated; the host venv is pinned to Trillium's package
versions so that it is the same one. Compare `md5sum train.parquet` with the
original before trusting a resume.
