#!/bin/bash
# Base-model answers for the extra training tasks, with and without the security hint.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
G=".venv/bin/python -u gen.py --model $M --batch-size 128 --split train --tasks-file $R/x8_tasks.jsonl"
$G --n 10 --system hint --seed 700 --out $R/hint_x8.jsonl
$G --n 2 --seed 800 --out $R/plain_x8.jsonl
