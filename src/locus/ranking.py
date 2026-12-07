"""Which ranking a search uses: the meaning-only default, or the opt-in hybrid (`hybrid.py`).

`LOCUS_SEARCH_MODE` is `dense` (the default: the vector store's nearest chunks) or `hybrid` (meaning, words and file
names fused; see `hybrid.py`). `locus query --mode` overrides it for one command. The hybrid module reads the lexical
word index, so it is imported only when hybrid is asked for: a default install never loads either.

A date window (`modified_after` / `modified_before`) or `order=modified_desc` keeps the meaning-only ranking whatever
the mode is, because the word index has no time filter.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from .ingest.store import Hit

MODE_ENV = "LOCUS_SEARCH_MODE"
MODES = ("dense", "hybrid")
DEFAULT_MODE = "dense"


def search_mode(explicit: str | None = None) -> str:
    """The ranking to use: *explicit* when given, else `LOCUS_SEARCH_MODE`, else the default. Raises ValueError for any
    other value (a misspelt mode must not quietly mean something else)."""
    raw = explicit if explicit is not None else os.environ.get(MODE_ENV, "")
    value = raw.strip().lower()
    if not value:
        return DEFAULT_MODE
    if value not in MODES:
        source = "--mode" if explicit is not None else MODE_ENV
        raise ValueError(f"{source} must be one of {', '.join(MODES)} (got {raw.strip()!r}).")
    return value


def fetcher(
    store: Any,
    settings: Any,
    query: str,
    vector: list[float],
    *,
    path_prefix: str | None = None,
    time_kwargs: dict[str, Any] | None = None,
    mode: str | None = None,
) -> tuple[Callable[[int], list[Hit]], str]:
    """(fetch, ranking): `fetch(n)` returns the n best chunks for the question and `ranking` says which ranking made
    them ("dense" or "hybrid"). Raises ValueError for an unknown mode. Hybrid needs a store that can read chunks back
    by id (the Chroma store can) and no time window; otherwise the meaning-only ranking is used."""
    window = dict(time_kwargs or {})
    chosen = search_mode(mode)
    if chosen == "hybrid" and not window and hasattr(store, "read_hits"):
        from . import hybrid  # imported here and nowhere else: the lexical module stays out of a default install

        return hybrid.fetch_for(store, settings, query, vector, path_prefix), "hybrid"
    return (lambda n: store.query(vector, k=n, path_prefix=path_prefix, **window)), "dense"
