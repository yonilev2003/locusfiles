"""Exact-text search over what Locus has indexed: the engine behind the optional `locus_find` tool.

`locus_search` ranks by meaning and cuts at top-k. A question such as "which files mention X" or "how many notes say Y"
needs the opposite: every file that holds the exact words, counted, with an honest account of what was not looked at.
This module scans the stored chunk text of the files it is given (the text `locus_search` reads, so it covers every
indexed format and every hit carries its path and chunk number), and then, for the plain-text files the caller allows,
finds the line numbers in the file itself.

It knows nothing about folder rules or confinement. The caller hands it only paths that passed them, and a function
that reads a file under the same gates `locus_read_file` uses (it returns None when any gate refuses, for any reason:
the reason is never reported, so a refusal cannot be used to probe a file). The count of files it did not search because
their stored text looks like a credential does not depend on the pattern, for the same reason.

Not a regular-expression search: the pattern is escaped, compared in Unicode NFC with case ignored, and whitespace in
it matches any run of whitespace (a phrase wrapped over two lines is still found). Neighbouring chunks overlap, so a
match near a chunk edge can be listed under two chunk numbers.
"""

from __future__ import annotations

import os
import re
import time
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .ingest.parsers import TEXT_EXTENSIONS
from .ingest.store import StoredChunk
from .policy import secret_content

MAX_PATTERN_CHARS = 200
SCAN_SECONDS = 25.0  # the scan of stored text stops between batches after this long and says so
SCAN_BATCH = 250  # files whose chunks are read together
MAX_CHUNK_HITS = 20  # matching chunks kept per file (the count of matching chunks goes on)
SNIPPET_CHARS = 200  # one shown line, cut around the match
MAX_COUNTED_MATCHES = 10_000  # matches counted per file in the line stage
LINE_FILE_BYTES = 32_000_000  # a plain-text file larger than this is not read for line numbers
LINE_TOTAL_CHARS = 40_000_000  # characters read for line numbers in one call
RESULT_CHAR_BUDGET = 19_500  # the same size as locus_search's text budget
MAX_FILES_PER_PAGE = 200
MAX_CHUNKS_LISTED = 8  # chunk numbers named on a file's line

# Plain-text types whose indexed text is the file's own text, so a line number in one is a line number in the other.
# Markup (HTML, XML) is indexed as extracted text, so its matches are given by chunk only.
_MARKUP = frozenset({".html", ".htm", ".xhtml", ".xml"})
LINE_SUFFIXES: frozenset[str] = frozenset(TEXT_EXTENSIONS) - _MARKUP

ReadChunks = Callable[[Sequence[str]], list[StoredChunk]]


@dataclass(frozen=True)
class Needle:
    text: str  # the pattern as searched: Unicode NFC, trimmed
    regex: re.Pattern[str]
    whole_word: bool


def compile_needle(pattern: str, *, whole_word: bool = False) -> Needle:
    """The literal *pattern* as a matcher. Raises ValueError (its text is shown to the model) for an empty or too long
    pattern."""
    text = unicodedata.normalize("NFC", pattern).strip()
    if not text:
        raise ValueError("the pattern is empty")
    if len(text) > MAX_PATTERN_CHARS:
        raise ValueError(f"the pattern is {len(text)} characters long; the limit is {MAX_PATTERN_CHARS}")
    body = r"\s+".join(re.escape(part) for part in text.split())
    if whole_word:
        body = rf"(?<!\w){body}(?!\w)"
    return Needle(text, re.compile(body, re.IGNORECASE), whole_word)


def _nfc(text: str) -> str:
    return text if text.isascii() else unicodedata.normalize("NFC", text)


