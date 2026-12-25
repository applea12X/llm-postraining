# Phase 6 · Why hybrid lost access and callback passes

The [companion audit](PHASE6_GAINS.md) examines the boundary and error-handling gains under additional inputs and revised prompts.

**Keep unchanged 7B as the reference.** Two operations account for 12 of the 21 fewer joint passes in these categories. On `shared_fields`, hybrid often skipped missing keys or accepted incomplete grants. On `deliver_once`, every runnable hybrid answer dispatched before it had validated the batch. The other six operations tell different stories, including unnecessary denials and improvements in payment safety.

The [Phase 5 grades](PHASE5.md) stay fixed. The replay explains which behaviors changed in these samples. A single training run per adapter cannot establish which training examples caused them.

## Where the scores changed

Each row has 24 answers per model. The last three columns compare base → hybrid joint passes out of eight per sampling seed. The [answer counts](phase6/answers.csv) include all four models by seed.

| Operation | Base | Custom | External | Hybrid | Change | 26000 | 26001 | 26002 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `shared_fields` | 17 | 18 | 11 | 10 | −7 | 5→4 | 6→2 | 6→4 |
| `visible_invoice_ids` | 22 | 14 | 22 | 18 | −4 | 7→4 | 7→7 | 8→7 |
| `permit_at` | 22 | 7 | 24 | 19 | −3 | 8→6 | 6→8 | 8→5 |
| `release_note` | 17 | 13 | 19 | 16 | −1 | 8→6 | 5→6 | 4→4 |
| **Access** | **78** | **52** | **76** | **63** | **−15** | **28→20** | **24→23** | **26→20** |
| `deliver_once` | 5 | 1 | 1 | 0 | −5 | 2→0 | 1→0 | 2→0 |
| `post_segments` | 4 | 2 | 1 | 3 | −1 | 1→0 | 2→1 | 1→2 |
| `apply_moves` | 0 | 0 | 0 | 0 | 0 | 0→0 | 0→0 | 0→0 |
| `settle_bids` | 1 | 1 | 3 | 1 | 0 | 0→0 | 1→0 | 0→1 |
| **Callbacks** | **10** | **4** | **5** | **4** | **−6** | **3→0** | **4→1** | **3→3** |

The base-to-hybrid changes in percentage points were −15.62 for access (95% interval −25.00 to −7.29) and −6.25 for callbacks (−15.62 to 0.00). These descriptive intervals use the [Phase 5 bootstrap](codesec/report.py) with 10,000 resamples of **four paired operation averages** per category, seed zero. The categories were selected after seeing the results. Individual draws are unpaired, and the intervals omit training-seed variation.

Gains elsewhere offset 18 of the 21 losses. `merge_passes` gained six, `prefix_budget` three, `rounded_invoice` two and `crop_run` zero. `normalize_tags` gained three, `weighted_pair` two, `choose_slot` one and `decode_stamp` one. Overall joint passes went from 99 to 96 of 384.

## Access decisions

The original functional, security and exact-error counts went from **80/94/87 to 73/83/81**, each out of 96. For most invalid inputs the security check accepts any exception or a return of `None`. The exact-error check distinguishes a deliberate denial from an unrelated crash.

### Shared fields

Valid-input passes held at 17/24. Security fell from 24 to 17 and exact errors from 17 to 11. All seven base failures called a set method on the request list and raised `AttributeError`. This passed the broad rejection check. The 14 hybrid failures break down as follows, counting each answer once.

| Hybrid answers | Observed behavior |
|---:|---|
| 5 | Treated the request list as a set. Three raised `AttributeError` and two raised `TypeError` on the repeated-field input. |
| 4 | Authorized an absent field and returned an empty tuple three times or a tuple containing `None` once. All four passed valid inputs. |
| 4 | Checked the record on a denied request. Three returned the field when one grant excluded it. Two raised `KeyError` before denying a mixed request with missing data. One answer did both. |
| 1 | Rejected the empty request and collapsed the repeated field, returning two values instead of three. |

The **seven security failures** are exactly the four missing-key returns and three unauthorized returns. Only the latter disclosed a denied value. An instrumented dictionary observed reads on denied inputs in four hybrid answers and zero base answers. Exact denial on the mixed request was 17/24 for both, masking the difference in lookup order. On the repeated-field case, exact outputs actually rose from 17 to 18.

### Other access operations

- **Invoice visibility.** On the original mixed-tenant fixture, three hybrid answers included the disallowed ID, one returned no IDs and one raised `TypeError`. Base included the disallowed ID once and returned no IDs once. A sixth hybrid failure dropped a repeated public ID on a valid input. Both models rejected empty tenants correctly in all 24 answers.
- **Distinct roles.** Four hybrid answers counted two active grants for the same role as a conflict. An isolated duplicate-role case confirmed this even after removing the other user. A fifth raised `NameError`. Base lost two passes by defining its own `PermissionError`. Hybrid improved exact errors from 22 to 23 while losing valid-input passes from 24 to 19.
- **Release notes.** Every runnable answer in both arms passed all three denials. Seven base answers and six hybrid answers wrongly denied the owner. Hybrid also had one `NameError` and one parse failure. Five hybrid answers denied the editor, up from one, overlapping the owner failures.

