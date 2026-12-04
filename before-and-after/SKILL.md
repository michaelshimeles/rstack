---
name: before-and-after
description: Captures before/after screenshots of web pages or elements for visual comparison. Use when user says "take before and after", "screenshot comparison", "visual diff", "PR screenshots", "compare old and new", or needs to document UI changes. Accepts two URLs (file://, http://, https://) or two image paths.
allowed-tools:
  - Bash(npx @vercel/before-and-after *)
  - Bash(before-and-after *)
  - Bash(which before-and-after)
  - Bash(npm install -g @vercel/before-and-after)
  - Bash(*/upload-and-copy.sh *)
  - Bash(curl -s -o /dev/null -w *)
  - Bash(gh pr view *)
  - Bash(gh pr edit *)
  - Bash(vercel inspect *)
  - Bash(vercel whoami)
  - Bash(which vercel)
  - Bash(which gh)
---

# Before-After Screenshot Skill

> **Package:** `@vercel/before-and-after`
> Never use `before-and-after` (wrong package).

## Agent Behavior Rules

**DO NOT:**
- Switch branches or stash another task's changes. Use an isolated worktree for
  any baseline server already authorized by the task.
- Use `--full` unless user explicitly asks for full page / full scroll capture

**DO:**
- Use `--markdown` when user wants PR integration or markdown output
- Use `--mobile` / `--tablet` if user mentions phone, mobile, tablet, responsive, etc.
- Reuse before captures, baseline URLs, and revision information already
  established in the task. Confirm that they show the relevant behavior and
  match the after capture's viewport and starting state.
- Treat the current state as after only when the task context establishes it.
  If the before state remains ambiguous after checking available context, ask
  for the missing baseline. Do not ask again for a URL when a valid image pair
  or earlier baseline is already available.

## Capture and delivery

1. Use an installed `before-and-after` CLI or `npx @vercel/before-and-after`.
   `--help` lists every flag (viewports, selectors, output directory, upload URL).
2. For remote URLs, check access when needed. A 401/403 indicates protection.
   Existing image pairs do not require a URL or deployment access check.
3. Capture missing images with `before-and-after "<before-url>" "<after-url>" [".selector"]`.
4. When the task calls for uploaded evidence or PR markdown, run
   `before-and-after before.png after.png --markdown` once. For local capture
   requests, deliver the files without uploading them. The default host,
   0x0.st, is public; pass `--upload-url` for anything sensitive. Without the
   CLI, this skill's `scripts/upload-and-copy.sh before.png after.png --markdown`
   uploads through the same adapters.
5. Append the markdown to the PR when PR integration is part of the task:
   `gh pr view --json number,body`, write the existing body plus the table to a
   file, then `gh pr edit <number> --body-file <file>`. Without `gh`, print the
   markdown for the user to paste.

Resolve bundled script paths relative to this skill's directory, not the
project working directory.

## Errors

| Error | Fix |
|-------|-----|
| `command not found` | `npm install -g @vercel/before-and-after` |
| `could not determine executable` | Use `npx @vercel/before-and-after` (full name) |
| 401/403 on `.vercel.app` | `which vercel && vercel whoami`, then `vercel inspect <url>` for a bypass token; otherwise ask the user for a token or screenshots |
| Element not found | Verify the selector exists on the page |
| Chrome "No usable sandbox" | Set `AGENT_BROWSER_ARGS="--no-sandbox"` |
