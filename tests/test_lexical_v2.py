"""Night block 1, E4: the lexical sidecar v2 (path words, name leg, files table, probe, typed errors, reconcile).

Synthetic text only. The sidecar is used only by the opt-in hybrid ranking (tests/test_hybrid.py); tests/test_lexical.py
keeps the prototype's behaviour and its two wiring tests (E5 changed one assertion in each, the docstring check, and
nothing else). Everything here runs on SQLite as it is on the machine, and the capability probe is injected to reach
the paths a build without FTS5 or without trigram would take.
"""

from __future__ import annotations

import os
import sqlite3
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from locus.config import DEFAULT_EXTENSIONS, Settings
from locus.ingest import lexical
from locus.ingest.lexical import (
    MAX_QUERY_TERMS,
    Capabilities,
    LexicalError,
    LexicalIndex,
    LexicalQueryError,
    LexicalSchemaError,
    LexicalUnavailable,
    base_name,
    default_capabilities,
    path_words,
    probe_capabilities,
    top_files,
)
from locus.ingest.store import StoredChunk, _under

HAS_TRIGRAM = default_capabilities().trigram
needs_trigram = pytest.mark.skipif(not HAS_TRIGRAM, reason="this SQLite build has no trigram tokeniser")


def _caps(**changes) -> Capabilities:
    real = default_capabilities()
    values = {
        "sqlite_version": real.sqlite_version,
        "fts5": real.fts5,
        "tokenizers": real.tokenizers,
        "trigram": real.trigram,
    }
    values.update(changes)
    return Capabilities(**values)


def _index(tmp_path: Path, flavour: str = "heb", **kwargs) -> LexicalIndex:
    return LexicalIndex(tmp_path / "c.lexical.sqlite", flavour, **kwargs)


def _add(
    ix: LexicalIndex, path: str, texts: list[str], file_hash: str | None = "h", mtime: float | None = 1.0, root=None
):
    ids = [f"{abs(hash(path)) % 10**8:08d}:{n}" for n in range(len(texts))]
    ix.replace_file(path, ids, texts, file_hash=file_hash, mtime=mtime, root=root)
    return ids


# -- what the SQLite build can do ------------------------------------------------------------------
def test_probe_reports_what_this_build_can_do():
    caps = probe_capabilities()
    assert caps.fts5 and caps.sqlite_version == sqlite3.sqlite_version
    assert {"porter unicode61", "porter unicode61 remove_diacritics 2"} <= set(caps.tokenizers)
    db = sqlite3.connect(":memory:")
    try:
        db.execute("create virtual table x using fts5(a, tokenize='trigram')")
        direct = True
    except sqlite3.OperationalError:
        direct = False
    assert caps.trigram is direct


def test_a_build_without_fts5_is_unavailable_and_creates_nothing(tmp_path):
    with pytest.raises(LexicalUnavailable, match="FTS5"):
        _index(tmp_path, capabilities=_caps(fts5=False, tokenizers=frozenset(), trigram=False))
    assert not list(tmp_path.glob("*"))


def test_a_missing_tokeniser_is_unavailable_not_substituted(tmp_path):
    only_heb = _caps(tokenizers=frozenset({"porter unicode61"}))
    _index(tmp_path, "heb", capabilities=only_heb).close()
    with pytest.raises(LexicalUnavailable, match="remove_diacritics"):
        LexicalIndex(tmp_path / "u.lexical.sqlite", "uni", capabilities=only_heb)
    assert not (tmp_path / "u.lexical.sqlite").exists()


def test_without_trigram_the_name_leg_is_a_substring_scan_and_says_so(tmp_path):
    ix = _index(tmp_path, capabilities=_caps(trigram=False))
    assert ix.name_leg == "substring" and ix.meta()["name_leg"] == "substring"
    _add(ix, "/n/finance/price-ledger.md", ["nothing relevant"])
    _add(ix, "/n/misc/notes.md", ["other"])
    assert [h.path for h in ix.query_names("ledger")] == ["/n/finance/price-ledger.md"]
    ix.close()
    again = LexicalIndex(tmp_path / "c.lexical.sqlite", "heb")  # a trigram-capable build keeps the recorded leg
    assert again.name_leg == "substring"
    again.close()


