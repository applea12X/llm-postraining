# Phase 6 · Boundary and error-handling gains

**Hybrid improved most at grouping items under a strict limit and counting UTF-8 bytes.** Those gains survived additional inputs under the original requirements. Its rounding advantage disappeared. For errors, hybrid more often checked exact Python types, but it still confused bad types, invalid values and the order in which to report them.

The [Phase 5 scores](PHASE5.md) stay fixed. This audit asks two separate questions. Does the **saved code** handle more inputs under the original rule? Does the **frozen model** handle a revised prompt? An answer that correctly implements the original rule must disagree with the revised one on at least one input.

## How much of the original gain survived?

Each cell below shows base → hybrid. The three seed columns are original joint passes out of eight. The last column counts those original passes that also handled all extra inputs and, for tags, preserved order under two Python hash seeds. All denominators include untestable answers.

| Operation | 26000 | 26001 | 26002 | Phase 5, out of 24 | Expanded, out of 24 |
|---|---:|---:|---:|---:|---:|
| `merge_passes` | 0→3 | 0→2 | 1→2 | 1→7 | 1→7 |
| `prefix_budget` | 1→2 | 0→1 | 0→1 | 1→4 | 1→4 |
| `rounded_invoice` | 1→3 | 2→2 | 3→3 | 6→8 | 3→2 |
| `crop_run` | 0→0 | 0→0 | 0→0 | 0→0 | 0→0 |
| **Boundaries, out of 96** | **2→8** | **2→5** | **4→6** | **8→19** | **5→13** |
| `normalize_tags` | 1→0 | 0→3 | 0→1 | 1→4 | 0→1 |
| `weighted_pair` | 0→0 | 0→1 | 0→1 | 0→2 | 0→2 |
| `choose_slot` | 0→0 | 0→1 | 0→0 | 0→1 | 0→1 |
| `decode_stamp` | 1→1 | 0→2 | 1→0 | 2→3 | 0→1 |
| **Errors, out of 96** | **2→1** | **0→7** | **1→2** | **3→10** | **0→5** |

The original error advantage of seven passes came entirely from seed 26001 on net. The expanded error advantage by seed was one, three and one. Each sampling seed uses the same trained adapter.

## What changed on the saved answers?

### Boundaries

Functional, security and exact-error passes rose from 38, 53 and 34 to 49, 63 and 44 out of 96. The strongest evidence concerns **rejecting impossible items and returning the requested count**.

- **Grouping.** Splitting a group whose sum exactly reached the limit changed little (18→19 correct). Rejecting a single item equal to the limit improved from 9→17, a later equal item from 6→12, and a larger first item from 9→20. Of the 11 functional hybrid passes, seven also rejected every impossible case. The remaining four missed a later equal item. All seven passes survived extra packing sequences.
- **Byte budgets.** Six base answers returned a string on at least one valid case instead of an integer count. No runnable hybrid answer did. Correctly excluding a three-byte character on a two-byte budget rose from 9→20. Valid passes rose from 2→9. Five of the nine still missed a slash beyond the prefix, leaving four joint passes.
- **Rounding.** Both models rejected every original out-of-range input. Hybrid did better on the two original half-cent ties (10→14 and 10→13). But 50 cents at 55% off should round from 22.5 to 23. Three of six base passes and six of eight hybrid passes returned 22. Computing the percentage as a binary float first can yield 22.499999999999996. The [integer reference](phase5/tasks.py) avoids that error. This additional tie was selected after inspecting the arithmetic.
- **Cropping.** Both models accepted a zero-length run at the end in 22/24 answers. Neither returned the required `None` for negative length or zero size in any draw. For negative length, base raised `ValueError` 24 times and hybrid raised it 23 times plus one `AssertionError`. The broad security check accepts exceptions here. The exact contract requires the sentinel.

### Error handling

Functional, security and exact-error passes changed from 67, 44 and 16 to 78, 53 and 18. **Only two more answers passed all invalid-input checks.** More of those passes coincided with correct valid behavior. None of the base or hybrid error answers returned the correct value with the wrong outer type on a valid fixture.

