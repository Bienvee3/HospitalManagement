#!/usr/bin/env bash
# Plays the user during a deployment: asks for a page again and again, and measures how
# long it did not answer.
# Usage: probe.sh URL [SECONDS]
set -euo pipefail

url=$1
end=$((SECONDS + ${2:-60}))
total=0 failed=0 outage=0 down_since=""
last_ok=$(date +%s%N)

while ((SECONDS < end)); do
  total=$((total + 1))
  if curl -sf -m 2 -o /dev/null "$url"; then
    now=$(date +%s%N)
    if [[ -n $down_since ]]; then
      gap=$(((now - down_since) / 1000000))
      outage=$((outage + gap))
      echo "$(date +%T) back after $gap ms"
      down_since=""
    fi
    last_ok=$now
  else
    failed=$((failed + 1))
    if [[ -z $down_since ]]; then
      down_since=$last_ok
      echo "$(date +%T) no answer"
    fi
  fi
  sleep 0.1
done

if [[ -n $down_since ]]; then echo "still down at the end"; fi
echo "requests: $total, failed: $failed, without service: $outage ms"
