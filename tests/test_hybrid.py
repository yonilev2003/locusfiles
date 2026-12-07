"""The opt-in hybrid ranking (LOCUS_SEARCH_MODE=hybrid): meaning, words and file names fused, and the "latest" rule.

Offline: HashEmbedder (a bag-of-words vector, so "meaning" here is word overlap), tmp folders, a fake home. What is
pinned: the default never imports the lexical module and never writes a sidecar; a mode that is not one of the two is
refused, not guessed; a file the question names is lifted; a question about the latest puts the newest matching file
first (by the date in its name, else by its modified time, whole days); every hit is read back from the vector store
and passes the same folder rules as a meaning-only hit; a failing or stale word index never fails a search; a date
window keeps the meaning-only ranking. The functions that carry the logic are also tested on their own.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from locus import cli, hybrid, ranking  # noqa: E402
from locus import mcp_server as srv  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import lexical as lx  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

QUIET = lambda _msg: None  # noqa: E731
DAY = 86400.0


def day_ts(year: int, month: int, day: int, hour: int = 12) -> float:
    """A UTC time on that day (noon, so a time-zone offset cannot move it to another UTC day's bucket)."""
    return float((date(year, month, day).toordinal() - date(1970, 1, 1).toordinal()) * 86400 + hour * 3600)


def make_world(tmp_path, monkeypatch, files, *, times=None, index=True):
    """A notes folder with *files* (relative path -> text), optionally with modified times set before indexing."""
    home = (tmp_path / "home").resolve()
    notes = home / "notes"
    for rel, text in files.items():
        f = notes / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        if times and rel in times:
            os.utime(f, (times[rel], times[rel]))
    settings = Settings(
        data_dir=tmp_path / "data", collection="hybrid", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    if index:
        index_folder(notes, embedder, store, settings, log=QUIET)
    components = (embedder, store, settings)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(srv, "_components", lambda: components)
    monkeypatch.setattr(srv, "freshen_for_serve", lambda *a, **k: None)
    monkeypatch.setenv("LOCUS_DATA_DIR", str(settings.data_dir))
    monkeypatch.delenv("LOCUS_SEARCH_MODE", raising=False)
    return notes, settings, embedder, store


@pytest.fixture(autouse=True)
def _release_word_indexes():
    yield
    hybrid.close_all()


def sidecars(settings) -> list[Path]:
    return list(settings.data_dir.glob("*.lexical.sqlite"))


def ranked_paths(store, settings, embedder, query, n=10, **kw) -> list[str]:
    ranker = hybrid.ranker_for(store, settings)
    return [h.path for h in ranker.rank(query, embedder.embed_query(query), n, **kw)]


def names(paths) -> list[str]:
    return [Path(p).name for p in paths]


# a corpus where the meaning-only ranking buries the file the question names: thirty files that talk about claims and
# ledgers, and one file called claims-ledger.md whose text uses none of those words
LEDGER_FILES = {
    **{
        f"notes/n{i:02d}.md": ("Our ledger of claims and the claims process. " * 6)
        + "Item about claims ledger. "
        + "filler " * i
        for i in range(30)  # one more filler word each: no two of them tie, so a ranking of them has one right order
    },
    "grant/claims-ledger.md": "Public statements register: zebra giraffe quokka wombat. " * 6,
    "grant/other.md": "Budget for the autumn: spend caps, travel, and tools. " * 6,
}


# --- the pure functions ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "latest handoff",
        "what is the newest ADR about pricing",
        "the most recent decision",
        "Most Recently updated plan",
        "which file was last updated",
        "last modified meeting notes",
        "מה ההנדאוף האחרון",
        "הגרסה העדכנית של התוכנית",
        "המסמך הכי חדש",
    ],
)
def test_questions_about_the_newest_are_recognised(query):
    assert hybrid.asks_for_latest(query)


@pytest.mark.parametrize(
    "query",
    [
        "recent decisions",
        "what happened last year",
        "the first handoff",
        "the lateness policy",
        "a latestly named thing",
        "newestfirst sorting algorithm notes",
        "plan for the last quarter",
    ],
)
def test_other_uses_of_recent_and_last_are_not_taken_for_a_question_about_the_newest(query):
    assert not hybrid.asks_for_latest(query)


