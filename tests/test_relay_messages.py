"""What a user is told when the relay refuses this computer's channel: their own next steps, never the operator's
configuration (the Supabase JWT secret, row-level-security policies, dashboard settings). The relay is off in 0.2.0
unless LOCUS_ENABLE_HOSTED=1; this message is the only place its failure was worded for an operator."""

from __future__ import annotations

import re

import pytest

from locus import mcp_server

OPERATOR_WORDS = re.compile(
    r"SUPABASE|JWT|\bRLS\b|row[- ]level|Realtime Authorization|Allow public access|dashboard", re.IGNORECASE
)


def test_the_refusal_text_names_what_the_user_can_check_and_nothing_of_the_operators_setup():
    text = mcp_server._channel_refused_text(Exception("channel closed"))
    assert text.startswith("locus_mcp: the relay refused this computer's channel: ")
    assert "LOCUS_API_KEY" in text and "active" in text and "Restarting won't fix this" in text
    assert not OPERATOR_WORDS.search(text), OPERATOR_WORDS.search(text).group(0)


def test_the_detail_from_the_relay_is_shown_but_cut_to_a_short_printable_line():
    text = mcp_server._channel_refused_text("x" * 2000 + "\x1b[31m")
    assert "x" * 300 in text and "x" * 301 not in text and "\x1b" not in text


def test_no_user_facing_text_in_the_engine_still_mentions_the_operators_secret_or_policies():
    from pathlib import Path

    src = Path(mcp_server.__file__).parent
    for path in src.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "SUPABASE_JWT_SECRET" not in text, path.name
        assert "Realtime Authorization" not in text and "Allow public access" not in text, path.name


@pytest.mark.parametrize(
    ("status", "headers", "body", "expected"),
    [
        (400, {"x-vercel-error": "MALFORMED_REQUEST_HEADER"}, b"Bad Request", "HTTP 400 (MALFORMED_REQUEST_HEADER)"),
        (403, {}, b'{"error": "this device is not allowed"}', "HTTP 403 (this device is not allowed)"),
        (
            400,
            {"x-vercel-error": "INVALID_REQUEST_METHOD\x1b[31m"},
            b'{"error": "bad header"}',
            "HTTP 400 (INVALID_REQUEST_METHOD[31m; bad header)",
        ),
        (404, {}, b"<html>not found</html>", "HTTP 404"),
    ],
    ids=["vercel-code", "route-error", "both", "neither"],
)
def test_a_4xx_from_the_relay_token_endpoint_says_what_the_answer_said(capsys, status, headers, body, expected):
    """A 4xx other than 401/402/426 used to give only "HTTP 400", so a request the hosting platform refused before it
    reached the route could not be told apart from one the route refused. Not retried; nothing on stdout."""
    import asyncio
    from types import SimpleNamespace

    httpx = pytest.importorskip("httpx")
    calls = []

    def answer(request):
        calls.append(request)
        return httpx.Response(status, headers=headers, content=body)

    settings = SimpleNamespace(
        managed_api_key="lk_test_key", mcp_relay_token_url="https://relay.invalid/api/relay/token"
    )
    with pytest.raises(mcp_server.RelayTokenError) as raised:
        asyncio.run(mcp_server._relay_fetch_jwt(settings, transport=httpx.MockTransport(answer), retry_delays=(1,)))
    assert str(raised.value) == f"the relay token endpoint returned {expected}"
    assert len(calls) == 1 and "\x1b" not in str(raised.value)
    assert capsys.readouterr().out == ""
