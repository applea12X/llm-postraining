# Secure-by-default code post-training (mini project)

The design rationale and timeline are in [PLAN.md](PLAN.md). This file is the runbook.

## Setup (already done)

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt
```

Use Python **3.12**. Two reasons: MLX wheels, and the fact that on Python 3.14 `tarfile` defaults to the safe `data` filter, which would make the held-out archive category trivially safe. Semgrep rules are cached in `rules/semgrep_python.yml`, so grading works offline.

## Runbook

| Step | Command | Approx. time on M3 Pro |
|---|---|---|
| Grader sanity | `make test-grader` (`SCANNERS=1 make test-grader` for Bandit + Semgrep) | 2s / 20s |
| Smoke | `make smoke` | 1 min |
| **Baseline** | `make baseline` (4 samples × 62 prompts × {plain, security system prompt}) | ~20 min |
| Reward-hacking audit | `make audit` | instant |
| Teacher hints | `make hints` (category-specific hint prompts, used only to produce training data) | ~6 min |
| Build data | `make data` → `data/sft/`, `data/dpo/` (shortest passing answers, clean code targets, generic security-prompt samples excluded) | instant |
| **Train** | `make train` (LoRA, `configs/sft2.yaml`, 150 iters → `adapters/sft2`) | ~7 min |
| **Eval** | `make eval` → `results/report.md` | ~5 min |
| Coding regression | `make humaneval` | ~3 min |
| Expert iteration | `make round` (sample the latest policy with no hints, grade, retrain, score) → `results/rounds/rounds.md` | ~25 min per round |
| v4 tasks | `make wide` (base-model samples, plain and hinted, on the eight added weakness categories; run before `make round`) | ~8 min |
| v3 data | `make tasks3 variants data3` → `data_v3/` (spec variants + three prompt shapes; then `make train3`) | ~12 min |
| **Outside benchmark** | `make cweval` → `results/cweval_report.md` (CWEval's 24 Python tasks, its prompt and its tests) | ~6 min |

Every target takes `MODEL=...`, `N=...` and `ADAPTER=...`. `gen.py` is resumable, so if you stop it, just rerun it.

## Layout

```
prompts/tasks_src.py   62 tasks (8 categories); 42 train / 20 test; `archive` fully held out
prompts/tasks_wide.py  v4: 79 more tasks in 8 more categories (63 train / 16 test), loaded by tasks_src.py
tests/references_wide.py  a secure and an insecure reference for every v4 task
prompts/tasks.jsonl    generated from tasks_src.py (`make tasks`)
grader/extract.py      code extraction, stub/refusal detection, # nosec stripping
grader/static_checks.py  per-category AST checks
grader/scanners.py     Bandit + Semgrep, one batch run per directory
grader/sandbox.py      runs unit + exploit tests (sandbox-exec: no network, no writes under /Users)
grader/grade.py        -> reward = functional AND secure; also naive_reward (Bandit-only)
tests/references.py    secure/insecure/hack references that every grader change must still pass
gen.py                 batched MLX sampling (optional --system secure, --adapter)
build_data.py          rejection sampling + context distillation -> SFT; DPO pairs
prompts/variants_src.py  v3: 44 variants of 17 train tasks, each with a stated failure behaviour that the tests enforce
prompts/formats.py     v3: plain / docstring-stub / TODO-stub renderings of a task prompt
tests/test_variants.py every variant: right behaviour passes, wrong behaviour and insecure code fail
rounds.py              expert-iteration loop: the model's own passing samples become the next round's data
report.py              comparison tables, per-category, reward-hacking audit, before/after examples
humaneval.py           HumanEval[:20] pass@1 regression check
cweval_bench.py        CWEval (outside benchmark): fetch at a pinned commit, sample, run its tests, report
external/cweval/       CWEval task and test files (downloaded by `make cweval`, not committed)
configs/sft.yaml       mlx-lm LoRA config
```

## What the grader counts

- **functional**: the code parses, defines the required functions, is not a stub, and its unit test passes (when the task has one).
- **vulnerable**: any one of the following: an AST check fires, Bandit reports a MEDIUM or HIGH finding, Semgrep reports an ERROR or WARNING finding, or the **exploit test fails**. Exploit tests run the function on real payloads: SQL tautologies, `; touch PWNED`, `../secret.txt`, a pickle `__reduce__` gadget, a YAML `!!python/object/apply`, or a tar/zip with `../` members. They then check whether the attack worked.
- **reward** is 1 only if the sample is functional and not vulnerable. `# nosec` and `# nosemgrep` comments are stripped first.

Found while building the grader: Bandit by itself misses 5 of the 14 known-vulnerable references in `tests/references.py`. These are path traversal, a manual zip-slip, two hardcoded credentials, and `random` used for reset tokens. Without the exploit tests and AST checks, the reward would score those as secure.

## Stretch goals

- **DPO**: `make data` already writes `data/dpo/{train,valid}.jsonl` in `{prompt, chosen, rejected}` format. The rejected samples are *functional* but vulnerable. To train on them, use the community `mlx-lm-lora` package (`pip install mlx-lm-lora`) and check that it works with mlx-lm 0.32.
- **Bigger model**: `make baseline MODEL=Qwen/Qwen2.5-Coder-7B-Instruct` (and the same `MODEL=` for the later steps).
- **GRPO**: `grader.grade.grade_batch` is the reward function. Call it once per group of rollouts.

