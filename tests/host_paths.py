"""Paths the tests write with slashes, in the host's own form.

The store, the lexical index and the folder-rule matcher split and compare paths on os.sep, so a synthetic path such
as `/data/root1/sub1/a.txt` has no folders on Windows. A test that invents its paths spells them with slashes and
passes them through `native()`; on macOS and Linux that returns the same string."""

from __future__ import annotations

import os


def native(path: str) -> str:
    """*path* with every `/` replaced by the host's separator (unchanged on macOS and Linux)."""
    return path.replace("/", os.sep)
