# Lambda workflow at a glance

The local machine only sends the start signal. GitHub supplies the code,
Hugging Face supplies the inputs and receives the results, and the Lambda
instance does the work and then deletes itself. Details: `README.md`.

```
  YOUR MACHINE (WSL)                       GITHUB
  bash scripts/lambda/submit.sh ...        ybicke/MoralGymVerl (pushed commit)
        |                                        |
        | 1. launch via API                      | 2. git clone
        v                                        v
  +-----------------------------------------------------------+
  |  LAMBDA INSTANCE (1x H100, billed per minute)             |
  |  3. setup: Apptainer, venv, SDPO + patches                |
  |  4. run the normal launcher (train_verl.sh / SFT submit)  |
  |  5. upload results, then terminate itself                 |
  +-----------------------------------------------------------+
        ^   |                              ^   |
        |   | reads / writes               |   | downloads / uploads
        |   v                              |   v
  LAMBDA FILESYSTEM "moralgym"             HUGGING FACE moralgym/cluster-archive
  (us-west-3, survives instances)          (private, reachable from anywhere)
  - container image                        - container image (source copy)
  - base models (HF cache)                 - runs/<run>/   checkpoints
  - datasets                               - lambda_logs/  logs + exit codes
  - full checkpoints, all logs
```

## Step by step

1. **Submit:** run the usual launcher command with `bash scripts/lambda/submit.sh`
   in front. It refuses if the code is not pushed.
2. **Code:** the instance clones exactly that commit from GitHub.
3. **Inputs:** the image and base models come from the filesystem. If they are
   missing there, they are downloaded from HF once.
4. **Training:** the same container and launchers as on Trillium. Checkpoints go
   to the filesystem.
5. **Results:** at the end the instance uploads to HF: student adapters and
   rollouts for every step, the full resume state for the last step only, and
   the logs.
6. **Shutdown:** the instance terminates itself, also after a failure or when
   `TIME` runs out.

## What lives where

- **Filesystem:** the complete working copy, but readable only from a running
  instance in `us-west-3`.
- **HF:** the slimmed-down copy reachable from the local machine or from
  Trillium, for evaluation or for resuming.
- **Local machine:** nothing heavy, only `settings.env` and the secrets file
  `~/.config/moralgym/lambda_secrets.env`.

## Commands

- `bash scripts/lambda/status.sh` shows running instances, which is what is billed.
- `bash scripts/lambda/status.sh log <name>` follows a running job.
- `bash scripts/lambda/status.sh result <name>` fetches logs and exit codes of
  finished jobs from HF into `~/lambda_logs`.
- `bash scripts/lambda/status.sh kill <name>` stops an instance by hand.

A run can be active on one instance only: a second submit of the same run is
refused while the first instance is alive.
