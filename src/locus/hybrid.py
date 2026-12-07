"""Hybrid ranking for `locus_search` and `locus query`: opt-in, off by default.

Set `LOCUS_SEARCH_MODE=hybrid` (or `locus query --mode hybrid`) to rank by three signals instead of one:

  * meaning: the vector store's nearest chunks, exactly as the default ranking returns them;
  * words: BM25 over the chunk text and the words of the file's path (the lexical sidecar,
    `ingest/lexical.py`), so a question that uses a file's own words or names it finds it;
  * file names: a file whose name the question spells out ("expense register" and `expense-register.md`) is lifted.

The rankings are combined by reciprocal rank (each leg adds weight / (30 + rank) to a chunk), so no score has to be
comparable with another. When the question asks for "the latest" or "the newest" of something, the best few files
that match are put in newest-first order (by the date in the file name when it has one, else by the file's modified
time, compared by day), and the rest follow in ranking order.

What does not change: every chunk a hybrid search returns is read back from the vector store and passes the same
folder rules, duplicate collapsing and per-file limit as a meaning-only result, so a file that is hidden, deleted or
closed cannot come back through the word index. A search with a date window or `order=modified_desc` keeps the
meaning-only ranking (the word index has no time filter), and so does one whose word index cannot be used (the SQLite
build lacks FTS5, or the sidecar cannot be written): the search says nothing different and a line goes to stderr.

The sidecar (`<data_dir>/<collection>.lexical.sqlite`, mode 0600) holds a second copy of the indexed text. It is built
from the vector store on first use (a few seconds per ten thousand chunks) and brought level with the store, for the
files that changed, after any write the store records. Text that `locus index`, `watch` or the freshness pass adds or
changes reaches it only at the next hybrid search. Text that leaves the store does not wait: when a file is forgotten
(pruned, deleted, emptied, or found to hold a credential) or its chunks are replaced, the store also removes that
file's rows from the sidecar, if the sidecar exists, best effort (`ingest/store.py`, `delete_path`): a busy or
unreadable sidecar costs one line on stderr and the next hybrid search removes the rows. Deleting the file discards the
whole sidecar (the next hybrid search rebuilds it).
"""

from __future__ import annotations

import re
import sqlite3
import sys
import threading
import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import date
from typing import Any

from .ingest import lexical as lx
from .ingest.store import Hit

# A chunk at rank r in a leg adds weight / (RRF_K + r). 30, not the usual 60: with 60 a first place in one leg (an exact
# id in the words) was outvoted by middling places in both. Chosen on nine questions; a setting, not a law.
RRF_K = 30
WEIGHT_MEANING = 1.0
WEIGHT_WORDS = 1.0
WEIGHT_NAME = 2.0  # a file the question names is a strong signal: it counts for two legs
DEPTH = 50  # candidates asked of each leg (more when the caller needs more rows)
MAX_DEPTH = 2000
RETRY_SECONDS = 300.0  # after the word index fails, searches use meaning only for this long, then try again
NAME_FILES = 20  # file-name candidates considered
LATEST_FILES = 8  # a "latest" question puts at most this many files in date order ...
LATEST_FLOOR = 0.5  # ... those whose best chunk scores at least this share of the best chunk's score
SAME_DAY_SPREAD = 3600.0  # files of one day are told apart by modified time only when their times span this long
_DAY = 86400.0
_EPOCH_ORDINAL = date(1970, 1, 1).toordinal()

# Words that say the question is about the newest of something. Narrow on purpose: "recent" alone and "last" alone
# are too common in other senses ("last year", "recent decisions") to reorder a ranking by.
_LATEST = re.compile(
    r"(?<![\w-])(?:latest|newest|most\s+recent(?:ly)?|last\s+(?:updated|modified|edited|saved|changed)"
    r"|האחרון|האחרונה|אחרון|אחרונה|העדכני|העדכנית|עדכני|עדכנית"
    r"|הכי\s+חדש|הכי\s+חדשה|החדש\s+ביותר|החדשה\s+ביותר)(?![\w-])",
    re.IGNORECASE,
)
_DATE_IN_NAME = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
_LEADING_DATE = re.compile(r"^(?:19|20)\d\d[-_.]?\d\d[-_.]?\d\d[-_. ]+")
_EXTENSION = re.compile(r"\.[^.\s]{1,8}$")

