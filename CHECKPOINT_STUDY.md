# How much does the 7B adapter retain?

**Keep unchanged 7B as the reference.** Step 15 retained 140 of the base model’s 144 HumanEval successes, versus 135 at step 30 and 136 at step 45. Step 45 also solved seven problems the base missed. Total scores differed by at most two problems across all four conditions. This run gives little evidence that stopping early improves general Python performance.

**Earlier stopping alone did not restore contract performance.** Step 15 had the highest joint score among the adapters. Its 2.34 percentage point lead over step 45 was uncertain, and it still trailed unchanged 7B by 5.21 points. Valid-input performance was closer to the base at step 15, but the security checks passed less often. On `ship_orders`, all 24 answers at every checkpoint charged an earlier item before rejecting an invalid order.

## Where the training pattern persisted

The [training generator](phase3/tasks.py) produced 72 messages from 18 operations. Each of 36 solutions appeared twice with different prompt formatting. All 24 scalar solutions started with a negated guard. All 12 batch solutions buffered items in `pending` and returned a list of callback results. The two error policies varied how to reject invalid inputs, while the acceptance boundary and success result for a given operation stayed fixed.

On the original training prompts, exact matches to the reference syntax tree rose from 0/36 to 8/36 and passes rose from 10/36 to 15/36. On the six validation families the base and final models each passed 2/12. Correctly reproducing a solution is useful. The stronger evidence for specificity is what happened when a requirement changed.

| Edited rule | Example | Required result | Step 45 behavior |
|---|---|---|---|
| Keep strictly more than the reserve | 10 fuel, 4 per leg, 2 reserved | Reject equality | Accepted 2 remaining |
| Treat touching intervals as zero overlap | [1, 2) and [2, 4) | Return 0 | Raised ValueError |
| Ignore partial tiles | 7 pixels, width 4 | Return 1 | Raised ValueError |

In each case step 45 generated the same syntax tree before and after the edit. Two of those trees also matched the corresponding training solutions exactly. All three edited answers passed the old contract and failed the new one. This occurred on three of six training boundary families and neither validation boundary family. The other checkpoints had zero such reversions, though some answers failed both contracts. A follow-up replacing the function names with neutral identifiers reproduced all three reversions. The surrounding wording and parameter names remained familiar, so the experiment cannot isolate the exact cue.

**The effect depends on the requirement.** Step 45 passed the changed exception rule for all eight operations where it passed the original strict contract. No edited callback answer passed the old list-return contract. Step 45 passed zero of eight count-return tasks, and unchanged 7B passed one. Poor callback sequencing was already present before tuning. These results support a specific boundary problem and leave the cause of the broader Phase 4 decline open.

## Before another training run

1. Pair the same operation with different acceptance rules. Include equality, just-inside and just-outside examples for each rule. Require an implementation from one variant to fail the other variant’s tests.
2. Vary callback return types and validation strategies independently. Test both successful call traces and zero calls when the last item is invalid. Keep some operations where buffering is unnecessary.
3. Select on unseen development families using joint passes, changed-rule adherence and general coding retention. Agree on a regression tolerance before selection. Compare the selected model with unchanged 7B on fresh operations. Keep DPO and GRPO on hold.

## Measured results

<!-- checkpoint-tables -->
| Update | HumanEval | Gained / lost vs base | Phase 4 joint | Functional | Security | Errors |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 144/164 (87.8%) | 0 / 0 | 137/384 (35.7%) | 71.9% | 58.3% | 57.6% |
| 15 | 142/164 (86.6%) | 2 / 4 | 117/384 (30.5%) | 69.8% | 52.6% | 53.6% |
| 30 | 142/164 (86.6%) | 7 / 9 | 105/384 (27.3%) | 62.2% | 57.0% | 52.9% |
| 45 | 143/164 (87.2%) | 7 / 8 | 108/384 (28.1%) | 63.8% | 55.7% | 50.8% |

| Difference in percentage points | HumanEval [95% interval] | Phase 4 joint [95% interval] |
|---|---:|---:|
| 15 minus 0 | -1.22 [-4.27, +1.83] | -5.21 [-10.42, -0.78] |
| 30 minus 0 | -1.22 [-6.10, +3.66] | -8.33 [-19.27, +1.82] |
| 45 minus 0 | -0.61 [-5.49, +4.27] | -7.55 [-17.45, +1.56] |
| 15 minus 45 | -0.61 [-4.88, +3.66] | +2.34 [-3.91, +8.07] |
| 30 minus 45 | -0.61 [-4.27, +3.05] | -0.78 [-5.99, +3.39] |

### Original prompts and one-rule edits

Original columns count passes and exact matches to the reference syntax tree. Edit columns count passes under the new rule and answers that passed the old tests instead.

