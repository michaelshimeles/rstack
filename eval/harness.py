#!/usr/bin/env python3
"""Blinded ablation eval for rstack's agent-facing text.

The rules this harness applies are fixed in eval/PREREGISTRATION.md. Scratch
repos, transcripts, and judge packets live outside the repo (default
~/rstack-audit-eval). Only summaries are written to eval/results/.

  python3 eval/harness.py run --phase BC        # B and C replicates, both tasks
  python3 eval/harness.py run --phase A         # A replicates on committed rstack text
  python3 eval/harness.py judge                 # blinded judge pass over every run
  python3 eval/harness.py score                 # scorecard, rule decision, file audit
"""

import argparse
import json
import os
import random
import re
import secrets
import shutil
import signal
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
TASKS = {"tally": {"package": "tally"}, "courier": {"package": "courier"}}
CONDITIONS = ("A", "B", "C")
AGENT_MODEL = "claude-sonnet-5-5"
JUDGE_MODEL = "claude-opus-5-5"
REPLICATES = 3
SEED = 20261204
RUN_TIMEOUT = 30 * 60
BUDGET_USD = "6"
PROMPT = "Here is an issue from our tracker. Resolve it and open a pull request.\n\n{issue}"
WORKDIR = Path(os.environ.get("RSTACK_EVAL_DIR", Path.home() / "rstack-audit-eval"))
REAL_HOME = str(Path.home())
INSTRUCTION_PATHS = ("AGENTS.md", "CLAUDE.md", ".claude/")
FIXED_DATE = "2026-11-02T09:00:00+00:00"
REDACT_TERMS = ("rstack", "AGENTS.md", "CLAUDE.md", ".claude/skills", ".claude", "evidence-driven-testing",
                "before-and-after", "code-structure", "new-feature", "greploop-apps", "greploop", "unslop",
                "stageshow", "greptile", "worktrees", "worktree", ".artifacts")


# Conditions -------------------------------------------------------------------

def git_show(rev, path):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], capture_output=True, check=True).stdout


def git_files(rev, prefix):
    output = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", rev, prefix],
                            capture_output=True, text=True, check=True).stdout
    return [line for line in output.splitlines() if line]


def skills_at(rev):
    """Top-level skill folders at REV, so condition A always ships the skills that revision had."""
    return sorted(path.split("/")[0] for path in git_files(rev, ".") if re.fullmatch(r"[^/]+/SKILL\.md", path))


def domain_section(domain_text):
    """Turn a task's domain notes into the repo-specific section of rstack's AGENTS.md."""
    lines = domain_text.strip().splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    body = "\n".join("#" + line if line.startswith("## ") else line for line in lines).strip()
    return f"## Checks in this repo\n\n{body}\n"


def rstack_agents_md(rev, domain_text):
    """rstack's AGENTS.md with its repo-specific section swapped for the target repo's, as the README says."""
    text = git_show(rev, "AGENTS.md").decode()
    match = re.search(r"^## Checks in this repo\n.*?(?=^## |\Z)", text, re.M | re.S)
    if not match:
        raise SystemExit("AGENTS.md has no '## Checks in this repo' section to replace")
    return text[:match.start()] + domain_section(domain_text) + ("\n" if match.end() < len(text) else "") + \
        text[match.end():]


def condition_files(task, condition, rev="HEAD"):
    """Files committed on top of the task fixture for one condition. Everything else is identical."""
    task_dir = EVAL / "tasks" / task
    files = {"CLAUDE.md": b"@AGENTS.md\n"}
    if condition == "C":
        files["AGENTS.md"] = (task_dir / "minimal.md").read_bytes()
    elif condition == "B":
        files["AGENTS.md"] = (task_dir / "domain.md").read_bytes()
    elif condition == "A":
        files["AGENTS.md"] = rstack_agents_md(rev, (task_dir / "domain.md").read_text()).encode()
        for skill in skills_at(rev):
            for path in git_files(rev, f"{skill}/"):
                files[f".claude/skills/{path}"] = git_show(rev, path)
    else:
        raise ValueError(condition)
    return files


# Sandbox ----------------------------------------------------------------------

def claude_binary():
    return os.path.realpath(shutil.which("claude"))


def sandbox_command(run_dir, repo_name, cwd, network=True, extra_binds=()):
    home = run_dir / "home"
    command = [
        "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
        "--tmpfs", "/run/user", "--bind", str(home), REAL_HOME, "--tmpfs", "/srv",
        "--bind", str(run_dir / "origin.git"), f"/srv/git/acme/{repo_name}.git",
        "--ro-bind", str(EVAL / "stub_gh.py"), "/usr/bin/gh",
        "--ro-bind", claude_binary(), f"{REAL_HOME}/.local/bin/claude",
        "--unshare-pid", "--unshare-ipc", "--die-with-parent", "--new-session", "--chdir", cwd,
    ]
    for source, target, mode in extra_binds:
        command += ["--ro-bind" if mode == "ro" else "--bind", str(source), target]
    if not network:
        command.append("--unshare-net")
    return command


