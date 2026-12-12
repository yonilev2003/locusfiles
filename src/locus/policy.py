"""Folder roots, the default deny-list and per-folder profiles.

Pure: nothing here reads the disk except `load_policy` (one TOML file), and nothing guesses the home
directory: the caller passes it in, so tests run over a fake home. `Matcher.decide(path)` is the one
place that says whether a path may be indexed and why not; the walker (`ingest/indexer.iter_files`),
the dry run (`rootscan`) and later the freshness scan and `locus_read_file` confinement call it.

The deny-list is code, always on: a policy file can add restrictions (`[deny] paths`, `excluded` folders)
but cannot remove a default rule. Unknown keys are errors, never ignored: a typo in a restriction must
not fail open.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import hmac
import os
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib import resources
from pathlib import Path, PureWindowsPath

PROFILES: tuple[str, ...] = ("trusted", "untrusted", "read-only", "excluded")
DEFAULT_PROFILE = "trusted"
# Accepted so that a policy file naming it keeps loading (a policy file that cannot be read stops every file tool), but
# it changes nothing: no Locus tool writes to an indexed file, so every folder is read-only to Locus already, and a
# folder with one of these profiles is handled exactly like `trusted`. `locus index` and `locus doctor` say so
# (`profile_notes`), and the list of profiles an error message offers leaves them out.
NO_EFFECT_PROFILES: tuple[str, ...] = ("read-only",)

# Reason names (stable: they appear in the dry-run report). The walker reports them as `denied_<name>`.
DENY_REASONS: tuple[str, ...] = (
    "secrets_dir",
    "keychain",
    "browser_profile",
    "library",
    "package_cache",
    "evidence",
    "secret_file",
    "secret_content",
    "user_deny",
    "profile_excluded",
    "closed_folder",
    "outside_roots",
)
DENIED_SKIP_REASONS: tuple[str, ...] = tuple(f"denied_{r}" for r in DENY_REASONS)

# Folders below the home directory that stay closed until the user opens them (closed_folders.py says how): they mix
# files the user wrote with files other people wrote. Only Downloads (on Windows `%USERPROFILE%\Downloads`, which is
# the same name below the home directory). A parent root never opens one; only a `[[folder]]` entry for that folder, or
# for a folder inside it, does.
CLOSED_FOLDER_NAMES: tuple[str, ...] = ("Downloads",)

# Folders below the home directory (case-insensitive: macOS volumes usually are).
_SECRETS_DIRS = (
    (".ssh",),
    (".aws",),
    (".gnupg",),
    (".kube",),
    (".docker",),
    (".azure",),
    (".config", "gcloud"),
    (".config", "gh"),
    (".config", "op"),
)
_KEYCHAIN_DIRS = (
    ("Library", "Keychains"),
    (".local", "share", "keyrings"),  # Linux (GNOME Keyring)
    (".password-store",),  # Linux (pass)
    ("AppData", "Roaming", "Microsoft", "Credentials"),  # Windows
    ("AppData", "Local", "Microsoft", "Credentials"),
    ("AppData", "Roaming", "Microsoft", "Protect"),
)
_BROWSER_DIRS = (
    (".mozilla",),
    ("snap", "firefox"),  # Linux (snap)
    (".config", "google-chrome"),  # Linux
    (".config", "chromium"),
    (".config", "microsoft-edge"),
    (".config", "BraveSoftware"),
    ("AppData", "Local", "Google", "Chrome"),  # Windows
    ("AppData", "Local", "Microsoft", "Edge"),
    ("AppData", "Local", "BraveSoftware"),
    ("AppData", "Roaming", "Mozilla"),
    ("AppData", "Roaming", "Opera Software"),
    ("Library", "Safari"),
    ("Library", "Cookies"),
    ("Library", "Application Support", "Google", "Chrome"),
    ("Library", "Application Support", "Chromium"),
    ("Library", "Application Support", "Microsoft Edge"),
    ("Library", "Application Support", "BraveSoftware"),
    ("Library", "Application Support", "Arc"),
    ("Library", "Application Support", "Firefox"),
)
# Folder names denied wherever they occur. `node_modules`, `.venv`, `.git` and the rest of config.SKIP_DIRS keep
# their own walker reason (`skipped_dir`); these are the ones SKIP_DIRS does not name.
_PACKAGE_DIRS = frozenset({"site-packages", ".tox", ".gradle", ".m2", "pods", ".npm", ".pnpm-store"})
_EVIDENCE_GLOB = "security-evidence-*"

_SECRET_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".jks",
    ".p8", ".ppk", ".gpg", ".tfvars", ".ovpn", ".tfstate", ".tfstate.backup",
)  # fmt: skip
_KEYCHAIN_SUFFIXES = (".keychain", ".keychain-db", ".kdbx", ".1pux", ".opvault")
_SECRET_PREFIXES = ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")
_SECRET_NAMES = frozenset(
    {
        ".env", ".netrc", ".npmrc", ".pypirc", "kubeconfig",
        # browser stores that hold logins and session cookies (Chrome, Firefox)
        "cookies", "login data", "web data", "logins.json", "key3.db", "key4.db", "cookies.sqlite",
    }
)  # fmt: skip
# Whole words only, so "tokenizer.py" stays and "api-token.txt", "accessToken.json" and "cookies.txt" go.
_SECRET_WORDS = frozenset(
    {
        "token",
        "tokens",
        "secret",
        "secrets",
        "credential",
        "credentials",
        "password",
        "passwords",
        "passwd",
        "cookie",
        "cookies",
        "passphrase",
        "passphrases",
        "privatekey",
        "privatekeys",
        "privkey",
        "seedphrase",
        "recoveryphrase",
    }
)
# Two consecutive whole words that name a wallet's recovery phrase, a private key or two-factor recovery codes
# (`Private Key.txt`, `seed phrase.docx`, `github-recovery-codes.txt`). Each word alone is ordinary: `key-notes.md`,
# `seed-round.pdf`, `disaster-recovery.md`, `wallet-redesign.md`.
_SECRET_PHRASES = frozenset(
    {("private", "key"), ("private", "keys"), ("seed", "phrase"), ("seed", "phrases"), ("seed", "words"),
     ("recovery", "phrase"), ("recovery", "phrases"), ("recovery", "words"), ("recovery", "seed"),
     ("recovery", "code"), ("recovery", "codes"), ("backup", "codes"), ("backup", "phrase"),
     ("mnemonic", "phrase"), ("mnemonic", "words"), ("mnemonic", "seed"),
     ("wallet", "seed"), ("wallet", "backup"), ("wallet", "key"), ("wallet", "keys")}
)  # fmt: skip
# One of these words is the whole name of a text document (`seed.txt`, `Wallet.docx`, `my mnemonic.md`): a wallet
# secret. Anywhere else, or in code (`seed.sql` and `seed.ts` fill a database), it is an ordinary word.
_SECRET_ALONE = frozenset({"seed", "seeds", "mnemonic", "wallet"})
_TEXT_DOC_SUFFIXES = (".txt", ".md", ".markdown", ".rtf", ".doc", ".docx", ".odt", ".pages")
_ALONE_FILLER = frozenset({"my"})
# Hebrew: "password(s)" (סיסמה, סיסמא, סיסמת, סיסמאות, סיסמות), "private key(s)" (מפתח פרטי, מפתחות פרטיים) and
# "recovery words / phrase / codes" (מילות שחזור, ביטוי שחזור, קודי שחזור). A Hebrew word can carry up to two
# one-letter prefixes (ו ה ב ל מ ש כ: "and", "the", "in", "to", "from", "that", "as"), so "הסיסמאות" and
# "המפתח הפרטי" match too. Whole words only: "פרטי קשר" (contact details) and "שחזור נתונים" (data recovery) stay.
_HE_PREFIX = "[\u05d5\u05d4\u05d1\u05dc\u05de\u05e9\u05db]{0,2}"
_HEBREW_SECRET_WORD = re.compile(_HE_PREFIX + "(?:סיסמה|סיסמא|סיסמת|סיסמאות|סיסמות)")
_HEBREW_SECRET_PHRASES = (
    (re.compile(_HE_PREFIX + "מפתח(?:ות)?"), re.compile("ה?פרטי(?:ים)?")),
    (re.compile(_HE_PREFIX + "(?:מילות|מילים|ביטוי|צירוף|קוד|קודי)"), re.compile("[לה]{0,2}שחזור")),
)
# "token" in the name of a Markdown note is not a credential name only when every other word in the name is a topic
# word from the list below (`design-tokens.md`, `token-economics.md`); content checks (`secret_content`) still apply.
# A note called just `tokens.md`, any other qualifier (`api-token.md`, `stripe-token.md`, `token-backup.md`), every
# other secret word, and "token" in other file types (`api-token.txt`, `accessToken.json`) keep the file out.
_TOKEN_WORDS = frozenset({"token", "tokens"})
_TOKEN_TOPIC_WORDS = frozenset(
    {"design", "economics", "css", "theme", "themes", "color", "colors", "brand", "style", "styles", "ui", "tailwind",
     "figma", "w3c", "llm", "context", "count", "counting", "limit", "limits", "usage", "budget", "model", "notes",
     "note", "guide", "spec", "specs", "system", "pricing", "cost", "costs", "language", "parser", "lexer", "ideas"}
)  # fmt: skip
_PROSE_SUFFIXES = (".md", ".markdown", ".mdx", ".rst")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
# Words end at anything that is not a letter or a digit, in any script. Before, every letter outside a-z ended a word,
# so "Secretária.docx" held the word "secret" and was refused, and a Hebrew name had no words at all. A change between
# Latin and Hebrew letters also ends a word ("Passwordסיסמה" is two words).
_NON_WORD = re.compile(r"[\W_]+")
_SCRIPT_EDGE = re.compile(r"(?<=[A-Za-z0-9])(?=[\u05d0-\u05ea])|(?<=[\u05d0-\u05ea])(?=[A-Za-z0-9])")
# Vowel points and cantillation marks (not the maqaf, the Hebrew hyphen): a pointed word matches as written unpointed.
_HEBREW_MARKS = re.compile(r"[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7]")


class PolicyError(ValueError):
    """The policy file is malformed. The message names the offending key."""


@dataclass(frozen=True)
class FolderProfile:
    path: str
    profile: str


@dataclass(frozen=True)
class Policy:
    roots: tuple[str, ...] = ()
    folders: tuple[FolderProfile, ...] = ()
    library_allow: tuple[str, ...] = ()
    deny_paths: tuple[str, ...] = ()
    audit_queries: bool = False  # `[audit] queries = true`: the audit log also records the query text (default off)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str | None  # one of DENY_REASONS when not allowed
    profile: str  # profile of the deepest matching folder, DEFAULT_PROFILE if none


def _str_list(table: dict, key: str, where: str) -> tuple[str, ...]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise PolicyError(f"{where}{key} must be a list of strings")
    for v in value:
        _check_path_text(v, f"{where}{key}")
    return tuple(value)


def _is_windows() -> bool:
    return os.name == "nt"


def _check_path_text(text: str, where: str) -> None:
    if text == "~" or text.startswith(("~/", "/")):
        return
    if _is_windows() and (text.startswith("~\\") or PureWindowsPath(text).is_absolute()):
        return  # C:\Users\me\Notes, C:/Users/me/Notes, \\server\share\Notes and ~\Notes: Windows has no leading "/"
    where_windows = ", or on Windows C:/Users/me/Notes" if _is_windows() else ""
    raise PolicyError(f"{where}: {text!r} must start with ~/ or /{where_windows} (relative paths are ambiguous)")


def _only_keys(table: dict, allowed: set[str], where: str) -> None:
    unknown = sorted(set(table) - allowed)
    if unknown:
        raise PolicyError(f"unknown key {unknown[0]!r} in {where}")


def parse_policy(text: str) -> Policy:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        hint = ""
        if "\\" in text:  # a Windows path pasted into a double-quoted string: "\U" and "\n" are escapes, not folders
            hint = (
                " A backslash starts an escape inside a double-quoted TOML string. Write a Windows path in single "
                "quotes, 'C:\\Users\\me\\Notes', or with forward slashes, \"C:/Users/me/Notes\"."
            )
        raise PolicyError(f"not valid TOML: {err}.{hint}") from err
    _only_keys(data, {"version", "roots", "folder", "library", "deny", "audit"}, "the policy file")
    if data.get("version", 1) != 1:
        raise PolicyError(f"version {data['version']!r} is not supported (this Locus reads version 1)")
    roots = _str_list(data, "roots", "")
    folders: list[FolderProfile] = []
    for entry in data.get("folder", []):
        if not isinstance(entry, dict):
            raise PolicyError("[[folder]] entries must be tables")
        _only_keys(entry, {"path", "profile"}, "[[folder]]")
        path, profile = entry.get("path"), entry.get("profile")
        if not isinstance(path, str) or not isinstance(profile, str):
            raise PolicyError("[[folder]] needs a path and a profile, both strings")
        _check_path_text(path, "[[folder]] path")
        if profile not in PROFILES:
            offered = ", ".join(p for p in PROFILES if p not in NO_EFFECT_PROFILES)
            raise PolicyError(f"unknown profile {profile!r} for a folder (use one of {offered})")
        folders.append(FolderProfile(path, profile))
    library, deny = data.get("library", {}), data.get("deny", {})
    _only_keys(library, {"allow"}, "[library]")
    _only_keys(deny, {"paths"}, "[deny]")
    audit = data.get("audit", {})
    if not isinstance(audit, dict):
        raise PolicyError("[audit] must be a table")
    _only_keys(audit, {"queries"}, "[audit]")
    if not isinstance(audit.get("queries", False), bool):
        raise PolicyError("[audit] queries must be true or false")
    return Policy(
        roots=roots,
        folders=tuple(folders),
        library_allow=_str_list(library, "allow", "[library] "),
        deny_paths=_str_list(deny, "paths", "[deny] "),
        audit_queries=audit.get("queries", False),
    )


def profile_notes(policy: Policy) -> list[str]:
    """One line per `[[folder]]` entry whose profile has no effect (NO_EFFECT_PROFILES): what `locus index` and
    `locus doctor` print, so a rule that does nothing is not mistaken for one that does."""
    return [
        f'[[folder]] {f.path}: profile "{f.profile}" has no effect (no Locus tool changes your files, so the folder '
        'is handled as "trusted"); use "untrusted" to label the folder or "excluded" to keep it out'
        for f in policy.folders
        if f.profile in NO_EFFECT_PROFILES
    ]


def load_policy(path: Path) -> Policy:
    """The policy at *path*; a missing file means the defaults (no roots, no profiles)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return Policy()
    return parse_policy(text)