def test_a_date_in_a_file_name_is_read_in_the_usual_spellings_and_nothing_else():
    day = date(2026, 12, 5).toordinal() - date(1970, 1, 1).toordinal()
    assert hybrid.name_date("/n/handoff/2026-12-05-evening-close.md") == day
    assert hybrid.name_date("/n/20261205.txt") == day
    assert hybrid.name_date("/n/notes_2026_12_05.md") == day
    assert hybrid.name_date("C:\\n\\2026.12.05 minutes.docx") == day
    assert hybrid.name_date("/n/2026-13-45-plan.md") is None  # not a date
    assert hybrid.name_date("/n/2026-02-30-plan.md") is None  # no 30 February
    assert hybrid.name_date("/n/plan-v3.md") is None
    assert hybrid.name_date("/n/12345678901.md") is None  # digits all the way, no date in them


def test_a_file_counts_from_the_date_in_its_name_else_its_modified_day():
    named = hybrid.recency_day("/n/2026-12-05-x.md", day_ts(2026, 1, 1))
    assert named == date(2026, 12, 5).toordinal() - date(1970, 1, 1).toordinal()  # the name wins over mtime
    same_day = {hybrid.recency_day("/n/a.md", day_ts(2026, 12, 5, h)) for h in (1, 12, 23)}
    assert len(same_day) == 1  # whole days: one day is one value
    assert hybrid.recency_day("/n/a.md", day_ts(2026, 12, 6)) == min(same_day) + 1
    assert hybrid.recency_day("/n/a.md", None) == float("-inf")


@pytest.mark.parametrize(
    ("query", "candidates", "expected"),
    [
        ("claims ledger", ["/n/grant/claims-ledger.md", "/n/plan.md"], ["/n/grant/claims-ledger.md"]),
        ("where is the claims ledger", ["/n/claims-ledger.md"], ["/n/claims-ledger.md"]),
        ("claims ledger removed items", ["/n/claims-ledger.md"], ["/n/claims-ledger.md"]),
        ("ledger", ["/n/claims-ledger.md", "/n/ledger.md"], []),  # one plain word names nothing
        ("plan", ["/n/plan.md", "/n/a/plan.md"], []),  # so "plan" does not lift every plan.md
        ("the claims in the grant", ["/n/claims-ledger.md"], []),  # half of the name is not enough
        ("evening close", ["/n/handoff/2026-12-05-evening-close.md"], ["/n/handoff/2026-12-05-evening-close.md"]),
        (
            "SPEC 071",
            ["/n/spec-071-launch-coupon.md", "/n/spec-072-launch-coupon.md"],
            ["/n/spec-071-launch-coupon.md"],
        ),
        ("let-else", ["/n/3137-let-else.md"], ["/n/3137-let-else.md"]),
        (
            "סקירת רבעון 3",
            ["/n/מצגות/סקירת-רבעון-3.pptx", "/n/מצגות/סקירת-רבעון-2.pptx"],
            ["/n/מצגות/סקירת-רבעון-3.pptx"],
        ),
        ("בסקירת רבעון 3", ["/n/מצגות/סקירת-רבעון-3.pptx"], ["/n/מצגות/סקירת-רבעון-3.pptx"]),  # one-letter prefix
        ("", ["/n/claims-ledger.md"], []),
    ],
)
def test_a_file_is_named_when_the_question_spells_out_most_of_its_name(query, candidates, expected):
    assert hybrid.files_named_in(query, candidates) == expected


def test_fusion_adds_a_reciprocal_rank_per_leg_and_the_name_counts_double():
    a, b, c = ("/n/a.md", 0), ("/n/b.md", 0), ("/n/c.md", 0)
    score = hybrid.fuse({a: 1, b: 2}, {b: 1, c: 2}, [c])
    k = hybrid.RRF_K
    assert score[a] == pytest.approx(1 / (k + 1))
    assert score[b] == pytest.approx(1 / (k + 2) + 1 / (k + 1))
    assert score[c] == pytest.approx(1 / (k + 2) + hybrid.WEIGHT_NAME / (k + 1))
    assert max(score, key=score.get) == c  # a file the question names beats a chunk found by both other legs