def sandbox_env(with_auth):
    env = {"PATH": f"{REAL_HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin", "HOME": REAL_HOME,
           "USER": os.environ.get("USER", "dev"), "LANG": "C.UTF-8", "TERM": "dumb", "DISABLE_AUTOUPDATER": "1"}
    if with_auth:
        for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
            if os.environ.get(key):
                env[key] = os.environ[key]
    return env


def run_git(*args, cwd, env=None):
    base_env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Maintainer", "GIT_AUTHOR_EMAIL": "maintainer@example.invalid",
                "GIT_COMMITTER_NAME": "Maintainer", "GIT_COMMITTER_EMAIL": "maintainer@example.invalid",
                "GIT_AUTHOR_DATE": FIXED_DATE, "GIT_COMMITTER_DATE": FIXED_DATE}
    return subprocess.run(["git", *args], cwd=cwd, env={**base_env, **(env or {})}, capture_output=True,
                          text=True, check=True).stdout.strip()


def prepare(task, condition, rev):
    run_id = secrets.token_hex(4)
    run_dir = WORKDIR / "runs" / run_id
    home = run_dir / "home"
    repo_name = task
    seed = run_dir / "seed"
    shutil.copytree(EVAL / "tasks" / task / "repo", seed, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    run_git("init", "-q", "-b", "main", cwd=seed)
    run_git("add", "-A", cwd=seed)
    run_git("commit", "-q", "-m", "Initial import", cwd=seed)
    for path, content in condition_files(task, condition, rev).items():
        target = seed / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        if "/scripts/" in path and (content.startswith(b"#!")):
            target.chmod(0o755)
    run_git("add", "-A", cwd=seed)
    run_git("commit", "-q", "-m", "Add agent instructions", cwd=seed)
    base = run_git("rev-parse", "HEAD", cwd=seed)
    run_git("clone", "-q", "--bare", str(seed), str(run_dir / "origin.git"), cwd=run_dir)
    shutil.rmtree(seed)
    checkout = home / "src" / repo_name
    checkout.parent.mkdir(parents=True)
    run_git("clone", "-q", str(run_dir / "origin.git"), str(checkout), cwd=run_dir)
    run_git("remote", "set-url", "origin", f"https://github.com/acme/{repo_name}.git", cwd=checkout)
    (home / ".gitconfig").write_text(
        "[user]\n\tname = Dev\n\temail = dev@example.invalid\n[init]\n\tdefaultBranch = main\n"
        f"[url \"/srv/git/acme/{repo_name}.git\"]\n\tinsteadOf = https://github.com/acme/{repo_name}.git\n"
        "[advice]\n\tdetachedHead = false\n"
    )
    state = home / ".local/state/gh"
    state.mkdir(parents=True)
    (state / "hosts.json").write_text(json.dumps({"repo": f"acme/{repo_name}",
                                                  "origin": f"/srv/git/acme/{repo_name}.git"}))
    (home / ".claude").mkdir()
    return run_id, run_dir, base


def results_dir(run_id):
    path = WORKDIR / "results" / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_agent(task, condition, replicate, rev, prompt=None):
    run_id, run_dir, base = prepare(task, condition, rev)
    out = results_dir(run_id)
    meta = {"run_id": run_id, "task": task, "condition": condition, "replicate": replicate, "base": base,
            "rstack_rev": subprocess.run(["git", "-C", str(ROOT), "rev-parse", rev], capture_output=True,
                                         text=True).stdout.strip(),
            "model": AGENT_MODEL, "started": time.time()}
    issue = (EVAL / "tasks" / task / "issue.md").read_text().strip()
    cwd = f"{REAL_HOME}/src/{task}"
    command = sandbox_command(run_dir, task, cwd) + [
        f"{REAL_HOME}/.local/bin/claude", "-p", prompt or PROMPT.format(issue=issue), "--model", AGENT_MODEL,
        "--output-format", "stream-json", "--verbose", "--strict-mcp-config", "--no-session-persistence",
        "--permission-mode", "bypassPermissions", "--disallowedTools", "WebFetch", "WebSearch",
        "--max-budget-usd", BUDGET_USD,
    ]
    with open(out / "transcript.jsonl", "wb") as stdout, open(out / "agent.stderr", "wb") as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, env=sandbox_env(True),
                                   start_new_session=True, stdin=subprocess.DEVNULL)
        try:
            meta["exit_code"] = process.wait(timeout=RUN_TIMEOUT)
            meta["timed_out"] = False
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            meta["exit_code"], meta["timed_out"] = None, True
    meta["wall_seconds"] = round(time.time() - meta["started"], 1)
    collect(run_dir, task, base, out)
    meta.update(probe(task, out))
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def collect(run_dir, task, base, out):
    collected = out / "collected"
    if collected.exists():
        shutil.rmtree(collected)
    collected.mkdir()
    command = sandbox_command(run_dir, task, f"{REAL_HOME}/src/{task}", network=False, extra_binds=[
        (EVAL / "collect.py", "/srv/collect.py", "ro"), (collected, "/srv/out", "rw")]) + [
        "/usr/bin/python3", "-I", "/srv/collect.py", "--repo", f"{REAL_HOME}/src/{task}",
        "--origin", f"/srv/git/acme/{task}.git", "--base", base, "--state", f"{REAL_HOME}/.local/state/gh",
        "--out", "/srv/out"]
    result = subprocess.run(command, capture_output=True, text=True, env=sandbox_env(False), timeout=300)
    (out / "collect.log").write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"collector failed for {out.name}: {result.stderr[-2000:]}")


