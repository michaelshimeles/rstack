# Agent workflow

Choose the applicable parts of this workflow for the requested task. It governs
this repo and can be copied into other repos with their checks and conventions.

- Read-only reviews, explanations, and investigations need no worktree, commit,
  PR, or Greptile run. If an investigation leads to edits, isolate those edits.
- Code changes use isolation, relevant architecture guidance, checks, and
  evidence of the behavior changed. Capture a failure before fixing it.
- Small documentation edits use an isolated branch and relevant content or link
  checks. Do not manufacture runtime evidence or require a bot review for them.
- Ship when the task calls for a PR or a completed repository change. A request
  for a plan, review, or local experiment does not imply publishing it.

## Workflow

1. **Isolate.** Use `/new-feature` before repository edits. Start from
   `origin/main`, or preserve a worktree already assigned to this task.
   Never build on `main`.
2. **Build.** Use `/code-structure` when extracting shared operations or
   choosing boundaries. Follow the project's existing architecture; the
   service layer pattern is a default for projects without a convention.
   Use `/stageshow` when the task calls for faux product UI: mocked app
   windows, hero or feature-card illustrations, or animated cursor demos.
3. **Prove.** Run relevant checks. Use `/evidence-driven-testing` for changed
   runtime behavior: record the failure before fixing it and the success
   afterward. For documentation, inspect the changed instructions and verify
   runnable examples and links as applicable. Fix each failed check before
   you continue. The [Done](#done) list collects every pass condition.
4. **Ship.** Keep each PR under 1,000 changed lines, not counting lockfiles
   and generated files. Split anything bigger into PRs that each make sense
   alone before you open the first one, because large PRs get shallow reviews
   and low scores. A PR that changes what people see has before and after
   images in its body: use `/before-and-after`. Use output pairs for CLI
   changes. Run `/greploop` for code or executable workflow changes, or when
   requested. Aim for **5/5 with zero unresolved actionable Greptile findings**
   on the current commit. Slow is not unavailable: keep waiting while a review
   is running. When Greptile cannot review at all, `/greploop` says how to get
   an independent review instead. Report the actual score and remaining work.
   Do not claim success or raise the iteration cap automatically.
5. **Hand over.** The closing reply gives the PR URL and says what the user
   cannot see: whether the change is live, what merging will do, and what is
   left after the merge (release, deploy, restart) and who does it. When the
   user says they merged, confirm it, delete that worktree and its branches,
   update `main`, and then do or offer the next step.

Ship-beat notes:

- `/before-and-after` captures the pair, uploads it and prints a PR-ready
  table. It also accepts existing PNGs, so evidence gathered while developing
  can be reused as-is.
- In containers/VMs where Chrome fails with "No usable sandbox", set
  `AGENT_BROWSER_ARGS="--no-sandbox"` for the capture command.
- Images a PR links to are public. That is fine for ordinary UI shots. Do not
  upload anything that shows secrets or customer data.

## Replies

This covers every message the user reads: closing replies, status updates and
answers to questions. They did not watch the work, they have several projects
going, and they are often on a phone.

- **Swap out inside names.** Before you send, look at each name that came from
  the code, docs or notes and not from the user: servers, queues, flags, modes,
  protocols. Say what the thing does for them ("the job that sends the
  invoices"), or explain the name where it first appears. If it does not affect
  them, leave it out.
- **Give every question this shape**, including "can I merge this?":

  > **Can I move the photos to the new server?** If yes, the gallery is down for
  > ten minutes tonight and loads faster after that. If no, it stays slow. I'd
  > do it tonight.

  "If yes" and "if no" say what they would see, pay or lose. "It improves the
  queue" is about the code, so work out what that does for them. When they
  would not notice either way, say that and give your pick.

## Writing for humans

Run `/unslop` over anything a person will read, before you commit, post, or
send it: commit messages, the PR title and body, README and doc edits, code
comments, and the closing reply. It strips AI tells (em dashes, filler,
hedging, chatbot phrases, puffery, bold-label lists) and replaces fancy
words with plain ones and passive voice with active. Apply it to text you
wrote or changed, not to prose you didn't touch.

## Multi-agent rules

- Never commit directly to `main`.
- One worktree and one branch per task and per agent — never reuse or modify
  another agent's worktree, branch, or uncommitted work. The one exception is
  the user's own idle PR, described below.
- **Scope check** before starting: skim open PRs' changed files
  (`gh pr list`, `gh pr diff <n> --name-only`) and look for uncommitted work
  in shared checkouts. Inspect overlapping diffs: independent edits to the same
  file may proceed in your own worktree. Ask only when changes conflict in
  behavior or depend on someone else's unfinished work. Do not modify another
  task's checkout.
- **An open PR may already cover the request, or your earlier PR may be merged.**
  Before you touch an existing PR's branch, run `check_pr.py` from
  `/new-feature` and follow its verdict: finish the user's own idle PR without
  asking, leave a PR alone when someone is on it, or start a new branch when it
  was merged. Pass `--mine` for a PR you opened or took over in this task, and
  `--named` for one the user told you to work on.
- Never force-push to `main` — and never plain `--force` anywhere; only
  `--force-with-lease`, only on your own task branch.
- Resolve lockfile conflicts by regenerating, never by hand-merging.
- Worktrees don't isolate shared resources: confirm a dev-server port
  answers *your* process before trusting it, and don't run schema
  experiments against a shared database.
- If a conflict can't be resolved confidently, stop and report instead of
  guessing.

## Completing a task that ships

1. Keep changes limited to the assigned task.
2. Run the applicable checks listed below.
3. Assemble applicable evidence into before/after pairs or content-check results.
4. Commit with a clear message, rebase onto the latest `origin/main`, and
   rerun the checks.
5. Push (`git push -u origin <branch>`; after rebasing an already-pushed
   branch, `--force-with-lease`).
6. Open the PR. The body must explain what changed, how it was tested (every
   claim backed by evidence), before/after proof, and any risks or follow-up
   work. Run the title and body through `/unslop` before posting.
7. Run `/greploop` when applicable, with the success and stopping conditions
   above. `/greploop-apps` selects the alternate trigger in that same workflow.
8. End by presenting the PR URL, after every applicable item in
   [Done](#done) holds.

Do not merge the PR unless explicitly instructed. Keep the worktree until
the PR is merged or closed.

## Done

A task that ships is done only when every applicable item is true. If an item
fails, fix it and check again. Do not claim success before then.

- [ ] Changes stay limited to the assigned task, on your own branch, not `main`.
- [ ] The applicable checks in "Checks in this repo" pass, and pass again after
      the rebase onto the latest `origin/main`.
- [ ] Changed runtime behavior has evidence: the failure recorded before the
      fix and the success after it. Documentation changes have content-check
      results: changed instructions inspected, runnable examples and links
      verified.
- [ ] Evidence is assembled into before/after pairs (`/before-and-after`
      screenshots, or output pairs for CLI changes) or content-check results.
      For a visible change, the images are in the PR body and their URLs load.
- [ ] The PR body explains what changed, how it was tested (every claim backed
      by evidence), before/after proof, and any risks or follow-up work.
- [ ] `/unslop` ran over the text you wrote for people: commit messages, the PR
      title and body, doc edits, code comments, and the closing reply.
- [ ] For code or executable workflow changes, or when requested, `/greploop`
      reached 5/5 on the current commit with every comment fixed or answered.
      Or Greptile could not review, someone other than the author did, and the
      reply says so. Or the loop hit its cap, and you reported the actual score
      and the remaining work.
- [ ] The PR is not merged unless someone explicitly asked for it.
- [ ] The closing reply presents the PR URL, says whether the change is live and
      names what happens after the merge.

## Checks in this repo

- `python3 -m pytest tests/ -q` runs the recorder and workflow regression tests.
  Requires Python 3.10+, pytest, ffmpeg and ffprobe with libx264 and the ass filter.
- `git diff --check` checks whitespace in the change.
- For changes to headless capture, run the documented Playwright example in an
  isolated directory and verify its output. Node, npm, and Chromium are needed.
- Validate edited skill frontmatter and local references. The installed
  skill-creator validator does not recognize the existing `compatibility` field;
  report that validator limitation instead of removing useful metadata.

Tests use synthetic recorder input and local API fixtures. They do not prove
native desktop capture on every OS, live uploads, or a live Greptile review.
Keep generated evidence under the ignored `.artifacts/` directory.

## Skill sources

| Skill | Source |
|---|---|
| `new-feature`, `code-structure`, `evidence-driven-testing` | this repo |
| `before-and-after` | this repo, vendored from [vercel-labs/before-and-after](https://github.com/vercel-labs/before-and-after) (or `npx skills add vercel-labs/before-and-after`) |
| `stageshow` | external, installed with `npx skills add benjitaylor/skills --skill stageshow` from [benjitaylor/skills](https://github.com/benjitaylor/skills) |
| `greploop` | this repo, vendored from [greptileai/skills](https://github.com/greptileai/skills) |
| `greploop-apps` | this repo, compatibility entrypoint requiring `greploop` |
| `unslop` | this repo, vendored from [cursor/plugins (pstack)](https://github.com/cursor/plugins/tree/main/pstack/skills/unslop); frontmatter edited so agents apply it unprompted (`disable-model-invocation` dropped, description scoped to text the agent writes or edits for people), body untouched |
