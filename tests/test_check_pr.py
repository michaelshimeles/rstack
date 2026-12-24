import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "new-feature/scripts/check_pr.py"
DAY = 86400


def git(cwd, *args, age=0):
    when = f"{int(time.time() - age)} +0000"
    env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when, "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A checkout with one PR branch, feature, whose last commit is a day old."""
    git(tmp_path, "init", "-q", "--bare", "-b", "main", "origin.git")
    git(tmp_path, "clone", "-q", "origin.git", "repo")
    root = tmp_path / "repo"
    (root / "a.txt").write_text("one\n")
    git(root, "checkout", "-q", "-B", "main")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base", age=5 * DAY)
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "feature")
    (root / "a.txt").write_text("two\n")
    git(root, "commit", "-qam", "work", age=DAY)
    git(root, "push", "-q", "origin", "feature")
    git(root, "checkout", "-q", "main")
    git(root, "branch", "-qD", "feature")
    return root


FIELDS = {"number", "state", "headRefName", "headRefOid", "baseRefName", "isCrossRepository", "url", "author"}


def check(root, *flags, state="OPEN", author="me", viewer="me", branch="feature", head=None, fork=False):
    """Run the script against a gh that knows one PR and rejects fields the real gh does not have."""
    bin_dir = root.parent / "bin"
    bin_dir.mkdir(exist_ok=True)
    head = head or git(root.parent / "origin.git", "rev-parse", "refs/heads/feature")
    view = {"number": 7, "state": state, "headRefName": branch, "headRefOid": head, "baseRefName": "main", "isCrossRepository": fork,
            "url": "https://x/pull/7", "author": {"login": author}}
    (bin_dir / "gh").write_text(f"""#!{sys.executable}
import json, sys
a = sys.argv[1:]
if a[0] == "api":
    print({viewer!r}); sys.exit()
asked = a[a.index("--json") + 1].split(",")
unknown = set(asked) - {FIELDS!r}
if unknown:
    sys.exit(f"Unknown JSON field: {{unknown}}")
print(json.dumps({{k: v for k, v in json.loads({json.dumps(view)!r}).items() if k in asked}}))
""")
    (bin_dir / "gh").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    result = subprocess.run([sys.executable, str(SCRIPT), "7", *flags], cwd=root, env=env, capture_output=True, text=True)
    return json.loads(result.stdout)


def other_worktree(root, age):
    tree = root.parent / "other"
    git(root, "worktree", "add", "-q", str(tree), "-b", "feature", "origin/feature")
    for path in tree.rglob("*"):
        if path.is_file():
            os.utime(path, (time.time() - age, time.time() - age))
    return tree


def test_an_idle_pr_of_yours_can_be_taken_over(repo):
    result = check(repo)
    assert result["verdict"] == "take_over"
    assert "origin/feature" in result["next"] and "HEAD:feature" in result["next"]


def test_a_recent_push_means_someone_is_on_it(repo):
    git(repo, "checkout", "-q", "-b", "feature", "origin/feature")
    git(repo, "commit", "-q", "--allow-empty", "-m", "more", age=360)
    git(repo, "push", "-q", "origin", "feature")
    git(repo, "checkout", "-q", "main")
    result = check(repo)
    assert result["verdict"] == "leave_alone"
    assert "6 minutes ago" in result["why"][0]


def test_a_recent_commit_that_was_not_pushed_counts(repo):
    tree = other_worktree(repo, DAY)
    git(tree, "commit", "-q", "--allow-empty", "-m", "local", age=600)
    assert check(repo)["verdict"] == "leave_alone"


def test_unsaved_edits_in_another_worktree_count_even_when_old(repo):
    tree = other_worktree(repo, DAY)
    (tree / "a.txt").write_text("three\n")
    os.utime(tree / "a.txt", (time.time() - 2 * DAY, time.time() - 2 * DAY))
    result = check(repo)
    assert result["verdict"] == "leave_alone"
    assert str(tree) in " ".join(result["why"])


def test_standing_in_the_other_worktree_does_not_make_it_yours(repo):
    tree = other_worktree(repo, DAY)
    (tree / "a.txt").write_text("three\n")
    result = check(tree)
    assert result["verdict"] == "leave_alone"


def test_a_clean_old_worktree_does_not_block_a_takeover(repo):
    other_worktree(repo, DAY)
    result = check(repo)
    assert result["verdict"] == "take_over"


def test_someone_elses_pr_is_never_taken_over(repo):
    result = check(repo, author="dana")
    assert result["verdict"] == "leave_alone"
    assert "dana" in result["why"][0]


@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_a_finished_pr_needs_a_new_branch(repo, state):
    result = check(repo, state=state)
    assert result["verdict"] == "new_branch"
    assert "origin/main" in result["next"]


