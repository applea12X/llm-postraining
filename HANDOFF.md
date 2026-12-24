# Research handoff after Phase 5

**Keep unchanged Qwen2.5-Coder-7B-Instruct as the reference.** The hybrid adapter is the most useful candidate for diagnosis. It matched the base model's HumanEval total and passed three fewer full contracts. No 7B adapter demonstrated a joint improvement. Phase 5 is complete. Phase 6 is a proposed investigation using saved answers. Leave further SFT, DPO, GRPO and reserved evaluation on hold.

## Start here

1. Read [Phase 5](PHASE5.md) and the [dataset audit](HYBRID_DATA.md). Run `make verify` from the repository root to check the published results without loading models or executing generated answers.
2. Inspect [aggregate results](phase5/counts.json) and [operation definitions](phase5/tasks.py). The [report code](phase5/report.py) defines the field order and HumanEval outcome encoding.
3. On the research Mac, use the private files listed below to investigate access decisions and callback timing. A GitHub checkout contains the aggregates and harness. Raw answers and adapters stay on the research machine.

## Latest comparison

Joint success requires **the same answer** to pass functional tests, security checks and the specified error behavior. [The grader](grader/grade.py) records each separately. The 384 answers per model are repeated draws on 16 operations, with eight draws per operation for each of three sampling seeds. Each adapter has one training seed.

| 7B condition | Joint passes | HumanEval | Distinct training examples |
|---|---:|---:|---:|
| Unchanged | 99/384 | 144/164 | — |
| Custom only | 65/384 | 84/164 | 100 |
| External only | 99/384 | 126/164 | 400 |
| Hybrid | 96/384 | 144/164 | 500 |

Hybrid's joint difference from base was −0.78 percentage points, with a 95% paired interval of −7.29 to +5.47. It retained 139 of the base model's HumanEval successes, lost five and gained five. This leaves uncertainty about both transfer and retention.

Each adapter saw exactly 76,174 supervised tokens in 96 updates. [The schedule](phase5/plan.py) gave custom-only 17 passes plus two examples, external-only one pass plus 26 examples and hybrid one pass. Repetition and source mix both vary. The custom data made up 5.9% of hybrid supervised tokens. Of 150 SafeCoder training targets, 93 concerned SQL injection and all 150 received static screening only. Source imbalance and repetition are hypotheses to test.

## Proposed Phase 6 investigation

Start with the 192 access and callback answers per model. Compare base and hybrid by operation and seed. Use the other two adapters for context. Keep the original scores fixed and store any diagnostic output separately.

| Category | Base → hybrid joint passes | First check |
|---|---:|---|
| Access | 78 → 63 of 96 | On `shared_fields` (17 → 10 of 24), distinguish checking every grant, denial before lookup, missing keys and repeated output fields. |
| Callbacks | 10 → 4 of 96 | For each invalid input, separately record calls before rejection, returned value and exact exception. All four conditions scored zero on `apply_moves`. |
| Boundaries | 8 → 19 of 96 | Check which gains survive changes to inclusive limits. All four conditions scored zero on `crop_run`. |
| Error handling | 3 → 10 of 96 | Separate type precedence from domain checks and exact return types. |

First compare component flags and classify parse or import failures. For dynamic replay, adapt the [Phase 4 callback diagnostic](phase4/report.py) to the Phase 5 fixtures. Use isolated execution for generated code and retain untestable cases in the denominator. Never run saved model code directly in the host interpreter. Report counts per operation, including gains as well as regressions. The same sampling seed does not make two models' individual outputs equivalent. Pair uncertainty estimates by operation.

Treat Phase 5 as diagnostic once it informs changes. Reserve fresh operations for a subsequent comparison. The [CodeSecEval pilot](PHASE1_EVAL_PLAN.md) remained exploratory below the 60% calibration threshold. Keep the reserved partition closed and preserve its lock.

## Research trail

| Evidence | Decision it informed |
|---|---|
| [Round 5 audit](ROUND5_DIAGNOSIS.md), [contract SFT](CONTRACT_SFT.md) and [V2](EXPERIMENT_V2.md) | Separate correctness from security and error behavior. Keep frozen 1.5B contract SFT as the small control after the preference experiments. |
| [Size and prompt study](CAPABILITY_COMPARISON.md) and [Phase 2](PHASE2.md) | A strict Python type rule affected the original rankings. On fresh operations default 7B achieved 48.70% joint success versus 46.88% with the targeted prompt. |
| [Phase 3](PHASE3.md), [Phase 4](PHASE4.md) and [checkpoint study](CHECKPOINT_STUDY.md) | The first 7B adapter trailed base on transfer. Step 45 reused three obsolete boundaries after edits, even with renamed functions. This motivated paired requirements. |
| [Hybrid dataset](HYBRID_DATA.md) and [Phase 5](PHASE5.md) | Measure general retention and joint success together. Phases used different operations, so absolute scores across phases do not measure progress. |

## Workspace and verification

The original environment was an M3 Pro Mac with 36 GB unified memory, Python 3.12, MLX and Metal. [Reproduction instructions](REPRODUCING.md) include the pinned BF16 model revisions and installation commands. Docker isolates external test execution. The project macOS sandbox permits reads and has limited protection. No GPU is required to start with the aggregate diagnosis.

| Local path relative to the repository | Contents |
|---|---|
| `results/phase5/{arm}_{seed}.json` | Private graded rows and receipts. Arms are `base`, `custom`, `external`, `hybrid`. Seeds are 26000, 26001 and 26002. |
| `results/phase5/{arm}_human.json` | Greedy answers and pass flags for all 164 HumanEval tasks. |
| `results/phase5/` | Frozen protocol, schedule, per-adapter training receipts, losses and queue log. |
| `adapters/phase5/{custom,external,hybrid}/` | Initial, step 16, 48 and 96 weights plus final adapters and configs. Base uses no adapter. |
| `results/hybrid/dataset/` | Private SFT splits, source traces and manifest. Source downloads live in `external/hybrid/`. Preserve both upstream license notices. |
| `adapters/phase4_7b_sft/`, `adapters/contracts/` | Prior 7B trajectory and frozen 1.5B control. |

For the local regression suite run `HF_HUB_OFFLINE=1 .venv/bin/python -m pytest -q tests`. With the full private archive, `make phase5-report` rechecks receipts and regenerates public counts and tables. It uses `PYTHONHASHSEED=0` to reproduce set literals in the frozen fixtures. The [experiment runner](phase5/run.py) checks source digests, so place new analysis in a separate module. The `make phase5` target can start training and is unnecessary for diagnosis.
