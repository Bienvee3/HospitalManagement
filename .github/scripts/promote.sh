#!/usr/bin/env bash
# Gives the image that CI tested for COMMIT its version names. It never builds.
# Usage: IMAGE=... COMMIT=... VERSION=... [LATEST=true] promote.sh [--check]
set -euo pipefail

# Prints the digest of a tag, or nothing if the tag does not exist. Any other error stops.
digest() {
  local output
  if output=$(docker buildx imagetools inspect "$1" --format '{{.Manifest.Digest}}' 2>&1); then
    echo "$output"
  elif [[ $output != *"not found"* ]]; then
    echo "error: cannot read $1: $output" >&2
    return 1
  fi
}

tested=$(digest "$IMAGE:sha-$COMMIT")
if [[ -z $tested ]]; then
  echo "error: no tested image for commit $COMMIT" >&2
  exit 1
fi

published=$(digest "$IMAGE:$VERSION")
if [[ -n $published && $published != "$tested" ]]; then
  echo "error: $VERSION is already published with other content ($published)" >&2
  exit 1
fi

echo "$IMAGE@$tested"
if [[ ${1:-} == --check ]]; then exit 0; fi

names=("$VERSION")
if [[ $VERSION != *-* ]]; then
  names+=("${VERSION%.*}")
  if [[ ${LATEST:-false} == true ]]; then names+=(latest); fi
fi

# Without --prefer-index=false, Buildx wraps the image in an index and the digest changes.
docker buildx imagetools create --prefer-index=false \
  "${names[@]/#/--tag=$IMAGE:}" "$IMAGE@$tested"

for name in "${names[@]}"; do
  found=$(digest "$IMAGE:$name")
  echo "$name $found"
  [[ $found == "$tested" ]]
done
