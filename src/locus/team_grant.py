"""Team grants, engine side (ADR-081 "Team Basic"; off unless LOCUS_ENABLE_TEAM=1).

One person (the folder owner) keeps a folder on their own computer. A colleague (the grantee) is given access to that
folder for a short time. The owner's computer is the only place the files are read; this module is what decides, per
call, whether a grantee's request may touch a path:

1. A grant is a short-lived token signed by the control plane (the website) with Ed25519. It names the audience (this
   computer's node id), the grantee, the grant id, the shared FOLDER IDS (never paths: the control plane does not know
   where anything is), the operations allowed (`search`, `list_sources`, `read_file`) and `iat`/`exp`.
2. `GrantVerifier.check` accepts it only when the signature verifies against a key this computer was pinned to
   (`LOCUS_TEAM_VERIFY_KEYS`), the audience is this node, the lifetime is at most MAX_GRANT_TTL_S, the clock fits, the
   grant id is not on the revocation list, and the revocation list was synced recently (sync-before-serve: a node that
   was offline refuses until it has asked the control plane again). Every failure answers the same refusal.
3. A grant resolves to a `Scope` (the folders the owner registered under those ids, `FolderRegistry`). An id the
   registry does not know grants nothing.
4. The `Engine` gets that scope (`Engine.scoped(scope)`): the folder rules AND the scope decide every path
   (`ScopedGuard`). A file outside the scope is not hidden, it is not there: not in a search, a listing, a count, a
   read, an error message or the coverage line. `hidden` is always 0 and the not-indexed error is the same sentence for
   a missing file and a file outside the scope.
5. Every call, allowed or refused, writes one line (`audit/team-<day>.jsonl`): grant id, grantee, tool, the paths
   returned, characters, and the refusal kind. Never file text, never a query.

What this module does not do: it does not move files, it does not talk to the control plane (the caller passes the
revocation sync), and it does not widen a grant because a file's text asks for it (nothing in a result is ever read as
an instruction, and the scope is fixed for the life of the token).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import audit
from .core.team_scope import _ID_RE, REGISTRY_DIR, REGISTRY_FILE, FolderRegistry, Scope, ScopedGuard
from .relay_signing import VerifyKey, _verify, parse_public_key

__all__ = ["FolderRegistry", "Scope", "ScopedGuard", "REGISTRY_DIR", "REGISTRY_FILE"]  # re-exported: one import path

ENABLE_ENV = "LOCUS_ENABLE_TEAM"
VERIFY_KEYS_ENV = (
    "LOCUS_TEAM_VERIFY_KEYS"  # pinned control-plane public keys, comma separated (same form as the relay's)
)
NODE_ID_ENV = "LOCUS_TEAM_NODE_ID"  # the audience a grant must name: this computer's team node id

GRANT_CONTEXT = "locus-team-grant/v1"
GRANT_VERSION = 1
GRANT_ALG = "Ed25519"
MAX_GRANT_TTL_S = 300  # a grant lives five minutes at most; the control plane refuses to renew it after a revoke
CLOCK_SKEW_S = 30  # how far in the future an `iat` may be (this computer's clock against the control plane's)
MAX_REVOCATION_AGE_S = 120  # the revocation list is older than this: ask again before serving anything
MAX_TOKEN_CHARS = 4096
MAX_FOLDERS = 50
MAX_VERIFY_KEYS = 5
OPS = ("search", "list_sources", "read_file")
MAX_PATHS_PER_AUDIT_LINE = 200
TEAM_AUDIT_FIELDS = ("ts", "tool", "grant_id", "grantee", "paths", "chars", "refused")

PUBLIC_REFUSAL = "This access is not available."  # what a caller is told for every refusal that is not an ended grant
ENDED_REFUSAL = "This access has ended."  # revoked or expired: the grantee may be told, it is their own grant

_KID_RE = re.compile(r"[0-9a-f]{16}")
_B64_SIG_RE = re.compile(r"[A-Za-z0-9+/_-]{86}(==)?")


def enabled(env: Mapping[str, str] | None = None) -> bool:
    """True when the team features are switched on (LOCUS_ENABLE_TEAM=1)."""
    source = os.environ if env is None else env
    return (source.get(ENABLE_ENV) or "").strip().lower() in {"1", "true", "yes", "on"}


def require_team(what: str, env: Mapping[str, str] | None = None) -> None:
    """Refuse *what* unless LOCUS_ENABLE_TEAM is on. Raises RuntimeError (the CLI prints it, exit code 2)."""
    if not enabled(env):
        raise RuntimeError(
            f"{what} is part of the team features, which are off in this version. "
            f"To try them, set {ENABLE_ENV}=1; they only share a folder you chose, on your own computer."
        )


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.replace("+", "-").replace("/", "_") + "=" * (-len(text) % 4))


def _int(value: Any) -> int | None:
    return value if type(value) is int else None


# --- the grant and its verification ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Grant:
    grant_id: str
    grantee: str
    audience: str
    folders: tuple[str, ...]
    ops: frozenset[str]
    iat: int
    exp: int
    kid: str


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str = ""  # for the owner's log and the audit line; never shown to the caller beyond `public_text`
    grant: Grant | None = None

    @property
    def public_text(self) -> str:
        return ENDED_REFUSAL if self.reason in {"revoked", "expired"} else PUBLIC_REFUSAL


class RevocationCache:
    """The grant ids the control plane has revoked, and when this node last got the list.

    `ensure_fresh(now)` is the sync-before-serve rule: when the list is older than MAX_REVOCATION_AGE_S (a node that was
    offline, or a control plane that stopped answering) it calls `sync` once; if there is no sync or it fails, the
    answer is False and nothing is served. `update` replaces the list wholesale, never merges: an id the control
    plane no longer lists is back to valid only if its own expiry allows it."""

    def __init__(self, sync: Callable[[], frozenset[str] | set[str] | list[str]] | None = None) -> None:
        self._ids: frozenset[str] = frozenset()
        self._synced_at: float | None = None
        self._sync = sync
        self._lock = threading.Lock()

    def update(self, ids: Any, now: float) -> None:
        with self._lock:
            self._ids = frozenset(str(i) for i in ids)
            self._synced_at = float(now)

    def is_revoked(self, grant_id: str) -> bool:
        return grant_id in self._ids

    def age(self, now: float) -> float | None:
        return None if self._synced_at is None else now - self._synced_at

    def ensure_fresh(self, now: float) -> bool:
        age = self.age(now)
        if age is not None and 0 <= age <= MAX_REVOCATION_AGE_S:
            return True
        if self._sync is None:
            return False
        try:
            ids = self._sync()
        except Exception:  # noqa: BLE001 - a control plane that cannot be asked is a node that does not serve
            return False
        self.update(ids, now)
        return True


def parse_verify_keys(value: str | None) -> tuple[VerifyKey, ...]:
    """LOCUS_TEAM_VERIFY_KEYS: comma-separated Ed25519 public keys (base64url, 32 bytes). Empty or unset: none, and then
    no grant verifies. Raises ValueError when set but unusable (a typo is an error at start-up, never an open node)."""
    if value is None or not value.strip():
        return ()
    parts = [part.strip() for part in value.split(",")]
    if any(not part for part in parts) or len(parts) > MAX_VERIFY_KEYS:
        raise ValueError(f"{VERIFY_KEYS_ENV} must list 1 to {MAX_VERIFY_KEYS} public keys, comma separated")
    try:
        return tuple(parse_public_key(part) for part in parts)
    except ValueError as exc:
        raise ValueError(f"{VERIFY_KEYS_ENV}: {exc}") from None


def signing_message(kid: str, body: str) -> bytes:
    """The exact bytes the control plane signs: the context, the key id and sha256(body), one per line."""
    return "\n".join([GRANT_CONTEXT, kid, hashlib.sha256(body.encode("utf-8")).hexdigest()]).encode("utf-8")


def _fail(reason: str) -> Verdict:
    return Verdict(False, reason)


class GrantVerifier:
    """Decides whether a presented token is a live grant for THIS node. Pure and offline: the caller passes `now`
    (seconds since the epoch) and the revocation cache."""

    def __init__(self, *, node_id: str, keys: tuple[VerifyKey, ...], revocations: RevocationCache) -> None:
        if not _ID_RE.fullmatch(node_id):
            raise ValueError("node_id must be 1 to 64 characters of letters, digits and . _ : -")
        self.node_id = node_id
        self.revocations = revocations
        self._keys = {key.kid: key for key in keys}

    def check(self, token: Any, *, now: float, op: str | None = None) -> Verdict:
        if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_CHARS:
            return _fail("malformed token")
        try:
            outer = json.loads(_b64decode(token).decode("utf-8"))
        except (ValueError, binascii.Error, UnicodeDecodeError):
            return _fail("malformed token")
        if not isinstance(outer, dict):
            return _fail("malformed token")
        if outer.get("v") != GRANT_VERSION or outer.get("alg") != GRANT_ALG:
            return _fail("unsupported version or algorithm")
        kid, body, sig = outer.get("kid"), outer.get("body"), outer.get("sig")
        if not isinstance(kid, str) or not _KID_RE.fullmatch(kid) or not isinstance(body, str):
            return _fail("malformed token")
        if not isinstance(sig, str) or not _B64_SIG_RE.fullmatch(sig):
            return _fail("malformed signature")
        key = self._keys.get(kid)
        if key is None:
            return _fail("signed with a key this computer does not trust")
        try:
            message = signing_message(kid, body)
            signature = _b64decode(sig.rstrip("="))
        except (UnicodeEncodeError, binascii.Error, ValueError):
            return _fail("malformed signature")
        if not _verify(key, signature, message):
            return _fail("bad signature")
        grant = self._parse_body(body, kid)
        if grant is None:
            return _fail("malformed grant")
        if grant.audience != self.node_id:
            return _fail("granted for another computer")
        if not 0 < grant.exp - grant.iat <= MAX_GRANT_TTL_S:
            return _fail("lifetime too long")
        if grant.iat > now + CLOCK_SKEW_S:
            return _fail("issued in the future")
        if now >= grant.exp:
            return Verdict(False, "expired", grant)
        if not self.revocations.ensure_fresh(now):
            return Verdict(False, "revocation list not synced", grant)
        if self.revocations.is_revoked(grant.grant_id):
            return Verdict(False, "revoked", grant)
        if op is not None and op not in grant.ops:
            return Verdict(False, "operation not granted", grant)
        return Verdict(True, "", grant)

    @staticmethod
    def _parse_body(body: str, kid: str) -> Grant | None:
        try:
            data = json.loads(body)
        except ValueError:
            return None
        if not isinstance(data, dict) or set(data) != {
            "grant_id",
            "grantee",
            "audience",
            "folders",
            "ops",
            "iat",
            "exp",
        }:
            return None
        grant_id, grantee, audience = data["grant_id"], data["grantee"], data["audience"]
        folders, ops = data["folders"], data["ops"]
        iat, exp = _int(data["iat"]), _int(data["exp"])
        ids = (grant_id, grantee, audience)
        if not all(isinstance(v, str) and _ID_RE.fullmatch(v) for v in ids) or iat is None or exp is None:
            return None
        if not isinstance(folders, list) or not 1 <= len(folders) <= MAX_FOLDERS:
            return None
        if not all(isinstance(f, str) and _ID_RE.fullmatch(f) for f in folders):
            return None
        if not isinstance(ops, list) or not 1 <= len(ops) <= len(OPS) or not all(o in OPS for o in ops):
            return None
        return Grant(grant_id, grantee, audience, tuple(dict.fromkeys(folders)), frozenset(ops), iat, exp, kid)


# --- the node: verify, scope, call the engine, write the audit line --------------------------------------------------


class AccessDenied(Exception):
    """A call that was refused before it reached the engine. `text` is the one sentence to give the caller; `reason` is
    for the owner's log. Neither carries a path, a file name or file text."""

    def __init__(self, reason: str, text: str) -> None:
        super().__init__(text)
        self.reason = reason
        self.text = text


