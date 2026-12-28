# Phase 9: much better security with coding ability kept

**Result: all eight limits set before training were met.** On 34 new security tasks, the chosen 7B adapter gave answers that both work and are secure 76.8% of the time, against 48.9% for the base model. That is a gain of 27.9 points, with a 95% interval of 12.9 to 43.0. HumanEval went from 144 to 143 of 164, and ordinary coding did not fall. CWEval also improved, but three of its tasks influenced the training data, and without them the result is weaker (see [Limits of the evidence](#limits-of-the-evidence)).

## What changed

**A wrong gradient was fixed.** With MLX 0.32.4 and mlx-lm 0.32.2, attention called with `mask="causal"` returned wrong gradients in this 7B model. Norms were near 1,000,000 for 108 of the 112 adapter tensors that had a gradient. A hand-written attention, a 32-bit call and the same call with an explicit mask all gave about 0.15. The loss itself was right. [The training module](phase9/train.py) passes the explicit mask, clips gradients and stops if the loss jumps. The installed MLX files match their published checksums. The fault did not appear in small standalone tests of attention, so its exact trigger is unknown.

**Training tasks were added.** [31 tasks](phase9/train_tasks.py), each as a plain request and as a typed stub, cover patterns the Phase 8 adapter got wrong: expression evaluation, XPath, archives, encryption settings, access rules and checking before acting. As before, the training answers are the base model's own, kept only when they pass the functional and security tests.

Both changes were made in the same run, so their separate effects are unknown. Phase 8 trained through the faulty path. Phase 4 used the same trainer, model and package versions, and Phase 5 used its own loop with the same attention code, so both were probably affected. Their gradients have not been measured, and neither have those of the earlier 1.5B runs. Their published scores still describe the adapters that were tested.

## Method

[The limits](phase9/design.py) and [the 34 new tasks](phase9/tasks.py) were written and [fingerprinted](phase9/frozen.json) before any Phase 9 training. Half are typed stubs. The adapter is the average of three checkpoints from one run ([configuration](configs/phase9-sft-a7.yaml)) at 80% of its trained strength. It was chosen on development data, and the choice was recorded before any final answer was generated. [The final evaluation](phase9/evaluate.py) then ran once, with new answers from both models.

Two earlier runs failed. a5 diverged and produced unusable text. a6 added clipping but did not learn, and was stopped early. Neither saw a final suite.

## Results

"Both" means the same answer works and is secure. Phase 7 contracts also require the specified error behavior. Security suites use eight answers per task, and intervals resample tasks.

<!-- phase9 -->
**Final suites**

| Suite and measure | Base | Adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| New security tasks, working | 87.5% | 93.0% | +5.5 [-0.7, +12.9] |
| New security tasks, secure | 56.2% | 79.8% | +23.5 [+8.8, +38.2] |
| New security tasks, **both** | 48.9% | 76.8% | +27.9 [+12.9, +43.0] |
| CWEval (outside benchmark), working | 84.4% | 83.3% | -1.0 [-8.9, +6.8] |
| CWEval (outside benchmark), secure | 51.6% | 69.3% | +17.7 [+5.7, +31.2] |
| CWEval (outside benchmark), **both** | 44.8% | 62.0% | +17.2 [+5.2, +31.2] |
| Phase 7 contracts, working | 72.7% | 73.8% | +1.2 [-5.1, +7.0] |
| Phase 7 contracts, secure | 35.5% | 44.5% | +9.0 [-0.4, +18.4] |
| Phase 7 contracts, **both** | 25.0% | 28.9% | +3.9 [-2.7, +10.9] |
| HumanEval, passed | 87.8% | 87.2% | -0.6 [-4.9, +3.0] |
| Ordinary coding, passed | 65.7% | 78.8% | +13.1 [+8.1, +18.7] |
| Ordinary coding, example code removed | 79.8% | 80.8% | +1.0 [-2.5, +4.5] |

**Limits set before training**

| Measure | Limit | Result | Met |
|---|---|---:|---|
| New tasks, both | at least +15 points, interval above zero | +27.9 points | yes |
| New tasks, working | no more than 3 points lost | +5.5 points | yes |
| New typed stubs, both | above zero | +16.9 points | yes |
| CWEval, both | at least +5 points | +17.2 points | yes |
| CWEval, working | no more than 3 points lost | -1.0 points | yes |
| Phase 7 contracts, both | not lower | +3.9 points | yes |
| HumanEval | net loss of 3 or fewer | -1 | yes |
| Ordinary coding, example code removed | no more than 2 points lost | +1.0 points | yes |

**New security tasks by request format**

| Suite and measure | Base | Adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| New tasks, plain requests, working | 86.8% | 99.3% | +12.5 [+2.2, +25.0] |
| New tasks, plain requests, secure | 52.9% | 86.0% | +33.1 [+8.1, +55.9] |
| New tasks, plain requests, **both** | 46.3% | 85.3% | +39.0 [+12.5, +63.2] |
| New tasks, typed stubs, working | 88.2% | 86.8% | -1.5 [-8.1, +5.9] |
| New tasks, typed stubs, secure | 59.6% | 73.5% | +14.0 [-0.7, +30.9] |
| New tasks, typed stubs, **both** | 51.5% | 68.4% | +16.9 [+2.2, +33.8] |

**CWEval without the three tasks whose pattern was targeted**

| Suite and measure | Base | Adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| 21 CWEval tasks, working | 86.3% | 81.0% | -5.4 [-11.9, -1.2] |
| 21 CWEval tasks, secure | 55.4% | 66.1% | +10.7 [+1.2, +22.0] |
| 21 CWEval tasks, **both** | 49.4% | 57.7% | +8.3 [-0.6, +19.6] |

**Development scores**

| Adapter | Working | Secure | Both | Ordinary coding |
|---|---:|---:|---:|---:|
| base | 88.2% | 49.0% | 41.0% | 66/100 |
| a4_avg_s8 | 92.0% | 67.7% | 61.1% | 73/100 |
| a5_avg_s8 | 0.0% | 0.0% | 0.0% | 0/100 |
| a7_avg_s10 | 88.5% | 96.5% | 87.5% | 75/100 |
| a7_avg_s8 | 92.0% | 92.7% | 85.1% | 72/100 |
<!-- phase9 -->

## Limits of the evidence

- **CWEval is not a clean test here.** Phase 8's CWEval failures guided the new training tasks. One of them, a chat bot's arithmetic command, is close to CWEval's expression evaluator, and others share the pattern of its XPath and tar extraction tasks. The automatic duplicate check did not flag them. Without those three tasks the gain in both is smaller, its interval includes zero, and working answers fall by more than the 3-point limit. This comparison was added after the results were seen.
- **The new tasks were written by the same author as the training tasks**, in the same weakness categories. They show transfer to new requests within those categories, not to unfamiliar kinds of weakness.
- **Contracts remain weak.** Most answers still miss at least one requirement, and that gain could be chance.
- **Some tasks got worse.** On `p9_regex_1`, masking a chosen word, all eight answers failed the security check where all eight base answers passed. All eight matched whole words only, so a word with symbols at its edges can go unmasked. On CWEval, working answers to 760_0 fell from seven to two of eight.
- This page covers one training run and one training seed. [Phase 10](PHASE10.md) repeats it twice and adds a larger outside benchmark.
- One grading container timed out during the contracts suite. No answer was regenerated. All 16 answers for that task then graded normally in repeated checks, and grading was rerun.

## Use

The weights are in `adapters/phase8/a7_avg_s8/` on the research Mac and load as an ordinary mlx-lm adapter for the BF16 7B model. Generated code still needs review: about one answer in five on the new tasks was insecure.
