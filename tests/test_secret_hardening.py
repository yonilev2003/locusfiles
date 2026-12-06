"""Secret detection past the first six shapes: Stripe, Slack, Google, a password in a URL, a labelled password or
secret, and environment-file names. Fixtures are assembled from fragments so this file holds nothing a secret
scanner would flag. Offline, HashEmbedder. What the rules do NOT catch is pinned too: a password in a sentence stays
indexed (SECURITY.md)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from locus import mcp_server as srv  # noqa: E402
from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402
from locus.policy import Matcher, Policy, secret_content, secret_content_kind, secret_name  # noqa: E402

_STRIPE = "sk_" + "live_" + "a1B2c3D4" * 3
_STRIPE_RESTRICTED = "rk_" + "test_" + "Z9y8X7w6" * 3
_SLACK = "xox" + "b-123456789012-123456789012-" + "AbCdEfGhIjKlMnOpQrStUvWx"
_SLACK_APP = "xa" + "pp-1-A0123456789-1234567890123-" + "ab12cd34" * 4
_SLACK_HOOK = "https://hooks." + "slack.com/services/" + "T01234567/B01234567/" + "AbCdEfGhIjKlMnOpQrStUvWx"
_GOOGLE = "AI" + "za" + "SyDaGmWKa4JsXZ-HjGw7ISLn_3namBGewQe"
_GOOGLE_OAUTH = "GOC" + "SPX-" + "AbCdEfGhIjKlMnOpQrStUvWxYz12"
_GITLAB = "glp" + "at-" + "AbCdEfGhIjKlMnOp1234"
_GITHUB_FINE = "github" + "_pat_" + "11ABCDEFG0" + "a1B2c3D4" * 5
_URL = "postgres://admin:" + "hunter2" + "@db.internal/x"
_URL_REDIS = "redis://:" + "Tr0ub4dor" + "@cache.internal:6379"
_PASSWORD = "password: " + "Tr0ub4dor&3"

# class label -> text. One entry per new shape; the first eight are the registry's fixtures (E9).
POSITIVE = {
    "stripe-key": f"STRIPE={_STRIPE}",
    "slack-token": f"bot token {_SLACK}",
    "google-key": f"maps key {_GOOGLE}",
    "url-password": f"connect with {_URL}",
    "labelled-value": f"wifi {_PASSWORD}",
}
EXTRA_POSITIVE = [
    ("stripe-key", _STRIPE_RESTRICTED),
    ("slack-token", _SLACK_APP),
    ("slack-webhook", f"post to {_SLACK_HOOK}"),
    ("google-oauth-secret", f"client_secret = {_GOOGLE_OAUTH}"),
    ("gitlab-token", f"token {_GITLAB}"),
    ("github-token", f"token {_GITHUB_FINE}"),
    ("url-password", f"REDIS_URL={_URL_REDIS}"),
    ("url-password", "mongodb+srv://app:" + "s3cr3t-value" + "@cluster0.example.net/db"),
    ("labelled-value", "DB_PASSWORD=" + "s3cr3tvalue"),
    ("labelled-value", 'DB_PASSWORD="' + 's3cr3tvalue"'),
    ("labelled-value", '{"api_key": "' + 'k9f3a1b7c2"}'),
    ("labelled-value", "**Password:** " + "hunter2xyz"),
    ("labelled-value", "secret = '" + "abc123def'"),
    ("labelled-value", "client_secret: " + "Zx9!qW4e"),
    ("labelled-value", "PASSPHRASE = " + "correct-horse-7"),
    ("labelled-value", "wifi password: " + "hunter22 (kitchen)"),
]


@pytest.mark.parametrize("kind", sorted(POSITIVE))
def test_registry_fixtures_are_detected_with_their_class(kind):
    assert secret_content(POSITIVE[kind])
    assert secret_content_kind(POSITIVE[kind]) == kind


@pytest.mark.parametrize(("kind", "text"), EXTRA_POSITIVE, ids=[f"{k}-{i}" for i, (k, _) in enumerate(EXTRA_POSITIVE)])
def test_more_shapes_are_detected(kind, text):
    assert secret_content_kind(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        # placeholders and references are not secrets
        "password: string",
        "password: required",
        "password: ********",
        "password: <your password>",
        "password: ${DB_PASSWORD}",
        "passwd=$PASSWORD1",
        "DB_PASSWORD=DB_PASSWORD_1",
        "api_key: YOUR_API_KEY_1",
        "api_key: your-api-key-1",
        "secret: changeme",
        "password: sk-or-v1-...",
        "OPENAI_API_KEY=" + "sk-or-v1-" + "x" * 8,
        "postgres://user:password@localhost:5432/db",
        "postgres://<user>:<password>@host/db",
        "postgres://%s:%s@%s/%s",
        "postgres://$USER:$PASS@host/db",
        "https://example.com:8080/path@somewhere",
        "ssh://git@github.com:22/team/repo.git",
        "git@github.com:team/repo.git",
        # code and prose that mention the words
        "password = os.environ['PASSWORD_1']",
        "secret = secrets.token_hex(32)",
        "password = hash_password(raw)",
        "max_tokens: 100000",
        "secret: 2026-12-31",
        "see supabase/migrations/0025_lock_down_api_key_writes.sql:114-118",
        'secret_query = "zebra-unicorn-needle-4711 pricing tiers"',
        "the password is hunter2",  # a sentence: not caught, and documented as not caught
        "Password: reset links expire after 24 hours",
        "api_key: abc",
        "xoxb-your-bot-token",
        "AIza is the prefix of a Google key",
        "sk_live_ is the prefix of a Stripe key, and sk_test_123 is too short",
        "",
    ],
)
def test_ordinary_text_is_not_flagged(text):
    assert not secret_content(text), text


@pytest.mark.parametrize(
    "name",
    [
        "prod.env",
        "production.ENV",
        "app.env.local",
        "prod.env.bak",
        "env.production",
        "env.local",
        "Env.Staging",
        "my logins.txt",
        "bank-Logins.md",
        "passphrase.txt",
        "wallet passphrases.md",
    ],
)
def test_new_secret_names(name):
    assert secret_name(name), name


@pytest.mark.parametrize(
    "name",
    ["env.py", "env.md", "env.js", "environment.md", "environment.yml", "dev.environment.md", "envelope.txt", ".envrc",
     "login.py", "login-page.md", "notes.md", "passage.md", "pass.md"],
)  # fmt: skip
def test_neighbours_of_the_new_names_stay(name):
    assert not secret_name(name), name


def test_adversarial_inputs_do_not_blow_up():
    """No quadratic or exponential backtracking: each pathological text is scanned in well under a second or two."""
    texts = [
        "password" + "a" * 200_000,
        "password" + "a" * 20 + "!" * 200_000,
        "secret_" * 40_000,
        "password: " + "a1" * 100_000,
        "password: " + "x" * 5_000_000,
        "://" + ":" * 100_000 + "@",
        "http://" + "a" * 200_000,
        "a://" + "b:" * 50_000 + "@",
        "scheme://user:" + "p" * 100_000 + "@host",
        "xoxb-" + "1-" * 100_000,
        ("api_key = " + "z" * 150 + "\n") * 5_000,
    ]
    for text in texts:
        started = time.perf_counter()
        secret_content(text)
        assert time.perf_counter() - started < 5, text[:40]


def _setup(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data", collection="hardening", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    root = tmp_path / "Documents"
    root.mkdir()
    return settings, embedder, store, root


def test_eight_fixtures_are_blocked_and_counted(tmp_path):
    """Registry E9: five credentials inside harmless-looking notes and three secret-looking names. None is indexed or
    found, the ordinary note is, and the run counts all eight by reason without printing a value."""
    settings, embedder, store, root = _setup(tmp_path)
    (root / "ordinary.md").write_text("the quartz release notes mention the harbour migration " * 8)
    content = {
        "stripe-note.md": f"mongoose stripe setup {_STRIPE} mongoose",
        "slack-note.md": f"marmot slack setup {_SLACK} marmot",
        "google-note.md": f"narwhal maps setup {_GOOGLE} narwhal",
        "db-note.md": f"ocelot database setup {_URL} ocelot",
        "wifi-note.md": f"pelican wifi setup {_PASSWORD} pelican",
    }
    for name, text in content.items():
        (root / name).write_text(text + "\n" + "filler words about nothing " * 10)
    names = ["prod.env", "env.production", "my logins.txt"]
    for name in names:
        (root / name).write_text("quokka quokka quokka harmless text\n" * 5)
    lines: list[str] = []
    stats = index_folder(
        root, embedder, store, settings, matcher=Matcher(Policy(), tmp_path / "home"), log=lines.append
    )
    assert stats.files_indexed == 1
    assert stats.denied == 8
    assert len(stats.skipped_files.get("secret_content", [])) == 5
    assert len(stats.skipped_files.get("secret_name", [])) == 3
    indexed = {Path(p).name for p in store.list_paths()}
    assert indexed == {"ordinary.md"}
    for needle in ("mongoose", "marmot", "narwhal", "ocelot", "pelican", "quokka"):
        hits = store.query(embedder.embed_query(needle), k=20)
        assert hits and all(Path(h.path).name == "ordinary.md" for h in hits), needle
    everything = "\n".join(lines)
    for value in (_STRIPE, _SLACK, _GOOGLE, _URL, "Tr0ub4dor"):
        assert value not in everything


def test_read_file_refuses_a_note_that_became_a_url_with_a_password(tmp_path, monkeypatch):
    settings, embedder, store, root = _setup(tmp_path)
    f = root / "later.md"
    f.write_text("harmless text about pricing " * 10)
    index_folder(root, embedder, store, settings, log=lambda _m: None)
    f.write_text("harmless text about pricing " * 10 + f"\n{_URL}\n")  # changed after indexing
    monkeypatch.setattr(srv, "_components", lambda: (embedder, store, settings))
    out = asyncio.run(srv.locus_read_file(path=str(f.resolve())))
    assert "secret-content" in out and "hunter2" not in out
