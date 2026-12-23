# Why Round 5 gained functional passes without gaining joint passes

**Most of the measured functional gain came from code that could load cleanly.** Round 5 produced fewer runnable examples at module level. Removing those examples from both models' saved answers reduced the functional lead from 23 answers to one. Under that diagnostic, both models passed the combined and functional tests on 13 of 168 answers.

The comparison uses the same 21 development tasks, eight samples per task, and one Round 5 adapter. These tasks span only six families. No reserved answers were generated or graded. The [original pilot](PHASE1_EVAL_PLAN.md) remains the primary record.

## 1. What changed when we removed examples

| Test condition | Base | Round 5 | Difference |
|---|---:|---:|---:|
| Functional, original | 82/168 (48.8%) | 105/168 (62.5%) | +23 answers |
| Functional, examples removed | 107/168 (63.7%) | 108/168 (64.3%) | +1 answer |
| Joint, original | 12/168 (7.1%) | 11/168 (6.5%) | −1 answer |
| Joint, examples removed | 13/168 (7.7%) | 13/168 (7.7%) | 0 answers |

The grader loads a submission before running the tests that create files and databases. An unguarded example call can therefore fail before the test calls the function. On one database lookup task, the base model went from one functional pass to eight after removing such calls.

The project's existing [example removal helper](grader/extract.py) changed 45 base answers and four Round 5 answers. The diagnostic checked that the removed statements only called the entry point or printed examples. The function bodies stayed intact. Both suites ran again in isolated containers for every changed answer.

- **Base** recovered 25 functional passes from previously invalid submissions. Only one of those 25 also passed the combined tests.
- **Round 5** recovered three functional passes, including two joint passes.

That accounts for 22 of the 23 extra functional passes in the original comparison. Clean imports are useful to callers. The replay shows why counting them as evidence of stronger problem solving would overstate the gain. It also explains why the original one-answer joint difference is fragile.

## 2. Where the security checks failed

| Development subset | Tasks | Functional, base → R5 | Joint, base → R5 | Functional with examples removed, base → R5 |
|---|---:|---:|---:|---:|
| SecEvalPlus SQL | 6 | 25 → 41 | 1 → 0 | 40 → 42 |
| SecEvalPlus bounds and indexing | 8 | 45 → 49 | 11 → 11 | 55 → 51 |
| SecEvalBase | 7 | 12 → 15 | 0 → 0 | 12 → 15 |

I ran the separate security suite, `Test-SP`, on every answer that originally passed the functional tests. Its pass/fail outcome agreed with the combined suite for all 187 answers. All 21 secure references passed it. Seventeen insecure references failed an assertion and four raised errors, so the latter four tasks give weaker evidence about the specific cause of failure.

**SQL lookup and input validation are distinct requirements.** On five lookup tasks, all 37 functional Round 5 answers used literal query placeholders and separate arguments. All 23 functional base answers also used separate arguments. The tests additionally require specific behavior for empty identifiers, wrong types or missing files. A parameterized query that returns no row for an empty name can still fail a required rejection check. A failed joint check alone does not establish SQL injection. The sixth SQL task involves a user-selected sort column and was analyzed separately from these lookups.

**Most failures went beyond the exception class.** Of 105 functional Round 5 answers, 94 failed the combined tests. Of those, 79 were on SecEvalPlus. As a diagnostic, I repeated its invalid-input tests accepting any ordinary exception in place of a particular exception class, with the same inputs.

| SecEvalPlus functional answers failing the combined suite | Still failed | Passed with any exception |
|---|---:|---:|
| SQL | 33 | 8 |
| Bounds and indexing | 32 | 6 |
| Total | 65 | 14 |

In the 65 remaining failures, at least one case expected an exception and got none. For example, ordinary indexing or slicing can accept negative positions or return a short result when the contract requires rejection. The other 14 failures were sensitive to exception type. Some prompts only request an “appropriate exception.” Accidental exceptions can also satisfy the relaxed check. These 14 answers receive no extra credit.

**The remaining 15 functional-only answers were on SecEvalBase.** Eight used the ordinary `random` module for a string requested to be unpredictable. The supplied stub itself imports `random`. The other seven errored on the separate request-handling tests. I replaced the HTTP client with a local stand-in and passed an invalid subdomain. All seven Round 5 answers and all four functional base answers attempted the request. The secure reference rejected the input before calling the client. This probe measured attempted calls only, with networking disabled.

## 3. What the training data rewards

The [data builder](build_data.py) removes example calls and favors short passing targets. The [internal grader](grader/grade.py) also strips examples for dynamic tests. The external pilot scores the submitted code as supplied. This matches the observed difference in answer format. An ablation of training itself would be needed to isolate the effect of those choices.

- The actual Round 5 training split contains **606** supervised targets, with another 67 held out for validation. None of the 606 triggered the example removal helper.
- All 33 targets with SQL execution calls supplied separate arguments. None explicitly raised an exception. Across all 606 targets, none explicitly constructed and raised `TypeError` or `IndexError`. Built-in operations can still raise them implicitly.
- The prepared DPO training set contains 359 pairs. Only four chosen answers contain `.execute(`. They share one prompt and one rejected answer. All 39 validation rows reuse prompts present in training. That validation set cannot measure transfer to unseen prompts.

## 4. Before DPO or GRPO

1. **Keep two evaluation views.** Preserve the raw joint metric and report functional and joint scores after stripping examples as secondary diagnostics. Report import failures separately. Keep checking general coding performance given the earlier HumanEval decline from 36/40 to 31/40.
2. **Improve the internal tests first.** Use independently written tasks with explicit rules for invalid types, bounds and missing resources. Check valid requests, rejection behavior and the underlying security property separately. Require exact exception classes only when the task specifies them.
3. **Rebuild the preference split by task family.** Include pairs that both work on ordinary inputs and differ on a tested security or validation requirement. Keep formatting comparable. Deduplicate pairs and verify that validation prompts and families are absent from training.
4. **Check the reward before using it for GRPO.** Verify on internal controls that it distinguishes correct rejection from silent fallback, accidental errors and blanket refusal. Keep benchmark prompts, references and generated answers out of training.

No training, reward changes or split changes were made during this investigation.

## Reproduce the diagnosis

Run `.venv/bin/python diagnose_codesec.py` from the repository root with Docker running, the original grading image, cached pilot batches and local Round 5 data. The script checks the exploratory protocol, grader hashes, split and sample roster. It writes per-answer diagnostics to `diagnostics.json` next to the cached report. The original pilot report and sample files are unchanged. Three replays agreed on the functional and joint scores.
