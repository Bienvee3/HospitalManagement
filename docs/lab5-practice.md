# Lab 5 practice log

Run on 28 December 2026 with Git Bash in local repositories. Each one has a
local bare repository as `origin`, so push, fetch, and rejected histories behave
as they do with a server. `git graph` is an alias for
`git log --oneline --graph --decorate --all`, and conflicts use the `zdiff3`
style, which also shows the common ancestor.

## 1. Trunk-based development

Unfinished work was squash-merged with `new-checkout=off` and released later by
a one-line commit. Two branches then set `dark-mode` to different values. The
first was merged; rebasing the second stopped:

```text
+ cat flags.txt
new-checkout=on
<<<<<<< HEAD
dark-mode=on
||||||| parent of 566cfa4 (Set dark mode to beta)
dark-mode=off
=======
dark-mode=beta
>>>>>>> 566cfa4 (Set dark mode to beta)
```

`HEAD` is `main`, because a rebase replays the branch on top of it. The value
`beta` was kept: limiting the feature to beta users was the later decision. The
rewritten branch was pushed with `--force-with-lease`.

After `v0.1.0`, the bug was fixed on `main` first and copied to `release/0.1`
with `cherry-pick -x`, then tagged `v0.1.1`. In the other order, forgetting the
copy would bring the bug back in the next release.

```text
+ git graph
* 86f3f4c (HEAD -> main, origin/main, origin/HEAD) Fix search box: trim spaces
* 70f87c8 Start next feature
| * 4e10bd9 (tag: v0.1.1, origin/release/0.1, release/0.1) Fix search box: trim spaces
|/
* 5c81ba2 (tag: v0.1.0) Limit dark mode to beta users
| * b7cecac (origin/tbd/dark-mode-beta, tbd/dark-mode-beta) Set dark mode to beta
|/
* 6bab756 Turn dark mode on
| * e01a77a (origin/tbd/dark-mode-on, tbd/dark-mode-on) Turn dark mode on
|/
* 4d9d272 Release new checkout: flip flag on
* 23f098b Add new checkout behind a flag
* 7a87f9b Add search box
* 15c0b28 Add feature list and flags
* bdc1226 Initial commit
```

**Why a flag beats a two-week branch:** the code is integrated and tested against
the current `main` every day, and both releasing it and rolling it back are a
one-line change.

## 2. Feature branching

`main` moved while three branches were open.

- **Method A, merge `main` into the branch** (`2-login-user`): keeps the history,
  adds a merge commit, and needs a normal push.
- **Method B, rebase on `main`** (`3-item-list`): linear history with new commit
  hashes, and needs `--force-with-lease`.

The three pull request buttons were reproduced with `git merge --no-ff` (merge
commit), `git merge --squash` (squash), and `git rebase` plus
`git merge --ff-only` (rebase and merge):

```text
+ git graph
* 3d3e2b8 (HEAD -> main, origin/main, origin/HEAD, 4-footer) Add contact to footer (#4)
* ca87233 Add footer (#4)
* 34d6511 Add item list (#3)
| * 2415061 (origin/3-item-list, 3-item-list) Add item list (#3)
| * 272aa47 WIP items (#3)
|/
*   3d5a067 Merge pull request: login (#2)
|\
| *   41f62f9 (origin/2-login-user, 2-login-user) Merge main into 2-login-user
| |\
| |/
|/|
* | f041a86 Update status (#5)
| * 45cd43a Add login (#2)
|/
| * 9f365c4 (origin/4-footer) Add contact to footer (#4)
| * 1143b92 Add footer (#4)
|/
* fc6bfe1 Add app outline (#1)
* 8e44438 Initial commit
```

Issue #2 kept its branch visible, #3 became one commit without its WIP commit,
and #4 was replayed as two commits. This project uses squash.

## 3. Git Flow

Two features were merged into `develop` with `--no-ff`. While `release/1.0.0` was
being stabilised, `develop` received another feature, so merging the release back
caused a conflict:

```text
+ cat CHANGELOG.md
# Changelog
- user-accounts
- search
<<<<<<< HEAD
- notifications
||||||| 47c235b
=======
- fix typo
>>>>>>> release/1.0.0
```

Both lines are true, so both were kept. The hotfix then conflicted in `VERSION`:

```text
+ cat VERSION CHANGELOG.md
<<<<<<< HEAD
1.1.0-dev
||||||| 08ad23e
1.0.0
=======
1.0.1
>>>>>>> hotfix/1.0.1
```

`develop` stayed at `1.1.0-dev`. Taking `1.0.1` would say that `develop` is the
patch, and it is already ahead of it.

`release/*` and `hotfix/*` merge into both `main` and `develop`: everything
released must return to `develop`, or the next release brings the bug back.

