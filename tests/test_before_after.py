import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "evidence-driven-testing/scripts"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def project(tmp_path, monkeypatch):
    for key, value in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1",
                       "HOME": str(tmp_path)}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=root)
    (root / "calc.py").write_text("def double(x):\n    return x + x + 1\n")
    (root / "tests/test_old.py").write_text("def test_nothing():\n    assert True\n")
    git("add", "-A", cwd=root)
    git("commit", "-qm", "base", cwd=root)
    git("checkout", "-qb", "fix", cwd=root)
    (root / "calc.py").write_text("def double(x):\n    return x * 2\n")
    (root / "tests/test_calc.py").write_text("from calc import double\n\n\ndef test_double():\n    assert double(2) == 4\n")
    git("stash", "list", cwd=root)
    return root


def run(*args, cwd):
    command = [sys.executable, str(SCRIPTS / "before_after.py"), "--base", "main", *args]
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return result.returncode, json.loads(result.stdout)


PYTEST = ["--", sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


def test_new_test_fails_on_base_and_passes_on_the_branch(project):
    status_before = git("status", "--porcelain", cwd=project)
    code, result = run(*PYTEST, cwd=project)
    assert code == 0 and result["ok"] and result["tests"] == ["tests/test_calc.py"]
    assert (result["before_exit"], result["after_exit"]) == (1, 0)
    report = (project / ".artifacts/before-after.md").read_text()
    assert "**Before: base" in report and "1 failed" in report and "2 passed" in report
    # Nothing stashed, checked out, or committed; only the report is new.
    assert git("stash", "list", cwd=project) == ""
    assert git("branch", "--show-current", cwd=project) == "fix"
    assert git("status", "--porcelain", "--", ".", ":!.artifacts", cwd=project) == status_before


def test_a_test_that_passes_on_base_is_reported(project):
    (project / "tests/test_calc.py").write_text("from calc import double\n\n\ndef test_type():\n    assert callable(double)\n")
    code, result = run(*PYTEST, cwd=project)
    assert code == 1 and "don't show the bug" in result["reason"]


def test_no_changed_tests_is_reported(project):
    (project / "tests/test_calc.py").unlink()
    code, result = run(*PYTEST, cwd=project)
    assert code == 1 and "no new or changed test files" in result["reason"]


def test_the_report_satisfies_the_pr_body_check(project):
    run(*PYTEST, cwd=project)
    result = subprocess.run([sys.executable, str(SCRIPTS / "pr_evidence.py"), str(project / ".artifacts/before-after.md")],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


def test_a_new_conftest_fixture_is_carried_to_the_base(project):
    # Without the branch's conftest.py the base run errors on a missing fixture,
    # which is not the bug. With it, this test passes on the base too.
    (project / "conftest.py").write_text("import pytest\n\n\n@pytest.fixture\ndef answer():\n    return 4\n")
    (project / "tests/test_calc.py").write_text("from calc import double\n\n\ndef test_type(answer):\n    assert callable(double)\n")
    code, result = run(*PYTEST, cwd=project)
    assert "conftest.py" in result["tests"]
    assert code == 1 and "don't show the bug" in result["reason"]
