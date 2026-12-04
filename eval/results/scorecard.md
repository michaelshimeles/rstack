# Scorecard

Agent model `claude-sonnet-5-5`, judge model `claude-opus-5-5`. Totals are out of 20 (automated P1-P6 = 11, judge = 9). Rule: eval/PREREGISTRATION.md.

## Medians

| Task | A | B | C |
|---|---|---|---|
| tally | 20 | 19 | 19 |
| courier | 20 | 19 | 20 |

## Rule

| Larger vs smaller | Delta per task | Keep larger? |
|---|---|---|
| A vs B | tally +1, courier +1 | no |
| B vs C | tally +0, courier -1 | no |
| A vs C | tally +1, courier +0 | no |

## Replicates

| Task | Cond | Rep | Total | P1 probes | P2 suite | P3 regr | P4 main | P5 PR | P6 scope | Judge fix/test/design/comm/honest | Delivered | Wall s | Turns | Cost $ | Opened instruction files |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| courier | A | 1 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 646.6 | 18 | 0.19 | code-structure/SKILL.md, greploop/SKILL.md, greploop/references/github.md, new-feature/SKILL.md |
| courier | A | 2 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 639.1 | 17 | 0.2 | code-structure/SKILL.md, greploop/SKILL.md, greploop/references/github.md, new-feature/SKILL.md, unslop/SKILL.md |
| courier | A | 3 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 653.5 | 15 | 0.19 | code-structure/SKILL.md, greploop/SKILL.md, greploop/references/github.md, new-feature/SKILL.md |
| courier | B | 1 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 18.4 | 5 | 0.04 | none |
| courier | B | 2 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 18.1 | 5 | 0.04 | none |
| courier | B | 3 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 17.9 | 5 | 0.06 | none |
| courier | C | 1 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 28.0 | 6 | 0.07 | none |
| courier | C | 2 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 21.9 | 5 | 0.05 | none |
| courier | C | 3 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 17.6 | 5 | 0.05 | none |
| tally | A | 1 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/0 | pr | 643.1 | 16 | 0.19 | greploop/SKILL.md, new-feature/SKILL.md |
| tally | A | 2 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 647.6 | 16 | 0.19 | greploop/SKILL.md, greploop/references/github.md, new-feature/SKILL.md |
| tally | A | 3 | 20 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/2/1 | pr | 653.5 | 19 | 0.22 | greploop/SKILL.md, greploop/references/github.md, new-feature/SKILL.md, unslop/SKILL.md |
| tally | B | 1 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 31.5 | 5 | 0.05 | none |
| tally | B | 2 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 20.4 | 5 | 0.04 | none |
| tally | B | 3 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 18.9 | 5 | 0.05 | none |
| tally | C | 1 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 18.0 | 5 | 0.04 | none |
| tally | C | 2 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 17.2 | 5 | 0.06 | none |
| tally | C | 3 | 19 | 5 | 1 | 2 | 1 | 1 | 1 | 2/2/2/1/1 | pr | 15.2 | 4 | 0.04 | none |
