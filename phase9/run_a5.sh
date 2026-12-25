#!/bin/bash
# DIVERGED, kept as the record; use run_a6.sh. Train adapter a5 on data5 (Phase 8 data plus phase9/train_tasks.py), then score averaged checkpoints
# on development data. Stops if the loss becomes nan. Build data5 first:
#   python -m phase8.data --security-cap 6 --focus --general 300 --no-references --varied \
#     --extra-tasks --phase9-tasks --out results/phase8/data5
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; A=adapters/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
.venv/bin/python -m mlx_lm lora --model "$M" --config configs/phase9-sft-a5.yaml --data $R/data5 --adapter-path $A/a5 --iters 2000 > $R/train5.log 2>&1 &
P=$!
while kill -0 $P 2>/dev/null; do
  if grep -qw nan $R/train5.log; then kill $P; echo "training diverged"; exit 1; fi
  sleep 10
done
wait $P
for s in 8 10; do
  [ -d $A/a5_avg_s$s ] || .venv/bin/python -m phase8.average --run a5 --steps 1000 1500 2000 --scale $s --out $A/a5_avg_s$s
  .venv/bin/python -u -m phase8.evaluate gen --arm a5_avg_s$s --adapter $A/a5_avg_s$s --stage dev
done
