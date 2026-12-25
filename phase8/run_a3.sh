#!/bin/bash
# Build data3 from the wider task set, train adapter a3, then score two checkpoints on development data.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
R=results/phase8; M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))")
.venv/bin/python -m phase8.data --security-cap 6 --varied --no-references --extra-tasks --out $R/data3
.venv/bin/python -m mlx_lm lora --model "$M" --config configs/phase8-sft-a3.yaml --data $R/data3 --adapter-path adapters/phase8/a3 --iters 1000 > $R/train3.log 2>&1
if grep -q nan $R/train3.log; then echo "training diverged"; exit 1; fi
bash phase8/queue_dev.sh a3 1000 500
