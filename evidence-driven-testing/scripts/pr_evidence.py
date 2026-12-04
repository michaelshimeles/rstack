#!/usr/bin/env python3
"""Check that a PR body shows the failure before the change and the success after it.

  pr_evidence.py PR_BODY.md      # or - for stdin; exit 0 = evidence present, 1 = missing

"Before" needs a sentence that names the old state (before, base, unfixed, with
the old code, without the fix, on main) together with a failure (failed, fails, error,
traceback, exit 1), or a "Before" label followed by failing output. "After"
needs a pass (N passed, passes, exit 0) in a sentence that reports no failures
and sits outside the before output.
A line that says only "No behavior change" passes, for docs and refactors.
`before_after.py` writes a block that satisfies this.
"""

import argparse
import re
import sys

BEFORE = re.compile(r"\b(before|base|unfixed|without (the|this) (fix|change)|on main|old code|(with|against|on|using|and) (the )?old)\b", re.I)
FAILURE = re.compile(r"\b(\d+ failed|fail(s|ed|ing|ure)?|errors?|traceback|exit(ed)? (code |status )?[1-9]\d*)\b", re.I)
PASSED = re.compile(r"\b(\d+ passed|pass(es|ed)?|exit(ed)? (code |status )?0)\b", re.I)
BEFORE_LABEL = re.compile(r"^\W*(before|base)\b", re.I)
AFTER_LABEL = re.compile(r"^\W*(after|now|(with|on) (the|this) (fix|change|branch))\b", re.I)
NO_CHANGE = re.compile(r"^\W*no (runtime |user-visible )?behaviou?r change\W*$", re.I | re.M)


def before_block(lines, index):
    """A "Before" label and its output: the code fence under it, else the lines up to an "After" label."""
    following = next((i for i in range(index + 1, len(lines)) if lines[i].strip()), None)
    if following is not None and lines[following].strip().startswith("```"):
        close = next((i for i in range(following + 1, len(lines)) if lines[i].strip().startswith("```")), len(lines) - 1)
        return range(index, close + 1)
    if FAILURE.search(lines[index]):
        return range(index, index + 1)
    limit = min(len(lines), index + 13)
    return range(index, next((i for i in range(index + 1, limit) if AFTER_LABEL.match(lines[i])), limit))


def check(body):
    if NO_CHANGE.search(body):
        return True, "declares no behavior change"
    lines = [part for line in body.splitlines() for part in re.split(r"(?<=[.;])\s+(?=[A-Z])", line)]
    before = None
    for index, line in enumerate(lines):
        labeled = BEFORE_LABEL.match(line)
        block = before_block(lines, index) if labeled else range(index, index + 1)
        if BEFORE.search(line) and FAILURE.search(line) or labeled and FAILURE.search("\n".join(lines[i] for i in block)):
            before = block
            break
    # Passing output inside the before block is part of the before, not an after.
    after = any(PASSED.search(line) and not re.search(r"\b[1-9]\d* failed\b", line)
                for index, line in enumerate(lines) if before is None or index not in before)
    if before is not None and after:
        return True, "shows a failure before and a pass after"
    missing = [name for name, present in (("a failing before", before is not None), ("a passing after", after))
               if not present]
    return False, "PR body is missing " + " and ".join(missing) + " (see before_after.py)"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="file with the PR body, or - for stdin")
    args = parser.parse_args(argv)
    body = sys.stdin.read() if args.path == "-" else open(args.path, encoding="utf-8").read()
    ok, reason = check(body)
    print(reason)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