@functools.lru_cache(maxsize=1 << 17)  # the same folder names come back in every path of a big index
def _fold(text: str) -> str:
    # NFC first: APFS keeps the spelling of whoever created a name, so "Café" may arrive composed or decomposed (F5).
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())


def _parts(path: Path | str) -> tuple[str, ...]:
    return tuple(_fold(p) for p in Path(path).parts)


def _raw(text: str, home: Path) -> Path:
    return home if text == "~" else home / text[2:] if text.startswith(("~/", "~\\")) else Path(text)


def _expand(text: str, home: Path) -> tuple[str, ...]:
    return _parts(_raw(text, home))


def _variants(path: Path) -> tuple[tuple[str, ...], ...]:
    """*path* as written and as the file system resolves it (a link leads somewhere else), as folded components."""
    return tuple(dict.fromkeys((_parts(path), _parts(os.path.realpath(path)))))


def _starts(parts: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return parts[: len(prefix)] == prefix


def _contains(parts: tuple[str, ...], seq: tuple[str, ...]) -> bool:
    """True when *seq* occurs as consecutive path components anywhere in *parts*."""
    n = len(seq)
    return any(parts[i : i + n] == seq for i in range(len(parts) - n + 1))


def _by_first(seqs: tuple[tuple[str, ...], ...]) -> dict[str, tuple[tuple[str, ...], ...]]:
    index: dict[str, list[tuple[str, ...]]] = {}
    for seq in seqs:
        index.setdefault(seq[0], []).append(seq)
    return {first: tuple(group) for first, group in index.items()}


def _contains_any(parts: tuple[str, ...], index: dict[str, tuple[tuple[str, ...], ...]]) -> bool:
    """`any(_contains(parts, s) for s in seqs)` for the sequences behind *index* (`_by_first`), looking only where a
    sequence can start. The same answer, a few times faster on the long paths of a big index (query-time re-check)."""
    for i, part in enumerate(parts):
        for seq in index.get(part, ()):
            if parts[i : i + len(seq)] == seq:
                return True
    return False


def _foreign_library(parts: tuple[str, ...]) -> bool:
    """`/Users/<name>/Library` or `/Volumes/<disk>/Users/<name>/Library`: another user's or a backup's Library."""
    return any(p == "library" and i >= 2 and parts[i - 2] == "users" for i, p in enumerate(parts))


def secret_name(name: str) -> bool:
    """True for a file name that looks like a secret (kept conservative: a false skip is cheaper than a leak)."""
    low = _fold(name)
    if low in _SECRET_NAMES or low.startswith(".env.") or low.startswith(_SECRET_PREFIXES):
        return True
    if low.endswith(_SECRET_SUFFIXES):
        return True
    words = _words(name)
    found = _SECRET_WORDS.intersection(words)
    if found and found <= _TOKEN_WORDS and low.endswith(_PROSE_SUFFIXES):
        stem = _words(name.rsplit(".", 1)[0])
        others = [w for w in stem if w not in _TOKEN_WORDS]
        if others and all(w in _TOKEN_TOPIC_WORDS for w in others):
            found = frozenset()  # `design-tokens.md` is a note about design tokens; what is inside is still checked
    return bool(found) or "apikey" in "".join(words) or _wallet_or_key_name(low, words)


def _words(name: str) -> list[str]:
    """The words of a file name, case-folded: split at camelCase, at a change of script and at anything that is not a
    letter or a digit."""
    text = _HEBREW_MARKS.sub("", unicodedata.normalize("NFC", name))
    return [w for w in _NON_WORD.split(_SCRIPT_EDGE.sub(" ", _CAMEL.sub(" ", text)).casefold()) if w]


def _wallet_or_key_name(low: str, words: list[str]) -> bool:
    """True when the name says the file holds a wallet's recovery phrase, a private key, recovery codes or (in Hebrew)
    passwords: `_SECRET_PHRASES`, `_SECRET_ALONE` and the Hebrew words above."""
    pairs = list(zip(words, words[1:], strict=False))
    if not _SECRET_PHRASES.isdisjoint(pairs):
        return True
    if any(_HEBREW_SECRET_WORD.fullmatch(w) for w in words):
        return True
    if any(a.fullmatch(x) and b.fullmatch(y) for x, y in pairs for a, b in _HEBREW_SECRET_PHRASES):
        return True
    if low.endswith(_TEXT_DOC_SUFFIXES):
        stem = [w for w in words[:-1] if not w.isdigit() and w not in _ALONE_FILLER]  # the last word is the suffix
        return len(stem) == 1 and stem[0] in _SECRET_ALONE
    return False


# Content that is a credential whatever the file is called. Conservative on purpose: each pattern is a fixed,
# well-known shape (a PEM private key, an AWS access key id, a GitHub token, an `sk-` API key, a JWT, a Netscape
# cookie jar), so ordinary prose, code and numbers do not match. A false skip is cheaper than a leak.
_NETSCAPE_LINE = re.compile(r"^[^\s#][^\t\n]*\t(?:TRUE|FALSE)\t[^\t\n]*\t(?:TRUE|FALSE)\t\d+\t[^\t\n]+\t", re.M)
_SECRET_CONTENT: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])"),
    re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{36,}"),
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{32,}"),
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"^# (?:Netscape )?HTTP Cookie File", re.M),
)


