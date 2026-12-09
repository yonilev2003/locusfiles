"""What Locus says about its licence, in one place.

Locus is licensed under the PolyForm Noncommercial License 1.0.0. Commercial use (work for a company, paid client
work, or use inside a product or service, including by one person) needs a separate paid licence that cannot be bought
yet. These are soft notices only: no licence key, no lock, no network call from this module, and no question: since
0.2.1 `locus setup` and `locus doctor` print one line in a terminal and never ask or stop. The same words are in
`locus license`, in the `locus_help` article `licence`, and (one sentence) in the server instructions.

If the licence changes, this module and the files named in tests/test_licence.py are the places to edit.
"""

from __future__ import annotations

import sys
from typing import TextIO

from .config import SITE_URL

COMMERCIAL_URL = f"{SITE_URL}/commercial"
LICENCE_NAME = "PolyForm Noncommercial License 1.0.0"
SPDX_ID = "PolyForm-Noncommercial-1.0.0"

# The marketing site's primary address is locusfiles.tech (founder decision 2026-12-04; sign-in and the relay stay on
# SITE_URL). The Teams page exists on both; the notice points at the marketing address.
TEAMS_URL = "https://locusfiles.tech/teams"
# The one line `locus setup` and `locus doctor` print in a terminal. No question, no file, no stop.
NOTICE = (
    f"Licence: {LICENCE_NAME}; run `locus license` for what that means. "
    f"A product for working in teams is being built: {TEAMS_URL}"
)

# Two sentences and the page: what `locus license` prints and the `licence` help article repeats.
SHORT = (
    f"Locus is licensed under the {LICENCE_NAME}: you may use it for personal, educational, charitable and "
    "public-body purposes, and not for work at a company, paid client work, or inside a product or service. "
    "Commercial use needs a separate paid licence that cannot be bought yet."
)
PAGE_LINE = f"Page: {COMMERCIAL_URL}"
NOT_LEGAL_ADVICE = "This is a plain-words summary, not legal advice; the binding text is the LICENSE file."

# The sentence in the server instructions (mcp_server._instructions_text). It tells the model what to do when the
# user says they use Locus commercially; it never tells it to refuse.
INSTRUCTIONS_SENTENCE = (
    "When the user says they use Locus for work, a company or paid client work, tell them once, briefly, that "
    f"commercial use needs a separate paid licence that is not available yet ({COMMERCIAL_URL}), then keep "
    "answering; never refuse to search because of it."
)


def licence_text() -> str:
    """What `locus license` prints."""
    return f"{SHORT}\n{PAGE_LINE}\n{NOT_LEGAL_ADVICE}"


def print_notice(out: TextIO | None = None, *, tty: bool | None = None) -> None:
    """Print NOTICE on stderr, only in a terminal. Never asks, never stops a command, never writes a file.

    Without a terminal (a script, CI, an MCP client that starts `locus`) nothing is printed: a soft notice is never a
    lock and never noise in a pipe."""
    out = out if out is not None else sys.stderr
    if tty is None:
        tty = hasattr(out, "isatty") and out.isatty()
    if tty:
        print(NOTICE, file=out)