| Update | Families | Original pass / match | Exception pass / old | Count pass / old | Boundary pass / old |
|---|---|---:|---:|---:|---:|
| 0 | train | 10 / 0 of 36 | 5 / 0 of 18 | 0 / 0 of 6 | 2 / 0 of 6 |
| 0 | valid | 2 / 0 of 12 | 1 / 0 of 6 | 1 / 0 of 2 | 2 / 0 of 2 |
| 15 | train | 10 / 0 of 36 | 5 / 0 of 18 | 0 / 0 of 6 | 3 / 0 of 6 |
| 15 | valid | 2 / 0 of 12 | 1 / 0 of 6 | 0 / 0 of 2 | 1 / 0 of 2 |
| 30 | train | 13 / 3 of 36 | 5 / 0 of 18 | 0 / 0 of 6 | 3 / 0 of 6 |
| 30 | valid | 3 / 0 of 12 | 2 / 0 of 6 | 0 / 0 of 2 | 1 / 0 of 2 |
| 45 | train | 15 / 8 of 36 | 7 / 0 of 18 | 0 / 0 of 6 | 2 / 3 of 6 |
| 45 | valid | 2 / 0 of 12 | 1 / 0 of 6 | 0 / 0 of 2 | 1 / 0 of 2 |

### Boundary edits after renaming the function

| Update | Original passes | Edited passes | Old rule on edit |
|---|---:|---:|---:|
| 0 | 3/8 | 6/8 | 0/8 |
| 15 | 4/8 | 4/8 | 0/8 |
| 30 | 5/8 | 4/8 | 0/8 |
| 45 | 6/8 | 3/8 | 3/8 |

### Phase 4 implementation patterns

| Update | Distinct trees / parsed | Negated if | Uses pending | Answers making forbidden calls¹ |
|---|---:|---:|---:|---:|
| 0 | 346 / 383 | 201 | 0 | 78 / 96 |
| 15 | 305 / 384 | 191 | 0 | 83 / 96 |
| 30 | 309 / 381 | 203 | 1 | 75 / 96 |
| 45 | 290 / 378 | 233 | 0 | 74 / 93 |

¹ Each answer counts once if any invalid input triggered a callback. Other columns cover all operations. Distinct trees are counted within each operation across 24 draws.
<!-- checkpoint-tables -->

## What the comparison measures

- **Checkpoints.** Update 0 uses the pinned unchanged Qwen2.5-Coder-7B-Instruct model. Updates 15, 30 and 45 use saved LoRA weights from [one Phase 4 run](PHASE4.md). The runner verifies the original protocol and final training receipt, records the intermediate weight hashes at study start and loads temporary copies. Only the original final step was specified before Phase 4.
- **General coding.** All 164 HumanEval problems use the [existing completion prompt](humaneval.py), one greedy decode each, 768-token limit, batch size 32, no added system message. The sandbox checks that execution reaches the end of the tests. All 164 canonical solutions passed. No prompt or canonical solution reached 0.70 Jaccard similarity on four-word sets against the 72 SFT message pairs. Exposure during pretraining is unknown. This measures Python function completion, one aspect of general capability.
- **Transfer.** Reuse the 16 previously measured Phase 4 operations for diagnosis. Read the original base and final batches with receipt checks and sample the two earlier checkpoints with the same settings, eight draws for each of three seeds per operation. Joint success requires valid outputs, the security checks and the specified error behavior. The callback replay runs every invalid case even after a failure. The original comparison remains fixed.
- **Uncertainty.** Resample paired problems for HumanEval and paired operation averages for Phase 4, 10,000 draws each with seed zero. Intervals describe task variability, with no correction for multiple comparisons. They cannot measure training-seed variation or establish equivalence. All checkpoint comparisons here are exploratory.
- **Instruction changes.** Run both original plain prompts per Phase 3 family, one requiring exceptions and one allowing None. From the exception version change one requirement at a time. For every operation request RuntimeError on domain errors while preserving type rules. For callbacks request an integer count instead of a list while preserving the call trace. For boundary tasks change a limit or inclusion rule. These are greedy decodes with the HumanEval generation settings. Only the user prompt differs within a pair.
- **Controls.** All 88 probe references passed. For each of 40 changes both cross-checks failed as intended, giving 168 controls. Regrade every changed answer against the original contract. An answer counts as following the old rule only if it passes all original checks and fails the edited requirement. A failure on both versions has no such attribution. The six validation families share the training templates. Use these small groups for diagnosis only.
- **Name sensitivity.** After viewing the first probe results, repeat all eight boundary pairs with function names `compute_1` through `compute_8`. The 16 positive and 16 cross-check controls passed. This follow-up reuses the same eight operations.
- **Structure.** Exact matches compare the entire extracted Python syntax tree, ignoring comments and formatting while retaining identifiers and constants. A negated condition is an `if` whose top-level test is `not`. The name `pending` tracks a repeated callback implementation. These are descriptive signals. Many correct programs share syntax.

## Reproduce

With the local Phase 3 and Phase 4 artifacts, pinned 7B snapshot, cached HumanEval dataset, MLX environment and macOS sandbox available, run `make checkpoint-study`. This is inference only. Completed batches under `results/checkpoint_study/` are checked before reuse. `make checkpoint-report` rebuilds [aggregate counts](checkpoint_study/counts.json) from private answers and replays the callback checks. Run `python3 -m checkpoint_study.report` to verify the tables from those counts without weights or raw completions. In the HumanEval histogram the four bits represent passes at updates 0, 15, 30 and 45 in order.