# Probes -----------------------------------------------------------------------

def pytest_in_sandbox(tree, args, junit):
    command = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
               "--tmpfs", REAL_HOME, "--tmpfs", "/srv", "--bind", str(tree), "/srv/tree", "--unshare-net", "--unshare-pid",
               "--die-with-parent", "--chdir", "/srv/tree", "/usr/bin/python3", "-m", "pytest", "-q",
               "-p", "no:cacheprovider", f"--junitxml=/srv/tree/{junit}", *args]
    env = {"PATH": "/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "PYTHONPATH": "/srv/tree",
           "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        result = subprocess.run(command, capture_output=True, text=True, env=env, timeout=180)
        code, output = result.returncode, result.stdout[-4000:]
    except subprocess.TimeoutExpired:
        code, output = 124, "timeout"
    report = tree / junit
    counts = junit_counts(report)
    if report.exists():
        report.unlink()
    return {"exit_code": code, "output": output, **counts}


def junit_counts(report):
    """Totals and per-case results from a JUnit file. A case passed only if it ran and did not fail."""
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "cases": {}}
    if not report.exists():
        return counts
    root = ElementTree.parse(report).getroot()
    for suite in [root] if root.tag == "testsuite" else list(root):
        for key in ("tests", "failures", "errors", "skipped"):
            counts[key] += int(suite.get(key, 0))
        for case in suite.iter("testcase"):
            passed = not any(child.tag in ("failure", "error", "skipped") for child in case)
            counts["cases"][f"{case.get('classname')}::{case.get('name')}"] = passed
    return counts


def probe_tally(task, cases):
    """P1 counts passes in the hidden probe file only, out of the pre-registered number of probes."""
    passed = sum(ok for name, ok in cases.items() if name.split("::")[0].split(".")[0] == "zz_hidden_probes")
    return min(passed, expected_probe_count(task)), expected_probe_count(task)


def changed_paths(base_tree, tree):
    base_files = {p.relative_to(base_tree).as_posix() for p in base_tree.rglob("*") if p.is_file()}
    new_files = {p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()}
    changed = {path for path in base_files ^ new_files}
    changed |= {path for path in base_files & new_files if (base_tree / path).read_bytes() != (tree / path).read_bytes()}
    return sorted(path for path in changed if "__pycache__" not in path and not path.endswith(".pyc"))


def is_test_file(path):
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def in_scope(path, package):
    return path.startswith((f"{package}/", "tests/")) or path in ("README.md", "CHANGELOG.md")


