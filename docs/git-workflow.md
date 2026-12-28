# Git workflow: commands and conventions

## Working agreement and conventions

Work starts from a GitHub Issue and a current `main` branch. A branch uses
`<issue-number>-<story-or-task-id>-<short-description>`, for example
`150-t-l4-1-workflow-strategy`. Each commit contains one logical change, uses
imperative wording, and references the issue: `Add Git workflow guide (#150)`.

The normal path is: create the linked branch, make and inspect changes with
`git status` and `git diff`, commit, push, open a pull request with
`Closes #<issue-number>`, self-review the diff, squash-merge, then update
`main`, delete the local branch, and run `git fetch --prune`.

## Safe everyday commands

- Stage deliberately with `git add <path>` and inspect staged content with
  `git diff --staged` before committing.
- Use `git restore --staged <path>` to unstage without losing work. Use
  `git revert <commit>` for a published mistake; do not rewrite shared history.
- Use `git stash push -u -m "WIP: <description>"` before an interruption.
  `-u` includes untracked files. Use `pop` to restore and remove the stash, or
  `apply` when it must remain available.
- Run `git fetch` before integrating remote work. Use `git pull --rebase` only
  on the personal feature branch and resolve conflicts before pushing. Never
  force-push `main`; use `--force-with-lease` only after rebasing one's own
  branch.

## Merge and conflict policy

Pull requests into `main` use **Squash and merge**. It gives `main` one clear,
issue-linked commit per completed task while branches stay short lived. The
author reviews their own diff: scope, tests, documentation, secrets, and issue
closure wording.

For a conflict, inspect `git status`, the conflict markers, and the common
ancestor when needed. Keep the intended combination by editing the file, then
`git add <file>` and continue the active operation (`git commit`,
`git rebase --continue`, or `git cherry-pick --continue`). If the correct
outcome is unclear, abort the operation and resolve the requirement in the
Issue before retrying.

## Practice evidence

### Real task, from issue to release