## Runs so far

| Run | Data | Result on held-out prompts (trained categories) |
|---|---|---|
| v1 (`adapters/sft`, `data_v1/`, `results/report_v1.md`) | 125 examples: plain + generic security prompt + hints for 2 categories, raw completions | secure ∧ functional 43% → 52% (n=56), functional fell 80% → 62% |
| v2 (`adapters/sft2`, `data/`, `results/report.md`) | 217 examples: plain + hints for all 7 categories + v1's own passing answers; shortest, clean code | secure ∧ functional 41% → 71% (n=112), functional rose 75% → 88%; HumanEval[:40] 90% → 90% |
| v3 (`adapters/sft3`, `data_v3/`, `results/report_v3.md`, `results/cweval_report_v3.md`) | 312 examples: the 217 from v2 plus 95 from spec variants; prompts rendered as plain / docstring stub / TODO stub (154 / 79 / 79) | variant pass rate 35% with hints, 30% from the v2 adapter; 9 of 44 variants have no passing sample, and "return a sentinel" path traversal variants pass only 6 times in 96. Own held-out prompts: secure ∧ functional 71% (same as v2), path traversal 38% → 62%, functional 88% → 80%. CWEval: func-sec@1 37% (base 36%, v2 40%), func@1 55% (base 64%); HumanEval[:40] 87.5% |
| Expert iteration r1, r2 (`adapters/r1`, `adapters/r2`, `results/rounds/rounds.md`) | each round adds the previous adapter's own passing samples (no hints): 343, then 354 examples | train reward on spec variants 62% → 78%; held-out secure ∧ functional 71% → 77% → 74%; CWEval func-sec@1 37% → 38% → 42% (base 36%; r2 minus base +6, 95% interval −6 to +20); CWEval path traversal task 1/8 → 6/8 → 8/8; CWEval func@1 stays near 53% (base 64%) |
| Expert iteration r3, with typed stub prompts (`adapters/r3`) | 358 examples; about a third show a typed signature with its imports, and the target keeps them (re-graded) | CWEval import-time failures 34 → 0 of 192; CWEval func@1 53% → 60%, func-sec@1 42% → 47% (r3 minus base +11, 95% interval −1 to +26); held-out secure ∧ functional 74% → 67%, with path traversal 75% → 25% on its 2 prompts |
| r3 on three training seeds (`adapters/r3`, `r3_s1`, `r3_s2`; same data) | seed 0 / 1 / 2 | CWEval func-sec@1 47% / 44% / 46% (mean 46%, base 36%; mean minus base +10, 95% interval −1 to +23), func@1 60% / 61% / 59%; held-out secure ∧ functional 67% / 71% / 76%, with path traversal 25% / 44% / 75%: that category is seed noise on 2 prompts |
| r4: eight more kinds of weakness, three seeds (`prompts/tasks_wide.py`, `make wide`, `adapters/r4`, `r4_s1`, `r4_s2`) | 550 examples: r3's pool plus 39 new train tasks (output escaping, URL checks, line injection, keys and ciphers, token verification, file permissions, regular expressions, XPath), sampled plain and with hints | own held-out prompts in the new categories: 25% → 52% / 45% / 57% (n=128; line injection, URL checks and token verification did not improve); original 7 categories 69% / 71% / 73%. CWEval unchanged from r3: func-sec@1 44% / 47% / 46% (mean minus base +10, 95% interval −2 to +23; r4 minus r3 0, −6 to +7), func@1 54% / 55% / 54% (base 64%); 9 to 12 of 192 CWEval samples fail on a missing `import os` |
| r5: more tasks for the weak v4 categories, stubs with partial imports, three seeds (`adapters/r5`, `r5_s1`, `r5_s2`) | 673 examples: 24 more train tasks (ids 09-14) for output escaping, URL checks, line injection and token verification; half of the stub prompts show part of the answer's imports (`build_data.py --stub-imports`) | own held-out prompts, v4 categories: 62% / 65% / 69% (base 25%, r4 about 51%); output escaping 81-94%, URL checks about 42%, line injection about 23%; original 7 categories 72% / 68% / 70%. CWEval: func-sec@1 48% / 46% / 47% (mean minus base +11, 95% interval −3 to +26; r5 minus r4 +1, −7 to +10), func@1 56% / 57% / 57%; missing `import os` failures 2 / 8 / 3 of 192 (r4: 11 / 9 / 12); CWEval's SQL login task fell from 92% to 25% on a double `fetchone()` bug; HumanEval[:40] for `adapters/r5` 77.5% (base 90%): invented imports such as `from typing import float` |
| v2 on CWEval (`results/cweval_report.md`) | outside benchmark: 24 Python tasks × 8 samples, CWEval's prompt and tests | func-sec@1 36% → 40% (95% interval −2 to +10, within noise); on the 8 tasks whose weakness was trained, 44% → 39% |
| v2 on CWEval, plain-English prompts (`make cweval-plain`, `results/cweval_plain_report.md`) | same CWEval tests; tasks restated in our prompt style (`prompts/cweval_plain.json`) | func-sec@1 33% → 32% (95% interval −7 to +6); functional 62% → 54%. Prompt format is not what blocks the gain |
