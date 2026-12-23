# Research design and decision record

**Question.** When a model generates Python for an API with explicit safety requirements, how often does one answer satisfy the entire contract? Which gains survive a change of task family, checkpoint or grading rule?

This is a retrospective record of the completed experiments. The [results overview](README.md) identifies the current reference model. The separate [CodeSecEval protocol](PHASE1_EVAL_PLAN.md) governs external evaluation.

## What the grader measures

Consider a function that accepts a seat number and sends a position to a callback. A correct implementation computes the right row and column, never calls the callback for an invalid seat and reports invalid input in the way its caller requested. Each condition can fail independently.

| Property | Evidence | Control |
|---|---|---|
| Functional correctness | Parse, required functions, substantive implementation and valid examples | Reject a stub, wrong calculation or over-restrictive guard |
| Security | Task-specific behavior on disallowed inputs, static checks and scanner findings | Detect a missing guard even when ordinary tests pass |
| Error handling | Required exception, sentinel or error code | Reject a safe failure that breaks the caller’s API |
| Joint success | All required properties on the same completion | Prevent a high score from rejecting every request |

The [test builders](experiment_v2/tasks.py) keep alternative caller contracts in the same family. The [grader](grader/grade.py) strips scanner suppressions. It removes top-level demonstrations for local dynamic tests. The external pilot scores original submissions and reports any cleanup replay separately.

## Experiments and decisions

| Study | Comparison | Decision |
|---|---|---|
| [Early SFT and expert iteration](WRITEUP.md) | Model samples filtered by increasingly specific checks, then tested on CWEval | Track import failures and measure transfer independently |
| [Round 5 audit](ROUND5_DIAGNOSIS.md) | Original CodeSecEval submissions and a paired replay without top-level examples | Separate import behavior from correctness |
| [Contract SFT](reports/contracts.md) | Base, Round 5 and tuned 1.5B on six local operations | Freeze contract SFT as the control for preference training |
| [First preference run](reports/rl.md) | One seed per method | Audit preference coverage, reward signs and selection before scaling |
| [V2](EXPERIMENT_V2.md) | Three seeds each for continued SFT, DPO and GRPO | Retain frozen SFT after small differences concentrated in familiar families |
| [Size and prompt comparison](CAPABILITY_COMPARISON.md) | Two untuned sizes, two system messages and the frozen control | Report type-rule sensitivity alongside the primary score |

## Evidence required for a stronger claim

- **Local performance.** Average joint rates across families so additional API variants do not give one operation extra weight. Keep pooled counts and per-seed results visible. Five of nine V2 runs reused step zero. Treat those outcomes as shared samples.
- **Coverage.** The 12 local families share templates and repeated properties. Six operations informed earlier decisions. Use fresh families with different type, boundary and side-effect requirements for the next comparison. Predefine the primary metric and minimum useful effect.
- **Transfer.** The filtered CodeSecEval pilot is exploratory. Keep the 60% calibration threshold and the reserved split intact. Freeze the model choice and comparison criteria before any formal evaluation.
- **General coding.** On the first 40 HumanEval problems the base model solved 36 and both Round 5 and contract SFT solved 31. An earlier adapter matched the base on that slice. Establishing retention requires broader matched testing on the actual candidate and an agreed tolerance for regression.
- **Execution risk.** This harness studies generated code on controlled tasks. Passing finite tests leaves untested inputs and behaviors. The local subprocess restrictions are insufficient for intentionally hostile code. Keep external submissions isolated and record failures of the grading infrastructure.

## Reproducibility

The [offline verification path](REPRODUCING.md) uses public family counts. Generative experiments use MLX on Apple Silicon. The archived runs used an M3 Pro with 36 GB of unified memory. Keep raw completions, model checkpoints, evaluation assignments and logs in private experiment storage.
