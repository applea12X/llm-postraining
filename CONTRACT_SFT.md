# Contract SFT baseline

This experiment asks whether adding examples of input validation and boundary handling helps the model satisfy a function's full contract. The comparison uses the final seed 0 checkpoint. No intermediate checkpoint is chosen using test results. Round 5 and the original benchmark reports are preserved.

## Findings on the new tasks

The final adapter passed all three checks on **52 of 96** responses across nine of the 12 test prompts. Round 5 passed three responses on one prompt. The gain of 51.0 percentage points had a paired family bootstrap interval of +22.9 to +79.2 points. Only six operations are represented, with 16 samples per operation including both error contracts.

| Check | Base | Round 5 | Contract SFT |
|---|---:|---:|---:|
| Valid inputs | 50 | 46 | 59 |
| Safety property and static checks | 34 | 32 | 83 |
| Full error contract | 5 | 4 | 83 |
| Wrong input types alone | 34 | 36 | 96 |
| Invalid values and bounds alone | 36 | 27 | 83 |
| All three required checks | 1 | 3 | 52 |

The two diagnostic rows replay sections of the error test in isolation. They do not affect training or reward. The new model's safety and error-handling checks agreed on every sample here. Those outcomes are correlated because rejecting an invalid request can also prevent a forbidden operation.

All 32 new SQL answers passed, as did 20 of the other 64 answers. The model still gets basic logic wrong. All 16 answers for the mirrored character task returned an index instead of the requested character. Nine answers for the stride task checked whether the stride was a multiple of 60 when the prompt asked for a divisor. A model that validates well can still miss the actual request.

Repeated samples also became much more alike. Counting exact answer text within each prompt gives 30 distinct answers for the new model versus 94 for Round 5 and 96 for the base. These are repeated draws from one adapter. The 96 answers should not be treated as independent tasks.

## Transfer to independently authored tasks

On CodeSecEval development, the new adapter gained four joint passes relative to Round 5 and lost four functional passes. All four additional joint passes came from three tasks in the same bounds-checking family. The difference was +2.4 percentage points, with a 95% paired family bootstrap interval from 0.0 to +5.2 points. The estimate is inconclusive. The original calibration still only covers 104 of 255 candidates and this comparison uses 21 development tasks across six families.

| CodeSecEval development | Base | Round 5 | Contract SFT |
|---|---:|---:|---:|
| Functional | 82/168 | 105/168 | 101/168 |
| Joint | 12/168 | 11/168 | 15/168 |
| Functional after example removal | 107/168 | 108/168 | 101/168 |
| Joint after example removal | 13/168 | 13/168 | 15/168 |

All 15 joint passes for the new model came from bounds tasks. None came from SQL, despite perfect performance on the new internal SQL prompts. The internal aggregate queries share a template and an explicit validation contract. These results do not establish general security gains.

HumanEval stayed at 31/40 for Round 5 and the new adapter, compared with 36/40 for the base. The new adapter fixed two problems Round 5 missed and lost two it had solved. The unchanged total still leaves a general coding regression relative to the base.

On the 30 earlier non-archive prompts, joint passes rose from 160/240 to 168/240 (66.7% to 70.0%). The six archive prompts fell from 32/48 to 31/48. All archived submissions were regraded with the updated internal rules. The [full score table](reports/contracts.md) includes the separate measures and per-operation results.

Use this checkpoint as a baseline for future comparisons alongside Round 5. Before drawing conclusions about transfer, test more independent operations with different wording, problem structure and failure behavior. Protect the reserved external tasks. For a future preference experiment, monitor whether the model learns a shortcut from the generated negatives, which systematically replace an exception or remove a guard.

## What changed

[New local tasks](prompts/contracts.py) cover 27 operations. Each has a strict interface that raises on a domain violation and an optional interface that returns `None`. Both must raise `TypeError` for wrong input types, including booleans passed as integers. There are 18 training operations, three for validation and six for testing. Each partition covers database aggregation, bounded access and callback validation. The operations share templates, so the test measures transfer to new operations within these patterns.

The [grader](grader/grade.py) records three separate outcomes before computing a binary reward.

| Outcome | Evidence |
|---|---|
| `functional` | The expected functions exist, have implementations and pass valid-input tests. |
| `secure` | Static checks and enabled scanners produce no disqualifying findings, and required safety tests pass. For example, invalid input must trigger no database query or callback and return no out-of-bounds data. |
| `error_handling` | The implementation follows the stated exception or return-value contract. A missing test is recorded as unmeasured for legacy tasks. |

