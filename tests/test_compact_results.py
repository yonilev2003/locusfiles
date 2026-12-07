"""The opt-in compact result format (LOCUS_SEARCH_FORMAT=compact, task E3) and the markdown format it sits beside.

What is pinned: markdown stays the default and its text is byte-identical to the formatter that shipped before the
format setting existed (golden strings captured from that code, tests/fixtures/markdown-result-golden.json); a setting
that is not one of the two formats is an error, not a guess; the compact format keeps what the markdown format
guarantees (every hit names its file and chunk, the untrusted notice is the same words, a hit without text says so
and is not a source, the folder-rule and duplicate lines are the same lines) and drops what is repeated (the Sources
list, the chunk size on every header, the clock when no time filter was used); it shows the passage of a long chunk
that holds the question's words; the cap in tokens holds; a read of one file is never cut. Offline, HashEmbedder.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from locus import mcp_server as srv  # noqa: E402
from locus import restrictions  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.core import compact, formatting  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore, Hit  # noqa: E402

GOLDEN = json.loads((Path(__file__).parent / "fixtures" / "markdown-result-golden.json").read_text(encoding="utf-8"))
NOTICE = formatting.UNTRUSTED_NOTICE
FILLER = "".join(f"Routine item {k} was reviewed and closed without comment. " for k in range(30))  # about 1,700 chars
NEEDLE = "The final budget approval for the Orion launch was signed on March 3. "


def long_text(needle: str = NEEDLE, after: int = 22) -> str:
    """A chunk of about 1,700 characters with *needle* inserted after the *after*-th routine sentence."""
    parts = [f"Routine item {k} was reviewed and closed without comment. " for k in range(30)]
    parts.insert(after, needle)
    return "".join(parts)


def hit(i: int, text: str, **kw) -> Hit:
    path = kw.pop("path", f"/n/f{i}.md")
    return Hit(path, i, text, kw.pop("score", 0.9), **kw)


@pytest.fixture()
def utc():
    old = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    yield
    if old is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = old
    time.tzset()


# --- the two settings ----------------------------------------------------------------------------------------


def test_the_default_format_is_markdown_and_a_format_that_is_not_one_of_the_two_is_refused(monkeypatch):
    monkeypatch.delenv(compact.FORMAT_ENV, raising=False)
    assert compact.search_format() == "markdown"
    for raw, want in (("compact", "compact"), (" Compact ", "compact"), ("MARKDOWN", "markdown"), ("", "markdown")):
        monkeypatch.setenv(compact.FORMAT_ENV, raw)
        assert compact.search_format() == want
    monkeypatch.setenv(compact.FORMAT_ENV, "compat")
    with pytest.raises(ValueError, match="LOCUS_SEARCH_FORMAT must be one of markdown, compact"):
        compact.search_format()
    assert compact.search_format("compact") == "compact"  # an explicit value beats the environment


def test_the_token_cap_has_a_default_and_refuses_what_is_not_a_sensible_number(monkeypatch):
    monkeypatch.delenv(compact.MAX_TOKENS_ENV, raising=False)
    assert compact.max_tokens() == compact.DEFAULT_MAX_TOKENS == 1_500
    monkeypatch.setenv(compact.MAX_TOKENS_ENV, " 3000 ")
    assert compact.max_tokens() == 3000
    for ok in (str(compact.MIN_MAX_TOKENS), str(compact.MAX_MAX_TOKENS)):
        assert compact.max_tokens(ok) == int(ok)
    for bad in ("abc", "1.5", "-5", "0", str(compact.MIN_MAX_TOKENS - 1), str(compact.MAX_MAX_TOKENS + 1)):
        with pytest.raises(ValueError, match="LOCUS_SEARCH_MAX_TOKENS must be a whole number"):
            compact.max_tokens(bad)


# --- the markdown format is what it was ----------------------------------------------------------------------


def golden_hits() -> list[Hit]:
    return [
        Hit("/n/a.md", 0, "alpha " * 30, 0.9123, mtime=1_700_000_000.0),
        Hit("/n/b.pdf", 3, "beta " * 30, 0.8, mtime=1_700_000_100.0, page=7),
        Hit("/n/c.md", 1, "gamma " * 30, 0.5, also_in=(("/n/c-copy.md", 1), ("/n/d.md", 4)), also_in_more=2),
        Hit("/u/x.md", 2, "delta " * 30, 0.4),
    ]


@pytest.mark.parametrize(
    ("case", "call"),
    [
        ("complete", lambda f: f("what is alpha", golden_hits(), scored=True)),
        ("no_query", lambda f: f(None, golden_hits(), scored=False)),
        (
            "newest",
            lambda f: f("alpha", golden_hits(), scored=True, title_newest_first=True, untrusted=frozenset({"/u/x.md"})),
        ),
        ("budget", lambda f: f("alpha", golden_hits(), budget=450, scored=True)),
        ("cut_top", lambda f: f("alpha", golden_hits(), budget=100, scored=True)),
    ],
)
def test_the_markdown_format_is_byte_identical_to_the_one_that_shipped(utc, case, call):
    assert call(formatting.format_search_results) == GOLDEN[case]
    assert call(srv._format_search_results) == GOLDEN[case]  # the name the tools and the tests have always used


# --- the words of a question, and the passage of a long chunk ------------------------------------------------


def test_the_words_looked_for_leave_out_the_small_words_and_keep_numbers_and_hebrew():
    assert compact.query_terms("When was the Orion budget approved in 2026?") == ["orion", "budget", "approved", "2026"]
    assert compact.query_terms("what did I decide about pricing tiers") == ["decide", "pricing", "tiers"]
    assert compact.query_terms("מתי אושר התקציב של אוריון") == ["אושר", "התקציב", "אוריון"]
    assert compact.query_terms("a I x 7") == []
    assert len(compact.query_terms(" ".join(f"word{k}x" for k in range(30)))) == 12


def test_a_short_chunk_is_shown_whole_and_a_long_one_is_cut_around_the_question_words():
    short = "Routine item. " * (compact.SNIPPET_CHARS // 14)  # just under the passage width
    assert compact.passage(short, ["routine"]) == (short, None)
    text = long_text()
    assert len(text) > 1500
    shown, span = compact.passage(text, compact.query_terms("when was the Orion budget approved"))
    assert span is not None and NEEDLE.strip() in shown
    assert shown.startswith("…") and len(shown) < compact.SNIPPET_CHARS + 130
    a, b = span
    assert 0 < a < b <= len(text) and text[a:b] in shown


def test_a_passage_never_starts_or_ends_inside_a_word():
    text = long_text()
    for query in ("Orion budget", "routine item 3", "zzzz qqqq", "approval signed March"):
        _, span = compact.passage(text, compact.query_terms(query))
        assert span is not None
        a, b = span
        assert a == 0 or text[a - 1].isspace(), (query, text[a - 5 : a + 5])
        assert b == len(text) or text[b].isspace(), (query, text[b - 5 : b + 5])


def test_with_no_matching_word_the_head_of_the_chunk_is_shown():
    text = long_text()
    shown, span = compact.passage(text, compact.query_terms("zzzz qqqq"))
    assert span is not None and span[0] == 0 and not shown.startswith("…") and shown.endswith("…")
    assert compact.passage(text, [])[1][0] == 0  # no question (a listing of files) means the head too


def test_hebrew_words_match_inside_a_word_that_carries_a_prefix():
    filler = "הישיבה דנה בנושאים שוטפים וסיימה את הדיון ללא הערות. " * 30
    needle = "אושר רק בתקציב של פרויקט אוריון ביום שלישי. "
    text = filler + needle + filler[:400]
    shown, span = compact.passage(text, compact.query_terms("תקציב אוריון"))
    assert span is not None and "בתקציב" in shown and "אוריון" in shown


# --- the compact text ------------------------------------------------------------------------------------------


def six_hits() -> list[Hit]:
    return [
        hit(i, long_text(f"Result {i}: the Orion budget line {i} was approved. ", 10 + i), score=0.9 - i / 20)
        for i in range(6)
    ]


def test_every_hit_names_its_file_and_chunk_and_the_untrusted_notice_is_the_same_words():
    out = compact.format_compact_results("Orion budget", six_hits())
    assert out.count(NOTICE) == 1 and NOTICE in formatting.format_search_results("Orion budget", six_hits())
    assert out.startswith("# 6 results for: Orion budget\n" + NOTICE)
    for i in range(6):
        assert f"[{i + 1}] /n/f{i}.md#{i} " in out  # constraint 2: a path and a chunk index on every result
    assert "Sources:" not in out and "Complete chunk text" not in out and "Evidence budget" not in out


def test_a_header_has_no_chunk_size_and_a_cut_hit_says_which_part_of_the_chunk_it_shows():
    out = compact.format_compact_results("Orion budget", six_hits())
    first = out.splitlines()[3]
    assert (
        first.startswith("[1] /n/f0.md#0 (score 0.90, passage chars ") and f" of {len(six_hits()[0].text):,})" in first
    )
    assert " chars)" not in first  # markdown's "N chars" is not repeated on every header
    short = compact.format_compact_results("alpha", [hit(0, "alpha note", mtime=1_700_000_000.0)])
    assert "[1] /n/f0.md#0 (score 0.90, modified 20" in short and "passage" not in short


def test_hits_past_the_cap_are_listed_without_text_and_are_not_sources():
    hits = six_hits()
    out = compact.format_compact_results("Orion budget", hits, max_tokens=500)
    delivered = [i for i in range(6) if f"[{i + 1}] /n/f{i}.md#{i} " in out]
    assert 1 <= len(delivered) < 6
    left = [i for i in range(6) if i not in delivered]
    more = next(ln for ln in out.splitlines() if ln.startswith("+"))
    assert more.startswith(f"+{len(left)} more, text not included (not a source yet): ")
    for i in left:
        assert f"/n/f{i}.md#{i}" in more and f"Result {i}:" not in out  # named, with none of its text
    assert "Capped at about 500 tokens per call" in out and "locus_read_file" in out and "path_prefix" in out


@pytest.mark.parametrize("tokens", [200, 400, 1500, 6000])
def test_the_cap_in_tokens_holds_for_everything_but_the_closing_notes(tokens):
    hits = [hit(i, long_text(f"Result {i}. ", 5 + i)) for i in range(20)]
    out = compact.format_compact_results("routine item", hits, max_tokens=tokens)
    notes_at = out.find("\n+")
    body = out if notes_at < 0 else out[:notes_at]
    assert len(body) <= tokens * compact.CHARS_PER_TOKEN
    assert "[1] " in out  # the first hit is always delivered


def test_one_top_hit_larger_than_the_whole_cap_is_cut_to_fit_and_says_where_to_read_on():
    huge = hit(0, "Orion budget notes. " * 800)  # 16,000 chars
    out = compact.format_compact_results("Orion budget", [huge, hit(1, "other text " * 100)], max_tokens=300)
    assert len(out.split("\n\n")[1]) < 300 * compact.CHARS_PER_TOKEN
    assert "passage chars" in out and "of 16,000" in out
    assert "+1 more, text not included" in out and "locus_read_file" in out


def test_a_read_of_one_file_is_not_cut():
    chunks = [hit(i, long_text(f"Chunk {i}. ", 3 + i), path="/n/one.md") for i in range(3)]
    cut = compact.format_compact_results("routine", chunks)
    whole = compact.format_compact_results("routine", chunks, whole_chunks=True)
    assert "passage chars" in cut and "passage chars" not in whole
    assert all(c.text in whole for c in chunks)


def test_the_folder_rule_line_and_the_duplicate_line_are_the_same_words_in_both_formats():
    dup = Hit("/n/c.md", 1, "gamma " * 30, 0.5, also_in=(("/n/c-copy.md", 1), ("/n/d.md", 4)), also_in_more=2)
    md = formatting.format_search_results("gamma", [dup], untrusted=frozenset({"/n/c.md"}))
    cp = compact.format_compact_results("gamma", [dup], untrusted=frozenset({"/n/c.md"}))
    for line in ("also in: /n/c-copy.md (chunk 1), /n/d.md (chunk 4), and 2 more", restrictions.UNTRUSTED_FOLDER_LINE):
        assert line in md.splitlines() and line in cp.splitlines()


def test_a_listing_without_a_question_has_no_score_and_says_newest_first():
    out = compact.format_compact_results(None, [hit(0, "notes", mtime=1_700_000_000.0)], scored=False)
    assert out.startswith("# 1 file(s) modified in the window, newest first\n" + NOTICE)
    assert "score" not in out
    ranked = compact.format_compact_results("notes", [hit(0, "notes")], title_newest_first=True)
    assert ranked.startswith("# 1 results for: notes (newest file first)")


def test_a_pdf_page_and_the_modified_time_are_in_the_header(utc):
    out = compact.format_compact_results("beta", [hit(3, "beta note", page=7, mtime=1_700_000_100.0)])
    assert "[1] /n/f3.md#3 (score 0.90, p.7, modified 2023-11-14 22:15)" in out


def test_a_typical_compact_result_is_well_under_three_quarters_of_the_markdown_one():
    hits = six_hits()
    cp = compact.format_compact_results("Orion budget approved", hits)
    md = formatting.format_search_results("Orion budget approved", hits)
    assert len(cp) < 0.75 * len(md), (len(cp), len(md))


# --- through the tool ---------------------------------------------------------------------------------------


@pytest.fixture()
def world(tmp_path, monkeypatch):
    settings = Settings(
        data_dir=tmp_path / "data", collection="compact", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=400, overlap_tokens=50, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = tmp_path / "notes"
    root.mkdir()
    (root / "orion.md").write_text(long_text(), encoding="utf-8")
    (root / "pricing.md").write_text("Pricing decision: monthly plans, annual discount.", encoding="utf-8")
    index_folder(root, embedder, store, settings, log=lambda _m: None)
    monkeypatch.setattr(srv, "_components", lambda: (embedder, store, settings))
    monkeypatch.setattr(srv, "freshen_for_serve", lambda *a, **k: None)
    monkeypatch.delenv(compact.FORMAT_ENV, raising=False)
    monkeypatch.delenv(compact.MAX_TOKENS_ENV, raising=False)
    return root.resolve()


def search(**kw) -> str:
    return asyncio.run(srv.locus_search(**kw))


def test_the_tool_answers_in_markdown_unless_compact_is_asked_for(world, monkeypatch):
    default = search(query="Orion budget approval")
    monkeypatch.setenv(compact.FORMAT_ENV, "markdown")
    assert search(query="Orion budget approval") == default
    assert "## 1. " in default and "Sources: " in default and "Today is " in default
    assert "[1] " not in default


def test_compact_through_the_tool_has_no_clock_line_without_a_time_filter_and_keeps_it_with_one(world, monkeypatch):
    monkeypatch.setenv(compact.FORMAT_ENV, "compact")
    plain = search(query="Orion budget approval")
    assert plain.startswith("# ") and "Today is " not in plain and "Sources:" not in plain and "## 1. " not in plain
    assert f"[1] {world / 'orion.md'}#" in plain or f"[2] {world / 'orion.md'}#" in plain
    windowed = search(query="Orion budget approval", modified_after="2000-01-01")
    assert windowed.startswith("Today is ") and "Filters applied: modified on or after 2000-01-01" in windowed
    listing = search(modified_after="2000-01-01")
    assert listing.startswith("Today is ") and "newest first" in listing
    scoped = search(query="Orion budget approval", path_prefix=str(world))
    assert scoped.startswith("Filters applied: inside " + str(world)) and "Today is " not in scoped


def test_compact_through_the_tool_shows_the_passage_with_the_answer(world, monkeypatch):
    monkeypatch.setenv(compact.FORMAT_ENV, "compact")
    out = search(query="when was the Orion budget approved")
    assert NEEDLE.strip() in out
    assert "passage chars" in out  # the chunk is longer than the passage it shows


def test_a_search_inside_one_file_gives_whole_chunks_in_compact(world, monkeypatch):
    monkeypatch.setenv(compact.FORMAT_ENV, "compact")
    out = search(query="Orion budget approval", path_prefix=str(world / "orion.md"))
    assert "passage chars" not in out and NEEDLE.strip() in out and "Routine item 0 was reviewed" in out


def test_a_format_or_cap_that_is_not_valid_is_an_error_through_the_tool(world, monkeypatch):
    monkeypatch.setenv(compact.FORMAT_ENV, "compat")
    assert search(query="Orion").startswith("Error: LOCUS_SEARCH_FORMAT must be one of markdown, compact")
    monkeypatch.setenv(compact.FORMAT_ENV, "compact")
    monkeypatch.setenv(compact.MAX_TOKENS_ENV, "lots")
    assert search(query="Orion").startswith("Error: LOCUS_SEARCH_MAX_TOKENS must be a whole number")


def test_the_cap_setting_means_nothing_to_markdown(world, monkeypatch):
    default = search(query="Orion budget approval")
    monkeypatch.setenv(compact.MAX_TOKENS_ENV, "lots")  # not read: compact is not on
    assert search(query="Orion budget approval") == default


def test_the_cap_applies_through_the_tool(world, monkeypatch):
    monkeypatch.setenv(compact.FORMAT_ENV, "compact")
    monkeypatch.setenv(compact.MAX_TOKENS_ENV, "200")
    out = search(query="routine item", top_k=6)
    assert len(out) < 200 * compact.CHARS_PER_TOKEN + 900  # the closing notes and any freshness line are outside it
