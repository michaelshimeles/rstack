---
name: new-feature
description: Isolate repository edits in a Git worktree before starting a feature, fix, or documentation change. Preserve a worktree already assigned to the same task. Read-only reviews and investigations do not need a new worktree.
---

# New feature

From inside the target repo, run this skill's script:

```bash
python3 <this skill>/scripts/worktree.py start "<short task name>"
cd <path it prints>
```

It fetches, creates `<repo>-worktrees/<task>-<suffix>` on branch
`agent/<task>-<suffix>` from `origin/main`, keeps `.artifacts/` out of git,
and prints open PRs with their files plus other checkouts with uncommitted
work. If the current checkout is already a task worktree, it says so and
creates nothing: keep working there. Use `--base` when the PR targets another
branch, and `--prefix` or `--root` when the repo has its own conventions.

Then decide what the script can't:

- Read the diffs of open PRs that touch your files. Independent edits can go
  ahead. Ask only when they conflict in behavior, your task needs their
  unfinished work, or ownership is unclear. Without `gh`, check the hosting
  platform by hand and say so.
- Install dependencies in the new worktree if the checks need them.

Before committing or pushing, `worktree.py check` must exit 0. It fails on
`main` or a detached HEAD and on tracked `.artifacts/` files, and warns when
the branch is behind `origin/main`.

After the PR merges or closes, run the `cleanup_after_merge` command that
`start` printed. `git branch -D` is expected there, because `-d` refuses after
a squash or rebase merge.
