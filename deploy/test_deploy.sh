#!/usr/bin/env bash
# Checks deploy.sh with good and broken versions of the image hospital-management:local,
# in a temporary folder, project, and registry.
set -euo pipefail
source_folder=$(cd "$(dirname "$0")/.." && pwd)
sandbox=$(mktemp -d)
export PROJECT=deploy-check IMAGE=localhost:5055/hospital
# The CI job sets its own settings, and the runner its own history. Neither may be used here.
unset POSTGRES_PASSWORD SEED_PASSWORD APP_PORT DEPLOYMENTS_DIR
url=http://127.0.0.1:8055

# shellcheck disable=SC2329 # the trap calls it
clean() {
  docker compose -p "$PROJECT" --env-file .env.test down -v > /dev/null 2>&1 || true
  docker rm -f deploy-check-registry > /dev/null 2>&1 || true
  docker images --format '{{.Repository}}:{{.Tag}}' "$IMAGE" | xargs -r docker rmi > /dev/null 2>&1 || true
  cd / && rm -rf "$sandbox"
}
trap clean EXIT

cd "$sandbox"
mkdir deploy
cp "$source_folder/deploy/deploy.sh" deploy/
cp "$source_folder/compose.yml" .
printf 'POSTGRES_PASSWORD=check\nSEED_PASSWORD=check\nAPP_PORT=8055\n' > .env.test
echo "APP_PORT=8055" > .env.production # its password comes from a variable, as in the pipeline

docker run -d --name deploy-check-registry -p 127.0.0.1:5055:5000 registry:2.8.3 > /dev/null

# publish BASE VERSION [DOCKERFILE LINES]: an image like BASE plus one change
publish() {
  local base=$1
  shift
  printf 'FROM %s\nENV APP_VERSION=commit-of-%s\nUSER root\n%b\nUSER 10001\n' "$base" "$1" "${2:-}" |
    docker build -q -t "$IMAGE:$1" - > /dev/null
  docker push -q "$IMAGE:$1" > /dev/null
}
migration() { # REVISION PREVIOUS STATEMENT
  printf 'RUN printf "from alembic import op\\\\nrevision = \\"%s\\"\\\\ndown_revision = \\"%s\\"\\\\ndef upgrade(): op.execute(\\"%s\\")\\\\n" > app/migrations/versions/%s.py' "$1" "$2" "$3" "$1"
}
newest=$(docker run --rm --entrypoint sh hospital-management:local -c 'ls app/migrations/versions' | sed -n 's/^\([0-9]*\)_.*/\1/p' | sort | tail -n 1)

publish hospital-management:local 1.0.0
publish "$IMAGE:1.0.0" 1.1.0 "$(migration check1 "$newest" 'CREATE TABLE added_later (id int)')"
publish "$IMAGE:1.1.0" 1.2.0 'HEALTHCHECK --interval=1s --retries=2 CMD ["false"]'
publish "$IMAGE:1.1.0" 1.3.0 'RUN rm app/templates/login.html'
publish "$IMAGE:1.1.0" 1.4.0 "$(migration check2 check1 'SELECT * FROM missing_table')"
publish "$IMAGE:1.1.0" 1.5.0-rc.1

failures=0
# check NAME, EXPECTED EXIT CODE, VERSION THAT MUST ANSWER, TEXT IN THE OUTPUT, ARGUMENTS
check() {
  local name=$1 code=$2 version=$3 text=$4 actual=0 output health
  shift 4
  output=$(deploy/deploy.sh "$@" 2>&1) || actual=$?
  health=$(curl -s -m 5 "$url/health") || health="no answer"
  if [[ $actual == "$code" && $health == *"$version"* && $output == *"$text"* ]]; then
    echo "ok   $name"
  else
    echo "FAIL $name: exit code $actual, health: $health"
    echo "$output"
    failures=$((failures + 1))
  fi
}

check "a version that does not exist is refused" 1 "no answer" "is not published" test 9.9.9
check "a missing password is reported first" 1 "no answer" "POSTGRES_PASSWORD is missing" production 1.0.0
POSTGRES_PASSWORD=check check "production refuses a candidate" 1 "no answer" "only releases" production 1.5.0-rc.1
check "the first deployment works" 0 commit-of-1.0.0 "10 of 10" test 1.0.0
check "there is nothing to go back to yet" 1 commit-of-1.0.0 "no earlier version" test rollback
check "a new version replaces the old one" 0 commit-of-1.1.0 "10 of 10" test 1.1.0
check "rollback works with the newer schema" 0 commit-of-1.0.0 "going back to 1.0.0" test rollback
check "a second rollback does not return to the bad version" 1 commit-of-1.0.0 "no earlier version" test rollback
check "a version that was rolled back can be deployed again" 0 commit-of-1.1.0 "10 of 10" test 1.1.0
check "an unhealthy version is replaced by the earlier one" 1 commit-of-1.1.0 "1.2.0 was rejected" test 1.2.0
check "a healthy version with a broken login is rejected" 1 commit-of-1.1.0 "answered 500" test 1.3.0
check "a failed migration replaces nothing" 1 commit-of-1.1.0 'relation "missing_table" does not exist' test 1.4.0
check "deploying an older version is refused by the migration" 1 commit-of-1.1.0 "use rollback" test 1.0.0
check "rollback ignores the rejected versions" 0 commit-of-1.0.0 "going back to 1.0.0" test rollback
check "rollback accepts a version" 0 commit-of-1.1.0 "going back to 1.1.0" test rollback 1.1.0

exit $((failures > 0))
