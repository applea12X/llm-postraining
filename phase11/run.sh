#!/bin/bash
# bash phase11/run.sh b1 1600 2400 3200     Train one adapter, average its checkpoints and answer every development suite.
export HF_HUB_OFFLINE=1 PYTHONHASHSEED=0
N=$1; shift; R=results/phase11; A=adapters/phase8; PY=".venv/bin/python -u -m"
M=$(.venv/bin/python -c "from experiment_v2.capability import snapshot; print(snapshot('7B'))") || exit 1
stop() { echo "FAILED $1"; exit 1; }
echo "$(date '+%F %T') training $N"
$PY phase9.train --model "$M" --config configs/phase11-sft-$N.yaml --data $R/data1 --adapter-path $A/$N --iters "${@: -1}" > $R/train_$N.log 2>&1 || stop training
$PY phase8.average --run $N --steps "$@" --scale 8 --out $A/${N}_avg_s8 || stop averaging
echo "$(date '+%F %T') scoring $N"
$PY phase11.sample held ${N}_avg_s8 --n 8 || stop held
$PY phase10.outside gen ${N}_avg_s8 || stop outside
$PY phase11.suites gen ${N}_avg_s8 || stop suites
echo "$(date '+%F %T') DONE $N"
