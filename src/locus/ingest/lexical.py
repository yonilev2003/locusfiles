"""Local lexical (BM25) sidecar, version 2: used only by the opt-in hybrid ranking (`locus/hybrid.py`).

A SQLite FTS5 index next to the vector index (`<data_dir>/<collection>.lexical.sqlite`) with three parts:

  * a chunk leg: BM25 over the chunk text and, in a second column, the words of the file's path (folders, base
    name and extension, split on both `/` and `\\`, camelCase split), so a question that names a file finds it
    even when the chunks never say the name;
  * a name leg: words matched inside base file names, by an FTS5 trigram index (substring match) or, where the
    SQLite build has no trigram tokenizer, by a plain substring scan; the choice is made when the file is created
    and recorded in it;
  * a `files` table (path, content hash, modified time) so the sidecar can be compared with the vector store,
    rebuilt from it (`reconcile`) and checked for staleness (`staleness`), plus `rrf_fuse` to combine rankings.

SQLite and FTS5 ship with Python, so this adds no dependency, no model and almost no memory. What the SQLite build
can do is probed once (`probe_capabilities`, injectable for tests); a build without FTS5, or without the exact
tokeniser a flavour needs, raises `LexicalUnavailable` instead of degrading silently, and every other failure is a
typed `LexicalError`. Only "no usable term" and "no match" give an empty list.

Two tokenisations, fixed in advance by the 2026-10-25 retrieval experiment and reproduced here unchanged:
  `uni`  SQLite's `porter unicode61` on the lower-cased text.
  `heb`  Hebrew-aware: niqqud removed, final letters normalised, and for words of four or more letters an extra
         token with a leading prefix letter (ו ב ל כ מ ה ש) or two-letter prefix (וה שה מה לה בה כש וב ול ומ וכ)
         stripped, so "בשולחן" is found by "שולחן". The same function builds the index text and the query terms.
Text, names and queries are put in Unicode NFC first (macOS can hand over a file name decomposed).

Used by one thing: the opt-in hybrid ranking (`locus/hybrid.py`, `LOCUS_SEARCH_MODE=hybrid` or `locus query --mode
hybrid`), which builds the sidecar from the vector store with `reconcile` on first use and keeps it equal to the store.
`index_file`, `locus index`, `locus watch` and the default `locus_search` neither add to it nor read it, with or without
`LOCUS_LEXICAL`, and a default search or index never imports this module (a test pins both). The one exception is
removal: when the vector store forgets a file or replaces its chunks, `ChromaStore.delete_path` removes that file's rows
here too, best effort, and only if the sidecar file already exists. `lexical_enabled()` and `open_if_enabled()` (the
older `LOCUS_LEXICAL` switch) remain for callers that want them; the engine calls neither.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:  # the store is only a type here: this module imports nothing from the engine
    from .store import StoredChunk

LEXICAL_ENV = "LOCUS_LEXICAL"
FLAVOURS = ("uni", "heb")
SCHEMA_VERSION = "2"
RRF_K = 60
NAME_LEGS = ("trigram", "substring")
MAX_QUERY_TERMS = 64  # a longer question is cut here; far more distinct terms than any question has
_SQL_BATCH = 400  # ids per `in (...)` list: under SQLite's old 999-variable limit with room to spare

_TOKENIZER = {"uni": "porter unicode61 remove_diacritics 2", "heb": "porter unicode61"}

NIQQUD = re.compile(r"[֑-ׇ]")
FINAL = str.maketrans("ךםןףץ", "כמנפצ")
PREF1 = set("ובלכמהש")
PREF2 = {"וה", "שה", "מה", "לה", "בה", "כש", "וב", "ול", "ומ", "וכ"}
STOP = set(
    (
        "a an the of in on at to for and or is are was were be by with from as that this it its what which who "
        "how many much does do did "
        "של את על עם או גם לא כי זה זו הוא היא הם אתה אני מה מי איך כמה איזה איזו אילו האם יש אין היה היו "
        "בין לפי מן אל"
    ).split()
)

_SEPARATORS = re.compile(r"[\\/]")  # a Windows path can reach a Linux or macOS machine, and the reverse
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


# -- errors --------------------------------------------------------------------------------------
class LexicalError(Exception):
    """Base of every failure this module reports; none is swallowed into an empty result."""


class LexicalUnavailable(LexicalError):
    """This SQLite build cannot run the lexical sidecar (no FTS5, a missing tokeniser, or an index that needs the
    trigram tokeniser this build lacks). Nothing was created or changed."""


class LexicalSchemaError(LexicalError, RuntimeError):
    """The file on disk is not a version-2 sidecar built with the requested tokenisation (an older schema, another
    flavour, or not a sidecar at all). It is derived data: delete it and `reconcile` from the vector store."""


class LexicalQueryError(LexicalError):
    """SQLite refused a read or a write on a well-formed sidecar (a damaged file, a locked database)."""


# -- what this SQLite build can do ---------------------------------------------------------------
@dataclass(frozen=True)
class Capabilities:
    sqlite_version: str
    fts5: bool
    tokenizers: frozenset[str]  # the exact `tokenize=` strings above that created a working table here
    trigram: bool  # the trigram tokeniser works and matches a substring


def probe_capabilities(connect: Callable[[str], sqlite3.Connection] = sqlite3.connect) -> Capabilities:
    """Try, in a throw-away in-memory database, what the sidecar needs: FTS5, each flavour's exact tokeniser string and
    the trigram tokeniser (with a substring match, not only a successful create)."""
    db = connect(":memory:")
    try:
        version = str(db.execute("select sqlite_version()").fetchone()[0])
        try:
            db.execute("create virtual table probe_base using fts5(x)")
        except sqlite3.OperationalError:
            return Capabilities(version, False, frozenset(), False)
        working: set[str] = set()
        for tokenizer in _TOKENIZER.values():
            try:
                db.execute(f"create virtual table probe_{len(working)} using fts5(x, tokenize='{tokenizer}')")
                working.add(tokenizer)
            except sqlite3.OperationalError:
                continue
        trigram = False
        try:
            db.execute("create virtual table probe_tri using fts5(x, tokenize='trigram')")
            db.execute("insert into probe_tri(x) values ('price-ledger.md')")
            trigram = db.execute("select count(*) from probe_tri where probe_tri match '\"ledger\"'").fetchone()[0] == 1
        except sqlite3.OperationalError:
            trigram = False
        return Capabilities(version, True, frozenset(working), trigram)
    finally:
        db.close()


@lru_cache(maxsize=1)
def default_capabilities() -> Capabilities:
    """`probe_capabilities()` for this process, run once."""
    return probe_capabilities()


# -- opt-in and location -------------------------------------------------------------------------
def lexical_enabled(env: dict[str, str] | None = None) -> bool:
    """True when the user opted in with LOCUS_LEXICAL=1 (also true/yes/on). Off by default."""
    value = (os.environ if env is None else env).get(LEXICAL_ENV, "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


def lexical_path(data_dir: Path, collection: str) -> Path:
    return Path(data_dir).expanduser() / f"{collection}.lexical.sqlite"


# -- tokenisation (frozen) -----------------------------------------------------------------------
def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


def heb_tokens(text: str) -> list[str]:
    """Words of *text* with niqqud removed and final letters normalised; a Hebrew word also yields its
    prefix-stripped form (see the module docstring)."""
    out: list[str] = []
    # Niqqud comes off the whole text first: the word splitter treats a combining mark as a separator, so
    # stripping it per word (as the 2026-10-25 experiment script did) left a pointed word in pieces.
    for w in words(NIQQUD.sub("", text)):
        w = w.translate(FINAL)
        out.append(w)
        if re.match(r"[א-ת]", w):
            if len(w) > 3 and w[0] in PREF1:
                out.append(w[1:])
            if len(w) > 4 and w[:2] in PREF2:
                out.append(w[2:])
    return out


def query_terms(text: str, flavour: str) -> list[str]:
    """The distinct query terms of *text* for *flavour*: stop words and one-letter tokens dropped."""
    tokens = heb_tokens(text) if flavour == "heb" else words(text)
    seen: set[str] = set()
    out: list[str] = []
    for t in tokens:
        if t in STOP or len(t) < 2 or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


# -- paths ---------------------------------------------------------------------------------------
def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def base_name(path: str) -> str:
    """The last component of *path*, whichever separator it uses, in NFC and lower case."""
    return _SEPARATORS.split(_nfc(path))[-1].lower()


def _relative(path: str, root: str | None) -> str:
    """*path* in NFC, relative to *root* when it lies under it (the store's folder boundary), else unchanged."""
    p = _nfc(path)
    if root:
        r = _nfc(root).rstrip("/\\")
        if r and p.startswith(r + os.sep):
            return p[len(r) + 1 :]
    return p


def path_words(path: str, root: str | None = None) -> str:
    """The words of a path as one string: separators and camelCase boundaries become spaces ("notes/work/MyNotes.md"
    gives "notes work My Notes.md"). Relative to *root* when it is known, so the folders above it stay out."""
    return _SEPARATORS.sub(" ", _CAMEL.sub(" ", _relative(path, root)))


def _scope(prefix: str | None, column: str) -> tuple[str, tuple[object, ...]]:
    """An SQL condition and its parameters for "the file is *prefix* or inside it", with the semantics of the vector
    store's `_under`: NFC, a trailing separator ignored, a real folder boundary (a prefix of '/n/sub' does not match
    '/n/subx/a'), no LIKE and so nothing to escape. An empty prefix selects everything."""
    p = _nfc(prefix).rstrip("/\\") if prefix else ""
    if not p:
        return "", ()
    return f" and ({column} = ? or substr({column}, 1, ?) = ?)", (p, len(p) + 1, p + os.sep)


# -- results -------------------------------------------------------------------------------------
@dataclass(frozen=True)
class LexicalHit:
    chunk_id: str
    path: str
    score: float  # higher is better (the negated FTS5 bm25())
    chunk_index: int | None = None


@dataclass(frozen=True)
class NameHit:
    path: str
    score: float  # higher is better


@dataclass(frozen=True)
class Staleness:
    """How a sidecar differs from a vector store, by file (content hash and modified time)."""

    missing: int  # files the store has and the sidecar lacks
    changed: int  # files whose hash or modified time differ
    extra: int  # files the sidecar has and the store no longer does

    @property
    def fresh(self) -> bool:
        return not (self.missing or self.changed or self.extra)


@dataclass(frozen=True)
class ReconcileReport:
    added: int
    changed: int
    removed: int
    unchanged: int
    chunks: int  # chunks written by this call
    seconds: float


class ChunkSource(Protocol):
    """What `reconcile` needs from a vector store (`ChromaStore` has all three)."""

    def file_states(self) -> dict[str, tuple[str | None, float | None]]: ...

    def read_chunks(self, paths: Sequence[str]) -> list[StoredChunk]: ...

    def count(self) -> int: ...


def top_files(hits: Iterable[LexicalHit | NameHit], n: int = 3) -> list[str]:
    """The first *n* distinct files of *hits* (best first), so a chunk ranking reads as a file ranking."""
    out: list[str] = []
    for hit in hits:
        if hit.path not in out:
            out.append(hit.path)
            if len(out) == n:
                break
    return out


# -- the index -----------------------------------------------------------------------------------
class LexicalIndex:
    """An FTS5 BM25 index of chunk text and path words keyed by the chunk ids the vector store uses."""

    def __init__(
        self,
        path: Path,
        flavour: str = "heb",
        capabilities: Capabilities | None = None,
        name_leg: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        if flavour not in FLAVOURS:
            raise ValueError(f"flavour must be one of {FLAVOURS}, not {flavour!r}")
        if name_leg is not None and name_leg not in NAME_LEGS:
            raise ValueError(f"name_leg must be one of {NAME_LEGS}, not {name_leg!r}")
        caps = capabilities if capabilities is not None else default_capabilities()
        if not caps.fts5:
            raise LexicalUnavailable(f"SQLite {caps.sqlite_version} was built without FTS5; the lexical index needs it")
        tokenizer = _TOKENIZER[flavour]
        if tokenizer not in caps.tokenizers:
            raise LexicalUnavailable(
                f"SQLite {caps.sqlite_version} cannot create an FTS5 table with tokenize='{tokenizer}', "
                f"which the {flavour!r} tokenisation needs (it is fixed, not substituted)"
            )
        if name_leg == "trigram" and not caps.trigram:
            raise LexicalUnavailable(
                f"SQLite {caps.sqlite_version} has no working trigram tokeniser"
            )  # before any file
        self.path = Path(path)
        created = self._create_private_file()
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=timeout)
        try:
            with self._lock:
                self.name_leg = self._open_schema(flavour, tokenizer, caps, name_leg)
        except BaseException:
            self._db.close()
            if created:  # this call made the file and it did not become an index: leave nothing behind
                self.path.unlink(missing_ok=True)
            raise
        self.flavour = flavour
        # Only now that the file is known to be ours: a foreign file that was refused keeps its own mode.
        self.private = self._make_private()

    def _create_private_file(self) -> bool:
        """Create the file with mode 0600 when it does not exist (True), so it is never readable by others, not even for
        the moment before a chmod. An existing file is left exactly as it is until it has been recognised as ours."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
        except FileExistsError:
            return False
        return True

    def _make_private(self) -> bool:
        """Mode 0600 on our own file. False when the platform or the folder would not allow it (the caller can look at
        `private`); the file's content is derived chunk text, so it is as private as the index."""
        try:
            os.chmod(self.path, 0o600)
            return True
        except OSError:
            return False

    def _open_schema(self, flavour: str, tokenizer: str, caps: Capabilities, name_leg: str | None) -> str:
        db = self._db
        try:
            has_meta = db.execute("select 1 from sqlite_master where type = 'table' and name = 'meta'").fetchone()
        except sqlite3.DatabaseError as exc:
            raise LexicalSchemaError(f"{self.path.name} is not a readable SQLite file ({exc}): delete it") from exc
        if not has_meta:
            if db.execute("select 1 from sqlite_master limit 1").fetchone():
                raise LexicalSchemaError(
                    f"{self.path.name} is a SQLite file but not a Locus lexical index: leave it alone"
                )
            leg = name_leg or ("trigram" if caps.trigram else "substring")
            if leg == "trigram" and not caps.trigram:
                raise LexicalUnavailable(f"SQLite {caps.sqlite_version} has no working trigram tokeniser")
            self._create(flavour, tokenizer, leg)
            return leg
        version = self._meta("schema_version")
        if version != SCHEMA_VERSION:
            raise LexicalSchemaError(
                f"{self.path.name} has schema version {version}, this Locus writes {SCHEMA_VERSION}: "
                "delete it and rebuild it from the vector store (it holds nothing the index does not)"
            )
        recorded = self._meta("flavour")
        if recorded != flavour:
            raise LexicalSchemaError(
                f"{self.path.name} was built with the {recorded!r} tokenisation, not {flavour!r}: "
                "delete it and rebuild (the tokenisation is fixed when the index is created)."
            )
        leg = self._meta("name_leg") or "substring"
        if leg == "trigram" and not caps.trigram:
            raise LexicalUnavailable(
                f"{self.path.name} was built with a trigram name index, which SQLite {caps.sqlite_version} here "
                "cannot open: use a build with the trigram tokeniser, or delete the file and rebuild it here"
            )
        if name_leg is not None and name_leg != leg:
            raise LexicalSchemaError(
                f"{self.path.name} was built with the {leg!r} name leg, not {name_leg!r}: delete it"
            )
        return leg

    def _create(self, flavour: str, tokenizer: str, name_leg: str) -> None:
        with _Transaction(self._db, self.path.name):
            self._db.execute("create table meta(key text primary key, value text)")
            self._db.execute(
                "create table files(id integer primary key, path text not null unique, path_nfc text not null, "
                "name_lc text not null, root text, file_hash text, mtime real, n_chunks integer not null default 0)"
            )
            self._db.execute(
                "create table chunks(rowid integer primary key, chunk_id text not null unique, "
                "file_id integer not null, chunk_index integer)"
            )
            self._db.execute("create index chunks_file on chunks(file_id)")
            self._db.execute(f"create virtual table t using fts5(body, name_path, tokenize='{tokenizer}')")
            if name_leg == "trigram":
                self._db.execute("create virtual table nm using fts5(name, tokenize='trigram')")
            self._db.executemany(
                "insert into meta(key, value) values (?, ?)",
                [
                    ("schema_version", SCHEMA_VERSION),
                    ("flavour", flavour),
                    ("tokenizer", tokenizer),
                    ("name_leg", name_leg),
                ],
            )

    def _meta(self, key: str) -> str | None:
        row = self._db.execute("select value from meta where key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, **values: object) -> None:
        self._db.executemany(
            "insert or replace into meta(key, value) values (?, ?)", [(k, str(v)) for k, v in values.items()]
        )

    def meta(self) -> dict[str, str]:
        """The recorded facts about this sidecar (schema, flavour, name leg, what it was last reconciled with)."""
        with self._lock:
            try:
                return {k: v for k, v in self._db.execute("select key, value from meta")}
            except sqlite3.DatabaseError as exc:
                raise LexicalQueryError(f"cannot read {self.path.name}: {exc}") from exc

    # -- text forms -------------------------------------------------------------------------------
    def _body(self, text: str) -> str:
        text = _nfc(text)
        return " ".join(heb_tokens(text)) if self.flavour == "heb" else text.lower()

    def _path_tokens(self, path: str, root: str | None) -> str:
        text = path_words(path, root)
        return " ".join(heb_tokens(text)) if self.flavour == "heb" else " ".join(words(text))

    # -- writes -----------------------------------------------------------------------------------
    def upsert(
        self,
        chunk_ids: Sequence[str],
        paths: Sequence[str],
        texts: Sequence[str],
        *,
        file_hash: str | None = None,
        mtime: float | None = None,
        root: str | None = None,
    ) -> None:
        """Insert or replace chunks; a chunk id already present is overwritten, never duplicated. The other chunks of
        a file are left alone. *file_hash* and *mtime* are recorded for every file named (None records "unknown", which
        `reconcile` treats as changed): pass the vector store's values, or use `replace_file`."""
        if not (len(chunk_ids) == len(paths) == len(texts)):
            raise ValueError("chunk_ids, paths and texts must have the same length")
        if len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("chunk_ids must be distinct")
        by_path: dict[str, list[tuple[str, str]]] = {}
        for cid, path, text in zip(chunk_ids, paths, texts, strict=True):
            by_path.setdefault(path, []).append((cid, text))
        with self._lock, self._guard():
            self._remove_chunk_ids(list(chunk_ids))
            for path, items in by_path.items():
                self._add_chunks(path, items, file_hash, mtime, root)

    def replace_file(
        self,
        path: str,
        chunk_ids: Sequence[str],
        texts: Sequence[str],
        *,
        file_hash: str | None = None,
        mtime: float | None = None,
        root: str | None = None,
    ) -> None:
        """Make the sidecar's chunks of *path* exactly these, in one transaction (nothing is left half-written)."""
        self.replace_files([(path, chunk_ids, texts, file_hash, mtime, root)])

    def replace_files(
        self, files: Iterable[tuple[str, Sequence[str], Sequence[str], str | None, float | None, str | None]]
    ) -> None:
        """`replace_file` for several files in one transaction: (path, chunk ids, texts, hash, mtime, root) each."""
        batch = list(files)
        for path, chunk_ids, texts, *_ in batch:
            if len(chunk_ids) != len(texts):
                raise ValueError(f"{path}: chunk_ids and texts must have the same length")
            if len(set(chunk_ids)) != len(chunk_ids):
                raise ValueError(f"{path}: chunk_ids must be distinct")
        with self._lock, self._guard():
            for path, chunk_ids, texts, file_hash, mtime, root in batch:
                self._remove_file(path)
                self._add_chunks(path, list(zip(chunk_ids, texts, strict=True)), file_hash, mtime, root)

    def delete_path(self, path: str) -> int:
        """Remove every chunk of *path* (the Chroma store's `delete_path` counterpart). Returns the count."""
        with self._lock, self._guard():
            return self._remove_file(path)

    def _guard(self) -> _Transaction:
        return _Transaction(self._db, self.path.name)

    def _file_row(self, path: str) -> tuple[int, int] | None:
        row = self._db.execute("select id, n_chunks from files where path = ?", (path,)).fetchone()
        return (row[0], row[1]) if row else None

    def _remove_file(self, path: str) -> int:
        row = self._file_row(path)
        if row is None:
            return 0
        file_id = row[0]
        rowids = [r[0] for r in self._db.execute("select rowid from chunks where file_id = ?", (file_id,))]
        self._db.executemany("delete from t where rowid = ?", [(r,) for r in rowids])
        self._db.execute("delete from chunks where file_id = ?", (file_id,))
        if self.name_leg == "trigram":
            self._db.execute("delete from nm where rowid = ?", (file_id,))
        self._db.execute("delete from files where id = ?", (file_id,))
        return len(rowids)

    def _remove_chunk_ids(self, chunk_ids: list[str]) -> None:
        touched: set[int] = set()
        for start in range(0, len(chunk_ids), _SQL_BATCH):
            part = chunk_ids[start : start + _SQL_BATCH]
            marks = ",".join("?" * len(part))
            rows = self._db.execute(f"select rowid, file_id from chunks where chunk_id in ({marks})", part).fetchall()
            self._db.executemany("delete from t where rowid = ?", [(r[0],) for r in rows])
            self._db.execute(f"delete from chunks where chunk_id in ({marks})", part)
            touched.update(r[1] for r in rows)
        for file_id in touched:
            self._refresh_count(file_id)

    def _refresh_count(self, file_id: int) -> None:
        """Recount a file's chunks after a chunk-level change; a file left with none is removed with its name row."""
        n = self._db.execute("select count(*) from chunks where file_id = ?", (file_id,)).fetchone()[0]
        if n:
            self._db.execute("update files set n_chunks = ? where id = ?", (n, file_id))
            return
        if self.name_leg == "trigram":
            self._db.execute("delete from nm where rowid = ?", (file_id,))
        self._db.execute("delete from files where id = ?", (file_id,))

    def _add_chunks(
        self,
        path: str,
        items: list[tuple[str, str]],
        file_hash: str | None,
        mtime: float | None,
        root: str | None,
    ) -> None:
        if not items:
            return
        db = self._db
        row = self._file_row(path)
        if row is None:
            name = base_name(path)
            cur = db.execute(
                "insert into files(path, path_nfc, name_lc, root, file_hash, mtime, n_chunks) "
                "values (?, ?, ?, ?, ?, ?, 0)",
                (path, _nfc(path), name, root, file_hash, mtime),
            )
            file_id = int(cur.lastrowid or 0)
            if self.name_leg == "trigram":
                db.execute("insert into nm(rowid, name) values (?, ?)", (file_id, name))
        else:
            file_id = row[0]
            db.execute(
                "update files set root = ?, file_hash = ?, mtime = ? where id = ?", (root, file_hash, mtime, file_id)
            )
        # the write lock is already held (begin immediate), so the next free rowid cannot be taken by another process
        first = int(db.execute("select coalesce(max(rowid), 0) from chunks").fetchone()[0]) + 1
        db.executemany(
            "insert into chunks(rowid, chunk_id, file_id, chunk_index) values (?, ?, ?, ?)",
            [(first + n, cid, file_id, _chunk_index(cid)) for n, (cid, _) in enumerate(items)],
        )
        name_path = self._path_tokens(path, root)
        db.executemany(
            "insert into t(rowid, body, name_path) values (?, ?, ?)",
            [(first + n, self._body(text), name_path) for n, (_, text) in enumerate(items)],
        )
        self._refresh_count(file_id)

    # -- reads ------------------------------------------------------------------------------------
    def query(self, text: str, n: int = 50, path_prefix: str | None = None) -> list[LexicalHit]:
        """The best *n* chunks for *text* by BM25 over the chunk text and the path words (equal weights), best
        first, only those in *path_prefix* when given; [] when the query has no usable term or nothing matches."""
        terms = query_terms(_nfc(text), self.flavour)[:MAX_QUERY_TERMS]
        if not terms:
            return []
        expr = " OR ".join('"' + t.replace('"', "") + '"' for t in terms)
        scope, scope_args = _scope(path_prefix, "f.path_nfc")
        sql = (
            "select c.chunk_id, f.path, c.chunk_index, bm25(t, 1.0, 1.0) as s "
            "from t join chunks c on c.rowid = t.rowid join files f on f.id = c.file_id "
            f"where t match ?{scope} order by s, c.rowid limit ?"
        )
        rows = self._read(sql, (expr, *scope_args, max(1, int(n))))
        return [LexicalHit(cid, path, -score, index) for cid, path, index, score in rows]

    def query_names(self, text: str, n: int = 20, path_prefix: str | None = None) -> list[NameHit]:
        """The best *n* files whose base name contains a word of *text* (three letters or more, stop words dropped),
        best first. By the trigram index when this sidecar has one (BM25), else by a substring scan (more words
        matched first, then the shorter name); [] when the query has no usable word."""
        terms = [t for t in dict.fromkeys(words(_nfc(text))) if len(t) >= 3 and t not in STOP][:MAX_QUERY_TERMS]
        if not terms:
            return []
        scope, scope_args = _scope(path_prefix, "f.path_nfc")
        limit = max(1, int(n))
        if self.name_leg == "trigram":
            expr = " OR ".join('"' + t.replace('"', "") + '"' for t in terms)
            sql = (
                "select f.path, bm25(nm) as s from nm join files f on f.id = nm.rowid "
                f"where nm match ?{scope} order by s, f.id limit ?"
            )
            return [NameHit(path, -score) for path, score in self._read(sql, (expr, *scope_args, limit))]
        rows = self._read(f"select f.path, f.name_lc from files f where 1 = 1{scope}", scope_args)
        scored = []
        for path, name in rows:
            matched = sum(1 for t in terms if t in name)
            if matched:
                scored.append((-(matched + 1.0 / (1 + len(name))), path))
        scored.sort()
        return [NameHit(path, -score) for score, path in scored[:limit]]

    def files(self) -> dict[str, tuple[str | None, float | None]]:
        """path -> (content hash, modified time) as recorded when each file was written, in the shape of
        `ChromaStore.file_states()`."""
        rows = self._read("select path, file_hash, mtime from files", ())
        return {path: (file_hash, mtime) for path, file_hash, mtime in rows}

    def count(self) -> int:
        return int(self._read("select count(*) from chunks", ())[0][0])

    def count_files(self) -> int:
        return int(self._read("select count(*) from files", ())[0][0])

    def _read(self, sql: str, args: Sequence[object]) -> list[tuple]:
        with self._lock:
            try:
                return self._db.execute(sql, tuple(args)).fetchall()
            except sqlite3.DatabaseError as exc:  # includes OperationalError; only an empty match is an empty list
                raise LexicalQueryError(f"{self.path.name}: {exc}") from exc

    # -- keeping it equal to the vector store -----------------------------------------------------
    def staleness(self, source: ChunkSource) -> Staleness:
        """Compare this sidecar with *source* by file (hash, modified time): read-only, one metadata read."""
        missing, changed, extra = self._diff(source.file_states())[:3]
        return Staleness(len(missing), len(changed), len(extra))

    def _diff(self, states: dict[str, tuple[str | None, float | None]]) -> tuple[list[str], list[str], list[str], int]:
        mine = self.files()
        missing = sorted(p for p in states if p not in mine)
        changed = sorted(p for p in states if p in mine and mine[p] != states[p])
        extra = sorted(p for p in mine if p not in states)
        return missing, changed, extra, len(states) - len(missing) - len(changed)

    def reconcile(
        self,
        source: ChunkSource,
        *,
        batch_files: int = 50,
        progress: Callable[[int, int], None] | None = None,
    ) -> ReconcileReport:
        """Make this sidecar match *source*: write the files it lacks, rewrite those whose hash or modified time differ,
        drop those the store no longer has, and record what it was reconciled with. Idempotent (a second call finds
        nothing to do) and restartable (each batch of files commits on its own). A file the store changes while this
        runs is picked up by the next call. This is the backfill for an index built before the sidecar existed."""
        started = time.monotonic()
        states = source.file_states()
        missing, changed, extra, unchanged = self._diff(states)
        todo = [*missing, *changed]
        written = 0
        for start in range(0, len(todo), max(1, batch_files)):
            part = todo[start : start + max(1, batch_files)]
            grouped: dict[str, list[StoredChunk]] = {p: [] for p in part}
            for chunk in source.read_chunks(part):
                if chunk.path in grouped:
                    grouped[chunk.path].append(chunk)
            batch = []
            for path, chunks in grouped.items():
                if not chunks:
                    continue  # the store lost the file meanwhile: it is dropped below or on the next call
                chunks.sort(key=lambda c: c.chunk_index)
                batch.append(
                    (
                        path,
                        [c.chunk_id for c in chunks],
                        [c.text for c in chunks],
                        states[path][0],
                        states[path][1],
                        next((c.root for c in chunks if c.root), None),
                    )
                )
                written += len(chunks)
            if batch:
                self.replace_files(batch)
            if progress is not None:
                progress(min(start + len(part), len(todo)), len(todo))
        with self._lock, self._guard():
            for path in extra:
                self._remove_file(path)
            self._set_meta(
                store_chunks=source.count(),
                store_files=len(states),
                reconciled_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            )
        return ReconcileReport(len(missing), len(changed), len(extra), unchanged, written, time.monotonic() - started)

    def close(self) -> None:
        with self._lock:
            self._db.close()


class _Transaction:
    """One SQLite transaction around a write; any failure rolls it back and surfaces as a `LexicalQueryError`."""

    def __init__(self, db: sqlite3.Connection, name: str) -> None:
        self._db, self._name = db, name

    def __enter__(self) -> _Transaction:
        try:
            self._db.execute("begin immediate")  # the write lock first, so a read-then-write cannot interleave
        except sqlite3.DatabaseError as err:
            raise LexicalQueryError(f"{self._name}: {err}") from err
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            try:
                self._db.commit()
            except sqlite3.DatabaseError as err:
                self._db.rollback()
                raise LexicalQueryError(f"{self._name}: {err}") from err
            return False
        self._db.rollback()
        if issubclass(exc_type, sqlite3.DatabaseError):
            raise LexicalQueryError(f"{self._name}: {exc}") from exc
        return False


def _chunk_index(chunk_id: str) -> int | None:
    """The chunk number a store id carries after its last colon ("<hash>:<n>"), None for an id of another shape."""
    tail = chunk_id.rpartition(":")[2]
    return int(tail) if tail.isdigit() else None


def open_if_enabled(data_dir: Path, collection: str, flavour: str = "heb") -> LexicalIndex | None:
    """The collection's lexical index when LOCUS_LEXICAL is on, else None, creating nothing on disk."""
    if not lexical_enabled():
        return None
    return LexicalIndex(lexical_path(data_dir, collection), flavour)


def rrf_fuse(
    rankings: Sequence[Sequence[Hashable]], k: int = RRF_K, weights: Sequence[float] | None = None
) -> list[Hashable]:
    """Reciprocal rank fusion: each ranking contributes weight / (k + rank) to an item; best first, ties by
    first appearance order of the item across the rankings (stable and deterministic)."""
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("one weight per ranking")
    score: dict[Hashable, float] = defaultdict(float)
    first_seen: dict[Hashable, int] = {}
    for li, ranking in enumerate(rankings):
        w = 1.0 if weights is None else weights[li]
        for rank, item in enumerate(ranking):
            score[item] += w / (k + rank + 1)
            first_seen.setdefault(item, len(first_seen))
    return sorted(score, key=lambda item: (-score[item], first_seen[item]))
