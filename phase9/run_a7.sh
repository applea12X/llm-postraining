#!/bin/bash
# Train adapter a7 on data5 with the attention-gradient fix, clipping and a lower peak rate, then score averaged checkpoints on
# development data. phase9/train.py stops the run if the loss jumps. Build data5 first with `make phase9-data`.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; A=adapters/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
.venv/bin/python -m phase9.train --model "$M" --config configs/phase9-sft-a7.yaml --data $R/data5 --adapter-path $A/a7 --iters 2000 > $R/train7.log 2>&1 || { tail -3 $R/train7.log; exit 1; }
for s in 8 10; do
  .venv/bin/python -m phase8.average --run a7 --steps 1000 1500 2000 --scale $s --out $A/a7_avg_s$s
  .venv/bin/python -u -m phase8.evaluate gen --arm a7_avg_s$s --adapter $A/a7_avg_s$s --stage dev
done
