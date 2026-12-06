"""First use (E1): what an index run leaves out is recorded, and the assistant and the command line are told.

A scanned PDF, a file over the size limit, a file whose content looks like a credential, a symbolic link and a type
Locus does not read used to leave no trace over MCP: a search for the scan's content returned unrelated files at
ordinary scores and nothing said a file had been skipped. The probe folder here has one of each. Offline,
HashEmbedder."""

from __future__ import annotations

import asyncio
import dataclasses
import os

import pytest

pytest.importorskip("chromadb")

from locus import mcp_server as srv  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import not_indexed  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402
from locus.policy import Decision, Policy, matcher_for_folder  # noqa: E402

from .pdf_helpers import write_pdf  # noqa: E402

KEY = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----\n"


def _settings(tmp_path, **changes) -> Settings:
    base = Settings(
        data_dir=tmp_path / "data", collection="first", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=0.002, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    return dataclasses.replace(base, **changes)


class World:
    def __init__(self, tmp_path, monkeypatch, **changes):
        self.settings = _settings(tmp_path, **changes)
        self.embedder = HashEmbedder()
        self.store = ChromaStore(self.settings.data_dir, self.settings.collection, self.embedder.name)
        self.root = (tmp_path / "notes").resolve()
        self.root.mkdir()
        self.log: list[str] = []
        monkeypatch.setattr(srv, "_components", lambda: (self.embedder, self.store, self.settings))
        monkeypatch.setattr(srv, "freshen_for_serve", lambda *a, **k: None)

    def index(self, *, deny_list: bool = False):
        """deny_list: also refuse the names and folders the built-in deny-list refuses, as the command line does."""
        matcher = matcher_for_folder(self.root, Policy(), self.root.parent) if deny_list else None
        return index_folder(self.root, self.embedder, self.store, self.settings, log=self.log.append, matcher=matcher)

    def ledger(self) -> dict:
        return not_indexed.load(self.settings.data_dir)["roots"]


@pytest.fixture()
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def _probe_folder(w: World, tmp_path) -> None:
    (w.root / "plan.md").write_text("The launch review is on Thursday and the budget owner is Dana.")
    write_pdf(w.root / "receipt-scan.pdf", [[], [], []])  # no text layer: what a scan looks like to an extractor
    (w.root / "export.md").write_text("export row about invoices and suppliers\n" * 200)  # over the 0.002 MB limit
    (w.root / "vault.md").write_text(KEY)
    (w.root / "drawing.dwg").write_bytes(b"AC1027" + b"\0" * 50)
    (w.root / "photo.jpg").write_bytes(b"\xff\xd8\xff" + b"\0" * 50)
    outside = tmp_path / "outside.md"
    outside.write_text("outside the folder")
    try:
        os.symlink(outside, w.root / "link.md")
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not available here")


def test_a_run_records_each_kind_of_left_out_file(world, tmp_path):
    _probe_folder(world, tmp_path)
    world.index()
    entry = world.ledger()[str(world.root)]
    files = {os.path.basename(p): e["code"] for p, e in entry["files"].items()}
    assert files == {"receipt-scan.pdf": "scanned_pdf", "vault.md": "refused"}
    assert entry["walk"]["too_large"]["count"] == 1
    assert entry["walk"]["symlink"]["count"] == 1
    assert entry["walk"]["unsupported_type"]["extensions"] == {".dwg": 1, ".jpg": 1}


def test_the_assistant_is_told_over_list_sources_and_search(world, tmp_path):
    _probe_folder(world, tmp_path)
    world.index()
    listing = asyncio.run(srv.locus_list_sources())
    assert "Not searchable (left out of the index at the last run)" in listing.split("\n- ")[0]
    block = listing[listing.index("Left out of the index") :]
    assert "receipt-scan.pdf" in block and "export.md" in block and "link.md" in block and ".dwg 1" in block
    assert "vault.md" not in listing  # a file the safety rules refuse is counted, never named, as for closed folders
    assert listing.index("receipt-scan.pdf", listing.index("Left out of the index")) > listing.index(
        "[Untrusted file content"
    )  # the paths of left-out files come after the notice that marks them as the user's text
    found = asyncio.run(srv.locus_search("how much property tax was paid on the receipt"))
    assert "Not searchable" in found and "1 scanned or image-only PDF" in found
    assert "link" not in found.split("Not searchable")[1]  # a search mentions only what a person expects to search


def test_a_folder_with_nothing_left_out_changes_nothing(world):
    (world.root / "a.md").write_text("alpha note about the zebra release")
    world.index()
    assert not (world.settings.data_dir / not_indexed.LEDGER_NAME).exists()
    assert "Not searchable" not in asyncio.run(srv.locus_list_sources())
    assert "Not searchable" not in asyncio.run(srv.locus_search("zebra"))


def test_a_file_that_becomes_searchable_leaves_the_ledger(world):
    scan = world.root / "scan.pdf"
    write_pdf(scan, [[], []])
    (world.root / "a.md").write_text("alpha note")
    world.index()
    assert [e["code"] for e in world.ledger()[str(world.root)]["files"].values()] == ["scanned_pdf"]
    write_pdf(scan, [["The quarterly budget review covers marketing spend, hiring plans and the launch schedule."]])
    world.index()
    assert world.ledger() == {} and "Not searchable" not in asyncio.run(srv.locus_search("budget"))


def test_scanned_pdfs_have_their_own_line_at_the_end_of_a_run(world):
    write_pdf(world.root / "scan.pdf", [[], []])
    stats = world.index()
    assert stats.skipped_files["scanned_pdf"] == [str(world.root / "scan.pdf")]
    assert any(line.startswith("not indexed, scanned or image-only PDF") for line in world.log)


def test_the_command_line_counts_links_and_unknown_types(world, tmp_path):
    _probe_folder(world, tmp_path)
    world.index()
    assert any("1 symbolic link(s)" in line and "never followed" in line for line in world.log)
    assert any("2 file(s) of a type Locus does not read" in line and ".dwg 1" in line for line in world.log)


def test_a_file_cut_at_the_chunk_limit_is_indexed_in_part_and_said_so(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, max_file_mb=5, max_chunks_per_file=3)
    (w.root / "long.md").write_text("\n\n".join(f"Paragraph {i} about suppliers and invoices. " * 8 for i in range(60)))
    (w.root / "short.md").write_text("A short note about suppliers.")
    w.index()
    assert w.store.count() == 3 + 1  # three chunks of the long file, one of the short one
    assert any("only the first 3 are indexed" in line for line in w.log)
    assert any(line.startswith("indexed only in part") and "long.md" in line for line in w.log)
    assert [e["code"] for e in w.ledger()[str(w.root)]["files"].values()] == ["partly_indexed"]
    w.index()  # nothing changed: the file is not opened again, and the ledger still says it is partial
    assert [e["code"] for e in w.ledger()[str(w.root)]["files"].values()] == ["partly_indexed"]
    assert "1 file indexed only in part" in asyncio.run(srv.locus_list_sources())


def test_no_chunk_limit_when_set_to_zero(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, max_file_mb=5, max_chunks_per_file=0)
    (w.root / "long.md").write_text("\n\n".join(f"Paragraph {i} about suppliers and invoices. " * 8 for i in range(60)))
    w.index()
    assert not any("only the first" in line for line in w.log)
    assert w.ledger() == {}


def test_a_large_file_says_what_it_is_embedding_before_the_wait(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, max_file_mb=5, max_chunks_per_file=0)
    (w.root / "huge.md").write_text("\n\n".join(f"Row {i} about suppliers and invoices. " * 8 for i in range(1800)))
    w.index()
    assert any(line.startswith("embedding ") and "huge.md" in line and "chunks" in line for line in w.log)


def test_the_folder_rules_hide_a_left_out_file_from_the_count():
    ledger = {
        "roots": {
            "/r": {
                "updated_at": "2026-12-06T21:00:00Z",
                "walk": {},
                "files": {
                    "/r/open/scan.pdf": {"code": "scanned_pdf"},
                    "/r/closed/scan.pdf": {"code": "scanned_pdf"},
                },
            }
        }
    }
    shown = not_indexed.summarize(ledger, path_ok=lambda p: "/closed/" not in p, root_exists=lambda _r: True)
    assert shown.items["scanned_pdf"].count == 1 and shown.items["scanned_pdf"].examples == ["/r/open/scan.pdf"]
    scoped = not_indexed.summarize(ledger, scope="/r/closed", root_exists=lambda _r: True)
    assert scoped.items["scanned_pdf"].count == 1
    walk = {"roots": {"/r": {"walk": {"refused": {"count": 2, "examples": ["/r/a-token.md", "/r/closed/b.md"]}}}}}
    kw = {"root_exists": lambda _r: True}
    only_root = lambda p: p == "/r"  # noqa: E731  (the folder rules hide every file below the root)
    assert not_indexed.summarize(walk, path_ok=only_root, **kw).empty
    kept = not_indexed.summarize(walk, path_ok=only_root, refused_ok=lambda p: "/closed/" not in p, **kw)
    assert kept.items["refused"].count == 1  # refused_ok replaces path_ok for the refused files only


def test_a_file_refused_by_its_name_is_counted_over_mcp_and_never_named(world):
    (world.root / "plan.md").write_text("The launch review is on Thursday and the budget owner is Dana.")
    (world.root / "api-token-notes.md").write_text("notes about the service")  # a name the deny-list refuses
    world.index(deny_list=True)
    listing = asyncio.run(srv.locus_list_sources())
    assert "1 file or folder refused by the safety rules" in listing
    assert "api-token-notes" not in listing  # counted, never named, as for every closed folder
    assert "1 file or folder refused by the safety rules" in asyncio.run(srv.locus_search("budget owner"))


def test_a_refused_file_in_a_folder_the_user_closed_is_not_counted(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch)
    (w.root / "closed").mkdir()
    (w.root / "api-token-notes.md").write_text("notes")
    (w.root / "closed" / "api-token-copy.md").write_text("notes")
    (w.root / "plan.md").write_text("The launch review is on Thursday.")
    w.index(deny_list=True)
    assert w.ledger()[str(w.root)]["walk"]["refused"]["count"] == 2

    class Guard:  # the folder rules: a user-closed folder, and the built-in deny-list for a name that looks like a key
        def decision(self, path: str) -> Decision:
            reason = "closed_folder" if "/closed/" in path else "secret_file" if "token" in path else None
            return Decision(allowed=reason is None, reason=reason, profile="trusted")

        def allowed(self, path: str) -> bool:
            return self.decision(path).allowed

    assert srv._left_out(w.settings, Guard()).items["refused"].count == 1


def test_a_root_that_is_gone_is_not_reported():
    ledger = {"roots": {"/gone": {"walk": {"symlink": {"count": 2, "examples": ["/gone/a", "/gone/b"]}}, "files": {}}}}
    assert not_indexed.summarize(ledger, root_exists=lambda _r: False).empty


def test_a_ledger_that_cannot_be_written_never_breaks_the_run(world, monkeypatch):
    (world.root / "scan.pdf").write_bytes(b"x")
    write_pdf(world.root / "scan.pdf", [[], []])
    monkeypatch.setattr(not_indexed, "_save", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    stats = world.index()
    assert stats.pdf_no_text == 1 and not stats.errors


def test_the_help_routing_does_not_take_over_questions_about_files_that_mention_locus():
    """On a corpus that is about Locus itself, a question about what the files say is a file question."""
    for account_tool in (False, True):
        text = " ".join(srv._instructions_text(account_tool=account_tool).split())
        assert "even when those files are about Locus: search them" in text
        assert len(text) <= 4096
    docs = {t.name: " ".join(t.description.split()) for t in asyncio.run(srv.mcp.list_tools())}
    assert "stays here even when they are about Locus" in docs["locus_search"]
    assert "even when they are about Locus (use locus_search)" in docs["locus_help"]
    assert len(docs["locus_search"]) <= 2048
