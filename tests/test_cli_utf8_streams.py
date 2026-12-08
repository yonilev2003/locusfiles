"""Text commands print Hebrew even when stdout is cp1252 (a redirected stdout on Windows). Offline: HashEmbedder."""

from __future__ import annotations

import io
import sys

import pytest

pytest.importorskip("chromadb")

from locus import cli, service  # noqa: E402
from locus import mcp_server as srv  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

from .demo_index import make_settings  # noqa: E402

HEBREW_NAME = "הסכם-שכירות.md"
HEBREW_TEXT = 'הסכם שכירות בין המשכיר לבין השוכרים. דמי השכירות החודשיים הם 6,400 ש"ח והודעה מוקדמת של 60 יום.'


@pytest.fixture
def hebrew_index(tmp_path, monkeypatch):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / HEBREW_NAME).write_text(HEBREW_TEXT, encoding="utf-8")
    settings = make_settings(tmp_path / "data")
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    index_folder(folder, embedder, store, settings, log=lambda _m: None)
    components = (embedder, store, settings)
    monkeypatch.setattr(service, "_open_default", lambda: components)
    monkeypatch.setattr(service, "freshen_for_serve", lambda *a, **k: None)
    monkeypatch.setattr(srv, "_components", lambda: components)
    monkeypatch.setattr(srv, "freshen_for_serve", lambda *a, **k: None)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "_components", lambda _settings: (embedder, store))
    return folder


def _run_under_cp1252(monkeypatch, *argv: str) -> tuple[int, str, str]:
    out_raw, err_raw = io.BytesIO(), io.BytesIO()
    monkeypatch.setattr(
        sys, "stdout", io.TextIOWrapper(out_raw, encoding="cp1252", errors="strict", write_through=True)
    )
    monkeypatch.setattr(
        sys, "stderr", io.TextIOWrapper(err_raw, encoding="cp1252", errors="strict", write_through=True)
    )
    with pytest.raises(SystemExit) as stop:
        cli.main(list(argv))
    return stop.value.code, out_raw.getvalue().decode("utf-8"), err_raw.getvalue().decode("utf-8")


def test_query_prints_hebrew_under_a_cp1252_stdout(hebrew_index, monkeypatch):
    code, out, _err = _run_under_cp1252(monkeypatch, "query", "הודעה מוקדמת של שכירות", "-k", "3")
    assert code == 0
    assert HEBREW_NAME in out and "הסכם שכירות" in out


def test_sources_prints_hebrew_paths_under_a_cp1252_stdout(hebrew_index, monkeypatch):
    code, out, _err = _run_under_cp1252(monkeypatch, "sources")
    assert code == 0
    assert HEBREW_NAME in out


def test_the_utf8_helper_survives_a_stream_that_cannot_be_reconfigured(monkeypatch):
    class Locked(io.StringIO):
        def reconfigure(self, **_kw):
            raise ValueError("cannot reconfigure")

    monkeypatch.setattr(sys, "stdout", Locked())
    monkeypatch.setattr(sys, "stderr", io.StringIO())  # a stream without reconfigure at all
    cli._utf8_text_streams()  # must not raise
