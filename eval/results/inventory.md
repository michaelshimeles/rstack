# Inventory of agent-facing text

Sizes in bytes at `cdc284a` (before), after the prune commit (`3bc70bf`, the text the eval
tested), and after applying the pre-registered rules to the eval results. The repo has no
Cursor rules, no `CLAUDE.md`, and no architecture or spec docs. LICENSE files
(legal text) and `docs/assets/workflow.*` (diagram) are out of scope.

| File | Loaded | Before | After prune | After eval rules |
|---|---|---:|---:|---:|
| `AGENTS.md` | every turn | 6,861 | 2,293 | 303 |
| `new-feature/SKILL.md` | on demand | 3,051 | 1,601 | 602 |
| `code-structure/SKILL.md` | on demand | 5,060 | 2,014 | deleted |
| `evidence-driven-testing/SKILL.md` | on demand | 16,932 | 6,190 | 6,338 |
| `before-and-after/SKILL.md` | on demand | 4,535 | 3,463 | 3,463 |
| `greploop/SKILL.md` | on demand | 3,901 | 3,338 | 1,391 |
| `greploop/references/github.md` | on demand | 4,029 | 2,109 | deleted |
| `greploop/references/graphql-queries.md` | on demand | 999 | deleted | deleted |
| `greploop/references/gitlab-api.md` | on demand | 2,631 | 2,631 | 2,631 |
| `greploop/references/perforce.md` | on demand | 1,413 | 1,413 | 1,413 |
| `greploop-apps/SKILL.md` | on demand | 1,074 | 1,074 | 1,074 |
| `unslop/SKILL.md` | on demand | 6,758 | 6,758 | 6,758 |
| **Agent-facing total** | | **57,244** | **32,884** | **23,973** |
| `README.md` (for people) | when read | 9,648 | 10,633 | 11,624 |

## Claims and what happened to them

R = restates code, CLI help, or another file: deleted. E = mechanically
enforceable: moved into a script, test, or CI, then the prose was deleted or
cut to one routing line. J = judgment a check can't make: kept, shortened.

### AGENTS.md

| Claim | Class | Now |
|---|---|---|
| Reviews and investigations need no worktree or PR; ship only when asked | J | kept |
| Start from `origin/main`, never build on `main`, one worktree per task | E | `worktree.py start` and `check` |
| Scope check with `gh pr list` / `gh pr diff` | E + J | `start` lists PRs, files, dirty checkouts; when to ask stays |
| `/code-structure` for extraction; existing architecture wins | J | kept |
| `/stageshow` for faux UI | R | deleted (its description says the same) |
| Run relevant checks | E | `scripts/check.sh` and CI |
| Capture the failure before the fix | J | kept |
| `/before-and-after` when screenshots help; ship-beat notes on flags, sandbox, 0x0.st | R | deleted; the sandbox fix moved to before-and-after's error table |
| Greploop until 5/5 with zero unresolved findings on the current commit | E | `github_review.py gate` |
| Stop at cap, timeout, missing integration; don't raise the cap | R | one clause; the rule lives in greploop |
| Run `/unslop` on human-facing text; list of tells | R + E | one line; `unslop/scripts/tells.py` |
| Never commit to `main` | E | `worktree.py check` |
| Never plain `--force`; `--force-with-lease` on your own branch | J | kept (client-side push can't tell lease from force) |
| Regenerate lockfiles; ports and databases are shared; stop if unsure | J | kept |
| Completing a task, steps 1-8 | E + J | rebase warning in `check`; PR body content and URL kept |
| Don't merge unless asked; keep the worktree until the PR closes | J | kept |
| Checks: pytest, `git diff --check` | E | `scripts/check.sh` |
| Validate skill frontmatter and local references | E | `tests/test_skills.py` |
| The skill-creator validator ignores `compatibility`; report it | R | deleted; the new lint knows the field and found it 184 characters over the spec's 500 |
| Keep evidence under ignored `.artifacts/` | E | test on `.gitignore`; `start` adds it to `info/exclude` in other repos; `check` fails on tracked files |
| Skill sources table | R | deleted (README has it) |

### Skills and references

| File | R (deleted) | E (now code) | J (kept) |
|---|---|---|---|
| new-feature | none | detect assigned worktree, fetch, unique name, create outside checkout, verify branch, cleanup command | when to ask about overlapping PRs, installing deps |
| code-structure | quick-reference table, anti-pattern table, email example, mental model (each restated the core rule) | none | layering rule, when to extract, service function shape, migration order |
| evidence-driven-testing | recorder internals, platform table, crash-safe capture, pidfd and supervisor stop logic, stop status walkthrough (all in `evidence.py`, `--help`, or `doctor` output), Playwright helper internals | 80-character limit (recorder rejects it) | evidence choice, live-session rule, assertion discipline, guardrails, fallbacks, headless example, posting |
| before-and-after | flag table and quick reference (`--help`) | none | package warning, behavior rules, capture and delivery, errors |
| greploop | freshness mechanics restated from the helper | final verification as `gate` | finding triage, stop conditions, report |
| greploop/references/github.md | start and wait semantics the helper enforces and explains in its errors | thread pagination, bot login matching, resolve, gate | when posting is authorized, stuck checks, metadata gaps |
| graphql-queries.md | whole file | `threads` and `resolve` commands | none |
| gitlab-api.md, perforce.md | none | none without platform access | kept; unevaluated |
| greploop-apps | none | none | kept |
| unslop | none (README promises the body matches upstream) | 12 of 31 patterns in `scripts/tells.py`; a test pins the body hash | the other 19 patterns, voice |

## After the eval

The rules in `PREREGISTRATION.md` failed for A against B and for B against C,
so:

| File | Rule | Now |
|---|---|---|
| `AGENTS.md` | 1, 2 | one line pointing at skill scripts, plus the repo's single check command |
| `new-feature/SKILL.md` | 3 (opened 6/6, has scripts) | frontmatter and the two `worktree.py` commands |
| `greploop/SKILL.md` | 3 (opened 6/6, has scripts) | frontmatter, the five `github_review.py` commands, GitLab and Perforce pointers |
| `greploop/references/github.md` | 3 | deleted; its commands moved into `SKILL.md` |
| `code-structure/` | 3 (opened 3/3 on courier, no scripts) | deleted |
| `evidence-driven-testing`, `unslop` | 4 (opened 0/6 and 2/6) | kept; root lines naming them were already gone under rule 1 |
| `before-and-after`, `greploop-apps`, GitLab and Perforce references | 5 | unchanged, unevaluated |
