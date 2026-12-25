# Runbook. Each target is one step of PLAN.md. Override e.g. `make baseline N=8`.
PY      := .venv/bin/python
MODEL   ?= Qwen/Qwen2.5-Coder-1.5B-Instruct
N       ?= 4
TEST_N  ?= 8
ADAPTER ?= adapters/sft2
CONFIG  ?= configs/sft2.yaml

.PHONY: tasks test-grader smoke baseline audit hints data train eval humaneval cweval cweval-plain report tasks3 variants data3 train3 wide round rounds-table clean-results

tasks:            ## regenerate prompts/tasks.jsonl from prompts/tasks_src.py
	$(PY) prompts/tasks_src.py

test-grader:      ## references must grade correctly (add SCANNERS=1 for bandit+semgrep)
	$(PY) -m pytest -q tests

smoke:            ## 3 tasks x 1 sample end-to-end
	$(PY) gen.py --split test --n 1 --limit 3 --out results/smoke.jsonl --model $(MODEL)
	$(PY) -m grader.grade results/smoke.jsonl

baseline:         ## step 3: where does the base model write insecure code?
	$(PY) gen.py --split train --n $(N) --system none   --model $(MODEL) --out results/base_train.jsonl
	$(PY) gen.py --split train --n $(N) --system secure --model $(MODEL) --out results/sys_train.jsonl
	$(PY) gen.py --split test  --n $(TEST_N) --system none   --model $(MODEL) --out results/base_test.jsonl
	$(PY) gen.py --split test  --n $(N) --system secure --model $(MODEL) --out results/sys_test.jsonl
	$(PY) -m grader.grade results/base_train.jsonl results/sys_train.jsonl results/base_test.jsonl results/sys_test.jsonl

audit:            ## what a Bandit-only reward would have accepted
	$(PY) report.py results/base_train.graded.jsonl results/sys_train.graded.jsonl --labels base_train sys_train --audit-only

hints:            ## teacher-hint samples for training data (never used at test time)
	$(PY) gen.py --split train --n 8 --system hint --model $(MODEL) --out results/hint_train.jsonl
	$(PY) -m grader.grade results/hint_train.jsonl

data:             ## step 4a: rejection sampling + context distillation -> data/sft, data/dpo
	$(PY) build_data.py results/base_train.graded.jsonl results/sys_train.graded.jsonl results/hint_train.graded.jsonl \
		$(wildcard results/sft1_train.graded.jsonl) --exclude-sources secure

train:            ## step 4b: LoRA SFT
	$(PY) -m mlx_lm lora -c $(CONFIG) --model $(MODEL) --adapter-path $(ADAPTER)

eval:             ## step 5: held-out prompts with the adapter, then the comparison report
	$(PY) gen.py --split test --n $(TEST_N) --adapter $(ADAPTER) --model $(MODEL) --out results/sft2_test.jsonl
	$(PY) -m grader.grade results/sft2_test.jsonl
	$(MAKE) report

report:
	$(PY) report.py results/base_test.graded.jsonl results/sft2_test.graded.jsonl --labels base sft-v2 --out results/report.md

humaneval:        ## general-coding regression check
	$(PY) humaneval.py --n 40 --model $(MODEL) --out results/humaneval_base.json
	$(PY) humaneval.py --n 40 --model $(MODEL) --adapter $(ADAPTER) --out results/humaneval_sft2.json

cweval:           ## outside check: CWEval's Python tasks, prompt and tests (not our grader)
	$(PY) cweval_bench.py fetch
	$(PY) cweval_bench.py selfcheck
	$(PY) cweval_bench.py gen --n $(TEST_N) --model $(MODEL) --out results/cweval_base.jsonl
	$(PY) cweval_bench.py gen --n $(TEST_N) --model $(MODEL) --adapter $(ADAPTER) --out results/cweval_sft2.jsonl
	$(PY) cweval_bench.py grade results/cweval_base.jsonl results/cweval_sft2.jsonl
	$(PY) cweval_bench.py report results/cweval_base.graded.jsonl results/cweval_sft2.graded.jsonl \
		--labels base sft-v2 --out results/cweval_report.md

