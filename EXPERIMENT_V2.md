# Experiment V2 — learning from contract SFT mistakes

**All nine runs and the local comparison completed in 3 hours 2 minutes.** This experiment tests the [first run's diagnosis](RL_DIAGNOSIS.md). The existing contract SFT is both the frozen control and the starting point of every arm. All V2 artifacts are under `data_rounds/experiment_v2`, `results/experiment_v2` and `adapters/experiment_v2`. The commands do not invoke CodeSecEval, release the holdout, change the formal gate or replace earlier checkpoints.

## Results

The [verified report](reports/v2.md) gives each family equal weight. The answer counts below pool 27 prompts × 8 samples × 3 seeds per method. Step zero means validation selected frozen SFT and the comparison reused the matching baseline answers. Five of nine runs chose this fallback.

| Method | Selected steps for seeds 0, 1, 2 | Mean joint rate by family | Original six families | New six families | Joint passes | Functional passes | Security passes |
|---|---|---:|---:|---:|---:|---:|---:|
| Frozen SFT | 0, 0, 0 | 42.13% | 51.39% | 32.87% | 290 | 303 | 518 |
| Continued SFT | 10, 0, 10 | 43.46% | 53.82% | 33.10% | 298 | 319 | 519 |
| DPO | 10, 0, 0 | 43.69% | 54.51% | 32.87% | 299 | 311 | 539 |
| GRPO | 0, 30, 0 | 42.30% | 51.39% | 33.22% | 291 | 324 | 515 |

**Keep frozen SFT as the baseline.** DPO led continued SFT by 0.23 percentage points and one pooled joint pass. All of DPO's improvement over frozen SFT came from seed 0 on previously examined operations. Continued SFT improved on two seeds. GRPO gained 21 functional passes and only one joint pass versus frozen SFT. On the six new families every method was within 0.35 points of frozen SFT. With three seeds, this comparison does not establish a reliable benefit from either preference method.

GRPO sampled 15,888 answers over 120 update opportunities. Two opportunities had no mixed group and were skipped. Zero failed samples had positive advantage. Four operations had no joint passes for any method across all seeds — `map_seat`, `mirror_letter`, `parse_speed` and `trim_extremes`. No external evaluation or optional training-prompt retention diagnostic was run.

## Prepared data

| Partition | Prompts | Families | Use |
|---|---:|---:|---|
| Training | 228 | 117 | Screen and construct examples |
| Validation | 36 | 15 | Select checkpoints using generated answers |
| Local test | 27 | 12 | Compare the frozen baseline with selected adapters |

The [task builder](experiment_v2/tasks.py) adds 30 operations, with 18 training, six validation and six local test families. Examples include rotating lists, aggregating ledger rows, returning transformed callback values and computing indexed windows. Extra client contracts vary exceptions, nullable types and machine-readable error codes. Strict, optional and extra variants remain with their operation. The inherited SFT family split is preserved. Nine training and three validation prompts were excluded because they lacked a unit suite or dynamic security suite.

The [V2 task definitions](experiment_v2/tasks.py) include two kinds of pagination counterexamples. A complete first page with trailing items must succeed. A page beyond the end of a divisible list and a page of an empty list must fail according to the API contract. The old suite stays unchanged. The preparation step validated **650** reference and negative controls, including incorrect calculations, rejection of valid inputs, missing safety checks, wrong exceptions, erroneous codes and the divisibility shortcut. Controls are separate from sampled rejections.

### Frozen SFT screen

The [preparation script](experiment_v2/data.py) records source and file hashes. Screening used 624 archived step-zero answers on 156 eligible prompts and 576 fresh answers on 72 additional training prompts. Archived prompts had four draws each and additional prompts had eight. Both used temperature 1.0 with a 512-token ceiling. These are finite samples. A solved or unsolved label describes this screen only.

| Result | Prompts | Disposition |
|---|---:|---|
| All draws passed | 135 | Separate training-prompt retention diagnostic |
| Some passed | 58 | Continued SFT, DPO when a distinct rejection exists, fresh GRPO rollouts |
| No passes | 35 | Verified references for continued SFT and DPO |

Continued SFT has 93 answers. DPO has 111 pairs across 92 prompts and 59 families. All negatives are sampled SFT mistakes from the same prompt as their preferred answer. A full pass from the screen is preferred when available. Otherwise the positive is a verified reference. Syntax errors and syntax-tree duplicates can leave a prompt without a pair. No samples from previous policy updates enter training.

| Primary reason for rejection | Pairs | Planned presentations per seed through step 40 |
|---|---:|---:|
| Functional | 75 | 76 |
| Security after functional success | 34 | 76 |
| Error handling after both other checks passed | 2 | 8 |

Only two pairs isolate error handling. One concerns a nullable type and one concerns exception arguments. This is weak evidence for learning general error semantics. The sampler caps repeated families while balancing failure classes. The available pairs cannot support equal exposure to every class without substantial repetition. Each prompt supplies at most one pair per primary reason.

### GRPO

The first screen found mixed results on three bounds, four validation and four SQL contract families, plus older tasks. The sampler rotates across those four groups and families within them. It draws eight fresh answers per prompt and uses **one for a complete pass and zero otherwise**. Functional, security and applicable error checks remain separate diagnostics. Training requires both dynamic suites. Legacy prompts without a separate error contract record that component as unmeasured.

Each iteration seeks six mixed groups, with a maximum of 18 draws of eight answers. A uniform group is logged and discarded. If no group varies, the update is skipped. The attempt budget counts skipped steps. The log records family, draw count, tokens, advantage and failed samples with positive advantage. The latter must remain zero. Six mixed groups per step are a target. They are not guaranteed.

Recomputing the binary advantage signs on the first run's saved 240 groups leaves 90 informative groups and zero failed samples with positive advantage. This checks the reward rule only. A future run may produce very different samples.

## Fixed comparison protocol

- Run continued SFT, DPO and GRPO from the same frozen adapter, for seeds 0, 1 and 2. The frozen control is sampled once per matched comparison seed. The seed varies the training order or rollouts and the generation draws.
- Use 40 update opportunities per arm, validating at 0, 10, 20, 30 and 40. Rank by the mean joint pass rate across validation families, averaging answers within each family. Ties favor the earliest step, including zero. Each checkpoint uses the same four draws per validation prompt for its seed. The sample seeds match across methods. Generation uses temperature 0.8, top-p 0.95 and a 768-token ceiling.
- Continued SFT and DPO use batches of four, learning rate 0.000001 and answer-token scoring. DPO beta is 0.1. GRPO uses learning rate 0.000003 and KL coefficient 0.04. The step budget equalizes selection opportunities. Compute and token cost differ across methods.
- Compare the chosen checkpoints on eight samples per local test prompt. The comparison verifies all nine runs, validation scores and selected hashes before sampling. Report family means, component counts, paired differences and spread across seeds. A separate retention diagnostic uses two draws per previously solved training prompt. Retention is excluded from selection.
- Six local test operations were already inspected in the first experiment. The other six operations are new. All are local template-based tasks. External transfer remains an open question.

## Throughput settings on the M3 Pro

The queue runs a single training process at a time. Each process exits before the next starts, releasing GPU allocations. The grader can use up to 11 workers. Validation and local comparison keep batches of 32 in their original order. The CPU grades completed batches while the GPU generates the next one. The per-seed frozen validation cache checks hashes of the adapter, configuration, data manifest, grader and generation code. Sharing step zero across methods avoids 864 duplicate generations and grades. A run that selects step zero also reuses its matching frozen comparison answers.

GRPO allows 48 concurrent completions and prefills 16 prompts at a time. The original settings were 32 and 8. On 48 training prompts capped at 96 tokens the new settings generated 333 tokens/s versus about 264 tokens/s before tuning. This is a short inference measurement. Training and comparison retain the original token limits, number of draws, optimizer settings and seed schedule. Changing GRPO batching can change the random draws. It cannot be used to reproduce earlier rollouts byte for byte.

## Commands

| Purpose | Command |
|---|---|
| Verify prepared inputs, schedules and archived reward signs | `make v2-check` |
| Run V2 unit tests and control fixtures | `make v2-test` |
| Queue all nine runs and then the local comparison | `make v2-all` |
| Prepare once on a workspace with the original source artifacts | `make v2-prepare` |
| Train one continued SFT arm when authorized | `make v2-sft V2_SEED=0` |
| Train one DPO arm when authorized | `make v2-dpo V2_SEED=0` |
| Train one GRPO arm when authorized | `make v2-grpo V2_SEED=0` |
| Compare all nine completed arms with frozen SFT | `make v2-compare` |
| Measure retention on solved training prompts | `make v2-retention` |

The [archive workflow](REPRODUCING.md) requires the original frozen SFT data, adapter, legacy grades and archived rollout log. A fresh preparation generates training answers only, reuses compatible cached batches and refuses to overwrite a completed dataset. Training commands are independent for each method and seed. Existing run directories block replacement. An interrupted run must be preserved separately before starting that same run again. Local comparison reports live in `results/experiment_v2/comparison/report.md` and `results/experiment_v2/retention/report.md` after their respective commands finish.