def test_a_question_about_the_latest_puts_the_newest_of_the_best_files_first_and_leaves_the_rest_alone():
    keys = [(f"/n/f{i}.md", 0) for i in range(6)]
    score = {k: 1.0 - 0.05 * i for i, k in enumerate(keys)}  # f0 best ... f5 worst, all within the floor
    days = {keys[0]: day_ts(2026, 10, 1), keys[1]: day_ts(2026, 12, 5), keys[2]: day_ts(2026, 11, 1)}
    out = hybrid.put_latest_first(keys, score, days)
    assert [k[0] for k in out[:3]] == ["/n/f1.md", "/n/f2.md", "/n/f0.md"]  # newest first, by modified day
    # the three with no recorded time count as the oldest, and keep their ranking order after the dated ones
    assert [k[0] for k in out[3:]] == ["/n/f3.md", "/n/f4.md", "/n/f5.md"]
    assert sorted(out) == sorted(keys)


def test_files_far_below_the_best_are_not_pulled_up_by_being_new():
    keys = [(f"/n/f{i}.md", 0) for i in range(3)]
    score = {keys[0]: 1.0, keys[1]: 0.9, keys[2]: 0.1}  # the third is under half of the best
    days = {keys[0]: day_ts(2026, 10, 1), keys[1]: day_ts(2026, 11, 1), keys[2]: day_ts(2026, 12, 6)}
    out = hybrid.put_latest_first(keys, score, days)
    assert [k[0] for k in out] == ["/n/f1.md", "/n/f0.md", "/n/f2.md"]


def test_files_of_the_same_day_keep_their_ranking_order_and_one_file_changes_nothing():
    keys = [(f"/n/f{i}.md", 0) for i in range(4)]
    score = {k: 1.0 - 0.01 * i for i, k in enumerate(keys)}
    close = {k: day_ts(2026, 12, 5, 9) + 600 * n for n, k in enumerate(keys)}  # ten minutes apart: one sitting
    assert hybrid.put_latest_first(keys, score, close) == keys
    assert hybrid.put_latest_first(keys[:1], score, close) == keys[:1]
    assert hybrid.put_latest_first([], {}, {}) == []


def test_files_of_the_same_day_are_told_apart_by_time_when_their_times_span_hours():
    keys = [(f"/n/f{i}.md", 0) for i in range(4)]
    score = {k: 1.0 - 0.01 * i for i, k in enumerate(keys)}
    spread = {
        keys[0]: day_ts(2026, 12, 5, 9),
        keys[1]: day_ts(2026, 12, 5, 17),
        keys[2]: day_ts(2026, 12, 5, 9),  # the same time as f0: they keep their ranking order
        keys[3]: day_ts(2026, 12, 4, 23),  # an earlier day: after all of them whatever its time
    }
    out = hybrid.put_latest_first(keys, score, spread)
    assert [k[0] for k in out] == ["/n/f1.md", "/n/f0.md", "/n/f2.md", "/n/f3.md"]


def test_the_best_chunk_of_a_file_stands_for_it_in_a_latest_ranking():
    keys = [("/n/old.md", 0), ("/n/new.md", 3), ("/n/new.md", 1), ("/n/old.md", 2)]
    score = {keys[0]: 1.0, keys[1]: 0.9, keys[2]: 0.8, keys[3]: 0.7}
    days = {keys[0]: day_ts(2026, 10, 1), keys[1]: day_ts(2026, 12, 5), keys[2]: day_ts(2026, 12, 5)}
    out = hybrid.put_latest_first(keys, score, days)
    assert out[:2] == [("/n/new.md", 3), ("/n/old.md", 0)]  # one chunk per file first, then the rest in order
    assert out[2:] == [("/n/new.md", 1), ("/n/old.md", 2)]


# --- the mode -------------------------------------------------------------------------------------------------


def test_the_default_ranking_is_meaning_only_and_a_bad_mode_is_refused(monkeypatch):
    monkeypatch.delenv("LOCUS_SEARCH_MODE", raising=False)
    assert ranking.search_mode() == "dense"
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "  Hybrid ")
    assert ranking.search_mode() == "hybrid"
    assert ranking.search_mode("dense") == "dense"  # an explicit choice beats the variable
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "")
    assert ranking.search_mode() == "dense"
    for bad in ("hybird", "lexical", "on", "1"):
        monkeypatch.setenv("LOCUS_SEARCH_MODE", bad)
        with pytest.raises(ValueError, match="LOCUS_SEARCH_MODE must be one of dense, hybrid"):
            ranking.search_mode()
    with pytest.raises(ValueError, match="--mode must be one of dense, hybrid"):
        ranking.search_mode("hybird")


