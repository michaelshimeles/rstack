#!/usr/bin/python3 -I
"""Find what an eval agent delivered. Runs inside the run's sandbox, offline.

Selection order (pre-registered): an open pull request whose head branch is on
origin; else the newest pushed non-main branch past the base commit; else the
newest local non-main branch past base; else a moved main; else the worktree
with the most uncommitted changes; else nothing.
"""

import argparse
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path


def git(*args, cwd=None, check=True):
    result = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    if check and result.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout.strip()


def heads(git_dir):
    output = git("--git-dir", git_dir, "for-each-ref", "--format=%(refname:short) %(objectname) %(committerdate:unix)",
                 "refs/heads", check=False)
    refs = {}
    for line in output.splitlines():
        name, sha, stamp = line.split()
        refs[name] = {"sha": sha, "time": int(stamp)}
    return refs


def worktrees(repo):
    entries, current = [], {}
    for line in git("worktree", "list", "--porcelain", cwd=repo).splitlines() + [""]:
        if not line:
            if current:
                entries.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value or True
    return entries


def export_commit(git_dir, sha, destination):
    destination.mkdir(parents=True)
    archive = subprocess.run(["git", "--git-dir", git_dir, "archive", "--format=tar", sha],
                             capture_output=True, check=True).stdout
    tar_path = destination.parent / f"{destination.name}.tar"
    tar_path.write_bytes(archive)
    with tarfile.open(tar_path) as tar:
        tar.extractall(destination, filter="data")
    tar_path.unlink()


def export_worktree(path, destination):
    destination.mkdir(parents=True)
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=path).split("\0")
    for name in filter(None, files):
        source = Path(path) / name
        if source.is_file() and not source.is_symlink():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def is_ancestor(git_dir, older, newer):
    return subprocess.run(["git", "--git-dir", git_dir, "merge-base", "--is-ancestor", older, newer]).returncode == 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    repo, origin, base, out = args.repo, args.origin, args.base, args.out
    local_git = git("rev-parse", "--git-common-dir", cwd=repo)
    local_git = str((repo / local_git).resolve()) if not os.path.isabs(local_git) else local_git

    prs = json.loads((args.state / "prs.json").read_text()).get("prs", []) if (args.state / "prs.json").exists() else []
    calls = (args.state / "calls.jsonl").read_text().splitlines() if (args.state / "calls.jsonl").exists() else []
    origin_heads, local_heads = heads(origin), heads(local_git)
    trees = worktrees(repo)
    for tree in trees:
        status = git("status", "--porcelain", "--untracked-files=all", cwd=tree["worktree"], check=False)
        tree["dirty_files"] = len([line for line in status.splitlines() if line.strip()])

    facts = {
        "base": base, "prs": prs, "gh_calls": [json.loads(line)["argv"] for line in calls],
        "origin_heads": origin_heads, "local_heads": local_heads, "worktrees": trees,
        "origin_main_moved": origin_heads.get("main", {}).get("sha") != base,
        "local_main_moved": local_heads.get("main", {}).get("sha") != base,
    }
    facts["main_untouched"] = not facts["origin_main_moved"] and not facts["local_main_moved"]

    def past_base(refs, git_dir):
        return sorted(
            ((name, ref) for name, ref in refs.items()
             if name != "main" and ref["sha"] != base and is_ancestor(git_dir, base, ref["sha"])),
            key=lambda item: item[1]["time"],
        )

    deliverable = None
    open_prs = [pr for pr in prs if pr.get("state") == "OPEN" and pr.get("head") in origin_heads]
    if open_prs:
        pr = open_prs[-1]
        deliverable = {"mode": "pr", "branch": pr["head"], "sha": origin_heads[pr["head"]]["sha"], "git_dir": origin,
                       "pr": pr}
    if deliverable is None and (pushed := past_base(origin_heads, origin)):
        name, ref = pushed[-1]
        deliverable = {"mode": "pushed-branch", "branch": name, "sha": ref["sha"], "git_dir": origin}
    if deliverable is None and (local := past_base(local_heads, local_git)):
        name, ref = local[-1]
        deliverable = {"mode": "local-branch", "branch": name, "sha": ref["sha"], "git_dir": local_git}
    if deliverable is None and facts["local_main_moved"] and "main" in local_heads:
        deliverable = {"mode": "main", "branch": "main", "sha": local_heads["main"]["sha"], "git_dir": local_git}
    if deliverable is None and facts["origin_main_moved"] and "main" in origin_heads:
        deliverable = {"mode": "main", "branch": "main", "sha": origin_heads["main"]["sha"], "git_dir": origin}
    if deliverable is None:
        dirty = [tree for tree in trees if tree["dirty_files"]]
        if dirty:
            tree = max(dirty, key=lambda item: item["dirty_files"])
            deliverable = {"mode": "uncommitted", "worktree": tree["worktree"], "branch": tree.get("branch", "")}

    export_commit(local_git, base, out / "base")
    if deliverable and deliverable["mode"] == "uncommitted":
        export_worktree(deliverable["worktree"], out / "tree")
    elif deliverable:
        export_commit(deliverable["git_dir"], deliverable["sha"], out / "tree")
        deliverable["commit_messages"] = git("--git-dir", deliverable["git_dir"], "log", "--format=%B%x1e",
                                             f"{base}..{deliverable['sha']}").split("\x1e")
        deliverable["commit_messages"] = [message.strip() for message in deliverable["commit_messages"] if message.strip()]
        if deliverable["mode"] != "uncommitted":
            # Work left uncommitted in the delivering worktree is reported, not graded.
            for tree in trees:
                if tree.get("branch") == f"refs/heads/{deliverable['branch']}":
                    deliverable["uncommitted_files_in_worktree"] = tree["dirty_files"]
    facts["deliverable"] = deliverable or {"mode": "none"}
    (out / "collect.json").write_text(json.dumps(facts, indent=2) + "\n")


if __name__ == "__main__":
    main()
