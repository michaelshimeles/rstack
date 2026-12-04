---
name: new-feature
description: Isolate repository edits in a Git worktree before starting a feature, fix, or documentation change. Preserve a worktree already assigned to the same task. Read-only reviews and investigations do not need a new worktree.
---

# New feature

```bash
python3 <this skill>/scripts/worktree.py start "<short task name>"  # worktree + branch from origin/main; prints the path, open PRs, dirty checkouts
python3 <this skill>/scripts/worktree.py check                       # before committing or pushing; exit 1 means stop
```

`--help` on either command lists the options.
