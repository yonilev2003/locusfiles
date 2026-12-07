"""The opt-in compact result format of `locus_search` (task E3).

`LOCUS_SEARCH_FORMAT` is `markdown` (the default: the format of every release so far, unchanged, in `formatting.py`)
or `compact`. Compact is for assistants that pay for every token of a tool result. It keeps one header line per hit,
shows the passage of a long chunk that matches the question's words instead of its first characters, leaves out the
closing "Sources:" list (every header already names its file), and caps the text it shows (the title, the notice and,
for each hit, its header lines and passage) at `LOCUS_SEARCH_MAX_TOKENS` (default 1,500; a token counted as 4
characters). The cap is not a cap on the string `locus_search` returns: the list of hits left out, the closing note and
the lines `locus_search` adds around the format (its header and its notes) come after it, so a result can be longer than
the cap. It takes nothing away that the markdown format guarantees: every hit keeps its path and chunk index
(constraint 2), the untrusted-content notice is the same text, a hit whose text was not delivered says so and is not a
source, and the folder-rule and duplicate lines are the same lines.

Pure functions of their arguments: no MCP, network or hosted code (tests/test_core_boundary.py).
"""

from __future__ import annotations

import os
import re
from bisect import bisect_left

from ..ingest.store import Hit
from .formatting import UNTRUSTED_NOTICE, hit_marks
from .timeparse import iso_local

FORMAT_ENV = "LOCUS_SEARCH_FORMAT"
FORMATS = ("markdown", "compact")
DEFAULT_FORMAT = "markdown"
MAX_TOKENS_ENV = "LOCUS_SEARCH_MAX_TOKENS"
DEFAULT_MAX_TOKENS = 1_500
MIN_MAX_TOKENS = 200
MAX_MAX_TOKENS = 20_000
CHARS_PER_TOKEN = 4

SNIPPET_CHARS = 550  # the passage shown of a long chunk; a chunk up to a quarter longer is shown whole
LEAD_CHARS = 80  # a passage starts this far before the first matched word, for the sentence it sits in
MIN_TOP_CHARS = 200  # the first hit always shows at least this much, whatever the budget
_SPAN_RESERVE = 45  # room kept for the "passage chars a-b of n" a cut hit adds to its header
_MAX_MATCHES = 400
_WORD_SLACK = 60  # a passage edge moves at most this far to land on a word boundary

_WORD = re.compile(r"\w+")
_STOP = frozenset(
    (
        "a an and any are as at be been being but by can could did do does for from had has have how i if in "
        "into is it its may me might must my of on or our over shall she he should than that the their them "
        "then there these they this those to under was we were what when where which who whom whose why will "
        "with would you your about also all not some per via"
    ).split()
) | frozenset("את של על עם מה מי איזה איך מתי איפה למה כל או גם לא אם זה זאת הוא היא הם הן".split())


def search_format(explicit: str | None = None) -> str:
    """The result format to use: *explicit* when given, else `LOCUS_SEARCH_FORMAT`, else the default. Raises
    ValueError for any other value (a misspelt format must not quietly mean something else)."""
    raw = explicit if explicit is not None else os.environ.get(FORMAT_ENV, "")
    value = raw.strip().lower()
    if not value:
        return DEFAULT_FORMAT
    if value not in FORMATS:
        raise ValueError(f"{FORMAT_ENV} must be one of {', '.join(FORMATS)} (got {raw.strip()!r}).")
    return value


def max_tokens(explicit: str | None = None) -> int:
    """The cap of one compact result in tokens: *explicit* when given, else `LOCUS_SEARCH_MAX_TOKENS`, else the
    default. Raises ValueError for anything but a whole number from MIN_MAX_TOKENS to MAX_MAX_TOKENS."""
    raw = (explicit if explicit is not None else os.environ.get(MAX_TOKENS_ENV, "")).strip()
    if not raw:
        return DEFAULT_MAX_TOKENS
    try:
        value = int(raw)
    except ValueError:
        value = -1
    if not MIN_MAX_TOKENS <= value <= MAX_MAX_TOKENS:
        raise ValueError(
            f"{MAX_TOKENS_ENV} must be a whole number from {MIN_MAX_TOKENS:,} to {MAX_MAX_TOKENS:,} (got {raw!r})."
        )
    return value


