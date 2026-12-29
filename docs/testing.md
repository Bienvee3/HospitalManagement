# Testing and continuous integration (Lab 7)

## Test levels

| Level | Folder | What is real | What only this level finds here |
| :--- | :--- | :--- | :--- |
| Unit | `tests/unit` | One process, no database | Wrong status code or response body, startup without configuration |
| Integration | `tests/integration` | The application and PostgreSQL 17 | Wrong connection URL, a pool that does not recover from dropped connections |
| End-to-end | `tests/e2e` | The built image, started with Compose | Wrong port or entry point, missing file or build argument |

A check belongs to the cheapest level that can catch the mistake.

## Running the tests

Docker is the only requirement. Commands are for Bash; on Windows, use Git Bash.

```bash
# Lint, format check, and unit tests with the coverage gate
docker build --target test -t hospital-management:test .

# Integration tests against a throwaway database
docker run -d --rm --name hm-test-db -e POSTGRES_PASSWORD=test postgres:17.11-alpine
until docker exec hm-test-db pg_isready -h localhost -U postgres; do sleep 1; done
docker run --rm --network container:hm-test-db \
  -e DATABASE_URL=postgresql+psycopg://postgres:test@localhost/postgres \
  hospital-management:test pytest tests/integration
docker stop hm-test-db

# End-to-end test against the running stack
docker compose up -d --build --wait
docker run --rm --network hospital-management_default \
  -e BASE_URL=http://app:8000 hospital-management:test pytest tests/e2e
```

## Pipeline

[`ci.yml`](../.github/workflows/ci.yml) runs on every pull request and on every
push to `main`.

| Job | Contents | Starts when |
| :--- | :--- | :--- |
| Lint and unit tests | Ruff, unit tests, coverage gate | At once |
| Integration tests | PostgreSQL service container | Unit job passed |
| Image and end-to-end tests | Builds the image, starts it with Compose, tests it over HTTP | Integration job passed |

- **`needs`** chains the jobs, so a failed unit test stops the slower ones.
- **One build:** the job tests the image it built and publishes that same image,
  never a second build.
- **Publishing:** only a push to `main` publishes, after every test has passed, to
  `ghcr.io/bienvee3/hospitalmanagement` with the tags `main` and `sha-<commit>`. A
  pull request never publishes. Release tags such as `0.2.0` belong to Lab 8.
- **`docker compose up --wait`** waits for the health check, so the first test
  does not run against a container that is still starting.
- **`if: always()`** uploads test reports, the coverage report, and container logs
  as artifacts, also after a failure.
- **Least privilege:** the workflow token can only read the repository, except in
  the third job, which may also write packages.
- **Required checks:** branch protection on `main` demands all three jobs,
  including from administrators.

The jobs run on GitHub-hosted runners. The self-hosted runner belongs to Lab 11.

## Coverage gate

The unit job fails below **80%** line and branch coverage of `app/`. The current
value is 96%. The margin leaves room for code that only the integration tests
reach, such as the real database query. The gate stops coverage from sliding down;
it does not prove that results are checked, which is what the experiments below do.

## Breaking the code on purpose

| Change | Unit | Integration | Image and E2E | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `/health` returns 503 when the database **is** available | **2 of 3 failed** | Skipped | Skipped | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339226561) |
| `pool_pre_ping` removed | Passed | **1 of 3 failed** | – | Local run |
| Uvicorn listens on port 8001 inside the image | Passed | Passed | **Failed** | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339372255) |

In the first and third cases GitHub reported the merge state of pull request
[#156](https://github.com/Bienvee3/HospitalManagement/pull/156) as `BLOCKED`. The
same tests had passed [before the experiments](https://github.com/Bienvee3/HospitalManagement/actions/runs/52338833101), and each change was
reverted.

The second case matters most: the unit tests stayed green, and only the test with a
real database noticed the bug.

## User stories and their tests

No user story is implemented yet, so the only tests cover the health endpoint
(NFR-06 and NFR-07). Each story already has its automated and manual test tasks in
the [README](../README.md#62-task-decomposition-for-top-stories). They are listed
here when the story is merged.

| Requirement | Unit | Integration | End-to-end | Manual |
| :--- | :--- | :--- | :--- | :--- |
| NFR-07 Health endpoint | 200, 503, missing configuration | Real database, missing database, dropped connections | Status and version of the running image | – |

Browser tests start with the first user interface, in issue
[#147](https://github.com/Bienvee3/HospitalManagement/issues/147).
