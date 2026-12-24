# Phase 3 · Preparing 7B supervision

**Default Qwen2.5-Coder-7B-Instruct is the primary model.** Frozen 1.5B contract SFT remains the smaller control. The [model checks](phase3/checks.py) resolve the same BF16 revisions used in Phase 2 and verify the published adapter against its training manifest. The primary model has no adapter and uses the default chat template. Earlier experiments retain their original defaults.

This phase diagnoses failures and prepares data. No optimizer ran. The checks below measure the input signal for a future run. The next comparison will need fresh evaluation families.

## What the saved answers revealed

The [diagnostic](phase3/audit.py) checked the nine 7B batches against their original receipts and the [Phase 2 counts](phase2/family_counts.csv). It replayed every invalid case, continuing past failed assertions, with a fresh call trace for each case. Five answers failed to import. That leaves 1,147 replayable answers out of 1,152. Official Phase 2 scores still count the import failures.

| Per-answer observation | Default 7B | Generic prompt | Targeted prompt |
|---|---:|---:|---:|
| Replayed | 382/384 | 382/384 | 383/384 |
| Made a callback on invalid input | 48/96 | 46/96 | 44/96 |
| Did so despite correct error behavior | 19/96 | 31/96 | 26/96 |
| Did so despite correct errors **and** valid behavior | 13/96 | 29/96 | 25/96 |
| Raised the wrong exception class at least once | 53 | 57 | 50 |
| Raised instead of returning a required sentinel | 12 | 20 | 28 |
| Produced a non-None result on an invalid boundary case | 39/96 | 36/96 | 37/96 |

Rows can overlap. The callback rows are nested. Their denominators are the 96 callback submissions per condition. The boundary row refers to the 96 boundary submissions. The two exception counts span all replayable submissions. The prompt comparison is descriptive. The cases are repeated draws on a small local suite.

### Why the training examples changed

1. **Validate before execution.** In the default condition, 23 of 24 pair-dispatch answers and 22 of 24 tag-announcement answers called a callback on at least one invalid request. A function can emit an earlier valid item before discovering an invalid suffix. Even checking the final exception and the successful path together would have missed 13 callback failures. The new examples require an empty trace on every rejected batch and ordered, exact calls on success.
2. **Separate type, domain and failure behavior.** All 24 default answers for the base-four operation failed the invalid case containing a boolean. Checking the input container alone misses element types. Another recurring issue was treating a byte index like a character. The new tasks separate strict types from invalid sizes, ranges and formats. Each operation has a raising contract and a sentinel contract.
3. **Test both sides of boundaries.** On the 90-second lease task, 17 of 24 default answers mishandled a 91-second lease while the clock was inside it. The new suite pairs accepted endpoints with adjacent invalid cases, including byte budgets, interval overlap and partial blocks. Incorrectly rejecting valid work is a separate failure.

## Training material

The [new task definitions](phase3/tasks.py) cover 24 operations across three areas. Each area contributes six training and two validation operations. Both error policies, both prompt styles and all contrasts for one operation stay together. The overlap screen checks names, canonical code across splits and four-word similarity against 14,753 prior entries, including Phase 2 prompts and references. No matches reached the 0.70 Jaccard threshold. This check cannot rule out related concepts. Phase 2 informed task design and is no longer fresh evidence for evaluating this dataset.

| Area | Examples from training | What a control must catch |
|---|---|---|
| Validate before execution | Reserve stock, publish paths, queue ranges | Correct error after an earlier callback |
| Exact errors | Decode a byte price, convert a coordinate pair, count boolean votes | Wrong type exception, domain exception or sentinel |
| Boundaries | Bill started periods, compute remaining UTF-8 space, intersect time windows | Off-by-one result, relaxed range or valid endpoint rejected |

For example, a stock batch reserving three units of an item and then seven more reaches the allowed total of ten. It should send subtotals of three and ten. A batch reserving two and then nine exceeds the limit and must make **zero calls**, including for the first reservation. Both a raised error and a returned sentinel are tested under their respective prompts.

| Output | Train | Validation |
|---|---:|---:|
| Operation families | 18 | 6 |
| Distinct contracts | 36 | 12 |
| SFT messages | 72 | 24 |
| Preference pairs | 108 | 36 |

The SFT data includes plain and docstring prompts with the same verified answer. Every contract has three preference pairs covering a functional mistake, a safety violation and an incorrect error response. The 192 authored controls comprise one reference and three distinct counterexamples per contract. Valid answers must pass all checks. A rejected callback example must still pass valid and error behavior while failing the side-effect check.

## How default 7B handled the new training prompts

The [screen](phase3/screen.py) sampled four answers per training contract. It used temperature 0.8, top-p 0.95, a 768-token ceiling and six batches of 24 samples with seeds 24000–24005. The 12 validation contracts were excluded. These prompts were designed around observed mistakes. Scores describe training difficulty and cannot be compared directly with the Phase 2 evaluation.

| Training area | Joint passes | Failed valid behavior | Valid but failed safety | Valid and safe but wrong error |
|---|---:|---:|---:|---:|
| Batch validation | 0/48 | 25 | 23 | 0 |
| Exact errors and types | 16/48 | 7 | 25 | 0 |
| Boundaries | 23/48 | 10 | 14 | 1 |
| Total | 39/144 | 42 | 62 | 1 |

Failures are assigned to the first unmet requirement. An invalid return may fail both the safety check and the error check. The final column counts only answers that already passed the first two checks.

**The strongest training need was batch validation.** All 23 callback answers that handled valid input correctly still failed a safety check. In 29 of the 48 answers, a forbidden callback was the first failed safety assertion. Some implementations called the callback as they iterated and checked the next item only afterward. Others skipped an invalid item or emitted the same item twice. Train first on reference implementations that build an in-memory plan, reject the whole batch on error and only then invoke callbacks. With zero observed joint passes here, a binary relative reward would give no within-group learning signal for these particular draws.

**Preference selection.** Every preferred answer is a verified reference. The builder extracts code, removes top-level demonstrations and regrades qualifying 7B mistakes. It uses at most one sampled rejection per contract and failure type. The remaining contrasts use controlled changes to the reference. Of 108 training pairs, 29 use actual 7B mistakes (20 safety, eight functional, one error handling) and 79 use controlled alternatives. All validation pairs use controlled alternatives. A future evaluation should test whether lessons learned from these structured contrasts transfer to new operations.

## Reproduce the preparation

Use the [project environment](REPRODUCING.md) and the archived Phase 2 workspace. Local execution uses the project sandbox on macOS. Use only the controlled research inputs.

| Command | Action |
|---|---|
| `make phase3-audit` | Replay the archived 7B invalid calls and write private aggregate diagnostics |
| `make phase3-screen` | Check task separation and controls, then sample default 7B on training contracts only. Resume matching saved batches |
| `make phase3-data` | Regrade candidate mistakes, assemble examples and verify the final fenced code |
| `make phase3-check` | Reconstruct the expected files and check them against the existing dataset without sampling |

The private dataset is under `results/phase3/dataset/` with `sft/{train,valid}.jsonl`, `dpo/{train,valid}.jsonl` and `manifest.json`. The manifest records the model roles, source fingerprints, row origins and file digests. The [builder](phase3/prepare.py) refuses to replace a different dataset. This staging location preserves the frozen Phase 2 overlap corpus. A future external comparison must include these new training inputs in its own overlap screen. No reserved external tasks were used.