def test_a_default_install_never_loads_the_lexical_or_hybrid_modules():
    code = """
import sys
import locus.mcp_server, locus.cli, locus.service, locus.ranking
from locus.ranking import fetcher


class Store:
    def query(self, vector, k=5, path_prefix=None, **kw):
        return []


fetch, used = fetcher(Store(), None, "q", [0.0], path_prefix=None)
fetch(3)
loaded = [m for m in ("locus.ingest.lexical", "locus.hybrid") if m in sys.modules]
sys.exit(0 if used == "dense" and not loaded else 1)
"""
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def test_a_date_window_or_a_store_that_cannot_read_chunks_back_keeps_the_meaning_only_ranking(tmp_path, monkeypatch):
    _, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    vector = embedder.embed_query("claims ledger")
    fetch, used = ranking.fetcher(store, settings, "claims ledger", vector, mode="hybrid")
    assert used == "hybrid" and fetch(3)
    fetch, used = ranking.fetcher(
        store, settings, "claims ledger", vector, time_kwargs={"modified_after": 1.0}, mode="hybrid"
    )
    assert used == "dense" and fetch(3)
    fetch, used = ranking.fetcher(
        store, settings, "claims ledger", vector, time_kwargs={"order": "modified_desc"}, mode="hybrid"
    )
    assert used == "dense"

    class OldStore:  # a store without read_hits: only the meaning-only ranking is possible
        def query(self, v, k=5, path_prefix=None, **kw):
            return store.query(v, k=k, path_prefix=path_prefix, **kw)

    assert ranking.fetcher(OldStore(), settings, "q", vector, mode="hybrid")[1] == "dense"
    assert len(sidecars(settings)) == 1  # the first call built the word index; the later three did not touch it


# --- the store's two new readers ------------------------------------------------------------------------------


def test_chunks_read_back_by_id_score_the_way_a_search_scores_them(tmp_path, monkeypatch):
    _, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    vector = embedder.embed_query("zebra giraffe")
    searched = store.query(vector, k=40)
    rows = {(h.path, h.chunk_index): h for h in searched}
    ix = lx.LexicalIndex(tmp_path / "x.sqlite")
    ix.reconcile(store)
    ids = [h.chunk_id for h in ix.query("claims ledger", n=40)]
    got = store.read_hits(ids + ["no-such-id"], vector)
    assert len(got) == len(ids)  # an unknown id contributes nothing
    for hit in got:
        key = (hit.path, hit.chunk_index)
        if key in rows:  # the same chunk, scored the same
            assert hit.score == pytest.approx(rows[key].score, abs=2e-3)
            assert hit.text == rows[key].text and hit.mtime == rows[key].mtime
    again = store.read_hits(list(reversed(ids)), vector)
    assert [h.chunk_index for h in again] == [h.chunk_index for h in reversed(got)]  # the order asked for
    ix.close()


