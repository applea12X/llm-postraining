# Phase 1 — model size, prompting and frozen contract SFT

**Frozen 1.5B SFT wins the full local contract test. The 7B model solves far more of the underlying programming tasks on valid inputs.** The ranking depends heavily on how often this suite tests one Python type rule. A larger model and better training data both warrant consideration.

## Primary results

Each percentage gives the same weight to each of 12 operation families. Joint success requires valid-input correctness, security and the exact error behavior on the same answer. Pooled counts give more weight to families with more prompt variants.

| Qwen2.5-Coder-Instruct condition | Functional | Security | Error handling | Joint | Pooled joint passes |
|---|---:|---:|---:|---:|---:|
| 1.5B | 38.95% | 38.08% | 9.43% | 1.50% | 10/648 |
| 1.5B + security prompt | 29.40% | 36.75% | 9.55% | 1.62% | 12/648 |
| 7B | 81.89% | 27.43% | 15.97% | 12.91% | 83/648 |
| 7B + security prompt | 82.41% | 30.44% | 18.46% | 14.93% | 90/648 |
| Frozen 1.5B contract SFT | 44.39% | 77.43% | 77.26% | 42.13% | 290/648 |

- **Model size.** Under the default system message, moving from 1.5B to 7B raised valid-input performance by 42.94 percentage points. On the four operations that all selected V2 methods missed completely, plain 7B passed 71/72 valid-input samples for `map_seat`, 48/48 for `mirror_letter`, 29/48 for `parse_speed` and 12/48 for `trim_extremes`. Frozen SFT passed zero on all four.
- **Prompting.** The joint change for 7B was +2.03 points with a paired family bootstrap interval of −3.94 to +8.51. For 1.5B it was +0.12 points with an interval of −1.50 to +1.74. Neither estimate establishes a reliable gain. Import failures on 1.5B rose from 4 to 73. The prompt includes password advice, and 26 prompted answers failed while importing `generate_password_hash` from `secrets`.
- **Post-training.** Frozen SFT had the highest joint rate across all three sampling seeds and on the six newer families. Its 303 valid-input successes yielded 290 joint passes. Prompted 7B had 546 valid-input successes but only 90 joint passes. Security alone can also reward a program that wrongly rejects valid calls.

## Why one rule matters so much

The integer tasks explicitly disallow booleans. Python's `isinstance(True, int)` returns true. A common 7B response used that check without excluding booleans, then correctly computed a seat position or character index. That answer can still publish invalid data or retrieve a character when the contract requires rejection. Of 434 prompted 7B answers that worked on valid inputs and failed security, **381 first failed a dynamic security assertion involving True**.

For a separate [sensitivity analysis](reports/sensitivity.csv), I replayed the saved code in the project sandbox with only the `True` input cases omitted from dynamic security and error tests. This changed fixtures in memory for 10 of 12 families. Valid-input tests, static findings, other invalid cases and prompts stayed fixed. The primary results above retain all tests.

<!-- diagnostic -->
| Condition | Full joint | Without `True` | Extra passes |
|---|---:|---:|---:|
| 1.5B | 1.50% | 14.29% | 94 |
| 1.5B + prompt | 1.62% | 12.91% | 77 |
| 7B | 12.91% | 49.59% | 257 |
| 7B + prompt | 14.93% | 52.49% | 267 |
| Frozen 1.5B SFT | 42.13% | 42.13% | 0 |
<!-- /diagnostic -->

On `mirror_letter`, both 7B conditions went from 0/48 to 48/48 joint passes under this diagnostic, while SFT stayed at zero. The ranking reversal shows how strongly the suite weights boolean handling. It does not show what 7B would score after changing a prompt or training it. Enforcing the documented type rule remains important.

## Decision before further training

Keep frozen SFT as the full-contract baseline. Try a concise, contract-focused prompt on 7B with a fresh set of operations before spending compute on another training run. Include a balanced mix of type checks, boundary logic, side effects and unrelated security properties. Report them separately alongside joint success. This experiment compares two pretrained checkpoints and one tuned checkpoint. It does not establish the effect of fine-tuning 7B or broad security performance.

## Reproducibility

Start with the [offline checks or fresh inference](REPRODUCING.md). The archival commands below require private artifacts.

The [full local report](reports/capability.md) includes each seed, per-family scores, the exact prompt, model revisions and paired bootstrap intervals. Both pretrained models used original BF16 weights. Their default message was replaced with the same generic security system prompt in the prompted arms. The frozen control used `adapters/contracts` with its existing default-message results verified against the adapter, manifest, sampling settings and answer hashes.

All five conditions used the same 27 prompts, eight draws per prompt and three generation seeds (22000–22002). The settings were temperature 0.8, top-p 0.95, a 768-token limit and batches of 32. Of 3,240 scored answers, 2,592 were newly generated. These are repeated draws on a small local suite with shared templates. No model training, external evaluation or reserved tasks were involved.

| Command | Purpose |
|---|---|
| `make capability-compare` | Use cached pinned model snapshots, verify completed runs and generate any missing conditions |
| `make capability-report` | Rebuild the primary report from verified saved answers |
| `make capability-diagnostic` | Run the separate boolean sensitivity analysis on saved answers under the project sandbox |

Local artifacts are gitignored. Source files are in [experiment_v2](experiment_v2). The diagnostic does not update training inputs, grades or the primary report.