@needs_trigram
def test_an_index_built_with_trigram_cannot_be_opened_where_trigram_is_missing(tmp_path):
    _index(tmp_path).close()
    with pytest.raises(LexicalUnavailable, match="trigram"):
        _index(tmp_path, capabilities=_caps(trigram=False))


def test_asking_for_trigram_on_a_build_without_it_is_unavailable_and_leaves_no_file(tmp_path):
    with pytest.raises(LexicalUnavailable, match="trigram"):
        _index(tmp_path, capabilities=_caps(trigram=False), name_leg="trigram")
    assert not list(tmp_path.glob("*"))


def test_unknown_name_leg_is_a_value_error(tmp_path):
    with pytest.raises(ValueError):
        _index(tmp_path, name_leg="regex")


# -- the file on disk ------------------------------------------------------------------------------
def _write_v1(path: Path) -> None:
    """A sidecar as the 2026-12 prototype wrote it (schema 1: no files table, one FTS column)."""
    db = sqlite3.connect(str(path))
    db.execute("create table meta(key text primary key, value text)")
    db.execute("create table chunks(rowid integer primary key, chunk_id text unique, path text)")
    db.execute("create virtual table t using fts5(body, tokenize='porter unicode61')")
    db.executemany("insert into meta values (?, ?)", [("flavour", "heb"), ("schema_version", "1")])
    db.execute("insert into chunks(chunk_id, path) values ('a:0', '/n/a.md')")
    db.execute("insert into t(rowid, body) values (1, 'hello')")
    db.commit()
    db.close()


def test_a_schema_one_file_is_detected_and_left_untouched(tmp_path):
    target = tmp_path / "c.lexical.sqlite"
    _write_v1(target)
    before = target.read_bytes()
    with pytest.raises(LexicalSchemaError, match="schema version 1"):
        LexicalIndex(target, "heb")
    assert target.read_bytes() == before  # nothing was migrated, dropped or written


def test_a_foreign_sqlite_file_is_refused_and_left_alone(tmp_path):
    target = tmp_path / "c.lexical.sqlite"
    db = sqlite3.connect(str(target))
    db.execute("create table something_else(x)")
    db.commit()
    db.close()
    with pytest.raises(LexicalSchemaError, match="not a Locus lexical index"):
        LexicalIndex(target, "heb")


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_a_refused_foreign_file_keeps_its_own_mode_and_bytes(tmp_path):
    target = tmp_path / "c.lexical.sqlite"
    db = sqlite3.connect(str(target))
    db.execute("create table something_else(x)")
    db.commit()
    db.close()
    target.chmod(0o644)
    before = target.read_bytes()
    with pytest.raises(LexicalSchemaError):
        LexicalIndex(target, "heb")
    assert (target.stat().st_mode & 0o777) == 0o644 and target.read_bytes() == before
    junk = tmp_path / "junk.sqlite"
    junk.write_bytes(b"not a database" * 20)
    junk.chmod(0o640)
    with pytest.raises(LexicalSchemaError):
        LexicalIndex(junk, "heb")
    assert (junk.stat().st_mode & 0o777) == 0o640


def test_a_file_created_by_a_failed_open_is_removed(tmp_path, monkeypatch):
    monkeypatch.setitem(lexical._TOKENIZER, "heb", "nosuchtokenizer")  # a probe that was wrong about this build
    caps = _caps(tokenizers=frozenset({"nosuchtokenizer"}))
    with pytest.raises(LexicalQueryError):
        _index(tmp_path, capabilities=caps)
    assert not (tmp_path / "c.lexical.sqlite").exists()


def test_a_file_that_is_not_sqlite_is_refused(tmp_path):
    target = tmp_path / "c.lexical.sqlite"
    target.write_bytes(b"this is not a database at all" * 20)
    with pytest.raises(LexicalSchemaError, match="not a readable SQLite file"):
        LexicalIndex(target, "heb")