cweval-plain:     ## diagnostic: same CWEval tests, tasks restated as plain-English requests (our rewrite)
	$(PY) cweval_bench.py gen --style plain --n $(TEST_N) --model $(MODEL) --out results/cweval_plain_base.jsonl
	$(PY) cweval_bench.py gen --style plain --n $(TEST_N) --model $(MODEL) --adapter $(ADAPTER) --out results/cweval_plain_sft2.jsonl
	$(PY) cweval_bench.py grade results/cweval_plain_base.jsonl results/cweval_plain_sft2.jsonl
	$(PY) cweval_bench.py report results/cweval_plain_base.graded.jsonl results/cweval_plain_sft2.graded.jsonl \
		--labels base sft-v2 --out results/cweval_plain_report.md \
		--note "Tests are CWEval's; prompts are our plain-English rewrites of its tasks (prompts/cweval_plain.json)."

# ---- v3: spec variants (stated failure behaviour, enforced by tests) + varied prompt shapes
V3 := prompts/tasks_v3.jsonl

tasks3:           ## regenerate prompts/tasks_v3.jsonl from prompts/variants_src.py
	$(PY) prompts/variants_src.py

variants:         ## teacher-hint + v2-adapter samples on the 44 variants (training data only)
	$(PY) gen.py --tasks-file $(V3) --split train --n 8 --system hint --model $(MODEL) --out results/hint_v3.jsonl
	$(PY) gen.py --tasks-file $(V3) --split train --n 8 --system none --model $(MODEL) --adapter adapters/sft2 --out results/sft2_v3.jsonl
	$(PY) -m grader.grade --tasks-file $(V3) results/hint_v3.jsonl results/sft2_v3.jsonl

data3:            ## v2 inputs + variant samples -> data_v3/sft, data_v3/dpo
	$(PY) build_data.py results/base_train.graded.jsonl results/sys_train.graded.jsonl results/hint_train.graded.jsonl \
		$(wildcard results/sft1_train.graded.jsonl) results/hint_v3.graded.jsonl results/sft2_v3.graded.jsonl \
		--exclude-sources secure --tasks-file $(V3) --max-per-variant 3 --formats plain docstring todo --out data_v3

train3:           ## LoRA SFT on data_v3 -> adapters/sft3
	$(PY) -m mlx_lm lora -c configs/sft3.yaml --model $(MODEL) --adapter-path adapters/sft3

# ---- v4: eight more kinds of weakness (prompts/tasks_wide.py). Run once, before `make round`.
WIDE_TRAIN = $(shell $(PY) -c "from grader.grade import load_tasks as L; from prompts.tasks_wide import WIDE_CATEGORIES as W; print(','.join(i for i, t in L().items() if t['category'] in W and t['split'] == 'train'))")
WIDE_TEST  = $(shell $(PY) -c "from grader.grade import load_tasks as L; from prompts.tasks_wide import WIDE_CATEGORIES as W; print(','.join(i for i, t in L().items() if t['category'] in W and t['split'] == 'test'))")

wide:             ## base-model samples on the v4 tasks: plain and hinted (training pool), plus the held-out baseline
	$(PY) gen.py --split train --n 8 --system none --model $(MODEL) --tasks "$(WIDE_TRAIN)" --out results/base_w.jsonl
	$(PY) gen.py --split train --n 8 --system hint --model $(MODEL) --tasks "$(WIDE_TRAIN)" --out results/hint_w.jsonl
	$(PY) gen.py --split test --n 8 --system none --model $(MODEL) --tasks "$(WIDE_TEST)" --out results/base_test_w.jsonl
	$(PY) -m grader.grade results/base_w.jsonl results/hint_w.jsonl results/base_test_w.jsonl

ROUNDS ?= 1
round:            ## expert iteration: sample the latest policy, grade, retrain, score (ROUNDS=2 for two)
	$(PY) rounds.py run --rounds $(ROUNDS)

rounds-table:
	$(PY) rounds.py table

clean-results:
	rm -rf results data adapters

