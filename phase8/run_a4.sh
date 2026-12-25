#!/bin/bash
# Build data4 (weighted to tasks the base model gets wrong), train adapter a4, then score development data.
# Stops the training process if the loss becomes nan.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
bash phase8/sample_extra.sh
.venv/bin/python -m phase8.data --security-cap 6 --focus --general 300 --no-references --varied --extra-tasks --out $R/data4
.venv/bin/python -m mlx_lm lora --model "$M" --config configs/phase8-sft-a4.yaml --data $R/data4 --adapter-path adapters/phase8/a4 --iters 1600 > $R/train4.log 2>&1 &
P=$!
while kill -0 $P 2>/dev/null; do
  if grep -q nan $R/train4.log; then kill $P; echo "training diverged"; exit 1; fi
  sleep 10
done
wait $P
bash phase8/queue_dev.sh a4 1600 800
