"""Team grants, the folder side (pure; no crypto, no network): which folders one grant opens, and the guard that keeps
every answer inside them. The verifier that decides whether a grant is live is `locus.team_grant`; this part is core
because `service.Engine.scoped` needs it and the core imports no adapter (tests/test_core_boundary.py).

A file outside the scope is not hidden, it is not there: not in a search, a listing, a count, a read, an error message
or the coverage line. `ScopedGuard.visible` always reports 0 hidden and every refusal is one sentence, so a grantee
cannot tell a file outside the grant from a file that does not exist."""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..ingest.store import _under

REGISTRY_DIR = "team"
REGISTRY_FILE = "shared_folders.json"
_ID_RE = re.compile(r"[A-Za-z0-9._:-]{1,64}")


@dataclass(frozen=True)
class Scope:
    """The folders one grant opens (absolute paths, as the index spells them). Empty scope: nothing."""

    roots: tuple[str, ...] = ()

    def contains(self, path: str) -> bool:
        return any(_under(path, root) for root in self.roots)

    @property
    def single_root(self) -> str | None:
        return self.roots[0] if len(self.roots) == 1 else None


class FolderRegistry:
    """folder id -> absolute folder path, written by the owner (`register`) and read at every call, so a folder the
    owner un-registers stops being reachable at once. A file that cannot be read or parsed means an empty registry
    (nothing is granted), never a guess. Lives in `<data dir>/team/shared_folders.json`, owner-only."""

    def __init__(self, data_dir: Path) -> None:
        self.file = Path(data_dir).expanduser() / REGISTRY_DIR / REGISTRY_FILE
        self._lock = threading.Lock()

    def _load(self) -> dict[str, str]:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        folders = data.get("folders") if isinstance(data, dict) else None
        if not isinstance(folders, dict):
            return {}
        return {k: v for k, v in folders.items() if isinstance(k, str) and isinstance(v, str) and _ID_RE.fullmatch(k)}

    def folders(self) -> dict[str, str]:
        return self._load()

    def resolve(self, folder_ids: tuple[str, ...]) -> Scope:
        known = self._load()
        roots = tuple(dict.fromkeys(known[i] for i in folder_ids if i in known))
        return Scope(roots)

    def register(self, path: str | Path, *, home: Path | None = None) -> str:
        """Share *path* (a folder that exists) and return its id. Refuses a filesystem root, the home folder and the
        data folder: those are never one grant. The path is stored as given after `normpath` (the index spells paths the
        way it was run on them; a spelling the index does not use simply grants nothing)."""
        folder = Path(path).expanduser()
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("A shared folder must be an existing folder, given as an absolute path.")
        text = unicodedata.normalize("NFC", os.path.normpath(str(folder)))
        guarded = {Path(os.path.realpath(p)) for p in (home or Path.home(), self.file.parent.parent)}
        if Path(os.path.realpath(text)) in guarded or Path(text).parent == Path(text):
            raise ValueError(
                "That folder is too broad to share (a drive root, the home folder or the Locus data folder)."
            )
        with self._lock:
            folders = self._load()
            for known_id, known_path in folders.items():
                if known_path == text:
                    return known_id
            new_id = "fld_" + secrets.token_hex(5)
            folders[new_id] = text
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"folders": folders}, handle, ensure_ascii=False, indent=1)
            os.replace(tmp, self.file)
            return new_id

    def unregister(self, folder_id: str) -> bool:
        with self._lock:
            folders = self._load()
            if folder_id not in folders:
                return False
            del folders[folder_id]
            tmp = self.file.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"folders": folders}, handle, ensure_ascii=False, indent=1)
            os.replace(tmp, self.file)
            return True


class ScopedGuard:
    """A `restrictions.Guard` narrowed to one grant's scope. Everything the base guard decides still applies (the
    deny-list, closed and excluded folders); a path must also lie inside the scope. It reports nothing about what it
    hid: `visible` returns hidden 0, and `read_refusal` gives one sentence for every reason, so a grantee cannot tell a
    file outside the grant from a file that does not exist."""

    def __init__(self, base: Any, scope: Scope) -> None:
        self._base = base
        self.scope = scope

    def allowed(self, path: str) -> bool:
        return self.scope.contains(path) and self._base.allowed(path)

    def visible(self, paths: list[str]) -> tuple[list[str], int]:
        return [p for p in paths if self.allowed(p)], 0

    def read_refusal(self, path: str) -> str | None:
        if not self.allowed(path):
            return "That path is not available"
        real = os.path.realpath(path)
        if unicodedata.normalize("NFC", real) != unicodedata.normalize("NFC", path) and not self.allowed(real):
            return "That path is not available"
        return None

    def __getattr__(self, name: str) -> Any:  # profile, untrusted, policy, ...: the base guard's answers
        return getattr(self._base, name)
