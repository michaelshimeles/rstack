#!/usr/bin/env python3
"""Isolate a task in its own Git worktree, and refuse to commit or push from the wrong place.

  worktree.py start TASK-NAME   create <repo>-worktrees/<task>-<suffix> on a new branch from origin/main
  worktree.py check             exit 1 unless the current checkout is safe to commit and push from

Both print JSON. Run them from inside the target repository.
"""

import argparse
import json
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

PROTECTED = {"main", "master", "trunk", "develop"}


class WorktreeError(RuntimeError):
    pass


def git(*args, cwd=None, check=True):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and result.returncode:
        raise WorktreeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip() if result.returncode == 0 else None


def default_branch(cwd=None):
    ref = git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", cwd=cwd, check=False)
    return ref.rsplit("/", 1)[-1] if ref else "main"


def protected_branches(cwd=None):
    return PROTECTED | {default_branch(cwd)}


def worktrees(cwd=None):
    entries, current = [], {}
    for line in (git("worktree", "list", "--porcelain", cwd=cwd) or "").splitlines() + [""]:
        if not line:
            if current:
                entries.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value or True
    return entries


def slug(name):
    text = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not text:
        raise WorktreeError("task name needs at least one letter or digit")
    return text[:48].rstrip("-")


def ensure_artifacts_ignored(cwd):
    """Keep evidence out of commits without editing tracked files."""
    if git("check-ignore", "-q", ".artifacts/x", cwd=cwd, check=False) is not None:
        return False
    exclude = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text() if exclude.exists() else ""
    exclude.write_text(existing + ("" if existing.endswith("\n") or not existing else "\n") + ".artifacts/\n")
    return True


def open_pull_requests(cwd):
    """Open PRs and their files, for the scope check. Empty with a reason when gh can't answer."""
    if not shutil.which("gh"):
        return None, "gh is not installed; check open pull requests on the hosting platform by hand"
    result = subprocess.run(["gh", "pr", "list", "--state", "open", "--limit", "100", "--json",
                             "number,title,headRefName,files"], cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        return None, f"gh pr list failed: {result.stderr.strip()[:300]}"
    prs = json.loads(result.stdout or "[]")
    return [{"number": pr["number"], "title": pr["title"], "branch": pr["headRefName"],
             "files": [item["path"] for item in pr.get("files") or []]} for pr in prs], None


def dirty_checkouts(cwd):
    found = []
    for tree in worktrees(cwd):
        path = tree.get("worktree")
        status = git("status", "--porcelain", cwd=path, check=False) if path and Path(path).exists() else None
        if status:
            found.append({"path": path, "branch": str(tree.get("branch", "")).removeprefix("refs/heads/"),
                          "changed_files": len(status.splitlines())})
    return found


def assigned_worktree(cwd):
    """The current checkout, if it is a linked worktree on a task branch."""
    top = git("rev-parse", "--show-toplevel", cwd=cwd)
    trees = worktrees(cwd)
    primary = trees[0]["worktree"] if trees else top
    branch = git("branch", "--show-current", cwd=cwd, check=False)
    if Path(top).resolve() != Path(primary).resolve() and branch and branch not in protected_branches(cwd):
        return {"path": top, "branch": branch}
    return None


def start(task, base, prefix, root, cwd=None, new=False, here=False, fetch=True):
    git("rev-parse", "--show-toplevel", cwd=cwd)
    if not new and (current := assigned_worktree(cwd)):
        names = (current["branch"].rsplit("/", 1)[-1], Path(current["path"]).name)
        # The task's own name, or the name start gives it: the slug plus a 5-character suffix.
        if here or any(re.fullmatch(re.escape(slug(task)) + r"(-[0-9a-f]{5})?", name) for name in names):
            return {"status": "already-isolated", **current,
                    "note": "this checkout is already a task worktree; keep using it (pass --new for a separate task)"}
        return {"status": "in-other-worktree", "ok": False, **current,
                "note": f"this checkout is a worktree for another task ({current['branch']}); rerun with "
                        "--here if it was assigned to this task, or --new to start a separate one"}
    if fetch and git("remote", "get-url", base.split("/", 1)[0], cwd=cwd, check=False) is not None:
        git("fetch", "--quiet", base.split("/", 1)[0], cwd=cwd)
    base_sha = git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}", cwd=cwd, check=False)
    if not base_sha:
        raise WorktreeError(f"base {base!r} does not exist; pass --base with the branch the PR will target")
    primary = Path(worktrees(cwd)[0]["worktree"])
    root = Path(root) if root else primary.parent / f"{primary.name}-worktrees"
    if root.resolve().is_relative_to(primary.resolve()) and \
            git("check-ignore", "-q", str(root), cwd=primary, check=False) is None:
        raise WorktreeError(f"{root} is inside the checkout and not ignored; use a directory outside it")
    name = f"{slug(task)}-{secrets.token_hex(3)[:5]}"
    path, branch = root / name, f"{prefix}{name}"
    if path.exists():
        raise WorktreeError(f"{path} already exists; pick another task name")
    root.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", "--quiet", "--no-track", "-b", branch, str(path), base, cwd=cwd)
    if git("branch", "--show-current", cwd=path) != branch:
        raise WorktreeError(f"{path} is not on {branch}")
    prs, pr_note = open_pull_requests(path)
    return {
        "status": "created", "path": str(path), "branch": branch, "base": base, "base_sha": base_sha,
        "artifacts_ignored_now": ensure_artifacts_ignored(path),
        "open_pull_requests": prs, "scope_check_note": pr_note, "dirty_checkouts": dirty_checkouts(path),
        "next": f"cd {path}",
        "cleanup_after_merge": f"git worktree remove {path} && git branch -D {branch}",
    }


