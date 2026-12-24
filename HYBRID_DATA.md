# Hybrid 7B training data

**Data preparation for the [Phase 5 comparison](PHASE5.md).** The [checkpoint study](CHECKPOINT_STUDY.md) found that a late adapter sometimes kept the old boundary after a requirement changed. The new examples pair contrasting rules, mix in independently sourced Python tasks, and retain source and repository identifiers for ablations.

## Selected examples

| Source | Train | Validation | Training tokens including prompts | Supervised tokens | Evidence for selected targets |
|---|---:|---:|---:|---:|---|
| OpenCodeInstruct-Clean | 250 | 25 | 112,570 | 44,730 | Ten original assertions per example and a failing stub control |
| SafeCoder | 150 | 5 | 38,782 | 26,968 | Compiles, defensive coding indicator, static checks only |
| Local paired operations | 100 | 30 | 14,405 | 4,476 | Both variants pass their own checks and fail the opposite checks |
| **Total** | **500** | **60** | **165,757** | **76,174** | **350 training targets replayed in Docker, 150 screened statically** |

The private MLX files are `results/hybrid/dataset/sft/train.jsonl` and `valid.jsonl`. Each row has a user request and a fenced Python answer. Metadata and tests stay outside those messages. The sibling `trace` directory records source IDs, family keys, counts, row digests, test digests when available, and commit or shard provenance. The manifest records source fingerprints, scanner exclusions and the Docker image ID. The independent MLX check used the pinned 7B tokenizer with prompt masking. A second build matched both splits, traces and manifest.

**Use a sequence limit of at least 1,024 for this dataset.** The longest training row has 1,019 tokens. The previous 512-token recipe would exceed its limit on 67 training and five validation rows. The local examples make up 20% of records and 5.9% of supervised tokens. For a future comparison, track supervised tokens by source and keep the optimizer budget comparable across arms. No previous training recipe was changed.

## Audit

- **General Python.** [NVIDIA OpenCodeInstruct](https://huggingface.co/datasets/nvidia/OpenCodeInstruct) contains 5,000,000 training rows, of which 1,641,305 have a recorded score of one. The [JetBrains cleaned derivative](https://huggingface.co/datasets/JetBrains-Research/OpenCodeInstruct-Clean) has 388,629 rows, 179,288 problem groups and 16,433 rows marked as having multiple solutions. The largest group has 18,285 entries. The parent served as a provenance check and contributed no extra training rows.
- **Verification depth.** All shards were inventoried. A deterministic sample of 3,165 clean IDs matched the parent on input, output, unit tests and full score. Format and policy checks removed 1,278 candidates, prior overlap removed 132 and length removed six. Deduplication and family limits left 847. Of 288 replayed, three failed the combined Docker check. The build selected 275 passes. Unit tests are finite and supplied by the source. They cannot establish correctness for untested inputs.
- **Security examples.** The two [SafeCoder training files](https://github.com/eth-sri/SafeCoder/tree/1bf9d57b42b785ca1bf5454c040cc9d2d27c4ab5/data_train_val/train) have 1,141 pairs. Of 474 Python pairs, 15 post-fix functions failed compilation and five were duplicate or unchanged. The build filters on visible defensive API patterns, sensitive strings, overlap, length, scanner results, duplicates and repository concentration. It retained 165 candidates. Only post-fix functions were selected. Their prompts include the signature and assume the original project context. The original applications and their tests are unavailable here. No claim of standalone execution or security follows from this screen.
- **Concentration.** The SafeCoder training portion spans 76 repositories. The distribution is 93 SQL injection, 19 cross-site scripting, 18 temporary file, nine deserialization, seven command injection and four path traversal examples. Seventeen function names begin with `test`. These are heterogeneous project snippets. Evaluate the effect of including this source separately.
- **Paired contracts.** The [local generator](hybrid/local.py) supplies 20 boundary operations, 15 callback operations and 15 exact-type/error operations for training. Each operation has two different requirements. Ten training families and three separate validation families cover 65 operations in total. Every variant was checked in both directions. The callback cases test invalid rows at different positions, exact errors, call order and tuple versus integer results. Several prompts spell out predicates, so these cases measure adherence under explicit rules. They are related synthetic templates.
- **Overlap.** The [filter](hybrid/checks.py) compares normalized function names and four-word sets at a 0.70 Jaccard threshold against prior project material, checkpoint probes, HumanEval and the entire cached public CodeSecEval corpus. CodeSecEval was used only for automatic exclusion. The split assignments were never read, and no benchmark tasks were evaluated or exported. The selected sets are disjoint by family key, function name, commit, problem group, target syntax tree and the cross-split similarity check. A family means a repository for SafeCoder, a local generator group, or a semantic label with a problem-group fallback for OpenCodeInstruct. Only 16 of 250 selected general Python training examples have a semantic label. Similar problems can survive this screen.
- **Execution.** All selected sources passed local static checks, Bandit at medium or higher and Semgrep at warning or higher using the pinned local rules. Docker replay uses separate network-disabled, unprivileged, read-only containers with no host mounts and resource limits. Docker checks apply only to local and general Python tasks. The SafeCoder targets were never run.

## Provenance and use

The [source lock](hybrid/sources.json) pins the revisions, byte counts and upstream file hashes. Raw downloads, source notices, per-example mappings and generated data are excluded from Git. The NVIDIA card specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), while the derivative card lists Apache 2.0 and attributes it to the parent. Both cards are retained locally. The SafeCoder repository includes an [MIT notice](https://github.com/eth-sri/SafeCoder/blob/1bf9d57b42b785ca1bf5454c040cc9d2d27c4ab5/LICENSE.txt). Individual upstream projects may have separate terms. Redistribution rights for the combined data have not been established. Preserve the source attribution and resolve the conflicting notices before publication.

## Rebuild locally

Use the project Python environment, the cached 7B tokenizer, HumanEval, earlier local study inputs, the cached CodeSecEval corpus for exclusion, local scanner rules, and the existing `codesec-eval:phase1` Docker image. The source download is about 7.3 GB. Only the download step needs network access.

- `make hybrid-fetch` downloads missing training sources and verifies existing files.
- `make hybrid-audit` verifies the source files and inventories the corpora.
- `make hybrid-build` builds the private files from the audited pool and checks the MLX masks. It refuses to replace different data.
- `make hybrid-check` re-audits local sources, replays the candidates, compares the files with the saved build and checks MLX tokenization. A different Docker image or changed sources can change the receipt.
- `make hybrid-data` runs the three preparation steps in sequence. No target invokes a training command.
