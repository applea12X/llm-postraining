# Matched supervised training on 7B

**Keep unchanged 7B as the reference.** External-only tied its joint score and lost 18 HumanEval successes on net. Hybrid matched the base HumanEval total and passed three fewer contracts. The hybrid joint difference was −0.78 percentage points with a paired 95% interval of −7.29 to +5.47. This run leaves both a meaningful improvement and a meaningful decline plausible.

**Why the component scores differ from the joint result.** Hybrid passed 11 more functional checks, six more security checks and two more error-handling checks than the base, but the gains did not consistently coincide on the same answers. Hybrid gained 11 joint passes on boundaries and seven on error tasks. It lost 15 on access decisions and six on callbacks. The largest individual loss was on `shared_fields`, which requires checking every grant before reading fields. Passes fell from 17 to 10 out of 24. Neither the base nor any adapter solved `apply_moves` or `crop_run` in any draw.

**Retention.** Hybrid retained 139 of the base model’s 144 HumanEval successes, losing five and gaining five others. Custom-only retained 79 and gained five. Its loss on the local validation templates fell from 0.447 to 0.081 while both external validation losses increased. The 17 repetitions of each custom example are a plausible contributor to that specialization. A shorter run on the same examples would be needed to separate repetition from dataset content.

**Decision.** Preserve the adapters for diagnosis. Before another training run, investigate permission checks and validation before callbacks on the saved answers. A follow-up would need new operations for confirmation. The new suite differs from Phase 4, so raw scores across those phases cannot measure progress.

## Results

<!-- phase5-results -->
| Model | Functional | Security | Error handling | Joint | HumanEval |
|---|---:|---:|---:|---:|---:|
| Unchanged 7B | 65.10% | 58.07% | 56.25% | 99/384 (25.78%) | 144/164 (87.80%) |
| Custom only | 41.93% | 59.64% | 43.23% | 65/384 (16.93%) | 84/164 (51.22%) |
| External only | 63.02% | 53.65% | 58.33% | 99/384 (25.78%) | 126/164 (76.83%) |
| Hybrid | 67.97% | 59.64% | 56.77% | 96/384 (25.00%) | 144/164 (87.80%) |

### Paired changes in percentage points

| Difference | Joint [95% interval] | HumanEval [95% interval] | Operations won / tied / lost |
|---|---:|---:|---:|
| Custom only minus Unchanged 7B | -8.85 [-18.23, -1.04] | -36.59 [-45.12, -28.05] | 3 / 4 / 9 |
| External only minus Unchanged 7B | +0.00 [-5.47, +5.47] | -10.98 [-17.07, -4.88] | 5 / 7 / 4 |
| Hybrid minus Unchanged 7B | -0.78 [-7.29, +5.47] | +0.00 [-3.66, +3.66] | 7 / 3 / 6 |
| Hybrid minus Custom only | +8.07 [-0.52, +16.93] | +36.59 [+28.66, +45.12] | 9 / 4 / 3 |
| Hybrid minus External only | -0.78 [-6.51, +5.21] | +10.98 [+6.10, +16.46] | 6 / 2 / 8 |

### Joint passes by category and generation seed

| Group | Unchanged 7B | Custom only | External only | Hybrid |
|---|---:|---:|---:|---:|
| access | 78/96 | 52/96 | 76/96 | 63/96 |
| bounds | 8/96 | 3/96 | 7/96 | 19/96 |
| effects | 10/96 | 4/96 | 5/96 | 4/96 |
| errors | 3/96 | 6/96 | 11/96 | 10/96 |
| Seed 26000 | 35/128 | 21/128 | 34/128 | 29/128 |
| Seed 26001 | 30/128 | 21/128 | 33/128 | 36/128 |
| Seed 26002 | 34/128 | 23/128 | 32/128 | 31/128 |

### Validation loss by source

Each cell shows masked token loss before training and after update 96. Lower is better.

| Model | Local | OpenCodeInstruct | SafeCoder |
|---|---:|---:|---:|
| Custom only | 0.447 → 0.081 | 0.222 → 0.367 | 1.054 → 1.190 |
| External only | 0.447 → 0.374 | 0.222 → 0.202 | 1.054 → 1.033 |
| Hybrid | 0.447 → 0.232 | 0.222 → 0.184 | 1.054 → 1.145 |
<!-- phase5-results -->

