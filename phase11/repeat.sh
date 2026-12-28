#!/bin/bash
# Frozen Phase 10 seeds (a8, a9), then the same SeCodePLT answers for each.
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
bash phase10/run.sh || exit 1
bad=0
for n in 8 9; do
  .venv/bin/python -u -m phase10.outside gen a${n}_avg_s8 || { echo "FAILED outside a$n"; bad=1; }
done
echo "$(date '+%F %T') DONE repeat"; exit $bad
