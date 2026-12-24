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

- [GitHub](references/github.md): the bundled helper tracks each trigger and
  waits for a scored review tied to the current commit.
- [GitLab](references/gitlab-api.md): use notes and resolvable discussions;
  CI pipeline activity alone does not identify a Greptile review.
- [Perforce](references/perforce.md): use the configured Swarm or site adapter.

## Review cycle

1. Confirm the target revision, clean task ownership, and effective iteration
   cap. Run relevant checks before publishing edits and push or shelve them.
   If the change is over 1,000 lines without lockfiles and generated files,
   split it first (see [Large changes](#large-changes)).
2. Start one review attempt using the platform reference. Record its trigger
   and revision. Do not reuse an earlier score just because it belongs to the
   same commit. Reviews often take longer than 10 minutes. While one is
   running, keep waiting on the same attempt, up to 45 minutes in all. If your
   harness can watch a PR and wake you, use that instead of polling.
3. Read the entire fresh summary, including general-comment findings. Fetch
   all pages of unresolved Greptile threads. An empty inline-comment list does
   not prove the summary contains no remaining work. Older unresolved threads
   remain relevant until addressed, even after their lines become outdated.
4. If the current review is 5/5, no actionable Greptile findings remain, and
   relevant checks pass, finish. A 5/5 can still come with comments, and each
   one needs a fix or a written answer. Evaluate each finding in context.
   Fix valid issues within the task. For a false positive, record the reason
   and supporting evidence before resolving it. Do not change correct code
   merely to chase the score or resolve other reviewers' threads.
5. Run checks for the fixes. Commit only task files, push or re-shelve, then
   resolve the specific threads whose fixes are published. Use explicit file
   paths when staging. If no code changed, skip the commit and push.
6. Start a new attempt for the resulting revision if the cap permits it.
   A changed head invalidates the old attempt. Do not reuse an attempt file
   or retrigger merely because a poll has not returned yet.

Stop when the cap is reached or the remaining findings require a scope
decision. Report the actual result and remaining work. Do not raise the cap
automatically or call a partial result complete. The iteration cap includes
reviews that produce no edits.

## When Greptile cannot review

This means one of four things. Do not trigger it again after any of them.

- It said so: out of credits, a billing problem, or not installed.
- It never noticed the trigger: no reaction and no check after 3 minutes. The
  GitHub helper reports this as `no_response`. Elsewhere, look for yourself.
- It noticed the trigger, but no review was running after two 10-minute waits.
- One review has been running for 45 minutes.

The PR still needs a reviewer who did not write it:

1. Get one. In Claude Code, run the `/code-review` skill on the PR. Elsewhere,
   start a separate agent, give it the task and the diff, and ask for bugs. Do
   not tell it what you think of the code.
2. Treat its findings like Greptile's: fix the valid ones, note why you skip
   the rest, and rerun the checks.
3. Report it as what it was: "Greptile is out of credits, so I had a separate
   agent review it. It found 2 problems and I fixed both." Never present it as
   a Greptile score.

## Large changes

Split by what a reviewer can check alone, for example one module with its
tests per PR. Pieces that do not depend on each other each branch from the
base. Pieces that do are stacked: open each PR against the branch below it and
say so in the body. Run this loop on every PR, starting from the bottom.

## Report

Give the PR/MR URL or changelist, reviewed revision, number of cycles, current
score, checks run, resolved findings, and remaining findings. Distinguish a
successful review from a capped run or another reviewer's. Do not merge unless
requested.