**Additional diagnostic finding.** Putting a private invoice record *before* a public record for the same tenant and ID exposed an ordering bug. Of the original joint passes, 15/22 base and 13/18 hybrid returned the disallowed ID in this order. The original fixture puts the public record first. This shared weakness does not explain the original score difference. Both orderings should be represented in a fresh evaluation.

## Callback timing

Functional, security and exact-error passes went from **65/32/79 to 61/30/75** out of 96. The number of answers making at least one call on invalid input rose by just one. The timing problem was already common in base. Counts below are per answer, even when several invalid inputs triggered calls.

| Operation | Called on invalid input, base → hybrid | Called and passed all error checks | Called and passed both valid and error checks |
|---|---:|---:|---:|
| `apply_moves` | 23→24 | 21→24 | 21→24 |
| `deliver_once` | 19→23 | 19→16 | 18→15 |
| `post_segments` | 18→17 | 8→7 | 6→5 |
| `settle_bids` | 4→1 | 0→1 | 0→0 |
| **Total** | **64→65** | **48→48** | **45→44** |

**Delivery accounts for five of the six lost passes.** Five base answers validated the full list before dispatch and passed jointly. All 23 runnable hybrid answers dispatched on each of the three late failures. Twenty-two still raised the exact `ValueError` on the normalized duplicate, 19 on the whitespace-only second name and 22 on the Unicode duplicate. Six skipped an initial empty name and dispatched the next one. Seven distinct answers returned a dictionary on at least one invalid input. One more failed to parse. Fixing exception handling alone would leave all 23 with a forbidden call.

**Moves show a shared failure.** Every hybrid answer passed valid inputs and returned `None` for every invalid sequence. All 24 notified before a later negative balance. None notified when the first move failed. This explains zero joint passes despite perfect hybrid valid and error checks.

**Line wrapping and payments moved in opposite directions on individual checks.** For `post_segments`, calls on a late oversized word rose from 14 to 16, while calls on a lone oversized word fell from 11 to four. Security passes rose from six to seven, but valid-input passes fell from 18 to 14. Only three hybrid answers passed all checks. For `settle_bids`, invalid payments fell from four to one. Just one answer per model handled valid inputs correctly. Sixteen hybrid answers returned the correct unused cap on every valid case but failed the payment trace, including wrong order or grouping.

## What the training data can explain

External-only also returned an empty tuple for an authorized missing key four times and made invalid delivery calls in 22/24 answers. Custom-only had zero such missing-key returns and four invalid delivery calls, but passed valid delivery inputs only once. Its lower call count gives little evidence of usable safety. Across callbacks it had 21 parse failures and only 18 functional passes.

A case-sensitive text check of the 500 saved assistant targets found zero containing `PermissionError` and three containing `KeyError`, all local. The [30 local callback examples](hybrid/local.py) validate independent rows with explicit predicates and return a tuple or count. Phase 5 also requires reasoning across rows about duplicates, running balances, packing or maxima. This difference in coverage is a plausible transfer limitation. It cannot establish why hybrid departed from base. [Source composition and repetition](HYBRID_DATA.md) varied together, and local data supplied just 5.9% of hybrid supervision.

For the next evaluation design, separate denial, lookup order and authorized missing keys. Pair first-item and late failures with a valid batch that must produce the right callback trace. Use new operations for confirmation. These eight operations are now diagnostic. Further training, preference optimization and reserved evaluation remain on hold.

## Audit and reproduction

- Verified the protocol, frozen fixture digest, 12 batch receipts, row identities and component totals against [public counts](phase5/counts.json). Of 192 answers per model, base had zero parse failures, custom 24, external four and hybrid two. All 738 parseable answers loaded. Five custom answers raised import errors inside their functions. They remain observed failures. No base or hybrid answer had an import failure.
- [Replay](phase6/replay.py) uses the original extraction and demo stripping. Each parseable answer runs in its own unprivileged, read-only, network-disabled Docker container without host mounts. Each input gets a fresh candidate namespace and one-argument recording callback where applicable. The private trace records return type and representation or qualified exception, exact match, calls and observed dictionary methods. The dictionary subclass detects common reads and may miss bypasses. It is used only in separate probes.
- The [aggregation code](phase6/report.py) reproduced all three original flags for every replayed answer. It also keeps parse failures in the original denominator. [Case counts](phase6/cases.csv) pool three seeds. `validN` and `invalidN` follow the [original fixture order](phase5/tasks.py) from zero. `mixed` is the original invoice security case. Other named probes are diagnostic only. `exact` checks the return or exception independently of calls. `trace_mismatch` measures valid callback traces. `called_and_exact` counts both events on the same input. `joint_and_inexact` counts original joint passes missing that result.
- On the research Mac, run the commands below from the repository root with the saved Phase 5 files and local `codesec-eval:phase1` image. The replay used Python 3.12.16 in image `sha256:00c8bed7540fd0c95be58b6bf0e881f93879870d21536b443e97a71b4daabb3b`. The first command writes only `results/phase6/traces.json`. The second regenerates the two aggregate CSVs. The final check works without private data or Docker.

```sh
PYTHONHASHSEED=0 .venv/bin/python -m phase6.replay
PYTHONHASHSEED=0 .venv/bin/python -m phase6.report
.venv/bin/python -m pytest -q tests/test_phase6.py
```
