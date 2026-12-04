# Agent workflow

Use the parts that fit the task. Reviews, explanations, and investigations
change nothing: no worktree, commit, or PR. A plan or local experiment is not
a request to publish.

## Before editing

Use `/new-feature`. Its script fetches, branches from `origin/main` into a
worktree outside the checkout, keeps `.artifacts/` out of git, and lists open
PRs and uncommitted work elsewhere. Read the PRs that touch your files. Ask
only when they conflict in behavior, your task needs their unfinished work,
or ownership is unclear. Never edit another task's checkout or branch.

## Building

Follow the project's existing structure. Before extracting logic that several
flows repeat, read `/code-structure`.

Worktrees share ports and databases. Confirm a dev server is your process
before trusting it, and keep schema experiments off shared databases.
Regenerate lockfiles on conflict instead of hand-merging them.

## Proving

Run the checks below. For a behavior change, capture the failure before the
fix and the success after it: test output, a probe, screenshots, or a
recording (`/evidence-driven-testing` picks). For docs, check links and
runnable examples instead.

## Shipping

Only when the task asks for a PR or a finished change:

1. `worktree.py check` from `/new-feature` passes.
2. Commit only task files. Apply `/unslop` to the commit message and PR body;
   its `scripts/tells.py` must pass on them.
3. Push your branch (after a rebase, `--force-with-lease`; never `--force`,
   never `main`). The PR says what changed, the before/after evidence, and
   risks. Give the PR URL.
4. For code changes, run `/greploop` until its `gate` passes or it stops at
   the cap, a timeout, or a missing integration. Report the real score.
5. Don't merge unless asked. Keep the worktree until the PR closes.

If a conflict can't be resolved confidently, stop and report it.

## Checks in this repo

- `scripts/check.sh`: tests, whitespace, and the skill lint (frontmatter,
  links, README tables, text budgets). CI runs the same script.
- After changing headless capture, also run the Playwright example in
  `evidence-driven-testing` and look at the output. The tests use synthetic
  recorder input and local API fixtures, not native capture, live uploads, or
  live Greptile.
