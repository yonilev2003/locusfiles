"""What an index run left out, and why: a small ledger kept next to the index (`not-indexed.json`).

An index only knows the files it holds. A scanned PDF, a file over the size limit, a symbolic link, a type Locus does
not read or a name the safety rules refuse leaves no trace in a search, so an assistant asked about one of them sees
a few unrelated results and cannot tell that the file it needs was never read. The indexer writes the left-out files
here at the end of every run; the MCP tools and the command line read the ledger and say so.

The ledger holds paths and counts only, never file content, and lives in the data folder. Writing it never fails or
slows an index run: any error is swallowed. Reading is as of the last run, and says so.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LEDGER_NAME = "not-indexed.json"
MAX_EXAMPLES = 25  # example paths kept per reason for what the walk skipped
MAX_FILE_ENTRIES = 5000  # files kept one by one (scans, no text, refused content, partly indexed)
EXTENSIONS_KEPT = 12

# iter_files skip reasons (indexer.SKIP_REASONS) -> ledger code. Noise that is left out on purpose (.git, node_modules,
# hidden files and folders) is not listed: nobody expects those to be searchable.
_WALK_CODES = {
    "symlink": "symlink",
    "unsupported_type": "unsupported_type",
    "too_large": "too_large",
    "not_regular": "special",
    "hard_link": "special",
    "unreadable": "unreadable",
    "unreadable_dir": "unreadable",
}
# IndexStats.skipped_files keys -> ledger code: known only when the file is opened.
_FILE_CODES = {
    "scanned_pdf": "scanned_pdf",
    "no_text": "no_text",
    "html_no_text": "no_text",
    "unreadable_encoding": "no_text",
    "only_base64": "no_text",
    "secret_content": "refused",
    "partly_indexed": "partly_indexed",
    "cloud_placeholder": "cloud_placeholder",
}
# What a person may expect to be searchable: these are what a search result mentions. The rest (links, types
# Locus does not read, special files) is listed by locus_list_sources only.
CONTENT_CODES = ("scanned_pdf", "too_large", "no_text", "refused", "partly_indexed", "cloud_placeholder")
DISPLAY_ORDER = (*CONTENT_CODES, "unreadable", "special", "symlink", "unsupported_type")


@dataclass
class Collector:
    """Gathers what one run's walk skipped (`on_skip` takes the reasons of indexer.SKIP_REASONS) and which files the
    walk offered for indexing (`saw`), so the next ledger keeps what is still true of files that did not change."""

    walk: dict[str, dict[str, Any]] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)

    def on_skip(self, reason: str, path: Path | str) -> None:
        code = "refused" if reason.startswith("denied_") else _WALK_CODES.get(reason)
        if code is None:
            return
        entry = self.walk.setdefault(code, {"count": 0, "examples": []})
        entry["count"] += 1
        if len(entry["examples"]) < MAX_EXAMPLES:
            entry["examples"].append(str(path))
        if code == "unsupported_type":
            ext = Path(path).suffix.lower() or "(no extension)"
            entry.setdefault("extensions", Counter())[ext] += 1

    def saw(self, path: Path | str) -> None:
        self.seen.add(str(path))

    def walk_json(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for code, entry in self.walk.items():
            item = {"count": entry["count"], "examples": list(entry["examples"])}
            if "extensions" in entry:
                item["extensions"] = dict(entry["extensions"].most_common(EXTENSIONS_KEPT))
            out[code] = item
        return out


def ledger_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / LEDGER_NAME


def load(data_dir: Path | str) -> dict[str, Any]:
    """The ledger as written, or an empty one (missing or unreadable file)."""
    try:
        data = json.loads(ledger_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"roots": {}}
    roots = data.get("roots") if isinstance(data, dict) else None
    return {"roots": roots if isinstance(roots, dict) else {}}


def _save(data_dir: Path | str, ledger: dict[str, Any]) -> None:
    path = ledger_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _stat_of(path: str) -> tuple[int, float] | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_size, st.st_mtime


def _unchanged(path: str, entry: dict[str, Any]) -> bool:
    now = _stat_of(path)
    return now is not None and "size" in entry and now[0] == entry["size"] and abs(now[1] - entry["mtime"]) < 1e-6


def record_run(
    data_dir: Path | str, root: Path | str, collector: Collector, skipped_files: dict[str, list[str]]
) -> None:
    """Replace the ledger entry of *root* with what this run found. Files that were opened and left out this run
    (`skipped_files`, IndexStats.skipped_files) are recorded one by one; a file recorded earlier that the walk still
    offers and that has not changed since is kept (an unchanged file is not opened again). Never raises."""
    try:
        _record(data_dir, str(root), collector, skipped_files)
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def _record(data_dir: Path | str, root: str, collector: Collector, skipped_files: dict[str, list[str]]) -> None:
    ledger = load(data_dir)
    old = (ledger["roots"].get(root) or {}).get("files") or {}
    files: dict[str, dict[str, Any]] = {}
    for reason, paths in skipped_files.items():
        code = _FILE_CODES.get(reason)
        if code is None:
            continue
        for path in paths:
            stat = _stat_of(path)
            files[path] = {"code": code, **({"size": stat[0], "mtime": stat[1]} if stat else {})}
    for path, entry in old.items():
        if path not in files and path in collector.seen and isinstance(entry, dict) and _unchanged(path, entry):
            files[path] = entry
    walk = collector.walk_json()
    if not walk and not files:
        if root not in ledger["roots"]:
            return  # nothing left out now and nothing to correct: do not create the file
        del ledger["roots"][root]
    else:
        ledger["roots"][root] = {
            "updated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "walk": walk,
            "files": dict(list(files.items())[:MAX_FILE_ENTRIES]),
        }
    _save(data_dir, ledger)


@dataclass
class Item:
    count: int = 0
    examples: list[str] = field(default_factory=list)
    extensions: Counter[str] = field(default_factory=Counter)


@dataclass
class Summary:
    items: dict[str, Item]
    updated_at: str | None

    @property
    def empty(self) -> bool:
        return not self.items


def summarize(
    ledger: dict[str, Any],
    *,
    path_ok: Callable[[str], bool] = lambda _p: True,
    refused_ok: Callable[[str], bool] | None = None,
    scope: str | None = None,
    root_exists: Callable[[str], bool] = os.path.isdir,
) -> Summary:
    """Counts per reason over every root that still exists, minus what *path_ok* (the folder rules) hides and, with
    *scope* (a folder), only what lies inside it. *refused_ok*, when given, replaces *path_ok* for the files the safety
    rules refused: those are counted, never named, so a file the built-in deny-list refuses can be counted although
    the folder rules hide its path, while one the user closed stays out of the count. The walk keeps a few example
    paths per reason, so inside a folder smaller than a root the count is exact only when the examples are the whole
    list; otherwise that root is left out rather than guessed."""
    items: dict[str, Item] = {}
    newest = ""
    sep = os.sep

    def inside(path: str, folder: str) -> bool:
        return path == folder or path.startswith(folder.rstrip(sep) + sep)

    for root, entry in ledger.get("roots", {}).items():
        if not isinstance(entry, dict) or not path_ok(root) or not root_exists(root):
            continue
        whole = scope is None or inside(root, scope)  # every file of this root lies in scope
        if not whole and not inside(scope or "", root):  # no overlap at all
            continue
        newest = max(newest, str(entry.get("updated_at") or ""))
        for code, w in (entry.get("walk") or {}).items():
            count, examples = int(w.get("count", 0)), [str(e) for e in w.get("examples", [])]
            ok = refused_ok if code == "refused" and refused_ok is not None else path_ok
            allowed = [e for e in examples if ok(e)]
            if whole:
                shown_count = count - (len(examples) - len(allowed))
            elif len(examples) >= count:
                shown_count = len([e for e in allowed if inside(e, scope or "")])
            else:
                continue
            item = items.setdefault(code, Item())
            item.count += shown_count
            item.examples += [e for e in allowed if whole or inside(e, scope or "")]
            item.extensions.update(w.get("extensions") or {})
        for path, f in (entry.get("files") or {}).items():
            if isinstance(f, dict) and path_ok(path) and (scope is None or inside(path, scope)):
                item = items.setdefault(str(f.get("code")), Item())
                item.count += 1
                item.examples.append(path)
    return Summary({k: v for k, v in items.items() if v.count > 0}, newest or None)


def _words(code: str, n: int, max_mb: float | None) -> str:
    s = "" if n == 1 else "s"
    return {
        "scanned_pdf": f"{n} scanned or image-only PDF{s} (no text layer; Locus does not read images)",
        "too_large": f"{n} file{s} over the size limit" + (f" ({max_mb:g} MB)" if max_mb else ""),
        "no_text": f"{n} file{s} with no readable text",
        "refused": f"{n} file{s} or folder{s} refused by the safety rules (a name or content that looks like a "
        "credential, or a protected location)",
        "partly_indexed": f"{n} file{s} indexed only in part (page or chunk limit)",
        "cloud_placeholder": f"{n} file{s} stored only in the cloud (not downloaded)",
        "unreadable": f"{n} file{s} or folder{s} the system would not open",
        "special": f"{n} special file{s} (pipe, socket, device or hard link)",
        "symlink": f"{n} symbolic link{s} (never followed)",
        "unsupported_type": f"{n} file{s} of a type Locus does not read",
    }.get(code, f"{n} file{s} ({code})")


def counts_line(summary: Summary, codes: Iterable[str] = DISPLAY_ORDER) -> str | None:
    """One line of counts only (no path), for the top of a listing or the end of a search; None when empty."""
    parts = [_words(c, summary.items[c].count, None).split(" (")[0] for c in codes if c in summary.items]
    if not parts:
        return None
    return "Not searchable (left out of the index at the last run): " + "; ".join(parts) + "."


def search_note(summary: Summary) -> str | None:
    """The line added to a search result: only what a person would expect to be able to search, counts only."""
    line = counts_line(summary, CONTENT_CODES)
    if line is None:
        return None
    return (
        line + " If the answer may be in one of them, say so instead of guessing; locus_list_sources has the details."
    )


def listing_lines(summary: Summary, max_mb: float | None = None, examples: int = 5) -> list[str]:
    """The block for locus_list_sources, paths included (they come from the user's files: put it after the untrusted
    notice)."""
    lines: list[str] = []
    for code in DISPLAY_ORDER:
        item = summary.items.get(code)
        if item is None:
            continue
        # Names of files the safety rules refuse stay out of what an assistant is shown, as for every closed folder.
        shown = "" if code == "refused" else ", ".join(item.examples[:examples])
        more = f", and {item.count - examples} more" if shown and item.count > examples else ""
        extra = ""
        if code == "unsupported_type" and item.extensions:
            extra = " [" + ", ".join(f"{e} {n}" for e, n in item.extensions.most_common(6)) + "]"
        lines.append(f"- {_words(code, item.count, max_mb)}{extra}" + (f": {shown}{more}" if shown else ""))
    if lines:
        stamp = f" (as of the last index run, {summary.updated_at})" if summary.updated_at else ""
        lines.insert(0, f"Left out of the index{stamp}; their content cannot be searched or read through Locus:")
    return lines


def cli_lines(collector: Collector) -> list[str]:
    """End-of-run lines for what only the walk sees (links, types Locus does not read); the rest has its own lines."""
    lines = []
    if (w := collector.walk.get("symlink")) and w["count"]:
        lines.append(
            f"not indexed: {w['count']} symbolic link(s): links are never followed, because the target may lie "
            "outside this folder"
        )
    if (w := collector.walk.get("unsupported_type")) and w["count"]:
        exts = ", ".join(f"{e} {n}" for e, n in w["extensions"].most_common(6))
        lines.append(
            f"not indexed: {w['count']} file(s) of a type Locus does not read ({exts}); "
            "LOCUS_EXTENSIONS names the types it reads"
        )
    return lines
