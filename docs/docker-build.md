# Building the container image (Lab 6)

## Commands

Written for Bash; on Windows, use Git Bash.

Run the application and its database:

```bash
cp .env.example .env          # then set POSTGRES_PASSWORD (letters and digits)
docker compose up -d --build --wait
curl http://localhost:8000/health
docker compose down           # add -v to delete the database as well
```

Lint and test, then build and tag a version:

```bash
docker build --target test .
docker build \
  --build-arg APP_VERSION=0.2.0 \
  --build-arg GIT_COMMIT="$(git rev-parse HEAD)" \
  -t hospital-management:0.2.0 .
```

Update the locked dependencies after editing a `requirements*.in` file:

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "${PWD}:/w" -w /w python:3.13.18-slim-trixie sh -c '
  pip install pip-tools &&
  pip-compile --strip-extras --generate-hashes -o requirements.txt requirements.in &&
  pip-compile --strip-extras --generate-hashes --allow-unsafe -o requirements-dev.txt requirements-dev.in'
```

## Stages

| Stage | What it does | In the final image? |
| :--- | :--- | :--- |
| `build` | Installs the locked dependencies into `/venv`, then copies the source | Only `/venv` and `app/` are copied out |
| `test` | Adds Ruff and pytest; runs lint, format check, and unit tests | No. BuildKit skips it unless `--target test` is used |
| `final` | Clean base image without `pip`, non-root user, virtual environment, source | Yes |

A failing check makes `docker build --target test` exit with a non-zero code. This
was verified by breaking an assertion: the build stopped with exit code 1.

## Decisions

- **Base image `python:3.13.18-slim-trixie`:** the official image on Debian. The
  full image adds compilers and headers that the locked packages do not need,
  because all of them ship ready-made wheels. Alpine was not chosen because it
  uses musl instead of glibc, and some Python packages offer no wheel for it. The
  exact patch version is pinned, never `latest`.
- **Locked dependencies:** `requirements.txt` fixes every version and its hash, and
  `--require-hashes` rejects a package whose content changed.
- **Non-root:** the process runs as UID 10001 and cannot write to `/srv`.
- **Exec-form entrypoint:** Uvicorn is process 1 and receives `SIGTERM` directly.
  `docker compose stop` took 1 second and the exit code was 0.
- **No `pip` in the final image:** the application installs nothing, and the libraries
  bundled with `pip` had known vulnerabilities. See [Publishing](publishing.md#vulnerability-scan).
- **`ARG` values last:** changing the version or commit rebuilds no layer.
- **`/health`** returns 503 when the database is unreachable, so an instance that
  cannot serve requests is not reported as healthy.
- **Migrations:** a `migrate` service with the same image updates the tables once and
  exits. The application starts only if it succeeds, so it never meets an old schema.
- **Compose:** the migration waits for a healthy database, only the application
  port is published, and only on `127.0.0.1`.

## Measurements

Taken on 28 December 2026 with Docker 29.9.2. *Naive* copies everything and then
installs; *cache* copies `requirements.txt` first. Both use the full
`python:3.13.18` image. Sizes are those shown by `docker images`.

| Image | Size | Build tools included | User | Rebuild after a source edit |
| :--- | ---: | :---: | :--- | ---: |
| Naive | 1.73 GB | Yes | root | 13.1 s |
| Cache | 1.73 GB | Yes | root | 1.3 s |
| **Multi-stage (this project)** | **273 MB** | No | 10001 | 2.7 s |

Layer order saves the time and the base image saves the space. The multi-stage
rebuild is slightly slower than *cache* because the source is copied twice.

### Layer cache

| Change | `COPY requirements.txt` | `pip install` | `COPY app/` | Final `/venv` |
| :--- | :--- | :--- | :--- | :--- |
| Nothing | Cached | Cached | Cached | Cached |
| Source file | Cached | Cached | Rebuilt | Cached |
| `requirements.txt` | Rebuilt | Rebuilt | Rebuilt | Rebuilt |
| Base image version | Rebuilt | Rebuilt | Rebuilt | Rebuilt |
| `APP_VERSION` | Cached | Cached | Cached | Cached |

### Build context

`.dockerignore` reduces the context from 1.3 MB and 160 files to 76 kB and 10 files. It also keeps
`.env` out of every image.

## Publishing

GitHub Actions publishes the image to the GitHub Container Registry after a merge
into `main` and gives it a version when a `v*` tag is pushed. See
[Publishing](publishing.md).

## Secrets

A build argument is not a secret. An image built with `--build-arg TOKEN=abc123`
showed the value in plain text in `docker history --no-trunc`. The same image
built with `RUN --mount=type=secret` did not. This image needs no secret to build;
the database password is supplied only when the container starts.

## Recovery

| Test | Result |
| :--- | :--- |
| Application process killed with `SIGKILL` | Healthy again after 1.3 s (NFR-02 allows 30 s) |
| Database stopped | `/health` returned 503 in about 4 s, the time Docker takes to report that the name `db` does not exist |
| Database started again | `/health` returned 200 without restarting the application |
