import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "evidence-driven-testing/scripts/pr_evidence.py"
SPEC = importlib.util.spec_from_file_location("pr_evidence", SCRIPT)
PR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PR)


@pytest.mark.parametrize("body", [
    "With the new tests run against the old code: 18 failed, 9 passed. With the fix: 27 passed.",
    "- Before, with the flow edits stashed: 3 failed, 7 passed.\n- After: `pytest -q` gives 13 passed.",
    "**Before.** `pytest -q` exited 1:\n\n```text\nFAILED tests/test_x.py::test_y\n1 failed, 2 passed\n```\n\n"
    "**After.** `pytest -q` exited 0:\n\n```text\n3 passed\n```",
    "Docs only.\n\nNo behavior change.\n",
])
def test_bodies_with_before_and_after_pass(body):
    assert PR.check(body)[0] is True


@pytest.mark.parametrize("body,missing", [
    ("Tests added; all pass.", "a failing before"),
    ("Tests: `python3 -m pytest -q` (13 passed).", "a failing before"),
    ("- Tests cover the policy for all three flows.", "a failing before and a passing after"),
    ("`send_welcome` now calls `deliver()`, with no behavior change. 13 passed.", "a failing before"),
    ("Before the fix the CLI crashed. 2 failed after the change.", "a passing after"),
])
def test_bodies_without_evidence_fail(body, missing):
    ok, reason = PR.check(body)
    assert ok is False and missing in reason


def test_old_file_wording_counts_as_before():
    body = "With the old `invite.py`, 3 of 13 tests fail. With the change, all 13 pass."
    assert PR.check(body)[0] is True


def test_new_tests_and_old_code_wording_counts_as_before():
    assert PR.check("With the new tests and the old code, `pytest` gave 12 failed, 9 passed.\n"
                    "With the fix, `pytest -q` gives 21 passed.")[0] is True


@pytest.mark.parametrize("body", [
    "Before:\n\nFAILED tests/test_x.py::test_x\n3 passed\n",
    "**Before.**\n\n```text\nFAILED tests/test_x.py::test_x\n3 passed\n```\n",
])
def test_passes_inside_the_before_block_are_not_an_after(body):
    assert PR.check(body)[0] is False
    assert PR.check(body + "\nAfter: 4 passed.\n")[0] is True


def test_a_prose_before_line_does_not_swallow_the_after():
    assert PR.check("Before this change, `pytest` failed with 3 failures.\nWith all edits in, 10 passed.")[0] is True