def test_a_different_tokenisation_is_refused_with_a_typed_runtime_error(tmp_path):
    _index(tmp_path, "heb").close()
    with pytest.raises(LexicalSchemaError, match="tokenisation") as caught:
        _index(tmp_path, "uni")
    assert isinstance(caught.value, RuntimeError) and isinstance(caught.value, LexicalError)


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_the_file_is_private_from_the_moment_it_exists(tmp_path):
    ix = _index(tmp_path)
    assert ix.private and (ix.path.stat().st_mode & 0o077) == 0


# -- path words and file names ---------------------------------------------------------------------
def test_path_words_split_both_separators_and_camel_case():
    assert path_words("notes/work/MyNotes.md") == "notes work My Notes.md"
    assert path_words("C:\\Users\\me\\Docs\\Budget Q3.xlsx") == "C: Users me Docs Budget Q3.xlsx"
    assert path_words("/home/u/proj/docs/a.md", "/home/u/proj") == "docs a.md"
    # a folder boundary, not a string prefix: "projx" is not under "proj", so the whole path is kept
    assert path_words("/home/u/projx/a.md", "/home/u/proj").split() == ["home", "u", "projx", "a.md"]


def test_base_name_takes_the_last_component_whichever_separator():
    assert base_name("/n/finance/Price-Ledger.md") == "price-ledger.md"
    assert base_name("C:\\Users\\me\\Budget Q3.xlsx") == "budget q3.xlsx"
    assert base_name(unicodedata.normalize("NFD", "/n/café.md")) == "café.md"