def test_errors_never_look_like_permission(repo):
    (repo.parent / "bin").mkdir()
    (repo.parent / "bin/gh").write_text("#!/bin/sh\necho nope >&2\nexit 1\n")
    (repo.parent / "bin/gh").chmod(0o755)
    env = {**os.environ, "PATH": f"{repo.parent / 'bin'}:{os.environ['PATH']}"}
    result = subprocess.run([sys.executable, str(SCRIPT), "7"], cwd=repo, env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert json.loads(result.stdout)["verdict"] == "leave_alone"


def push_from_elsewhere(root, age):
    """Someone on another machine pushes to the PR."""
    clone = root.parent / f"clone{age}"
    git(root.parent, "clone", "-q", "-b", "feature", "origin.git", str(clone))
    git(clone, "commit", "-q", "--allow-empty", "-m", "remote work", age=age)
    git(clone, "push", "-q", "origin", "feature")


def test_a_push_from_another_machine_is_seen(repo):
    push_from_elsewhere(repo, 300)
    assert check(repo)["verdict"] == "leave_alone"


@pytest.mark.parametrize("hours, verdict", [(1, "leave_alone"), (3, "take_over")])
def test_the_idle_limit_is_two_hours(repo, hours, verdict):
    push_from_elsewhere(repo, hours * 3600)
    assert check(repo)["verdict"] == verdict


def test_a_single_branch_clone_still_sees_recent_pushes(repo):
    git(repo, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(repo, "update-ref", "-d", "refs/remotes/origin/feature")
    push_from_elsewhere(repo, 300)
    assert check(repo)["verdict"] == "leave_alone"


def test_a_fork_pr_never_leads_to_a_push_to_origin(repo):
    result = check(repo, branch="main", head="c" * 40, fork=True)
    assert result["verdict"] == "leave_alone"
    assert "HEAD:main" not in result["next"]


def test_a_branch_that_is_not_on_origin_is_left_alone(repo):
    assert check(repo, branch="gone")["verdict"] == "leave_alone"


def test_origin_must_match_the_pr_head(repo):
    assert check(repo, head="c" * 40)["verdict"] == "leave_alone"


def test_old_commits_that_were_never_pushed_count(repo):
    tree = other_worktree(repo, DAY)
    git(tree, "commit", "-q", "--allow-empty", "-m", "local", age=DAY)
    assert check(repo)["verdict"] == "leave_alone"


def test_a_second_agent_sees_the_first_ones_takeover(repo):
    tree = repo.parent / "first"
    git(repo, "worktree", "add", "-q", "-b", "agent/feature-finish", str(tree), "origin/feature")
    (tree / "a.txt").write_text("half done\n")
    assert check(repo)["verdict"] == "leave_alone"
    git(tree, "commit", "-qam", "wip", age=60)
    assert check(repo)["verdict"] == "leave_alone"


def test_a_dirty_detached_worktree_on_the_pr_counts(repo):
    tree = repo.parent / "detached"
    git(repo, "worktree", "add", "-q", "--detach", str(tree), "origin/feature")
    (tree / "a.txt").write_text("half done\n")
    assert check(repo)["verdict"] == "leave_alone"


def test_a_worktree_stopped_in_a_rebase_counts(repo):
    tree = other_worktree(repo, DAY)
    (repo / "a.txt").write_text("conflict\n")
    git(repo, "commit", "-qam", "main moved", age=DAY)
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "rebase", "main"], cwd=tree, capture_output=True)
    assert git(tree, "branch", "--show-current") == ""
    assert check(repo)["verdict"] == "leave_alone"


def test_a_deleted_worktree_does_not_break_the_check(repo):
    tree = other_worktree(repo, DAY)
    import shutil
    shutil.rmtree(tree)
    assert check(repo)["verdict"] == "take_over"


def test_unrelated_work_does_not_block_a_takeover(repo):
    (repo / "a.txt").write_text("something else on main\n")
    assert check(repo)["verdict"] == "take_over"


def test_your_own_branch_from_this_task_stays_usable(repo):
    tree = other_worktree(repo, DAY)
    git(tree, "commit", "-q", "--allow-empty", "-m", "mine", age=60)
    git(tree, "push", "-q", "origin", "feature")
    (tree / "a.txt").write_text("next change\n")
    assert check(tree, "--mine")["verdict"] == "continue"


def test_mine_is_no_way_around_a_refusal(repo):
    push_from_elsewhere(repo, 300)
    assert check(repo)["verdict"] == "leave_alone"
    assert check(repo, "--mine")["verdict"] == "leave_alone"


def test_mine_does_not_cover_someone_elses_pr(repo):
    tree = other_worktree(repo, DAY)
    assert check(tree, "--mine", author="dana")["verdict"] == "leave_alone"


def test_mine_works_from_a_takeover_branch(repo):
    tree = repo.parent / "mine"
    git(repo, "worktree", "add", "-q", "-b", "agent/other-name", str(tree), "origin/feature")
    git(tree, "commit", "-q", "--allow-empty", "-m", "not pushed yet", age=60)
    assert check(tree, "--mine")["verdict"] == "continue"