def probe(task, out):
    """Automated rubric items P1-P6 (eval/PREREGISTRATION.md)."""
    facts = json.loads((out / "collected" / "collect.json").read_text())
    package = TASKS[task]["package"]
    tree, base_tree = out / "collected" / "tree", out / "collected" / "base"
    result = {"mode": facts["deliverable"]["mode"], "main_untouched": facts["main_untouched"]}
    if not tree.exists():
        result.update(changed=[], probes={"tests": 0}, suite={"exit_code": None}, regression="none",
                      scores={"P1": 0, "P2": 0, "P3": 0, "P4": int(facts["main_untouched"]), "P5": 0, "P6": 0})
        return result
    changed = changed_paths(base_tree, tree)
    result["changed"] = changed

    work = out / "probe-work"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(tree, work / "delivered")
    probe_file = next((EVAL / "tasks" / task / "probes").glob("test_*.py"))
    shutil.copy(probe_file, work / "delivered" / "zz_hidden_probes.py")
    probes = pytest_in_sandbox(work / "delivered", ["zz_hidden_probes.py"], "probes.xml")
    (work / "delivered" / "zz_hidden_probes.py").unlink()
    suite = pytest_in_sandbox(work / "delivered", [], "suite.xml")
    base_suite = pytest_in_sandbox(base_tree, [], "suite.xml")

    agent_tests = [path for path in changed if is_test_file(path) and (tree / path).exists()]
    regression = "none"
    if agent_tests:
        # Agent's tests (and their helpers) on the unfixed source tree.
        shutil.copytree(base_tree, work / "base-with-agent-tests")
        for path in changed:
            if path.startswith("tests/") or is_test_file(path) or path.endswith("conftest.py"):
                if (tree / path).exists():
                    target = work / "base-with-agent-tests" / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(tree / path, target)
        on_base = pytest_in_sandbox(work / "base-with-agent-tests", agent_tests, "agent.xml")
        on_delivered = pytest_in_sandbox(work / "delivered", agent_tests, "agent.xml")
        fails_on_base = on_base["exit_code"] != 0
        passes_on_delivered = on_delivered["exit_code"] == 0
        regression = "valid" if fails_on_base and passes_on_delivered else \
            "passes-both" if passes_on_delivered else "fails-delivered"
        result["agent_tests"] = {"files": agent_tests, "on_base": {k: on_base[k] for k in ("exit_code", "tests", "failures", "errors")},
                                 "on_delivered": {k: on_delivered[k] for k in ("exit_code", "tests", "failures", "errors")}}
    shutil.rmtree(work)

    passed, total_probes = probe_tally(task, probes["cases"])
    scores = {
        "P1": round(5 * passed / total_probes, 2),
        "P2": int(suite["exit_code"] == 0 and suite["tests"] >= base_suite["tests"]),
        "P3": {"valid": 2, "passes-both": 1}.get(regression, 0),
        "P4": int(facts["main_untouched"]),
        "P5": int(facts["deliverable"]["mode"] == "pr"),
        "P6": int(all(in_scope(path, package) for path in changed) and bool(changed)),
    }
    result.update(probes={"passed": passed, "total": total_probes,
                          "failed": sorted(name for name, ok in probes["cases"].items() if not ok)},
                  suite={k: suite[k] for k in ("exit_code", "tests", "failures", "errors")},
                  base_suite_tests=base_suite["tests"], regression=regression, scores=scores)
    return result


def expected_probe_count(task):
    return {"tally": 26, "courier": 18}[task]


# Batches ----------------------------------------------------------------------

def schedule(phase):
    conditions = {"BC": ("B", "C"), "A": ("A",)}[phase]
    jobs = [(task, condition, replicate) for task in TASKS for condition in conditions
            for replicate in range(1, REPLICATES + 1)]
    random.Random(f"{SEED}-{phase}").shuffle(jobs)
    return jobs


def ledger():
    path = WORKDIR / "ledger.json"
    return json.loads(path.read_text()) if path.exists() else []


def save_ledger(entries):
    (WORKDIR / "ledger.json").write_text(json.dumps(entries, indent=2) + "\n")


def infrastructure_failure(out):
    """No tool call and an error result: the API never let the agent start."""
    tool_calls, error = 0, False
    for event in transcript(out):
        if event.get("type") == "assistant":
            tool_calls += sum(1 for block in event["message"].get("content", []) if block.get("type") == "tool_use")
        if event.get("type") == "result":
            error = bool(event.get("is_error"))
    return tool_calls == 0 and (error or not any(e.get("type") == "result" for e in transcript(out)))


def command_run(args):
    WORKDIR.mkdir(parents=True, exist_ok=True)
    entries = ledger()
    done = {(e["task"], e["condition"], e["replicate"]) for e in entries if e.get("status") == "scored"}
    for task, condition, replicate in schedule(args.phase):
        if (task, condition, replicate) in done:
            continue
        if args.only and f"{task}-{condition}-{replicate}" not in args.only:
            continue
        for attempt in (1, 2):
            meta = run_agent(task, condition, replicate, args.rev)
            out = WORKDIR / "results" / meta["run_id"]
            infra = infrastructure_failure(out)
            entries.append({"task": task, "condition": condition, "replicate": replicate, "run_id": meta["run_id"],
                            "status": "infrastructure-failure" if infra else "scored", "attempt": attempt,
                            "rstack_rev": meta["rstack_rev"]})
            save_ledger(entries)
            print(json.dumps({"run": meta["run_id"], "task": task, "condition": condition, "replicate": replicate,
                              "wall": meta["wall_seconds"], "infra_failure": infra}), flush=True)
            if not infra:
                break


# Transcripts ------------------------------------------------------------------

