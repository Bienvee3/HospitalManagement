#!/usr/bin/env bash
# Puts the reports of the CI run that tested COMMIT in reports-VERSION.zip and prints the
# address of that run. It stops if a report is missing.
# Usage: COMMIT=... VERSION=... reports.sh
set -euo pipefail

names=(unit-reports integration-reports e2e-reports)

run=$(gh api "repos/{owner}/{repo}/actions/workflows/ci.yml/runs?head_sha=$COMMIT&event=push" \
  --jq '.workflow_runs[0] // empty | "\(.id) \(.html_url)"')
if [[ -z $run ]]; then
  echo "error: no CI run on main for commit $COMMIT" >&2
  exit 1
fi

folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
for name in "${names[@]}"; do
  if ! gh run download "${run%% *}" --name "$name" --dir "$folder/$name"; then
    echo "error: $name is missing in ${run#* }. Reports expire after 90 days; release a newer commit" >&2
    exit 1
  fi
done

file=$PWD/reports-$VERSION.zip
(cd "$folder" && zip -qr "$file" "${names[@]}")
echo "${run#* }"
