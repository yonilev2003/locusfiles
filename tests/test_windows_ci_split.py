"""The Windows CI split: one list names the test files that fail on Windows today, and every other file is gated.

`.github/windows-known-failing.txt` is the only list. The `test-windows-core` job of ci.yml runs every tests/test_*.py
that is not on it, and blocks; windows-known-failures.yml runs the ones that are, and is advisory. These tests keep the
list honest (each entry is a real test file, sorted, once) and keep the two jobs from drifting apart: the blocking job
cannot be made allowed-to-fail, and neither workflow can swallow a failure with `|| true`. docs/windows-ci.md explains
the split."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / ".github" / "windows-known-failing.txt"
CI = ROOT / ".github" / "workflows" / "ci.yml"
ADVISORY = ROOT / ".github" / "workflows" / "windows-known-failures.yml"


def _known() -> list[str]:
    lines = LIST.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def _jobs(text: str) -> dict[str, str]:
    """job name -> its block, from the `jobs:` section (jobs sit at two spaces of indent)."""
    section = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\s*$", section)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def test_every_entry_of_the_list_is_a_test_file_that_exists_sorted_and_once():
    known = _known()
    assert known, "an empty list means the advisory workflow has nothing to run: delete it and the list instead"
    assert known == sorted(set(known))
    on_disk = {f"tests/{p.name}" for p in (ROOT / "tests").glob("test_*.py")}
    assert set(known) <= on_disk, sorted(set(known) - on_disk)


def test_every_test_file_runs_in_exactly_one_windows_job():
    on_disk = {f"tests/{p.name}" for p in (ROOT / "tests").glob("test_*.py")}
    advisory = set(_known())
    gated = on_disk - advisory  # what the awk in ci.yml selects
    assert gated | advisory == on_disk and not gated & advisory
    assert "tests/test_windows_ci_split.py" in gated  # this file is not exempt either


def test_the_blocking_windows_job_is_not_allowed_to_fail_and_both_read_the_one_list():
    ci = _jobs(CI.read_text(encoding="utf-8"))
    core = ci["test-windows-core"]
    assert "continue-on-error" not in core
    assert re.search(r"(?m)^    runs-on: windows-latest\s*$", core)
    assert "windows-known-failing.txt" in core and "pytest" in core
    advisory = _jobs(ADVISORY.read_text(encoding="utf-8"))["known-failures"]
    assert re.search(r"(?m)^    continue-on-error: true\s*$", advisory)  # job level, never on a step
    assert not re.search(r"(?m)^ {7,}continue-on-error", advisory)
    assert "windows-known-failing.txt" in advisory and "upload-artifact" in advisory


def test_neither_windows_workflow_hides_a_failure():
    for path in (CI, ADVISORY):
        text = path.read_text(encoding="utf-8")
        assert "|| true" not in text and "|| exit 0" not in text, path.name
        assert "test-windows:" not in text, path.name  # the old job that ran everything and was allowed to fail


def test_the_page_that_explains_the_split_exists_and_names_both_workflows():
    page = (ROOT / "docs" / "windows-ci.md").read_text(encoding="utf-8")
    assert "test-windows-core" in page and "windows-known-failures" in page and "windows-known-failing.txt" in page
