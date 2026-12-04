# Agent workflow

Installed skills carry scripts for mechanical steps; check a skill's `scripts/`
folder before doing such a step by hand.

## Checks in this repo

Run `scripts/check.sh`. CI runs it too, and on pull requests it also runs
`evidence-driven-testing/scripts/pr_evidence.py` on the PR body.
