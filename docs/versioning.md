# Versioning (Lab 8)

## Scheme

Releases follow [Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`.

| Change | Increase | Example here |
| :--- | :--- | :--- |
| Incompatible: a route, a role, or a setting in `.env` is removed or changes meaning | MAJOR (MINOR while the version is `0.x`) | `/login` moves to another address |
| New function, still compatible | MINOR | Patient registration (US-03) |
| Correction, still compatible | PATCH | A wrong error message |

The project stays at `0.x` until a receptionist can register a patient and book an
appointment without conflicts. That will be `1.0.0`.

`v0.1.0` contains documentation only. `v0.2.0` is the first version with software.

## Channels

| Git event | Channel | Version | Used by | Kept |
| :--- | :--- | :--- | :--- | :--- |
| Pull request | None | None; the image is built and tested, never published | Nobody | – |
| Merge into `main` | `dev` | `0.3.0-dev.42` | Development and the test environment | Until its release; removed by hand |
| Tag `v0.3.0-rc.1` | `rc` | `0.3.0-rc.1` | Acceptance testing | Until its release |
| Tag `v0.3.0` | `release` | `0.3.0` | Production | Always |

They sort in that order: `0.3.0-dev.2 < 0.3.0-dev.10 < 0.3.0-rc.1 < 0.3.0`.

## Where the version comes from

[`version.sh`](../.github/scripts/version.sh) derives it from Git, so creating a tag is
the only decision a person makes. The pipeline tests the script with 16 cases, among
them nine tags that must be rejected, such as `v1.1`, `v1.1.0-rc`, and `v01.1.0`.

A `dev` version is the next MINOR after the highest tag, plus the number of the CI run.
**Release candidates count as tags.** After `v1.3.0-rc.1`, the next merge is
`1.4.0-dev.N`. Reading only finished releases would give `1.3.0-dev.N`, which sorts
*before* the candidate although its code is newer.

## Names that move and names that do not

| Name | Moves? | Use |
| :--- | :--- | :--- |
| `0.2.0`, `0.2.0-rc.1`, `0.2.0-dev.13`, `sha-<commit>` | Never. The pipeline refuses to publish them again with other content | Deploying, reproducing a problem |
| `0.2`, `latest`, `main` | Yes, by design | Trying the newest version by hand |
| `@sha256:…` (digest) | Cannot; it is computed from the content | Proving which image is running |

Deployments use an exact version or a digest, never `latest`. With `latest`, a container
that restarts at night can start a different version although nobody deployed anything.

The registry itself does not enforce the first row. The pipeline does, and the digest
in the release notes allows anyone to check it.

## Who may release

Only the repository owner, the only account with write access. A release needs the first
three, and its deployment to production also needs the fourth:

1. The tagged commit is on `main`, so it passed the required checks.
2. The registry holds the image that CI tested for that commit.
3. A candidate tag (`-rc.N`) exists on the same commit.
4. The owner approves the deployment in the `production` environment, which accepts only
   `v*` tags.

This is an individual project, so the person who creates the tag also approves it. The
approval prevents accidents; it is not an independent review.