Key = tuple[str, int]  # (path, chunk_index): how a chunk is identified across the legs


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _log(message: str) -> None:
    print(f"locus: {message}", file=sys.stderr)


# -- reading the question --------------------------------------------------------------------------
def asks_for_latest(query: str) -> bool:
    """True when the question asks for the latest / newest / most recent of something (English or Hebrew)."""
    return bool(_LATEST.search(_nfc(query)))


def name_date(path: str) -> int | None:
    """The day (days since 1970-01-01) a file name carries (`2026-12-05-notes.md`, `20261205.txt`), None when it carries
    none or an impossible one."""
    found = _DATE_IN_NAME.search(lx.base_name(path))
    if found is None:
        return None
    try:
        return date(int(found.group(1)), int(found.group(2)), int(found.group(3))).toordinal() - _EPOCH_ORDINAL
    except ValueError:
        return None


def recency_day(path: str, mtime: float | None) -> float:
    """The day a file counts as from, for "latest": the date in its name when it has one, else its modified time (UTC
    day), else the oldest possible. Whole days, so files touched the same day are not told apart."""
    named = name_date(path)
    if named is not None:
        return float(named)
    if mtime is not None:
        return float(int(mtime // _DAY))
    return float("-inf")


def name_words(path: str) -> list[str]:
    """The words of a file's name without its extension and without a leading date, lower case, Hebrew final letters
    normalised, in order."""
    stem = _LEADING_DATE.sub("", _EXTENSION.sub("", lx.base_name(path)))
    return [
        w.translate(lx.FINAL) for w in lx.words(lx.NIQQUD.sub("", stem))
    ]  # as the question's words are (heb_tokens)


def files_named_in(query: str, candidates: Sequence[str]) -> list[str]:
    """Those of *candidates* (best first) whose name the question spells out: at least two of the name's words are in
    the question and they are most of the name (four in five) or all of what the question says. One plain word is not
    enough, so "plan" does not lift every plan.md. Hebrew words also count with their one-letter prefix removed."""
    text = _nfc(query)
    question = {t for t in lx.heb_tokens(text) if t not in lx.STOP}
    asked = [w for w in dict.fromkeys(lx.words(text)) if (len(w) >= 2 or w.isdigit()) and w not in lx.STOP]
    out: list[str] = []
    for path in candidates:
        stem = list(dict.fromkeys(name_words(path)))
        if not stem:
            continue
        matched = sum(1 for w in stem if w in question)
        if matched < 2:
            continue
        stem_set = set(stem)
        all_asked_in_name = bool(asked) and all(any(t in stem_set for t in lx.heb_tokens(w)) for w in asked)
        if matched / len(stem) >= 0.8 or all_asked_in_name:
            out.append(path)
    return out


# -- fusing the legs -------------------------------------------------------------------------------
def fuse(
    meaning: dict[Key, int],
    words: dict[Key, int],
    named: Sequence[Key],
) -> dict[Key, float]:
    """Reciprocal-rank scores: *meaning* and *words* map a chunk to its 1-based rank in that leg, *named* lists, best
    first, the one chunk that stands for each file the question names (`WEIGHT_NAME` over its rank)."""
    score: dict[Key, float] = defaultdict(float)
    for key, rank in meaning.items():
        score[key] += WEIGHT_MEANING / (RRF_K + rank)
    for key, rank in words.items():
        score[key] += WEIGHT_WORDS / (RRF_K + rank)
    for rank, key in enumerate(named, 1):
        score[key] += WEIGHT_NAME / (RRF_K + rank)
    return dict(score)


def put_latest_first(
    ordered: list[Key],
    score: dict[Key, float],
    mtimes: dict[Key, float | None],
) -> list[Key]:
    """For a question about the latest: the best chunk of each of the first `LATEST_FILES` files whose score is at
    least `LATEST_FLOOR` of the best score, newest file first, then everything else in its ranking order. Files count
    by day (`recency_day`); files of the same day keep their ranking order unless their modified times span
    `SAME_DAY_SPREAD` or more (a folder copied in one go has modified times that mean nothing; one worked in all day
    has times that do), and then the later one comes first. Fewer than two such files: nothing to reorder."""
    best_of: dict[str, Key] = {}
    for key in ordered:
        best_of.setdefault(key[0], key)
    files = list(best_of)[:LATEST_FILES]
    if len(files) < 2 or not ordered:
        return ordered
    top = score[ordered[0]]
    eligible = [p for p in files if score[best_of[p]] >= LATEST_FLOOR * top]
    if len(eligible) < 2:
        return ordered
    day = {p: recency_day(p, mtimes.get(best_of[p])) for p in eligible}
    eligible.sort(key=lambda p: -day[p])  # stable: files of one day keep their ranking order
    newest_first: list[str] = []
    start = 0
    while start < len(eligible):
        end = start
        while end < len(eligible) and day[eligible[end]] == day[eligible[start]]:
            end += 1
        group = eligible[start:end]
        times = [t for t in (mtimes.get(best_of[p]) for p in group) if t is not None]
        if len(group) > 1 and times and max(times) - min(times) >= SAME_DAY_SPREAD:
            group.sort(key=lambda p: -(mtimes.get(best_of[p]) or float("-inf")))
        newest_first += group
        start = end
    promoted = [best_of[p] for p in newest_first]
    taken = set(promoted)
    return promoted + [k for k in ordered if k not in taken]


# -- the sidecar and the ranker --------------------------------------------------------------------
class HybridRanker:
    """One collection's hybrid ranking: the word index kept equal to the vector store, and `rank`."""

    def __init__(self, store: Any, data_dir: Any, collection: str) -> None:
        self.store = store
        self._path = lx.lexical_path(data_dir, collection)
        self._lock = threading.RLock()
        self._index: lx.LexicalIndex | None = None
        self._seen: str | None = None  # the store's generation token the word index was last made to match
        self._off_until = 0.0  # time.monotonic() before which the word index is not tried again (it just failed)

    # -- the word index -----------------------------------------------------------------------
    def _open(self) -> lx.LexicalIndex | None:
        if self._index is None:
            self._index = lx.LexicalIndex(self._path)
        return self._index

    def _unavailable(self, doing: str, exc: Exception) -> None:
        self._off_until = time.monotonic() + RETRY_SECONDS
        _log(
            f"hybrid search cannot {doing} ({type(exc).__name__}: {exc}); "
            f"searching by meaning only for the next {RETRY_SECONDS:.0f} s"
        )

    def _stale(self, index: lx.LexicalIndex) -> bool:
        """True when the word index lists other files than the store, or a file with another modified time (read from
        the store's cached file list, so it costs one comparison). Files an older parser wrote are left out of the
        time comparison: their recorded time is blank by design."""
        mine = index.files()
        theirs = self.store.file_mtimes()
        if set(mine) != set(theirs):
            return True
        skip = self.store.outdated_paths() if hasattr(self.store, "outdated_paths") else set()
        return any(mine[p][1] != theirs[p] for p in theirs if p not in skip)

    def prepare(self) -> lx.LexicalIndex | None:
        """The word index, opened and made equal to the vector store when it is not (None when it cannot be used just
        now). Cheap when nothing was written since the last call: one small file read."""
        with self._lock:
            if time.monotonic() < self._off_until:
                return None
            try:
                index = self._open()
                generation = self.store.generation() if hasattr(self.store, "generation") else None
                if generation is not None and generation == self._seen:
                    return index
                if self._stale(index):
                    started = time.monotonic()
                    _log("hybrid search: updating the word index from the vector store")
                    report = index.reconcile(self.store)
                    _log(
                        f"hybrid search: word index ready ({report.added + report.changed} file(s) written, "
                        f"{report.chunks} chunk(s), {time.monotonic() - started:.1f} s)"
                    )
                self._seen = generation
                return index
            except (lx.LexicalError, sqlite3.Error, OSError, ValueError) as exc:
                self._unavailable("use the word index", exc)
                return None

    def close(self) -> None:
        with self._lock:
            if self._index is not None:
                self._index.close()
            self._index, self._seen, self._off_until = None, None, 0.0

    # -- ranking ------------------------------------------------------------------------------
    def rank(self, query: str, vector: Sequence[float], n: int, path_prefix: str | None = None) -> list[Hit]:
        """The best *n* chunks by meaning, words and file names, best first (fewer when the store has fewer)."""
        depth = min(max(DEPTH, 2 * n), MAX_DEPTH)
        dense = self.store.query(vector, k=depth, path_prefix=path_prefix)
        index = self.prepare()
        if index is None:
            return dense[:n]
        try:
            word_hits = index.query(query, n=depth, path_prefix=path_prefix)
            name_candidates = index.query_names(query, n=NAME_FILES, path_prefix=path_prefix)
        except (lx.LexicalError, sqlite3.Error) as exc:
            self._unavailable("query the word index", exc)
            return dense[:n]

        pool: dict[Key, Hit] = {}
        meaning: dict[Key, int] = {}
        for rank, hit in enumerate(dense, 1):
            key = (hit.path, hit.chunk_index)
            pool.setdefault(key, hit)
            meaning.setdefault(key, rank)
        by_word: dict[Key, int] = {}
        absent: list[str] = []
        for rank, found in enumerate(word_hits, 1):
            if found.chunk_index is None:
                continue
            key = (found.path, found.chunk_index)
            by_word.setdefault(key, rank)
            if key not in pool:
                absent.append(found.chunk_id)
        if absent:  # read back from the store: the word index only ever names chunks, it never supplies text
            for hit in self.store.read_hits(absent, vector):
                pool.setdefault((hit.path, hit.chunk_index), hit)
        words = {key: rank for key, rank in by_word.items() if key in pool}  # a chunk the store lost is dropped

        named_paths = files_named_in(query, [c.path for c in name_candidates])
        have = {key[0] for key in pool}
        if lone := [p for p in named_paths if p not in have]:
            for hit in self.store.read_first_hits(lone, vector):
                pool.setdefault((hit.path, hit.chunk_index), hit)
        content = fuse(meaning, words, [])
        stand_in: list[Key] = []
        for path in named_paths:
            chunks = [key for key in pool if key[0] == path]
            if chunks:  # the chunk the other legs like best stands for the file; a lone file is represented by chunk 0
                stand_in.append(max(chunks, key=lambda k: (content.get(k, 0.0), -k[1])))
        score = fuse(meaning, words, stand_in)

        far = MAX_DEPTH + 1
        ordered = sorted(
            score,
            key=lambda k: (-score[k], meaning.get(k, far), words.get(k, far), k),
        )
        if asks_for_latest(query):
            ordered = put_latest_first(ordered, score, {k: pool[k].mtime for k in ordered})
        return [pool[k] for k in ordered[:n]]


# -- the process-wide ranker -----------------------------------------------------------------------
_RANKERS: dict[tuple[str, str], HybridRanker] = {}
_RANKERS_LOCK = threading.Lock()


def ranker_for(store: Any, settings: Any) -> HybridRanker:
    """The ranker for the collection *settings* names (one per process, so the word index is opened once)."""
    key = (str(settings.data_dir), str(settings.collection))
    with _RANKERS_LOCK:
        ranker = _RANKERS.get(key)
        if ranker is None:
            ranker = _RANKERS[key] = HybridRanker(store, settings.data_dir, settings.collection)
        ranker.store = store  # the caller's store object is the one to read
        return ranker


def close_all() -> None:
    """Close every word index this process opened (tests, and a process that wants its files released)."""
    with _RANKERS_LOCK:
        rankers = list(_RANKERS.values())
        _RANKERS.clear()
    for ranker in rankers:
        ranker.close()


def fetch_for(
    store: Any, settings: Any, query: str, vector: Sequence[float], path_prefix: str | None
) -> Callable[[int], list[Hit]]:
    """`fetch(n)` for the visible-hits helpers (restrictions.py, collapse.py): the n best hybrid-ranked chunks."""
    ranker = ranker_for(store, settings)
    return lambda n: ranker.rank(query, vector, n, path_prefix)


def prepare(store: Any, settings: Any) -> None:
    """Open and bring up to date the word index now (the serve-time warm-up uses it). Never raises."""
    try:
        ranker_for(store, settings).prepare()
    except Exception as exc:  # noqa: BLE001 - the first search meets the same problem and degrades by itself
        _log(f"hybrid search: preparing the word index failed ({type(exc).__name__}: {exc})")
