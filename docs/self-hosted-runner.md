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
'["self-hosted","deploy"]' | gh variable set DEPLOY_RUNNER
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
- **Limits:** two processors and 2 GB of memory. One job at a time; when several arrive
  together, the next one can take a minute to start.
- **History:** deployments are written in `.deployments/`, outside the runner's work folder,
  so a rollback by hand and the pipeline see the same list.

## Problems, reproduced on purpose

Run on 30 December 2026 on this runner, in [one workflow
run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52841450049) of a temporary
branch. The last two were tried on the computer itself.

| Problem | What it shows | Cause | Correction |
| :--- | :--- | :--- | :--- |
| Missing tool | `dotnet: command not found` | The image has only what was installed: `git`, `curl`, `jq`, Python, and Docker, but no Node, .NET, or Java | Add it to the image, or use a `setup-*` action |
| Missing path | `mytool: command not found`, although `.bashrc` includes its folder | A job does not read `.bashrc` | Write the folder to `$GITHUB_PATH` |
| Leftover | `The container name "/drill-leftover" is already in use` | The previous step left its container behind | Remove it in a step with `if: always()` |
| Empty folder | A container started by the job sees nothing in the job's folder, **without any error** | Docker looks for that path on the computer, not in the runner. It created an empty folder owned by root | Send the files as a stream, or avoid the mount, as `deploy.sh` does |
| No runner with the labels | The job stays **queued**, also without any error | No runner has the label `gpu` | Correct the label and cancel the run |
| `localhost` | `Failed to connect to 127.0.0.1 port 8081` | Inside a normal container, `localhost` is the container | `network_mode: host` |
| The tests changed the real history | Invented versions in `.deployments/test.log` | `test_deploy.sh` inherited `DEPLOYMENTS_DIR` from the runner | The script now ignores it; the history was restored |

**What it remembers.** A counter in the home folder gave 1 and then 2 in two jobs: they share
the computer. After creating the container again the counter was gone, but GitHub still
recognised the same runner, because only its registration is kept outside.

## Evidence

| Check | Result |
| :--- | :--- |
| Deployment to `test` from GitHub | `0.4.0-dev.29` in 18 seconds, and it is still running |
| The 15 cases of `test_deploy.sh`, inside the runner | All passed |
| Interruption for users, measured with `probe.sh` | 2.6 seconds |
| Rollback by hand after a deployment by the runner | Returned to `0.3.0` with the shared history |

## Remove

```powershell
gh variable delete DEPLOY_RUNNER
$env:RUNNER_TOKEN = gh api -X POST repos/Bienvee3/HospitalManagement/actions/runners/remove-token --jq .token
docker compose -f runner/compose.yml run --rm -e RUNNER_TOKEN runner remove
Remove-Item Env:RUNNER_TOKEN
docker compose -f runner/compose.yml down -v
```
