"""Lint for the skills and agent-facing text: the rules that used to live in prose."""

import hashlib
import json
import py_compile
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(path.parent.name for path in ROOT.glob("*/SKILL.md"))
VENDORED = {"before-and-after", "greploop", "greploop-apps", "unslop"}
WRITTEN_HERE = sorted(set(SKILLS) - VENDORED)
EXTERNAL = {"stageshow"}
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# README promises the unslop body matches upstream; only the frontmatter is edited.
UNSLOP_BODY_SHA256 = "6003a6a58d0c47a105256f5f0a225703574aa8ecfc404aed8757a6fcae3d97c1"
BUDGET = json.loads((ROOT / "tests/text_budget.json").read_text())


def agent_text_files():
    files = [ROOT / "AGENTS.md", *ROOT.glob("*/SKILL.md"), *ROOT.glob("*/references/*.md")]
    return sorted(path.relative_to(ROOT).as_posix() for path in files)


def frontmatter(skill):
    text = (ROOT / skill / "SKILL.md").read_text()
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert match, f"{skill}/SKILL.md must start with --- frontmatter ---"
    return yaml.safe_load(match[1]), match[2]


def test_expected_skills_exist():
    assert SKILLS == ["before-and-after", "code-structure", "evidence-driven-testing", "greploop",
                      "greploop-apps", "new-feature", "unslop"]


@pytest.mark.parametrize("skill", SKILLS)
def test_frontmatter(skill):
    meta, body = frontmatter(skill)
    assert meta["name"] == skill
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", skill) and len(skill) <= 64
    assert isinstance(meta["description"], str) and 0 < len(meta["description"]) <= 1024
    assert set(meta) <= ALLOWED_KEYS, f"unknown keys: {set(meta) - ALLOWED_KEYS}"
    assert len(meta.get("compatibility", "")) <= 500
    assert body.strip()


@pytest.mark.parametrize("path", agent_text_files() + ["README.md"])
def test_relative_links_resolve(path):
    text = (ROOT / path).read_text()
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:", target) or target.startswith("#"):
            continue
        assert (ROOT / path).parent.joinpath(target.split("#")[0]).exists(), f"{path} links to missing {target}"


@pytest.mark.parametrize("skill", SKILLS)
def test_named_scripts_exist(skill):
    texts = [(ROOT / skill / "SKILL.md").read_text()] + [p.read_text() for p in (ROOT / skill).glob("references/*.md")]
    for text in texts:
        for script in re.findall(r"scripts/([\w.-]+\.(?:py|sh|mjs))", text):
            if script == "record.mjs":
                continue  # the user's capture script, not a bundled one
            assert (ROOT / skill / "scripts" / script).exists(), f"{skill} names missing scripts/{script}"


def test_readme_lists_every_skill():
    readme = (ROOT / "README.md").read_text()
    for skill in SKILLS:
        assert f"[`{skill}`]({skill}/SKILL.md)" in readme, f"README skills table is missing {skill}"
        assert re.search(rf"^{re.escape(skill)}/\s", readme, re.M), f"README repo layout is missing {skill}/"
    install = re.search(r"^cp -r (.+) ~/.claude/skills/$", readme, re.M)
    assert install and sorted(install[1].split()) == SKILLS
    for skill in EXTERNAL:
        assert f"`{skill}`" in readme


@pytest.mark.parametrize("skill", sorted(VENDORED))
def test_vendored_skills_keep_their_license(skill):
    assert (ROOT / skill / "LICENSE").read_text().strip()


def test_unslop_body_matches_upstream():
    _, body = frontmatter("unslop")
    assert hashlib.sha256(body.encode()).hexdigest() == UNSLOP_BODY_SHA256


def test_text_budget():
    """Agent-facing text only shrinks on purpose: raise a budget in the same change that needs it."""
    files = agent_text_files()
    assert sorted(BUDGET["files"]) == files, "add or remove entries in tests/text_budget.json"
    over = {path: (ROOT / path).stat().st_size for path in files if (ROOT / path).stat().st_size > BUDGET["files"][path]}
    assert not over, f"over budget (bytes): {over}"
    assert sum((ROOT / path).stat().st_size for path in files) <= BUDGET["total"]


@pytest.mark.parametrize("path", ["AGENTS.md", "README.md"] + [f"{s}/SKILL.md" for s in WRITTEN_HERE] +
                         [str(p.relative_to(ROOT)) for s in WRITTEN_HERE for p in (ROOT / s).glob("references/*.md")])
def test_own_docs_pass_the_tells_lint(path):
    result = subprocess.run([sys.executable, str(ROOT / "unslop/scripts/tells.py"), str(ROOT / path)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


def test_agents_md_keeps_a_repo_checks_section():
    # README tells users to replace this section; eval/harness.py swaps it too.
    assert re.search(r"^## Checks in this repo$", (ROOT / "AGENTS.md").read_text(), re.M)


def test_evidence_directory_is_ignored():
    assert ".artifacts/" in (ROOT / ".gitignore").read_text().split()


@pytest.mark.parametrize("script", sorted(str(p.relative_to(ROOT)) for p in ROOT.glob("*/scripts/**/*")
                                          if p.suffix in (".py", ".sh")))
def test_bundled_scripts_parse(script, tmp_path):
    path = ROOT / script
    if path.suffix == ".py":
        py_compile.compile(str(path), cfile=str(tmp_path / "x.pyc"), doraise=True)
    else:
        subprocess.run(["bash", "-n", str(path)], check=True)
