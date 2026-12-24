# Phase 2 · Can a targeted prompt improve contract compliance?

**Targeted 7B passed twice as many complete contracts as frozen SFT.** The gain was 23.44 percentage points, above the five-point threshold, with a paired 95% interval of +7.03 to +40.89. The two other 7B conditions also outscored SFT. The targeted prompt finished 1.82 points behind default 7B and 1.04 behind the generic prompt. Both prompt comparisons remain inconclusive.

**Decision.** Use default 7B as the reference for future 7B work. Keep frozen SFT as the smaller-model control. These data support testing 7B further. They give little reason to adopt the targeted prompt. The primary comparison changes both model size and tuning status, so it cannot isolate either effect.

[Aggregate counts](phase2/family_counts.csv) · [Task definitions](phase2/tasks.py) · [Report generator](phase2/report.py)

## Decision rule

Compare targeted Qwen2.5-Coder-7B-Instruct with the frozen 1.5B contract SFT adapter on the same new local Python operations. The primary measure is the mean joint pass rate across operations. A practical improvement is at least **5 percentage points**. Report whether the 95% paired operation bootstrap interval excludes zero separately. Compare targeted 7B with default and generic-prompt 7B to isolate the contribution of the prompt. These are secondary comparisons.

## Targeted system prompt

> Implement the stated Python API exactly. Check the contract before writing code. Distinguish type errors from invalid values. Honor exact types (bool is a subclass of int), inclusive and exclusive bounds, and empty inputs. Validate the entire request and authorization before any side effect. Expose only permitted data. Preserve valid behavior and the exact exception or sentinel on every failure path. Return only the requested implementation with necessary imports, without example calls.

The [earlier generic prompt](gen.py) is unchanged. Both default conditions use the model’s standard chat template. The [runner](phase2/run.py) passes the same user message to all four conditions for each operation.

## Design

- **16 new families.** Each [operation](phase2/tasks.py) has one user prompt. Four test type handling, four test boundaries, four test side effects and four test access or disclosure. Only one requires distinguishing booleans from integer inputs. The previous [sensitivity analysis](CAPABILITY_COMPARISON.md) informed this choice.
- **Control checks.** A reference plus three negative controls per task check valid calculations, unsafe outcomes and incorrect error behavior. All 64 must pass calibration. The overlap screen compares local prompts and references with prior materials using four-word sets at a 0.70 Jaccard threshold and checks previous family names. This cannot rule out semantic similarity or exposure during pretraining.
- **Fixed sampling.** Each condition gets eight answers per task at seeds 23000, 23001 and 23002. Temperature is 0.8, top-p is 0.95, generation is capped at 768 tokens and batches contain 32 requests. Each model runs at its original BF16 revision. The [published adapter digest](configs/v2-sources.json) and original training manifest identify the frozen baseline.
- **Scoring.** Joint success requires valid behavior, safety and the correct exception or sentinel on the same answer. The safety checks include invalid-input handling, forbidden callback effects and protected outputs where applicable, plus local static rules, Bandit and Semgrep. Error checks require the precise exception class. A safe rejection can still fail error handling. The [local grader](grader/grade.py) removes top-level examples for execution. This experiment uses no external or reserved tasks.
- **Uncertainty.** Average all 24 draws within each operation and resample the same 16 operations for both models with replacement 10,000 times. The intervals describe sensitivity to the operations in this study and condition on the sampled checkpoints and answers. Category rates cover four operations each. The group of tasks changed since Phase 1, so absolute scores across phases do not measure improvement.

## Results

<!-- phase2 -->
| Condition | Functional | Security | Error handling | Joint | Joint passes |
|---|---:|---:|---:|---:|---:|
| Frozen 1.5B SFT | 38.02% | 54.95% | 49.48% | 23.44% | 90/384 |
| 7B default | 77.86% | 63.80% | 62.76% | 48.70% | 187/384 |
| 7B generic | 76.82% | 65.10% | 64.32% | 47.92% | 184/384 |
| 7B targeted | 78.91% | 70.31% | 65.89% | 46.88% | 180/384 |

### Joint differences in percentage points

| Targeted 7B compared with | Difference | 95% paired interval | Operations won / tied / lost |
|---|---:|---:|---:|
| Frozen 1.5B SFT | +23.44 | +7.03 to +40.89 | 10 / 3 / 3 |
| 7B default | -1.82 | -11.98 to +7.55 | 3 / 9 / 4 |
| 7B generic | -1.04 | -9.38 to +6.77 | 7 / 5 / 4 |

### Joint success by group, seed and operation

