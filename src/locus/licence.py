"""What `locus license` prints: the licence in two sentences.

Locus is licensed under the Apache License 2.0 from version 0.2.1. Nothing in Locus asks about the licence, prints a
licence notice on its own, stores an answer or checks anything: there is no key, no lock and no network call here.
Version 0.2.0 asked a first-run question and kept the answer in a `licence-ack` file in the data folder; no version
since reads that file, and it can be deleted. The same words are in the `locus_help` article `licence`.
"""

from __future__ import annotations

SPDX_ID = "Apache-2.0"
LICENCE_NAME = "Apache License 2.0"
LICENCE_URL = "https://www.apache.org/licenses/LICENSE-2.0"

# Two sentences: what `locus license` prints and the `licence` help article repeats.
SHORT = (
    f"Locus is licensed under the {LICENCE_NAME} ({SPDX_ID}) from version 0.2.1: you may use, copy, modify and "
    "distribute it, including commercially, under its terms. "
    "Versions published before 0.2.1 keep the licence they were published under."
)
TEXT_LINE = f"Full text: the LICENSE file shipped with Locus, and {LICENCE_URL}"
NOT_LEGAL_ADVICE = "This is a plain-words summary, not legal advice; the binding text is the LICENSE file."


def licence_text() -> str:
    """What `locus license` prints."""
    return f"{SHORT}\n{TEXT_LINE}\n{NOT_LEGAL_ADVICE}"
