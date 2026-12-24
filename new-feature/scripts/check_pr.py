#!/usr/bin/env python3
"""Decide whether you may work on an existing PR's branch.

    python3 check_pr.py <number or branch>          an open PR that seems to cover the request
    python3 check_pr.py --named <number or branch>  the user told you to work on this PR
    python3 check_pr.py --mine <number or branch>   a PR you opened or took over in this task;
                                                    run it from the worktree you did that in

Prints JSON with a verdict and the next step:
  take_over    your user's own open PR, and nobody is working on it
  continue     (--mine, --named) the PR is still open, keep using its branch
  update_first (--mine) the PR has commits you do not have; bring them in first
  leave_alone  someone is working on it, or the script cannot rule that out
  new_branch   it is merged or closed, so commits there never reach main
It changes nothing except running `git fetch`. It cannot see work in another
clone or on another machine until that work is pushed.
"""

import argparse
import json
import os
import subprocess
import sys
import time

IDLE_HOURS = 2


def attempt(*command, cwd=None):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=60)


def run(*command, cwd=None):
    result = attempt(*command, cwd=cwd)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command[:3])}: {result.stderr.strip()[:200] or 'failed'}")
    return result.stdout.strip()


def ago(seconds):
    minutes = max(0, int(seconds // 60))
    return f"{minutes} minutes ago" if minutes < 120 else f"{minutes // 60} hours ago"


def exists(ref):
    return not attempt("git", "rev-parse", "--verify", "--quiet", ref).returncode


def branches_for(branch):
    """The PR's local branch, plus any branch that tracks it. `git worktree add -b x <dir> origin/<branch>` sets that up."""
    listing = run("git", "for-each-ref", "--format=%(refname:short) %(upstream:short)", "refs/heads")
    pairs = [line.partition(" ")[::2] for line in listing.splitlines()]
    return {
        name for name, upstream in pairs
        if name == branch or upstream.partition("/")[2] == branch or name.startswith(f"agent/{branch}-finish")
    }


def free_name(branch):
    name, number = f"agent/{branch}-finish", 2
    while exists(f"refs/heads/{name}"):
        name, number = f"agent/{branch}-finish-{number}", number + 1
    return name


def own_commits(commit, base):
    """Commits that are not on the base branch yet."""
    skip = [f"^refs/remotes/origin/{base}"] if exists(f"refs/remotes/origin/{base}") else []
    return set(run("git", "rev-list", "--max-count=1000", commit, *skip).split())


def worktrees():
    """(path, commit, branch) for each checkout that still exists. A rebase detaches HEAD, so read the branch it will return to."""
    for block in run("git", "worktree", "list", "--porcelain").split("\n\n"):
        entry = dict(line.partition(" ")[::2] for line in block.splitlines())
        path = entry.get("worktree")
        if not path or "bare" in entry or not os.path.isdir(path):
            continue
        ref = entry.get("branch", "")
        for name in ("rebase-merge/head-name", "rebase-apply/head-name"):
            saved = os.path.join(path, run("git", "rev-parse", "--git-path", name, cwd=path))
            if not ref and os.path.exists(saved):
                with open(saved) as stream:
                    ref = stream.read().strip()
        yield path, entry.get("HEAD", ""), ref.removeprefix("refs/heads/")


def signs_of_work(branch, base, head, idle_seconds, now):
    """Reasons to believe someone is on this PR. A missing process proves nothing: agents and people pause between commands."""
    why, commits = [], {"the PR": head}
    names, pr_commits = branches_for(branch), own_commits(head, base)
    for name in sorted(names):
        commits[f"local branch {name}"] = f"refs/heads/{name}"
        # Compare patches, not ids, so an old copy from before a force-push does not count as new work.
        ahead = run("git", "rev-list", "--count", "--cherry-pick", "--right-only", "--no-merges", f"{head}...refs/heads/{name}", f"^refs/remotes/origin/{base}") \
            if exists(f"refs/remotes/origin/{base}") else run("git", "rev-list", "--count", f"{head}..refs/heads/{name}")
        if int(ahead):
            why.append(f"local branch {name} has commits that are not in the PR")
    for path, commit, name in worktrees():
        if name in names or own_commits(commit, base) & pr_commits:
            commits[path] = commit
            if run("git", "status", "--porcelain", "--untracked-files=normal", cwd=path):
                why.append(f"{path} has uncommitted changes")
    for place, commit in commits.items():
        age = now - int(run("git", "log", "-1", "--format=%ct", commit))
        if age < idle_seconds:
            why.append(f"the last commit on {place} was {ago(age)}")
    return why


def made_here(branch, head):
    """Is the current worktree the one this PR was worked on in?"""
    here = run("git", "branch", "--show-current")
    return here in branches_for(branch) or not attempt("git", "merge-base", "--is-ancestor", head, "HEAD").returncode


def missing_here(base, head):
    """How many of the PR's commits the current branch lacks. Compares patches, so your own rebase does not count."""
    if not exists(f"{head}^{{commit}}"):
        return 1
    skip = [f"^refs/remotes/origin/{base}"] if exists(f"refs/remotes/origin/{base}") else []
    return int(run("git", "rev-list", "--count", "--cherry-pick", "--left-only", "--no-merges", f"{head}...HEAD", *skip))


def leave(*why):
    return "leave_alone", list(why), (
        "Do not edit, commit, push or trigger a review on it, and do not open a second PR. Tell the user the PR exists and what you found.")


def decide(pr, viewer, mode, idle_seconds, now):
    branch, base, head = pr["headRefName"], pr["baseRefName"], pr["headRefOid"]
    if pr["state"] != "OPEN":
        return "new_branch", [f"PR #{pr['number']} is {pr['state'].lower()}"], (
            "Start a new branch from origin/main. Commits pushed to this branch will not reach main.")
    # Fetch by name: a single-branch clone does not update other branches on a plain fetch.
    for name in (base, branch):
        fetched = attempt("git", "fetch", "--quiet", "origin", f"+refs/heads/{name}:refs/remotes/origin/{name}")
    if mode == "named":
        active = signs_of_work(branch, base, head, idle_seconds, now) if exists(f"{head}^{{commit}}") else []
        return "continue", ["the user picked this PR", *active], (
            "Work on this PR from your own worktree. Do not touch uncommitted changes in other worktrees; mention them if there are any.")
    if pr["author"]["login"] != viewer:
        return leave(f"PR #{pr['number']} belongs to {pr['author']['login']}")
    if mode == "mine":
        if not made_here(branch, head):
            return leave("this worktree has nothing to do with that PR, so it is not the one you worked in")
        if missing_here(base, head):
            return "update_first", ["the PR has commits that are not in this worktree"], (
                f"Someone else may have pushed. Look at them first, then run: git pull --rebase origin {branch}. Do not force-push over them.")
        return "continue", [f"PR #{pr['number']} is still open"], "Keep committing to this branch and push to the same PR."
    # This also stops a PR from someone's fork, whose branch may share a name with one on origin.
    if fetched.returncode or run("git", "rev-parse", f"refs/remotes/origin/{branch}") != head:
        return leave("origin does not have the commit the PR shows: it is in a fork, or someone is pushing right now")
    why = signs_of_work(branch, base, head, idle_seconds, now)
    if why:
        return leave(*why)
    return "take_over", [f"no commit in the last {idle_seconds // 3600} hours, nothing unpushed and no uncommitted changes in this clone"], (
        f"Finish this PR. Work in your own worktree: git worktree add -b {free_name(branch)} <dir> origin/{branch}. "
        f"Push with: git push origin HEAD:{branch}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pr", help="PR number or branch name")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--mine", dest="mode", action="store_const", const="mine", help="you opened or took over this PR in this task")
    how.add_argument("--named", dest="mode", action="store_const", const="named", help="the user told you to work on this PR")
    parser.add_argument("--idle-hours", type=int, default=IDLE_HOURS)
    args = parser.parse_args()
    try:
        pr = json.loads(run("gh", "pr", "view", args.pr, "--json", "number,state,headRefName,headRefOid,baseRefName,url,author"))
        verdict, why, step = decide(pr, run("gh", "api", "user", "--jq", ".login"), args.mode, args.idle_hours * 3600, time.time())
        print(json.dumps({"verdict": verdict, "pr": pr["url"], "branch": pr["headRefName"], "why": why, "next": step}, indent=2))
        return 0
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"verdict": "leave_alone", "why": [f"could not check the PR: {error}"], "next": "Fix the check or ask the user. Do not touch the branch until it passes."}, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
