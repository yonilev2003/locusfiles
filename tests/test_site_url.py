"""SITE_URL: one constant for the public site address, with a LOCUS_SITE_URL override that must be https (http only to
a loopback host). The links the help articles print derive from it."""

from __future__ import annotations

import pytest

from locus import config, support


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, "https://locusfiles.tech"),
        ("", "https://locusfiles.tech"),
        ("https://example.org/", "https://example.org"),
        # the two Locus domains are equivalent overrides; .tech is the default from 0.2.3, .com stays accepted
        ("https://locusfiles.com", "https://locusfiles.com"),
        ("https://locusfiles.tech", "https://locusfiles.tech"),
        ("https://locusfiles.tech/", "https://locusfiles.tech"),
        ("https://locusfiles.com/", "https://locusfiles.com"),
        ("http://locusfiles.tech", "https://locusfiles.tech"),
        ("http://locusfiles.com", "https://locusfiles.tech"),
        ("http://localhost:3000", "http://localhost:3000"),
        ("http://example.org", "https://locusfiles.tech"),
        ("not a url", "https://locusfiles.tech"),
        ("https://example.org?x=1", "https://locusfiles.tech"),
    ],
)
def test_site_url_override_is_validated(raw, expected):
    assert config._site_url(raw) == expected


def test_default_site_url_and_no_help_article_keeps_a_placeholder():
    assert config.SITE_URL == "https://locusfiles.tech"
    assert config.DEFAULT_API_BASE == config.SITE_URL
    assert config.MARKETING_URL == "https://locusfiles.tech"  # links people read; same host as the default API base
    for article in support.load_articles():
        assert "{SITE_URL}" not in article.body and "{MARKETING_URL}" not in article.body, article.id