def query_terms(query: str) -> list[str]:
    """The words of a question worth looking for in a chunk: lower-cased, without the small function words,
    without a one-character word, and (for ASCII) without a two-letter one. Order of first appearance, at most 12."""
    found: list[str] = []
    for word in _WORD.findall(query.casefold()):
        if word in _STOP or len(word) < (3 if word.isascii() else 2) or (word.isdigit() and len(word) < 2):
            continue
        if word not in found:
            found.append(word)
    return found[:12]


def _pattern(terms: list[str]) -> re.Pattern[str] | None:
    """One pattern for all the terms; group `t<i>` says which matched. A word of six letters or more matches by its
    first letters (all but the last two, at least four), so "decided" finds "decide". An ASCII word must start a word;
    a Hebrew (or other non-ASCII) word matches inside a word, because its prefixes (ב, ל, ה, ו...) attach to it."""
    parts = []
    for i, term in enumerate(terms):
        stem = term if len(term) < 6 else term[: max(4, len(term) - 2)]
        anchor = r"(?<!\w)" if term.isascii() else ""
        parts.append(f"(?P<t{i}>{anchor}{re.escape(stem)})")
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


def _window_start(text: str, terms: list[str], width: int) -> int:
    """Where a passage of *width* characters starts: the window holding the most distinct question words, then the
    most matches, earliest first; the start of the chunk when no word matches (a hit found by meaning alone)."""
    pattern = _pattern(terms)
    if pattern is None:
        return 0
    found = [(m.start(), m.lastgroup) for _, m in zip(range(_MAX_MATCHES), pattern.finditer(text), strict=False)]
    if not found:
        return 0
    starts = [pos for pos, _ in found]
    last = max(0, len(text) - width)
    best_key, best_start = (-1, -1), 0
    for pos, _ in found:
        start = max(0, min(pos - LEAD_CHARS, last))
        lo, hi = bisect_left(starts, start), bisect_left(starts, start + width)
        key = (len({group for _, group in found[lo:hi]}), hi - lo)
        if key > best_key:
            best_key, best_start = key, start
    return best_start


def _word_start(text: str, at: int) -> int:
    """*at*, moved back to the start of its word when a space lies within `_WORD_SLACK` characters before it."""
    probe, floor = at, max(0, at - _WORD_SLACK)
    while probe > floor and not text[probe - 1].isspace():
        probe -= 1
    return probe if probe == 0 or text[probe - 1].isspace() else at


def _word_end(text: str, at: int) -> int:
    """*at*, moved on to the end of its word when a space lies within `_WORD_SLACK` characters after it."""
    n = len(text)
    probe, ceil = at, min(n, at + _WORD_SLACK)
    while probe < ceil and not text[probe].isspace():
        probe += 1
    return probe if probe >= n or text[probe].isspace() else at