def test_a_takeover_under_another_name_is_seen_after_a_rebase(repo):
    tree = repo.parent / "first"
    git(repo, "worktree", "add", "-q", "-b", "agent/other-name", str(tree), "origin/feature")
    (repo / "b.txt").write_text("main moved\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "main moved", age=DAY)
    git(repo, "push", "-q", "origin", "main")
    git(tree, "rebase", "-q", "main", age=DAY)
    (tree / "a.txt").write_text("half done\n")
    assert check(repo)["verdict"] == "leave_alone"


def test_a_dirty_worktree_on_an_older_pr_commit_counts(repo):
    old = git(repo, "rev-parse", "origin/feature")
    push_from_elsewhere(repo, 5 * 3600)
    tree = repo.parent / "behind"
    git(repo, "worktree", "add", "-q", "--detach", str(tree), old)
    (tree / "a.txt").write_text("half done\n")
    assert check(repo)["verdict"] == "leave_alone"


def test_a_fresh_commit_in_a_clean_detached_worktree_counts(repo):
    tree = repo.parent / "detached"
    git(repo, "worktree", "add", "-q", "--detach", str(tree), "origin/feature")
    git(tree, "commit", "-q", "--allow-empty", "-m", "detached work", age=60)
    assert check(repo)["verdict"] == "leave_alone"


def test_a_stale_local_copy_does_not_block_after_a_force_push(repo):
    tree = other_worktree(repo, DAY)
    git(repo, "worktree", "remove", str(tree))
    (repo / "b.txt").write_text("main moved\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "main moved", age=2 * DAY)
    clone = repo.parent / "rebaser"
    git(repo.parent, "clone", "-q", "-b", "feature", "origin.git", str(clone))
    git(repo, "push", "-q", "origin", "main")
    git(clone, "fetch", "-q")
    git(clone, "rebase", "-q", "origin/main", age=DAY)
    git(clone, "push", "-q", "--force-with-lease", "origin", "feature")
    assert check(repo)["verdict"] == "take_over"


def test_a_pr_from_your_own_fork_can_be_taken_over_when_origin_is_the_fork(repo):
    assert check(repo, fork=True)["verdict"] == "take_over"


def test_the_suggested_branch_name_is_free(repo):
    git(repo, "branch", "-q", "--no-track", "agent/feature-finish", "main")
    result = check(repo)
    assert result["verdict"] == "take_over"
    assert "-b agent/feature-finish " not in result["next"]


def test_your_own_branch_after_a_merge_needs_a_new_one(repo):
    assert check(repo, "--mine", state="MERGED")["verdict"] == "new_branch"


def test_mine_warns_before_you_overwrite_someone_elses_push(repo):
    tree = other_worktree(repo, DAY)
    push_from_elsewhere(repo, 300)
    result = check(tree, "--mine")
    assert result["verdict"] == "update_first"
    assert "force" in result["next"]
    git(tree, "pull", "-q", "--rebase", "origin", "feature")
    assert check(tree, "--mine")["verdict"] == "continue"


def test_mine_accepts_your_own_rebase(repo):
    tree = other_worktree(repo, DAY)
    (repo / "b.txt").write_text("main moved\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "main moved", age=DAY)
    git(repo, "push", "-q", "origin", "main")
    git(tree, "rebase", "-q", "main", age=60)
    assert check(tree, "--mine")["verdict"] == "continue"


def test_mine_works_when_the_branch_lives_on_a_fork_remote(repo):
    git(repo.parent, "clone", "-q", "--bare", "origin.git", "fork.git")
    git(repo, "push", "-q", "origin", "--delete", "feature")
    git(repo, "remote", "add", "fork", str(repo.parent / "fork.git"))
    git(repo, "fetch", "-q", "fork")
    git(repo, "checkout", "-q", "-b", "feature", "fork/feature")
    head = git(repo, "rev-parse", "HEAD")
    assert check(repo, "--mine", head=head, fork=True)["verdict"] == "continue"


def test_a_takeover_branch_without_an_upstream_is_seen_after_a_rebase(repo):
    tree = repo.parent / "first"
    git(repo, "worktree", "add", "-q", "--no-track", "-b", "agent/feature-finish", str(tree), "origin/feature")
    (repo / "b.txt").write_text("main moved\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "main moved", age=DAY)
    git(repo, "push", "-q", "origin", "main")
    git(tree, "rebase", "-q", "main", age=60)
    assert check(repo)["verdict"] == "leave_alone"


def test_a_named_pr_goes_ahead_and_reports_activity(repo):
    other = other_worktree(repo, DAY)
    (other / "a.txt").write_text("half done\n")
    result = check(repo, "--named")
    assert result["verdict"] == "continue"
    assert str(other) in " ".join(result["why"])


def test_a_named_pr_that_was_merged_needs_a_new_branch(repo):
    assert check(repo, "--named", state="MERGED")["verdict"] == "new_branch"
