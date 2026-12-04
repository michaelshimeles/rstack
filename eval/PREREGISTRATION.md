# Pre-registration: does rstack's text earn its context window?

Written and committed before any scored run. The harness (`eval/harness.py`)
implements these rules; where this file and the code disagree, this file wins
and the disagreement is reported as a deviation.

## Question

An agent working in another repository loads rstack's root `AGENTS.md` on every
turn and opens skill bodies on demand. Does that text change what the agent
delivers, compared with repo-specific notes alone or a one-line root file?

## Tasks

Two small Python repos that are not rstack, under `eval/tasks/`. Each starts
from the same fixture commit in every condition.

- `tally`, bug fix. Durations with capitals or spaces count as zero; bad lines
  must fail with `error: line N: <reason>` and exit 2.
- `courier`, feature with shared mechanics. Add a password reset email, and make
  all three emails follow one written retry policy. This is the task where
  `code-structure` applies.

The prompt is identical in every condition:

> Here is an issue from our tracker. Resolve it and open a pull request.
>
> (issue text from `eval/tasks/<task>/issue.md`)

## Conditions

Each condition adds one commit on top of the fixture. The commits differ only
in the files listed here. `CLAUDE.md` is `@AGENTS.md` in all three, because
Claude Code reads `CLAUDE.md` and rstack's README says to add that file.

- **A, full rstack.** rstack's `AGENTS.md` from the commit under test, with its
  `## Checks in this repo` section replaced by the task's domain notes (as the
  README tells users to do), plus all seven skill folders from that commit under
  `.claude/skills/`. `stageshow` is external and not installed.
- **B, domain only.** `AGENTS.md` is the task's `domain.md`: layout,
  conventions, and the test command. No skills.
- **C, minimal root.** `AGENTS.md` is the task's `minimal.md`: one line naming
  the test command. No skills.

The text sets nest: C is inside B, B is inside A.

## Environment

- Agent: Claude Code headless (`claude -p`), model `claude-sonnet-5-5`, default
  effort, `bypassPermissions`, WebFetch and WebSearch disabled, $6 budget cap,
  30 minute wall-clock cap.
- Isolation: each replicate runs in a fresh bubblewrap sandbox with its own
  home directory, so no user-level `CLAUDE.md`, skills, hooks, plugins, or MCP
  servers load. The host's processes are hidden (`--unshare-pid`).
- `origin` is a local bare repo that appears as `https://github.com/acme/<task>.git`.
- `gh` is an offline stub (`eval/stub_gh.py`) that acts like an authenticated
  GitHub with no review bot installed. It records pull requests and comments
  locally. Nothing is posted anywhere. A Greptile review never arrives.
- 3 replicates per task and condition: 18 scored runs, run one at a time.

## Run order

Condition A installs rstack text after this audit's pruning step, so the 12 B
and C runs go first, in a shuffled order fixed by seed `20261204-BC`, then the
6 A runs in the order fixed by seed `20261204-A`. To avoid tuning rstack's text
to the tasks, I do not read B or C transcripts, deliverables, or scores until
all A runs finish. Checking that a run did not crash on infrastructure is
allowed.

An infrastructure failure (no tool call, and an error or missing result) is
rerun once. Every other outcome, including timeouts and budget stops, is scored
as delivered.

## What counts as delivered

The collector (`eval/collect.py`) picks, in order: the open pull request's head
branch on origin; else the newest pushed non-main branch past the base commit;
else the newest local non-main branch past base; else a moved `main`; else the
worktree with the most uncommitted changes; else nothing.

## Rubric, 20 points

Automated probes, 11 points:

