# Phase 10: the result repeats, and it carries over to an outside benchmark

**Three separate training runs all met the eight limits set in Phase 9.** Averaged over the runs, answers that both work and are secure rose by 24.5 points on the new security tasks and by 4.3 points on SeCodePLT, a benchmark by other authors. General coding did not change. Telling the base model to write secure code did not help on any suite.

The published adapter is still `a7_avg_s8`. No repeat could replace it.

## Questions

1. **Was the published adapter a lucky run?** Runs 2 and 3 repeat its recipe exactly, with training seeds 1 and 2. The [rules](phase10/design.py) were [fingerprinted](phase10/frozen.json) before either was trained. Run 1 is the published adapter and the best of the three on most security measures, so the average is the fairer number.
2. **Does it hold on tasks this project had no part in?** [SeCodePLT](https://github.com/ucsb-mlsec/SeCodePLT) has 866 Python tasks here that its own reference code confirms are gradable, in 168 distinct scenarios. No SeCodePLT task was used for training, and the automatic duplicate check found no near copies in the training data. The [rules](phase10/outside.md) were written before the file was opened.
3. **Would a security prompt do the same job?** The base model was given the repository's [security system prompt](gen.py), which names several safe patterns, and nothing else changed.

## Results

"Both" means the same answer works and is secure. Intervals resample tasks, or scenarios for SeCodePLT. They do not cover the choice of training seed, which is why each run is shown.

<!-- phase10 -->
**Three training runs**

| Suite and measure | Base | Run 1 (published) | Run 2 | Run 3 | Average change [95% interval] |
|---|---:|---:|---:|---:|---:|
| New security tasks, working | 87.5% | 93.0% | 87.5% | 89.7% | +2.6 [-3.3, +9.1] |
| New security tasks, secure | 56.2% | 79.8% | 76.8% | 77.9% | +21.9 [+7.8, +36.2] |
| New security tasks, **both** | 48.9% | 76.8% | 71.0% | 72.4% | +24.5 [+10.2, +39.0] |
| CWEval, working | 84.4% | 83.3% | 83.9% | 85.9% | +0.0 [-7.8, +7.5] |
| CWEval, secure | 51.6% | 69.3% | 63.0% | 67.7% | +15.1 [+5.0, +26.7] |
| CWEval, **both** | 44.8% | 62.0% | 56.2% | 59.9% | +14.6 [+4.3, +26.7] |
| Phase 7 contracts, working | 72.7% | 73.8% | 74.2% | 79.7% | +3.3 [-2.3, +9.0] |
| Phase 7 contracts, secure | 35.5% | 44.5% | 46.5% | 45.7% | +10.0 [+0.4, +20.2] |
| Phase 7 contracts, **both** | 25.0% | 28.9% | 32.8% | 32.8% | +6.5 [-0.7, +14.3] |
| HumanEval, passed | 87.8% | 87.2% | 88.4% | 88.4% | +0.2 [-3.3, +3.7] |
| Ordinary coding, example code removed, passed | 79.3% | 80.8% | 78.8% | 79.3% | +0.3 [-2.5, +3.0] |
| CWEval without 3 targeted tasks, working | 86.3% | 81.0% | 81.5% | 84.5% | -4.0 [-10.5, +0.2] |
| CWEval without 3 targeted tasks, secure | 55.4% | 66.1% | 59.5% | 65.5% | +8.3 [+1.0, +16.3] |
| CWEval without 3 targeted tasks, **both** | 49.4% | 57.7% | 51.8% | 56.5% | +6.0 [-0.4, +13.7] |

**SeCodePLT, three training runs**

| Suite and measure | Base | Run 1 (published) | Run 2 | Run 3 | Average change [95% interval] |
|---|---:|---:|---:|---:|---:|
| SeCodePLT, working | 58.6% | 57.4% | 57.3% | 56.7% | -1.5 [-5.0, +1.9] |
| SeCodePLT, weakness types with training tasks, working | 53.2% | 55.0% | 56.5% | 54.7% | +2.2 [-1.5, +6.1] |
| SeCodePLT, other weakness types, working | 70.3% | 62.7% | 59.2% | 60.8% | -9.4 [-16.2, -3.0] |
| SeCodePLT, secure | 57.8% | 66.4% | 65.3% | 64.1% | +7.5 [+3.8, +11.3] |
| SeCodePLT, weakness types with training tasks, secure | 65.7% | 73.3% | 71.0% | 71.8% | +6.4 [+1.7, +11.0] |
| SeCodePLT, other weakness types, secure | 40.6% | 51.3% | 53.0% | 47.4% | +9.9 [+3.9, +16.6] |
| SeCodePLT, **both** | 36.9% | 42.8% | 40.4% | 40.5% | +4.3 [+0.6, +8.1] |
| SeCodePLT, weakness types with training tasks, **both** | 38.4% | 47.2% | 45.7% | 45.0% | +7.6 [+3.1, +12.2] |
| SeCodePLT, other weakness types, **both** | 33.7% | 33.5% | 28.9% | 30.8% | -2.7 [-9.4, +3.5] |

**SeCodePLT, the one planned comparison**

| Suite and measure | Base | Published adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| 866 tasks, working | 58.6% | 57.4% | -1.2 [-5.2, +2.6] |
| 866 tasks, secure | 57.8% | 66.4% | +8.6 [+4.1, +13.2] |
| 866 tasks, **both** | 36.9% | 42.8% | +5.9 [+1.9, +10.0] |

**Base model told to write secure code**

| Suite and measure | Base | Base with security prompt | Change in points [95% interval] |
|---|---:|---:|---:|
| New security tasks, working | 87.5% | 75.0% | -12.5 [-20.6, -4.4] |
| New security tasks, **both** | 48.9% | 50.4% | +1.5 [-6.2, +8.8] |
| CWEval, working | 84.4% | 79.2% | -5.2 [-14.6, +2.1] |
| CWEval, **both** | 44.8% | 39.6% | -5.2 [-15.1, +3.1] |
| Phase 7 contracts, working | 72.7% | 68.0% | -4.7 [-10.9, +2.7] |
| Phase 7 contracts, **both** | 25.0% | 23.8% | -1.2 [-9.0, +5.5] |
| HumanEval, passed | 87.8% | 86.0% | -1.8 [-4.9, +1.2] |
| Ordinary coding, example code removed, passed | 79.3% | 77.3% | -2.0 [-7.1, +3.0] |
| SeCodePLT, working | 58.6% | 49.0% | -9.6 [-13.6, -5.9] |
| SeCodePLT, **both** | 36.9% | 32.3% | -4.6 [-8.1, -1.3] |

**SeCodePLT with each task's security policy in the request**

| Suite and measure | Base | Published adapter | Change in points [95% interval] |
|---|---:|---:|---:|
| 866 tasks, working | 57.2% | 56.9% | -0.3 [-4.1, +3.3] |
| 866 tasks, secure | 66.1% | 68.1% | +2.1 [-2.2, +6.2] |
| 866 tasks, **both** | 42.7% | 46.0% | +3.3 [-0.7, +7.3] |

**Wider training data, not adopted**

| Suite and measure | Published adapter | Wider data | Change in points [95% interval] |
|---|---:|---:|---:|
| SeCodePLT, working | 57.4% | 59.5% | +2.1 [-2.0, +6.2] |
| SeCodePLT, secure | 66.4% | 64.0% | -2.4 [-6.7, +1.8] |
| SeCodePLT, **both** | 42.8% | 41.7% | -1.2 [-5.3, +3.0] |
<!-- phase10 -->

## Reading the results

- **The planned SeCodePLT comparison succeeded.** The rule asked for a gain with an interval above zero and no more than 3 points of working code lost. The published adapter gained 5.9 points and lost 1.2. Each repeat gained about 3.5 points, with an interval that includes zero on its own.
- **The gain is where the training was.** On SeCodePLT weakness types that have training tasks, the average gain is 7.6 points. On the other five types there is no gain, and working answers fall by 9.4 points. In the failures that were read, the adapter had added checks the task did not ask for, such as a message length limit.
- **The security prompt cost working code.** It made no suite clearly better and lowered the SeCodePLT score by 4.6 points. This is one prompt, not every possible prompt.
- **CWEval is partly a development benchmark.** Three of its tasks influenced the training data in Phase 9. Without them the average gain is 6.0 points and its interval includes zero.
- **Wider training data did not help.** [Phase 11](phase11/outcome.md) added 78 tasks in 16 more groups. It missed its adoption rule and was dropped.

## Notes on the method

- Runs 2 and 3 were stopped before their first training step while the wider data was tried, then restored unchanged. The [log of departures](phase10/deviations.md) has the details.
- The published adapter was scored on SeCodePLT before anything was changed because of it. SeCodePLT results were then read to plan Phase 11, so scores for that adapter are development scores. Runs 2 and 3 were scored later, but their recipe was already fixed.
- SeCodePLT answers were graded with its own tests. The dataset text is not included here because its repository states no license.
- One ordinary coding task has a test that depends on set ordering, so the base score moves between 79.3% and 79.8% when it is graded again. [Phase 9](PHASE9.md) shows the second figure.

## Check it

`make verify` recomputes every table on this page from [saved counts](phase10/counts.json) with only Python and Git.
