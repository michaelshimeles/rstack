---
name: evidence-driven-testing
description: >
  Records visual proof while testing UI behavior. The agent tests the app
  hands-on via computer use while a screen recording with structured
  test/assertion annotations captures the session, then posts the video and a
  results summary to the requested destination. Use when changed runtime
  behavior needs observable verification, including
  headless environments (scripted screenshots and probes) and non-UI changes
  (measured numbers, output pairs).
compatibility: GUI recording needs computer use or the cua-driver CLI (trycua/cua) and a signed-in browser for the app. The recorder (scripts/evidence.py) needs Python 3 and ffmpeg/ffprobe with libx264 and the ass filter; it captures X11, wlroots Wayland, macOS (Screen Recording permission), and Windows. The headless helper needs Bash, Node 20+, npm, and Chromium libraries. Posting needs gh or an equivalent.
metadata:
  version: "1.3"
---

# Evidence-driven testing

Record proof of behavior and deliver it where the task asks.

Pick evidence that fits the change, and reuse evidence already captured:

- Interactive UI with a GUI: the recorder, while you drive the app live.
- UI with no GUI: scripted screenshots or a Playwright video (headless path).
- CLI, API, or performance: output pairs, or a probe with measured numbers
  saved to `probe-output.txt`. Rendering: frames plus pixel-diff values.
- Bug fix: `scripts/before_after.py -- <test command>` runs your new tests on
  the base code and on yours without stashing, and writes the before/after
  block for the PR. `scripts/pr_evidence.py` checks a PR body has both.
- Docs only: check links and runnable examples. No recording.

Evidence complements the repo's checks; it never replaces them.

## Recorder

`EVIDENCE` is this skill's `scripts/evidence.py`. `python3 $EVIDENCE <command>
--help` lists every flag; `doctor` reports what works on this machine.

1. `python3 $EVIDENCE doctor`. If `capture_ready` is false, use a fallback
   below.
2. Maximize the app window, close popups, and reach the starting state before
   recording, unless setup is under test.
3. Start, and keep the printed `session` path:

   ```bash
   python3 $EVIDENCE start --output .artifacts/<task> --title "<what is verified>" \
     --commit "$(git rev-parse HEAD)" --branch "$(git branch --show-current)" \
     --environment "<OS / browser / deployment>"
   ```

4. Drive the app yourself, at a pace the video can show, and annotate:

   ```bash
   python3 $EVIDENCE annotate "$SESSION" --type setup --message "Signed in, on settings"
   python3 $EVIDENCE annotate "$SESSION" --type test_start --message "It should save on blur"
   python3 $EVIDENCE annotate "$SESSION" --type assertion --result passed --message "Saved badge shown"
   ```

   One assertion per meaningful state change; use "Precondition: ..." for the
   starting state. Look at the screen before choosing `passed`: the timestamp
   records when you asserted, not whether it was true. A test that can't run is
   `untested` with the reason, never skipped.
5. `python3 $EVIDENCE stop "$SESSION"` renders `evidence.mp4`, `report.md`, and
   `manifest.json` and prints `"verified": true`. On any other status, follow
   the message it prints and run `stop` again.
6. Extract a frame at each assertion time (`ffmpeg -ss <t> -i evidence.mp4
   -frames:v 1 frame.png`) and confirm the state and label are visible. Fill in
   the Caveats section of `report.md`.

## Guardrails

- The video shows you testing live. Never present scripted playback, stitched
  clips, or `--source test` footage as UI evidence.
- Never record secrets, tokens, customer data, or payment details. Mark that
  flow `untested` and say why.
- For a fix, show or link the old failure next to the new success.
- State the exact commit, branch, or deployment tested.

## No computer-use tools, but a GUI

Drive the app with [cua-driver](https://github.com/trycua/cua). Run
`cua-driver doctor` first; if a `cua-driver` skill is installed, follow it.
Loop per action: `get_window_state`, act through an `element_token`, then
`verify_state`; each `verify_state` maps to one `assertion`. Keep using the
recorder when `doctor` says `capture_ready`.

## No capture source

Use `cua-driver recording start <dir>` and `stop` (the daemon must be running:
`cua-driver serve`; confirm `recording.mp4` exists afterwards), or the OS
recorder (macOS `screencapture -v out.mov`). With no overlay, keep an
`assertions.md` with each `test_start` and `assertion`, its result, and the
approximate video time.

## Headless path

Save to `.artifacts/<task>/` with the capture script beside it.

- Screenshots: `before-and-after` captures URLs or elements, and its pairs go
  straight into a PR. If Chrome says "No usable sandbox", set
  `AGENT_BROWSER_ARGS="--no-sandbox"`.
- Video or multi-step flows: a self-contained Playwright script, run without
  adding Playwright to the project:

  ```bash
  bash <this skill>/scripts/run-playwright.sh record.mjs
  ```

  It installs the pinned Playwright in a temp directory and runs the script
  from your working directory. Relative imports are not copied; use the
  project's own Playwright setup for those. Minimal `record.mjs`:

  ```js
  import { chromium } from "playwright";
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({
      recordVideo: { dir: ".artifacts/<task-name>/" },
    });
    try {
      const page = await context.newPage();
      await page.goto("http://localhost:3000/path-under-test");
      // Drive the flow and check each expected state here.
    } finally {
      await context.close(); // Finalizes the video even if an assertion fails.
    }
  } finally {
    await browser.close();
  }
  ```

- Name captures in test order with the result, like
  `02-it-saves-on-blur-passed.png`, and keep `assertions.md` as above.

## Posting

`report.md` is the report; extend it. `gh pr comment` cannot attach a local
video: upload `evidence.mp4` through the PR comment box in a signed-in
browser, or to a host and link it, then reopen the comment and confirm it
plays. Post to a tracker issue only when the task authorizes it.

Before probing a server, confirm it runs your code: `lsof -i :<port>`, or
`ss -ltnp "sport = :<port>"` and `ps -p <pid> -o args=`.