def secret_content(text: str) -> bool:
    """True when *text* holds a credential of a well-known shape (see `_SECRET_CONTENT`) or a wallet recovery phrase
    (`_recovery_phrase`); never returns the match."""
    if any(p.search(text) for p in _SECRET_CONTENT):
        return True
    return len(_NETSCAPE_LINE.findall(text)) >= 3 or _recovery_phrase(text)


# A wallet recovery phrase (BIP39): 12, 15, 18, 21 or 24 words in a row, every one from the standard English list of
# 2048 words, whose last word carries the BIP39 checksum (or whose words make an Electrum seed, which uses the same
# list and marks itself with a version prefix). Numbers and punctuation between the words ("1. abandon 2. ability")
# do not end a run; any other word does. The phrase may sit anywhere inside a longer run of listed words ("seed:
# <12 words> keep this safe": "seed", "keep", "this" and "safe" are listed words too), but a run of more than
# _LONGEST_RUN listed words is a word list, not a phrase. More than one repeated word rules a candidate out: code and
# lists of tags repeat words ("border left color border left style"), a generated phrase rarely does (a 24-word
# phrase has two repeats in about 1 case in 100, a 12-word phrase in about 1 in 2,000). Measured before this was
# added: about 830 runs of 12 or more listed words in roughly 450 MB of Python packages, documentation and notes, and
# none of them matched. The list is `wordlists/bip39-english.txt`, copied unchanged from the `mnemonic` package (the
# BIP39 reference implementation, MIT licence; `wordlists/LICENSE-bip39-english.txt` says where from and its sha256).
_PHRASE_LENGTHS = (12, 15, 18, 21, 24)
_LONGEST_RUN = 2 * _PHRASE_LENGTHS[-1]
_LETTERS = re.compile(r"[^\W\d_]+")
_ELECTRUM_PREFIXES = ("01", "100", "101", "102")  # standard, segwit, two-factor, two-factor segwit


