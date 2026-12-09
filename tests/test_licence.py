"""The licence: Apache-2.0 from 0.2.1. Two things are pinned here.

1. No licence prompt runs. `locus setup` and `locus doctor` ask nothing about the licence, print no licence line, read
   no answer and write no answer file; a `licence-ack` file that 0.2.0 left in the data folder is ignored.
2. The package metadata says Apache-2.0: pyproject.toml, the metadata the build backend writes, and the release check
   that `publish.yml` runs before an upload. LICENSE is the canonical Apache License 2.0 text, unchanged.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import re
import tomllib
import zipfile
from pathlib import Path

import pytest

from locus import cli, licence, mcp_server, support

ROOT = Path(__file__).resolve().parents[1]
# SHA-256 of https://www.apache.org/licenses/LICENSE-2.0.txt (fetched 2026-12-09; 11,358 bytes).
APACHE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
COPYRIGHT = "Copyright 2026 Yonathan Levy"
OLD_QUESTION = re.compile(r"Will you use Locus|for work at a company|commercial", re.I)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# --- 1. no licence prompt runs ----------------------------------------------------------------------------------


class _Tty(io.StringIO):
    """A terminal on stdin and stderr: where 0.2.0 asked its question and 0.2.1 printed its line."""

    def isatty(self) -> bool:
        return True


@pytest.fixture
def stale_ack(monkeypatch, tmp_path):
    from locus.config import get_settings

    data = tmp_path / "data"
    data.mkdir()
    ack = data / "licence-ack"
    ack.write_text("noncommercial 2026-12-05 0.2.0\n")
    monkeypatch.setenv("LOCUS_DATA_DIR", str(data))
    get_settings.cache_clear()
    yield ack
    get_settings.cache_clear()


def test_doctor_asks_nothing_prints_no_licence_line_and_ignores_a_stale_answer_file(stale_ack, capsys, monkeypatch):
    stdin, stderr = _Tty("yes\n"), _Tty()  # "yes" is what 0.2.0 took as "commercial: stop"
    monkeypatch.setattr("sys.stdin", stdin)
    monkeypatch.setattr("sys.stderr", stderr)
    with pytest.raises(SystemExit):
        cli.main(["doctor"])
    out = capsys.readouterr().out + stderr.getvalue()
    assert "Python interpreter" in out
    assert stdin.read() == "yes\n"  # nothing was read from the terminal
    assert not OLD_QUESTION.search(out) and "Licence:" not in out and "locus license" not in out
    assert stale_ack.read_text() == "noncommercial 2026-12-05 0.2.0\n"  # neither read into a decision nor rewritten
    assert sorted(p.name for p in stale_ack.parent.iterdir() if p.name.startswith("licence")) == ["licence-ack"]


def test_the_module_has_no_question_no_notice_and_no_answer_file():
    for name in ("QUESTION", "COMMERCIAL_STOP", "ACK_FILE", "ask_once", "acknowledged", "NOTICE", "print_notice"):
        assert not hasattr(licence, name), name
    source = (ROOT / "src" / "locus" / "licence.py").read_text(encoding="utf-8")
    assert "input(" not in source and "open(" not in source and "write_text" not in source


def test_no_command_calls_into_a_licence_notice():
    source = (ROOT / "src" / "locus" / "cli.py").read_text(encoding="utf-8")
    assert "_licence_notice" not in source and "print_notice" not in source


def test_the_server_instructions_say_nothing_about_commercial_use():
    instructions = mcp_server.mcp.instructions or ""
    assert "commercial" not in instructions.lower() and "/commercial" not in instructions


@pytest.mark.parametrize("command", ["license", "licence"])
def test_the_license_command_states_apache_and_exits_zero(capsys, command):
    with pytest.raises(SystemExit) as exc:
        cli.main([command])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert licence.SHORT in out and "Apache License 2.0 (Apache-2.0)" in out and licence.LICENCE_URL in out
    assert "not legal advice" in out and not re.search(r"noncommercial|PolyForm|cannot be bought", out, re.I)


def test_the_help_article_repeats_the_command_and_is_found_for_licence_questions():
    article = next(a for a in support.load_articles() if a.id == "licence")
    assert licence.SHORT in " ".join(article.body.split())
    assert _stale_licence_sentences(article.body) == []
    for question in ("what licence is Locus under", "can I use Locus at my company", "is Locus open source"):
        results = support.help_index().search(question, limit=3)
        assert results and results[0][0].id == "licence", (question, [a.id for a, _ in results])


# --- what the public texts say ------------------------------------------------------------------------------------

EARLIER = re.compile(r"PolyForm|noncommercial|non-commercial|\bFSL\b|Functional Source", re.I)
HISTORY = re.compile(r"0\.2\.0|0\.1\.|before 0\.2\.1|earlier (version|release)s?")
STALE = re.compile(r"cannot be bought|waitlist|commercial use needs|\bcommercial licen[cs]e|source-available", re.I)


def _stale_licence_sentences(text: str) -> list[str]:
    """Sentences that still describe an earlier licence as current: one that names PolyForm, noncommercial or FSL
    without saying it is about a version before 0.2.1, and any sentence about buying a commercial licence."""
    flat = " ".join(text.split())
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z*`(\[-])|\n", flat)
    return [s for s in sentences if (EARLIER.search(s) and not HISTORY.search(s)) or STALE.search(s)]


@pytest.mark.parametrize(
    "rel",
    [
        "README.md",
        "docs/package/README.md",
        "LICENSE-FAQ.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "AGENTS.md",
        "llms.txt",
    ],
)
def test_no_public_text_describes_an_earlier_licence_as_current(rel):
    assert _stale_licence_sentences(_read(rel)) == [], rel


def test_the_readme_and_the_faq_say_apache_and_keep_earlier_versions_under_their_licence():
    for rel in ("README.md", "LICENSE-FAQ.md", "docs/package/README.md"):
        flat = " ".join(_read(rel).split())
        assert "Apache-2.0" in flat and "0.2.1" in flat, rel
        assert re.search(r"published before 0\.2\.1 (keep|stay)", flat), rel
    faq = " ".join(_read("LICENSE-FAQ.md").split())
    assert "trademark" in faq and "sections 7 and 8" in faq and "not legal advice" in faq
    contributing = " ".join(_read("CONTRIBUTING.md").split())
    assert "Apache-2.0" in contributing and "section 5" in contributing


# --- 2. the package metadata says Apache-2.0 --------------------------------------------------------------------


def test_pyproject_declares_apache_2_0_and_ships_the_licence_files():
    project = tomllib.loads(_read("pyproject.toml"))["project"]
    assert project["license"] == licence.SPDX_ID == "Apache-2.0"
    assert project["license-files"] == [
        "src/locus/LICENSE",
        "src/locus/NOTICE",
        "src/locus/THIRD_PARTY_LICENSES.md",
    ]
    assert not any(c.startswith("License ::") for c in project.get("classifiers", []))  # PEP 639


def test_the_spdx_id_is_valid_for_the_build_tools():
    packaging_licenses = pytest.importorskip("packaging.licenses")
    assert packaging_licenses.canonicalize_license_expression(licence.SPDX_ID) == "Apache-2.0"


def test_the_build_backend_writes_license_expression_apache_2_0(tmp_path, monkeypatch):
    backend = pytest.importorskip("hatchling.build")
    monkeypatch.chdir(ROOT)
    dist_info = backend.prepare_metadata_for_build_wheel(str(tmp_path))
    metadata = (tmp_path / dist_info / "METADATA").read_text(encoding="utf-8")
    assert "License-Expression: Apache-2.0\n" in metadata
    assert "License-File: src/locus/LICENSE\n" in metadata and "License-File: src/locus/NOTICE\n" in metadata
    header = metadata.split("\n\n", 1)[0]  # the fields; the long description (the PyPI page) follows
    assert not re.search(r"^License:", header, re.M) and "PolyForm" not in header


def test_license_is_the_canonical_apache_text_byte_for_byte_in_both_places():
    for rel in ("LICENSE", os.path.join("src", "locus", "LICENSE")):
        raw = (ROOT / rel).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == APACHE_SHA256, rel
        assert b"Apache License\n                           Version 2.0, January 2004" in raw


def test_notice_names_the_copyright_holder_the_licence_and_the_bundled_word_list():
    notice = _read("src/locus/NOTICE")
    flat = " ".join(notice.split())
    assert COPYRIGHT in notice and "Apache License, Version 2.0" in flat
    assert "THIRD_PARTY_LICENSES.md" in notice and "wordlists/LICENSE-bip39-english.txt" in notice
    assert "Pavol Rusnak" in notice
    assert not re.search(r"PolyForm|Required Notice|commercial", notice, re.I)
    assert "Apache License 2.0" in _read("src/locus/THIRD_PARTY_LICENSES.md")


def _release_module():
    spec = importlib.util.spec_from_file_location("check_dist_contents", ROOT / "scripts" / "check_dist_contents.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wheel(tmp_path: Path, *, expression: str, licence_text: str) -> Path:
    path = tmp_path / "locusfiles-0.2.1-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as whl:
        whl.writestr(
            "locusfiles-0.2.1.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: locusfiles\nLicense-Expression: {expression}\n",
        )
        whl.writestr("locusfiles-0.2.1.dist-info/licenses/src/locus/LICENSE", licence_text)
    return path


def test_the_release_check_accepts_apache_and_refuses_the_earlier_licences(tmp_path):
    check = _release_module()
    real = _read("LICENSE")
    assert check.EXPECTED_LICENCE == "Apache-2.0"
    assert check.release_errors(_wheel(tmp_path, expression="Apache-2.0", licence_text=real)) == []
    wrong_id = check.release_errors(_wheel(tmp_path, expression="PolyForm-Noncommercial-1.0.0", licence_text=real))
    assert any("expected 'Apache-2.0'" in e for e in wrong_id)
    polyform = "# PolyForm Noncommercial License 1.0.0\n\nRequired Notice: Copyright 2026 Yonathan Levy\n"
    old = check.release_errors(_wheel(tmp_path, expression="Apache-2.0", licence_text=polyform))
    assert any("not the Apache License 2.0" in e for e in old) and any("PolyForm" in e for e in old)
    edited = real.replace("Version 2.0, January 2004", "Version 2.0, January 2004 (modified)")
    errors = check.release_errors(_wheel(tmp_path, expression="Apache-2.0", licence_text=edited))
    assert any("not the canonical" in e for e in errors)


def test_the_commercial_licence_page_is_gone():
    assert not (ROOT / "COMMERCIAL-LICENSE.md").exists()