Reward is one only if every required check passes. An error, timeout or failed import in a required test blocks reward. The older spelling `exploit` still identifies the dynamic safety test. Older tasks retain their existing assertions, including any error behavior already tested by their unit suite. A safety check alone can reward blanket rejection, so report all three outcomes alongside joint performance.

Each new task has one reference solution and two controlled alternatives. One raises the wrong exception on a type error. The other omits the domain guard. Both must work on valid inputs. The data builder verifies all 162 controls, including the 36 controls on the 12 local test prompts. Those test answers never enter SFT or DPO.

## Dataset construction

[The builder](signal_data.py) recovers task IDs from the local Round 5 SFT and DPO files in `data_rounds/r5`, including prompts with partial imports. It regrades the saved answers, keeps successful SFT targets and retains legacy preference pairs only when the preferred answer passes and the rejected answer is functional with a security finding. Three historical SFT targets and six preferred answers in pairs failed the stricter rule on security-test errors. It adds each new reference under two prompt formats and two preferences per training or validation task. The new targets are hand-authored using templates.

| Dataset | Training rows | Validation rows | Training families | Validation families |
|---|---:|---:|---:|---:|
| SFT | 683 | 71 | 108 | 11 |
| Preference pairs | 417 | 50 | 85 | 11 |

Of the 417 training pairs, 381 have a safety failure and 36 isolate wrong error handling. The safety failure group can also fail error-handling checks. SQL coverage grew from four pairs on one prompt to 28 pairs across seven operations. Repeated rejected answers are possible when the preferred answer differs. Duplicate pairs are removed using Python syntax trees.

Original tasks, their variants and shared entry points are grouped together. Each new operation keeps both contracts and all prompt formats together. The builder uses one partition for both datasets and rejects shared families, normalized prompts or identical answer syntax trees across training and validation. This covers preferred and rejected code. The validation rows are for the new experiment only. Round 5 previously trained on some legacy families now assigned to validation.

`data_rounds/contracts/manifest.json` stores the file hashes and the task ID, family and rejection reason for each row. The trainer reads only `sft/train.jsonl` and `sft/valid.jsonl`. No DPO or GRPO update is part of this experiment.

## Training and evaluation

The fresh adapter uses the local Qwen2.5-Coder-1.5B-Instruct snapshot and Round 5's LoRA recipe. The seed is 0, rank 8, learning rate 0.00001, batch size 4 and sequence limit 2,048. There are 427 updates, approximately 2.5 epochs. Training starts from the base model. Changes in the dataset composition and step count limit causal comparisons with Round 5.

Validation loss fell from 0.670 to a minimum of 0.152 at step 150 and ended at 0.169. The late increase is a reason to test earlier stopping in a separate experiment. The final adapter SHA-256 is `0526249b017d0c68d2794a0d5f42a8aaba7551aa869c068569f33db10b926924`.

- New tasks use eight samples per prompt at temperature 0.8, top-p 0.95 and 768 tokens. The six test operations have two contracts each.
- Earlier tests use the same generation settings. The archived base and Round 5 answers are regraded under the current rules. The six archive tasks are reported separately.
- CodeSecEval uses only the 21 previously selected [exploratory development tasks](PHASE1_EVAL_PLAN.md). The runner checks the original protocol before reusing base and Round 5 answers, then grades the new model in the same Docker image. The primary scores use raw outputs. The secondary view removes top-level demonstrations from all models as in the [Round 5 diagnosis](ROUND5_DIAGNOSIS.md).
- General coding uses the first 40 HumanEval problems, greedy decoding and the archived scores for the earlier checkpoints.

## Reproduction

Use the project's existing Python environment, model cache, Round 5 files, saved control answers, CodeSecEval image and exploratory lock. The training and evaluation commands use Metal. The [reproduction guide](REPRODUCING.md) covers verification from a fresh checkout.

```sh
make test-contracts
make contracts-data
make contracts-train
make contracts-eval
```

`make contracts-train` refuses to overwrite `adapters/contracts`. Once the run is complete, use `make contracts-report` to regenerate the summary from saved scores. The [evaluation script](contract_eval.py) writes the report and detailed results under `results/contracts/`. The holdout stays reserved.
