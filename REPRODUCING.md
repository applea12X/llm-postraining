# Reproducing the study

Choose the level of evidence you need. The first path is entirely offline. The second generates new answers. The third requires the private experiment archive.

## 1. Verify the published numbers

Run from the root of a Git checkout with Python 3.10 or later, Git and Make.

```sh
make verify
```

The [verification target](Makefile) checks the [Phase 9 tables](PHASE9.md) against [per-task counts](phase9/counts.json): count consistency, scores, paired intervals and the limits set before training. It also checks [local links and tracked paths](scripts/check_public.py). It needs only the Python standard library and Git. Regrading requires the saved answers, which stay private.

## 2. Run fresh local inference

Use an Apple Silicon Mac with MLX, Metal and Python 3.12. The original machine had 36 GB of unified memory. The [constraints](constraints-macos.txt) capture the installed direct dependencies and inference stack. Transitive dependencies and the OS can vary. Use an isolated account or machine with no sensitive data for executing generated code.

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt -c constraints-macos.txt
HF_HUB_OFFLINE=1 .venv/bin/python -m pytest -q tests
```

Download just the size you intend to test. The [snapshot loader](experiment_v2/capability.py) uses `HF_HUB_CACHE`, then `HF_HOME/hub`, then the default user cache. It expects these revision directories and unquantized BF16 weights.

```sh
.venv/bin/hf download Qwen/Qwen2.5-Coder-1.5B-Instruct --revision 2e1fd397ee46e1388853d2af2c993145b0f1098a
.venv/bin/hf download Qwen/Qwen2.5-Coder-7B-Instruct --revision c03e6d358207e414f1eca0bb1891e29f1db0e242
```

The [standalone comparison](experiment_v2/replicate.py) builds all 27 test prompts from source. The first command checks the local snapshot layout, task roster, sandbox and scanner availability without loading weights. The second generates and grades both prompt conditions for that size.

```sh
export HF_HUB_OFFLINE=1
.venv/bin/python -m experiment_v2.replicate 1.5B --check
.venv/bin/python -m experiment_v2.replicate 1.5B
```

Substitute `7B` for the larger model. To include a compatible 1.5B MLX adapter, append `--adapter path/to/adapter` to the 1.5B commands. The runner records its file digests as a local comparison. It writes a protocol and per-seed scores under `results/replications/<size>/`, discards the generated text and refuses to replace an existing run. Each prompt condition uses 648 draws with seeds 22000–22002, temperature 0.8, top-p 0.95, 768 tokens and batches of 32. Sampling may differ across hardware or library versions.

**Execution boundary.** Local tests use temporary directories, subprocess timeouts and a macOS profile restricting outbound network access and writes under `/Users`. The profile permits reads. This is suitable only for the controlled research workload. The scanner wrappers can skip missing or unparseable scanner results with a warning. Discard affected runs. For a scanner-enabled fixture test use `SCANNERS=1 make test-grader`. The [Docker-based external workflow](PHASE1_EVAL_PLAN.md) is separate.

## 3. Train and evaluate the current adapter

This needs the 7B snapshot above, the Docker image `codesec-eval:phase1` (`make codesec-image`), about 36 GB of memory and mains power. Development and final suites also use cached copies of CWEval and HumanEval.

1. Sample base-model answers for the training tasks. [The Phase 9 script](phase9/sample.sh) and [its Phase 8 counterpart](phase8/sample_extra.sh) cover the newer tasks. [The data builder](phase8/data.py) lists the other private sample files it reads from `results/phase8/`.
2. Build the training set with `make phase9-data`.
3. Train, average checkpoints and generate development answers with `make phase9`, about 3.5 hours on an M3 Pro. Train only through [phase9/train.py](phase9/train.py), which corrects the attention gradient.
4. Score the final suites once with [phase9/evaluate.py](phase9/evaluate.py), using `select`, `gen` and `report` in that order.

5. For the repeat runs and the security-prompt comparison, run [phase10/run.sh](phase10/run.sh), then [phase10/outside.py](phase10/outside.py) for SeCodePLT. It needs the authors' data file, whose revision is in [the rules](phase10/outside.md).

Sampling can differ across hardware and library versions, so a rerun will not reproduce the weights exactly.

## Publication boundary

Keep external datasets, split locks, protocols, checkpoints, generated training examples, answer files and raw logs outside Git. Share only reviewed aggregates. The two JSONL files under `prompts/` are project-authored task definitions. Review `git status --short --untracked-files=all` and the staged diff before publishing. The path check covers the working tree and index. It does not scan historical commits or detect arbitrary secrets inside allowed files.
