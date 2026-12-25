# Reproducing the study

Choose the level of evidence you need. The first path is entirely offline. The second generates new answers. The third requires the private experiment archive.

## 1. Verify the published numbers

Run from the root of a Git checkout with Python 3.10 or later, Git and Make.

```sh
make verify
```

The [verification target](Makefile) runs the original results checks, the Phase 2, Phase 4, checkpoint, Phase 5, Phase 6, Phase 7, Phase 8 and Phase 9 report checks, and the publication checks. These require only the Python standard library and Git. Use `make charts` to regenerate the original marked tables and both SVG files. The [research handoff](HANDOFF.md) lists the private inputs needed for deeper analysis.

| Input | Unit of observation | What the check verifies |
|---|---|---|
| [Primary counts](reports/families.csv) | Condition × seed × operation family | 288 unique groups, denominators from the [task builders](experiment_v2/tasks.py), valid intersections, checkpoint consistency and matching step-zero counts |
| [Diagnostic counts](reports/sensitivity.csv) | Condition × family across seeds | 60 unique groups, matched denominators and joint counts after omitting `True` cases |
| [Generated tables and figures](scripts/results.py) | Condition | Equal-family means, pooled passes, selected steps, differences and exact agreement with the generated sections |
| [Phase 2](phase2/family_counts.csv) and [Phase 4](phase4/family_counts.csv) | Condition × seed × operation | Per-operation counts, paired comparisons and callback summaries |
| [Checkpoint study](checkpoint_study/counts.json) | Checkpoint × task group | Paired outcomes, edited requirements and transfer summaries |
| [Phase 5](phase5/counts.json) | Condition × seed × operation and paired HumanEval outcomes | Matched budgets, score tables, paired intervals and validation summaries |
| [Phase 7](phase7/counts.json) | Condition × seed × operation and paired HumanEval outcomes | Frozen source fingerprint, count consistency, score tables, paired intervals and the selection decision |
| [Phase 8](phase8/counts.json) | Condition × task counts and paired general-coding outcomes | Count consistency, score tables, paired intervals and the limits set before training |
| [Phase 9](phase9/counts.json) | Condition × task counts and paired general-coding outcomes | Count consistency, score tables, paired intervals, the limits set before training and the CWEval sensitivity check |
| [Publication checks](scripts/check_public.py) | Git-visible path | Local Markdown targets, reviewed report paths and tracked files matching ignore rules |

For the original 12-family suite, divide passes by draws for each family and seed. Average the 36 resulting fractions per condition. The same prompts and eight samples per prompt are used for each seed. For example, frozen SFT has 290 joint passes in 648 draws and a family mean of 42.13%. The three families with three prompts each have more weight in the pooled fraction. Differences use unrounded rates.

The check tests arithmetic and consistency. Regrading requires saved answers. The [capability report](reports/capability.md), [V2 report](reports/v2.md), [contract SFT report](reports/contracts.md) and [first preference report](reports/rl.md) are archived summaries. The offline path does not reconstruct their bootstrap intervals, individual traces or external scores.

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

## 3. Audit an archived run

The published CSVs were produced from the local V2 comparison and model-size runs. With the original adapter, manifests, validation history, saved test answers, receipts and sensitivity replay present, run the following in a working copy.

```sh
HF_HUB_OFFLINE=1 .venv/bin/python -m experiment_v2.export
make verify
```

The [exporter](experiment_v2/export.py) validates the original inputs, selected steps, answer hashes, settings and sample rosters. It writes only family counts and checks the diagnostic totals against the replay summary. It does not execute completions. The raw archive stays private.

The [published V2 source pins](configs/v2-sources.json) identify the contract SFT weights and archived GRPO samples. To use independently rebuilt inputs in a separate workspace, create `configs/v2-sources.local.json` with the same keys and the reviewed SHA-256 digests of `adapters/contracts/adapters.safetensors` and `results/rl/grpo.samples.jsonl`. Set `V2_SOURCES=configs/v2-sources.local.json` in the environment for the [V2 commands](EXPERIMENT_V2.md). Preserve the directory layout and matching training manifests. Changed digests require new preparation. The public exporter rejects alternate pins.

Historical training depends on the original data lineage. See [early runs](WRITEUP.md), [contract training](CONTRACT_SFT.md) and [V2 selection](EXPERIMENT_V2.md). External development runs additionally require the original image, private assignments and protocol. A fresh checkout cannot recreate the exact trained adapters from the aggregate tables.

## Publication boundary

Keep external datasets, split locks, protocols, checkpoints, generated training examples, answer files and raw logs outside Git. Share only reviewed aggregates. The two JSONL files under `prompts/` are project-authored task definitions. Review `git status --short --untracked-files=all` and the staged diff before publishing. The path check covers the working tree and index. It does not scan historical commits or detect arbitrary secrets inside allowed files.
