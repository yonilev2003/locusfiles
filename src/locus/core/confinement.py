"""The confinement check of the file tools (constraint 3): an indexed path may be read only while it is still the
regular file the index saw. Moved out of mcp_server.py without a change; shared by the MCP tool and the Engine."""

from __future__ import annotations

import os
import stat
import unicodedata
from pathlib import Path


def confinement_refusal(path: str, indexed_nfc: set[str]) -> str | None:
    """Why *path* (a path the index lists) may not be read right now, or None. Constraint 3: only what the index
    holds, never arbitrary file-system access, and never through a link."""
    try:
        regular = stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        regular = True  # gone or unreadable: the read below reports it
    if not regular:
        # Opening a named pipe for reading waits for a writer for ever: refuse before anything is opened.
        return f"Error: {path!r} is no longer a regular file (a pipe, socket or device), so it was not opened."
    if Path(path).is_symlink():
        # The recorded path string still matches, but the file on disk has been
        # replaced by a symlink since indexing — refuse rather than follow it
        # to whatever it now points at.
        return f"Error: {path!r} is now a symlink, not a regular indexed file. Re-index to update."
    real = unicodedata.normalize("NFC", os.path.realpath(path))
    if real != unicodedata.normalize("NFC", path) and real not in indexed_nfc:
        # A parent folder was replaced by a symlink after indexing: the path string matches, the bytes come from
        # somewhere the index never saw (F16). A link to another *indexed* file stays readable.
        return (
            f"Error: {path!r} now resolves outside the indexed files (a folder on its way is a symlink). "
            "Re-index to update."
        )
    return None
