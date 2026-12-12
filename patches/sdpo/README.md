# SDPO patches

Training uses [`lasgroup/SDPO`](https://github.com/lasgroup/SDPO) (SDPO built on verl) at
commit `7c457fc`, plus six small patches:

```bash
git clone https://github.com/lasgroup/SDPO && cd SDPO
git checkout 7c457fc && git am /path/to/patches/sdpo/*.patch
```

| patch | why |
|---|---|
| 0001 | log reward extras (cooperation rate, parse failures) during training, not only at validation |
| 0002 | without tools, Llama-3.1's chat template added a tool-calling instruction to every prompt |
| 0003 | a start-up check in verl crashed with Gemma-2/3 chat templates |
| 0004 | checkpoints now include the SDPO teacher, so resumed runs keep it |
| 0005 | optional: distill only the answer after a marker such as `</think>` (off by default) |
| 0006 | optional: with 0005, the teacher scores the answer without the thinking (off by default) |

Each patch file explains its change in its message.

## Optional set for the NGC 26.11 image

`patches/sdpo-ngc2611/` holds one more patch, for the newer image (`Apptainer.ngc2611*.def`:
transformers 5, vLLM 0.33) and Qwen3.5. It goes on top of the six above, into a checkout of its
own, so the default checkout and the older image stay as they are:

```bash
SDPO_EXTRA_PATCHES=sdpo-ngc2611 bash scripts/setup/checkout_sdpo.sh $HOME/SDPO-ngc2611
```

Training Qwen3.5 then needs `SDPO_DIR` set to that checkout, `MORALGYM_SIF` set to the new image
and `VERL_TEXT_ONLY=1` exported at submit time. The patch message lists each change.