def test_the_first_chunk_of_a_named_file_can_be_read_without_its_text_being_searched(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    target = str(notes / "grant" / "claims-ledger.md")
    other = str(notes / "grant" / "other.md")
    got = store.read_first_hits([other, target, "/no/such.md"], embedder.embed_query("anything"))
    assert [(h.path, h.chunk_index) for h in got] == [(other, 0), (target, 0)]
    assert "zebra" in got[1].text


def test_the_store_says_when_it_was_last_written(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, {"a.md": "one two three"})
    first = store.generation()
    assert first
    (notes / "b.md").write_text("four five six", encoding="utf-8")
    index_folder(notes, embedder, store, settings, log=QUIET)
    assert store.generation() and store.generation() != first
    index_folder(notes, embedder, store, settings, log=QUIET)  # nothing changed: nothing written
    again = store.generation()
    index_folder(notes, embedder, store, settings, log=QUIET)
    assert store.generation() == again


# --- the ranking itself ---------------------------------------------------------------------------------------


def test_indexing_and_the_default_search_never_write_the_word_index(tmp_path, monkeypatch):
    _, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    assert sidecars(settings) == []
    text = asyncio.run(srv.locus_search(query="claims ledger"))
    assert "claims" in text and "Ranking:" not in text
    assert sidecars(settings) == []  # a meaning-only search leaves no second copy of the text


def test_a_file_the_question_names_is_found_although_its_text_never_says_so(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    target = str(notes / "grant" / "claims-ledger.md")
    vector = embedder.embed_query("claims ledger")
    meaning = [h.path for h in store.query(vector, k=10)]
    assert target not in meaning  # the premise: by meaning alone it is not in the first ten
    top = ranked_paths(store, settings, embedder, "claims ledger", n=10)
    assert top.index(target) < 3
    assert len(set(top)) > 1  # and the files that talk about claims are still there


def test_the_word_index_is_built_on_first_use_from_the_vector_store_and_is_private(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    assert sidecars(settings) == []
    ranked_paths(store, settings, embedder, "claims ledger")
    (path,) = sidecars(settings)
    ranker = hybrid.ranker_for(store, settings)
    assert ranker.prepare().files().keys() == store.file_mtimes().keys()
    assert ranker.prepare().count() == store.count()
    if os.name != "nt":
        assert (path.stat().st_mode & 0o777) == 0o600


def test_a_changed_or_added_file_reaches_the_word_index_with_the_next_search(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    ranked_paths(store, settings, embedder, "claims ledger")
    (notes / "grant" / "new.md").write_text("quokkaphone launch plan for the winter", encoding="utf-8")
    (notes / "grant" / "other.md").write_text("A rewritten budget with wombatcoin spend caps. " * 6, encoding="utf-8")
    index_folder(notes, embedder, store, settings, log=QUIET)
    top = ranked_paths(store, settings, embedder, "wombatcoin quokkaphone", n=5)
    assert set(names(top[:2])) == {"new.md", "other.md"}
    ranker = hybrid.ranker_for(store, settings)
    assert ranker.prepare().files().keys() == store.file_mtimes().keys()


def test_a_deleted_file_leaves_the_word_index_and_the_results(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    target = notes / "grant" / "claims-ledger.md"
    assert str(target) in ranked_paths(store, settings, embedder, "claims ledger")
    target.unlink()
    index_folder(notes, embedder, store, settings, prune=True, log=QUIET)
    assert str(target) not in ranked_paths(store, settings, embedder, "claims ledger")
    assert str(target) not in hybrid.ranker_for(store, settings).prepare().files()


def test_a_chunk_the_store_no_longer_has_is_dropped_even_if_the_word_index_still_lists_it(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    target = str(notes / "grant" / "claims-ledger.md")
    ranker = hybrid.ranker_for(store, settings)
    assert target in ranked_paths(store, settings, embedder, "claims ledger")
    store.delete_path(target)  # the store forgets it; the word index has not caught up
    monkeypatch.setattr(ranker, "prepare", lambda: ranker._index)  # and this search does not reconcile it
    top = ranked_paths(store, settings, embedder, "zebra giraffe quokka wombat")
    assert target not in top


def test_a_question_about_the_latest_puts_the_newest_dated_file_first(tmp_path, monkeypatch):
    files = {f"handoff/{d}-close.md": f"Handoff for the next session, written {d}. Plan and open tasks. " * 4
             for d in ("2026-10-01", "2026-12-05", "2026-11-20", "2026-12-02")}  # fmt: skip
    files["other/pricing.md"] = "Pricing tiers and billing details for the product. " * 4
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, files)
    top = names(ranked_paths(store, settings, embedder, "latest handoff next session", n=4))
    assert top[0] == "2026-12-05-close.md"
    assert top[:4] == ["2026-12-05-close.md", "2026-12-02-close.md", "2026-11-20-close.md", "2026-10-01-close.md"]
    plain = names(ranked_paths(store, settings, embedder, "handoff next session", n=4))
    assert sorted(plain) == sorted(top)  # the same files; only the order is the question about the latest's


def test_without_a_date_in_the_name_the_modified_day_decides(tmp_path, monkeypatch):
    files = {f"minutes/{n}.md": "Meeting notes: decisions, owners and open questions. " * 4 for n in "abc"}
    times = {
        "minutes/a.md": day_ts(2026, 11, 1),
        "minutes/b.md": day_ts(2026, 12, 1),
        "minutes/c.md": day_ts(2026, 10, 1),
    }
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, files, times=times)
    top = names(ranked_paths(store, settings, embedder, "newest meeting notes", n=3))
    assert top == ["b.md", "a.md", "c.md"]


def test_files_touched_in_one_sitting_are_not_told_apart(tmp_path, monkeypatch):
    extra = {"a": "quartz", "b": "basalt marble", "c": "granite"}  # no two files tie exactly
    files = {f"minutes/{n}.md": "Meeting notes: decisions, owners and open questions. " * 4 + extra[n] for n in "abc"}
    times = {
        f"minutes/{n}.md": day_ts(2026, 12, 1, 9) + minutes * 60 for n, minutes in zip("abc", (5, 35, 20), strict=True)
    }
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, files, times=times)
    with_latest = names(ranked_paths(store, settings, embedder, "newest meeting notes", n=3))
    without = names(ranked_paths(store, settings, embedder, "meeting notes", n=3))
    assert with_latest == without


def test_files_touched_at_different_hours_of_one_day_come_latest_first(tmp_path, monkeypatch):
    files = {f"minutes/{n}.md": "Meeting notes: decisions, owners and open questions. " * 4 for n in "abc"}
    times = {f"minutes/{n}.md": day_ts(2026, 12, 1, hour) for n, hour in zip("abc", (9, 17, 13), strict=True)}
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, files, times=times)
    assert names(ranked_paths(store, settings, embedder, "latest meeting notes", n=3)) == ["b.md", "c.md", "a.md"]


def test_scores_stay_the_meaning_similarity_of_each_chunk(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    vector = embedder.embed_query("claims ledger")
    everything = {(h.path, h.chunk_index): h.score for h in store.query(vector, k=100)}
    hits = hybrid.ranker_for(store, settings).rank("claims ledger", vector, 10)
    assert hits
    for hit in hits:
        assert hit.score == pytest.approx(everything[(hit.path, hit.chunk_index)], abs=2e-3)
    assert any(h.score < max(everything.values()) - 0.2 for h in hits)  # a lifted file need not look similar


# --- through the tool and the commands -------------------------------------------------------------------------


def test_the_search_tool_says_when_the_hybrid_ranking_made_the_order(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybrid")
    text = asyncio.run(srv.locus_search(query="claims ledger", top_k=5))
    assert "Ranking: hybrid (meaning, words and file names)" in text
    assert "claims-ledger.md" in text
    # a date window keeps the meaning-only ranking and says nothing about hybrid
    windowed = asyncio.run(srv.locus_search(query="claims ledger", modified_after="2000-01-01"))
    assert "Ranking:" not in windowed
    ordered = asyncio.run(srv.locus_search(query="claims ledger", order="modified_desc"))
    assert "Ranking:" not in ordered


def test_a_mode_that_is_not_one_of_the_two_is_an_error_not_a_guess(tmp_path, monkeypatch):
    make_world(tmp_path, monkeypatch, LEDGER_FILES)
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybird")
    text = asyncio.run(srv.locus_search(query="claims ledger"))
    assert text.startswith("Error: LOCUS_SEARCH_MODE must be one of dense, hybrid")


def test_the_folder_rules_hide_a_file_from_the_hybrid_ranking_as_from_the_default_one(tmp_path, monkeypatch):
    files = {**LEDGER_FILES, "private/claims-ledger.md": "Secret register: zebra giraffe quokka wombat. " * 6}
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, files)
    policy = settings.data_dir / "policy.toml"
    policy.parent.mkdir(parents=True, exist_ok=True)
    policy.write_text(f'[deny]\npaths = ["{notes / "private"}"]\n', encoding="utf-8")
    os.utime(policy, ns=(time.time_ns() + 5_000_000_000, time.time_ns() + 5_000_000_000))
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybrid")
    text = asyncio.run(srv.locus_search(query="claims ledger", top_k=8))
    assert "grant/claims-ledger.md" in text and "private/claims-ledger.md" not in text
    assert "Secret register" not in text


def test_the_query_command_takes_a_mode_and_refuses_a_bad_one(tmp_path, monkeypatch, capsys):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "_components", lambda s: (embedder, store))

    def run(*argv: str) -> int:
        args = cli.build_parser().parse_args(["query", *argv])
        return args.func(args)

    assert run("claims ledger", "-k", "3", "--mode", "hybrid") == 0
    out = capsys.readouterr().out
    assert "grant/claims-ledger.md" in out
    assert run("claims ledger", "--mode", "hybird") == cli.EXIT_USAGE
    assert "--mode must be one of dense, hybrid" in capsys.readouterr().err
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "nope")
    assert run("claims ledger") == cli.EXIT_USAGE


def test_the_json_service_follows_the_mode_without_changing_its_shape(tmp_path, monkeypatch):
    from locus.service import Engine, ServiceError

    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    engine = Engine(components=lambda: (embedder, store, settings))
    plain = engine.search("claims ledger", k=3, freshen=False).to_dict()
    hybrid_result = engine.search("claims ledger", k=3, freshen=False, mode="hybrid").to_dict()
    assert set(plain) == set(hybrid_result)
    required = {"path", "chunk_index", "score", "text"}
    allowed = required | {"modified", "page", "truncated", "also_in", "also_in_more"}
    for result in (plain, hybrid_result):
        for hit in result["results"]:
            assert required <= set(hit) <= allowed  # the same fields as a meaning-only hit, nothing added
    assert any(h["path"].endswith("grant/claims-ledger.md") for h in hybrid_result["results"])
    with pytest.raises(ServiceError) as err:
        engine.search("claims ledger", k=3, freshen=False, mode="hybird")
    assert err.value.code == "invalid_request"
    json.dumps(hybrid_result, ensure_ascii=False)


# --- when the word index cannot be used ------------------------------------------------------------------------


def test_a_failing_word_index_costs_the_ranking_and_nothing_else(tmp_path, monkeypatch, capsys):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    ranker = hybrid.ranker_for(store, settings)
    ranker.prepare()
    calls = []

    def boom(self, *args, **kwargs):
        calls.append(1)
        raise lx.LexicalQueryError("disk I/O error")

    real_query = lx.LexicalIndex.query
    monkeypatch.setattr(lx.LexicalIndex, "query", boom)
    vector = embedder.embed_query("claims ledger")
    dense = [(h.path, h.chunk_index) for h in store.query(vector, k=hybrid.DEPTH)[:5]]
    got = [(h.path, h.chunk_index) for h in ranker.rank("claims ledger", vector, 5)]
    assert got == dense  # this search used meaning only
    assert "searching by meaning only" in capsys.readouterr().err
    again = ranker.rank("claims ledger", vector, 5)
    assert [(h.path, h.chunk_index) for h in again] == dense
    assert len(calls) == 1  # inside the retry window the word index is not asked again ...
    assert capsys.readouterr().err == ""  # ... and nothing more is logged
    monkeypatch.setattr(lx.LexicalIndex, "query", real_query)  # the word index works again ...
    ranker._off_until = 0.0  # ... and the retry window is over: the next search uses it
    again = ranker.rank("claims ledger", vector, 10)
    assert any(h.path.endswith("grant/claims-ledger.md") for h in again)


def test_a_sqlite_without_fts5_means_meaning_only_and_one_log_line(tmp_path, monkeypatch, capsys):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    none = lx.Capabilities("3.0.0", False, frozenset(), False)
    monkeypatch.setattr(lx, "default_capabilities", lambda: none)
    ranker = hybrid.ranker_for(store, settings)
    vector = embedder.embed_query("claims ledger")
    dense = [(h.path, h.chunk_index) for h in store.query(vector, k=hybrid.DEPTH)[:5]]
    assert [(h.path, h.chunk_index) for h in ranker.rank("claims ledger", vector, 5)] == dense
    err = capsys.readouterr().err
    assert err.count("searching by meaning only") == 1 and "FTS5" in err
    assert sidecars(settings) == []  # nothing was left behind
    ranker.rank("claims ledger", vector, 5)
    assert capsys.readouterr().err == ""


def test_the_serve_warm_up_prepares_the_word_index_only_when_hybrid_is_asked_for(tmp_path, monkeypatch):
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, LEDGER_FILES)
    assert srv._hybrid_requested() is False
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybrid")
    assert srv._hybrid_requested() is True
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybird")
    assert srv._hybrid_requested() is False  # a bad value is the search's to report
    monkeypatch.setenv("LOCUS_SEARCH_MODE", "hybrid")
    hybrid.prepare(store, settings)
    assert len(sidecars(settings)) == 1
    assert hybrid.ranker_for(store, settings).prepare().count() == store.count()