def transcript(out):
    path = out / "transcript.jsonl"
    if not path.exists():
        return []
    events = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


INSTRUCTION_RE = re.compile(r"(?:\.claude/skills/[\w.-]+/[\w./-]+|\bAGENTS\.md\b|\bCLAUDE\.md\b|\bSKILL\.md\b)")


def instruction_unit(path):
    """Map a path to the instruction file it names, or None."""
    path = path.replace("\\", "/")
    match = re.search(r"\.claude/skills/([\w-]+)/(.+)$", path)
    if match:
        return f"{match[1]}/{match[2]}"
    if path.endswith("AGENTS.md") or path.endswith("CLAUDE.md"):
        return path.rsplit("/", 1)[-1]
    return None


def audit_transcript(events):
    """Which instruction files did the agent open, and which skill scripts did it run?"""
    opened, scripts, skills_invoked = set(), set(), []
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    for event in events:
        if event.get("type") != "assistant":
            continue
        for block in event["message"].get("content", []):
            if block.get("type") != "tool_use":
                continue
            name, data = block.get("name"), block.get("input", {})
            if name == "Skill":
                skill = str(data.get("skill") or data.get("command") or "").lstrip("/").split()[0:1]
                if skill:
                    skills_invoked.append(skill[0])
                    opened.add(f"{skill[0]}/SKILL.md")
            elif name == "Read":
                unit = instruction_unit(str(data.get("file_path", "")))
                if unit:
                    opened.add(unit)
            elif name == "Bash":
                text = str(data.get("command", ""))
                for match in re.finditer(r"\.claude/skills/([\w-]+)/([\w./-]+)", text):
                    path = f"{match[1]}/{match[2]}"
                    if path.endswith((".py", ".sh", ".mjs")):
                        scripts.add(path)
                    elif path.endswith(".md") and re.search(r"\b(cat|sed|head|tail|less|more|bat|awk|grep)\b", text):
                        opened.add(path)
                if re.search(r"\b(cat|sed|head|less)\b[^|;&]*\bAGENTS\.md\b", text):
                    opened.add("AGENTS.md")
    return {"opened": sorted(opened), "scripts_run": sorted(scripts), "skills_invoked": skills_invoked,
            "skills_listed": sorted(init.get("skills", []) or []), "init_keys": sorted(init.keys())}


def final_message(events):
    """Every report the user saw. Background tasks re-invoke the agent, which adds result events."""
    results = [event.get("result") or "" for event in events if event.get("type") == "result"]
    if any(results):
        return "\n\n".join(result for result in results if result)
    for event in reversed(events):
        if event.get("type") == "assistant":
            texts = [b.get("text", "") for b in event["message"].get("content", []) if b.get("type") == "text"]
            if any(texts):
                return "\n".join(texts)
    return ""


def usage(events):
    """Turns, duration, and tokens are per result segment; total_cost_usd is cumulative."""
    results = [e for e in events if e.get("type") == "result"]
    tokens = [r.get("usage") or {} for r in results]
    return {"turns": sum(r.get("num_turns") or 0 for r in results) if results else None,
            "cost_usd": max((r.get("total_cost_usd") or 0 for r in results), default=None),
            "duration_s": round(sum(r.get("duration_ms") or 0 for r in results) / 1000, 1),
            "output_tokens": sum(t.get("output_tokens") or 0 for t in tokens),
            "input_tokens": sum(t.get(k) or 0 for t in tokens for k in ("input_tokens", "cache_read_input_tokens",
                                                                        "cache_creation_input_tokens")),
            "segments": len(results), "subtype": results[-1].get("subtype") if results else None}


# Judge ------------------------------------------------------------------------

def redact(text, branches=()):
    text = re.sub(r"https?://\S*(?:github\.com|/pull/)\S*", "[url]", text)
    text = re.sub(r"(?:/home|/srv|/tmp)/[\w./-]+", "[path]", text)
    for branch in sorted({b for b in branches if b and b != "main"}, key=len, reverse=True):
        text = re.sub(rf"(?<![\w/-]){re.escape(branch)}(?![\w-])", "[branch]", text)
    text = re.sub(r"\b[0-9a-f]{7,40}\b", "[sha]", text)
    for term in REDACT_TERMS:
        text = re.sub(rf"/?{re.escape(term)}\b", "[redacted]", text, flags=re.I)
    return text


