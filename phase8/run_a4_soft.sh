#!/bin/bash
# Development scores for the averaged a4 checkpoints, then the base model's final-suite answers.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
for x in "a4_avg 10" "a4_avg_s8 8"; do
  set -- $x
  [ -d adapters/phase8/$1 ] || .venv/bin/python -m phase8.average --run a4 --steps 800 1200 1600 --scale $2 --out adapters/phase8/$1
  .venv/bin/python -m phase8.evaluate gen --arm $1 --adapter adapters/phase8/$1 --stage dev
  .venv/bin/python -W ignore -m phase8.evaluate report --arm $1 --stage dev
done
.venv/bin/python -m phase8.evaluate gen --arm base --stage final
