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

On GitHub, `REVIEW` is this skill's `scripts/github_review.py`; `python3 "$REVIEW" <command> --help` lists the options.

```bash
python3 "$REVIEW" start --repo OWNER/REPO --pr N --output .artifacts/greploop/attempt-1.json  # posts one trigger; new path each cycle; --trigger @greptile-apps for large PRs; refuses past --max-iterations (10)
python3 "$REVIEW" wait .artifacts/greploop/attempt-1.json  # posts nothing; stops early when Greptile never shows up
python3 "$REVIEW" threads --repo OWNER/REPO --pr N          # unresolved Greptile threads, all pages
python3 "$REVIEW" resolve THREAD_ID ...                     # once the fix is pushed
python3 "$REVIEW" gate .artifacts/greploop/attempt-1.json  # exit 0 only for a fresh 5/5 with no unresolved threads
```

GitLab: [references/gitlab-api.md](references/gitlab-api.md). Perforce: [references/perforce.md](references/perforce.md).
