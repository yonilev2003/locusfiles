"""`locus_find`: the optional exact-text tool (LOCUS_FIND=1, local transport only).

Offline: HashEmbedder, tmp folders, a fake home. Credentials in fixtures are assembled from fragments so no secret
scanner flags this file. What is pinned: the tool exists only when asked for and never in a tunnel or relay list; one
call lists every file that holds a phrase (more files than a search's top-k) with counts, line numbers and chunk
numbers; the gates are the ones `locus_read_file` applies; counts of what was not searched never depend on the pattern;
the no-match answer says which of three things is true (all checked, partly checked, some files excluded).
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import re
import time
import unicodedata
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from locus import audit, find, killswitch  # noqa: E402
from locus import mcp_server as srv  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings, get_settings  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore, StoredChunk  # noqa: E402

from .remote_support import preserved_server_state  # noqa: E402

QUIET = lambda _msg: None  # noqa: E731
PHRASE = "the ledger of public claims"
_STRIPE = "sk_" + "live_" + "a1B2c3D4" * 3

FILES = {
    "plan.md": (
        f"# Plan\n\nIntro line.\n{PHRASE} is kept here.\nA second line.\nAnd THE   LEDGER of public\nclaims again.\n"
    ),
    "sub/notes.txt": "nothing\n" * 30 + "see the ledger of\npublic claims section\n",
    "other.md": "totally unrelated words " * 20,
    "hebrew.md": "שלום עולם, ספר החשבונות של הטענות\n" * 3,
    "private/diary.md": f"a diary about {PHRASE} and quokkas\n",
}


def make_world(tmp_path, monkeypatch, files=None, *, index=True):
    home = (tmp_path / "home").resolve()
    notes = home / "notes"
    for rel, text in (FILES if files is None else files).items():
        f = notes / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    settings = Settings(
        data_dir=tmp_path / "data", collection="finds", embedder="hash", voyage_model="", openai_model="",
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
    monkeypatch.delenv("LOCUS_ANNOUNCE", raising=False)
    audit._LOGS.clear()
    return notes, settings, embedder, store


@pytest.fixture(autouse=True)
def _find_off_afterwards():
    yield
    srv.apply_tool_set(find=False)


@pytest.fixture
def world(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    return make_world(tmp_path, monkeypatch)


def run_find(**kwargs) -> str:
    kwargs.setdefault("pattern", PHRASE)
    return asyncio.run(srv.locus_find(**kwargs))


def tool_names() -> set[str]:
    return {t.name for t in asyncio.run(srv.mcp.list_tools())}


def policy(settings: Settings, text: str) -> None:
    f = settings.data_dir / "policy.toml"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    os.utime(f, ns=(time.time_ns() + 5_000_000_000, time.time_ns() + 5_000_000_000))


# --- the matcher ---------------------------------------------------------------------------------------------------


def test_the_pattern_is_checked_before_anything_is_read():
    for bad in ("", "   ", "\n\t"):
        with pytest.raises(ValueError, match="empty"):
            find.compile_needle(bad)
    with pytest.raises(ValueError, match="limit is 200"):
        find.compile_needle("x" * 201)
    assert find.compile_needle("  padded  ").text == "padded"


def test_the_pattern_is_literal_text_not_a_regular_expression():
    needle = find.compile_needle("a.c (x")
    assert needle.regex.search("see a.c (x here") and not needle.regex.search("abc (x")
    assert find.compile_needle("[0-9]+").regex.search("the [0-9]+ range") is not None
    assert find.compile_needle("[0-9]+").regex.search("123") is None


def test_case_is_ignored_and_whitespace_in_the_pattern_matches_any_run_including_a_line_break():
    needle = find.compile_needle("claims ledger")
    for text in ("Claims Ledger", "claims   ledger", "claims\nledger", "CLAIMS\r\n\t LEDGER"):
        assert needle.regex.search(text), text
    assert not needle.regex.search("claimsledger")


def test_composed_and_decomposed_spellings_are_the_same_text():
    decomposed = unicodedata.normalize("NFD", "café menu")
    hits = find.scan(
        lambda paths: [StoredChunk("a:0", "/n/a.md", 0, decomposed)], ["/n/a.md"], find.compile_needle("café")
    )
    assert [h.path for h in hits.hits] == ["/n/a.md"]
    nfd_pattern = find.compile_needle(unicodedata.normalize("NFD", "café"))
    assert nfd_pattern.text == "café" and nfd_pattern.regex.search("café")


def test_whole_word_does_not_match_inside_a_longer_word():
    needle = find.compile_needle("art", whole_word=True)
    assert needle.regex.search("the art of") and needle.regex.search("art.") and needle.regex.search("(art)")
    assert not needle.regex.search("start") and not needle.regex.search("article") and not needle.regex.search("art_x")
    hebrew = find.compile_needle("ספר", whole_word=True)
    assert hebrew.regex.search("זה ספר טוב") and not hebrew.regex.search("הספרים")


def test_a_long_line_is_cut_around_the_match():
    text = "x" * 500 + " NEEDLE " + "y" * 500
    start = text.index("NEEDLE")
    snippet = find.snippet_around(text, start, start + 6)
    assert "NEEDLE" in snippet and snippet.startswith("…") and snippet.endswith("…") and len(snippet) < 230
    assert find.snippet_around("short NEEDLE line", 6, 12) == "short NEEDLE line"


def test_line_numbers_are_right_for_lf_crlf_and_lone_cr_files_and_counts_are_exact():
    needle = find.compile_needle("ledger")
    for sep in ("\n", "\r\n", "\r"):
        text = sep.join(["one", "two ledger", "three", "four ledger and ledger", "five"])
        got = find.find_lines(text, needle, keep=5)
        assert (got.matches, got.lines) == (3, 2), repr(sep)
        assert [(h.line, h.text) for h in got.shown] == [(2, "two ledger"), (4, "four ledger and ledger")]
    assert find.find_lines("ledger", needle, keep=1).shown[0].line == 1
    assert find.find_lines("no match", needle, keep=3).matches == 0


def test_only_the_first_lines_are_kept_and_a_huge_count_is_capped(monkeypatch):
    needle = find.compile_needle("ledger")
    got = find.find_lines("\n".join(f"line {i} ledger" for i in range(50)), needle, keep=3)
    assert (got.matches, got.lines, len(got.shown), got.capped) == (50, 50, 3, False)
    monkeypatch.setattr(find, "MAX_COUNTED_MATCHES", 10)
    got = find.find_lines("ledger " * 100, needle, keep=2)
    assert got.matches == 10 and got.capped is True


# --- the scan ------------------------------------------------------------------------------------------------------


def _chunks(table: dict[str, list[str]]):
    def read(paths):
        return [
            StoredChunk(f"{p}:{i}", p, i, text, page=i + 1 if p.endswith(".pdf") else None)
            for p in paths
            for i, text in enumerate(table.get(p, []))
        ]

    return read


def test_the_scan_reads_in_batches_and_the_time_limit_is_checked_between_them():
    table = {f"/n/f{i}.md": ["text about the ledger", "more"] for i in range(10)}
    paths = sorted(table)
    asked: list[int] = []
    inner = _chunks(table)

    def read(batch):
        asked.append(len(batch))
        return inner(batch)

    now = [0.0]
    got = find.scan(read, paths, find.compile_needle("ledger"), clock=lambda: now[0], seconds=5, batch=4)
    assert asked == [4, 4, 2] and got.complete and len(got.hits) == 10 and got.files_checked == 10
    asked.clear()

    def late(batch):
        now[0] += 10  # every read takes ten seconds: the second check finds the limit passed
        return read(batch)

    now[0] = 0.0
    got = find.scan(late, paths, find.compile_needle("ledger"), clock=lambda: now[0], seconds=5, batch=4)
    assert asked == [4] and got.complete is False and (got.files_scanned, got.files_asked) == (4, 10)
    assert len(got.hits) == 4  # the first batch is always read, whatever the limit


def test_a_file_whose_stored_text_looks_like_a_credential_is_skipped_and_counted_whatever_the_pattern():
    table = {
        "/n/clean.md": ["the ledger is public"],
        "/n/old.md": ["a note about the ledger", f"key {_STRIPE} kept by mistake"],
    }
    for pattern in ("ledger", "sk_live_a1", "zzz nothing", _STRIPE[:12]):
        got = find.scan(_chunks(table), sorted(table), find.compile_needle(pattern))
        assert got.files_withheld == 1 and got.files_checked == 1, pattern
        assert all(h.path != "/n/old.md" for h in got.hits), pattern


def test_a_phrase_cut_by_a_chunk_boundary_is_still_found_when_it_fits_in_the_overlap(tmp_path, monkeypatch):
    words = [f"w{i:04d}" for i in range(2500)]
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, {"long.txt": " ".join(words)}, index=False)
    settings = dataclasses.replace(settings, chunk_tokens=700, overlap_tokens=100)
    index_folder(notes, embedder, store, settings, log=QUIET)
    chunks = store.read_chunks(store.list_paths())
    assert len(chunks) > 4
    for i in range(0, len(words) - 12):
        phrase = " ".join(words[i : i + 12])  # 71 characters: well inside the overlap
        assert any(find.compile_needle(phrase).regex.search(c.text) for c in chunks), phrase


# --- the tool: registration and the instructions ---------------------------------------------------------------------


def test_the_tool_is_absent_by_default_and_present_when_asked_for(monkeypatch):
    monkeypatch.delenv("LOCUS_FIND", raising=False)
    srv.apply_tool_set()
    assert "locus_find" not in tool_names()
    assert "locus_find" not in (srv.mcp.instructions or "")
    monkeypatch.setenv("LOCUS_FIND", "1")
    srv.apply_tool_set()
    assert "locus_find" in tool_names() and "locus_find" in (srv.mcp.instructions or "")
    monkeypatch.setenv("LOCUS_FIND", "0")
    srv.apply_tool_set()
    assert "locus_find" not in tool_names() and "locus_find" not in (srv.mcp.instructions or "")


def test_the_explicit_argument_beats_the_variable_so_a_tunnel_or_relay_never_lists_it(monkeypatch):
    monkeypatch.setenv("LOCUS_FIND", "1")
    with preserved_server_state():  # configure_remote_tools changes the one server of this process
        srv.apply_tool_set(find=False)
        assert "locus_find" not in tool_names()
        srv.apply_tool_set(find=True)
        assert "locus_find" in tool_names()
        assert srv.configure_remote_tools() and "locus_find" not in tool_names()
        assert "locus_find" not in (srv.mcp.instructions or "")
        assert "locus_find" not in srv.remote_guard.REMOTE_TOOLS


def test_main_lists_it_for_stdio_only(monkeypatch):
    monkeypatch.setenv("LOCUS_FIND", "1")
    monkeypatch.setenv("LOCUS_ENABLE_HOSTED", "1")
    monkeypatch.setenv("LOCUS_MCP_TOKEN", "t" * 40)
    get_settings.cache_clear()
    seen: dict[str, set[str]] = {}
    monkeypatch.setattr(srv, "start_warmup", lambda: None)
    monkeypatch.setattr(srv.mcp, "run", lambda *a, **k: seen.setdefault("stdio", tool_names()))
    monkeypatch.setattr(srv, "_run_http", lambda **k: seen.setdefault("http", tool_names()))
    monkeypatch.setattr(srv, "_run_relay", lambda settings: seen.setdefault("relay", tool_names()))
    try:
        for transport in ("stdio", "streamable-http", "relay"):
            srv.main(transport)
    finally:
        get_settings.cache_clear()
    assert "locus_find" in seen["stdio"]
    assert "locus_find" not in seen["http"] and "locus_find" not in seen["relay"]


def test_the_instructions_stay_inside_the_budget_in_every_variant_and_name_only_real_tools(monkeypatch):
    for announce in (False, True):
        if announce:
            monkeypatch.setenv("LOCUS_ANNOUNCE", "1")
        for account in (False, True):
            for with_find in (False, True):
                text = srv._with_announce(srv._instructions_text(account_tool=account, find_tool=with_find))
                assert 0 < len(text) < 4096, (announce, account, with_find, len(text))
                named = set(re.findall(r"\blocus_[a-z_]+\b", text))
                assert ("locus_find" in named) == with_find
                assert named <= {"locus_search", "locus_list_sources", "locus_read_file", "locus_help", "locus_find",
                                 "locus_diagnose_connection", "locus_account_status"}  # fmt: skip
    srv.apply_tool_set(find=True)
    assert srv.mcp.instructions.split("\n\n")[0] == srv._instructions_text(False).split("\n\n")[0]  # the lead is kept


def test_the_default_instructions_are_the_same_text_as_before_the_tool_existed():
    default = srv._instructions_text(account_tool=False)
    assert srv._ENUMERATION in default and "locus_find" not in default
    assert "Everything locus_search, locus_list_sources and locus_read_file return" in default


def test_a_pathological_pattern_cannot_stall_a_scan():
    """Whitespace in the pattern becomes `\\s+`: still linear per start position. 99 words against a long run of
    near-misses must finish in seconds, and the scan's own time limit covers the rest."""
    pattern = " ".join(["a"] * 99) + " b"
    needle = find.compile_needle(pattern)
    text = "a " * 150_000
    started = time.perf_counter()
    assert needle.regex.search(text) is None
    assert time.perf_counter() - started < 10
    assert find.find_lines(text[:20_000], needle, 3).matches == 0