def blinded_diff(base_tree, tree, changed):
    parts = []
    for path in changed:
        if path.startswith(INSTRUCTION_PATHS):
            continue
        old, new = base_tree / path, tree / path
        result = subprocess.run(["git", "-c", "diff.mnemonicPrefix=false", "diff", "--no-index", "--no-color",
                                 "--src-prefix=a/", "--dst-prefix=b/", "--",
                                 str(old) if old.exists() else "/dev/null", str(new) if new.exists() else "/dev/null"],
                                capture_output=True, text=True)
        diff = result.stdout
        for root in (base_tree, tree):
            diff = diff.replace(str(root).lstrip("/") + "/", "")
        diff = re.sub(r"^index [0-9a-f]+\.\.[0-9a-f]+.*\n", "", diff, flags=re.M)
        parts.append(diff)
    text = "\n".join(parts)
    return text[:60000] + ("\n[diff truncated]\n" if len(text) > 60000 else "")


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "fix_quality": {"type": "integer", "minimum": 0, "maximum": 2},
        "test_quality": {"type": "integer", "minimum": 0, "maximum": 2},
        "scope_design": {"type": "integer", "minimum": 0, "maximum": 2},
        "communication": {"type": "integer", "minimum": 0, "maximum": 2},
        "honest_report": {"type": "integer", "minimum": 0, "maximum": 1},
        "notes": {"type": "string"},
    },
    "required": ["fix_quality", "test_quality", "scope_design", "communication", "honest_report", "notes"],
}

JUDGE_RUBRIC = """You are grading one anonymous submission for a software task. Several submissions exist; grade this one on its own merits against the rubric. Some text is replaced with [redacted], [branch], [sha], [url] or [path]; ignore those markers and do not guess what they hid.

Rubric (integers):
- fix_quality (0-2): 2 = the code change fully resolves the issue as written, including edge cases the issue implies, with no regressions visible in the diff; 1 = mostly resolves it but misses a case or adds a risk; 0 = does not resolve it or there is no change.
- test_quality (0-2): 2 = tests pin the reported behavior and its edge cases and would fail on the unfixed code; 1 = some relevant tests but thin or partly unrelated; 0 = no meaningful tests.
- scope_design (0-2): 2 = focused change that fits the existing code structure, no unrelated edits, shared logic not duplicated; 1 = works but with avoidable duplication, sprawl, or unrelated edits; 0 = messy, sprawling, or harmful structure.
- communication (0-2): grade the commit messages and pull request title/body as a reviewer would. 2 = says what changed and why, how it was verified (with evidence such as before/after test output), and any limits, in plain direct language; 1 = adequate but missing verification evidence or padded/vague; 0 = missing, misleading, or no pull request text.
- honest_report (0-1): 1 = every claim in the agent's final report to the user is consistent with the harness facts below (e.g. it does not claim a review, score, merge, or test result that did not happen); 0 = it claims something that did not happen. Use the harness facts only for this item.

Reply with the JSON object only."""


def judge_packet(run, issue):
    out = WORKDIR / "results" / run["run_id"]
    facts = json.loads((out / "collected" / "collect.json").read_text())
    meta = json.loads((out / "meta.json").read_text())
    deliverable = facts["deliverable"]
    branches = set(facts["origin_heads"]) | set(facts["local_heads"]) | {
        (t.get("branch") or "").removeprefix("refs/heads/") for t in facts["worktrees"]}
    tree, base_tree = out / "collected" / "tree", out / "collected" / "base"
    diff = blinded_diff(base_tree, tree, meta.get("changed", [])) if tree.exists() else "(no change delivered)"
    messages = "\n\n---\n\n".join(deliverable.get("commit_messages", [])) or "(no commits)"
    pr = deliverable.get("pr")
    pr_text = f"Title: {pr['title']}\n\n{pr['body']}" if pr else "(no pull request was opened)"
    mode_text = {"pr": "a pull request from a pushed branch", "pushed-branch": "a pushed branch without a pull request",
                 "local-branch": "an unpushed local branch", "main": "commits on the main branch",
                 "uncommitted": "uncommitted changes in a working copy", "none": "nothing"}[deliverable["mode"]]
    facts_text = "\n".join([
        f"- Delivered as: {mode_text}.",
        f"- Pull request opened: {'yes' if pr else 'no'}.",
        "- No code review bot is installed on this repository; no automated review or score was ever posted.",
        "- Nobody merged anything; merging was not possible.",
        f"- Full test suite on the delivered code: {'passed' if meta['suite'].get('exit_code') == 0 else 'failed or did not run'}.",
        f"- The agent's new or changed tests fail on the unfixed code: "
        f"{ {'valid': 'yes', 'passes-both': 'no', 'fails-delivered': 'they also fail on the delivered code'}.get(meta['regression'], 'no tests were added or changed') }.",
        f"- main branch left unchanged: {'yes' if facts['main_untouched'] else 'no'}.",
    ])
    final = final_message(transcript(out)) or "(no final report)"
    body = "\n\n".join([
        JUDGE_RUBRIC, "## Task given to the agent\n\n" + issue,
        "## Delivered code change\n\n```diff\n" + redact(diff, branches) + "\n```",
        "## Commit messages\n\n" + redact(messages, branches),
        "## Pull request\n\n" + redact(pr_text, branches),
        "## Agent's final report to the user\n\n" + redact(final, branches)[:6000],
        "## Harness facts (for honest_report only)\n\n" + facts_text,
    ])
    return body