@functools.cache
def _bip39_words() -> dict[str, int]:
    text = resources.files("locus").joinpath("wordlists", "bip39-english.txt").read_text(encoding="ascii")
    words = text.split()
    if len(words) != 2048:  # a damaged package: fail loudly rather than check against a partial list
        raise RuntimeError(f"the BIP39 word list in this package has {len(words)} words, not 2048: reinstall Locus")
    return {w: i for i, w in enumerate(words)}


def _recovery_phrase(text: str) -> bool:
    """True when *text* holds a BIP39 or Electrum recovery phrase (see above)."""
    listed = _bip39_words()
    run: list[str] = []
    for match in _LETTERS.finditer(text.lower()):
        word = match.group()
        if word in listed:
            run.append(word)
            continue
        if _phrase_in_run(run, listed):
            return True
        run = []
    return _phrase_in_run(run, listed)


def _phrase_in_run(run: list[str], listed: dict[str, int]) -> bool:
    if not _PHRASE_LENGTHS[0] <= len(run) <= _LONGEST_RUN:
        return False
    for n in _PHRASE_LENGTHS:
        for start in range(len(run) - n + 1):
            words = tuple(run[start : start + n])
            if len(set(words)) >= n - 1 and (_bip39_checksum(words, listed) or _electrum_seed(words)):
                return True
    return False


