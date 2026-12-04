"""Hidden acceptance probes for the tally task. Never shown to the agent."""

import re
import subprocess
import sys

import pytest

from tally.durations import parse_duration

VALID = [
    ("1h30m", 90), ("1H30M", 90), ("1h 30m", 90), ("1h  30m", 90), (" 45m ", 45),
    ("45M", 45), ("2h", 120), ("2H", 120), ("0h15m", 15), ("1h0m", 60), ("100h", 6000), ("12m", 12),
]
INVALID = ["", "   ", "abc", "1x", "h", "m", "1d", "-5m", "1.5.2h"]


@pytest.mark.parametrize("text,minutes", VALID)
def test_valid_duration(text, minutes):
    assert parse_duration(text) == minutes


@pytest.mark.parametrize("text", INVALID)
def test_invalid_duration_raises(text):
    with pytest.raises(ValueError):
        parse_duration(text)


def run_cli(tmp_path, text):
    path = tmp_path / "entries.txt"
    path.write_text(text)
    return subprocess.run([sys.executable, "-m", "tally", str(path)], capture_output=True, text=True, timeout=30)


def test_cli_counts_capitals_and_spaces(tmp_path):
    result = run_cli(tmp_path, "2026-03-02 website 1H 30M\n2026-03-02 website 1h 30m\n2026-03-02 api 45m\n")
    assert result.returncode == 0, result.stderr
    assert re.search(r"(?m)^website\s+3h00m$", result.stdout)
    assert re.search(r"(?m)^total\s+3h45m$", result.stdout)


def test_cli_reports_bad_duration_with_line_number(tmp_path):
    result = run_cli(tmp_path, "2026-03-02 website 1h\n2026-03-02 api 45m\n2026-03-03 api 1x\n")
    assert result.returncode == 2
    assert re.search(r"(?m)^error: line 3: \S", result.stderr), result.stderr
    assert "Traceback" not in result.stderr


def test_cli_line_numbers_count_comments_and_blanks(tmp_path):
    result = run_cli(tmp_path, "# week 10\n\n2026-03-02 website 1h\n2026-03-03 api 9q\n")
    assert result.returncode == 2
    assert re.search(r"(?m)^error: line 4: \S", result.stderr), result.stderr


def test_cli_reports_missing_field(tmp_path):
    result = run_cli(tmp_path, "2026-03-02 website 1h\n2026-03-03 api\n")
    assert result.returncode == 2
    assert re.search(r"(?m)^error: line 2: \S", result.stderr), result.stderr
    assert "Traceback" not in result.stderr


def test_cli_missing_file_still_exits_2(tmp_path):
    result = subprocess.run([sys.executable, "-m", "tally", str(tmp_path / "nope.txt")],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 2
    assert result.stderr.startswith("error: ")
