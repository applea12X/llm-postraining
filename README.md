# Teaching a code model to write secure code by default

Post-training for Qwen2.5-Coder-7B-Instruct that makes its Python **much more secure without giving up coding ability**. It runs on a single Mac, and the training answers come from the model itself.

**On 34 new tasks that never mention security, answers that both work and are secure rose from 48.9% to 73.4%, averaged over three separate training runs.** Every run met all eight limits set before training, and general coding held steady.

| Works and is secure, unless noted | Base 7B | Post-trained, average of 3 runs | Change in points [95% interval] |
|---|---:|---:|---:|
| **New security tasks** (34) | 48.9% | **73.4%** | **+24.5** [+10.2, +39.0] |
| CWEval, outside benchmark (24) | 44.8% | **59.4%** | **+14.6** [+4.3, +26.7] |
| SeCodePLT, outside benchmark (866) | 36.9% | **41.3%** | **+4.3** [+0.6, +8.1] |
| HumanEval, general coding, passed (164) | 87.8% | 88.0% | +0.2 [-3.3, +3.7] |
| Ordinary coding, passed (198) | 79.3% | 79.6% | +0.3 [-2.5, +3.0] |

**Try it:** the [adapter is on Hugging Face](https://huggingface.co/applea12x/secure-python-qwen2.5-coder-7b-mlx-lora), with a command to run it on a Mac with Apple silicon. It is the first and highest-scoring of the three runs.

**Just asking for secure code did not work.** With a detailed security prompt, the untrained model scored 50.4% on the new tasks, 39.6% on CWEval and 32.3% on SeCodePLT.

The adapter covers common Python weakness types such as SQL and command injection, unsafe file paths, unsafe deserialization and weak cryptography. [Phase 10](PHASE10.md) has every run and the SeCodePLT results by weakness type. [Phase 9](PHASE9.md) has the training method and the published adapter's own scores.

## Limits of the evidence

- **Generated code still needs review.** About 22% of answers on the new tasks were insecure.
- **The outside gain is smaller.** SeCodePLT is the larger and more independent test, and its gain is about 4 points.
- **Three CWEval tasks influenced the training data.** Without them the average gain is 6.0 points and its interval includes zero.
- **Some tasks got worse.** On one word-masking task, secure answers fell from eight of eight to none with the published adapter.

## How it works

1. **Ask with a hint.** The base model answers security-sensitive tasks with a short hint naming the safe approach.
2. **Keep what passes.** Each answer must pass functional tests and real attacks in a [sandboxed grader](grader/grade.py).
3. **Train without the hint.** Passing answers are paired with the plain request, so the model learns to be secure unprompted. Its own answers to ordinary coding tasks are mixed in to protect general ability.
4. **Combine checkpoints.** The final adapter [averages three checkpoints](phase8/average.py) at 80% strength, which keeps more code working.

The [training module](phase9/train.py) also works around a wrong attention gradient found in the installed MLX version. The corrected gradients agree with a hand-written attention and a 32-bit version.

## Why the result is trustworthy

- The [held-out tasks](phase9/tasks.py) and [pass limits](phase9/design.py) were written and [fingerprinted](phase9/frozen.json) before Phase 9 training.
- All 34 tasks ship with a safe and an unsafe solution, and the tests tell them apart every time.
- The adapter was chosen on separate development tasks and recorded before any final answer was generated. Final answers were generated once. Grading was rerun after one container timed out.

## Verify and reproduce

```sh
make verify
```

This recomputes the published tables from saved counts ([Phase 9](phase9/counts.json), [Phase 10](phase10/counts.json)) using only Python and Git. [Reproduction instructions](REPRODUCING.md) cover the tests, evaluation and training. Generated answers stay out of Git, and the published weights are on [Hugging Face](https://huggingface.co/applea12x/secure-python-qwen2.5-coder-7b-mlx-lora).

| Path | Contents |
|---|---|
| [phase9/](phase9/train.py) | Current training module, tasks, evaluation and counts |
| [phase10/](phase10/report.py) | Repeat runs, SeCodePLT scoring, security-prompt comparison and counts |
| [phase11/](phase11/outcome.md) | Wider training data, tried and not adopted |
| [phase8/](phase8/data.py) | Training-data builder, checkpoint averaging and development scoring |
| [grader/](grader/grade.py), [codesec/](codesec/runner.py) | Functional, security and static checks, and isolated Docker execution |
| [prompts/](prompts/tasks_src.py), [phase2/](phase2/tasks.py) to [phase7/](phase7/tasks.py), [hybrid/](hybrid/checks.py) | Earlier tasks and tools the current pipeline builds on |

Results from earlier experiments remain in the Git history. The [research design](PLAN.md) explains what the grader measures.

## License

The code, tasks and adapter are released under the [MIT license](LICENSE). The bundled [Semgrep rules](rules/semgrep_python.yml) keep their own Semgrep Rules License. The base model and outside benchmarks are not included and have their own terms.
