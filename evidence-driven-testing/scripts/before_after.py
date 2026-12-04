#!/usr/bin/env python3
"""Run a test command on the base code and on yours, without touching git state.

  before_after.py [--base origin/main] -- python3 -m pytest -q

The base run uses `git archive` of --base plus your new or changed test files
and conftest.py files, so it shows whether those tests catch the bug. Nothing is
stashed, checked out, or committed. Writes a Markdown before/after block (default
.artifacts/before-after.md) for the PR body and prints a JSON summary.
The base copy is not a Git checkout, so tests that run git on the repo fail
there for that reason alone; read the before output.

Exit 0 when the tests fail on the base and pass on your code; 1 otherwise.
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

# Test files plus pytest's conftest.py, so new fixtures reach the base run too.
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)(test_[^/]+|conftest\.py)$|_test\.[^/]+$|\.(test|spec)\.[^/]+$")
LINKED_DIRS = ("node_modules", ".venv", "venv", "vendor")


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True).stdout


def changed_test_files(root, base):
    tracked = git("diff", "--name-only", "-z", base, "--", ".", cwd=root).decode().split("\0")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z", cwd=root).decode().split("\0")
    return sorted({path for path in tracked + untracked if path and TEST_FILE.search(path) and (root / path).is_file()})


def run(command, cwd):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    output = (result.stdout + result.stderr).strip().splitlines()
    return {"exit": result.returncode, "tail": "\n".join(output[-40:])}


def block(title, command, outcome):
    return f"**{title}.** `{' '.join(command)}` exited {outcome['exit']}:\n\n```text\n{outcome['tail']}\n```\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="origin/main", help="revision without your change (default origin/main)")
    parser.add_argument("--tests", nargs="*", help="test files to carry onto the base (default: changed test files)")
    parser.add_argument("--out", default=".artifacts/before-after.md")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- then the test command")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give the test command after --")
    root = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd()).decode().strip())
    base_sha = git("rev-parse", "--verify", f"{args.base}^{{commit}}", cwd=root).decode().strip()
    tests = args.tests if args.tests is not None else changed_test_files(root, base_sha)
    if not tests:
        print(json.dumps({"ok": False, "reason": "no new or changed test files; add a test that shows the bug"}))
        return 1

    with tempfile.TemporaryDirectory(prefix="before-after-") as scratch:
        base_tree = Path(scratch) / "base"
        base_tree.mkdir()
        with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", base_sha, cwd=root))) as archive:
            archive.extractall(base_tree, filter="data")
        for path in tests:
            target = base_tree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / path, target)
        for name in LINKED_DIRS:
            if (root / name).is_dir() and not (base_tree / name).exists():
                os.symlink(root / name, base_tree / name)
        before = run(command, base_tree)
    after = run(command, root)

    out = root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        block(f"Before: base {base_sha[:7]} with this branch's tests", command, before) + "\n"
        + block("After: this branch", command, after)
    )
    ok = before["exit"] != 0 and after["exit"] == 0
    reason = ("tests fail on the base and pass on this branch" if ok else
              "the tests also pass on the base, so they don't show the bug" if before["exit"] == 0 else
              "the tests still fail on this branch")
    print(json.dumps({"ok": ok, "reason": reason, "base": base_sha, "tests": tests, "before_exit": before["exit"],
                      "after_exit": after["exit"], "report": str(out)}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
