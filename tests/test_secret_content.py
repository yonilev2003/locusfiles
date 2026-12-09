"""Content-based secret detection (reason `secret-content`): a credential of a well-known shape is never indexed and
never returned by locus_read_file, whatever the file is called. Fixtures are assembled from fragments so this file
itself holds no credential. Offline, HashEmbedder."""

from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("chromadb")

from locus import mcp_server as srv  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import IndexStats, index_file, index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402
from locus.policy import secret_content  # noqa: E402

_PEM = "-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEow\n-----END " + "RSA PRIVATE KEY-----"
_AWS = "AKI" + "A" + "ABCDEFGHIJKLMNOP"
_GH = "gh" + "p_" + "a" * 36
_SK = "sk" + "-" + "A1b2" * 10
_JWT = "ey" + "J" + "a" * 12 + ".ey" + "J" + "b" * 12 + "." + "c" * 12
_COOKIES = "".join(f".example.com\tTRUE\t/\tFALSE\t1893456000\tname{i}\tvalue{i}\n" for i in range(3))

POSITIVE = {
    "pem": _PEM,
    "aws": f"key id: {_AWS}",
    "github": f"token {_GH}",
    "sk": f"OPENAI={_SK}",
    "jwt": f"Authorization: Bearer {_JWT}",
    "netscape-header": "# Netscape HTTP Cookie File\n",
    "netscape-lines": _COOKIES,
}


@pytest.mark.parametrize("name", sorted(POSITIVE))
def test_known_shapes_are_detected(name):
    assert secret_content(POSITIVE[name])


@pytest.mark.parametrize(
    "text",
    [
        "Meeting notes: we decided on the pricing tiers. The sky is blue and sk-learn is a library.",
        "def f(x):\n    return x + 1  # AKIA is not followed by sixteen capitals here",
        "ghp_short and eyJ.eyJ.x are not tokens",
        "Two cookie lines\n.a.com\tTRUE\t/\tFALSE\t1\tn\tv\n.a.com\tTRUE\t/\tFALSE\t1\tm\tw\n",
        "I wrote about a private key in prose, and -----BEGIN-----alone is nothing.",
        "",
    ],
)
def test_ordinary_text_is_not_flagged(text):
    assert not secret_content(text)


