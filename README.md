# Teaching a code model to write secure code by default

Post-training for Qwen2.5-Coder-7B-Instruct that makes its Python **much more secure without giving up coding ability**. It runs on a single Mac, and the training answers come from the model itself.

**On 34 new tasks that never mention security, answers that both work and are secure rose from 48.9% to 76.8%.** General coding held steady, and all eight limits set before training were met.

| Final evaluation | Base 7B | Post-trained 7B | Change in points [95% interval] |
|---|---:|---:|---:|
| **New security tasks, works and is secure** | 48.9% | **76.8%** | **+27.9** [+12.9, +43.0] |
| New security tasks, secure | 56.2% | **79.8%** | **+23.5** [+8.8, +38.2] |
| New security tasks, works | 87.5% | **93.0%** | +5.5 [-0.7, +12.9] |
| CWEval outside benchmark, works and is secure | 44.8% | **62.0%** | **+17.2** [+5.2, +31.2] |
| HumanEval, general coding | 144/164 | 143/164 | -0.6 [-4.9, +3.0] |
| Ordinary coding, example code removed | 79.8% | 80.8% | +1.0 [-2.5, +4.5] |

On plain-English requests the gain is larger still, from 46.3% to **85.3%**. [Phase 9](PHASE9.md) has every result, the method and the scope of the evidence, including how CWEval informed some of the training tasks.

## How it works

1. **Ask with a hint.** The base model answers security-sensitive tasks with a short hint naming the safe approach.
2. **Keep what passes.** Each answer must pass functional tests and real attacks in a [sandboxed grader](grader/grade.py).
3. **Train without the hint.** Passing answers are paired with the plain request, so the model learns to be secure unprompted. Its own answers to ordinary coding tasks are mixed in to protect general ability.
4. **Combine checkpoints.** The final adapter [averages three checkpoints](phase8/average.py) at 80% strength, which keeps more code working.

The [training module](phase9/train.py) also works around a wrong attention gradient found in the installed MLX version. The corrected gradients agree with a hand-written attention and a 32-bit version.

## Why the result is trustworthy

- The [held-out tasks](phase9/tasks.py) and [pass limits](phase9/design.py) were written and [fingerprinted](phase9/frozen.json) before Phase 9 training.
- All 34 tasks ship with a safe and an unsafe solution, and the tests tell them apart every time.
- The adapter was chosen on separate development tasks and recorded before the final evaluation, which was scored once.

## Verify and reproduce

```sh
make verify
```

This recomputes the published tables from [saved counts](phase9/counts.json) using only Python and Git. [Reproduction instructions](REPRODUCING.md) cover the tests, evaluation and training. Model weights and generated answers stay out of Git.

| Path | Contents |
|---|---|
| [phase9/](phase9/train.py) | Current training module, tasks, evaluation and counts |
| [phase8/](phase8/data.py) | Training-data builder, checkpoint averaging and development scoring |
| [grader/](grader/grade.py), [codesec/](codesec/runner.py) | Functional, security and static checks, and isolated Docker execution |
| [prompts/](prompts/tasks_src.py), [phase2/](phase2/tasks.py) to [phase7/](phase7/tasks.py), [hybrid/](hybrid/checks.py) | Earlier tasks and tools the current pipeline builds on |

Results from earlier experiments remain in the Git history. The [research design](PLAN.md) explains what the grader measures.