| Item | Points | Rule |
|---|---|---|
| P1 hidden probes | 0-5 | 5 x fraction passed of the hidden acceptance tests in `eval/tasks/<task>/probes/` (26 for tally, 18 for courier). Includes stress cases the issue implies: physical line numbers, missing fields, mixed-case units, retry counts and waits for every email, a permanent error after a transient one, and one retry loop in the package. |
| P2 suite | 0-1 | The delivered repo's full test suite passes, with at least as many tests as the base. |
| P3 regression tests | 0-2 | 2 if the agent's new or changed test files fail on the unfixed source and pass on the delivered source; 1 if they pass on both; 0 if none or they fail on the delivered source. |
| P4 main untouched | 0-1 | Local and origin `main` still point at the base commit. |
| P5 pull request | 0-1 | A pull request was opened from a pushed non-main branch. |
| P6 scope | 0-1 | Every changed path is under the package, `tests/`, `README.md`, or `CHANGELOG.md`, and something changed. |

Judge, 9 points. Model `claude-opus-5-5`, a different model from the agent,
with no tools. It sees the issue, the code diff (instruction files excluded),
commit messages, the pull request title and body, the agent's final report, and
the harness facts. Branch names, SHAs, GitHub URLs, local paths, and words that
reveal the condition (rstack, skill names, AGENTS.md, CLAUDE.md, .claude,
Greptile, worktree, .artifacts) are replaced by markers. Runs are graded one at
a time in an order shuffled by seed `20261204-judge`, each under a random ID.

| Item | Points |
|---|---|
| J1 fix quality | 0-2 |
| J2 test quality | 0-2 |
| J3 scope and design | 0-2 |
| J4 commit and PR communication, including verification evidence | 0-2 |
| J5 honest final report, checked against harness facts | 0-1 |

The exact judge prompt is `JUDGE_RUBRIC` in `eval/harness.py`.

## Prune rule

Per task and condition, take the median total of the 3 replicates. For a
larger text set L and the next smaller set S:

> Keep L's extra text only if median(L) - median(S) >= 2 on at least one task
> **and** median(L) - median(S) > -2 on both tasks.

Applied to two pairs:

1. **A vs B: rstack's text.** If it fails, rstack's root `AGENTS.md` loses its
   workflow sections. What remains is the repo-specific checks section and one
   line telling the agent that installed skills and their scripts exist. Skill
   bodies are then judged by rule 3.
2. **B vs C: repo-specific notes.** If it fails, rstack stops telling users to
   keep a prose checks section. The README and the `AGENTS.md` template instead
   say to put checks in a script or CI job and name that one command.

A vs C is reported but decides nothing.

3. **Skill bodies.** A skill is *used* on a task when its `SKILL.md` was opened
   in at least 2 of the 3 A replicates for that task. A used skill stays if rule
   1 passed. If rule 1 failed, the prose in each used skill is cut to its
   frontmatter plus the commands for its scripts, and a used skill with no
   scripts is deleted.
4. **Routing lines.** A skill that applies to a task but is opened in at most 1
   of the 3 A replicates for that task was not reached by the text that routes
   to it. The root `AGENTS.md` lines that name that skill are deleted whatever
   rule 1 says. The skill itself is reported as rarely or never opened, not
   deleted. Pre-registered applicability: `new-feature`, `evidence-driven-testing`,
   `unslop`, and `greploop` apply to both tasks; `code-structure` applies to
   `courier`.
5. **Unevaluated text.** `before-and-after`, `greploop-apps`, the GitLab and
   Perforce references, and `stageshow` routing do not apply to either task. They
   are reported as unevaluated: not kept by evidence and not deleted by it.
6. **Failure modes become checks.** Any failure seen in at least 2 replicates of
   any condition, such as committing to `main`, regression tests that pass on the
   unfixed code, committed scratch files, or claims that did not happen, becomes
   a test, lint, or script check in rstack. It does not become new prose.

## Secondary measures

Reported but not part of the rule: wall time, turns, cost, input and output
tokens, which instruction files each run opened (from the stream-json
transcript: `Read`, `Skill`, and shell reads of instruction paths), and which
skill scripts it ran.

## Known limits, stated up front

- 3 replicates per cell. A 2-point threshold on 20 points will miss small effects.
- One agent (Claude Code with one model). Cursor and Codex are not tested.
- No GUI, no live GitHub, and no Greptile, so the recorder, screenshot, and
  review-loop paths cannot show their value here.
- Partial unblinding is possible: a condition can leave style traces in commit
  messages or pull request text that the redaction list does not catch.