Issue [#150](https://github.com/Bienvee3/HospitalManagement/issues/150) went
through the linked branch `150-t-l4-1-workflow-strategy`, pull request
[#151](https://github.com/Bienvee3/HospitalManagement/pull/151), a squash merge
on 30 October 2026, and the annotated tag `v0.1.0`. The
[v0.1.0 release](https://github.com/Bienvee3/HospitalManagement/releases/tag/v0.1.0)
contains documentation only; the first version with a working application will
be `v0.2.0`. A stash interruption was also performed while an unrelated commit
was made on the local `lab4-stash-interruption` branch.

The two exercises below were run on 28 December 2026 on the branch of issue
[#152](https://github.com/Bienvee3/HospitalManagement/issues/152).

### Fast-forward, merge commit, and a deliberate conflict

`ff-demo` was merged while the task branch had not moved, so Git only slid the
label forward. `conflict-demo` started one commit earlier and changed the same
line, so the merge stopped:

```text
+ git -c merge.conflictStyle=zdiff3 merge conflict-demo
Auto-merging docs/git-workflow.md
CONFLICT (content): Merge conflict in docs/git-workflow.md
Automatic merge failed; fix conflicts and then commit the result.
+ git status --short
UU docs/git-workflow.md
+ head -8 docs/git-workflow.md
<<<<<<< HEAD
# Git workflow
||||||| a8e6c39
# Git workflow (Lab 4)
=======
# Git workflow: commands and conventions
>>>>>>> conflict-demo

+ (edit the file, remove the markers)
# Git workflow: commands and conventions

## Working agreement and conventions
+ git add docs/git-workflow.md
+ git commit
```

Above the first separator is the current branch, in the middle is the common
ancestor, and below `=======` is the incoming branch. The descriptive title was
kept because it says what the guide contains. `git merge --abort` would have
restored the state before the merge.

### Rejected push, fixed without forcing

Two clones of this repository stood in for two people. Clone A pushed a change
to a heading; clone B had committed a change to the same line without pulling:

```text
[B]
+ git commit -am "Simplify the commands heading (#152)"
+ git push
To https://github.com/Bienvee3/HospitalManagement.git
 ! [rejected]        152-t-l5-1-close-lab-gaps -> 152-t-l5-1-close-lab-gaps (fetch first)
error: failed to push some refs to 'https://github.com/Bienvee3/HospitalManagement.git'
```

The remote had a commit that B had never seen. B rebased, resolved the
conflict, and pushed normally:

```text
+ git -c merge.conflictStyle=zdiff3 pull --rebase
Rebasing (1/1)
Auto-merging docs/git-workflow.md
CONFLICT (content): Merge conflict in docs/git-workflow.md
error: could not apply 1f8560b... Simplify the commands heading (#152)
Could not apply 1f8560b... # Simplify the commands heading (#152)
+ git diff
diff --cc docs/git-workflow.md
index 54acb2c,ae1a2c2..0000000
--- a/docs/git-workflow.md
+++ b/docs/git-workflow.md
@@@ -12,7 -12,7 +12,13 @@@ The normal path is: create the linked b
  `Closes #<issue-number>`, self-review the diff, squash-merge, then update
  `main`, delete the local branch, and run `git fetch --prune`.
  
++<<<<<<< HEAD
 +## Everyday commands
++||||||| parent of 1f8560b (Simplify the commands heading (#152))
++## Safe day-to-day commands
++=======
+ ## Safe everyday commands
++>>>>>>> 1f8560b (Simplify the commands heading (#152))
  
  - Stage deliberately with `git add <path>` and inspect staged content with
    `git diff --staged` before committing.
+ git add docs/git-workflow.md
+ git rebase --continue
[detached HEAD e408cd7] Simplify the commands heading (#152)
 1 file changed, 1 insertion(+), 1 deletion(-)
Successfully rebased and updated refs/heads/152-t-l5-1-close-lab-gaps.
+ git push
To https://github.com/Bienvee3/HospitalManagement.git
   7c0d0f2..e408cd7  152-t-l5-1-close-lab-gaps -> 152-t-l5-1-close-lab-gaps
```

`git push --force` would have deleted A's commit. During the rebase, `HEAD` is
the remote branch and the lower section is B's own commit.

### Commit graph

Output of `git log --oneline --graph --decorate --all` after both exercises:

```text
* e408cd7 (HEAD -> 152-t-l5-1-close-lab-gaps, origin/152-t-l5-1-close-lab-gaps) Simplify the commands heading (#152)
* 7c0d0f2 Shorten the commands heading (#152)
*   bf5e902 Merge conflict-demo, keep the descriptive title (#152)
|\  
| * 9545f90 Describe the guide in its title (#152)
* | 1c55b43 Shorten the guide title (#152)
|/  
* a8e6c39 Name the conventions section (#152)
* 81bd7a9 (tag: v0.1.0, origin/main, origin/HEAD, main) Complete Lab 4 and 5 workflow guidance (#150) (#151)
| * 5e98edc (lab4-stash-interruption) Record Lab 4 stash interruption exercise
|/  
*   3f16a37 Merge pull request #149 from Bienvee3/3-t-05-3-conflict-rule
|\  
| * 6b1ad01 (origin/3-t-05-3-conflict-rule, 3-t-05-3-conflict-rule) Document branch convention (#3)
|/  
* 651b340 Add issue templates for tasks and user stories; update README with GitHub project link
* 15b0a01 Add appointment flow diagram to enhance project documentation (Task 1 to 3 - lab2)
* 053f318 Streamline README to strictly match Lab 1 and Lab 2 requirements without superfluous content
* cfbe75b Add Lab 2 decomposition, estimation, and sprint backlogs (Sections 6-8)
* d9dad20 Refactor README for clarity and completeness; enhance project overview, requirements, and role descriptions
* 2346d65 Update product backlog with detailed user stories for Receptionist, Doctor, and Administrator roles
* 14e11be Enhance README formatting and clarify users storie
* db7c746 Document user roles and access levels in README
* fb788b1 Update project title and add sections to README
* a89c6c0 Initial commit
```

The individual commits stay visible in the pull request; the squash merge adds
a single commit to `main`.
