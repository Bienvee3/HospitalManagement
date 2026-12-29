#!/usr/bin/env bash
# Prints the version and channel of this run, taken from Git and never typed by hand.
set -euo pipefail

if [[ $GITHUB_REF_TYPE == tag ]]; then
  number='(0|[1-9][0-9]*)'
  if [[ $GITHUB_REF_NAME =~ ^v$number\.$number\.$number$ ]]; then
    channel=release
  elif [[ $GITHUB_REF_NAME =~ ^v$number\.$number\.$number-rc\.[1-9][0-9]*$ ]]; then
    channel=rc
  else
    echo "error: '$GITHUB_REF_NAME' is not vMAJOR.MINOR.PATCH or vMAJOR.MINOR.PATCH-rc.N" >&2
    exit 1
  fi
  version=${GITHUB_REF_NAME#v}
else
  # A candidate counts too: after v0.2.0-rc.1, main already works towards 0.3.0.
  # Otherwise new commits would become 0.2.0-dev.N, which sorts before the candidate.
  last=$(git tag --merged HEAD | sed -nE 's/^v([0-9]+\.[0-9]+\.[0-9]+)(-rc\.[0-9]+)?$/\1/p' | sort -V | tail -1)
  IFS=. read -r major minor _ <<< "${last:-0.0.0}"
  version=$major.$((minor + 1)).0-dev.$GITHUB_RUN_NUMBER
  channel=dev
fi

echo "VERSION=$version"
echo "CHANNEL=$channel"