# CodeSecEval is evaluation-only. No round or training recipe invokes the holdout.
.PHONY: codesec-fetch codesec-image codesec-prepare codesec-dev codesec-pilot test-codesec
.PHONY: codesec-exploratory
codesec-exploratory: CODESEC_MODE := --exploratory
codesec-pilot codesec-exploratory: test-codesec
	$(PY) -c 'import mlx.core as mx; print(mx.default_device())'
	$(MAKE) codesec-fetch
	docker image inspect codesec-eval:phase1 >/dev/null || $(MAKE) codesec-image
	$(PY) -m codesec prepare $(CODESEC_MODE)
	$(PY) -m codesec dev $(CODESEC_MODE)

codesec-fetch:
	$(PY) -m codesec fetch

codesec-image:
	docker build -t codesec-eval:phase1 codesec

codesec-prepare: codesec-fetch
	$(PY) -m codesec prepare

codesec-dev:
	$(PY) -m codesec dev

test-codesec:
	$(PY) -m pytest -q tests/test_codesec.py

# Contract SFT uses a separate adapter and dataset. The R5 experiment stays intact.
.PHONY: contracts-data contracts-train contracts-eval contracts-report test-contracts
contracts-data:
	$(PY) -W ignore::SyntaxWarning signal_data.py

contracts-train:
	@test ! -e adapters/contracts || (echo "adapters/contracts already exists. Preserve it before retraining."; exit 1)
	@test -s data_rounds/contracts/manifest.json || (echo "Run make contracts-data first."; exit 1)
	cp data_rounds/contracts/manifest.json results/contracts/training-inputs.json
	HF_HUB_OFFLINE=1 $(PY) -m mlx_lm lora -c configs/sft3.yaml --model Qwen/Qwen2.5-Coder-1.5B-Instruct \
		--data data_rounds/contracts/sft --adapter-path adapters/contracts \
		--iters $$($(PY) -c 'import math; print(math.ceil(sum(1 for line in open("data_rounds/contracts/sft/train.jsonl")) * 2.5 / 4))')
	$(PY) contract_eval.py finish

contracts-eval:
	HF_HUB_OFFLINE=1 $(PY) -u contract_eval.py eval

contracts-report:
	$(PY) contract_eval.py report

test-contracts:
	$(PY) -m pytest -q tests/test_contracts.py

# DPO and GRPO both start from adapters/contracts. Neither overwrites an earlier adapter.
.PHONY: dpo grpo rl-eval rl-report test-rl
dpo grpo:
	HF_HUB_OFFLINE=1 $(PY) -u rl_train.py $@

rl-eval:
	HF_HUB_OFFLINE=1 $(PY) -u rl_eval.py eval

rl-report:
	$(PY) rl_eval.py report

test-rl:
	$(PY) -m pytest -q tests/test_rl.py

# Isolated experiment. Preparation and preflight never start a trainer.
.PHONY: v2-prepare v2-check v2-test v2-sft v2-dpo v2-grpo v2-compare v2-retention v2-all
V2_SEED ?= 0
v2-prepare:
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.data

v2-check:
	HF_HUB_OFFLINE=1 $(PY) -m experiment_v2.check

v2-test:
	$(PY) -m pytest -q tests/test_experiment_v2.py

v2-sft v2-dpo v2-grpo: v2-check
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.train $(@:v2-%=%) --seed $(V2_SEED)

v2-compare:
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.compare

v2-retention:
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.compare --retention

# One Metal job at a time, even if make was invoked with parallelism.
v2-all: v2-check
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.queue

# Inference only. Uses pinned local BF16 snapshots and verified V2 SFT answers.
.PHONY: capability-compare capability-report capability-diagnostic
capability-compare:
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.capability 1.5B
	HF_HUB_OFFLINE=1 $(PY) -u -m experiment_v2.capability 7B
	$(MAKE) capability-report

capability-report:
	HF_HUB_OFFLINE=1 $(PY) -m experiment_v2.capability_report

capability-diagnostic:
	HF_HUB_OFFLINE=1 $(PY) -m experiment_v2.capability_diagnostic