def snippet_around(text: str, start: int, end: int, width: int = SNIPPET_CHARS) -> str:
    """The line of *text* that holds the match [start, end), cut to about *width* characters around the match (with an
    ellipsis where text was left off)."""
    first = text.rfind("\n", 0, start) + 1
    last = text.find("\n", start)
    if last == -1:
        last = len(text)
    end = min(end, last)
    if last - first <= width:
        return text[first:last].strip()
    room = max(width - (end - start), 0)
    left = min(room // 2, start - first)
    right = min(room - left, last - end)
    left = min(room - right, start - first)
    a, b = start - left, end + right
    return ("…" if a > first else "") + text[a:b].strip() + ("…" if b < last else "")


@dataclass
class ChunkHit:
    index: int
    page: int | None
    snippet: str


@dataclass
class FileHit:
    path: str
    chunks: list[ChunkHit] = field(default_factory=list)  # at most MAX_CHUNK_HITS, in chunk order
    n_chunks: int = 0  # every chunk of the file that holds the text


@dataclass
class Scan:
    hits: list[FileHit]
    files_asked: int
    files_scanned: int = 0  # read and looked at, including the withheld ones
    files_withheld: int = 0  # skipped because their stored text looks like a credential: counted, never named
    complete: bool = True  # False when the time limit ended the scan before every file was reached

    @property
    def files_checked(self) -> int:
        return self.files_scanned - self.files_withheld


def scan(
    read_chunks: ReadChunks,
    paths: Sequence[str],
    needle: Needle,
    *,
    clock: Callable[[], float] = time.monotonic,
    seconds: float = SCAN_SECONDS,
    batch: int = SCAN_BATCH,
) -> Scan:
    """Look for *needle* in the stored chunk text of *paths*, in the order given. A file with any chunk that looks like
    a credential is skipped whole and counted, whatever the pattern is. At least one batch is always read; the time
    limit is checked between batches."""
    out = Scan(hits=[], files_asked=len(paths))
    deadline = clock() + seconds
    for start in range(0, len(paths), batch):
        if start and clock() >= deadline:
            out.complete = False
            break
        wanted = paths[start : start + batch]
        grouped: dict[str, list[StoredChunk]] = {}
        for chunk in read_chunks(wanted):
            grouped.setdefault(chunk.path, []).append(chunk)
        for path in wanted:
            out.files_scanned += 1
            chunks = grouped.get(path, [])
            if any(secret_content(c.text) for c in chunks):
                out.files_withheld += 1
                continue
            hit: FileHit | None = None
            for chunk in chunks:
                text = _nfc(chunk.text)
                found = needle.regex.search(text)
                if found is None:
                    continue
                if hit is None:
                    hit = FileHit(path)
                hit.n_chunks += 1
                if len(hit.chunks) < MAX_CHUNK_HITS:
                    snippet = snippet_around(text, found.start(), found.end())
                    hit.chunks.append(ChunkHit(chunk.chunk_index, chunk.page, snippet))
            if hit is not None:
                out.hits.append(hit)
    return out


@dataclass
class LineHit:
    line: int
    text: str


@dataclass
class LineResult:
    matches: int = 0
    lines: int = 0
    shown: list[LineHit] = field(default_factory=list)
    capped: bool = False  # more than MAX_COUNTED_MATCHES: the counts are lower bounds


def find_lines(text: str, needle: Needle, keep: int) -> LineResult:
    """Every match of *needle* in a file's own text: how many, on how many lines, and the first *keep* lines with their
    1-based numbers. Line breaks are LF, CRLF or a lone CR."""
    norm = _nfc(text.replace("\r\n", "\n").replace("\r", "\n"))
    result = LineResult()
    line_no, counted_to, last_start = 1, 0, -1
    for found in needle.regex.finditer(norm):
        result.matches += 1
        if result.matches > MAX_COUNTED_MATCHES:
            result.matches, result.capped = MAX_COUNTED_MATCHES, True
            break
        first = norm.rfind("\n", 0, found.start()) + 1
        if first == last_start:
            continue
        line_no += norm.count("\n", counted_to, first)
        counted_to = last_start = first
        result.lines += 1
        if len(result.shown) < keep:
            result.shown.append(LineHit(line_no, snippet_around(norm, found.start(), found.end())))
    return result


def _chunk_label(index: int, page: int | None) -> str:
    return f"{index} (p.{page})" if page else str(index)


def _chunk_list(hit: FileHit) -> str:
    named = [_chunk_label(c.index, c.page) for c in hit.chunks[:MAX_CHUNKS_LISTED]]
    more = hit.n_chunks - len(named)
    label = "chunk" if hit.n_chunks == 1 else "chunks"
    return f"{label} {', '.join(named)}" + (f" and {more} more" if more > 0 else "")


def _is_line_file(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in LINE_SUFFIXES


@dataclass
class Answer:
    text: str
    shown_paths: list[str]
    truncated: bool


def format_answer(
    needle: Needle,
    found: Scan,
    *,
    scope: str | None,
    offset: int,
    lines_per_file: int,
    read_text: Callable[[str], str | None],
    changed: Callable[[str], bool],
    exclusions: Sequence[str],
    notes: Sequence[str] = (),
    notice: str,
    seconds: float = SCAN_SECONDS,
    budget: int = RESULT_CHAR_BUDGET,
) -> Answer:
    """The markdown answer. *read_text* returns a file's text under the gates of `locus_read_file`, or None; *changed*
    says whether a file changed on disk since it was indexed; *exclusions* are clauses about files in scope that were
    not searched (folder rules); *notes* are whole sentences added under the summary (files left out of the index)."""
    quoted = f"{needle.text!r}" + (" (whole words only)" if needle.whole_word else "")
    where = f" in {scope}" if scope else ""
    n = len(found.hits)
    checked = found.files_checked
    skipped: list[str] = list(exclusions)
    if found.files_withheld:
        skipped.append(
            f"{found.files_withheld} file(s) whose stored text looks like it holds a credential were not searched "
            "(counted, never named)"
        )
    if not found.complete:
        rest = found.files_asked - found.files_scanned
        skipped.append(
            f"{rest} file(s) were not reached before the {seconds:.0f}-second limit: narrow with path_prefix and "
            "call again"
        )
    head = [f"# Exact text {quoted}{where}"]
    how = "(exact words, case ignored, not meaning)"
    if found.files_asked == 0:
        head.append("No indexed file in scope can be searched.")
    elif found.complete:
        if n:
            head.append(f"{n} file(s) contain it; {checked} indexed file(s) in scope were checked {how}.")
        elif skipped or notes:
            head.append(f"No file among the {checked} checked contains it {how}.")
        else:
            head.append(f"No file contains it. All {checked} indexed file(s) in scope were checked {how}.")
    else:
        head.append(
            f"PARTIAL: {checked} of {found.files_asked} file(s) in scope were checked, and {n} of them contain it. "
            "The rest were not looked at."
        )
    if skipped:
        head.append("Not searched, so they may hold it: " + "; ".join(skipped) + ".")
    head.extend(notes)
    page = found.hits[offset : offset + MAX_FILES_PER_PAGE]
    if n and not page:
        head.append(f"offset={offset} is past the end: {n} file(s) contain it.")
        return Answer("\n".join(head), [], False)
    blocks: list[str] = []
    shown: list[str] = []
    used = sum(len(h) + 1 for h in head) + len(notice) + 2
    spent = 0  # characters read for line numbers
    no_lines_for_text = 0  # plain-text files shown by chunk because the file could not be read now
    other_formats = 0  # files shown by chunk because their type has no line numbers
    for hit in page:
        lines: LineResult | None = None
        missing_lines = other_format = False
        if lines_per_file > 0:
            if _is_line_file(hit.path):
                text = read_text(hit.path) if spent < LINE_TOTAL_CHARS else None
                if text is None:
                    missing_lines = True
                else:
                    spent += len(text)
                    lines = find_lines(text, needle, lines_per_file)
            else:
                other_format = True
        block = _file_block(hit, lines, lines_per_file, stale=lines is None and changed(hit.path))
        if blocks and used + len(block) > budget:
            break
        blocks.append(block)
        shown.append(hit.path)
        used += len(block) + 1
        no_lines_for_text += missing_lines
        other_formats += other_format
    end = offset + len(shown)
    tail: list[str] = []
    if end < n:
        tail.append(f"Showing files {offset + 1}-{end} of {n}. Call again with offset={end} for the next page.")
    elif offset:
        tail.append(f"Showing files {offset + 1}-{end} of {n} (the last page).")
    if no_lines_for_text:
        tail.append(
            f"Line numbers are missing for {no_lines_for_text} plain-text file(s) (changed since indexing, not "
            "readable now, or over the size limit): their chunk numbers are given instead."
        )
    if other_formats:
        tail.append(
            "For formats other than plain text (PDF, Word, spreadsheets, HTML) the chunk number and page are given, "
            "not a line: read around a match with locus_read_file or with locus_search and path_prefix set to the file."
        )
    parts = ["\n".join(head)]
    if blocks:
        parts.append(notice)
        parts.append("\n".join(blocks))
    if tail:
        parts.append("\n".join(tail))
    return Answer("\n\n".join(parts), shown, end < n or not found.complete)


def _file_block(hit: FileHit, lines: LineResult | None, lines_per_file: int, *, stale: bool) -> str:
    chunks = _chunk_list(hit)
    rows: list[str] = []
    if lines is not None and lines.matches:
        plus = "+" if lines.capped else ""
        what = f"{lines.matches}{plus} match(es) on {lines.lines}{plus} line(s)"
        out = [f"- {hit.path}: {what}; {chunks}"]
        rows = [f"    line {h.line}: {h.text}" for h in lines.shown]
        if lines.lines > len(lines.shown):
            rows.append(f"    ... {lines.lines - len(lines.shown)} more line(s)")
        return "\n".join(out + rows)
    if lines is not None:
        out = [
            f"- {hit.path}: its indexed text held it, but the file on disk no longer does "
            f"(changed since it was indexed); {chunks}"
        ]
    else:
        out = [
            f"- {hit.path}: {chunks}"
            + (" (changed on disk since it was indexed: this is the indexed text)" if stale else "")
        ]
    if lines_per_file > 0:
        rows = [f"    chunk {_chunk_label(c.index, c.page)}: {c.snippet}" for c in hit.chunks[:lines_per_file]]
        if hit.n_chunks > len(rows):
            rows.append(f"    ... {hit.n_chunks - len(rows)} more chunk(s)")
    return "\n".join(out + rows)