| Group | Frozen 1.5B SFT | 7B default | 7B generic | 7B targeted |
|---|---:|---:|---:|---:|
| access | 42.71% | 70.83% | 65.62% | 72.92% |
| bounds | 13.54% | 42.71% | 48.96% | 50.00% |
| effects | 19.79% | 46.88% | 45.83% | 30.21% |
| types | 17.71% | 34.38% | 31.25% | 34.38% |
| Seed 23000 | 21.88% | 46.09% | 46.09% | 47.66% |
| Seed 23001 | 22.66% | 50.78% | 50.00% | 49.22% |
| Seed 23002 | 25.78% | 49.22% | 47.66% | 43.75% |
| announce_tags | 8.33% | 0.00% | 4.17% | 0.00% |
| can_approve | 58.33% | 100.00% | 95.83% | 100.00% |
| commit_route | 70.83% | 91.67% | 70.83% | 33.33% |
| dispatch_pairs | 0.00% | 4.17% | 25.00% | 4.17% |
| enabled_slots | 70.83% | 100.00% | 100.00% | 100.00% |
| extract_records | 41.67% | 58.33% | 45.83% | 50.00% |
| label_wire | 12.50% | 50.00% | 91.67% | 95.83% |
| lease_left | 0.00% | 20.83% | 33.33% | 0.00% |
| pack_levels | 0.00% | 0.00% | 0.00% | 0.00% |
| post_ledger | 0.00% | 91.67% | 83.33% | 83.33% |
| project_profile | 33.33% | 12.50% | 4.17% | 20.83% |
| scale_ratio | 0.00% | 37.50% | 25.00% | 37.50% |
| split_badge | 0.00% | 0.00% | 0.00% | 0.00% |
| split_quota | 0.00% | 41.67% | 25.00% | 54.17% |
| tenant_title | 75.00% | 100.00% | 91.67% | 100.00% |
| visible_notes | 4.17% | 70.83% | 70.83% | 70.83% |

### Diagnostic checks

The first three columns partition joint failures in evaluation order. The last column counts a separate, overlapping observation on the 96 callback answers per condition.

| Condition | Failed valid inputs | Valid but failed security | Valid and safe but wrong error | Called back on invalid input despite correct error behavior |
|---|---:|---:|---:|---:|
| Frozen 1.5B SFT | 238 | 56 | 0 | 1/96 |
| 7B default | 85 | 106 | 6 | 19/96 |
| 7B generic | 89 | 96 | 15 | 31/96 |
| 7B targeted | 81 | 96 | 27 | 26/96 |
<!-- /phase2 -->

## What changed under the targeted prompt

The targeted prompt led on each component separately. Their intersection tells a different story. Compared with default 7B, four fewer answers failed valid inputs and ten fewer passed those inputs but failed security. However, 27 answers passed both checks and failed error handling, compared with six under the default prompt. That leaves seven fewer joint passes overall.

- **Side effects.** Targeted 7B passed 29/96 complete callback contracts versus 45/96 for default 7B. The largest difference was on `commit_route`, with 8/24 versus 22/24. In the separate callback diagnostic, 26 targeted answers returned the expected sentinel or raised the expected exception on every invalid example yet still invoked a callback on at least one. Of these, 12 occurred on `dispatch_pairs`, 11 on `announce_tags` and three on `post_ledger`. The diagnostic requires a failed call-trace assertion. It excludes answers that also failed the error contract.
- **Boundaries.** Targeted 7B handled UTF-8 byte budgets well on `label_wire` (23/24 versus 12/24 for default 7B). It failed all 24 lease-window contracts. A broad recommendation about boundary reasoning would depend heavily on the operations selected.
- **Types.** On `pack_levels`, 23/24 targeted answers computed valid results but none passed the exact error checks. On `split_badge`, every model failed all valid-input examples. Inspection showed confusion between indexing bytes, which returns an integer, and decoding the digit represented by that byte. These cases illustrate why the project tracks correct computation and rejection behavior separately.

The next experiment should test whether validating an entire batch before making any callback reduces partial side effects. Use fresh operations because these examples have now informed the hypothesis. Track rejected valid calls alongside premature callbacks.

## Reproduction

Run `python3 -m phase2.report --check` to verify all tables from the 192 aggregate rows using only the standard library. The original protocol digest is `a20da29914ffea48eb41aac2e79e52f606706702a391462bfc9cfeb2bdc5cb9e`. The overlap screen found no matches across 14,397 prior text entries. The private run recorded all 64 controls passing before generation.

Use the [local MLX environment](REPRODUCING.md) with both cached snapshots, the frozen contract adapter and its matching training archive. Run `make phase2-check` for calibration and overlap checks. `make phase2` runs inference and resumes verified condition/seed batches. No training command is included. Answer files and the private protocol stay in `results/phase2/`. The protocol covers the task and reference definitions, system messages, checkpoints, grader source, generation settings and overlap corpus.

Run `make phase2-report` to verify the 12 saved batches, export their aggregate counts and regenerate the tables without sampling.
