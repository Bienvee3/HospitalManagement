#!/usr/bin/env bash
# Puts a published version in an environment, or goes back to an earlier one.
#   deploy.sh ENVIRONMENT VERSION              deploy, for example: test 0.3.0
#   deploy.sh ENVIRONMENT rollback [VERSION]   default: the version before the current one
#   deploy.sh ENVIRONMENT status
# ENVIRONMENT is test or production. Its settings are environment variables, as in the
# pipeline, or lines of .env.ENVIRONMENT. A variable wins over the file.
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE=${IMAGE:-ghcr.io/bienvee3/hospitalmanagement}
environment=${1:-}
action=${2:-}
project=${PROJECT:-hospital-$environment}
settings=.env.$environment
# Time, action, version, image, result. The runner keeps it outside its work folder, which
# is emptied before every job.
history=${DEPLOYMENTS_DIR:-.deployments}/$environment.log

say() { echo "[$environment] $*"; }
fail() {
  echo "[$environment] error: $*" >&2
  exit 1
}

env_file=()
if [[ -f $settings ]]; then env_file=(--env-file "$settings"); fi
compose() { docker compose -p "$project" "${env_file[@]}" "$@"; }

# Prints one setting, or nothing if it is missing.
setting() {
  if [[ -n ${!1:-} ]]; then
    echo "${!1}"
  elif [[ -f $settings ]]; then
    sed -n "s/^$1=//p" "$settings" | tr -d '\r'
  fi
}

running_image() { docker inspect --format '{{.Config.Image}}' "$project-app-1" 2> /dev/null || true; }

# Prints name@digest: a tag could mean another image tomorrow, a digest cannot.
find_image() {
  local digests
  docker pull -q "$IMAGE:$1" > /dev/null || return 1
  digests=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$IMAGE:$1")
  grep "^$IMAGE@" <<< "$digests"
}

record() { printf '%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$@" >> "$history"; }

# Reads the history as a stack: a deployment adds a version and a rollback removes them.
previous_image() {
  [[ -f $history ]] || return 0
  awk -F '\t' '
    $5 != "ok" { next }
    $2 == "rollback" { while (n > 0 && stack[n] != $4) n-- }
    stack[n] != $4 { stack[++n] = $4 }
    END { if (n > 1) print stack[n - 1] }' "$history"
}

version_of() { awk -F '\t' -v image="$1" '$4 == image { name = $3 } END { print name }' "$history"; }

# Replaces the running container and waits until the new one is healthy.
start() { APP_IMAGE=$1 compose up -d --no-build --no-deps --wait --wait-timeout 60 app 2>&1 | tail -n 1; }

# Ten rounds. The first request proves that the new image answers, not the old one.
# The second needs the page templates and the users table, and expects a refusal.
smoke_test() {
  local commit health status round
  commit=$(docker image inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$1" | sed -n 's/^APP_VERSION=//p')
  for round in {1..10}; do
    health=$(curl -sf -m 5 "$url/health") || health="no answer"
    if [[ $health != *'"status":"ok"'* || $health != *"\"version\":\"$commit\""* ]]; then
      say "smoke test, round $round: /health says: $health"
      return 1
    fi
    status=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -d 'username=smoke-test&password=wrong' "$url/login") || true
    if [[ $status != 401 ]]; then
      say "smoke test, round $round: the login answered $status instead of 401"
      return 1
    fi
  done
  say "smoke test passed: 10 of 10"
}

deploy() {
  local version=$1 image previous
  if [[ $environment == production && ! $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    fail "production accepts only releases, such as 0.3.0"
  fi
  image=$(find_image "$version") || fail "$version is not published in $IMAGE"
  previous=$(running_image)

  say "updating the database for $version before replacing anything"
  if ! APP_IMAGE=$image compose run --rm -T migrate; then
    record deploy "$version" "$image" failed
    fail "the migration failed and nothing was replaced. To go back a version, use rollback"
  fi

  say "replacing the application with $image"
  if start "$image" && smoke_test "$image"; then
    record deploy "$version" "$image" ok
    say "$version is running at $url after $SECONDS s"
    return
  fi

  record deploy "$version" "$image" failed
  compose logs --no-log-prefix --tail 20 app || true
  [[ -n $previous ]] || fail "$version does not work and there is no earlier version"
  say "$version does not work; going back to $previous"
  if start "$previous" && smoke_test "$previous"; then
    fail "$version was rejected; the earlier version is running again after $SECONDS s"
  fi
  fail "$version was rejected and the earlier version does not start either: act now"
}

# Changes only the application. The newer tables stay, and the older version ignores them.
rollback() {
  local image version
  if [[ -n ${1:-} ]]; then
    version=$1
    image=$(find_image "$version") || fail "$version is not published in $IMAGE"
  else
    image=$(previous_image)
    [[ -n $image ]] || fail "the history has no earlier version"
    version=$(version_of "$image")
    # The copy on this computer is enough, so this also works without the registry.
    docker image inspect "$image" > /dev/null 2>&1 || docker pull -q "$image"
  fi
  say "going back to $version"
  if start "$image" && smoke_test "$image"; then
    record rollback "$version" "$image" ok
    say "$version is running at $url after $SECONDS s"
  else
    record rollback "$version" "$image" failed
    fail "$version does not work either: act now"
  fi
}

show_status() {
  local image
  image=$(running_image)
  say "image: ${image:-none}"
  say "health: $(curl -s -m 5 "$url/health" || echo "no answer")"
  if [[ -f $history ]]; then tail -n 5 "$history"; fi
}

if [[ ! $environment =~ ^(test|production)$ || -z $action ]]; then
  sed -n '2,7s/^# //p' "$0" >&2
  exit 2
fi
for name in POSTGRES_PASSWORD APP_PORT; do
  [[ -n $(setting "$name") ]] || fail "$name is missing. Set it in the GitHub environment or in $settings"
done
url=http://127.0.0.1:$(setting APP_PORT)
mkdir -p "$(dirname "$history")"

case $action in
  rollback) rollback "${3:-}" ;;
  status) show_status ;;
  *) deploy "$action" ;;
esac