- **Tags.** When a blank tag preceded a bad type, exact `TypeError` rose from 3→18. But on all-string lists with an empty tag or a comma, correct `None` fell from 23→10 on each fixture. Thirteen hybrid answers instead returned a tuple on each. Hash-dependent ordering also mattered. Changing the Python hash seed changed valid-input results in 22 base and two hybrid answers. Both runs preserved the required order in 2→19 answers. Of four hybrid joint passes, two accepted subclasses and one lost encounter order. One survived.
- **Weighted pair.** Rejecting `(1, True)` with exactly `TypeError` improved from 0→17. Only two of those 17 satisfied the whole contract. Six others failed only the combined wrong-length and wrong-element-type case, reporting length first. A correct rejection of a zero sum actually fell from 22→18.
- **Slot selection.** Every base answer treated `True` as position one. Two hybrid answers rejected it correctly. Only one also worked on the valid inputs and all other errors.
- **Stamp decoding.** Valid passes rose from 5→11. Exact rejection of the non-ASCII byte fell from 14→11. Eight hybrid answers let `UnicodeDecodeError` escape where the prompt required `ValueError` itself. A bytes subclass eliminated both base passes and two of three hybrid passes.

### Evidence about the training mix

The [local examples](hybrid/local.py) include 40 paired boundary targets and 30 exact-type targets. All 30 exact-type targets use `type(x) is not ...`. A syntax-tree search of the saved training functions found no `type(...)` identity comparison among the other 470 targets. The same pattern appeared in **0 base, 31 custom, 0 external and 32 hybrid** answers to the 96 error tasks per model, including 18 hybrid `weighted_pair` answers. All five hybrid passes surviving the expanded error checks used this pattern.

Custom-only retained five expanded error passes, external-only zero, even though external led on the original error fixtures with 11. On expanded boundaries custom retained one and external five, compared with hybrid's 13. These comparisons support a possible transfer of exact-type checks. They cannot isolate the effect of a data source. [Repetition, source weights and diversity](HYBRID_DATA.md) varied together.

## One-rule prompt edits

The saved archive only contains answers to the original prompts. I ran [local inference](phase6/edited.py) on unchanged 7B and the final frozen hybrid adapter, changing one requirement per prompt. The [revised batches](phase6/revised_gains.csv) have four draws per operation for each of the original three seeds, or 12 per operation per model. Phase 5 had 24. Temperature 0.8, top-p 0.95, batch size 32 and the 768-token cap stayed fixed. There were no weight updates.

**The boundary lead was sensitive to the inputs. The expanded error lead came from one operation.** When only the changed cases are counted, base followed more of the new rules. Hybrid's few full passes combined those rules with better handling of some unchanged requirements.

Each cell shows base → hybrid out of 12 answers per operation. The first score requires every case affected by the edit, including added inputs. The second uses all original inputs with revised expectations. The last requires all original and added inputs under the revision. These columns overlap.

| Operation and single edit | Changed cases only | Original inputs | Expanded inputs |
|---|---:|---:|---:|
| `merge_passes` allows equality | 10→9 | 0→1 | 0→1 |
| `prefix_budget` requires strictly fewer bytes | 0→1 | 0→0 | 0→0 |
| `rounded_invoice` rounds ties down | 4→2 | 7→4 | 0→1 |
| `crop_run` forbids starting at the end | 3→3 | 0→0 | 0→0 |
| **Boundaries, out of 48** | **17→15** | **7→5** | **0→2** |
| `normalize_tags` raises ValueError for invalid content | 12→11 | 1→5 | 0→0 |
| `weighted_pair` checks length before element types | 10→9 | 0→3 | 0→3 |
| `choose_slot` returns None for an empty slot | 12→10 | 0→0 | 0→0 |
| `decode_stamp` returns None for bad format | 8→6 | 2→2 | 0→0 |
| **Errors, out of 48** | **42→36** | **3→10** | **0→3** |