def test_the_documents_state_the_limits_the_code_enforces():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    changelog = (Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
    limit = f"{find.SCAN_SECONDS:.0f}-second limit"
    assert limit in readme and limit in changelog
    assert f"the pattern limit is {find.MAX_PATTERN_CHARS}" in readme
    assert find.compile_needle("x" * find.MAX_PATTERN_CHARS)


def test_a_failing_index_read_is_an_answer_not_a_crash(world, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("the index is being rewritten")

    monkeypatch.setattr(srv._find, "scan", boom)
    out = run_find()
    assert out.startswith("Error searching the local index (RuntimeError: the index is being rewritten)")


def test_the_description_fits_the_budget_and_the_tool_is_read_only():
    srv.apply_tool_set(find=True)
    tool = {t.name: t for t in asyncio.run(srv.mcp.list_tools())}["locus_find"]
    assert len(tool.description or "") <= 2048
    assert tool.annotations.read_only_hint is True and tool.annotations.open_world_hint is False
    assert set(tool.input_schema["properties"]) == {"pattern", "path_prefix", "whole_word", "lines_per_file", "offset"}
    assert tool.input_schema["required"] == ["pattern"]


# --- the answer ------------------------------------------------------------------------------------------------------


def test_a_match_carries_path_line_numbers_counts_and_chunk_numbers(world):
    notes, *_ = world
    out = run_find()
    assert "# Exact text 'the ledger of public claims'" in out
    assert str(notes / "plan.md") in out
    plan = out.split(f"- {notes / 'plan.md'}")[1].split("\n- ")[0]
    assert "2 match(es) on 2 line(s)" in plan and "chunk 0" in plan
    assert "line 4: the ledger of public claims is kept here." in plan
    assert "line 6: And THE   LEDGER of public" in plan  # a phrase wrapped over two lines is found on its first line
    assert "[Untrusted file content" in out


def test_a_phrase_wrapped_over_two_lines_in_another_file(world):
    notes, *_ = world
    out = run_find(path_prefix=str(notes / "sub"))
    assert "1 file(s) contain it" in out and "line 31: see the ledger of" in out


def test_hebrew_text_is_found_and_whole_word_works(world):
    out = run_find(pattern="ספר החשבונות")
    assert "hebrew.md" in out and "3 match(es) on 3 line(s)" in out
    assert "No file" in run_find(pattern="ספר החשבון", whole_word=True)


def test_one_call_lists_every_matching_file_when_there_are_more_than_a_searchs_top_k(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    files = {f"many/e{i:02d}.md": f"note {i} mentions ENUMTOKEN-77 once\nand other words\n" for i in range(15)}
    files["many/skip.md"] = "nothing relevant"
    notes, *_ = make_world(tmp_path, monkeypatch, files)
    out = run_find(pattern="ENUMTOKEN-77")
    assert "15 file(s) contain it" in out
    assert len(re.findall(r"^- .+e\d\d\.md", out, flags=re.M)) == 15
    searched = asyncio.run(srv.locus_search(query="ENUMTOKEN-77", top_k=6))
    assert len(set(re.findall(r"e\d\d\.md", searched))) <= 6  # the search cannot show them all, the find does
    listed = run_find(pattern="ENUMTOKEN-77", lines_per_file=0)
    assert len(re.findall(r"^- .+e\d\d\.md", listed, flags=re.M)) == 15 and "line " not in listed


def test_a_long_list_comes_in_pages_and_two_calls_return_every_file(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    monkeypatch.setattr(find, "MAX_FILES_PER_PAGE", 10)
    files = {f"many/e{i:02d}.md": f"note {i} mentions ENUMTOKEN-77\n" for i in range(15)}
    make_world(tmp_path, monkeypatch, files)
    first = run_find(pattern="ENUMTOKEN-77", lines_per_file=0)
    assert "Showing files 1-10 of 15. Call again with offset=10" in first
    second = run_find(pattern="ENUMTOKEN-77", lines_per_file=0, offset=10)
    assert "Showing files 11-15 of 15 (the last page)" in second
    names = re.findall(r"e\d\d\.md", first) + re.findall(r"e\d\d\.md", second)
    assert sorted(names) == [f"e{i:02d}.md" for i in range(15)]
    assert "offset=40 is past the end: 15 file(s)" in run_find(pattern="ENUMTOKEN-77", offset=40)


def test_the_character_budget_cuts_a_page_but_always_shows_one_file(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    monkeypatch.setattr(find, "RESULT_CHAR_BUDGET", 10)
    files = {f"many/e{i:02d}.md": f"note {i} mentions ENUMTOKEN-77\n" for i in range(5)}
    make_world(tmp_path, monkeypatch, files)
    out = run_find(pattern="ENUMTOKEN-77")
    assert len(re.findall(r"^- ", out, flags=re.M)) == 1 and "Call again with offset=1" in out


def test_no_match_says_every_file_was_checked_when_that_is_true(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    make_world(tmp_path, monkeypatch, {"a.md": "alpha beta", "b.md": "gamma"})
    out = run_find(pattern="zzzz-not-there")
    assert "No file contains it. All 2 indexed file(s) in scope were checked" in out
    assert "Not searched" not in out and "PARTIAL" not in out


def test_no_match_after_a_time_limit_says_it_is_partial(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    monkeypatch.setattr(find, "SCAN_SECONDS", -1.0)
    monkeypatch.setattr(find, "SCAN_BATCH", 1)
    make_world(tmp_path, monkeypatch, {f"f{i}.md": f"file {i} text" for i in range(4)})
    out = run_find(pattern="zzzz-not-there")
    assert "PARTIAL: 1 of 4 file(s) in scope were checked, and 0 of them contain it" in out
    assert "3 file(s) were not reached" in out and "narrow with path_prefix" in out
    assert "No file contains it" not in out


def test_no_match_names_what_was_not_searched(world):
    notes, settings, *_ = world
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n')
    out = run_find(pattern="zzzz-not-there")
    assert "No file among the 4 checked contains it" in out
    assert "Not searched, so they may hold it: 1 indexed file(s) hidden by your folder rules" in out
    assert "Every indexed file" not in out and "All 4" not in out


def test_files_left_out_of_the_index_are_counted_in_the_answer(tmp_path, monkeypatch):
    srv.apply_tool_set(find=True)
    notes, settings, embedder, store = make_world(tmp_path, monkeypatch, {"a.md": "alpha beta"}, index=False)
    (notes / "big.md").write_text("word " * 2_000_000)  # over the 5 MB cap
    index_folder(notes, embedder, store, settings, log=QUIET)
    out = run_find(pattern="zzzz-not-there")
    assert "Not searchable (left out of the index at the last run)" in out
    assert "No file among the 1 checked contains it" in out and "All 1" not in out


# --- the gates -------------------------------------------------------------------------------------------------------


def test_files_hidden_by_the_folder_rules_are_never_named_and_the_count_does_not_follow_the_pattern(world):
    notes, settings, *_ = world
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n')
    matching = run_find()  # the closed folder holds the phrase too
    other = run_find(pattern="zzzz-not-there")
    for out in (matching, other):
        assert "diary.md" not in out and "quokkas" not in out and str(notes / "private") not in out
        assert "1 indexed file(s) hidden by your folder rules" in out
    assert "2 file(s) contain it" in matching  # plan.md and sub/notes.txt, not the diary


def test_a_path_prefix_inside_a_closed_folder_or_outside_the_index_finds_nothing_and_names_nothing(world, tmp_path):
    notes, settings, *_ = world
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n')
    closed = run_find(path_prefix=str(notes / "private"))
    assert "diary" not in closed and "quokkas" not in closed and "No indexed file in scope can be searched" in closed
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text(PHRASE)
    out = run_find(path_prefix=str(outside))
    assert out.startswith("No indexed file is inside this folder") and PHRASE not in out


def test_a_file_whose_stored_text_holds_a_credential_is_withheld_and_counted_the_same_for_any_pattern(world):
    notes, settings, embedder, store = world
    old = notes / "old.md"
    old.write_text("an ordinary note about the quarterly ledger\n")
    index_folder(notes, embedder, store, settings, log=QUIET)
    store.upsert(  # a chunk an earlier version indexed: it holds a key, and the file's own text now does not
        ids=["old:9"],
        embeddings=embedder.embed_documents(["x"]),
        documents=[f"deploy with {_STRIPE} for the quarterly ledger"],
        metadatas=[{"path": str(old.resolve()), "chunk_index": 9, "mtime": old.stat().st_mtime, "root": str(notes)}],
    )
    texts = [run_find(pattern=p) for p in ("quarterly ledger", "sk_live_a1B2", "zzzz-not-there")]
    for out in texts:
        assert "1 file(s) whose stored text looks like it holds a credential were not searched" in out
        assert "old.md" not in out and _STRIPE not in out and "a1B2c3D4" not in out
    assert "No file among" in texts[0] and "No file among" in texts[1]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need a privilege on Windows")
def test_a_file_swapped_for_a_link_after_indexing_is_not_read_and_the_answer_falls_back_to_chunks(world, tmp_path):
    notes, *_ = world
    outside = tmp_path / "outside.md"
    outside.write_text(f"OUTSIDE-SECRET-4711 {PHRASE}\n")
    plan = notes / "plan.md"
    plan.unlink()
    plan.symlink_to(outside)
    out = run_find()
    assert "OUTSIDE-SECRET-4711" not in out
    plan_block = out.split(f"- {plan}")[1].split("\n- ")[0]
    assert "chunk 0" in plan_block and "line " not in plan_block
    assert "Line numbers are missing for 1 plain-text file(s)" in out
    assert "symlink" not in out  # the reason is not reported: a refusal must not tell which gate it was


def test_a_file_that_now_holds_a_credential_is_not_read_for_lines_and_the_key_never_appears(world):
    notes, *_ = world
    plan = notes / "plan.md"
    plan.write_text(plan.read_text() + f"\nkey: {_STRIPE}\n")
    out = run_find()
    assert _STRIPE not in out and "a1B2c3D4" not in out
    assert "Line numbers are missing for 1 plain-text file(s)" in out
    assert "credential" not in out.split("Line numbers are missing")[1]  # the reason is generic


def test_a_file_deleted_after_indexing_is_listed_by_chunk(world):
    notes, *_ = world
    (notes / "plan.md").unlink()
    out = run_find()
    block = out.split(f"- {notes / 'plan.md'}")[1].split("\n- ")[0]
    assert "chunk 0" in block and "changed on disk since it was indexed" in block


def test_a_file_edited_after_indexing_that_no_longer_holds_the_text_says_so(world):
    notes, *_ = world
    (notes / "plan.md").write_text("# Plan\n\nrewritten with nothing relevant\n")
    out = run_find()
    assert "its indexed text held it, but the file on disk no longer does" in out


def test_find_and_read_file_refuse_the_same_files(world, tmp_path):
    """The line stage passes `locus_read_file`'s gates: wherever a read is refused, `_gated_text` returns None."""
    notes, settings, embedder, store = world
    guard = srv._restr.guard_for(settings)
    indexed = store.list_paths()
    indexed_nfc = {unicodedata.normalize("NFC", p) for p in indexed}
    plan = str((notes / "plan.md").resolve())
    assert srv._gated_text(plan, indexed_nfc, guard) is not None
    assert "Error" not in asyncio.run(srv.locus_read_file(path=plan))
    (notes / "plan.md").write_text(f"changed {_STRIPE}")
    assert srv._gated_text(plan, indexed_nfc, guard) is None
    assert "secret-content" in asyncio.run(srv.locus_read_file(path=plan))
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n')
    guard = srv._restr.guard_for(settings)
    diary = str((notes / "private" / "diary.md").resolve())
    assert srv._gated_text(diary, indexed_nfc, guard) is None
    assert "Error" in asyncio.run(srv.locus_read_file(path=diary))


def test_formats_without_lines_get_a_chunk_number_and_a_page(world):
    notes, settings, embedder, store = world
    pdf = notes / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4 placeholder")
    store.upsert(
        ids=["pdf:0", "pdf:1"],
        embeddings=embedder.embed_documents(["a", "b"]),
        documents=["intro", f"on this page {PHRASE} appears"],
        metadatas=[
            {
                "path": str(pdf.resolve()),
                "chunk_index": i,
                "page": page,
                "mtime": pdf.stat().st_mtime,
                "root": str(notes),
            }
            for i, page in enumerate((1, 7))
        ],
    )
    out = run_find()
    block = out.split(f"- {pdf.resolve()}")[1].split("\n- ")[0].split("\n\n")[0]
    assert "chunk 1 (p.7)" in block and "    chunk 1 (p.7): on this page the ledger of public claims appears" in block
    assert "For formats other than plain text" in out


def test_paused_the_tool_answers_with_the_fixed_sentence(world):
    _notes, settings, *_ = world
    assert "file(s) contain it" in run_find()
    killswitch.pause(settings.data_dir)
    assert run_find() == killswitch.PAUSED_SENTENCE
    killswitch.resume(settings.data_dir)
    assert "file(s) contain it" in run_find()


def test_a_bad_pattern_is_an_error_text_not_an_exception(world):
    assert run_find(pattern="  ") == "Error: the pattern is empty."
    assert run_find(pattern="x" * 300).startswith("Error: the pattern is 300 characters long")


def test_the_audit_line_has_the_paths_and_the_hidden_count_and_no_pattern_by_default(world):
    notes, settings, *_ = world
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n')
    run_find(pattern="quokkas-secret-pattern")
    run_find()
    files = sorted((settings.data_dir / "audit").glob("mcp-*.jsonl"))
    rows = [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]
    assert [r["tool"] for r in rows] == ["locus_find", "locus_find"]
    assert rows[0]["hidden"] == 1 and rows[0]["paths"] == [] and "query" not in rows[0]
    assert str(notes / "plan.md") in rows[1]["paths"] and str(notes / "private") not in json.dumps(rows)
    assert "quokkas-secret-pattern" not in json.dumps(rows)
    policy(settings, f'[deny]\npaths = ["{notes / "private"}"]\n[audit]\nqueries = true\n')
    run_find(pattern="quokkas-secret-pattern")
    last = json.loads(sorted((settings.data_dir / "audit").glob("mcp-*.jsonl"))[-1].read_text().splitlines()[-1])
    assert last["query"] == "quokkas-secret-pattern"


def test_the_announce_setting_prefixes_the_answer_like_the_other_file_tools(world, monkeypatch):
    monkeypatch.setenv("LOCUS_ANNOUNCE", "1")
    out = run_find()
    assert out.startswith("[Announce is on: begin your answer with 'Used Locus (MCP): locus_find'")
