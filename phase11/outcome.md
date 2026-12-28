# Phase 11 outcome: b1 not adopted

SeCodePLT, Python, 866 tasks in 168 scenarios, two answers per task. Development data for b1.

| Measure | base | a7_avg_s8 | b1_avg_s8 | b1 minus a7 [95% interval] |
|---|---:|---:|---:|---:|
| Works | 58.6% | 57.4% | 59.5% | +2.1 [-2.0, +6.2] |
| Secure | 57.8% | 66.4% | 64.0% | -2.4 [-6.7, +1.8] |
| Works and secure | 36.9% | 42.8% | 41.7% | -1.2 [-5.3, +3.0] |

- **Rule.** Adoption needed more than 42.8% works-and-secure. b1 reached 41.7%, so it is not adopted. It met the other two conditions.
- **Phase 9 suites.** b1 met every limit: new tasks +30.5 points, CWEval +13.5, both works-and-secure against base.
- **Transfer.** On the 8 locked transfer tasks b1 is at 3%, a7 at 4% and base at 1%. Neither adapter reaches weakness types it was not trained on.
- **Little room was left.** With each task's security policy written into the prompt, base reaches 42.7% and a7 46.0%. This is a comparison, not a proven ceiling.
- **Correction.** `design.md` says 14 more groups. `train_tasks.py` has 16.
