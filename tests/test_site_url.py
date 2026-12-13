"""SITE_URL: one constant for the public site address, with a LOCUS_SITE_URL override that must be https (http only to
a loopback host). The links the help articles print derive from it."""

from __future__ import annotations

import pytest

from locus import config, support


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, "https://locusfiles.com"),
        ("", "https://locusfiles.com"),
        ("https://example.org/", "https://example.org"),
        # the two Locus domains are equivalent overrides; .com stays the default
        ("https://locusfiles.com", "https://locusfiles.com"),
        ("https://locusfiles.tech", "https://locusfiles.tech"),
        ("https://locusfiles.tech/", "https://locusfiles.tech"),
        ("http://locusfiles.tech", "https://locusfiles.com"),
        ("http://localhost:3000", "http://localhost:3000"),
        ("http://example.org", "https://locusfiles.com"),
        ("not a url", "https://locusfiles.com"),
        ("https://example.org?x=1", "https://locusfiles.com"),
    ],
)
def test_site_url_override_is_validated(raw, expected):
    assert config._site_url(raw) == expected


def test_default_site_url_and_no_help_article_keeps_a_placeholder():
    assert config.SITE_URL == "https://locusfiles.com"
    assert config.DEFAULT_API_BASE == config.SITE_URL
    assert config.MARKETING_URL == "https://locusfiles.tech"  # links people read; the API base stays on SITE_URL
    for article in support.load_articles():
        assert "{SITE_URL}" not in article.body and "{MARKETING_URL}" not in article.body, article.id
