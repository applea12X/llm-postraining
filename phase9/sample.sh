#!/bin/bash
# Base-model answers for the Phase 9 training prompts, with and without the hint. Resumes if stopped.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
G=".venv/bin/python -u gen.py --model $M --batch-size 128 --split train --tasks-file $R/x9_tasks.jsonl"
$G --n 12 --system hint --seed 900 --out $R/hint_x9.jsonl
$G --n 4 --seed 1000 --out $R/plain_x9.jsonl