```text
+ git graph
*   1a59826 (HEAD -> develop, origin/develop) Merge hotfix/1.0.1 back into develop
|\
* | f114933 Start 1.1.0 development
* |   85bc321 Merge release/1.0.0 back into develop
|\ \
* \ \   463e069 Merge feature/notifications into develop
|\ \ \
| * | | 8706843 Add notifications
|/ / /
| | | *   d3de24f (tag: v1.0.1, origin/main, main) Hotfix 1.0.1
| | | |\
| | | |/
| | |/|
| | * | 2f954de Hotfix: login crash, bump to 1.0.1
| | |/
| | *   54fbe37 (tag: v1.0.0) Release 1.0.0
| | |\
| | |/
| |/|
| * | 08ad23e Release fix
| * | b55a85d Bump to 1.0.0
|/ /
* |   47c235b Merge feature/search into develop
|\ \
| * | 75c3fe0 Add search
|/ /
* |   856a6f0 Merge feature/user-accounts into develop
|\ \
| |/
|/|
| * bf52fc1 Add user-accounts
|/
* 611a304 Add version and changelog
* 20042c3 Initial commit
```

## 4. Conflicts in depth

`branch-a` changed lines 2 and 6; `branch-b` changed line 2.

```text
+ cat notes.txt
line 1
<<<<<<< HEAD
line 2 (B)
||||||| 43b66c7
line 2
=======
line 2 (A)
>>>>>>> branch-a
line 3
line 4
line 5
line 6 (A)
```

| Resolution | Line 2 | Line 6 | Assessment |
| :--- | :--- | :--- | :--- |
| Manual edit | `line 2 (A and B)` | `line 6 (A)` | Keeps both intentions |
| `git checkout --ours` | `line 2 (B)` | `line 6` | **Also loses** A's change to line 6, which was not in conflict |
| `git merge -X theirs` | `line 2 (A)` | `line 6 (A)` | Discards B's line 2 without asking |

`git merge --abort` restored the state before the merge. Other cases reproduced:

- **Modify/delete** (`UD`): Git left the edited file; `git add` keeps it and
  `git rm` accepts the deletion. It was kept.
- **Add/add** (`AA`): both branches created `config.txt` with a different port;
  one value was agreed.
- **Rename/modify:** no conflict. Git applied the edit to the renamed file.
- **During a rebase and a cherry-pick:** the same resolution, finished with
  `git rebase --continue` or `git cherry-pick --continue`.

```text
+ git graph
* 1f52164 (HEAD -> pick-a) Change lines 2 and 6 in A
| * e6cf701 (rebase-b) Change line 2 in B
| | *   138b9af (add2) Merge add1, agree on port 8000
| | |\
| | | * b549a14 (add1) Add config 1
| | * | 81a7cfa Add config 2
| | |/
| | | *   1c75549 (ren) Merge edit into ren
| | | |\
| | | | *   ad17160 (edit) Merge del, keep the edited file
| | | | |\
| | | | | * 257d387 (del) Delete notes
| | | |_|/
| | |/| |
| | | | * ad70a67 Edit notes
| | | |/
| | |/|
| | | * 29b2234 Rename notes
| | |/
| | | * fbda526 (try-x-theirs) Merge branch-a with -X theirs
| |_|/|
|/| |/
| |/|
| | | * 92cc77e (try-manual) Merge branch-a, both edits kept
| |_|/|
|/| |/
| |/|
| | | * ab49f58 (try-ours) Merge branch-a, our file
| |_|/|
|/| |/
| |/|
| * | 227432c (branch-a) Change lines 2 and 6 in A
| |/
* / e3e4c1b (try-abort, branch-b) Change line 2 in B
|/
* 43b66c7 (main) Add notes
* 82bbe4c (origin/main) Initial commit
```

## 5. Unrelated histories

An orphan branch shares no commit with `main`, so `git merge-base` prints nothing
and the merge is refused:

```text
+ git merge-base main standalone
+ echo 'merge-base exit: 1'
merge-base exit: 1
+ git switch -q main
+ git merge standalone
fatal: refusing to merge unrelated histories
```

The same happens with a remote created with a README and a separate `git init`.
It was resolved in three ways, each time from a fresh copy:

| Method | `merge-base` before | `merge-base` after | Use when |
| :--- | :--- | :--- | :--- |
| `git merge origin/main --allow-unrelated-histories` | nothing | `986d5af` | Both histories matter |
| `git rebase --onto origin/main --root` | nothing | `427ec8f` | The local history is small and unshared |
| `git switch -c from-remote origin/main` and `git cherry-pick` | nothing | `ea5b8fb` | Only some commits are worth keeping |

```text
+ git graph
*   e861ec1 (HEAD -> main, origin/main) Join both histories
|\
| * 986d5af Remote root
* f1f1462 Add app
* f5f0381 Local root
```

```text
+ git graph
* b4fed9d (HEAD -> main, origin/main, origin/HEAD) Add app
* 5206ec4 Local root
* 427ec8f Remote root
```

```text
+ git graph
* 2b57a52 (HEAD -> from-remote) Add app
* ea5b8fb (origin/main, origin/HEAD) Remote root
* 8222b40 (main) Add app
* 85403a8 Local root
```

Creating the GitHub repository empty, or cloning it instead of running
`git init`, avoids the problem.

## 6. Forking

Pending. It needs a partner or a second GitHub account.