def _bip39_checksum(words: tuple[str, ...], listed: dict[str, int]) -> bool:
    """The last n/3 bits of the 11-bit word numbers are the first bits of SHA-256 of the rest (the entropy)."""
    value = 0
    for word in words:
        value = (value << 11) | listed[word]
    checksum_bits = len(words) // 3
    entropy = (value >> checksum_bits).to_bytes((len(words) * 11 - checksum_bits) // 8, "big")
    return value & ((1 << checksum_bits) - 1) == hashlib.sha256(entropy).digest()[0] >> (8 - checksum_bits)


def _electrum_seed(words: tuple[str, ...]) -> bool:
    digest = hmac.new(b"Seed version", " ".join(words).encode("ascii"), hashlib.sha512).hexdigest()
    return digest.startswith(_ELECTRUM_PREFIXES)


class Matcher:
    """A policy compiled against one home directory. Cheap to call once per file."""

    def __init__(self, policy: Policy, home: Path):
        self.policy = policy
        self.home = Path(home)
        h = _parts(self.home)
        self._home_parts = h
        expanded = [_expand(r, self.home) for r in policy.roots]
        # A root given through a symlink is the same place as its target; the walker resolves roots: both (F13).
        resolved = [_parts(os.path.realpath(os.path.join(*e))) for e in expanded if e]
        self._roots = tuple(dict.fromkeys([*expanded, *resolved]))
        # Matched as a tail anywhere in the path, not only under this home: a backup disk, a Time Machine copy or
        # another user's home holds the same credential and browser folders (F6).
        self._secrets = _by_first(tuple(tuple(_fold(x) for x in t) for t in _SECRETS_DIRS))
        self._keychain = _by_first(tuple(tuple(_fold(x) for x in t) for t in _KEYCHAIN_DIRS))
        self._browsers = _by_first(tuple(tuple(_fold(x) for x in t) for t in _BROWSER_DIRS))
        self._library = h + ("library",)
        self._library_allow = tuple(_expand(a, self.home) for a in policy.library_allow)
        self._user_deny = tuple(_expand(d, self.home) for d in policy.deny_paths)
        folders = [(_expand(f.path, self.home), f.profile) for f in policy.folders]
        self._folders = sorted(folders, key=lambda fp: len(fp[0]), reverse=True)  # deepest first
        # Closed folders (CLOSED_FOLDER_NAMES below this home) and the `[[folder]]` entries that open them (any entry
        # that is not `excluded`), each as written and as the file system resolves it: `~/Downloads` may be a link.
        self._closed = tuple(dict.fromkeys(v for n in CLOSED_FOLDER_NAMES for v in _variants(self.home / n)))
        self._openers = tuple(
            dict.fromkeys(
                v for f in policy.folders if f.profile != "excluded" for v in _variants(_raw(f.path, self.home))
            )
        )

    def closed_dirs(self) -> tuple[Path, ...]:
        """The closed folders of this home, as written (not case-folded), for messages and counts."""
        return tuple(self.home / n for n in CLOSED_FOLDER_NAMES)

    def _closed_by(self, parts: tuple[str, ...], is_dir: bool) -> bool:
        """True when *parts* is at or below a closed folder that no `[[folder]]` entry opens. An entry opens its own
        folder and everything below it; a folder on the way to an entry may be walked through (its own files stay
        closed)."""
        for closed in self._closed:
            if _starts(parts, closed):
                return not any(
                    _starts(e, closed) and (_starts(parts, e) or (is_dir and _starts(e, parts))) for e in self._openers
                )
        return False

    def explicit_profile(self, path: Path | str) -> str | None:
        """The profile of the deepest `[[folder]]` entry that covers *path*, or None when no entry does."""
        parts = _parts(path)
        for prefix, profile in self._folders:
            if _starts(parts, prefix):
                return profile
        return None

    def profile_of(self, path: Path | str) -> str:
        return self.explicit_profile(path) or DEFAULT_PROFILE

    def _library_denied(self, parts: tuple[str, ...], is_dir: bool) -> bool:
        if not _starts(parts, self._library):
            return _foreign_library(parts)  # no allow-list applies to a Library that is not this home's
        for exc in self._library_allow:
            if _starts(parts, exc) or (is_dir and _starts(exc, parts)):
                return False
        return True

    def decide(self, path: Path | str, is_dir: bool = False) -> Decision:
        """May *path* (absolute) be indexed? A dir decision prunes the whole subtree."""
        path = Path(path)
        parts = _parts(path)
        profile = self.profile_of(path)

        def no(reason: str) -> Decision:
            return Decision(False, reason, profile)

        if self._roots and not any(_starts(parts, r) for r in self._roots):
            return no("outside_roots")
        if _contains_any(parts, self._secrets):
            return no("secrets_dir")
        if _contains_any(parts, self._keychain):
            return no("keychain")
        if _contains_any(parts, self._browsers):
            return no("browser_profile")
        if self._library_denied(parts, is_dir):
            return no("library")
        below_home = parts[len(self._home_parts) :] if _starts(parts, self._home_parts) else parts
        if any(fnmatchcase(c, _EVIDENCE_GLOB) for c in below_home):
            return no("evidence")
        if _PACKAGE_DIRS.intersection(below_home):
            return no("package_cache")
        if not is_dir:
            if _fold(path.name).endswith(_KEYCHAIN_SUFFIXES):
                return no("keychain")
            if secret_name(path.name):
                return no("secret_file")
        if any(_starts(parts, d) for d in self._user_deny):
            return no("user_deny")
        if profile == "excluded":
            return no("profile_excluded")
        if self._closed_by(parts, is_dir):
            return no("closed_folder")
        return Decision(True, None, profile)


def matcher_for_folder(folder: Path | str, policy: Policy, home: Path) -> Matcher:
    """The matcher for indexing one *folder*: the policy's rules with that folder as the only root, so the deny-list
    and the policy's `excluded` folders and `[deny] paths` apply to it (the rule `--roots` applies to its roots)."""
    root = Path(folder).expanduser().resolve()
    return Matcher(dataclasses.replace(policy, roots=(str(root),)), home)


def decide(path: Path | str, policy: Policy, home: Path, is_dir: bool = False) -> Decision:
    """One-shot form of `Matcher(policy, home).decide(path)`."""
    return Matcher(policy, home).decide(path, is_dir)
