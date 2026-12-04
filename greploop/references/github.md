# GitHub review attempts

`REVIEW` is this skill's `scripts/github_review.py`. Run it from the target
repository with authenticated `gh`; `python3 "$REVIEW" --help` lists the
commands. Both trigger names use the same implementation.

```bash
python3 "$REVIEW" start --repo OWNER/REPO --pr 123 \
  --trigger @greptile --output .artifacts/greploop/attempt-1.json
python3 "$REVIEW" wait .artifacts/greploop/attempt-1.json --timeout 600
python3 "$REVIEW" threads --repo OWNER/REPO --pr 123
python3 "$REVIEW" resolve THREAD_ID ...
python3 "$REVIEW" gate .artifacts/greploop/attempt-1.json
```

`start` posts a PR comment, so use it only when the task authorizes the loop.
Use a new attempt path each cycle; the script refuses to overwrite one. If
`start` fails after posting, inspect the PR before retrying, and run `wait` on
the existing attempt instead of posting again. If a Greptile check is running,
`start` refuses; let it finish. After `--stuck-after` seconds (default 1800) it
treats the check as stuck. Pass `--ignore-check ID` only for a check you have
confirmed is stuck.

`wait` posts nothing. It accepts only a score newer than the trigger and tied
to the current head, and saves it as `attempt-1.result.json`. On "too many
files changed" with the default trigger it stops; start a new attempt with
`--trigger @greptile-apps`. A failed check can still carry findings, so read
the returned `body`, including general-comment findings, not only inline
threads.

`threads` returns every page of unresolved threads opened by the trusted bot.
Read a thread's whole discussion before treating it as addressed. Resolve only
threads whose fixes are pushed. `gate` exits 0 only for a fresh 5/5 on the
current head with no unresolved Greptile threads; report its `reasons`
otherwise.

Trusted bots default to `greptile-apps[bot]` and `greptile-apps-staging[bot]`.
For another installation, verify its login and pass `--bot LOGIN` to `start`
and `threads`. If a provider omits revision metadata, report that freshness
could not be verified. Do not substitute the PR description or a `5/5` string
found elsewhere.