def check(cwd=None, base="origin/main"):
    problems, warnings = [], []
    branch = git("branch", "--show-current", cwd=cwd, check=False)
    if not branch:
        problems.append("HEAD is detached; switch to the task branch")
    elif branch in protected_branches(cwd):
        problems.append(f"on protected branch {branch!r}; run `worktree.py start <task>` and work there")
    staged = (git("diff", "--cached", "--name-only", cwd=cwd, check=False) or "").splitlines()
    tracked = (git("ls-files", cwd=cwd, check=False) or "").splitlines()
    scratch = sorted({path for path in staged + tracked if path.startswith(".artifacts/")})
    if scratch:
        problems.append(f"evidence files are staged or tracked: {', '.join(scratch[:5])}; keep .artifacts/ out of commits")
    if git("rev-parse", "--verify", "--quiet", base, cwd=cwd, check=False):
        behind = git("rev-list", "--count", f"HEAD..{base}", cwd=cwd, check=False)
        if behind and behind != "0":
            warnings.append(f"{behind} commit(s) behind {base}; rebase and rerun checks before pushing")
    return {"ok": not problems, "branch": branch, "problems": problems, "warnings": warnings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    begin = commands.add_parser("start", help="create a task worktree and branch, after a scope check")
    begin.add_argument("task", help="short task name, e.g. 'user auth'; a random suffix is added")
    begin.add_argument("--base", default="origin/main", help="start point (default origin/main)")
    begin.add_argument("--prefix", default="agent/", help="branch prefix (default agent/)")
    begin.add_argument("--root", help="worktrees directory (default <repo>-worktrees beside the checkout)")
    begin.add_argument("--new", action="store_true", help="create a worktree even if this checkout is one")
    begin.add_argument("--here", action="store_true", help="keep using this worktree; it was assigned to this task")
    guard = commands.add_parser("check", help="exit 1 if this checkout is unsafe to commit or push from")
    guard.add_argument("--base", default="origin/main")
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            result = start(args.task, args.base, args.prefix, args.root, new=args.new, here=args.here)
        else:
            result = check(base=args.base)
    except WorktreeError as error:
        print(json.dumps({"status": "error", "message": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
