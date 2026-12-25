# Phase 9: much better security with coding ability kept

**Result: all eight limits set before training were met.** On 34 new security tasks, the post-trained 7B model gave answers that both work and are secure 76.8% of the time, against 48.9% for the base model. That is a gain of 27.9 points, with a 95% interval of 12.9 to 43.0. On the CWEval benchmark the same measure rose from 44.8% to 62.0%. HumanEval was 143 of 164 against 144, and ordinary coding held steady. [Scope](#scope) covers how to read these results.

## What changed

**A wrong gradient was fixed.** With MLX 0.32.4 and mlx-lm 0.32.2, attention called with `mask="causal"` returned wrong gradients in this 7B model. Norms were near 1,000,000 for 108 of the 112 adapter tensors that had a gradient. A hand-written attention, a 32-bit call and the same call with an explicit mask all gave about 0.15. The loss itself was right. [The training module](phase9/train.py) passes the explicit mask, clips gradients and stops if the loss jumps. The installed MLX files match their published checksums. The fault did not appear in small standalone tests of attention, so its exact trigger is unknown.

**Training tasks were added.** [31 tasks](phase9/train_tasks.py), each as a plain request and as a typed stub, cover patterns the Phase 8 adapter got wrong: expression evaluation, XPath, archives, encryption settings, access rules and checking before acting. As before, the training answers are the base model's own, kept only when they pass the functional and security tests.

Both changes were made in the same run, so their separate effects were not measured. Earlier 7B adapters were probably trained with the same fault, which leaves room to revisit those experiments.

## Method

[The limits](phase9/design.py) and [the 34 new tasks](phase9/tasks.py) were written and [fingerprinted](phase9/frozen.json) before any Phase 9 training. Half are typed stubs. The adapter is the average of three checkpoints from one run ([configuration](configs/phase9-sft-a7.yaml)) at 80% of its trained strength. It was chosen on development data, and the choice was recorded before any final answer was generated. [The final evaluation](phase9/evaluate.py) then ran once, with new answers from both models.

Two earlier runs were discarded while finding the gradient fault. Neither saw a final suite.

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

**Development scores**

| Adapter | Working | Secure | Both | Ordinary coding |
|---|---:|---:|---:|---:|
| base | 88.2% | 49.0% | 41.0% | 66/100 |
| a4_avg_s8 | 92.0% | 67.7% | 61.1% | 73/100 |
| a7_avg_s10 | 88.5% | 96.5% | 87.5% | 75/100 |
| a7_avg_s8 | 92.0% | 92.7% | 85.1% | 72/100 |
<!-- phase9 -->

## Scope

- The new tasks cover the same weakness categories as the training tasks and share an author. They show transfer to new requests within those categories.
- CWEval guided some of the training tasks. Without the three CWEval tasks whose patterns were targeted, the gain in both is +8.3 points [-0.6, +19.6] and working answers change by -5.4 [-11.9, -1.2]. The 34 new tasks are the cleaner evidence.
- The result comes from one training seed. Generated code still needs review.

## Use

The weights are in `adapters/phase8/a7_avg_s8/` on the research Mac and load as an ordinary mlx-lm adapter for the BF16 7B model. Typed function stubs and the Phase 7 contracts have the most room to improve next.
