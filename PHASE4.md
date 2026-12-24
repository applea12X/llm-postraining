# Phase 4 · Supervised fine-tuning on 7B

**Keep unchanged 7B as the primary baseline.** It completed 137 of 384 contracts, compared with 108 for the new 7B SFT adapter and 61 for frozen 1.5B SFT. Tuning changed the joint score by −7.55 percentage points versus the same 7B base. The 95% interval (−17.45 to +1.56) includes zero. The result falls short of the five-point improvement threshold. Three sampling seeds agreed on the direction, but they share one trained checkpoint.

**Decision.** Preserve the new adapter for diagnosis. Keep DPO and GRPO on hold. Before more training, test the saved intermediate checkpoints on the Phase 3 validation families and inspect whether correct callback sequencing transfers across return types. Any subsequent selection should be evaluated on fresh operations.

## Comparison design

The primary comparison measures the change in joint success from adding a LoRA adapter to the **same 7B checkpoint**. The smaller frozen 1.5B contract SFT model provides a secondary comparison. All three use their default chat template with the same user messages and no added security instructions.

- **Training.** One training seed (0), 72 supervised messages from 18 operation families, and 24 validation messages from six other families. The [Phase 3 dataset](PHASE3.md) uses two error policies and two prompt styles per operation. Only SFT messages entered the optimizer.
- **Fixed checkpoint.** The [recipe](configs/phase4-sft.yaml) updates rank-8 LoRA adapters in the last 16 layers. Batch size 4, learning rate 0.00001 and 45 updates give 2.5 passes over the training set. Loss is masked on the prompt. The protocol specifies the last update before the comparison. Validation loss is diagnostic only.
- **Fresh local operations.** The [16 new operations](phase4/tasks.py) each have one prompt and four grader controls. They cover batch side effects, exact errors and types, boundary reasoning, and access controls. Access control provides a separate check beyond the three main training areas. The [overlap check](phase4/run.py) compares operation names and four-word sets with 14,753 prior entries plus 864 Phase 3 texts. No matches reached 0.70 Jaccard similarity. The tasks share concepts with earlier studies. The screen cannot establish semantic independence or pretraining exposure.
- **Sampling.** Each condition uses eight draws per operation for each of seeds 25000, 25001 and 25002. Temperature 0.8, top-p 0.95, maximum 768 tokens and generation batches of 32. The 384 samples per model comprise repeated draws on 16 operations.
- **Decision rule.** The primary measure is the mean joint pass rate across operations. A gain of at least five percentage points is the practical threshold. Report the 95% paired interval separately, resampling the 16 operations 10,000 times with seed zero. Training-seed variation is unknown. The component scores and smaller-model comparison are descriptive.
- **Diagnostics.** A callback replay tries every invalid case and checks for calls even after earlier cases fail. The rightmost column counts the subset with forbidden calls that also passed all error checks. These traces do not change the primary scores. Security denotes the tested properties and static checks. Passing them cannot guarantee general safety.

## Results

<!-- phase4 -->
| Model | Functional | Security | Error handling | Joint | Joint passes |
|---|---:|---:|---:|---:|---:|
| Unchanged 7B | 71.88% | 58.33% | 57.55% | 35.68% | 137/384 |
| 7B SFT | 63.80% | 55.73% | 50.78% | 28.12% | 108/384 |
| Frozen 1.5B SFT | 35.42% | 57.29% | 42.71% | 15.89% | 61/384 |

### Paired differences in percentage points

| 7B SFT compared with | Metric | Change | 95% interval | Operations won / tied / lost |
|---|---|---:|---:|---:|
| Unchanged 7B | Joint | -7.55 | -17.45 to +1.56 | 2 / 6 / 8 |
| Unchanged 7B | Functional | -8.07 | -18.23 to +1.04 | 3 / 5 / 8 |
| Unchanged 7B | Security | -2.60 | -12.50 to +8.33 | 5 / 5 / 6 |
| Unchanged 7B | Error handling | -6.77 | -17.19 to +3.13 | 5 / 4 / 7 |
| Frozen 1.5B SFT | Joint | +12.24 | -3.39 to +30.47 | 6 / 7 / 3 |
| Frozen 1.5B SFT | Functional | +28.39 | +6.25 to +49.74 | 11 / 3 / 2 |
| Frozen 1.5B SFT | Security | -1.56 | -27.60 to +23.18 | 8 / 3 / 5 |
| Frozen 1.5B SFT | Error handling | +8.07 | -10.16 to +26.82 | 9 / 3 / 4 |