def passage(
    text: str, terms: list[str], width: int = SNIPPET_CHARS, *, slack: bool = True
) -> tuple[str, tuple[int, int] | None]:
    """(what to show, its span) for one chunk. A chunk of at most `width` plus a quarter is shown whole (span None;
    `slack=False` cuts anything longer than `width`). A longer one is cut to the window that holds most of the
    question's words, on word boundaries, with a "…" where it was cut; the span is the (start, end) characters of the
    chunk that the passage covers."""
    n = len(text)
    if n <= (width + width // 4 if slack else width):
        return text, None
    start = _window_start(text, terms, width)
    a, b = _word_start(text, start), _word_end(text, min(n, start + width))
    raw = text[a:b]
    a += len(raw) - len(raw.lstrip())
    b -= len(raw) - len(raw.rstrip())
    if b <= a:
        a, b = 0, _word_end(text, width)
    return ("…" if a > 0 else "") + text[a:b] + ("…" if b < n else ""), (a, b)


def _stamp(ts: float) -> str:
    """A modified time as local `YYYY-MM-DD HH:MM` (the offset is in the header only when a time filter was used)."""
    full = iso_local(ts)
    return full[:16].replace("T", " ") if len(full) > 16 and full[10] == "T" else full


def _header(i: int, hit: Hit, scored: bool, span: tuple[int, int] | None) -> str:
    bits = []
    if scored:
        bits.append(f"score {hit.score:.2f}")
    if hit.page is not None:
        bits.append(f"p.{hit.page}")
    if hit.mtime is not None:
        bits.append(f"modified {_stamp(hit.mtime)}")
    if span is not None:
        bits.append(f"passage chars {span[0]:,}-{span[1]:,} of {len(hit.text):,}")
    return f"[{i}] {hit.path}#{hit.chunk_index}" + (f" ({', '.join(bits)})" if bits else "")


def format_compact_results(
    query: str | None,
    hits: list[Hit],
    max_tokens: int = DEFAULT_MAX_TOKENS,
    *,
    scored: bool = True,
    title_newest_first: bool = False,
    untrusted: frozenset[str] = frozenset(),
    whole_chunks: bool = False,
) -> str:
    """Compact text for locus_search. Hits are taken in rank order and each shows its passage (its whole text when
    short, or when `whole_chunks` is set, which the caller sets for a read of one file); the first hit whose block
    does not fit what is left of the `max_tokens` cap ends the text, and it and every lower-ranked hit are listed as
    `path#chunk` without text. Only a top hit that alone exceeds the cap is cut to fit (it shows as a passage, and
    the closing note says where to read the rest). Nothing but the closing notes is outside the cap."""
    budget = max_tokens * CHARS_PER_TOKEN
    if query is None:
        title = f"# {len(hits)} file(s) modified in the window, newest first"
    else:
        title = f"# {len(hits)} results for: {query}" + (" (newest file first)" if title_newest_first else "")
    lines = [title, UNTRUSTED_NOTICE, ""]
    used = len(title) + len(UNTRUSTED_NOTICE) + 2
    terms = [] if query is None else query_terms(query)
    delivered = 0
    cut_any = False
    for i, hit in enumerate(hits, 1):
        body, span = (hit.text, None) if whole_chunks else passage(hit.text, terms)
        marks = hit_marks(hit, untrusted)
        overhead = len(_header(i, hit, scored, span)) + sum(len(m) + 1 for m in marks) + 2
        room = budget - used - overhead
        if len(body) > room:
            if i > 1:
                break
            # the top hit alone is larger than the whole budget: cut it to what fits (the closing note says where
            # to read the rest)
            width = max(room - _SPAN_RESERVE, MIN_TOP_CHARS)
            body, span = passage(hit.text, [] if whole_chunks else terms, width, slack=False)
        head = _header(i, hit, scored, span)
        lines += [head, *marks, body, ""]
        used += len(head) + sum(len(m) + 1 for m in marks) + len(body) + 2
        delivered = i
        cut_any = cut_any or span is not None
    rest = hits[delivered:]
    if rest:
        lines.append(
            f"+{len(rest)} more, text not included (not a source yet): "
            + "; ".join(f"{h.path}#{h.chunk_index}" for h in rest)
        )
    if rest or cut_any:
        lines.append(
            f"Capped at about {max_tokens:,} tokens per call. To read a cut or missing chunk in full, call "
            "locus_search again with path_prefix set to that file's path, or use locus_read_file."
        )
    return "\n".join(lines).rstrip("\n")
