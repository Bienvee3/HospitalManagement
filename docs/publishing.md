# Publishing (Lab 8)

## What is published

| Artifact | Where | Why there |
| :--- | :--- | :--- |
| Container image | `ghcr.io/bienvee3/hospitalmanagement` | It is what gets deployed. GHCR is required by the project, sits next to the code, and accepts the short-lived workflow token, so no password is stored |
| Release notes and source | [GitHub Releases](https://github.com/Bienvee3/HospitalManagement/releases) | Generated from the merged pull requests; they include the image digest |
| Test, coverage, and scan reports, container logs | `reports-<version>.zip` in each release since `0.6.0` | Evidence that this version was tested. It stays with the version |
| The same reports of every other run, deployment logs | Artifacts of each workflow run | Evidence of one run. They expire after 90 days |

The project publishes no Python package: nobody installs the application as a library.

## How a release is made

```bash
git switch main && git pull
git tag -a v0.3.0-rc.1 -m "Release candidate 1 for 0.3.0"
git push origin v0.3.0-rc.1
# after testing the candidate, on the same commit:
git tag -a v0.3.0 -m "Release 0.3.0" v0.3.0-rc.1^{}
git push origin v0.3.0      # then approve its deployment in GitHub Actions
```

[`release.yml`](../.github/workflows/release.yml) checks the tag, finds the image that CI
tested for that commit, adds the new names to it, creates the GitHub Release with the
reports of that CI run, and [deploys it](pipeline.md). If the reports have expired,
release a newer commit. It contains no `docker build`: a second build would be a
different image that no test has seen. The rules for tags are in
[Versioning](versioning.md).

## Using each channel

```bash
IMAGE=ghcr.io/bienvee3/hospitalmanagement
docker pull $IMAGE:0.2.0        # release
docker pull $IMAGE:0.2.0-rc.1   # candidate
docker pull $IMAGE:main         # newest development image
```

The package is public, so no login is needed. To run a published version with this
repository's Compose file and an existing `.env`:

```bash
docker tag $IMAGE:0.2.0 hospital-management:local
docker compose up -d --no-build --wait
```

`/health` reports `sha-<commit>` in every channel. The image is the same in all of
them, so it can only contain what was known when it was built: its commit.

## Permissions

- **Workflow token:** read-only by default. Only the job that publishes may write
  packages, and only the release job may create a release. It expires with the job.
- **Environments:** `test` has no rules and receives merges and candidates. `production`
  requires approval and accepts only `v*` tags. Each holds the password of its own database;
  see [Pipeline](pipeline.md#environments-variables-and-secrets).
- **Pull requests** never publish.
- **Servers** need no credential to pull a public image. If the package became private,
  they would get a token that can only read packages.

## Revoking a credential

1. **Revoke it where it was issued.** Personal token: GitHub, *Settings → Developer
   settings → Personal access tokens → Delete*. GitHub CLI: *Settings → Applications →
   Authorized OAuth Apps → Revoke*. The workflow token needs nothing: it has expired.
   `docker logout ghcr.io` only deletes the local copy and revokes nothing.
2. **Look for damage.** Compare the digest of every version with the one in its release
   notes, and review the recent package versions, tags, and workflow runs.
3. **Withdraw** any version with an unexpected digest, as described below.
4. **Issue a new one** with less scope and an expiry date. If the old one was committed,
   removing it from Git does not help; only the revocation does.

## Withdrawing a bad release

A published version is never replaced or reused, because someone may already run it.

1. **Restore service:** `./deploy/deploy.sh production rollback`, as described in
   [Deployment](deployment.md#rollback).
2. **Move the floating names back**, so nobody else gets the bad one:

   ```bash
   docker buildx imagetools create --prefer-index=false \
     --tag $IMAGE:latest $IMAGE:<previous version>
   ```

   If both versions share the same MINOR, do the same with that name, for example `0.2`.
3. **Warn:** `gh release edit v0.3.0 --prerelease --notes "Withdrawn: <reason>. Use …"`,
   and `gh release edit <previous tag> --latest`.
4. **Correct it** in a new PATCH version that goes through the whole pipeline.

Delete a version from the registry only if it contains a secret or is dangerous to run.

## Experiments

Run on 29 December 2026.

### Same digest in every channel

The command suggested for promotion did not keep the digest. Buildx wraps a
single-platform image in a new index unless told otherwise:

| Command | Digest after promotion |
| :--- | :--- |
| Original image | `sha256:ec3bb0ae…` |
| `imagetools create` | `sha256:3610b26b…` – different |
| `imagetools create --prefer-index=false` | `sha256:ec3bb0ae…` – the same |

[`promote.sh`](../.github/scripts/promote.sh) uses the second form and then reads every
name back to compare it. Against a local registry it also refused to give `0.2.0` to a
different image, and it stopped when the registry did not answer.

### A release without a tested image

A temporary tag, `v0.0.0-rc.1`, was pushed on a commit that had never been merged. The
[run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52626202082) stopped with
`no tested image for commit 166e63e…`, before the publishing job. The tag was then deleted.

### Vulnerability scan

Trivy 0.77.0, with the same application in both images:

| Image | Packages | All findings | High or critical with a fix | Gate |
| :--- | ---: | ---: | ---: | :--- |
| Naive (Lab 6) | 513 | 4139 | 17 | Fails |
| Multi-stage, before | 148 | 245 | 5 | **Fails** |
| Multi-stage, without `pip` | 110 | 237 | 0 | Passes |

The five findings were in `msgpack`, `setuptools`, and `urllib3`, which are not
dependencies of the application: `pip` carries its own copies. One of them,
CVE-2026-97687 in `urllib3` 2.7.0, is fixed in 2.8.0. The application never installs
packages, so `pip` was removed from the final image.

CI now scans the image after the tests and before publishing. It fails on high or
critical vulnerabilities **that have a fix**; the rest cannot be corrected today. Zero
does not mean secure: a new entry in the database can make the same image fail tomorrow.
The scanner is pinned by digest and receives the image as a file, without access to
Docker or to any token.

### A private registry

Both registries ran on this computer only and were deleted afterwards.

| Registry | Test | Result |
| :--- | :--- | :--- |
| No login, no TLS | List the images with `curl` | Anyone can read the catalogue |
| No login, no TLS | Push other content as `demo/alpine:1.0` | Accepted; same name, different digest |
| TLS and `htpasswd` | List or push without logging in | Denied (401) |
| TLS and `htpasswd` | `curl` without trusting the certificate | Connection refused by `curl` |
| TLS and `htpasswd` | Push as `ci` | Accepted |
| TLS and `htpasswd` | Push as `deployer`, meant to only pull | **Accepted** |

`htpasswd` proves who somebody is but cannot say what they may do: it has no roles. A
real deployment account needs a registry with permissions, such as GHCR or Harbor.
