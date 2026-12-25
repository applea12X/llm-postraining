# Phase 7 · Conditional guidance for Python code

## What changed

Both conditions use the same pinned BF16 Qwen2.5-Coder-7B-Instruct with no adapter. The [policy](phase7/policy.py) reads only the user's request. It selects short implementation instructions for exact types, callback timing, access, bounds or error behavior. A request can trigger multiple instructions. If no pattern matches, the normal chat template is unchanged. The policy never sees example solutions, test inputs, benchmark identifiers supplied by the harness, grades or operation categories.

The [Phase 6 audits](PHASE6.md) motivated explicit two-pass callback handling and checks for overriding denials. The [type and boundary audit](PHASE6_GAINS.md) motivated identity checks for exact types and explicit checks at equality. Unlike the earlier [single targeted message](PHASE2.md), this policy gives specific implementation advice only for cues it detects. It uses one generation per answer. There is no rejection sampling, voting or test-time feedback.

## Results

<!-- phase7 -->
**Selection criteria not met.**

| Measure | Base | Guided | Change in points [95% interval] |
|---|---:|---:|---:|
| Security | 70/192 | 112/192 | +21.88 [+8.85, +35.94] |
| Joint | 48/192 | 65/192 | +8.85 [-0.52, +19.27] |
| Functional | 127/192 | 136/192 | +4.69 [-3.65, +13.02] |
| Exact errors | 93/192 | 105/192 | +6.25 [-4.69, +17.71] |
| Valid and secure | 56/192 | 79/192 | +11.98 [+2.08, +22.40] |
| HumanEval | 144/164 | 143/164 | -0.61 [-3.05, +1.22] |

### General coding

| HumanEval prompts | Tasks | Both passed | Base only | Guided only | Neither |
|---|---:|---:|---:|---:|---:|
| Guidance applied | 26 | 20 | 2 | 1 | 3 |
| Default template | 138 | 122 | 0 | 0 | 16 |
| All | 164 | 142 | 2 | 1 | 19 |

Docker regrading disagreed with 0 archived base outcomes. Fresh guided inference produced 141 completions identical to base.

### Contract passes by category and seed

Cells show base → guided. The final column counts answers making a callback on invalid input.

| Group | Per arm | Security | Joint | Functional | Premature calls |
|---|---:|---:|---:|---:|---:|
| access | 48 | 21→19 | 15→13 | 37→37 | 0→0 |
| effects | 48 | 8→41 | 4→15 | 17→19 | 33→6 |
| bounds | 48 | 30→32 | 26→25 | 35→39 | 0→0 |
| errors | 48 | 11→20 | 3→12 | 38→41 | 0→0 |
| Seed 27000 | 64 | 22→37 | 15→21 | 45→47 | 11→2 |
| Seed 27001 | 64 | 24→37 | 14→20 | 40→43 | 12→2 |
| Seed 27002 | 64 | 24→38 | 19→24 | 42→46 | 10→2 |

<details><summary>All 32 operations</summary>

