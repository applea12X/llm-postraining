# Research handoff after Phase 9

**Use the Phase 9 adapter, `a7_avg_s8`, for the 7B model.** On 34 new security tasks it gave working and secure answers 76.8% of the time, against 48.9% for the base model, and it met all eight limits set before training. HumanEval went from 144 to 143 of 164. Read [Phase 9](PHASE9.md), including its caveat about CWEval, before relying on that benchmark. **Train only through [phase9/train.py](phase9/train.py)**, because plain `mlx_lm lora` gave wrong attention gradients with the installed versions.

Before Phase 9, unchanged 7B was the reference. The hybrid adapter matched the base model's HumanEval total and passed three fewer full contracts. No adapter from Phases 2–5 demonstrated a joint improvement. The [Phase 6 audit](PHASE6.md) used the saved Phase 5 answers. [Phase 7](PHASE7.md) tested prompt guidance on the unchanged model. Security rose, but the candidate narrowly missed its frozen selection rule on joint success. [Phase 8](PHASE8.md) resumed training. Its adapter gave working and secure answers 16.3 points more often on new project tasks and kept HumanEval unchanged, but it missed its limits on CWEval and the Phase 7 contracts. Keep the reserved evaluation closed.

## Start here

1. Read [Phase 5](PHASE5.md) and the [dataset audit](HYBRID_DATA.md). Run `make verify` from the repository root to check the published results without loading models or executing generated answers.
2. Inspect [aggregate results](phase5/counts.json) and [operation definitions](phase5/tasks.py). The [report code](phase5/report.py) defines the field order and HumanEval outcome encoding.
3. Read the Phase 6 audits of [access and callbacks](PHASE6.md) and [boundaries and errors](PHASE6_GAINS.md). The private replay traces and edited-prompt answers are in `results/phase6/` on the research Mac. Raw answers and adapters stay on that machine.
4. Read [Phase 7](PHASE7.md) for the conditional guidance comparison. Its private batches and grades are in `results/phase7/`.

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

## Phase 9 next steps

1. Find an outside benchmark that has not influenced training. CWEval has.
2. Measure gradients in the Phase 4 and Phase 5 setups, which very likely had the same fault (same model, attention code and package versions), and in the 1.5B runs. If confirmed, their negative results may say more about the fault than about the data.
3. Repeat the run with a second training seed, and once without the new tasks, to separate the fix from the data.
4. Work on the contracts, where only 28.9% of answers pass everything.

Private answers are in `results/phase9/`, and the training data is `results/phase8/data5/`. The 34 tasks have now been used, so write new ones for the next final test.

## Phase 8 result and next step

The chosen adapter met four of six limits. On CWEval, working answers fell by 9.9 points. Missing imports explain about one point of that. The rest is mostly wrong logic in longer safe patterns, such as expression evaluators and XPath lookups. The next run needs more verified examples of those patterns, and should use the typed stubs in [the prompt formats](prompts/formats.py), which Phase 8 left out. Its final suites have been used, so write new held-out tasks, including some in that format, and set the limits before training. Private answers are in `results/phase8/` and the weights in `adapters/phase8/a4_avg_s8/` on the research Mac.

## Phase 7 result and next step

Both arms use unchanged 7B on 32 fresh operations, with six answers per operation.

| Measure | Default | Guided | Change in points [95% interval] |
|---|---:|---:|---:|
| Security | 70/192 | 112/192 | +21.88 [+8.85, +35.94] |
| Joint | 48/192 | 65/192 | +8.85 [−0.52, +19.27] |
| Functional | 127/192 | 136/192 | +4.69 [−3.65, +13.02] |
| HumanEval | 144/164 | 143/164 | −0.61 [−3.05, +1.22] |

The rule required the joint interval to stay above zero. Callback timing accounts for 33 of the 42 added security passes, and access control did not improve. Of 48 guided callback answers, 25 were secure but wrong on valid input, 13 of them because they passed the callback the wrong number of arguments.

A revised policy should preserve the callback's argument shape, avoid adding input checks the request does not state, and drop or rewrite the access instruction. Treat the Phase 7 operations as diagnostic. Freeze the revision and its rule before writing fresh operations, and use more operations, since they are the unit of the paired interval.

## Phase 6 findings and remaining questions

The audit accounted for all 384 saved answers per model. The original scores are unchanged. The [one-rule edits](PHASE6_GAINS.md#one-rule-prompt-edits) are a separate inference-only comparison of unchanged 7B and the frozen hybrid adapter.

| Category | Base → hybrid joint passes | Finding or open question |
|---|---:|---|
| Access | 78 → 63 of 96 | On `shared_fields` (17 → 10 of 24), four hybrid answers returned a result for a missing key and three returned a denied field. |
| Callbacks | 10 → 4 of 96 | `deliver_once` fell from five to zero. All 23 runnable hybrid answers dispatched on invalid input. Across callbacks the count making an invalid call rose from 64 to 65. |
| Boundaries | 8 → 19 of 96 | Added cases retained 5 → 13. Strict packing and UTF-8 prefix gains held. A half-cent tie reversed the rounding gain. |
| Error handling | 3 → 10 of 96 | Added cases retained 0 → 5. Hybrid more often rejected booleans, but still mixed up error precedence. Tag ordering depended on the Python hash seed. |

On revised prompts with expanded inputs, base → hybrid passes were 0 → 2 of 48 for boundaries and 0 → 3 of 48 for errors. All three error passes were on `weighted_pair`. Base more often satisfied the changed cases alone in both categories. The evidence does not establish a general improvement in following revised requirements.

For further diagnostics, follow the [isolated replay](phase6/replay.py) and retain untestable cases in the denominator. Never run saved model code directly in the host interpreter. Report counts per operation, including gains as well as regressions. The same sampling seed does not make two models' individual outputs equivalent. Pair uncertainty estimates by operation.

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
