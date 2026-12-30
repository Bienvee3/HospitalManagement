# Self-hosted runner (Lab 11)

The jobs that deploy run on the project's own computer, so a deployed version stays running.
Everything else runs on GitHub's computers.

## Which job runs where

| Job | Computer | Reason |
| :--- | :--- | :--- |
| Lint, tests, image, scan, release | GitHub's | Each job gets a clean computer with the tools installed. Code from a pull request never runs here |
| Deploy to `test` and `production`, maintenance | This one, label `deploy` | GitHub cannot reach a computer behind a home router; the runner asks GitHub for work instead |

The repository variable `DEPLOY_RUNNER` decides it: `["self-hosted","deploy"]`. A job needs
**all** the labels. Without the variable, the deployment goes back to GitHub's computers.

## Why it runs in a container

| | Program installed on the computer | Container (chosen) |
| :--- | :--- | :--- |
| Installation | By hand, in WSL | [`Dockerfile`](../runner/Dockerfile) and [`compose.yml`](../runner/compose.yml), in the repository |
| Tools | Whatever the computer has | GitHub's runner image plus Docker Compose |
| After a restart | Needs a service and an open WSL session | Docker starts it again |
| Removal | Files and a service to look for | One command |

It keeps its registration instead of taking a new one for every job. A runner that registers
again each time needs a stored token with administrator rights over the repository, which
every job could read. The cost is that something may survive between jobs; the source folder
is emptied before each one.

## Security

**Access to Docker is access to the whole computer.** The container has it, because deploying
requires it, so a job here could read any file. What protects the computer is deciding which
jobs arrive:

1. **Pull requests from outside need the owner's approval** before any workflow runs. Changes
   in `.github/` must be read before approving: a pull request can ask for this runner.
2. **Only deployment and maintenance use it**, from `main` and from `v*` tags.
3. **`main` accepts only reviewed changes** with all checks passed.
4. **It can be stopped** when it is not needed. Its jobs wait up to a day.

GitHub recommends self-hosted runners only for private repositories. This one is public
because the course requires it, so the first rule is not optional.

## Install

Docker Desktop must be running. Commands are for PowerShell, in the project folder.

```powershell
# 1. Every pull request from outside waits for approval
gh api -X PUT repos/Bienvee3/HospitalManagement/actions/permissions/fork-pr-contributor-approval -f approval_policy=all_external_contributors

# 2. Register, with a token that lasts one hour and is not stored
$env:RUNNER_TOKEN = gh api -X POST repos/Bienvee3/HospitalManagement/actions/runners/registration-token --jq .token
docker compose -f runner/compose.yml run --rm --build -e RUNNER_TOKEN runner register
Remove-Item Env:RUNNER_TOKEN

# 3. Start it, and send the deployments to it
docker compose -f runner/compose.yml up -d
gh variable set DEPLOY_RUNNER --body '[\"self-hosted\",\"deploy\"]'
```

## Operate

| Task | Command |
| :--- | :--- |
| Is it online? | `gh api repos/Bienvee3/HospitalManagement/actions/runners --jq '.runners[] \| .name, .status, .busy'` |
| What is it doing? | `docker compose -f runner/compose.yml logs --tail 20` |
| Stop, start | `docker compose -f runner/compose.yml stop`, and `start` |
| Update | Change the version in `runner/Dockerfile`, then `docker compose -f runner/compose.yml up -d --build` |

- **Updates:** the runner also updates itself, inside its container. GitHub stops sending jobs
  to a version that is too old, so the image should follow.
- **Disk:** [`maintenance.yml`](../.github/workflows/maintenance.yml) runs every Monday. It
  keeps the five newest images of this application and those in use. It does not use
  `docker system prune`, which would also delete stopped containers of other projects.
- **Limits:** two processors and 2 GB of memory. One job at a time.
- **History:** deployments are written in `.deployments/`, outside the runner's work folder,
  so a rollback by hand and the pipeline see the same list.

## Remove

```powershell
gh variable delete DEPLOY_RUNNER
$env:RUNNER_TOKEN = gh api -X POST repos/Bienvee3/HospitalManagement/actions/runners/remove-token --jq .token
docker compose -f runner/compose.yml run --rm -e RUNNER_TOKEN runner remove
Remove-Item Env:RUNNER_TOKEN
docker compose -f runner/compose.yml down -v
```
