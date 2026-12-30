# Deployment (Lab 9)

One command puts a published version in an environment, checks it, and brings the previous
version back if it does not work:

```bash
./deploy/deploy.sh test 0.3.0          # deploy
./deploy/deploy.sh test rollback       # go back to the version before
./deploy/deploy.sh test status         # what is running, and the last changes
```

## Strategy: regular deployment

The old container stops and the new one starts. There is a short interruption, measured
below at about **2 seconds**.

| Criterion | This project | Consequence |
| :--- | :--- | :--- |
| Team | One person | The strategy must be easy to operate and explain |
| Hardware | One computer, one container | Blue-green needs double; rolling needs several copies |
| Traffic | A few staff members, no real patients yet | A canary would decide on a handful of requests |
| Tolerance to interruptions | Seconds are acceptable outside busy hours | No need to pay for zero downtime |
| Risk of a broken version | Low: this same image already started and passed every test in CI | The rollback is a second net, not the first |

**What was given up.** Every user meets a bad version, and rolling back interrupts the
service again. Blue-green would avoid the interruption but needs a proxy in front and a
second copy of the application. It becomes the better choice if the hospital works around
the clock and seconds matter. The other strategies were compared from the lab's theory;
only this one was measured here.

## Environments

| | Test | Production |
| :--- | :--- | :--- |
| Settings | `.env.test` | `.env.production` |
| Compose project | `hospital-test` | `hospital-production` |
| Accepts | Any published version | Only releases, such as `0.3.0` |

Both run the same image and have their own database, passwords, and port. They are a
prototype on the developer's computer, separate from the development stack. To create one,
copy `.env.example` to `.env.test` or `.env.production`, set the values, and give each a
different `APP_PORT`. Git ignores these files; the pipeline passes the same settings as
variables instead. The commands need Docker, `curl`, and Bash; on Windows, use Git Bash.

## What the command does

1. **Finds the version** in GHCR and from then on uses its digest, so the tag cannot start
   to mean another image.
2. **Updates the database** with the new version's migrations while the old application
   still serves. If this fails, nothing is replaced.
3. **Replaces the application** and waits up to 60 seconds for the health check.
4. **Runs the smoke test:** ten rounds of two requests. `/health` must report the commit of
   the new image and a working database. A login with a wrong password must be refused with
   401, which needs the page templates and the users table.
5. **Keeps it or goes back.** If step 3 or 4 fails, it prints the container's log, starts
   the previous image, tests it, and ends with an error code.
6. **Writes the result** in `.deployments/<environment>.log`: time, action, version, digest,
   and outcome.

## Rollback

`rollback` returns to the version before the current one. It ignores rejected versions, and
a second rollback goes further back instead of returning to the bad one. A version can also
be named: `rollback 0.2.0`. If the image is still on the computer, the registry is not needed.

**It changes only the application, never the database.** Deploying `0.2.0` over a newer
database fails, because that image does not know the later migrations
(`Can't locate revision identified by '0003'`). `rollback` skips the migrations, so the
older version starts and ignores the newer tables. No data is lost.

This works only under one rule: **a migration may add, but not remove or rename, anything
that the previous version uses.** Removing a column takes two releases: the first stops
using it and the second deletes it. The rule is checked in the review of the pull request.

Never run `docker compose up` by hand in these environments: it does not know which version is
deployed, and it runs the migrations. After a restart of the computer nothing is needed,
because Docker starts the same containers again (`restart: unless-stopped`).

## Who decides

The [pipeline](pipeline.md) deploys every merge and every candidate to `test`. A release waits
in the GitHub environment `production` until the owner has tried it in `test` and approves,
outside busy hours.

Anyone with access to the computer and this page can run a rollback, without asking first:
restoring the service comes before finding the cause. Withdrawing the version afterwards is
described in [Publishing](publishing.md#withdrawing-a-bad-release).

**Watch after deploying:** `status`, the application log
(`docker logs --since 10m hospital-production-app-1`), and one real login. A fault in 1 of
100 requests passes a ten-round smoke test. Finding it needs monitoring, which this project
does not have yet.

## Rehearsal

Run on 30 December 2026 on the development computer (Windows 11, Docker Desktop), with the
published images. [`probe.sh`](../deploy/probe.sh) asked for the login page about five times
per second and measured the time without a correct answer.

| Change | Command took | Users without service | Result |
| :--- | ---: | ---: | :--- |
| `0.2.0` → `0.3.0` | 16 s | **1.9 s** | Deployed |
| Rollback to `0.2.0` | 12 s | **1.9 s** | Older version on the newer database |
| Version whose login page fails | 25 s | **10.5 s** | Rejected by the smoke test, previous version back |
| Version that never becomes healthy | 57 s | **42.2 s** | Rejected by the health check, previous version back |

- **Data survived:** a patient and a doctor registered in `0.3.0` were still there after
  going back to `0.2.0` and forward again.
- **`0.2.0` worked on the newer database:** its end-to-end and login tests passed.
- **The slowest failure is a container that never answers.** Docker needs about 40 seconds to
  call it unhealthy. The image now checks every second while it starts, instead of every
  five, so a good version is confirmed sooner. A shorter limit would also reject a version
  that is only slow to start.

[`test_deploy.sh`](../deploy/test_deploy.sh) repeats the failures automatically: 15 cases
with good and broken versions, in a temporary registry and database. CI runs it on every
pull request, before an image can be published.

## Limits

- The pipeline deploys on GitHub's computers, where nothing stays running. The runner that lets
  GitHub reach this computer belongs to Lab 11; until then, these copies are deployed by hand.
- There is no backup before a migration. PostgreSQL undoes a migration that fails halfway,
  but not one that succeeds and deletes the wrong thing.
- Two deployments to the same environment at the same time are not prevented.
