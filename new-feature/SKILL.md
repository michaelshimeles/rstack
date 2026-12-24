---
name: new-feature
description: Isolate repository edits in a Git worktree before starting a feature, fix, or documentation change. Preserve a worktree already assigned to the same task. Read-only reviews and investigations do not need a new worktree.
---

# New Feature

Each editing task gets its own worktree and branch, created from the latest
`origin/main` unless the user specifies a different base. Read-only work can
use the existing checkout. Never build on `main` or reuse another task's work.

## Check existing isolation first

Inspect `git worktree list`, `git status --short`, the current branch, and the
session's task assignment. If the environment already created a worktree for
this task, keep its path and branch and skip steps 3 and 4. In step 5, use the
actual assigned path. Do not infer isolation from the editor name or a branch
prefix alone. Otherwise follow all steps.

## Steps

1. **Sync**: `git fetch origin`.

2. **Scope check**: run `gh pr list` and skim the open PRs' changed files (`gh
   pr diff <n> --name-only`). For shared files, read the overlapping diffs.
   Independent edits may proceed in your own worktree. Ask for direction only
   when the changes conflict in behavior or require someone else's unfinished
   work. If one of the user's own open PRs already covers this task, see
   [below](#before-you-touch-an-existing-prs-branch). Check shared checkouts
   for uncommitted work without changing it. On another hosting platform, use
   its equivalent PR/MR tools; if unavailable, report the scope-check
   limitation and still isolate.

3. **Name the task**: lowercase-with-hyphens plus a short unique suffix,
   e.g. `user-auth-0816a`. If `git worktree add` fails because the name
   exists, pick a different name — never force or reuse.

4. **Create the worktree** from the repo root:

   ```bash
   git worktree add <worktrees-dir>/<task-name> \
     -b <branch-prefix>/<task-name> origin/main
   ```

   Use a directory outside the checkout, or a **gitignored** directory inside
   it, so worktrees cannot be committed by accident. Use a
   consistent branch prefix (e.g. `agent/`). Follow the repo's conventions
   if it defines them.

5. **Enter and verify**:

   ```bash
   cd <worktrees-dir>/<task-name>
   git branch --show-current   # must print your new branch, not main
   ```

   Confirm the required runtime version. Install dependencies inside the
   worktree when needed for the task's checks. Documentation-only work does
   not require installing an unrelated application toolchain.

## Before you touch an existing PR's branch

Run the bundled script first:

```bash
# an open PR that seems to cover the request
python3 <skill-dir>/scripts/check_pr.py <number or branch>
# the user named this PR ("run greploop on #23")
python3 <skill-dir>/scripts/check_pr.py --named <number or branch>
# a PR you opened or took over in this task, before you add more to it;
# run it from the worktree you did that in
python3 <skill-dir>/scripts/check_pr.py --mine <number or branch>
```

Neither flag is a way past `leave_alone`.

Follow its verdict, not your own reading of the situation:

- `take_over`: it is the user's own PR and nobody is on it, so that PR is the
  task. Read the open review comments, fix them, push to the same branch and run
  `/greploop`. Do not open a second PR and do not stop to ask. Tell the user you
  picked up their PR.
- `continue`: the PR is still open, so add the new work to it.
- `update_first`: someone pushed to your PR. Bring their commits in before you
  add yours.
- `leave_alone`: change nothing. Tell the user the PR exists and what the script
  found.
- `new_branch`: it was merged or closed. Go back to step 1 and start from
  `origin/main`, because commits pushed there never reach `main`.

A worktree is yours only if you created it or the session started in it. Going
into another one to look around does not make it yours, even if the session's
working directory now points there.

## Remember

- Worktrees do **not** isolate dev-server ports or shared databases.
  Tracked dependency lockfiles are separate in each worktree. Confirm a port answers
  *your* process (`lsof -i :<port>`) before trusting what it serves, and
  resolve lockfile conflicts by regenerating, never by hand-merging.
- Keep the worktree until the PR is merged or closed. When you learn it was
  merged, clean up without being asked:

  ```bash
  git worktree remove <worktrees-dir>/<task-name>
  git branch -D <branch-prefix>/<task-name>
  git push origin --delete <branch-prefix>/<task-name>
  git fetch --prune && git merge --ff-only origin/main   # in the main checkout
  ```

  `-D` is expected: after a squash- or rebase-merge, `-d` refuses even
  though the work is merged.

## Next step

Do not edit files until step 5 prints your new branch. If a step fails, stop
and fix it first. Then follow the AGENTS.md workflow: use `/code-structure`
when the task extracts shared operations or chooses boundaries, then prove the
change, with `/evidence-driven-testing` for changed runtime behavior. The
[Done](../AGENTS.md#done) list in AGENTS.md says when the task is finished.
