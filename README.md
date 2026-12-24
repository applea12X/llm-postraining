# Can code models satisfy a security contract?

A Python evaluation and post-training study of Qwen2.5-Coder-Instruct. The grader asks three questions of each answer. Does it work on valid inputs? Does it protect the resource or side effect under test? Does it return the error the caller expects?

**On the original contract suite, different models led on valid inputs and on the full contract.** With a security prompt, 7B reached **82.41%** on valid inputs. The 1.5B model fine-tuned on explicit contracts achieved **42.13%** joint success, compared with **14.93%** for prompted 7B. One Python type rule explains much of that gap.

[Research handoff](HANDOFF.md) · [Verify the figures](REPRODUCING.md) · [Review the grader](grader/grade.py) · [Inspect the counts](reports/families.csv) · [Research design](PLAN.md)

## Phase 5 · Matched supervised training on 7B

On [16 fresh operations](PHASE5.md), unchanged 7B and external-only SFT each passed **99/384** contracts, hybrid passed **96/384** and custom-only passed **65/384**. Hybrid matched unchanged 7B at **144/164** on HumanEval. Each adapter received 76,174 supervised tokens over 96 updates. Unchanged 7B remains the reference.

## Hybrid training dataset

The [dataset audit](HYBRID_DATA.md) documents 500 training and 60 validation examples. Docker replay covered 350 training examples. The remaining 150 are project-specific SafeCoder fixes with static checks only.

## Phase 4 · Does 7B supervised fine-tuning transfer?

The [checkpoint study](CHECKPOINT_STUDY.md) found that all four 7B conditions solved 142–144 of 164 HumanEval problems. Step 15 retained more of the base model’s original successes, but every adapter trailed unchanged 7B on the full Phase 4 contract. Step 45 reused three old boundary rules after the requirements changed, even with renamed functions.

On [16 fresh operations](PHASE4.md), unchanged 7B led with **35.68%** joint success, followed by 7B SFT at **28.12%** and frozen 1.5B SFT at **15.89%**. The estimated effect of tuning was −7.55 percentage points (95% paired interval −17.45 to +1.56). Unchanged 7B remains the reference. The [operation counts](phase4/family_counts.csv) include callback traces summarized separately from error behavior.

## Phase 3 · Preparing 7B supervision

The [7B failure audit and training data](PHASE3.md) use default 7B as the primary model and frozen 1.5B SFT as the smaller control. In a replay, 48 of 96 default 7B callback answers made a call on invalid input. Thirteen passed the valid and error checks despite that side effect. The new data covers batch validation, exact errors and boundaries across 24 original operations.

## Phase 2 on fresh operations