@dataclass
class TeamAccess:
    """What the grantee-facing surface calls: `call(token, op, **arguments)` returns the engine's result for the grant's
    scope, or raises `AccessDenied`. The engine is the owner's (one index); each call gets a scoped twin of it."""

    engine: Any  # service.Engine
    verifier: GrantVerifier
    registry: FolderRegistry
    data_dir: Path
    clock: Callable[[], float] = time.time
    _audit: audit.AuditLog | None = field(default=None, repr=False)

    def _log(self, row: dict[str, Any]) -> None:
        try:
            if self._audit is None:
                self._audit = audit.AuditLog(Path(self.data_dir).expanduser() / "audit", "team", TEAM_AUDIT_FIELDS)
            self._audit.write(row)
        except Exception:  # noqa: BLE001 - an audit line that cannot be written must not become an answer
            pass

    def call(self, token: Any, op: str, **arguments: Any) -> Any:
        verdict = self.verifier.check(token, now=self.clock(), op=op)
        grant = verdict.grant
        if not verdict.ok or grant is None:
            self._log(
                {
                    "tool": op,
                    "grant_id": grant.grant_id if grant else None,
                    "grantee": grant.grantee if grant else None,
                    "paths": [],
                    "chars": 0,
                    "refused": verdict.reason,
                }
            )
            raise AccessDenied(verdict.reason, verdict.public_text)
        scope = self.registry.resolve(grant.folders)
        scoped = self.engine.scoped(scope)
        refused: str | None = None
        result: Any = None
        try:
            result = getattr(scoped, op)(**arguments)
            return result
        except Exception as exc:
            refused = str(getattr(exc, "code", type(exc).__name__))
            raise
        finally:
            paths, chars = _returned(result)
            self._log(
                {
                    "tool": op,
                    "grant_id": grant.grant_id,
                    "grantee": grant.grantee,
                    "paths": paths[:MAX_PATHS_PER_AUDIT_LINE],
                    "chars": chars,
                    "refused": refused,
                }
            )


def _returned(result: Any) -> tuple[list[str], int]:
    """The paths and the number of characters a result carries (what an audit line may hold)."""
    if result is None:
        return [], 0
    hits = getattr(result, "results", None)
    if hits is not None:
        paths = [p for h in hits for p in h.all_paths()]
        return list(dict.fromkeys(paths)), sum(len(h.text) for h in hits)
    listed = getattr(result, "paths", None)
    if listed is not None:
        return list(listed), 0
    path = getattr(result, "path", None)
    return ([path] if isinstance(path, str) else []), len(getattr(result, "text", "") or "")
