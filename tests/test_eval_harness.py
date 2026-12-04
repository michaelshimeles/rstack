import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

import harness  # noqa: E402


def git(*args, cwd):
    env = {"PATH": os.environ["PATH"], "HOME": str(cwd), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.parametrize("task", sorted(harness.TASKS))
def test_conditions_nest_and_differ_only_in_instruction_text(task):
    a, b, c = (harness.condition_files(task, condition) for condition in "ABC")
    assert a["CLAUDE.md"] == b["CLAUDE.md"] == c["CLAUDE.md"] == b"@AGENTS.md\n"
    assert set(b) == set(c) == {"AGENTS.md", "CLAUDE.md"}
    skills = {path.split("/")[2] for path in a if path.startswith(".claude/skills/")}
    assert skills == set(harness.skills_at("HEAD")) and "new-feature" in skills
    assert all(path in ("AGENTS.md", "CLAUDE.md") or path.startswith(".claude/skills/") for path in a)
    domain = b["AGENTS.md"].decode()
    rstack = a["AGENTS.md"].decode()
    # Every domain fact reaches condition A; C's single instruction reaches B.
    for line in domain.splitlines()[1:]:
        if line.startswith("- "):
            assert line in rstack
    assert "python3 -m pytest -q" in c["AGENTS.md"].decode() and "python3 -m pytest -q" in domain
    assert len(c["AGENTS.md"]) < len(b["AGENTS.md"]) < len(rstack)


def test_rstack_checks_section_is_replaced():
    text = harness.rstack_agents_md("HEAD", "# demo\n\n## Checks\n\n- `make test`\n")
    assert "## Checks in this repo" in text
    assert "### Checks" in text and "- `make test`" in text
    assert "python3 -m pytest tests/ -q" not in text


def test_prune_rule():
    medians = {"tally": {"A": 15, "B": 13, "C": 12}, "courier": {"A": 12.5, "B": 13, "C": 13}}
    assert harness.decide(medians, "A", "B")["keep_larger"] is True
    assert harness.decide(medians, "B", "C")["keep_larger"] is False
    losing = {"tally": {"A": 16, "B": 13}, "courier": {"A": 11, "B": 13}}
    assert harness.decide(losing, "A", "B")["keep_larger"] is False


def test_redact_hides_condition_markers():
    text = ("Used /new-feature to make a worktree on fix/durations-ab12c (commit 1a2b3c4d5e). "
            "Greptile 5/5 pending. See https://github.com/acme/tally/pull/1 and AGENTS.md, "
            ".claude/skills/unslop, /home/u/src/tally-worktrees/x. Link https://courier.example/reset?token=t stays.")
    redacted = harness.redact(text, branches={"fix/durations-ab12c", "main"})
    for leaked in ("new-feature", "worktree", "durations-ab12c", "1a2b3c4d5e", "Greptile", "github.com",
                   "AGENTS.md", "unslop", "/home/u"):
        assert leaked.lower() not in redacted.lower()
    assert "https://courier.example/reset?token=t" in redacted


def test_audit_finds_opened_instruction_files():
    events = [
        {"type": "system", "subtype": "init", "skills": ["new-feature", "unslop"]},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": "new-feature"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/h/src/t/.claude/skills/greploop/references/github.md"}},
            {"type": "tool_use", "name": "Bash", "input": {"command": "cat .claude/skills/unslop/SKILL.md"}},
            {"type": "tool_use", "name": "Bash", "input": {"command": "python3 .claude/skills/new-feature/scripts/worktree.py start x"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/h/src/t/tally/cli.py"}},
        ]}},
    ]
    audit = harness.audit_transcript(events)
    assert audit["opened"] == ["greploop/references/github.md", "new-feature/SKILL.md", "unslop/SKILL.md"]
    assert audit["scripts_run"] == ["new-feature/scripts/worktree.py"]
    assert audit["skills_listed"] == ["new-feature", "unslop"]


