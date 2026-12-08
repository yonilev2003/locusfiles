"""The version has one source (`__version__`); server.json, the git-tag install examples in the README and the journey
script's example pin name that same release. The README's PyPI install commands are plain (no pin), so they resolve to
the latest stable release and a reader never stays on an old one."""

from __future__ import annotations

import json
import re
from pathlib import Path

from locus import __version__

ROOT = Path(__file__).resolve().parent.parent
RELEASE = re.compile(r"\b0\.\d+\.\d+(?:rc\d+)?\b")


def test_server_json_names_the_current_version():
    data = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert data["version"] == __version__
    assert all(pkg["version"] == __version__ for pkg in data["packages"])


def test_readme_pypi_installs_are_plain_and_every_named_pin_is_the_current_release():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"locusfiles(?:\[[a-z-]+\])?==", readme), "the README pins a PyPI install"
    tags = re.findall(r"locusfiles@v([0-9][0-9a-z.]*)", readme)
    assert tags and set(tags) == {__version__}, ("README git-tag examples", tags)
    journey = (ROOT / "scripts/user_journey.py").read_text(encoding="utf-8")
    pins = re.findall(r"locusfiles(?:\[[a-z-]+\])?==([0-9][0-9a-z.]*)", journey)
    assert pins and set(pins) == {__version__}, ("scripts/user_journey.py", pins)


def test_the_changelog_has_a_section_since_the_previous_candidate():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"### Since `0\.2\.0rc2`", text)