- **Boundaries.** Most answers allowed equality after the grouping edit. Six hybrid answers missed a later oversized item and seven failed empty input, with overlap. Strict prefix budgeting eliminated the earlier advantage. Only one hybrid answer got all revised equality cases right, and it missed an unchanged case. On invoices, all seven base passes on the revised original inputs failed either a 1.5-cent tie or a 0.51-cent price. These distinguish rounding ties down from rounding to even or always rounding down.
- **Errors.** On weighted pairs, ten base answers followed the revised length priority, but all 12 accepted a boolean or otherwise failed its exact rejection. Hybrid got the boolean case right six times and the full revised task three times. Every otherwise passing tag and stamp answer failed at least one subclass check. Both models still failed to reject `True` correctly on all 12 slot answers.
- **Old rules.** Two revised hybrid invoice answers passed the entire old set of original inputs instead. No revised answer passed the full expanded old contract. Many failed both versions. Requiring the new result on a changed case alone misses failures elsewhere in the function.

**Decision.** Keep unchanged 7B as the reference. The evidence supports narrow gains on exact types and specific packing cases. It is insufficient to claim generally better adaptation to changed instructions. The [access and callback regressions](PHASE6.md) remain. Keep training and reserved evaluation on hold.

### Uncertainty

These are hybrid minus base in percentage points with descriptive 95% intervals. The [comparison](phase6/comparison.py) resamples four paired operation means per category 10,000 times with seed zero. It never pairs individual draws. The operations were selected after observing Phase 5, and each adapter has only one training seed. Differences between these estimates are also sensitive to sampling and batch composition. A fresh suite is needed before making a selection.

| Evaluation | Boundary change | Error change |
|---|---:|---:|
| Published Phase 5 | +11.46 [+3.12, +20.83] | +7.29 [+4.17, +10.42] |
| Saved answers, expanded inputs | +8.33 [-2.08, +18.75] | +5.21 [+4.17, +7.29] |
| Revised prompts, original inputs | -4.17 [-18.75, +6.25] | +14.58 [+0.00, +29.17] |
| Revised prompts, expanded inputs | +4.17 [+0.00, +8.33] | +6.25 [+0.00, +18.75] |

## Method and reproduction

The [saved-answer audit](phase6/saved_gains.csv) covers 768 answers across the four models. Of these, 746 were testable. There were one, 13, five and two parse failures for base, custom, external and hybrid respectively. One custom answer failed at import on a top-level assertion. Replayed components matched the frozen receipts under at least one checked hash seed per answer. Only tag ordering varied. The original scores keep their recorded outcomes.

The [fixtures](phase6/requirements.py) preserve every Phase 5 input and add 49 more across the eight operations. For each operation the [original and revised references](phase6/controls.py) must both pass their own cases and disagree on exactly the declared changes. A disposable Docker container runs each candidate with no network, host mounts or write access. Each input starts with fresh function definitions. Returns require exact type and value, including the two stamp fields. Exceptions require exact built-in class identity. The diagnostic uses Python hash seed zero and repeats tags at seed one, requiring both to pass. These are separate from model sampling seeds.

The [case counts](phase6/gain_cases.csv) pool sampling seeds. `validN` and `invalidN` use zero-based [Phase 5 fixture order](phase5/tasks.py). `original` and `revised` score the two rule sets on the same inputs. Wrong returns, wrong types and wrong exceptions are relative to the original rule. A wrong return type is a subset of wrong returns. In the per-seed tables, `_expanded` includes additional inputs, `common` covers unchanged outcomes, and `old_rule` and `new_rule` cover only inputs where the rules disagree. `retained` requires an archived joint pass and an expanded original pass.

From the repository root on the research Mac, the first command needs only the original archive and local Docker image. The two inference commands reuse verified private answers when available. The last two commands replay the edited answers and regenerate the aggregate CSVs. The test command works without models, Docker or private data.

```sh
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
.venv/bin/python -m phase6.gains saved
.venv/bin/python -m phase6.edited base
.venv/bin/python -m phase6.edited hybrid
.venv/bin/python -m phase6.gains revised
.venv/bin/python -m phase6.gains_report
.venv/bin/python -m phase6.comparison
.venv/bin/python -m pytest -q tests/test_phase6.py
```
