# Branching strategy (Lab 5)

## Decision

This project uses **GitHub Flow (feature branching)**. The comparison with Git
Flow and trunk-based development is in the
[README](../README.md#11-branching-strategy). The deciding criteria:

| Criterion | This project | Consequence |
| :--- | :--- | :--- |
| Team size | One developer | No need for a `develop` branch to coordinate work |
| Release frequency | One version, released from `main` | No `release/*` branches or merge-backs |
| Test maturity | The automated suite is new and small | Trunk-based development would be unsafe |
| Planned CI/CD | Triggers on pull request, `main`, and `v*` | Matches one permanent branch plus tags |
| Parallel features | One or two at a time | Short branches are enough isolation |

## Branches, review, and release

- `main` is the only permanent branch, always releasable, and accepts changes
  only through a pull request. GitHub branch protection enforces this policy,
  including for administrators; direct pushes, force pushes, and deletion are
  disabled. Approvals are not required for this individual project.
- Task branches are created from an Issue and named
  `<issue-number>-<story-or-task-id>-<short-description>`.
- The author self-reviews the PR, checking scope, automated checks,
  documentation, secrets, and `Closes #<issue-number>`. PRs use **Squash and
  merge**, the only merge method enabled in the repository settings; head
  branches are deleted automatically after merging.
- Releases use annotated Semantic Versioning tags on `main`:
  `vMAJOR.MINOR.PATCH`. `v0.1.0` contains documentation
  only; the first version with a working application will be `v0.2.0`. The
  author creates the tag, always on a commit already merged into `main`.
- The three CI jobs (lint and unit tests, integration tests, image and end-to-end
  tests) are required before merge. See [Testing and CI](testing.md).

```text
main:     A------M------R (tag v0.2.0)
                 ^
task:       B---C   squash merge
             issue-linked, short lived
```

## Conflict policy

The branch author resolves conflicts against current `main`, preferring a
manual edit that preserves the accepted intent. During a rebase, `ours` is the
branch being rebased onto and `theirs` is the replayed commit. If intent is
ambiguous, the operation is aborted and the Issue is clarified; no side is
chosen merely to make Git continue.

## Practice evidence

The Lab 5 exercises were run on 28 December 2026 in local repositories with
local remotes, because the project owner decided not to publish the practice
repositories. Commands, results, and commit graphs are in the
[practice log](./lab5-practice.md).

| Exercise | Status |
| :--- | :--- |
| Trunk-based: flags, rebase conflict, release branch, cherry-pick | Done locally |
| Feature branching: two conflict methods, three merge styles | Done locally; the pull request buttons were reproduced with their Git commands |
| Git Flow: features, release, hotfix, two conflicts | Done locally |
| Conflicts in depth and unrelated histories | Done locally |
| Forking | **Pending**: needs a partner or a second GitHub account |
