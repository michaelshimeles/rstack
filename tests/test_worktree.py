import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "new-feature/scripts/worktree.py"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key, value in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1",
                       "HOME": str(tmp_path)}.items():
        monkeypatch.setenv(key, value)
    seed = tmp_path / "seed"
    seed.mkdir()
    git("init", "-q", "-b", "main", cwd=seed)
    (seed / "app.txt").write_text("v1\n")
    git("add", "app.txt", cwd=seed)
    git("commit", "-q", "-m", "init", cwd=seed)
    git("clone", "-q", "--bare", str(seed), str(tmp_path / "origin.git"), cwd=tmp_path)
    git("clone", "-q", str(tmp_path / "origin.git"), str(tmp_path / "app"), cwd=tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_gh = bin_dir / "gh"
    fake_gh.write_text("#!/bin/sh\necho '[{\"number\": 7, \"title\": \"Other task\", \"headRefName\": \"agent/x\", "
                       "\"files\": [{\"path\": \"app.txt\"}]}]'\n")
    fake_gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return {"root": tmp_path, "app": tmp_path / "app", "seed": seed}


def run(*args, cwd):
    result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)
    return result.returncode, json.loads(result.stdout or result.stderr)


def test_start_creates_a_worktree_outside_the_checkout(repo):
    code, result = run("start", "Fix Durations!", cwd=repo["app"])
    assert code == 0 and result["status"] == "created"
    path = Path(result["path"])
    assert path.parent == repo["root"] / "app-worktrees"
    assert path.name.startswith("fix-durations-") and result["branch"] == f"agent/{path.name}"
    assert git("branch", "--show-current", cwd=path) == result["branch"]
    assert git("rev-parse", "HEAD", cwd=path) == git("rev-parse", "origin/main", cwd=repo["app"])
    assert result["open_pull_requests"][0]["files"] == ["app.txt"]
    assert git("check-ignore", ".artifacts/out.png", cwd=path) == ".artifacts/out.png"
    assert git("status", "--porcelain", cwd=repo["app"]) == ""


def test_start_uses_the_latest_origin_main(repo):
    (repo["seed"] / "app.txt").write_text("v2\n")
    git("commit", "-qam", "v2", cwd=repo["seed"])
    git("push", "-q", str(repo["root"] / "origin.git"), "main", cwd=repo["seed"])
    code, result = run("start", "task", cwd=repo["app"])
    assert code == 0
    assert (Path(result["path"]) / "app.txt").read_text() == "v2\n"


def test_start_keeps_an_assigned_worktree(repo):
    _, first = run("start", "task", cwd=repo["app"])
    code, again = run("start", "task", cwd=first["path"])
    assert code == 0 and again["status"] == "already-isolated" and again["path"] == first["path"]
    _, separate = run("start", "task", "--new", cwd=first["path"])
    assert separate["status"] == "created" and separate["path"] != first["path"]


def test_start_does_not_reuse_another_tasks_worktree(repo):
    _, first = run("start", "first task", cwd=repo["app"])
    code, other = run("start", "second task", cwd=first["path"])
    assert code == 1 and other["status"] == "in-other-worktree" and "--here" in other["note"]
    code, kept = run("start", "second task", "--here", cwd=first["path"])
    assert code == 0 and kept["status"] == "already-isolated" and kept["path"] == first["path"]


def test_a_task_name_that_is_a_prefix_of_another_does_not_match(repo):
    _, first = run("start", "auth refactor", cwd=repo["app"])
    code, other = run("start", "auth", cwd=first["path"])
    assert code == 1 and other["status"] == "in-other-worktree"


def test_start_refuses_an_unignored_directory_inside_the_checkout(repo):
    code, result = run("start", "task", "--root", str(repo["app"] / "trees"), cwd=repo["app"])
    assert code == 2 and "not ignored" in result["message"]


def test_check_blocks_main_and_tracked_evidence(repo):
    code, result = run("check", cwd=repo["app"])
    assert code == 1 and "protected branch 'main'" in result["problems"][0]
    _, created = run("start", "task", cwd=repo["app"])
    path = Path(created["path"])
    assert run("check", cwd=path)[0] == 0
    (path / ".artifacts").mkdir()
    (path / ".artifacts/shot.png").write_text("png")
    git("add", "-f", ".artifacts/shot.png", cwd=path)
    code, result = run("check", cwd=path)
    assert code == 1 and ".artifacts/shot.png" in result["problems"][0]


def test_check_warns_when_behind_the_base(repo):
    _, created = run("start", "task", cwd=repo["app"])
    (repo["seed"] / "app.txt").write_text("v2\n")
    git("commit", "-qam", "v2", cwd=repo["seed"])
    git("push", "-q", str(repo["root"] / "origin.git"), "main", cwd=repo["seed"])
    git("fetch", "-q", "origin", cwd=created["path"])
    code, result = run("check", cwd=created["path"])
    assert code == 0 and "behind origin/main" in result["warnings"][0]
