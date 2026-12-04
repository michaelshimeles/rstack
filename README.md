# rstack

rstack is [@michaelshimeles](https://github.com/michaelshimeles)'s agent development stack: six [agent skills](https://code.claude.com/docs/en/skills), the external `stageshow` skill, and a short [`AGENTS.md`](AGENTS.md) for the repos that use them. The skills take a change from a clean branch to a reviewed pull request, and the mechanical steps are scripts the agent runs. It is written for Claude Code, Cursor, Codex, and other agents that load `SKILL.md` folders.

[![skills.sh](https://skills.sh/b/michaelshimeles/rstack)](https://skills.sh/michaelshimeles/rstack)

Use it if you want an agent to work in its own worktree, prove each change with a test that fails before and passes after, and keep going until Greptile rates the PR 5/5.

## The workflow

![rstack workflow diagram: a task request goes through Isolate (/new-feature), Build (/code-structure), Prove (/evidence-driven-testing), and Ship, where /greploop re-runs Greptile until the PR scores 5/5 or hits a stop condition](docs/assets/workflow.png)

To edit the diagram, open [`docs/assets/workflow.excalidraw`](docs/assets/workflow.excalidraw) on [excalidraw.com](https://excalidraw.com). It still shows `/code-structure`, which was removed after the [eval](#what-the-eval-changed).

1. **Isolate.** `/new-feature` runs `scripts/worktree.py start`, which puts the edit in its own Git worktree and branch from `origin/main` and lists open PRs and their files for the overlap check. `worktree.py check` exits 1 on `main`, so work can't ship from there.
2. **Build.** No skill. The agent follows the project's own architecture.
3. **Prove.** `/evidence-driven-testing` records the failure before the fix and the success after it. For test suites, `scripts/before_after.py -- <test command>` runs the branch's new tests against the base code in a temporary copy, without `git stash`, and writes the before/after block for the PR. `scripts/pr_evidence.py` checks that a PR body has both halves.
4. **Ship.** Open the PR with evidence that fits the change. `/before-and-after` adds a screenshot table when visuals help. `/greploop` runs Greptile review cycles for code and executable workflow changes until `github_review.py gate` passes (a fresh 5/5 on the current commit with no unresolved Greptile threads), or until it hits the iteration cap or a timeout. `wait` gives up after `--idle-timeout` (180 seconds) when Greptile never reacts, so a repo without Greptile costs three minutes instead of the full wait. It then reports the real score.

`/unslop` runs over anything a person will read along the way: commit messages, the PR title and body, docs, and code comments. Its `scripts/tells.py` flags the mechanical tells (dashes, curly quotes, chatbot and filler phrases) and exits non-zero.

### What the eval changed

[`eval/`](eval/) holds a pre-registered ablation of this text: the [pre-registration](eval/PREREGISTRATION.md), the harness, and the [scorecard](eval/results/scorecard.md). On two seeded tasks (a bug fix and a small feature), agents with the full workflow and all skills scored a median 20 out of 20, against 19 for agents given only the target repo's checks and 19 or 20 for a single line saying how to run the tests. That gap is below the 2-point bar set before any run. The full setup also took about 35 times as long per task, mostly waiting for a Greptile review on a repo that had no Greptile. Following the rules written in advance, this change cut the workflow prose from `AGENTS.md`, deleted `code-structure`, and cut `new-feature` and `greploop` down to their script commands. The failure modes seen in the runs became scripts and a CI check.

## Skills

| Skill | What it does |
|---|---|
| [`new-feature`](new-feature/SKILL.md) | Isolate repository edits in a Git worktree before starting a feature, fix, or documentation change. Preserve a worktree already assigned to the same task. |
| [`evidence-driven-testing`](evidence-driven-testing/SKILL.md) | Records visual proof while testing UI behavior, with an annotated screen recording, scripted captures for headless runs, and measured output for non-UI changes. |
| [`before-and-after`](before-and-after/SKILL.md) | Captures before/after screenshots of web pages or elements for visual comparison and outputs a PR-ready markdown table. |
| [`greploop`](greploop/SKILL.md) | Address Greptile feedback on a PR, MR, or shelved changelist through bounded review and fix cycles. |
| [`greploop-apps`](greploop-apps/SKILL.md) | Run the greploop workflow with the `@greptile-apps` trigger when the normal trigger refuses a large PR. Requires `greploop`. |
| [`stageshow`](https://github.com/benjitaylor/skills) | External. Builds faux product UI as stills or animated cursor demos: app windows, dashboards, terminals, bento grids. React and plain CSS. |
| [`unslop`](unslop/SKILL.md) | Cut AI tells from text you write or edit for a human reader. Apply before committing, posting, or sending. |

### Skill notes

- **evidence-driven-testing.** The recorder, `scripts/evidence.py`, needs Python 3 and `ffmpeg`/`ffprobe` with `libx264` and the `ass` filter. It runs on Linux, macOS, and Windows with `doctor`, `start`, `annotate`, and `stop` commands, and writes `evidence.mp4`, `report.md`, and `manifest.json`. Run `python3 scripts/evidence.py doctor` from the skill folder to check your machine. The agent drives the app with computer use, or [cua-driver](https://github.com/trycua/cua) when it has no computer-use tools. The headless helper, `scripts/run-playwright.sh`, needs Node 20+ and npm and installs a pinned Playwright in a temp directory, outside your project. `scripts/before_after.py` and `scripts/pr_evidence.py` need only Python 3.10+ and Git. To hold PRs in another repo to the same bar, run `pr_evidence.py` on the PR body in CI, as `.github/workflows/pr-evidence.yml` does here.
- **before-and-after.** Drives the `@vercel/before-and-after` CLI. Install it with `npm i -g @vercel/before-and-after agent-browser`. The default upload host, 0x0.st, is public. Pass `--upload-url` for anything sensitive.
- **new-feature.** `scripts/worktree.py start <task>` creates the worktree and branch; `worktree.py check` exits 1 on `main`, a detached HEAD, or tracked `.artifacts/` files. Python 3.10+.
- **greploop.** Needs Greptile installed on the repo and an authenticated `gh`, `glab`, or `p4`. The GitHub helper, `scripts/github_review.py`, needs Python 3.10+. It records each trigger, rejects stale checks and summaries, lists and resolves unresolved Greptile threads, and its `gate` command exits 0 only for a fresh 5/5 with none left. The cap is `--max-iterations`, default 10, and `wait --idle-timeout` (default 180 seconds) stops early when Greptile never shows up.
- **greploop-apps.** Has no implementation of its own. Install it next to `greploop`.
- **unslop.** The body matches upstream, and a test pins it. `scripts/tells.py` is local. The frontmatter drops `disable-model-invocation: true` and scopes the description to text the agent writes or edits for people, so agents apply it without a typed `/unslop`. Put the flag back if you want slash-command-only behavior.

## Install

### With `npx skills`

The [`skills`](https://skills.sh) CLI installs to Claude Code, Cursor, Codex, and most other agents:

```bash
npx skills add michaelshimeles/rstack
npx skills add benjitaylor/skills --skill stageshow
```

The second command installs `stageshow`, which lives in [benjitaylor/skills](https://github.com/benjitaylor/skills) rather than this repo. Pass the same `-a` and `-g` flags to both commands.

Useful flags: `--list` shows the skills without installing, `-s <name>` picks skills, `-a <agent>` picks agents (`claude-code`, `cursor`, `codex`), and `-g` installs at user level instead of project level.

### By hand

Clone the repo and copy skill folders into your agent's skills directory. For Claude Code:

```bash
git clone https://github.com/michaelshimeles/rstack.git
cd rstack
mkdir -p ~/.claude/skills/
cp -r new-feature evidence-driven-testing before-and-after greploop greploop-apps unslop ~/.claude/skills/
```

`greploop-apps` only works with `greploop` installed beside it. `stageshow` is not in this repo; install it for Claude Code at user level with `npx skills add benjitaylor/skills --skill stageshow -a claude-code -g`.

### The workflow file

The skills work alone. `AGENTS.md` adds two things: a line telling the agent the skills carry scripts, and the repo's checks. Copy it into the root of the repo you want the agent to work in, put that repo's checks in one script or CI job, and name that one command in the "Checks in this repo" section. Cursor and Codex read `AGENTS.md` from the repo root. Claude Code reads `CLAUDE.md`, so add a `CLAUDE.md` that contains `@AGENTS.md`.

Once installed, agents pick skills by their descriptions. In Claude Code you can also call one directly, for example `/new-feature` or `/greploop`.

## Repo layout

```
AGENTS.md                    pointer to skill scripts, and this repo's checks
new-feature/                 SKILL.md, scripts/worktree.py
evidence-driven-testing/     SKILL.md, scripts/evidence.py, before_after.py, pr_evidence.py, run-playwright.sh, playwright/
before-and-after/            SKILL.md, scripts/upload-and-copy.sh, scripts/adapters/, LICENSE
greploop/                    SKILL.md, scripts/github_review.py, references/, LICENSE
greploop-apps/               SKILL.md, LICENSE
unslop/                      SKILL.md, scripts/tells.py, LICENSE
scripts/check.sh             every check, locally and in CI (.github/workflows/checks.yml)
tests/                       pytest suite for the scripts, plus the skill and text lint
eval/                        pre-registered ablation eval of this text (see eval/PREREGISTRATION.md)
```

## Checks

Run `scripts/check.sh` (CI runs the same script, and `.github/workflows/pr-evidence.yml` runs `pr_evidence.py` on each PR body). It needs Python 3.10+, pytest, PyYAML, and `ffmpeg`/`ffprobe` with `libx264` and the `ass` filter; shellcheck runs when installed. Besides the script tests, `tests/test_skills.py` checks skill frontmatter against the Agent Skills limits, relative links, the README tables, the pinned `unslop` body, and a byte budget per agent-facing file in `tests/text_budget.json`. The Playwright runner tests stub npm downloads, so if you change that helper, run a real Chromium capture too. The tests don't cover live uploads, every native capture backend, or a live Greptile review.

## Adding a skill

Create a folder with a `SKILL.md`, add it to the README tables, and give it an entry in `tests/text_budget.json`; `scripts/check.sh` fails until all three agree. Agents choose skills by their description, so lead with the trigger ("Use when..."). Put anything a script can check or do in a script, and keep the prose for judgment calls.

## Sources and licenses

`new-feature` and `evidence-driven-testing` were written here. The rest are vendored, each with its license in its folder:

| Skill | Upstream | License |
|---|---|---|
| `before-and-after` | [vercel-labs/before-and-after](https://github.com/vercel-labs/before-and-after) | PolyForm Shield 1.0.0 |
| `greploop` | [greptileai/skills](https://github.com/greptileai/skills) | MIT |
| `greploop-apps` | local entrypoint derived from greptileai's greploop | MIT |
| `stageshow` | [benjitaylor/skills](https://github.com/benjitaylor/skills), installed from upstream, not vendored | see upstream |
| `unslop` | [cursor/plugins (pstack)](https://github.com/cursor/plugins/tree/main/pstack/skills/unslop) | MIT |

The repo has no top-level license file. Only the vendored skills ship a license.
