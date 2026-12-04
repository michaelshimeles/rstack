import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "unslop/scripts/tells.py"
SPEC = importlib.util.spec_from_file_location("tells", SCRIPT)
TELLS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TELLS)


def names(text):
    return [name for _, name, _ in TELLS.scan(text)]


@pytest.mark.parametrize("text,pattern", [
    ("The fix — finally — works.", "dash (13)"),
    ("It works -- mostly.", "dash (13)"),
    ("She said “done”.", "curly quote (19)"),
    ("## How We Fixed The Parser", "title case heading (17)"),
    ("## ✅ Done", "decorative emoji (18)"),
    ("- **Performance:** Performance improved.", "bold-label bullet (16)"),
    ("I hope this helps!", "chatbot phrase (20)"),
    ("We did it in order to ship.", "filler (23)"),
    ("This change serves as the base.", "fancy 'is' (8)"),
    ("Let's delve into the logs.", "AI vocabulary (7)"),
    ("It works. Additionally, it is fast.", "AI vocabulary (7)"),
    ("We leverage the cache.", "plain word (31)"),
    ("It is not just faster, but safer.", "not just X but Y (9)"),
])
def test_flags_each_mechanical_pattern(text, pattern):
    assert pattern in names(text)


def test_plain_text_code_and_links_pass():
    text = (
        "## How the parser handles units\n\n"
        "Durations like `1h — 30m` now parse. Ran `python3 -m pytest -q`: 35 passed.\n"
        "- **Tests.** Added three cases for capitals.\n"
        "See https://example.com/in-order-to for the issue.\n"
        "```\nfoo — bar, I hope this helps\n```\n"
        "## API changes for CLI users\n"
    )
    assert TELLS.scan(text) == []


def test_exit_code(tmp_path, capsys):
    clean, slop = tmp_path / "clean.md", tmp_path / "slop.md"
    clean.write_text("Fixed the parser. Tests pass.\n")
    slop.write_text("Fixed it — hope it helps.\n")
    assert TELLS.main([str(clean)]) == 0
    assert TELLS.main([str(slop)]) == 1
    assert "slop.md:1: [dash (13)]" in capsys.readouterr().out