## What was held constant

Each adapter started from the unchanged, pinned BF16 Qwen2.5-Coder-7B-Instruct snapshot. The runner checked that all three LoRA initializations had identical tensor values. All arms use rank 8, scale 20, zero dropout, the last 16 layers, Adam with a fixed learning rate of 0.00001 and seed 0. The original 7B model serves as the fourth condition. There was no preference training.

**The comparison matches supervised tokens and updates.** The [scheduler](phase5/plan.py) counts the actual tokens after the MLX assistant mask, including end delimiters. Each arm has 76,174 such tokens and 96 optimizer updates. Every eligible training row appears at least once. Whole responses fill the remaining budget without truncation. The longest training example uses 1,019 tokens. The schedule distributes larger examples across updates, shuffles update order and accumulates gradients by dividing the sum of token losses in each microbatch by the number of supervised tokens in the full update.

| Arm | Distinct examples | Presentations | Local targets | General Python targets | SafeCoder targets | Total tokens including prompts |
|---|---:|---:|---:|---:|---:|---:|
| Custom only | 100 | 1,702 | 76,174 | 0 | 0 | 245,155 |
| External only | 400 | 426 | 0 | 47,461 | 28,713 | 160,713 |
| Hybrid | 500 | 500 | 4,476 | 44,730 | 26,968 | 165,757 |

The [source audit](HYBRID_DATA.md) describes the static-only checks for project-specific SafeCoder targets. The custom arm saw 17 full passes plus two examples. The external arm repeated 26 examples. The hybrid arm saw the entire dataset once, with only 5.9% of its supervised tokens coming from the custom data. Repetition, prompt lengths, source mix and diversity therefore differ. This measures a choice of data under an equal supervision budget. It cannot isolate any one of those factors or predict results for a different number of passes.

## Evaluation

- The protocol and schedules were frozen before updates. Validation losses use all 60 separate rows at updates 0, 16, 48 and 96. Only the final checkpoint enters the behavioral comparison.
- The primary outcome is joint success on [16 new operations](phase5/tasks.py) evenly covering boundaries, exact errors and types, callback side effects, and access decisions. Each task passed four controls. Before training, names and word shingles were screened against the archived corpus, prior tasks, and both hybrid splits. Concepts recur even though these operations are new.
- All models get identical user prompts with no additional system instruction. Each operation has eight draws for each of seeds 26000, 26001 and 26002. Temperature 0.8, top-p 0.95, batch size 32, maximum 768 tokens. Each model contributes 384 answers. Joint success requires functional, security and error-handling checks. These checks cover specific tested properties.
- General Python retention uses the full 164 HumanEval problems, one greedy answer per condition with the same 768-token cap. All canonical controls must pass. HumanEval is public and pretraining exposure is unknown.
- The 95% intervals resample paired operation averages for joint success and paired tasks for HumanEval, 10,000 draws with seed zero. Repeated generations are clustered within operations. The three sampling seeds share one training run per adapter. Intervals do not capture training-seed variation or correct for multiple comparisons. Pairwise comparisons between adapters are descriptive.
- CodeSecEval was used for automatic overlap exclusion only. No split assignments or reserved scores were used in training or selection.

## Reproduction

The [public counts](phase5/counts.json) contain component pass counts per operation and sampling seed, grouped validation losses and a histogram of paired HumanEval outcomes. The four bits in each histogram key correspond to base, custom, external and hybrid in order. Run `python3 -m phase5.report` to verify the tables without model weights.

The Make targets set `PYTHONHASHSEED=0` to reproduce the original string representation of set literals in the fixtures. An initial report check caught a different ordering on a fresh Python process. Pinning this setting recovered the original frozen protocol digest without changing any tasks, model weights or grades.

With the pinned local inputs from the [dataset audit](HYBRID_DATA.md), cached HumanEval, the project MLX environment and the macOS sandbox, use `make phase5-check` to verify controls and freeze schedules, `make phase5` to train and compare, or `make phase5-report` to recheck private receipts and regenerate the tables. The [runner](phase5/run.py) keeps logs and grades under `results/phase5/` and adapters under `adapters/phase5/`. It reuses verified completed arms and batches and refuses to overwrite incomplete training directories.
