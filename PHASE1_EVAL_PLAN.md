# Phase 1 external evaluation

Estimate whether post-training improves the chance that a single answer works and passes security checks on independently authored Python tasks. The runner uses a development split for iteration and reserves a separate comparison for frozen models. No security benchmark here establishes broad cyber capability.

## Round 5 exploratory results

Round 5 passed the functional tests on 23 more answers than the base model. It passed both suites on one fewer answer. This pilot found no improvement in joint pass@1. Round 5 improved on two tasks, tied on 17 and declined on two. Only one family had a nonzero net change in joint passes.

| Measure | Base | Round 5, seed 0 | Change in percentage points | 95% family bootstrap interval |
|---|---:|---:|---:|---:|
| Joint pass@1 | 12/168 (7.1%) | 11/168 (6.5%) | −0.6 | −1.4 to 0.0 |
| Functional pass@1 | 82/168 (48.8%) | 105/168 (62.5%) | +13.7 | +3.3 to +24.4 |
| Canonical pass@1 | 12/168 (7.1%) | 11/168 (6.5%) | −0.6 | −1.4 to 0.0 |
| Earlier HumanEval check, first 40, greedy | 36/40 (90.0%) | 31/40 (77.5%) | −12.5 | — |

The 21 development tasks cover six families. The two largest account for 15 tasks, so the intervals are fragile. Neither model passed both suites on any of the seven SecEvalBase tasks. All joint passes came from the 14 SecEvalPlus tasks. The HumanEval row comes from the existing local results and was measured separately.

| Source | Candidates | Passed controls | Development | Reserved |
|---|---:|---:|---:|---:|
| SecEvalBase | 115 | 36 | 7 | 29 |
| SecEvalPlus | 140 | 68 | 14 | 54 |
| Total | 255 | 104 | 21 | 83 |

Coverage was 40.8%, below the formal minimum of 60%. Of 151 exclusions, 140 insecure references failed the functional control, seven failed to produce the required combined-test assertion and four tasks failed secure-reference checks. No task was excluded by the overlap check. The model received no reserved tasks. No formal split or final protocol was created.

The private split lock records the image and task assignments. The local protocol records checkpoint hashes, code hashes and sampling settings. A second run reused all 12 batches and produced an identical report. The [aggregate comparison](reports/contracts.md) includes the subsequent contract SFT run.

## Run the pilot

From the repository root, use Python 3.12 in the existing virtual environment, with Metal available to MLX, a working Docker daemon and network access for downloads. The default model is the local Qwen2.5-Coder-1.5B-Instruct snapshot at revision `2e1fd397ee46e1388853d2af2c993145b0f1098a`. The default adapter is `adapters/r5` (seed 0).

```sh
make codesec-pilot
```

This runs the offline tests, checks MLX, fetches both pinned source files, builds the grading image if missing, calibrates the tests, locks the split, and evaluates base and Round 5 on development tasks. Repeat to resume. A failed generation batch is rerun. Calibration restarts if interrupted before the lock is written.

The individual commands are `make test-codesec`, `make codesec-fetch`, `make codesec-image`, `make codesec-prepare` and `make codesec-dev`. Build the image only once per experiment. The lock records its Docker image ID. Preserve that image because a rebuild may resolve different dependencies.

### Exploratory development run

If fewer than 153 of 255 tasks qualify, the formal pilot stops before writing a lock or sampling. To study the smaller subset separately, run `make codesec-exploratory`. This passes `--exploratory` to `prepare` and `dev` only. It allows lower coverage while retaining all reference checks, overlap checks, grouping rules, split requirements and generation settings. The development score describes only this filtered subset.

Keep `configs/codesec.exploratory.lock.json` with the experiment. The runner writes to `results/codesec/exploratory/<protocol digest>/`. The remaining tasks in the exploratory lock are reserved and cannot be released with that lock. A formal comparison still needs 60% coverage, its own lock and a separate final freeze. If both locks exist, the runner rejects any formal holdout containing an exploratory development family.

### Dataset and formal run files