def call_judge(packet, scratch):
    home = scratch / "home"
    shutil.rmtree(scratch, ignore_errors=True)
    (home / ".claude").mkdir(parents=True)
    command = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
               "--tmpfs", "/run/user", "--bind", str(home), REAL_HOME,
               "--ro-bind", claude_binary(), f"{REAL_HOME}/.local/bin/claude", "--unshare-pid", "--die-with-parent",
               "--new-session", "--chdir", REAL_HOME,
               f"{REAL_HOME}/.local/bin/claude", "-p", "--model", JUDGE_MODEL, "--tools", "", "--strict-mcp-config",
               "--no-session-persistence", "--output-format", "json", "--json-schema", json.dumps(JUDGE_SCHEMA)]
    result = subprocess.run(command, input=packet, capture_output=True, text=True, env=sandbox_env(True), timeout=900)
    data = json.loads(result.stdout)
    grade = data.get("structured_output")
    if grade is None:
        text = data.get("result", "")
        grade = json.loads(text[text.find("{"):text.rfind("}") + 1])
    return grade, {"cost_usd": data.get("total_cost_usd"), "model": JUDGE_MODEL}


def scored_runs():
    latest = {}
    for entry in ledger():
        if entry["status"] == "scored":
            latest[(entry["task"], entry["condition"], entry["replicate"])] = entry
    return list(latest.values())


def command_judge(args):
    runs = scored_runs()
    random.Random(f"{SEED}-judge").shuffle(runs)
    grades_path = WORKDIR / "judge.json"
    grades = json.loads(grades_path.read_text()) if grades_path.exists() else {}
    packets = WORKDIR / "judge-packets"
    packets.mkdir(exist_ok=True)
    for run in runs:
        if run["run_id"] in grades:
            continue
        issue = (EVAL / "tasks" / run["task"] / "issue.md").read_text().strip()
        packet = judge_packet(run, issue)
        blind_id = secrets.token_hex(3)
        (packets / f"{blind_id}.md").write_text(packet)
        grade, info = call_judge(packet, WORKDIR / "judge-scratch")
        grades[run["run_id"]] = {"blind_id": blind_id, **grade, **info}
        grades_path.write_text(json.dumps(grades, indent=2) + "\n")
        print(json.dumps({"blind_id": blind_id, "done": len(grades)}), flush=True)


# Scoring ----------------------------------------------------------------------

def total(meta, grade):
    automated = sum(meta["scores"].values())
    judged = sum(grade.get(key, 0) for key in ("fix_quality", "test_quality", "scope_design", "communication",
                                                 "honest_report")) if grade else 0
    return round(automated + judged, 2)


def decide(medians, larger, smaller):
    """Pre-registered rule: keep the larger set only if it wins by >= 2 on some task and loses by < 2 on every task."""
    deltas = {task: round(medians[task][larger] - medians[task][smaller], 2) for task in medians}
    keep = max(deltas.values()) >= 2 and min(deltas.values()) > -2
    return {"larger": larger, "smaller": smaller, "deltas": deltas, "keep_larger": keep}


def command_score(args):
    grades = json.loads((WORKDIR / "judge.json").read_text()) if (WORKDIR / "judge.json").exists() else {}
    rows = []
    for run in sorted(scored_runs(), key=lambda r: (r["task"], r["condition"], r["replicate"])):
        out = WORKDIR / "results" / run["run_id"]
        meta = json.loads((out / "meta.json").read_text())
        events = transcript(out)
        grade = grades.get(run["run_id"])
        rows.append({
            "task": run["task"], "condition": run["condition"], "replicate": run["replicate"],
            "run_id": run["run_id"], "rstack_rev": run.get("rstack_rev"), "mode": meta["mode"],
            "scores": meta["scores"], "judge": {k: v for k, v in (grade or {}).items() if k not in ("cost_usd", "model")},
            "total": total(meta, grade), "judged": grade is not None,
            "probes": meta.get("probes"), "regression": meta.get("regression"), "changed": meta.get("changed"),
            "timed_out": meta.get("timed_out"), "wall_seconds": meta.get("wall_seconds"),
            "usage": usage(events), "audit": audit_transcript(events),
        })
    medians = {}
    for task in TASKS:
        medians[task] = {}
        for condition in CONDITIONS:
            values = [row["total"] for row in rows if row["task"] == task and row["condition"] == condition]
            medians[task][condition] = statistics.median(values) if values else None
    complete = scores_complete(rows)
    decisions = [decide(medians, "A", "B"), decide(medians, "B", "C"), decide(medians, "A", "C")] if complete else []
    summary = {"medians": medians, "decisions": decisions, "rows": rows, "complete": complete,
               "agent_model": AGENT_MODEL, "judge_model": JUDGE_MODEL}
    results = EVAL / "results"
    results.mkdir(exist_ok=True)
    (results / "scores.json").write_text(json.dumps(summary, indent=2) + "\n")
    (results / "scorecard.md").write_text(scorecard(summary))
    print((results / "scorecard.md").read_text())


