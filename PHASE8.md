# Phase 8: security training that keeps coding ability

**Result: real gains on new tasks of the kind it trained on, but not on the outside benchmark.** The chosen 7B adapter gave working and secure answers 16.3 points more often on 39 new tasks. HumanEval was unchanged. It met four of the six limits set before training. CWEval did not improve clearly, and working answers there fell by 9.9 points, with an interval below zero. The adapter is not ready to replace the base model.

## Method

The base model answered security tasks with a hint naming the safe approach. Answers that passed both the functional and the security tests were kept and paired with the plain request, so the adapter learns to be secure without the hint. Its own answers to ordinary coding tasks were mixed in to protect general ability. Security tasks that the base model usually fails got more examples ([data builder](phase8/data.py), [training configuration](configs/phase8-sft-a4.yaml)).

The adapter is the [average of three checkpoints](phase8/average.py) from one run, at 80% of its trained strength. It was chosen on development data. The choice and a digest of the weights were recorded before any adapter answered a final suite. [The limits](phase8/design.py) were written before training.

## Results

"Both" means the same answer works and is secure. Phase 7 contracts also require the specified error behavior. Security suites use eight answers per task, and intervals resample tasks.

<!-- phase8 -->
**Final suites**

| Suite and measure | Base | Adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| New security tasks, working | 82.7% | 90.1% | +7.4 [-1.3, +15.7] |
| New security tasks, secure | 64.7% | 73.7% | +9.0 [+1.9, +16.3] |
| New security tasks, **both** | 51.6% | 67.9% | +16.3 [+8.3, +24.4] |
| CWEval (outside benchmark), working | 87.5% | 77.6% | -9.9 [-18.2, -3.1] |
| CWEval (outside benchmark), secure | 50.5% | 54.2% | +3.6 [-5.7, +14.1] |
| CWEval (outside benchmark), **both** | 46.4% | 49.0% | +2.6 [-7.3, +13.0] |
| Phase 7 contracts, working | 71.5% | 69.9% | -1.6 [-9.8, +6.2] |
| Phase 7 contracts, secure | 35.5% | 37.5% | +2.0 [-5.1, +8.6] |
| Phase 7 contracts, **both** | 23.8% | 22.7% | -1.2 [-7.0, +4.3] |
| HumanEval, passed | 87.8% | 87.8% | +0.0 [-4.3, +4.3] |
| Ordinary coding, passed | 66.2% | 80.8% | +14.6 [+8.6, +20.7] |

**Limits set before training**

| Measure | Limit | Result | Met |
|---|---|---:|---|
| New tasks, both | at least +15 points, interval above zero | +16.3 points | yes |
| New tasks, working | no more than 3 points lost | +7.4 points | yes |
| CWEval, both | at least +5 points | +2.6 points | **no** |
| Phase 7 contracts, both | not lower | -1.2 points | **no** |
| HumanEval | net loss of 3 or fewer | +0 | yes |
| Ordinary coding | no more than 2 points lost | +14.6 points | yes |

**The same answers with example code removed**

| Suite and measure | Base | Adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| New security tasks, **both** | 51.6% | 67.9% | +16.3 [+8.3, +24.4] |
| CWEval (outside benchmark), **both** | 46.4% | 49.0% | +2.6 [-7.3, +13.0] |
| HumanEval, passed | 87.8% | 88.4% | +0.6 [-3.7, +4.9] |
| Ordinary coding, passed | 79.3% | 81.3% | +2.0 [-2.5, +6.6] |

**Development scores used to choose the adapter**

| Adapter | Working | Secure | Both | Ordinary coding |
|---|---:|---:|---:|---:|
| base | 88.2% | 49.0% | 41.0% | 66/100 |
| a1_500 | 74.3% | 52.8% | 39.9% | 72/100 |
| a1_1000 | 77.1% | 56.6% | 48.6% | 74/100 |
| a3_500 | 81.2% | 57.6% | 47.9% | 73/100 |
| a3_1000 | 79.5% | 60.1% | 48.6% | 72/100 |
| a4_800 | 83.7% | 74.7% | 64.6% | 72/100 |
| a4_1600 | 80.9% | 77.1% | 64.2% | 74/100 |
| a4_avg | 82.3% | 76.4% | 65.6% | 77/100 |
| a4_avg_s8 | 92.0% | 67.7% | 61.1% | 73/100 |
<!-- phase8 -->

## What the numbers mean

- **The gain on new tasks is not a formatting effect.** The base model often adds sample calls after a correct function, which can fail a test. Removing them from both models' answers leaves the security results unchanged.
- **The ordinary-coding gain mostly is a formatting effect.** It shrinks from 14.6 to 2.0 points after the same step. Read it as ability kept, not improved.
- **CWEval gains and losses offset each other.** Large gains on three tasks (`326_1`, `400_0`, `079_0`) were offset mainly by `095_0` and `327_2`. Missing imports explain little. Adding them to both models' saved answers changed 3 base and 11 adapter answers, and the drop in working answers went from 9.9 to 8.9 points [1.6, 17.7]. Most of the loss is wrong logic, as in the expression evaluator (`095_0`) and the XPath lookup (`643_0`). About 30% of training requests were function stubs (377 of 1,244), but almost none had type hints, which CWEval's stubs do. The [prompt formats](prompts/formats.py) include typed stubs that this run did not use.
- **Phase 7 contracts did not move.** They test access rules, callbacks and error order, which this training did not cover.

## Limits of this evidence

- The adapter was chosen from eight candidates over several rounds on the development tasks. Six training tasks were added after seeing development failures. Development scores are therefore optimistic.
- The new tasks were written for this project and share weakness categories with the training tasks. They show transfer to new tasks, not to all insecure code.
- One training run produced the adapter. CWEval has 24 tasks and had been inspected in earlier phases.
- The design planned 200 final ordinary-coding tasks. The suite holds 198.
- An earlier CWEval baseline used seed 28000. It was regenerated with the planned seed 29000 before the adapter was scored: 47.9% then, 46.4% now.
- Grading stopped once when Docker was slow to remove a container. No answers were regenerated. Regrading the three Docker-graded final suites for both models changed one of 1,236 verdicts, a base-model answer that had first passed. The published score keeps the first verdict.
- The example-code check was added after the final result.
- These final suites have now been used. A later adapter needs new held-out tasks.

Run `python3 -m phase8.report` to check the tables against the [published counts](phase8/counts.json).
