#!/usr/bin/env bash
# Checks version.sh in a temporary repository.
set -euo pipefail

script=$(cd "$(dirname "$0")" && pwd)/version.sh
repository=$(mktemp -d)
trap 'rm -rf "$repository"' EXIT
cd "$repository"
git init -q
commit() { git -c user.name=test -c user.email=test@example.com commit -q --allow-empty -m "$1"; }

failures=0
check() { # type, name, expected output
  local actual
  actual=$(GITHUB_REF_TYPE=$1 GITHUB_REF_NAME=$2 GITHUB_RUN_NUMBER=57 "$script" 2> /dev/null | xargs) || actual=rejected
  if [[ $actual == "$3" ]]; then
    echo "ok   $1 $2: $actual"
  else
    echo "FAIL $1 $2: expected '$3', got '$actual'"
    failures=$((failures + 1))
  fi
}

commit one
check branch main "VERSION=0.1.0-dev.57 CHANNEL=dev"
git tag v1.0.0
check branch main "VERSION=1.1.0-dev.57 CHANNEL=dev"
git tag v1.9.0
git tag v1.10.0
check branch main "VERSION=1.11.0-dev.57 CHANNEL=dev"
commit two
git tag v1.11.0-rc.1
check branch main "VERSION=1.12.0-dev.57 CHANNEL=dev"
git checkout -q HEAD~1
check branch main "VERSION=1.11.0-dev.57 CHANNEL=dev" # ignores tags of later commits

check tag v1.1.0 "VERSION=1.1.0 CHANNEL=release"
check tag v1.1.0-rc.1 "VERSION=1.1.0-rc.1 CHANNEL=rc"
for bad in v1.1 1.1.0 v01.1.0 v1.1.0-rc v1.1.0-rc.0 v1.1.0-beta.1 v1.1.0-dev.3 v1.1.0.1 vnext; do
  check tag "$bad" rejected
done

exit $((failures > 0))