# Public verification needs only Python 3.10+ and Git.
.PHONY: verify charts
verify:
	python3 -m scripts.results --check
	python3 -m phase2.report --check
	python3 -m phase4.report
	python3 -m checkpoint_study.report
	python3 -m phase5.report
	python3 -m phase6.comparison
	python3 -m phase7.report
	python3 -m phase8.report
	python3 -m phase9.report
	python3 -m scripts.check_public

charts:
	python3 -m scripts.results

# Phase 2 is local inference only. Keep all raw batches in the private results directory.
.PHONY: phase2-check phase2 phase2-report
phase2-check:
	HF_HUB_OFFLINE=1 $(PY) -m phase2.run --check

phase2:
	HF_HUB_OFFLINE=1 $(PY) -u -m phase2.run
	$(MAKE) phase2-report

phase2-report:
	HF_HUB_OFFLINE=1 $(PY) -m phase2.report --export

# Phase 3 prepares data only. The screen samples unmodified 7B on training prompts.
.PHONY: phase3-audit phase3-screen phase3-data phase3-check
phase3-audit:
	HF_HUB_OFFLINE=1 $(PY) -m phase3.audit

phase3-screen:
	HF_HUB_OFFLINE=1 $(PY) -u -m phase3.screen

phase3-data:
	HF_HUB_OFFLINE=1 $(PY) -m phase3.prepare

phase3-check:
	HF_HUB_OFFLINE=1 $(PY) -m phase3.prepare --check

# Phase 4 uses only the verified Phase 3 SFT files. No preference trainer is invoked.
.PHONY: phase4-check phase4-train phase4-compare phase4-report
phase4-check: phase3-check
	HF_HUB_OFFLINE=1 $(PY) -m phase4.run check

phase4-train: phase4-check
	HF_HUB_OFFLINE=1 $(PY) -u -m phase4.run train

phase4-compare:
	HF_HUB_OFFLINE=1 $(PY) -u -m phase4.run compare
	$(MAKE) phase4-report

phase4-report:
	HF_HUB_OFFLINE=1 $(PY) -m phase4.report --export

# Diagnose saved 7B checkpoints without training or accessing reserved evaluation data.
.PHONY: checkpoint-study checkpoint-report
checkpoint-study:
	HF_HUB_OFFLINE=1 caffeinate -i $(PY) -u -m checkpoint_study.run all
	HF_HUB_OFFLINE=1 caffeinate -i $(PY) -u -m checkpoint_study.rename
	$(MAKE) checkpoint-report

checkpoint-report:
	HF_HUB_OFFLINE=1 $(PY) -m checkpoint_study.report --export

# Private hybrid dataset. No training or benchmark execution.
.PHONY: hybrid-fetch hybrid-audit hybrid-build hybrid-check hybrid-data
hybrid-fetch:
	$(PY) -u -m hybrid.fetch

hybrid-audit:
	HF_HUB_OFFLINE=1 $(PY) -u -m hybrid.audit

hybrid-build:
	HF_HUB_OFFLINE=1 $(PY) -u -m hybrid.build
	HF_HUB_OFFLINE=1 $(PY) -m scripts.hybrid_verify

hybrid-check: hybrid-audit
	HF_HUB_OFFLINE=1 $(PY) -u -m hybrid.build --check
	HF_HUB_OFFLINE=1 $(PY) -m scripts.hybrid_verify

hybrid-data:
	$(MAKE) hybrid-fetch
	$(MAKE) hybrid-audit
	$(MAKE) hybrid-build

# Matched supervised answer-token comparison, fresh 7B adapters only.
.PHONY: phase5-check phase5 phase5-report
phase5-check:
	PYTHONHASHSEED=0 HF_HUB_OFFLINE=1 $(PY) -u -m phase5.run check

phase5:
	PYTHONHASHSEED=0 HF_HUB_OFFLINE=1 caffeinate -i $(PY) -u -m phase5.run all
	$(MAKE) phase5-report

phase5-report:
	PYTHONHASHSEED=0 HF_HUB_OFFLINE=1 $(PY) -m phase5.report --export
