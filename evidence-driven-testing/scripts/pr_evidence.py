#!/usr/bin/env python3
"""Check that a PR body shows the failure before the change and the success after it.

  pr_evidence.py PR_BODY.md      # or - for stdin; exit 0 = evidence present, 1 = missing

"Before" needs a sentence that names the old state (before, base, unfixed, with
the old code, without the fix, on main) together with a failure (failed, fails, error,
traceback, exit 1), or a "Before" label followed by failing output. "After"
needs a pass (N passed, passes, exit 0) in a sentence that reports no failures.
A line that says only "No behavior change" passes, for docs and refactors.
`before_after.py` writes a block that satisfies this.
"""

import argparse
import re
import sys

BEFORE = re.compile(r"\b(before|base|unfixed|without (the|this) (fix|change)|on main|old code|(with|against|on|using|and) (the )?old)\b", re.I)
FAILURE = re.compile(r"\b(\d+ failed|fail(s|ed|ing|ure)?|errors?|traceback|exit(ed)? (code |status )?[1-9]\d*)\b", re.I)
PASSED = re.compile(r"\b(\d+ passed|pass(es|ed)?|exit(ed)? (code |status )?0)\b", re.I)
NO_CHANGE = re.compile(r"^\W*no (runtime |user-visible )?behaviou?r change\W*$", re.I | re.M)


def check(body):
    if NO_CHANGE.search(body):
        return True, "declares no behavior change"
    lines = [part for line in body.splitlines() for part in re.split(r"(?<=[.;])\s+(?=[A-Z])", line)]
    before = any(BEFORE.search(line) and FAILURE.search(line) for line in lines)
    if not before:
        # A "Before:" heading or bold label followed by a code block of failures.
        for index, line in enumerate(lines):
            if re.match(r"^\W*(before|base)\b", line, re.I) and FAILURE.search("\n".join(lines[index + 1:index + 12])):
                before = True
                break
    after = any(PASSED.search(line) and not re.search(r"\b[1-9]\d* failed\b", line) for line in lines)
    if before and after:
        return True, "shows a failure before and a pass after"
    missing = [name for name, present in (("a failing before", before), ("a passing after", after)) if not present]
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
