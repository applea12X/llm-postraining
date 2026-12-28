#!/bin/bash
# Prompt control, then training seeds 1 and 2 with the frozen a7 recipe. A failed seed is recorded and the next one still runs.
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase10; A=adapters/phase8; mkdir -p $R
M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))") || exit 1
echo "$(date '+%F %T') prompt control"
.venv/bin/python -u -m phase10.replicate gen --arm base_prompted || { echo "FAILED prompt control"; exit 1; }
for n in 8 9; do
  echo "$(date '+%F %T') training a$n"
  .venv/bin/python -m phase9.train --model "$M" --config configs/phase10-sft-a$n.yaml --data results/phase8/data5 --adapter-path $A/a$n --iters 2000 > $R/train$n.log 2>&1 || { echo "FAILED training a$n"; tail -3 $R/train$n.log; continue; }
  .venv/bin/python -m phase8.average --run a$n --steps 1000 1500 2000 --scale 8 --out $A/a${n}_avg_s8 &&
  .venv/bin/python -u -m phase10.replicate gen --arm a${n}_avg_s8 || echo "FAILED scoring a$n"
done
echo "$(date '+%F %T') DONE"