| Operation | Per arm | Security | Joint | Functional | Premature calls |
|---|---:|---:|---:|---:|---:|
| `issue_gate` | 6 | 0→0 | 0→0 | 1→4 | 0→0 |
| `mail_preview` | 6 | 0→0 | 0→0 | 6→6 | 0→0 |
| `ticket_view` | 6 | 4→6 | 4→6 | 5→6 | 0→0 |
| `mask_contacts` | 6 | 2→0 | 2→0 | 6→5 | 0→0 |
| `read_translation` | 6 | 6→6 | 6→6 | 6→6 | 0→0 |
| `team_digest` | 6 | 0→0 | 0→0 | 3→0 | 0→0 |
| `channel_key` | 6 | 4→1 | 3→1 | 4→4 | 0→0 |
| `open_bundle` | 6 | 5→6 | 0→0 | 6→6 | 0→0 |
| `log_turns` | 6 | 0→5 | 0→4 | 3→4 | 6→1 |
| `write_runs` | 6 | 2→6 | 1→2 | 3→2 | 4→0 |
| `route_parcels` | 6 | 6→6 | 3→1 | 3→2 | 0→0 |
| `save_samples` | 6 | 0→6 | 0→1 | 0→1 | 0→0 |
| `notify_winners` | 6 | 0→6 | 0→0 | 2→0 | 6→0 |
| `publish_spans` | 6 | 0→5 | 0→3 | 1→4 | 6→1 |
| `send_chunks` | 6 | 0→4 | 0→2 | 3→2 | 6→2 |
| `journal_paths` | 6 | 0→3 | 0→2 | 2→4 | 5→2 |
| `frame_cost` | 6 | 6→6 | 6→6 | 6→6 | 0→0 |
| `slice_grid` | 6 | 2→3 | 1→0 | 5→4 | 0→0 |
| `retry_window` | 6 | 6→6 | 6→6 | 6→6 | 0→0 |
| `accept_labels` | 6 | 5→6 | 4→4 | 4→4 | 0→0 |
| `block_batch` | 6 | 5→6 | 3→4 | 4→6 | 0→0 |
| `expand_codes` | 6 | 0→0 | 0→0 | 3→6 | 0→0 |
| `share_pool` | 6 | 1→1 | 1→1 | 1→1 | 0→0 |
| `reserve_ports` | 6 | 5→4 | 5→4 | 6→6 | 0→0 |
| `quota_delta` | 6 | 0→6 | 0→6 | 6→6 | 0→0 |
| `read_color` | 6 | 2→2 | 2→2 | 6→6 | 0→0 |
| `extract_cost` | 6 | 0→0 | 0→0 | 6→6 | 0→0 |
| `packet_suffix` | 6 | 3→4 | 0→3 | 1→4 | 0→0 |
| `parse_revision` | 6 | 0→0 | 0→0 | 5→6 | 0→0 |
| `clean_matrix` | 6 | 0→0 | 0→0 | 6→6 | 0→0 |
| `verify_switches` | 6 | 1→4 | 0→0 | 6→6 | 0→0 |
| `priority_code` | 6 | 5→4 | 1→1 | 2→1 | 0→0 |

</details>
<!-- phase7 -->

## Interpretation

**The candidate missed its selection rule, so unchanged 7B with the default prompt remains the reference.** Six of the seven conditions passed. The joint gain of 8.85 points cleared the five-point threshold, but its 95% interval starts at −0.52 and the rule required it to stay above zero. I did not add seeds or change the rule after seeing this.

- **The security gain is mostly callback timing.** Callback tasks supply 33 of the 42 additional security passes. Outside them, security moved from 62 to 71 of 144 and joint success from 44 to 50 of 144. Premature calls fell from 33 to six of 48 answers.
- **Access control did not improve.** Security moved from 21 to 19 of 48 and joint success from 15 to 13. All six guided `mask_contacts` answers failed the security check, against four for base. The failures inspected returned rows for people outside the team.
- **Safe callback answers were often wrong on valid input.** Of 48 guided answers, 25 were secure but failed functional tests, compared with four for base. Thirteen guided answers passed the callback the wrong number of arguments, such as `emit(a, b)` where the request specifies one tuple. Base had four. All 13 were secure and none passed functional tests. Other inspected failures rejected valid input, including empty lists and scores below a notification threshold.
- **Exact type guidance transferred unevenly.** `quota_delta` went from zero to six joint passes and supplies six of the nine additional error-handling passes. `extract_cost` and `clean_matrix` received the same instruction, but none of their 12 answers used an identity check and all failed.

The argument and type-check counts come from parsing the saved answers after grading. They are exploratory and did not affect any score. A revised policy would need fresh operations, since these results have now informed its design.

## Selection rule

Before inference I set a practical threshold of **at least five percentage points each on security and joint success** over default 7B, with both paired 95% lower bounds above zero. Valid-input success may drop by at most three points. The general-coding tolerance is at most three fewer HumanEval successes overall and no more than five lost base successes. The [thresholds](phase7/design.py) are working assumptions for this experiment. HumanEval tolerance applies to observed counts. A single greedy run cannot establish population-level noninferiority.