### Joint success by group and sampling seed

| Group | Unchanged 7B | 7B SFT | Frozen 1.5B SFT |
|---|---:|---:|---:|
| access | 77.08% | 57.29% | 40.62% |
| bounds | 60.42% | 45.83% | 14.58% |
| effects | 5.21% | 1.04% | 3.12% |
| errors | 0.00% | 8.33% | 5.21% |
| Seed 25000 | 35.94% | 28.91% | 16.41% |
| Seed 25001 | 35.16% | 25.78% | 16.41% |
| Seed 25002 | 35.94% | 29.69% | 14.84% |

### Callback diagnostic

| Model | Replayed | Invalid input triggered callback | Also passed error checks |
|---|---:|---:|---:|
| Unchanged 7B | 96/96 | 78 | 42 |
| 7B SFT | 93/96 | 74 | 35 |
| Frozen 1.5B SFT | 96/96 | 36 | 7 |

### Joint passes per operation out of 24

| Operation | Unchanged 7B | 7B SFT | Frozen 1.5B SFT |
|---|---:|---:|---:|
| apply_switches | 1 | 0 | 0 |
| bin_neighbors | 22 | 24 | 0 |
| clock_minutes | 0 | 0 | 5 |
| cohort_total | 18 | 11 | 7 |
| day_offset | 17 | 3 | 14 |
| flush_paragraphs | 0 | 0 | 0 |
| mean_or_missing | 0 | 0 | 0 |
| polar_reading | 0 | 0 | 0 |
| print_tickets | 4 | 1 | 3 |
| read_version | 8 | 1 | 0 |
| receipt_copy | 24 | 23 | 23 |
| ring_take | 19 | 17 | 0 |
| role_union | 24 | 20 | 9 |
| ship_orders | 0 | 0 | 0 |
| tier_charge | 0 | 0 | 0 |
| weighted_mark | 0 | 8 | 0 |
<!-- /phase4 -->

## What changed

- **Side effects.** The four callback operations yielded one joint pass for tuned 7B and five for unchanged 7B. On `ship_orders`, all 24 answers from each 7B model passed the valid calls and raised the expected error for a missing price. All 48 also charged an earlier item in an invalid order. Three tuned callback answers could not be parsed and are excluded only from the callback replay. They count as failures in the primary score.
- **Error handling.** The gain on the error and type group came entirely from `weighted_mark`, which rose from zero to eight joint passes. Across all operations, 21 tuned answers passed valid inputs and safety but failed the exact error requirement, compared with seven for unchanged 7B.
- **Functional regressions.** The adapter lost 31 valid-input passes. The largest single drop in joint passes was on `day_offset` (17 to 3). Some tuned answers used incorrect hand-written calendar calculations. The access group also lost 19 joint passes. The small number of tasks limits conclusions about broader transfer.
- **Fit to reference answers.** MLX reported validation losses of 0.942, 0.415, 0.243 and 0.218 at iterations 1, 15, 30 and 45. The trainer evaluates before the corresponding update. Lower loss on the validation answers did not translate into a higher fresh-task score.

## Verification

Use `python3 -m phase4.report` to check the tables against the [aggregate counts](phase4/family_counts.csv) with only the standard library. All cases are local. External evaluation and reserved data remain separate.

In the [archived MLX environment](REPRODUCING.md), `make phase4-check` verifies the prepared data, checkpoints, controls, overlap and protocol. `make phase4-train` requires a new adapter directory. `make phase4-compare` generates only missing condition and seed batches after verifying the final checkpoint. `make phase4-report` verifies the saved batches and replays the callback diagnostic in the project sandbox. Keep weights and answers in the private `adapters/phase4_7b_sft/` and `results/phase4/` directories.

The private protocol SHA-256 is `3b2d459a8782d8a99a775e6a70959602ac560eca422dbaba1f14de221311da2e`. The final adapter SHA-256 is `197c379dbdc1ea94d4cbf8cc4e1832b75b8384a4ad91a5755bf650dc6ac23990`. The runner verifies that the exported adapter matches the saved step-45 checkpoint and checks each batch against the same training receipt.