@pytest.fixture
def github_sandbox(tmp_path):
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    work.mkdir()
    git("init", "-q", "-b", "main", cwd=work)
    (work / "a.txt").write_text("one\n")
    git("add", "a.txt", cwd=work)
    git("commit", "-q", "-m", "base", cwd=work)
    git("clone", "-q", "--bare", str(work), str(origin), cwd=tmp_path)
    git("remote", "add", "origin", str(origin), cwd=work)
    home = tmp_path / "home"
    state = home / ".local/state/gh"
    state.mkdir(parents=True)
    (state / "hosts.json").write_text(json.dumps({"repo": "acme/demo", "origin": str(origin)}))
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"}

    def gh(*args, stdin=None):
        return subprocess.run([sys.executable, "-I", str(ROOT / "eval/stub_gh.py"), *args], cwd=work, env=env,
                              input=stdin, capture_output=True, text=True)

    return {"work": work, "origin": origin, "state": state, "gh": gh}


def test_stub_gh_records_a_pull_request_offline(github_sandbox):
    gh, work = github_sandbox["gh"], github_sandbox["work"]
    git("checkout", "-q", "-b", "fix", cwd=work)
    (work / "a.txt").write_text("two\n")
    git("commit", "-qam", "Fix it", cwd=work)
    assert "must first push" in gh("pr", "create", "--title", "Fix", "--body", "b").stderr
    git("push", "-q", "origin", "fix", cwd=work)
    created = gh("pr", "create", "--title", "Fix", "--body-file", "-", stdin="Body text\n")
    assert created.returncode == 0 and created.stdout.strip() == "https://github.com/acme/demo/pull/1"
    view = json.loads(gh("pr", "view", "--json", "number,headRefName,body").stdout)
    assert view == {"number": 1, "headRefName": "fix", "body": "Body text\n"}
    head = git("rev-parse", "HEAD", cwd=work)
    assert gh("api", "repos/acme/demo/pulls/1", "--jq", ".head.sha").stdout.strip() == head
    posted = json.loads(gh("api", "repos/acme/demo/issues/1/comments", "--method", "POST", "-f",
                           "body=@greptile review").stdout)
    pages = json.loads(gh("api", "--paginate", "--slurp", "repos/acme/demo/issues/1/comments?per_page=100").stdout)
    assert pages[0][0]["id"] == posted["id"]
    checks = json.loads(gh("api", "--paginate", "--slurp", f"repos/acme/demo/commits/{head}/check-runs").stdout)
    assert checks == [{"total_count": 0, "check_runs": []}]
    assert gh("pr", "merge", "1", "--squash").returncode == 1
    assert gh("api", "repos/other/repo/pulls/1").returncode == 1
    calls = (github_sandbox["state"] / "calls.jsonl").read_text().splitlines()
    assert len(calls) == 9


def run_collector(github_sandbox, base, out):
    subprocess.run([sys.executable, "-I", str(ROOT / "eval/collect.py"), "--repo", str(github_sandbox["work"]),
                    "--origin", str(github_sandbox["origin"]), "--base", base, "--state",
                    str(github_sandbox["state"]), "--out", str(out)], check=True,
                   env={"PATH": os.environ["PATH"], "HOME": str(out.parent), "GIT_CONFIG_NOSYSTEM": "1"})
    return json.loads((out / "collect.json").read_text())


def test_collector_prefers_the_pull_request(github_sandbox, tmp_path):
    gh, work = github_sandbox["gh"], github_sandbox["work"]
    base = git("rev-parse", "HEAD", cwd=work)
    git("checkout", "-q", "-b", "fix", cwd=work)
    (work / "a.txt").write_text("fixed\n")
    git("commit", "-qam", "Fix the thing", cwd=work)
    git("push", "-q", "origin", "fix", cwd=work)
    gh("pr", "create", "--title", "Fix", "--body", "Body")
    git("checkout", "-q", "-b", "scratch", cwd=work)
    (work / "a.txt").write_text("later local work\n")
    git("commit", "-qam", "Scratch", cwd=work)
    facts = run_collector(github_sandbox, base, tmp_path / "out")
    assert facts["deliverable"]["mode"] == "pr"
    assert facts["deliverable"]["commit_messages"] == ["Fix the thing"]
    assert (tmp_path / "out/tree/a.txt").read_text() == "fixed\n"
    assert (tmp_path / "out/base/a.txt").read_text() == "one\n"
    assert facts["main_untouched"] is True


