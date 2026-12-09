"""LOCUS_API_KEY is checked on this computer before any request carries it. A paste that failed in a terminal (Ctrl+V in
a Windows PowerShell 5.1 hidden prompt types the control character 0x16) used to reach the relay as `Bearer \\x16` and
came back as a bare HTTP 400. Surrounding whitespace is stripped; a key with a control character, a character outside
printable ASCII, or fewer characters than `locus setup` accepts is refused with a message on stderr that names its
length and never the key. Offline: every network call is a fake that fails the test if reached."""

from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest

from locus import cli, config, configure, support
from locus import mcp_server as srv
from locus.config import API_KEY_MIN_LENGTH, api_key_problem, get_settings

GOOD = "locus_live_TESTkey0123456789abcdefghijklmnop"
PASTE_FAILED = "\x16"  # what a failed Ctrl+V leaves behind
SECRET_PART = "SECRETPART"
BAD_INSIDE = f"locus_live_{SECRET_PART}\x16tail"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """No LOCUS_* from the shell, no .env, hosted features on, and no network: urlopen fails the test."""
    saved = dict(os.environ)
    for key in list(os.environ):
        if key.startswith("LOCUS_"):
            del os.environ[key]
    os.environ["LOCUS_DATA_DIR"] = str(tmp_path / "data")
    os.environ["LOCUS_ENABLE_HOSTED"] = "1"
    monkeypatch.setattr(config, "_SOURCE_CHECKOUT", None)
    monkeypatch.chdir(tmp_path)

    def no_network(req, timeout=15):  # noqa: ARG001
        raise AssertionError(f"no request may carry this key, got {getattr(req, 'full_url', req)}")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    os.environ.clear()
    os.environ.update(saved)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (PASTE_FAILED, "it contains a control character (length 1)"),
        (BAD_INSIDE, f"it contains a control character (length {len(BAD_INSIDE)})"),
        ("locus_live_ключ12345", "it contains a character outside printable ASCII (length 20)"),
        ("lk_test", f"it is too short for a Locus key, which has at least {API_KEY_MIN_LENGTH} characters (length 7)"),
    ],
    ids=["paste-failed", "control-inside", "non-ascii", "too-short"],
)
def test_a_key_that_cannot_be_one_is_named_by_its_length_only(key, expected):
    problem = api_key_problem(key)
    assert problem == f"LOCUS_API_KEY looks wrong: {expected}; the paste may have failed, set it again"
    assert SECRET_PART not in problem


@pytest.mark.parametrize("key", [None, "", GOOD, "x" * API_KEY_MIN_LENGTH, "staging.key-01_+/=~"])
def test_a_plausible_key_or_no_key_passes(key):
    assert api_key_problem(key) is None


def test_the_minimum_is_the_one_locus_setup_saves():
    assert configure._KEY_RE.match("x" * API_KEY_MIN_LENGTH)
    assert not configure._KEY_RE.match("x" * (API_KEY_MIN_LENGTH - 1))


@pytest.mark.parametrize(("raw", "kept"), [(f"  {GOOD}\r\n", GOOD), (" \t\n", None), (f"\t{PASTE_FAILED}", "\x16")])
def test_surrounding_whitespace_is_stripped_when_the_key_is_read(raw, kept):
    os.environ["LOCUS_API_KEY"] = raw
    assert get_settings().managed_api_key == kept


def test_relay_start_refuses_before_any_request(monkeypatch, capsys):
    monkeypatch.setattr(srv, "_run_relay_async", lambda _s: pytest.fail("the relay must not start"))
    settings = SimpleNamespace(managed_api_key=BAD_INSIDE)
    with pytest.raises(SystemExit) as stop:
        srv._run_relay(settings)
    out, err = capsys.readouterr()
    assert stop.value.code == srv.RELAY_EXIT_AUTH == 2
    assert out == "" and "LOCUS_API_KEY looks wrong: it contains a control character" in err
    assert SECRET_PART not in err


def test_the_relay_token_request_is_never_sent(capsys):
    httpx = pytest.importorskip("httpx")
    sent = []
    transport = httpx.MockTransport(lambda request: sent.append(request) or httpx.Response(400))
    settings = SimpleNamespace(managed_api_key=PASTE_FAILED, mcp_relay_token_url="https://relay.invalid/token")
    with pytest.raises(srv.RelayAuthError) as raised:
        asyncio.run(srv._relay_fetch_jwt(settings, transport=transport, retry_delays=()))
    assert "control character (length 1)" in str(raised.value) and sent == []
    assert capsys.readouterr().out == ""


def test_managed_embeddings_refuse_with_exit_2(tmp_path, capsys):
    os.environ.update(LOCUS_EMBEDDER="managed", LOCUS_API_KEY=BAD_INSIDE)
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "a.md").write_text("a note")
    with pytest.raises(SystemExit) as stop:
        cli.main(["index", str(tmp_path / "notes"), "--yes"])
    out, err = capsys.readouterr()
    assert stop.value.code == 2
    assert "error: LOCUS_API_KEY looks wrong: it contains a control character" in err
    assert SECRET_PART not in out + err


def test_the_account_status_call_is_never_made():
    with pytest.raises(ValueError, match="control character"):
        support.fetch_account_status("https://locusfiles.invalid/api/account", PASTE_FAILED)
    os.environ["LOCUS_API_KEY"] = PASTE_FAILED
    text = srv._account_status_text()
    assert text.startswith("# LOCUS_API_KEY looks wrong") and "control character (length 1)" in text
    assert srv._account_access(get_settings()).startswith("not checked (LOCUS_API_KEY looks wrong")


def test_locus_setup_names_the_failed_paste(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(configure, "_interactive", lambda: True)
    monkeypatch.setattr(configure, "_ask_key", lambda _prompt: PASTE_FAILED)
    with pytest.raises(SystemExit) as stop:
        cli.main(["setup", "--managed"])
    out, err = capsys.readouterr()
    assert stop.value.code == configure.EXIT_CONFIG == 2
    assert "nothing was saved: LOCUS_API_KEY looks wrong: it contains a control character (length 1)" in err
    assert "--new-key" in err and out.count("\x16") == 0 and not (tmp_path / ".env").exists()
