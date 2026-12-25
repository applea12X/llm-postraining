#!/bin/bash
# usage: on_power.sh COMMAND...   Starts COMMAND once on mains power and pauses it whenever power is lost.
set -m
ac() { pmset -g batt | grep -q "AC Power"; }
until ac; do sleep 20; done
echo "power on $(date '+%T')"
"$@" & P=$!
trap 'kill -CONT -$P; kill -TERM -$P' TERM INT
on=1
while kill -0 $P 2>/dev/null; do
  if ac; then [ $on = 1 ] || { kill -CONT -$P; on=1; echo "resumed $(date '+%T')"; }
  else [ $on = 0 ] || { kill -STOP -$P; on=0; echo "paused $(date '+%T')"; }; fi
  sleep 10
done
wait $P
