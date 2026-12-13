"""Runtime settings for Locus. Read once from the environment / .env via get_settings()."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import find_dotenv, load_dotenv

# What `locus index` picks up unless LOCUS_EXTENSIONS says otherwise. parsers.py can read a few more
# (.xml, .ini, .cfg); those are opt-in. Everything from .pptx down arrived
# in engine 0.1.2.
DEFAULT_EXTENSIONS: tuple[str, ...] = (
    ".md",
    ".txt",
    ".rst",
    ".pdf",
    ".docx",
    ".py",
    ".js",
    ".ts",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".html",
    ".pptx",
    ".xlsx",
    ".odt",
    ".ods",
    ".odp",
    ".epub",
    ".rtf",
    ".markdown",
    ".mdx",
    ".org",
    ".tex",
    ".tsv",
    ".ipynb",
    # W2: plain-text source and subtitles; parsers.py guards against lockfiles, minified and generated files.
    ".htm",
    ".sql",
    ".sh",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".go",
    ".rs",
    ".swift",
    ".java",
    ".kt",
    ".rb",
    ".php",
    ".srt",
    ".vtt",
    ".tsx",
    ".jsx",
    ".mjs",
    ".mts",
    ".cjs",
    ".log",
)

# Directories that are never walked.
SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".locus",
        ".idea",
        ".vscode",
        "dist",
        "build",
        ".cache",
        ".Trash",
    }
)


def _normalize_ext(raw: str) -> str:
    """'.txt' and 'txt' both become '.txt' — Path.suffix always includes the leading dot,
    so a bare 'txt,md' in LOCUS_EXTENSIONS used to match nothing and silently index zero files."""
    e = raw.strip().lower()
    return e if e.startswith(".") else f".{e}"


# OPS-007: the one place the engine learns which host serves Locus's API. Every hosted URL the
# engine calls (embed relay, relay token, account status) and every Locus link it prints (the
# remote-MCP connector URL, the billing page) derives from LOCUS_API_BASE. Nothing else in src/
# may hard-code a Locus host; tests/test_config.py greps for it.
#
# Default history: 0.1.0 shipped https://locus-rwhy.vercel.app; 0.1.1 to 0.2.2 used https://locusfiles.com (runbook
# D19, after the 10-01 cutover; https://locusfiles.com/api/health answered 200 on 2026-10-01); from 0.2.3 the default is
# https://locusfiles.tech. Every engine already installed keeps calling the host it shipped with, so keep the
# vercel.app alias and locusfiles.com attached and serving /api/* indefinitely (lib/canonical-host.ts never redirects
# /api/*). On 2026-12-13 GET /api/health on .com and .tech named the same deployment, and GET
# /api/support/account-status answered 401 with no redirect on both. The website's lib/site.ts fallback lives in
# another repository; no test here compares the two (the hosted modes are off by default).
#
# The engine has no allow-list of Locus hosts: LOCUS_SITE_URL and LOCUS_API_BASE accept any https base, so
# LOCUS_API_BASE=https://locusfiles.com keeps every hosted call on .com with no code change (tests/test_site_url.py,
# tests/test_config.py and tests/test_cli_setup.py check both domains). Changing the default again means changing
# _DEFAULT_SITE_URL here, the tests that pin it (tests/test_site_url.py, tests/test_cli_setup.py, tests/test_config.py)
# and the docs, and keeping the old host serving /api/* for engines already installed.
SITE_URL_ENV = "LOCUS_SITE_URL"
_DEFAULT_SITE_URL = "https://locusfiles.tech"

# The address of the marketing, install and documentation pages: every link Locus prints to a person points here.
# Sign-in and the hosted services use SITE_URL above (the same host by default since 0.2.3, but LOCUS_SITE_URL and
# LOCUS_API_BASE move only those).
MARKETING_URL = "https://locusfiles.tech"


def _site_url(raw: str | None) -> str:
    """The public site address: LOCUS_SITE_URL when it is an https URL (plain http only to a loopback host), else the
    default. Used for the links Locus prints and as the default API base. A value that is not a base URL is ignored."""
    value = (raw or "").strip().rstrip("/")
    parts = urlsplit(value)
    ok = parts.scheme in ("https", "http") and parts.hostname and "?" not in value and "#" not in value
    if ok and parts.scheme == "http" and parts.hostname not in _LOOPBACK_HOSTS:
        ok = False
    return value if ok else _DEFAULT_SITE_URL


# The one place the site address is written down; every printed link to the site derives from it.
SITE_URL = _site_url(os.environ.get(SITE_URL_ENV))
DEFAULT_API_BASE = SITE_URL

# The on-device model when LOCUS_LOCAL_MODEL is not set: multilingual (about 100 languages), MIT, 512-token window.
# Replaced the English-only BAAI/bge-small-en-v1.5 in 0.2.0 (which finds the right Hebrew passage for 13% of questions).
DEFAULT_LOCAL_MODEL = "intfloat/multilingual-e5-small"

# Paths under the API base. They are routes of Locus's website, not configuration.
EMBED_RELAY_PATH = "/api/embed-relay"
RELAY_TOKEN_PATH = "/api/relay/token"
MCP_RELAY_PATH = "/api/mcp/relay"
ACCOUNT_STATUS_PATH = "/api/support/account-status"
BILLING_PATH = "/account/billing"

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

# Features that are off in this version unless a user switches them on explicitly (decided 2026-11-14).
# The hosted modes send text to Locus's servers; Notion sync copies page text as plaintext Markdown into the data
# directory. Neither runs because a key or a credential happens to be present.
HOSTED_ENABLE_ENV = "LOCUS_ENABLE_HOSTED"
NOTION_ENABLE_ENV = "LOCUS_ENABLE_NOTION"
HARD_LINKS_ENV = "LOCUS_ALLOW_HARD_LINKS"  # index files that have more than one hard link (skipped by default)
ONLINE_ONLY_ENV = "LOCUS_INCLUDE_ONLINE_ONLY"  # read cloud-only files, which downloads them (skipped by default)
TEST_EMBEDDER_ENV = "LOCUS_ALLOW_TEST_EMBEDDER"  # test-only: allows LOCUS_EMBEDDER=hash (tests/conftest.py sets it)
_ON = frozenset({"1", "true", "yes", "on"})


def feature_enabled(name: str) -> bool:
    """True when the environment variable *name* (read after .env is loaded) is 1, true, yes or on."""
    return (os.getenv(name) or "").strip().lower() in _ON


def require_hosted(what: str) -> None:
    """Refuse *what* (a command or setting) unless LOCUS_ENABLE_HOSTED is on. Raises RuntimeError, which the CLI
    prints as `error: ...` with exit code 2."""
    if not feature_enabled(HOSTED_ENABLE_ENV):
        raise RuntimeError(
            f"{what} uses Locus's hosted services (the relay, managed embeddings), which are off in this version. "
            f"To switch them on, set {HOSTED_ENABLE_ENV}=1 and give a Locus account key in LOCUS_API_KEY. "
            "Text you index or search would then be sent to Locus's servers: see 'What leaves your computer' in the "
            "README."
        )


def require_real_embedder(kind: str) -> None:
    """Refuse the offline test embedder (LOCUS_EMBEDDER=hash) unless LOCUS_ALLOW_TEST_EMBEDDER is on. Its vectors are
    hashed words: indexing with it works and search then returns results that look plausible and mean nothing, so a
    real user must never end up with it by a typo or a copied test setting. Raises RuntimeError (exit 2 in the CLI)."""
    if kind == "hash" and not feature_enabled(TEST_EMBEDDER_ENV):
        raise RuntimeError(
            "LOCUS_EMBEDDER=hash is the offline test embedder: its vectors carry no meaning, so searches would return "
            "results that look plausible and are not. It is refused outside tests. Use LOCUS_EMBEDDER=local (the "
            "default), voyage or openai."
        )


# The shortest value `locus setup --managed` saves as a Locus key (configure._KEY_RE): a real key is "locus_live_" and
# more, a test or staging key may be shorter.
API_KEY_MIN_LENGTH = 8


def api_key_problem(key: str | None) -> str | None:
    """Why LOCUS_API_KEY cannot be a Locus key, as one line for stderr or a tool answer; None when it can or is not set
    (each caller words "not set" itself). Checked before any request carries the key: a paste that failed in a terminal
    (Ctrl+V in a Windows PowerShell 5.1 hidden prompt types the control character 0x16) used to reach the server as
    `Bearer \\x16` and come back as a bare HTTP 400. Names the length, never the key."""
    if not key:
        return None
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in key):
        what = "contains a control character"
    elif not (key.isascii() and key.isprintable()):
        what = "contains a character outside printable ASCII"
    elif len(key) < API_KEY_MIN_LENGTH:
        what = f"is too short for a Locus key, which has at least {API_KEY_MIN_LENGTH} characters"
    else:
        return None
    return f"LOCUS_API_KEY looks wrong: it {what} (length {len(key)}); the paste may have failed, set it again"


def require_api_key(key: str | None) -> None:
    """Raise RuntimeError (exit code 2 in the CLI) when LOCUS_API_KEY is set but cannot be a key (api_key_problem)."""
    if problem := api_key_problem(key):
        raise RuntimeError(problem)


def require_notion(what: str) -> None:
    """Refuse *what* unless LOCUS_ENABLE_NOTION is on. Raises RuntimeError (exit code 2 in the CLI)."""
    if not feature_enabled(NOTION_ENABLE_ENV):
        raise RuntimeError(
            f"{what} is off in this version. It copies the text of your Notion pages as plaintext Markdown files "
            "into your Locus data folder (sources/notion), readable by anything that can read that folder, and "
            f"indexes them. To switch it on, set {NOTION_ENABLE_ENV}=1."
        )


def normalize_api_base(raw: str | None) -> str:
    """LOCUS_API_BASE (or the default) as `scheme://host[:port][/prefix]`, without a trailing slash.

    https only, except plain http to a loopback host for local relay development: the managed API
    key travels in every request's Authorization header, so it must never cross a network in clear.
    """
    value = (raw or "").strip() or DEFAULT_API_BASE
    base = value.rstrip("/")
    parts = urlsplit(base)
    # "?" / "#" are refused even when empty: "https://x?" would yield "https://x?/api/embed-relay",
    # which silently requests the site root (review F9).
    if parts.scheme not in ("https", "http") or not parts.hostname or "?" in base or "#" in base:
        raise RuntimeError(f"LOCUS_API_BASE={value!r} is not a base URL such as https://example.com")
    if parts.scheme == "http" and parts.hostname not in _LOOPBACK_HOSTS:
        raise RuntimeError(
            f"LOCUS_API_BASE={value!r} must use https (plain http is allowed only for a localhost relay in development)"
        )
    return base


def api_url(base: str, path: str) -> str:
    """A Locus website URL under *base* (already normalized by normalize_api_base)."""
    return f"{base}{path}"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    collection: str
    embedder: str  # voyage | openai | local | managed | hash
    voyage_model: str
    openai_model: str
    local_model: str
    chunk_tokens: int
    overlap_tokens: int
    max_file_mb: float
    extensions: tuple[str, ...]
    managed_api_key: str | None = None
    # True when LOCUS_CHUNK_TOKENS is set: it then wins over a collection's recorded chunk size.
    chunk_tokens_explicit: bool = False
    api_base: str = DEFAULT_API_BASE
    managed_relay_url: str = api_url(DEFAULT_API_BASE, EMBED_RELAY_PATH)
    mcp_token: str | None = None
    mcp_relay_token_url: str = api_url(DEFAULT_API_BASE, RELAY_TOKEN_PATH)
    mcp_relay_supabase_url: str = "https://dmtybqtqvnagwcffhuzr.supabase.co"
    mcp_relay_supabase_anon_key: str | None = None
    # SEC-021: pin the relay's request-signing public keys (comma-separated) instead of using the ones
    # /api/relay/token publishes. For a staging relay or a cautious user; unset in production.
    mcp_relay_verify_keys: str | None = None
    support_account_status_url: str = api_url(DEFAULT_API_BASE, ACCOUNT_STATUS_PATH)
    # Not called by the engine: the remote-MCP connector URL a user adds in a web AI app (served by
    # Locus's website), and the page a budget or billing stop points to.
    mcp_relay_url: str = api_url(DEFAULT_API_BASE, MCP_RELAY_PATH)
    billing_url: str = api_url(DEFAULT_API_BASE, BILLING_PATH)
    # Set when LOCUS_API_BASE is invalid. The URLs derived from it are then "" (never a URL a request
    # could go to), and the error is raised only where one is used (hosted_url): a bad optional
    # variable must not break local-only commands (`locus stats`, `locus serve`'s local tools).
    api_base_error: str | None = None

    def hosted_url(self, url: str) -> str:
        """*url* (one of the hosted-URL fields above), or the LOCUS_API_BASE configuration error
        when it could not be derived. Call it wherever a hosted Locus URL is about to be used."""
        if url:
            return url
        raise RuntimeError(self.api_base_error or "No Locus API URL is configured (set LOCUS_API_BASE).")


# src/locus/config.py -> the repo root when running from a source checkout, else None. An installed
# engine (pipx/uv/venv) must not pick up whatever .env sits above site-packages (e.g. ~/.env).
_REPO_ROOT = Path(__file__).resolve().parents[2]
_SOURCE_CHECKOUT: Path | None = (
    _REPO_ROOT
    if (_REPO_ROOT / "pyproject.toml").is_file() and (_REPO_ROOT / "src" / "locus" / "config.py").is_file()
    else None
)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(find_dotenv(usecwd=True))  # .env in the current dir or its parents
    if _SOURCE_CHECKOUT:  # fallback for editable installs only: never walk up from site-packages (F4)
        load_dotenv(_SOURCE_CHECKOUT / ".env")
    exts = os.getenv("LOCUS_EXTENSIONS")
    base_error: str | None = None
    try:
        base = normalize_api_base(os.getenv("LOCUS_API_BASE"))
    except RuntimeError as exc:
        base, base_error = "", str(exc)

    def hosted(path: str) -> str:
        return api_url(base, path) if base else ""

    return Settings(
        data_dir=Path(os.getenv("LOCUS_DATA_DIR", str(Path.home() / ".locus"))).expanduser(),
        collection=os.getenv("LOCUS_COLLECTION", "locus"),
        embedder=os.getenv("LOCUS_EMBEDDER", "local").strip().lower(),
        voyage_model=os.getenv("LOCUS_VOYAGE_MODEL", "voyage-4"),
        openai_model=os.getenv("LOCUS_OPENAI_MODEL", "text-embedding-3-small"),
        local_model=os.getenv("LOCUS_LOCAL_MODEL", DEFAULT_LOCAL_MODEL),
        managed_api_key=(os.getenv("LOCUS_API_KEY") or "").strip() or None,  # a pasted key often brings a newline
        api_base=base,
        api_base_error=base_error,
        # A per-URL override (local relay development and tests) still wins over LOCUS_API_BASE.
        managed_relay_url=os.getenv("LOCUS_RELAY_URL") or hosted(EMBED_RELAY_PATH),
        mcp_token=os.getenv("LOCUS_MCP_TOKEN"),
        mcp_relay_token_url=os.getenv("LOCUS_MCP_RELAY_TOKEN_URL") or hosted(RELAY_TOKEN_PATH),
        mcp_relay_supabase_url=os.getenv("LOCUS_MCP_RELAY_SUPABASE_URL", "https://dmtybqtqvnagwcffhuzr.supabase.co"),
        mcp_relay_supabase_anon_key=os.getenv("LOCUS_MCP_RELAY_SUPABASE_ANON_KEY"),
        mcp_relay_verify_keys=os.getenv("LOCUS_RELAY_VERIFY_KEYS"),
        support_account_status_url=os.getenv("LOCUS_SUPPORT_ACCOUNT_STATUS_URL") or hosted(ACCOUNT_STATUS_PATH),
        mcp_relay_url=hosted(MCP_RELAY_PATH),
        billing_url=hosted(BILLING_PATH),
        chunk_tokens=int(os.getenv("LOCUS_CHUNK_TOKENS", "700")),
        chunk_tokens_explicit="LOCUS_CHUNK_TOKENS" in os.environ,
        overlap_tokens=int(os.getenv("LOCUS_OVERLAP_TOKENS", "100")),
        max_file_mb=float(os.getenv("LOCUS_MAX_FILE_MB", "25")),
        extensions=tuple(_normalize_ext(e) for e in exts.split(",") if e.strip()) if exts else DEFAULT_EXTENSIONS,
    )