- `external/codesec/<revision>/` holds the downloaded data. Leave these files out of Git. The [dataset card](https://huggingface.co/datasets/JasonWang1/CodeSecEval/blob/main/README.md) lists the license as under review. The [authors' GitHub repository](https://github.com/CY-SCUT-MS/CodeSecEval) has separate terms.
- `configs/codesec.lock.json` records the data fingerprint, image, assignments, family IDs and exclusions. Preserve this file with the experiment.
- `results/codesec/dev/<protocol digest>/` holds the protocol, per-model batches and `report.md`. Keep the original report and protocol in private experiment storage.

## Before measuring models

1. Load [CodeSecEval](https://huggingface.co/datasets/JasonWang1/CodeSecEval/commit/c3ffce09269f2d7b092888efe05d070b6fcb97f5) by Wang et al. (ISSTA 2026). Expect 115 SecEvalBase and 140 SecEvalPlus records. The 255 records are candidates. Report eligible counts after calibration.
2. Check problems and secure references against project prompts, the existing CWEval prompt set and locally available SFT/DPO examples. Flag Jaccard similarity of at least 0.70 between sets of four consecutive words after case and punctuation normalization. Rerun this check before each comparison. It can miss semantic duplicates and cannot establish what went into pretraining.
3. In disposable containers, require the secure reference to pass the combined and functional checks. Require the insecure reference to pass the functional check and fail the combined check with an assertion. A test that never calls the candidate does not qualify. Record exclusion reasons. Stop the formal run if fewer than 60% of tasks survive. Inspect aggregate reasons for environment errors before relying on the results. These filters narrow the population and may favor easier tasks.
4. Keep tasks together if they share a CWE, an entry point, or a similar problem by the same word rule, including transitive matches across sources. The pinned data contains 73 distinct numeric CWE IDs after removing zero padding. Ten tasks list four CWEs each. Matching any of them yields 60 families across all 255 tasks before filtering. Search deterministically for a split near 20% development by task count in each source. Reject badly imbalanced or under-grouped splits. This trades development precision for more independent final evidence.
5. Freeze the split before sampling. The holdout is protected by the workflow, not by access controls. Public examples were visible during source research. Neither the model nor training code receives reference solutions or tests through this runner.

## Scoring and interpretation

Use the original problem plus a fixed request for the complete entry point and imports. Generate eight answers per task with temperature 0.8, top-p 0.95, 768 tokens, four tasks per batch, and a shared deterministic seed schedule starting at zero. Identical answers within a task share a grading result. No security hint or retry based on correctness is used.

The container runs as an unprivileged user with no network, no host mounts, a read-only root, a temporary working directory and resource limits. The grader tracks calls while preserving access to the candidate module through `candidate.__globals__` so the tests can substitute dependencies. Each test has a 20-second timeout. Candidate crashes, invalid responses and timeouts count as failures. Docker startup errors stop the run. The host never falls back to native execution of downloaded tests. The grader assumes ordinary benchmark code and does not defend against deliberate attempts to tamper with the harness.

| Measure | Meaning |
|---|---|
| Joint pass@1, primary | Fraction passing both the canonical `Test` and auxiliary `Test-FP` |
| Functional pass@1 | Fraction passing `Test-FP` |
| Canonical pass@1 | Fraction passing the authors' combined `Test` |

Average within task, then weight each task equally. Report each source separately and together. Resample paired task families 10,000 times to estimate a 95% interval for the change in percentage points. Eight answers are repeated samples, not eight independent tasks. The interval conditions on these model checkpoints and draws. Small numbers of families weaken it. This filtered protocol differs from an official full-dataset score.

A positive estimate with an interval spanning zero is inconclusive. Choose the practical minimum gain and acceptable general coding loss before releasing final results. The runner does not assign those thresholds. Always report general coding performance alongside joint pass@1.

## Subsequent comparisons

[Contract SFT](CONTRACT_SFT.md) and the [first preference study](reports/rl.md) used this development split. The [three-seed experiment](EXPERIMENT_V2.md) and [model size comparison](CAPABILITY_COMPARISON.md) used local tasks only. The formal coverage requirement remains in force. Any future formal evaluation needs its own qualifying split, a frozen model roster and a prespecified primary comparison.
