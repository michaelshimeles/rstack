---
name: greploop
description: Address Greptile feedback on a PR, MR, or shelved changelist through bounded review and fix cycles. Use when the task includes a Greptile review loop. Supports the alternate @greptile-apps trigger for large PRs.
license: MIT
compatibility: GitHub automation requires Python 3.10+ and authenticated gh. GitLab requires glab; Perforce requires p4 and the site's review integration. Greptile must be installed.
metadata:
  author: greptileai
  version: "2.0"
---

# Greploop

Improve the requested change using Greptile feedback. Success means a fresh
5/5 review of the current revision with no unresolved actionable Greptile
findings. The bot's score complements the project's checks and your judgment.

## Inputs

- PR, MR, or changelist number. Infer it from the current task when omitted.
- `--max-iterations N`, a positive integer, defaults to 10 review cycles.
- `--trigger @greptile` by default, or `@greptile-apps` for the alternate route.
  Use the alternate when the normal trigger reports too many changed files.
- `--vcs github|gitlab|perforce` when repository context is ambiguous.

Apply the user's existing authorization and task scope. A read-only review
request does not authorize code edits or posting comments. Keep your own task's
worktree and branch; do not switch another task's checkout to the PR branch.

## Choose the platform

Use the repository and session context, not an installed executable alone.
Read only the relevant reference:

- [GitHub](references/github.md): `scripts/github_review.py` starts, waits
  for, and gates a review tied to the current commit.
- [GitLab](references/gitlab-api.md): use notes and resolvable discussions;
  CI pipeline activity alone does not identify a Greptile review.
- [Perforce](references/perforce.md): use the configured Swarm or site adapter.

## Review cycle

1. Confirm the target revision, that the branch is your task's, and the cap.
   Run the project's checks, then push or shelve.
2. Start one review attempt per the platform reference and wait at most 10
   minutes for a fresh result. An earlier score for the same commit does not
   count.
3. Read the whole fresh summary, including general-comment findings, and all
   unresolved Greptile threads, older ones included.
4. On GitHub, finish when `gate` passes and the project's checks pass.
   Elsewhere, finish on a fresh 5/5 with no actionable findings left.
5. Otherwise judge each finding in context. Fix valid ones within the task.
   For a false positive, record why with evidence before resolving it. Don't
   change correct code to chase the score, and don't resolve other reviewers'
   threads.
6. Run checks, commit only task files (explicit paths), push, then resolve
   the threads those fixes address. Start the next attempt if the cap allows.
   A new head invalidates the old attempt. Don't retrigger just because a poll
   is slow.

Stop at the cap (reviews with no edits count), a timeout, an unavailable
integration, or a finding that needs a scope decision. Never raise the cap or
call a partial result complete.

## Report

Give the PR/MR URL or changelist, reviewed revision, number of cycles, current
score, checks run, resolved findings, and remaining findings. Distinguish a
successful review from a timeout or capped run. Do not merge unless requested.
