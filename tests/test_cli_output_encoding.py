"""The command line keeps printing when stdout cannot encode a character. On Windows, output redirected to a file or a
pipe is written in the code page (cp1255 on a Hebrew system), which has no Cyrillic, no arrows and no emoji: printing a
search result, a file or a path with one of those stopped the command with UnicodeEncodeError. Such a character is now
written as "?"; the encoding itself, and Hebrew in it, are unchanged. `locus serve` (stdout is the MCP protocol) is
left exactly as Python set it up. Offline, HashEmbedder."""

from __future__ import annotations

import io
import json
import sys

import pytest

pytest.importorskip("chromadb")

from locus import cli  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import indexer  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

from .test_cli_json import _wire  # noqa: E402

NAME = "план → 2027.md"  # Cyrillic and an arrow: neither is in cp1255
TEXT = "zebra release plan → Привет, שלום 😀 and the zebra pricing tiers.\n" * 3


@pytest.fixture
def index(tmp_path, monkeypatch):
    settings = Settings(
        data_dir=tmp_path / "data", collection="encoding", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=200, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = (tmp_path / "notes").resolve()
    root.mkdir()
    (root / NAME).write_text(TEXT, encoding="utf-8")
    indexer.index_folder(root, embedder, store, settings, log=lambda _m: None)
    _wire(monkeypatch, embedder, store, settings)
    return root / NAME


def _on_cp1255(*argv: str) -> tuple[int, str, bytes]:
    """Run `locus <argv>` with stdout as Python opens it on a Hebrew Windows system when output is redirected (cp1255,
    strict errors). Set inside the test, not in a fixture: pytest puts its own capture back after fixture setup."""
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1255", errors="strict", newline="\n")
    saved, sys.stdout = sys.stdout, stream
    try:
        with pytest.raises(SystemExit) as stop:
            cli.main(list(argv))
        stream.flush()
    finally:
        sys.stdout = saved
    data = raw.getvalue()
    return stop.value.code, data.decode(stream.encoding, errors="replace"), data


def test_a_cp1255_stdout_without_the_fix_raises():
    stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1255", errors="strict")
    with pytest.raises(UnicodeEncodeError):
        stream.write(NAME)


@pytest.mark.parametrize(
    "argv",
    [("query", "zebra release plan"), ("read", "{path}"), ("sources",)],
    ids=["query", "read", "sources"],
)
def test_text_commands_print_through_a_cp1255_stdout(index, argv):
    code, out, _ = _on_cp1255(*(a.format(path=index) for a in argv))
    assert code == 0, out
    assert "????" in out  # the Cyrillic name or text, one "?" per letter
    if argv[0] != "sources":
        assert "שלום" in out and "zebra" in out  # the encoding is kept, so Hebrew stays Hebrew


def test_json_output_still_switches_to_utf8(index):
    code, _, data = _on_cp1255("read", str(index), "--json")
    payload = json.loads(data.decode("utf-8"))
    assert code == 0 and "Привет" in payload["text"] and "😀" in payload["text"]


def test_serve_leaves_stdout_as_python_set_it_up(monkeypatch):
    seen = {}

    def fake_serve(_args) -> int:
        seen["errors"] = sys.stdout.errors
        return 0

    monkeypatch.setattr(cli, "cmd_serve", fake_serve)
    code, out, _ = _on_cp1255("serve")
    assert code == 0 and out == "" and seen == {"errors": "strict"}