def test_a_question_that_names_the_file_finds_it_though_the_text_never_does(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/finance/price-ledger.md", ["Row one. Row two. Row three."])
    _add(ix, "/n/misc/other.md", ["Row one about something else entirely"])
    assert top_files(ix.query("price ledger"), 1) == ["/n/finance/price-ledger.md"]
    assert ix.query("price ledger")[0].chunk_index == 0


def test_camel_case_and_windows_paths_are_searchable_by_their_words(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/MeetingNotes.md", ["alpha"])
    _add(ix, "C:\\Users\\me\\Docs\\Budget Q3.xlsx", ["beta"])
    assert top_files(ix.query("meeting notes"), 1) == ["/n/MeetingNotes.md"]
    assert top_files(ix.query("budget"), 1) == ["C:\\Users\\me\\Docs\\Budget Q3.xlsx"]


def test_the_root_keeps_the_folders_above_it_out_of_the_path_words(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/home/alice/work/docs/plan.md", ["x"], root="/home/alice/work")
    assert ix.query("alice") == []
    assert top_files(ix.query("docs plan"), 1) == ["/home/alice/work/docs/plan.md"]


def test_decomposed_and_composed_spellings_find_each_other(tmp_path):
    ix = _index(tmp_path)
    nfd = unicodedata.normalize("NFD", "/n/menu-café.md")
    _add(ix, nfd, [unicodedata.normalize("NFD", "le café est ouvert")])
    assert top_files(ix.query("café"), 1) == [nfd]
    assert top_files(ix.query(unicodedata.normalize("NFD", "café")), 1) == [nfd]
    assert [h.path for h in ix.query_names("café")] == [nfd]


@pytest.mark.parametrize("leg", ["trigram", "substring"])
def test_the_name_leg_matches_inside_names_in_both_modes(tmp_path, leg):
    if leg == "trigram" and not HAS_TRIGRAM:
        pytest.skip("no trigram tokeniser here")
    ix = _index(tmp_path, name_leg=leg)
    _add(ix, "/n/finance/price-ledger.md", ["x"])
    _add(ix, "/n/מצגות/סקירת-רבעון-3.pptx", ["y"])
    _add(ix, "/n/misc/ledgers-old.md", ["z"])
    assert [h.path for h in ix.query_names("ledger")][0] in {"/n/finance/price-ledger.md", "/n/misc/ledgers-old.md"}
    assert {h.path for h in ix.query_names("ledger")} == {"/n/finance/price-ledger.md", "/n/misc/ledgers-old.md"}
    assert [h.path for h in ix.query_names("רבעון")] == ["/n/מצגות/סקירת-רבעון-3.pptx"]
    assert ix.query_names("md") == [] and ix.query_names("the of and") == []  # too short or stop words
    assert [h.path for h in ix.query_names("ledger", path_prefix="/n/finance")] == ["/n/finance/price-ledger.md"]
    assert all(h.score > 0 for h in ix.query_names("ledger"))


# -- path_prefix: the store's `_under`, in SQL -----------------------------------------------------
PREFIX_CASES = [
    ("/n/sub/doc4.md", "/n/sub"),
    ("/n/sub/doc4.md", "/n/sub/"),
    ("/n/subx/doc4.md", "/n/sub"),  # a folder boundary, not a string prefix
    ("/n/sub/doc4.md", "/n/sub/doc4.md"),  # the file itself
    ("/n/sub/doc4.md", "/n/sub/doc4"),
    ("/n/100%/a_b.md", "/n/100%"),  # LIKE wildcards are plain characters
    ("/n/100x/a_b.md", "/n/100%"),
    ("/n/a_b/c.md", "/n/a_b"),
    ("/n/axb/c.md", "/n/a_b"),
    (unicodedata.normalize("NFD", "/n/café/x.md"), unicodedata.normalize("NFC", "/n/café")),
    (unicodedata.normalize("NFC", "/n/café/x.md"), unicodedata.normalize("NFD", "/n/café")),
    ("/n/sub/doc4.md", "/"),
    ("/n/sub/doc4.md", ""),
]


@pytest.mark.parametrize(("path", "prefix"), PREFIX_CASES)
def test_path_prefix_follows_the_store_semantics(tmp_path, path, prefix):
    ix = _index(tmp_path)
    _add(ix, path, ["findable zebra"])
    expected = (not prefix.rstrip("/\\")) or _under(path, prefix)
    assert bool(ix.query("zebra", path_prefix=prefix)) is expected
    assert bool(ix.query_names(os.path.basename(path), path_prefix=prefix)) in {expected, False}


def test_a_prefix_filter_does_not_starve_the_results(tmp_path):
    """The filter runs before the limit: 60 better matches elsewhere do not hide the one inside the folder."""
    ix = _index(tmp_path)
    for n in range(60):
        _add(ix, f"/n/other/f{n}.md", ["zebra zebra zebra zebra"])
    _add(ix, "/n/mine/g.md", ["a long text with one zebra among many other unrelated words here"])
    assert [h.path for h in ix.query("zebra", n=3, path_prefix="/n/mine")] == ["/n/mine/g.md"]


# -- writes: one transaction per file, the files table, no half-written state ----------------------
def _tables(ix: LexicalIndex) -> dict[str, int]:
    db = ix._db
    out = {
        "files": db.execute("select count(*) from files").fetchone()[0],
        "chunks": db.execute("select count(*) from chunks").fetchone()[0],
        "t": db.execute("select count(*) from t").fetchone()[0],
    }
    if ix.name_leg == "trigram":
        out["nm"] = db.execute("select count(*) from nm").fetchone()[0]
    return out


def test_every_table_stays_in_step_through_replace_and_delete(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/a.md", ["one", "two", "three"], file_hash="h1", mtime=10.0)
    _add(ix, "/n/b.md", ["four"], file_hash="h2", mtime=20.0)
    assert _tables(ix)["chunks"] == _tables(ix)["t"] == 4 and ix.count() == 4 and ix.count_files() == 2
    assert ix.files() == {"/n/a.md": ("h1", 10.0), "/n/b.md": ("h2", 20.0)}
    _add(ix, "/n/a.md", ["only one now"], file_hash="h3", mtime=30.0)  # replaced, not appended
    assert ix.count() == 2 and ix.files()["/n/a.md"] == ("h3", 30.0)
    assert ix.delete_path("/n/a.md") == 1 and ix.delete_path("/n/a.md") == 0
    counts = _tables(ix)
    assert counts["files"] == 1 and counts["chunks"] == counts["t"] == 1
    assert counts.get("nm", 1) == 1


def test_chunk_level_upsert_keeps_the_other_chunks_and_the_counts_right(tmp_path):
    ix = _index(tmp_path)
    ids = _add(ix, "/n/a.md", ["alpha text", "beta text"])
    ix.upsert([ids[1]], ["/n/a.md"], ["gamma text"], file_hash="h", mtime=1.0)
    assert ix.count() == 2 and ix.query("alpha")[0].chunk_id == ids[0]
    assert ix.query("beta") == [] and ix.query("gamma")[0].chunk_id == ids[1]
    assert ix._db.execute("select n_chunks from files").fetchone()[0] == 2
    ix.upsert([ids[1]], ["/n/a.md"], ["delta"])  # no hash given: recorded as unknown
    assert ix.files()["/n/a.md"] == (None, None)


def test_duplicate_chunk_ids_are_refused_before_anything_is_written(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/a.md", ["kept"])
    before = _tables(ix)
    with pytest.raises(ValueError, match="distinct"):
        ix.replace_file("/n/b.md", ["x:0", "x:0"], ["one", "two"])
    with pytest.raises(ValueError, match="distinct"):
        ix.upsert(["y:0", "y:0"], ["/n/c.md", "/n/c.md"], ["one", "two"])
    assert _tables(ix) == before


def test_a_failure_in_the_middle_of_a_batch_rolls_the_whole_batch_back(tmp_path):
    ix = _index(tmp_path)
    ids = _add(ix, "/n/keep.md", ["original text"], file_hash="h0", mtime=5.0)
    before, files = _tables(ix), ix.files()
    clash = ids[0]  # a chunk id that belongs to /n/keep.md, offered for a different file: the unique key refuses it
    with pytest.raises(LexicalQueryError):
        ix.replace_files(
            [
                ("/n/new.md", ["n:0"], ["fresh text"], "h1", 6.0, None),
                ("/n/other.md", [clash], ["clashing text"], "h2", 7.0, None),
            ]
        )
    assert _tables(ix) == before and ix.files() == files  # /n/new.md did not survive its neighbour's failure
    assert ix.query("fresh") == [] and ix.query("original")[0].chunk_id == ids[0]


def test_a_damaged_index_raises_instead_of_answering_empty(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/a.md", ["zebra"])
    ix._db.execute("drop table t")
    ix._db.commit()
    with pytest.raises(LexicalQueryError):
        ix.query("zebra")
    with pytest.raises(LexicalQueryError):
        ix.replace_file("/n/b.md", ["b:0"], ["more"])  # a write on a damaged file fails typed, and rolls back
    assert ix.count_files() == 1
    # only "nothing usable to ask" is still an empty list, and it needs no table at all
    assert ix.query("the of and") == []


def test_a_very_long_question_is_cut_not_refused(tmp_path):
    ix = _index(tmp_path)
    _add(ix, "/n/a.md", ["w0 w1 target"])
    question = " ".join(f"w{n}" for n in range(MAX_QUERY_TERMS * 4))
    assert isinstance(ix.query(question), list)
    assert ix.query("target " + question)[0].path == "/n/a.md"  # the first terms are the ones kept


def test_a_bulk_write_is_one_pass_per_file(tmp_path):
    ix = _index(tmp_path)
    texts = [f"chunk {n} about topic{n % 7} and zebra" for n in range(1500)]
    started = time.monotonic()
    _add(ix, "/n/big.md", texts)
    assert ix.count() == 1500
    assert time.monotonic() - started < 60  # a loose guard against a statement per chunk and a commit per statement
    assert len(ix.query("zebra", n=2000)) == 1500


# -- keeping it equal to a vector store ------------------------------------------------------------
@dataclass
class FakeSource:
    """Just enough of a vector store for `reconcile`: files with (hash, mtime) and their chunks."""

    files: dict[str, tuple[str | None, float | None, list[str]]] = field(default_factory=dict)
    reads: list[list[str]] = field(default_factory=list)

    def file_states(self):
        return {p: (h, m) for p, (h, m, _) in self.files.items()}

    def read_chunks(self, paths):
        self.reads.append(list(paths))
        out = []
        for p in paths:
            if p in self.files:
                h, m, texts = self.files[p]
                out += [
                    StoredChunk(f"{abs(hash(p)) % 10**8:08d}:{n}", p, n, t, h, m, "/n") for n, t in enumerate(texts)
                ]
        return out

    def count(self):
        return sum(len(texts) for *_, texts in self.files.values())


def test_reconcile_adds_changes_and_removes_and_a_second_call_does_nothing(tmp_path):
    ix = _index(tmp_path)
    src = FakeSource({"/n/a.md": ("ha", 1.0, ["alpha one", "alpha two"]), "/n/b.md": ("hb", 2.0, ["beta"])})
    assert ix.staleness(src).missing == 2 and not ix.staleness(src).fresh
    first = ix.reconcile(src)
    assert (first.added, first.changed, first.removed, first.unchanged, first.chunks) == (2, 0, 0, 0, 3)
    assert ix.staleness(src).fresh and ix.count() == 3
    again = ix.reconcile(src)
    assert (again.added, again.changed, again.removed, again.unchanged, again.chunks) == (0, 0, 0, 2, 0)
    src.files["/n/a.md"] = ("ha2", 1.5, ["alpha rewritten"])  # changed
    src.files["/n/c.md"] = ("hc", 3.0, ["gamma"])  # added
    del src.files["/n/b.md"]  # gone
    s = ix.staleness(src)
    assert (s.missing, s.changed, s.extra) == (1, 1, 1)
    third = ix.reconcile(src)
    assert (third.added, third.changed, third.removed, third.unchanged) == (1, 1, 1, 0)
    assert ix.staleness(src).fresh and ix.count() == 2
    assert (
        ix.query("beta") == [] and ix.query("rewritten")[0].path == "/n/a.md" and ix.query("gamma")[0].path == "/n/c.md"
    )


def test_reconcile_records_what_it_was_reconciled_with_and_reports_progress(tmp_path):
    ix = _index(tmp_path)
    src = FakeSource({f"/n/f{n}.md": (f"h{n}", float(n), [f"text {n}"]) for n in range(7)})
    seen: list[tuple[int, int]] = []
    ix.reconcile(src, batch_files=3, progress=lambda done, total: seen.append((done, total)))
    assert seen == [(3, 7), (6, 7), (7, 7)] and [len(r) for r in src.reads] == [3, 3, 1]
    meta = ix.meta()
    assert meta["store_chunks"] == "7" and meta["store_files"] == "7" and meta["reconciled_at"].endswith("Z")


def test_a_file_the_store_lost_during_the_read_is_left_for_the_next_call(tmp_path):
    ix = _index(tmp_path)
    src = FakeSource({"/n/a.md": ("ha", 1.0, ["alpha"]), "/n/b.md": ("hb", 2.0, ["beta"])})
    real = src.read_chunks

    def losing(paths):
        src.files.pop("/n/b.md", None)  # b.md vanishes between the state read and the chunk read
        return real(paths)

    src.read_chunks = losing  # type: ignore[method-assign]
    report = ix.reconcile(src)
    assert report.added == 2 and ix.count() == 1 and list(ix.files()) == ["/n/a.md"]
    assert ix.staleness(src).fresh  # the store no longer lists b.md either


def test_an_older_parser_file_with_unknown_mtime_is_redone_once_it_has_one(tmp_path):
    ix = _index(tmp_path)
    src = FakeSource({"/n/a.md": ("ha", None, ["alpha"])})
    ix.reconcile(src)
    assert ix.staleness(src).fresh
    src.files["/n/a.md"] = ("ha", 9.0, ["alpha"])  # the store re-indexed it with the current parser: a time now exists
    assert ix.staleness(src).changed == 1


# -- against a real ChromaStore --------------------------------------------------------------------
chromadb = pytest.importorskip("chromadb")

from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        collection="coll",
        embedder="hash",
        voyage_model="",
        openai_model="",
        local_model="",
        chunk_tokens=100,
        overlap_tokens=10,
        max_file_mb=5,
        extensions=DEFAULT_EXTENSIONS,
    )


def _indexed(tmp_path: Path):
    notes = tmp_path / "notes"
    (notes / "finance").mkdir(parents=True)
    (notes / "finance" / "price-ledger.md").write_text("A table of what we say in public.\n\n" + "Row. " * 400)
    (notes / "zebra.md").write_text("The zebra crossing project was approved in March.")
    (notes / "budget.md").write_text("Quarterly budget review. Marketing spend capped at 3k per month.")
    s = _settings(tmp_path)
    emb = HashEmbedder()
    store = ChromaStore(s.data_dir, s.collection, emb.name)
    index_folder(notes, emb, store, s, log=lambda _: None)
    return notes, s, emb, store


def test_read_chunks_returns_text_in_file_then_chunk_order(tmp_path):
    notes, _, _, store = _indexed(tmp_path)
    paths = sorted(store.file_states())
    ledger = str((notes / "finance" / "price-ledger.md").resolve())
    chunks = store.read_chunks([ledger, "/not/indexed.md", paths[0]])
    assert {c.path for c in chunks} == {ledger, paths[0]} and chunks[0].path == ledger
    mine = [c for c in chunks if c.path == ledger]
    assert [c.chunk_index for c in mine] == list(range(len(mine))) and len(mine) > 1
    assert all(c.text and c.file_hash and c.mtime is not None and c.root for c in mine)
    assert store.read_chunks([]) == [] and store.read_chunks(["/not/indexed.md"]) == []
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_backfill_from_an_existing_index_then_follow_it_through_edits_and_deletions(tmp_path):
    notes, s, emb, store = _indexed(tmp_path)
    ix = LexicalIndex(tmp_path / "coll.lexical.sqlite", "heb")
    assert ix.staleness(store).missing == 3
    report = ix.reconcile(store)
    assert report.added == 3 and report.chunks == store.count() == ix.count()
    assert ix.staleness(store).fresh and ix.files() == store.file_states()
    ledger = str((notes / "finance" / "price-ledger.md").resolve())
    assert top_files(ix.query("price ledger"), 3)[0] == ledger  # named by its path, never by its text
    assert [h.path for h in ix.query_names("ledger")] == [ledger]
    assert top_files(ix.query("zebra crossing approved"), 1)[0].endswith("zebra.md")
    assert {h.chunk_id for h in ix.query("zebra")} <= {c.chunk_id for c in store.read_chunks(list(store.file_states()))}
    time.sleep(0.01)
    (notes / "zebra.md").write_text("The giraffe enclosure was approved in April.")
    (notes / "budget.md").unlink()
    index_folder(notes, emb, store, s, prune=True, log=lambda _: None)
    state = ix.staleness(store)
    assert (state.missing, state.changed, state.extra) == (0, 1, 1)
    ix.reconcile(store)
    assert ix.staleness(store).fresh and ix.count() == store.count()
    assert ix.query("crossing") == [] and ix.query("giraffe")[0].path.endswith("zebra.md")  # the old text is gone
    assert ix.query("zebra")[0].path.endswith("zebra.md")  # the file is still called zebra.md
    assert ix.query("quarterly") == [] and ix.query("budget") == []  # the deleted file left nothing, name included


def test_the_sidecar_is_still_outside_the_engine(tmp_path):
    _, s, _, _ = _indexed(tmp_path)
    assert not list(s.data_dir.glob("*.lexical.sqlite"))  # reading chunks for a backfill writes nothing by itself
    assert lexical.__doc__ and "used only by the opt-in hybrid ranking" in lexical.__doc__
