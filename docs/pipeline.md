# Pipeline (Lab 10)

From a change to a running version. The image is built once; everything after that only
gives the same image new names and new places to run.

```mermaid
flowchart LR
  subgraph pr [Pull request]
    A[Lint and unit] --> B[Integration] --> C[Image, E2E, UI, scan]
  end
  subgraph main [Merge into main]
    D[The same three jobs] --> E[Publish the image] --> F[Deploy to test]
  end
  subgraph tag [Tag v*]
    G[Check the tag] --> H[Promote and release] --> I{Candidate or release?}
    I -->|candidate| J[Deploy to test]
    I -->|release| K[Wait for approval] --> L[Deploy to production]
  end
  pr --> main --> tag
```

## Workflows

| File | Starts with | Job | Needs | May write |
| :--- | :--- | :--- | :--- | :--- |
| [`ci.yml`](../.github/workflows/ci.yml) | Pull request, push to `main`, by hand | Lint and unit tests | – | – |
| | | Integration tests | Unit | – |
| | | Image and end-to-end tests | Integration | Packages |
| | Push to `main` only | Test environment | Image | – |
| [`release.yml`](../.github/workflows/release.yml) | Tag `v*` | Check the tag and find the tested image | – | – |
| | | Promote the image and create the release | Check | Packages, releases |
| | | Production, or Test environment for a candidate | Promote | – |
| [`deploy.yml`](../.github/workflows/deploy.yml) | Only when another workflow calls it | Deploy to the environment it receives | – | – |

- **The logic is in scripts** ([`deploy.sh`](../deploy/deploy.sh),
  [`version.sh`](../.github/scripts/version.sh),
  [`promote.sh`](../.github/scripts/promote.sh)), so the same command runs on a laptop.
- **One deployment job, called twice.** Only the environment and the version change.
- **A pull request never publishes or deploys:** `deploy.yml` has no trigger of its own.
- **Jobs share no files.** The version travels as a job output, the image through the
  registry, and reports as artifacts, which expire after 90 days.
- **A release keeps its reports.** Before promoting the image,
  [`reports.sh`](../.github/scripts/reports.sh) downloads the reports of the CI run that
  tested that commit. They are attached to the release, where they do not expire.
- **Every deployment leaves a log,** also when it fails: the artifact `deployment-log`. GitHub
  hides secrets only in its own log, so a step replaces them in the file before it is saved.
- **A new push cancels the previous run** of the same pull request, never a run on `main`.
- **The jobs run one after another**, although unit and integration could start together.
  That would save about 30 seconds in a good run and waste a machine in a bad one.
- **Dependabot** proposes updates of the actions once a week, in one pull request.

The file is called `ci.yml` and not `pipeline.yml` as in the lab. GitHub counts runs per
file, and that number is part of the version: after a new name, `0.4.0-dev.24` would be
followed by `0.4.0-dev.1`, and later the same version would mean two different images.

## Environments, variables, and secrets

| Name | Kind | Where | Used for |
| :--- | :--- | :--- | :--- |
| `POSTGRES_PASSWORD` | Secret | `test` and `production`, different values | The database of that environment |
| `SEED_PASSWORD` | Secret, optional | `test` and `production` | Demonstration accounts |
| `APP_PORT` | Variable | `test` 8081, `production` 8080 | Port of the application |
| `DEPLOY_RUNNER` | Variable | Repository | Computer that deploys: `["self-hosted","deploy"]`. Without it, one of GitHub's, where nothing stays running |
| `GITHUB_TOKEN` | Created by GitHub for each run | – | Publishing the image and the release |

`test` has no rules. `production` accepts only `v*` tags and waits for the owner.
A secret reaches the container when it starts and is never part of the image. GitHub hides
secrets in the log, but only their exact text: that protects against an accident, not
against a workflow that wants to reveal them.

To set or replace the secrets from the local settings, without showing them (PowerShell):

```powershell
Get-Content .env.test | Where-Object { $_ -match 'PASSWORD' } | gh secret set -f - --env test
Get-Content .env.production | Where-Object { $_ -match 'PASSWORD' } | gh secret set -f - --env production
```

PostgreSQL stores its password when the database is created. Changing the secret later does
not change it there.

## How to release

1. Merge the change into `main` and wait for **Test environment** to pass.
2. Create the candidate and then the release tag, as in
   [Publishing](publishing.md#how-a-release-is-made).
3. Open the run in **Actions → Release → Review deployments**, select `production`, and
   approve. Rejecting it stops the deployment; the release stays published.

## How to roll back

On the computer that runs the application, in the project folder, with Git Bash:

```bash
./deploy/deploy.sh production status     # 1. what is running now
./deploy/deploy.sh production rollback   # 2. return to the version before
./deploy/deploy.sh production status     # 3. "status":"ok" and the older version
```

It takes about 12 seconds, with 2 seconds without service, and it needs neither GitHub nor
anyone's approval. If step 2 fails, name a version that worked:
`./deploy/deploy.sh production rollback 0.3.0`. Never delete the database volume.
Afterwards, [withdraw the release](publishing.md#withdrawing-a-bad-release).

If the new version failed during its deployment, there is nothing to do: the script already
went back and the job is red. [Deployment](deployment.md) explains how it works.

## What each failure stops

| Failure | Red | Skipped | What survived | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| Unit test | Unit | Integration, image | Merge blocked | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339226561) |
| Code that cannot be read | Unit, in Ruff | Integration, image | Merge blocked | Python has no separate build |
| Dockerfile | Image, at the build | Tests of the image, publishing, deployment | Nothing published | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52827521248) |
| End-to-end test | Image, after the build | Publishing | Nothing published | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339372255) |
| Tag on an untested commit | Check | Promotion | No version, no release | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52626202082) |
| Reports of the commit missing or expired | Promotion, in its first step | The rest of the job, deployment | No version, no release | Local run of `reports.sh` |
| Tag `v1.0` | Check | Promotion | No version, no release | Local run of `version.sh` |
| Secret missing in the environment | Deployment, in its first line | – | The running version is not touched | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52827504279) |
| Two pushes to one pull request | None: the first run is cancelled | Its remaining jobs | The second run | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52779756863) |

The merge stays blocked because **every** job is a required check. GitHub accepts a skipped
check as if it had passed, so requiring only the last job would let a failed test through.

## What broke, and why

| Symptom | Cause | Correction |
| :--- | :--- | :--- |
| `Permission denied` when running a script | Windows does not record that a file is executable | `git update-index --chmod=+x` |
| The promoted image had another digest | `imagetools create` wraps the image in an index | `--prefer-index=false`, and compare the digests |
| Going back to `0.2.0` failed with `Can't locate revision` | The older image does not know the newer migrations | The rollback skips the migrations |
| A new release would sort before its candidate | The version rule ignored candidates | They count as tags |

## Limits

- **The computer must be on.** Deployments run on the
  [project's own computer](self-hosted-runner.md). If it is off, they wait up to a day.
- **The approval is a pause, not a second opinion:** the owner approves their own release.