On [16 new operations](PHASE2.md), targeted 7B achieved **46.88%** joint success versus **23.44%** for frozen 1.5B SFT. Default 7B scored **48.70%** and the previous generic prompt scored **47.92%**. The 7B results were close. The targeted prompt led on individual components, yet 26 of 96 callback answers reported the expected error while still performing a forbidden side effect. The [results by operation](PHASE2.md#results) show where the models differed. The two phases use different suites.

## Phase 1 model size, prompting and supervised fine-tuning

![Valid-input and full-contract pass rates for five model conditions. Prompted 7B leads on valid inputs and frozen 1.5B SFT leads on joint success.](reports/capability.svg)

<!-- models -->
| Qwen2.5-Coder-Instruct | Functional | Security | Error handling | Joint | Joint passes |
|---|---:|---:|---:|---:|---:|
| 1.5B | 38.95% | 38.08% | 9.43% | 1.50% | 10/648 |
| 1.5B + prompt | 29.40% | 36.75% | 9.55% | 1.62% | 12/648 |
| 7B | 81.89% | 27.43% | 15.97% | 12.91% | 83/648 |
| 7B + prompt | 82.41% | 30.44% | 18.46% | 14.93% | 90/648 |
| Frozen 1.5B SFT | 44.39% | 77.43% | 77.26% | 42.13% | 290/648 |
<!-- /models -->

Each condition used 27 local prompts, eight draws per prompt and three sampling seeds. Percentages weight the 12 operation families equally. Counts pool individual answers, so dividing by 648 gives a different estimate. **Joint** means the same answer passed all three checks. A function that rejects every call can satisfy an invalid-input check while failing the task.

The prompt was identical across model sizes. At 7B, its estimated effect on joint success was +2.03 percentage points (95% paired family bootstrap interval −3.94 to +8.51). The [full comparison](reports/capability.md) includes both prompt contrasts, individual families and model revisions.

### Why the ranking changed in a controlled replay

Python accepts `True` in an `isinstance(x, int)` check. Several operations explicitly forbid booleans. For example, a seat lookup must reject `True` before sending a row and column to a callback. Of 434 prompted 7B answers that worked on valid inputs and failed security, **381 first failed on a boolean case**.

![Omitting True cases raises prompted 7B joint success to 52.49% while frozen SFT stays at 42.13%.](reports/sensitivity.svg)

Omitting only those cases affected 10 of 12 families and added 267 joint passes for prompted 7B. The primary scores retain the rule. This [sensitivity analysis](CAPABILITY_COMPARISON.md) shows why multiple families testing the same property can dominate a security benchmark.

## Did preference training add value?

Nine runs started from the same frozen supervised fine-tuning (SFT) checkpoint. Continued SFT, direct preference optimization (DPO) and group relative policy optimization (GRPO) each had three seeds and the same five checkpoint choices. Validation selected step zero in five runs, reusing the frozen baseline for that seed.

<!-- training -->
| 1.5B method | Selected steps by seed | Joint | Change vs frozen | Joint passes |
|---|---|---:|---:|---:|
| Frozen 1.5B SFT | 0, 0, 0 | 42.13% | — | 290/648 |
| Continued SFT | 10, 0, 10 | 43.46% | +1.33 pp | 298/648 |
| DPO | 10, 0, 0 | 43.69% | +1.56 pp | 299/648 |
| GRPO | 0, 30, 0 | 42.30% | +0.17 pp | 291/648 |
<!-- /training -->

DPO led continued SFT by one pooled pass. Its gain over frozen SFT came from one seed on previously examined operations. On the six newer families, every method was within 0.35 percentage points of the baseline. **Frozen SFT remains the reference checkpoint.** See [selection by seed](reports/v2.md), the [reward audit](RL_DIAGNOSIS.md) and the [V2 experiment](EXPERIMENT_V2.md).

## Independent checks

| Earlier 1.5B checkpoint | CodeSecEval functional | CodeSecEval joint | HumanEval, first 40 |
|---|---:|---:|---:|
| Base | 82/168 | 12/168 | 36/40 |
| Round 5 | 105/168 | 11/168 | 31/40 |
| Contract SFT | 101/168 | 15/168 | 31/40 |

Only 104 of 255 CodeSecEval tasks passed the reference controls, below the formal minimum of 153. The pilot covered 21 development tasks in six families. The other 83 stayed reserved. HumanEval used one greedy answer per problem. These checks leave broader transfer and general coding retention open. The V2 runs and 7B comparison used the local suite only.

A [replay of the Round 5 submissions](ROUND5_DIAGNOSIS.md) traced 22 of 23 extra functional passes to fewer top-level example calls. That finding motivated separate checks for valid behavior, safety and error handling in [contract SFT](CONTRACT_SFT.md). See the [pilot protocol](PHASE1_EVAL_PLAN.md) and [earlier score tables](reports/rl.md).

## Review and reproduce

```sh
make verify
```

The offline check uses Python and Git. It recomputes the public tables and charts from aggregate counts, checks local documentation links and screens tracked paths for private artifacts. It runs without models, Docker, network access or generated answers. [Reproduction instructions](REPRODUCING.md) cover the test suite, fresh inference and archived experiments.

- [Grading](grader/grade.py) combines structural checks, [static rules](grader/static_checks.py), [scanner findings](grader/scanners.py) and executable properties. The [local harness](grader/sandbox.py) assumes benign tasks and model output. Keep hostile submissions off the host.
- [External evaluation](codesec/runner.py) runs downloaded tests in disposable, resource-limited containers with no network, no host mounts and a read-only root. [Reference controls](codesec/suite.py) and family separation precede scoring.
- [Training data](experiment_v2/data.py) and [checkpoint selection](experiment_v2/policy.py) keep task variants together and select on validation. The [research history](WRITEUP.md) covers the earlier scanner-only baseline and expert iteration.