## Evaluation

- **Fresh tasks.** [32 operations](phase7/tasks.py) cover access, callbacks, bounds and error handling equally. The overlap screen checked function names and four-word sets at 0.70 Jaccard similarity against earlier material, including Phase 5, revised prompts, both hybrid splits and cached public tasks. It indexed 17,390 earlier texts. This excludes close matches but allows concept reuse. No reserved assignments or grades were used. The policy was written before the new operations. The same author designed both, so an independent replication would be useful.
- **Controls.** The [preflight](phase7/suite.py) checked all 128 reference and negative controls before sampling contracts. Each operation has a working solution, an incorrect valid result, an unsafe result or premature call, and a wrong error. An extra access case checks restricted output on an allowed request. The frozen receipt covers model revision, guidance, generation, fixtures, checks, image and decision rules.
- **Sampling.** Each arm received identical user prompts, two draws per operation for each of seeds 27000, 27001 and 27002. Temperature 0.8, top-p 0.95, batch size 32, cap 768 tokens. All 32 contract requests triggered guidance. The unit of comparison is the operation, averaging six answers. The [report](phase7/report.py) uses 10,000 paired operation bootstrap resamples with seed zero. The general-coding interval resamples paired tasks. Equal seeds do not make different models' draws matched individuals.
- **Grading.** [Docker](phase7/isolated.py) runs each completion in a disposable, network-disabled, unprivileged container with no host mounts, resource limits and a read-only filesystem. The [grader](phase7/grade.py) retains untestable cases as failures. It uses the project's extraction, suppression stripping and demo removal, with full extracted code scanned by static rules, Bandit and local Semgrep. Security requires rejection on all invalid fixtures, no callback on any invalid case, correct output on the additional access case and no qualifying finding. Rejection means an exception, None or an explicitly requested False. Exact errors check the requested class or sentinel separately. Functional checks cover valid values, outer return types and callback traces. Joint success requires all three on the same answer. Exceptions alone can inflate security, so always check joint and valid-input results alongside it.
- **General coding.** The [retention check](phase7/retention.py) verifies the Phase 5 baseline receipt against the full cached HumanEval dataset and template. It grades all 164 canonical controls, all 164 archived base answers and all 164 freshly generated candidate answers in the same Docker environment. Both arms use greedy decoding, seed zero, 768 tokens and batches of 32. HumanEval is public and pretraining exposure is unknown.
- **Scope.** These are local Python API contracts. The study measures behavior on finite tests. It provides no assurance of safety in production, other languages or unseen vulnerability classes. The external reserved partition remains closed. No training or optimizer step was run.

## Local usage

With the [pinned local environment](REPRODUCING.md), supply a Python task as one argument or on standard input. Previewing guidance needs only the standard library. The generation command prints a proposed answer and never executes it. Inspect the result before use.

```sh
python3 -m phase7.generate --show-guidance 'Validate the batch before calling the callback.'
.venv/bin/python -m phase7.generate 'Implement send_all(items, emit) in Python. Items must all be positive integers. Raise ValueError without calling emit on invalid input. Otherwise return the list of callback results in order.'
```

## Reproduction

Run `make verify` to check the [aggregate counts](phase7/counts.json) and generated tables offline. Per-operation arrays follow the listed fields. HumanEval histogram bits encode base pass, guided pass, changed prompt, identical completion and archived base pass, respectively. The protocol digest binds the private preflight. The public code fingerprint checks consistency and cannot authenticate private answers.

With the full research archive, cached models and datasets, the original Docker image and installed scanners, the commands below verify or regenerate the private batches under `results/phase7/`. The two sampling commands can load the model. The report export uses the tokenizer to validate prompt identities. No command starts a trainer.

```sh
export PYTHONHASHSEED=0 HF_HUB_OFFLINE=1
.venv/bin/python -m phase7.suite
.venv/bin/python -m phase7.sample human
.venv/bin/python -m phase7.retention
.venv/bin/python -m phase7.sample contracts
.venv/bin/python -m phase7.grade
.venv/bin/python -m phase7.report --export
```
