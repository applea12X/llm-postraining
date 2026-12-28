#!/bin/bash
# One pass of the outside benchmark for each arm. Resumes by arm.
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
for x in base a7_avg_s8 base_prompted "base policy" "a7_avg_s8 policy" "$@"; do
  echo "$(date '+%F %T') outside $x"; .venv/bin/python -u -m phase10.outside gen $x || { echo "FAILED outside $x"; exit 1; }
done