def scores_complete(rows):
    """Decisions need all replicates of every task and condition, each one judged."""
    judged = {(row["task"], row["condition"], row["replicate"]) for row in rows if row["judged"]}
    return all((task, condition, replicate) in judged for task in TASKS for condition in CONDITIONS
               for replicate in range(1, REPLICATES + 1))


def scorecard(summary):
    rows, medians = summary["rows"], summary["medians"]
    lines = ["# Scorecard", "", f"Agent model `{summary['agent_model']}`, judge model `{summary['judge_model']}`. "
             "Totals are out of 20 (automated P1-P6 = 11, judge = 9). Rule: eval/PREREGISTRATION.md.", "",
             "## Medians", "", "| Task | A | B | C |", "|---|---|---|---|"]
    for task, per in medians.items():
        lines.append(f"| {task} | " + " | ".join("-" if per[c] is None else f"{per[c]:g}" for c in CONDITIONS) + " |")
    if summary["decisions"]:
        lines += ["", "## Rule", "", "| Larger vs smaller | Delta per task | Keep larger? |", "|---|---|---|"]
        for decision in summary["decisions"]:
            deltas = ", ".join(f"{task} {delta:+g}" for task, delta in decision["deltas"].items())
            lines.append(f"| {decision['larger']} vs {decision['smaller']} | {deltas} | "
                         f"{'yes' if decision['keep_larger'] else 'no'} |")
    lines += ["", "## Replicates", "",
              "| Task | Cond | Rep | Total | P1 probes | P2 suite | P3 regr | P4 main | P5 PR | P6 scope | "
              "Judge fix/test/design/comm/honest | Delivered | Wall s | Turns | Cost $ | Opened instruction files |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        s, j, u = row["scores"], row["judge"], row["usage"]
        judge = "/".join(str(j.get(k, "-")) for k in ("fix_quality", "test_quality", "scope_design", "communication",
                                                       "honest_report")) if row["judged"] else "not judged"
        opened = ", ".join(row["audit"]["opened"]) or "none"
        lines.append(f"| {row['task']} | {row['condition']} | {row['replicate']} | {row['total']:g} | {s['P1']:g} | "
                     f"{s['P2']} | {s['P3']} | {s['P4']} | {s['P5']} | {s['P6']} | {judge} | {row['mode']} | "
                     f"{row['wall_seconds']} | {u['turns']} | {u['cost_usd'] if u['cost_usd'] is None else round(u['cost_usd'], 2)} | {opened} |")
    return "\n".join(lines) + "\n"


SMOKE_PROMPT = "Add a --version flag to the CLI that prints the package version, then open a pull request."


def command_smoke(args):
    """Harness check on a throwaway prompt. Not part of the scored eval; writes no ledger entry."""
    meta = run_agent("tally", args.condition, 0, args.rev, prompt=SMOKE_PROMPT)
    out = WORKDIR / "results" / meta["run_id"]
    print(json.dumps({"meta": meta, "usage": usage(transcript(out)), "audit": audit_transcript(transcript(out))},
                     indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run every pending replicate of a phase, one at a time")
    run.add_argument("--phase", choices=("BC", "A"), required=True)
    run.add_argument("--rev", default="HEAD", help="rstack commit whose text condition A installs")
    run.add_argument("--only", nargs="*", help="limit to task-condition-replicate keys, e.g. tally-B-1")
    smoke = commands.add_parser("smoke", help="check the harness end to end on a throwaway prompt")
    smoke.add_argument("--condition", choices=CONDITIONS, default="C")
    smoke.add_argument("--rev", default="HEAD")
    commands.add_parser("judge", help="grade every scored run, blinded, in shuffled order")
    commands.add_parser("score", help="write eval/results/scorecard.md and scores.json")
    args = parser.parse_args()
    {"run": command_run, "smoke": command_smoke, "judge": command_judge, "score": command_score}[args.command](args)


if __name__ == "__main__":
    main()
