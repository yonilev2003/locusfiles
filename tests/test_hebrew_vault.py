"""A Hebrew vault, end to end (task P3): Hebrew file, folder and data-folder names with spaces; CRLF; UTF-8 with a
byte-order mark; UTF-16 with and without one; cp1255. The same steps the per-OS journey runs (scripts/journey_hebrew.py,
called by scripts/user_journey.py) are run here against the offline test embedder, with PYTHONIOENCODING=cp1252
standing in for the piped stdout of a Windows machine with a Western code page. Offline: HashEmbedder.

What is pinned: every file of the vault is written in the encoding it claims (so a test cannot pass on a file that is
really plain UTF-8); every file decodes to the text it was written as; indexing into a Hebrew-named data folder reports
no error and one indexed file per vault file; the right Hebrew file comes first for its own question, through the
command line (text and JSON) and through `locus serve` over raw stdio with Hebrew sent as UTF-8; the chunk text and the
file read-back arrive without a replacement character; `path_prefix` can name a Hebrew folder. The mutant at the end
shows the steps are not vacuous: with the stdout repair switched off, the Hebrew text-mode step fails.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from mcp.client.stdio import get_default_environment  # noqa: E402

import locus  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.parsers import parse_file  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import journey_hebrew as jh  # noqa: E402

CLI = [sys.executable, "-c", "import sys; from locus.cli import main; sys.exit(main())"]
CLI_WITHOUT_THE_STDOUT_REPAIR = [
    sys.executable,
    "-c",
    "import sys, locus.cli as c; c._utf8_text_streams = lambda: None; sys.exit(c.main())",
]


def child_env() -> dict[str, str]:
    """The SDK's minimal environment plus the pins every child shares, and the stdout of a Windows pipe."""
    return get_default_environment() | {
        "PYTHONPATH": str(Path(locus.__file__).resolve().parents[1]),  # this checkout's engine, not an installed one
        "LOCUS_EMBEDDER": "hash",
        "LOCUS_ALLOW_TEST_EMBEDDER": "1",
        "HF_HUB_OFFLINE": "1",
        "PYTHONIOENCODING": "cp1252",
    }


def settings_for(data_dir: Path) -> Settings:
    return Settings(
        data_dir=data_dir, collection="hebrew-vault", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=400, overlap_tokens=50, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip


def run_the_steps(cmd: list[str], work: Path) -> dict[str, tuple[bool, str]]:
    results: dict[str, tuple[bool, str]] = {}

    def record(name: str, ok: bool, detail: str, started: float) -> bool:
        results[name] = (ok, detail)
        return ok

    jh.run_steps(cmd, child_env(), work, record, timeout=300)
    return results


# --- the vault is what it says it is ------------------------------------------------------------------------------


def test_each_file_is_written_in_the_encoding_it_names(tmp_path: Path):
    folder = tmp_path / jh.VAULT_NAME
    paths = jh.build(folder)
    assert len(paths) == len(jh.ITEMS) == len({i.relpath for i in jh.ITEMS})
    assert " " in jh.VAULT_NAME and any("א" <= c <= "ת" for c in jh.VAULT_NAME)
    for item, path in zip(jh.ITEMS, paths, strict=True):
        raw = path.read_bytes()
        assert path.name == item.name and path.is_relative_to(folder)
        crlf = b"\r\x00\n\x00" if item.encoding == "utf-16-le" else b"\r\n"
        assert (crlf in raw) == (item.newline == "\r\n"), item.name
        if item.encoding == "utf-8":
            assert raw.startswith(b"\xef\xbb\xbf") == item.bom, item.name
            raw.decode("utf-8")
        elif item.encoding == "utf-16-le":
            assert raw.startswith(b"\xff\xfe") == item.bom, item.name
            assert b"\x00" in raw  # UTF-16 of Latin punctuation and spaces
        else:
            assert item.encoding == "cp1255"
            with pytest.raises(UnicodeDecodeError):
                raw.decode("utf-8")
            assert raw.decode("cp1255").replace("\r\n", "\n") == item.text
    names = {i.name for i in jh.ITEMS}
    assert any(" " in n for n in names) and any(not n.isascii() for n in names)  # spaces; Hebrew
    assert {i.encoding for i in jh.ITEMS} == {"utf-8", "utf-16-le", "cp1255"}
    assert {(i.encoding, i.bom) for i in jh.ITEMS} >= {("utf-8", True), ("utf-16-le", True), ("utf-16-le", False)}


def test_every_file_decodes_to_the_text_it_was_written_as(tmp_path: Path):
    paths = jh.build(tmp_path / jh.VAULT_NAME)
    for item, path in zip(jh.ITEMS, paths, strict=True):
        got = parse_file(path)
        assert got is not None, f"{item.name} ({item.variant}) was not read"
        assert got.replace("\r\n", "\n") == item.text, item.name
        assert "�" not in got and not got.startswith("﻿"), item.name


# --- indexed and asked in-process: a Hebrew-named data folder, the store, the hits ------------------------------------


def test_the_vault_is_indexed_into_a_hebrew_named_data_folder_and_each_question_finds_its_file(tmp_path: Path):
    folder = tmp_path / jh.VAULT_NAME
    jh.build(folder)
    data = tmp_path / jh.DATA_NAME
    settings = settings_for(data)
    embedder = HashEmbedder()
    store = ChromaStore(data, settings.collection, embedder.name)
    stats = index_folder(folder, embedder, store, settings, log=lambda _m: None)
    assert stats.errors == [] and stats.files_indexed == len(jh.ITEMS)
    assert data.exists() and any(data.iterdir())  # the index really is in the Hebrew-named folder
    assert sorted(Path(p).name for p in store.list_paths()) == sorted(i.name for i in jh.ITEMS)
    for item in jh.ITEMS:
        hits = store.query(embedder.embed_query(item.query), k=3)
        assert hits and hits[0].path.endswith(item.name), (item.name, [h.path for h in hits])
        assert item.marker in hits[0].text and "�" not in hits[0].text, item.name


# --- the journey steps, as the per-OS journey runs them -----------------------------------------------------------


def test_the_journey_steps_pass_with_a_cp1252_stdout_and_a_hebrew_named_data_folder(tmp_path: Path):
    results = run_the_steps(CLI, tmp_path)
    failed = {name: detail for name, (ok, detail) in results.items() if not ok}
    assert not failed, failed
    assert len(results) >= 10  # a step that stops being recorded would otherwise go unnoticed
    for name in (
        "hebrew: index the vault into a Hebrew-named data folder",
        "hebrew: ask in Hebrew, text mode, piped stdout",
        "hebrew: ask as JSON, the right Hebrew file first",
        "hebrew: mcp search puts each file first",
        "hebrew: mcp chunk text arrives intact (UTF-8, no U+FFFD)",
        "hebrew: mcp read_file returns each file as written",
        "hebrew: mcp path_prefix names a Hebrew folder",
    ):
        assert name in results, name
    assert (tmp_path / jh.DATA_NAME).is_dir()


def test_the_steps_are_not_vacuous_the_hebrew_text_mode_step_fails_without_the_stdout_repair(tmp_path: Path):
    results = run_the_steps(CLI_WITHOUT_THE_STDOUT_REPAIR, tmp_path)
    ok, detail = results["hebrew: ask in Hebrew, text mode, piped stdout"]
    assert not ok, "a cp1252 stdout must break a Hebrew text-mode query when the repair is off"
    assert "exit 1" in detail
    assert results["hebrew: ask as JSON, the right Hebrew file first"][0]  # JSON is already repaired