def _setup(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", collection="secretcontent", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = tmp_path / "corpus"
    root.mkdir()
    return settings, embedder, store, root


def test_indexer_skips_a_harmless_name_with_a_credential_inside(tmp_path):
    settings, embedder, store, root = _setup(tmp_path)
    (root / "notes.md").write_text("ordinary note about the zebra release " * 5)
    (root / "innocent.md").write_text("my notes\n" + _PEM + "\n" + "more text " * 20)
    lines: list[str] = []
    stats = IndexStats()
    index_file(root / "innocent.md", root, embedder, store, settings, stats, log=lines.append)
    assert stats.denied == 1 and stats.files_indexed == 0
    assert any("secret-content" in line for line in lines)
    assert not any(_PEM[:20] in line for line in lines)
    index_folder(root, embedder, store, settings, log=lambda _m: None)
    assert [p for p in store.list_paths() if p.endswith("innocent.md")] == []
    assert any(p.endswith("notes.md") for p in store.list_paths())


def test_read_file_refuses_a_file_that_became_a_credential(tmp_path, monkeypatch):
    settings, embedder, store, root = _setup(tmp_path)
    f = root / "later.md"
    f.write_text("harmless text about pricing " * 10)
    index_folder(root, embedder, store, settings, log=lambda _m: None)
    f.write_text("harmless text about pricing " * 10 + f"\n{_AWS}\n")  # changed after indexing
    monkeypatch.setattr(srv, "_components", lambda: (embedder, store, settings))
    out = asyncio.run(srv.locus_read_file(path=str(f.resolve())))
    assert "secret-content" in out and _AWS not in out


# --- wallet recovery phrases (BIP39, Electrum) ------------------------------------------------------------------------
# Built at run time from fixed entropy, so this file holds no phrase.

import hashlib  # noqa: E402
import hmac  # noqa: E402
import random  # noqa: E402
from pathlib import Path, PurePath  # noqa: E402

from locus import policy  # noqa: E402

_WORDS = sorted(policy._bip39_words(), key=policy._bip39_words().get)


def _bip39(entropy: bytes) -> list[str]:
    """The BIP39 phrase of *entropy* (16 to 32 bytes): entropy bits, then the first len/32 bits of its SHA-256."""
    checksum_bits = len(entropy) * 8 // 32
    value = (int.from_bytes(entropy, "big") << checksum_bits) | (
        hashlib.sha256(entropy).digest()[0] >> (8 - checksum_bits)
    )
    n = (len(entropy) * 8 + checksum_bits) // 11
    return [_WORDS[(value >> (11 * (n - 1 - i))) & 2047] for i in range(n)]


def _distinct_phrase(size: int, label: str) -> list[str]:
    for k in range(100):
        words = _bip39(hashlib.sha256(f"{label}-{k}".encode()).digest()[:size])
        if len(set(words)) == len(words):
            return words
    raise AssertionError("no phrase without a repeat in 100 tries")


def _wrong_last_word(words: list[str]) -> list[str]:
    listed = policy._bip39_words()
    for last in _WORDS:
        changed = (*words[:-1], last)
        if last not in words and not policy._bip39_checksum(changed, listed) and not policy._electrum_seed(changed):
            return list(changed)
    raise AssertionError("every last word passes")


def _electrum() -> list[str]:
    rng = random.Random(7)
    while True:
        words = rng.sample(_WORDS, 12)
        version = hmac.new(b"Seed version", " ".join(words).encode(), hashlib.sha512).hexdigest()
        if version.startswith("01") and not policy._bip39_checksum(tuple(words), policy._bip39_words()):
            return words


def test_the_word_list_is_the_bip39_english_list_with_its_licence():
    folder = Path(policy.__file__).parent / "wordlists"
    data = (folder / "bip39-english.txt").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    licence = (folder / "LICENSE-bip39-english.txt").read_text(encoding="utf-8")
    assert len(data.split()) == 2048 and digest in licence and "The MIT License (MIT)" in licence
    assert "bip39-english.txt" in (Path(policy.__file__).parent / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")


def test_the_phrase_builder_matches_a_published_bip39_test_vector():
    vector = _bip39(bytes.fromhex("9e885d952ad362caeb4efe34a8e91bd2"))
    assert vector[0] == "ozone" and vector[-1] == "picnic" and len(vector) == 12


@pytest.mark.parametrize("size", [16, 20, 24, 28, 32])  # 12, 15, 18, 21 and 24 words
@pytest.mark.parametrize(
    "layout",
    [
        lambda w: " ".join(w),
        lambda w: "\n".join(f"{i}. {x}" for i, x in enumerate(w, 1)),  # a numbered list, as a wallet shows it
        lambda w: "My wallet seed: " + ", ".join(w) + "\nKeep this safe.",  # "wallet" is a listed word too
        lambda w: "notes before\n" + " ".join(x.upper() for x in w) + "\nnotes after",
    ],
)
def test_a_recovery_phrase_is_detected_in_any_usual_layout(size, layout):
    assert secret_content(layout(_distinct_phrase(size, f"layout-{size}")))


def test_an_electrum_seed_is_detected():
    assert secret_content("electrum backup\n" + " ".join(_electrum()))


@pytest.mark.parametrize(
    "text",
    [
        " ".join(_distinct_phrase(16, "short")[:11]),  # 11 words: no phrase has that length
        " ".join(_wrong_last_word(_distinct_phrase(16, "check"))),  # 12 listed words, the checksum does not hold
        # listed words, a valid checksum, but code-like repeats (from a CSS keyword list)
        "border left border left color border left style border left width border",
        "Shopping: apple banana lemon orange butter cheese sugar salt pepper garlic onion tomato",  # 12 listed words
        "The quick brown fox jumps over the lazy dog, and we decided on the pricing tiers today.",
    ],
)
def test_lists_of_listed_words_that_are_not_a_phrase_are_not_flagged(text):
    assert not secret_content(text)


def test_the_indexer_skips_a_note_that_holds_a_recovery_phrase(tmp_path):
    settings, embedder, store, root = _setup(tmp_path)
    (root / "groceries.md").write_text("weekly list: bread, milk\n" + "ordinary note " * 10)
    (root / "notes.md").write_text("misc\n" + " ".join(_distinct_phrase(32, "indexer")) + "\nmore text " * 5)
    stats = index_folder(root, embedder, store, settings, log=lambda _m: None)
    assert [PurePath(p).name for p in store.list_paths()] == ["groceries.md"]  # not "/": Windows uses "\"
    assert stats.skipped_files.get("secret_content") == [str((root / "notes.md").resolve())]
