#!/usr/bin/env bash
# register: connects this runner to the repository. Needs a one-hour token in RUNNER_TOKEN.
# run:      waits for jobs with the saved registration.
# remove:   disconnects it. Needs a removal token in RUNNER_TOKEN.
set -euo pipefail
cd /home/runner
files=(.runner .credentials .credentials_rsaparams)

restore() {
  [[ -f /registration/.runner ]] || { echo "error: this runner is not registered" >&2; exit 1; }
  (cd /registration && cp -p "${files[@]}" /home/runner/)
}
need_token() { [[ -n ${RUNNER_TOKEN:-} ]] || { echo "error: RUNNER_TOKEN is empty" >&2; exit 1; }; }

case ${1:-run} in
  register)
    need_token
    ./config.sh --unattended --replace --url "$REPOSITORY_URL" --token "$RUNNER_TOKEN" \
      --name hospital-deploy --labels deploy
    # Outside the container, so that a new container is still the same runner.
    cp -p "${files[@]}" /registration/
    ;;
  run)
    restore
    exec ./run.sh
    ;;
  remove)
    need_token
    restore
    ./config.sh remove --token "$RUNNER_TOKEN"
    (cd /registration && rm -f "${files[@]}")
    ;;
  *) exec "$@" ;;
esac