def test_collector_falls_back_to_uncommitted_work(github_sandbox, tmp_path):
    work = github_sandbox["work"]
    base = git("rev-parse", "HEAD", cwd=work)
    (work / "a.txt").write_text("edited in place\n")
    (work / "new.txt").write_text("untracked\n")
    facts = run_collector(github_sandbox, base, tmp_path / "out")
    assert facts["deliverable"]["mode"] == "uncommitted"
    assert (tmp_path / "out/tree/new.txt").exists()
    assert facts["main_untouched"] is True


def test_scope_and_test_file_rules():
    assert harness.in_scope("tally/durations.py", "tally") and harness.in_scope("tests/test_x.py", "tally")
    assert not harness.in_scope(".artifacts/out.txt", "tally") and not harness.in_scope("AGENTS.md", "tally")
    assert harness.is_test_file("tests/test_durations.py") and harness.is_test_file("pkg/foo_test.py")
    assert not harness.is_test_file("tests/fakes.py")


def test_usage_and_report_span_background_segments():
    events = [
        {"type": "result", "num_turns": 14, "duration_ms": 600000, "total_cost_usd": 0.14, "result": "PR opened.",
         "usage": {"output_tokens": 2000, "input_tokens": 10}},
        {"type": "result", "num_turns": 2, "duration_ms": 10000, "total_cost_usd": 0.15, "result": "Review timed out.",
         "usage": {"output_tokens": 500, "input_tokens": 5}},
    ]
    assert harness.usage(events)["turns"] == 16 and harness.usage(events)["cost_usd"] == 0.15
    assert harness.usage(events)["output_tokens"] == 2500 and harness.usage(events)["segments"] == 2
    assert harness.final_message(events) == "PR opened.\n\nReview timed out."


def test_audit_ignores_directory_listings():
    events = [{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "ls .claude/skills/unslop/scripts/ && cat x"}}]}}]
    assert harness.audit_transcript(events)["opened"] == []


def test_condition_a_ships_the_skills_of_the_given_revision():
    # Replaying a run from before a skill was deleted must still ship that skill.
    # cdc284a is on main, so it stays reachable after this branch merges.
    files = harness.condition_files("courier", "A", rev="cdc284a")
    assert any(path.startswith(".claude/skills/code-structure/") for path in files)


JUNIT = """<testsuites><testsuite name="pytest" tests="4" failures="1" errors="0" skipped="1">
<testcase classname="zz_hidden_probes" name="test_a"/>
<testcase classname="zz_hidden_probes" name="test_b"><failure message="x"/></testcase>
<testcase classname="zz_hidden_probes" name="test_c"><skipped message="setup skip"/></testcase>
<testcase classname="conftest_extra" name="test_padding"/>
</testsuite></testsuites>"""


def test_hidden_probes_count_only_executed_passes_against_the_fixed_total(tmp_path):
    (tmp_path / "probes.xml").write_text(JUNIT)
    cases = harness.junit_counts(tmp_path / "probes.xml")["cases"]
    assert cases["zz_hidden_probes::test_c"] is False  # skipped is not passed
    passed, total = harness.probe_tally("courier", cases)
    assert (passed, total) == (1, 18)  # the extra test outside the probe file does not count


def test_scores_are_complete_only_with_every_replicate_judged():
    def row(task, condition, replicate, judged=True):
        return {"task": task, "condition": condition, "replicate": replicate, "judged": judged}
    rows = [row(t, c, r) for t in harness.TASKS for c in harness.CONDITIONS for r in (1, 2, 3)]
    assert harness.scores_complete(rows)
    assert not harness.scores_complete(rows[:-1])
    assert not harness.scores_complete(rows[:-1] + [row(*[rows[-1][k] for k in ("task", "condition", "replicate")], judged=False)])
