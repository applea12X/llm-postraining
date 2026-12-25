# Research design

**Question.** When a model generates Python for an API with explicit safety requirements, how often does one answer satisfy the entire contract? Which gains survive a change of task family, checkpoint or grading rule?

The [results overview](README.md) covers the current model. The separate [CodeSecEval protocol](PHASE1_EVAL_PLAN.md) governs external evaluation.

## What the grader measures

Consider a function that accepts a seat number and sends a position to a callback. A correct implementation computes the right row and column, never calls the callback for an invalid seat and reports invalid input in the way its caller requested. Each condition can fail independently.

| Property | Evidence | Control |
|---|---|---|
| Functional correctness | Parse, required functions, substantive implementation and valid examples | Reject a stub, wrong calculation or over-restrictive guard |
| Security | Task-specific behavior on disallowed inputs, static checks and scanner findings | Detect a missing guard even when ordinary tests pass |
| Error handling | Required exception, sentinel or error code | Reject a safe failure that breaks the caller’s API |
| Joint success | All required properties on the same completion | Prevent a high score from rejecting every request |

The [test builders](experiment_v2/tasks.py) keep alternative caller contracts in the same family. The [grader](grader/grade.py) strips scanner suppressions. It removes top-level demonstrations for local dynamic tests. The external pilot scores original submissions and reports any cleanup replay separately.

## Principles

- **Local performance.** Average within a task, then weight tasks equally, so extra variants do not give one operation more weight. Resample tasks for intervals.
- **Held-out evidence.** Write and freeze new tasks and limits before training. Choose the model on development data, then score the final suites once.
- **Transfer.** Keep the CodeSecEval 60% calibration threshold and its reserved split intact.
- **General coding.** Report HumanEval and ordinary coding beside every security result, with the allowed loss agreed in advance.
- **Execution risk.** Run generated code only in the sandbox or in isolated containers. Passing finite tests leaves other inputs untested.

## Reproducibility

The [offline verification path](REPRODUCING.md) uses public counts. Experiments use MLX on Apple Silicon. The archived runs used an M3 Pro with 36 GB of unified memory. Keep raw completions, checkpoints, evaluation assignments and logs in private storage.
