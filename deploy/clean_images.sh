#!/usr/bin/env bash
# Removes old images of this application from this computer. Keeps the newest ones, so a
# rollback needs no download, and those that any container uses. Touches no other image.
set -euo pipefail
IMAGE=${IMAGE:-ghcr.io/bienvee3/hospitalmanagement}
KEEP=${KEEP:-5}

used=$(docker ps -aq | xargs -r docker inspect --format '{{.Image}}' | sort -u)
images=$(docker images --no-trunc --format '{{.ID}}' "$IMAGE" | awk '!seen[$0]++') # newest first
removed=0
for id in $(tail -n "+$((KEEP + 1))" <<< "$images"); do
  if grep -q "$id" <<< "$used"; then continue; fi
  # By name and not by ID: the same image may have a name in another project.
  names=$(docker image inspect --format '{{range .RepoTags}}{{println .}}{{end}}{{range .RepoDigests}}{{println .}}{{end}}' "$id" |
    grep "^${IMAGE}[:@]")
  for name in $names; do # removing the last tag can already remove the digest
    if docker image inspect "$name" > /dev/null 2>&1; then docker rmi "$name" > /dev/null; fi
  done
  removed=$((removed + 1))
done
echo "removed $removed, kept $(docker images --no-trunc --format '{{.ID}}' "$IMAGE" | sort -u | grep -c .)"
