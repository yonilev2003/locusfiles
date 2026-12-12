"""Paths in the tests, in the host's own form.

The store, the lexical index and the folder-rule matcher split and compare paths on os.sep, so a synthetic path such
as `/data/root1/sub1/a.txt` has no folders on Windows. A test that invents its paths spells them with slashes and
passes them through `native()`; on macOS and Linux that returns the same string.

A path that goes into a TOML file (policy.toml, a client's config.toml) goes through `toml_string()`: in a
double-quoted TOML string a backslash followed by U starts an eight-digit escape, so a Windows path (a drive letter,
then folders separated by backslashes) is not valid TOML until its backslashes are doubled."""

from __future__ import annotations

import os


def native(path: str) -> str:
    """*path* with every `/` replaced by the host's separator (unchanged on macOS and Linux)."""
    return path.replace("/", os.sep)


def toml_string(value: str | os.PathLike[str]) -> str:
    """*value* as a TOML basic string, quotes included, with the backslash and the double quote escaped."""
    text = os.fspath(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'
