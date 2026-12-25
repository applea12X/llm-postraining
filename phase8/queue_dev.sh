#!/bin/bash
# usage: queue_dev.sh RUN STEP...   Waits for training, then samples development suites per checkpoint.
set -e
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
RUN=$1; shift
A=adapters/phase8/$RUN
while pgrep -f "^[^ ]*[Pp]ython[^ ]* -m mlx_lm lora.*$A" >/dev/null; do sleep 5; done
[ -f "$A/adapters.safetensors" ] || { echo "no final weights in $A"; exit 1; }
for s in "$@"; do
  D=${A}_$s; mkdir -p "$D"
  cp "$A/adapter_config.json" "$D/"; cp "$A/$(printf %07d $s)_adapters.safetensors" "$D/adapters.safetensors"
  .venv/bin/python -u -m phase8.evaluate gen --arm ${RUN}_$s --adapter "$D" --stage dev
done
