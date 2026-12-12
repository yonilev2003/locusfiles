r"""A Windows path in policy.toml: the error says how to write it.

In a double-quoted TOML string a backslash starts an escape, so `"C:\Users\me"` is a syntax error ("Invalid hex value")
that tells a person nothing about folders. The message now names the two spellings that work. Seen on a
GitHub Windows runner (2026-12-08): a native path in double quotes made every command refuse to read the folder rules.
The same run's tests showed a second gap: a Windows path with a drive letter was refused even in the right quotes,
because the file accepted only `~/` and `/`. Windows now also accepts a drive path, a share path and `~\\`."""

from __future__ import annotations

import pytest

from locus import policy
from locus.policy import Matcher, PolicyError, parse_policy

WINDOWS_DOUBLE_QUOTED = '[deny]\npaths = ["C:\\Users\\me\\Private"]\n'


def test_a_backslash_path_in_double_quotes_gets_the_hint():
    with pytest.raises(PolicyError) as caught:
        parse_policy(WINDOWS_DOUBLE_QUOTED)
    text = str(caught.value)
    assert "not valid TOML" in text and "single quotes" in text and "forward slashes" in text


def test_the_two_spellings_the_hint_names_both_parse_on_windows(monkeypatch):
    monkeypatch.setattr(policy, "_is_windows", lambda: True)
    for body in ("[deny]\npaths = ['C:\\Users\\me\\Private']\n", '[deny]\npaths = ["C:/Users/me/Private"]\n'):
        assert parse_policy(body).deny_paths


@pytest.mark.parametrize(
    "spelling", ["C:/Users/me", "C:\\Users\\me", "\\\\server\\share\\x", "~\\Notes", "~/Notes", "/Users/me", "~"]
)
def test_windows_accepts_absolute_paths_with_a_drive_or_a_share(monkeypatch, spelling):
    monkeypatch.setattr(policy, "_is_windows", lambda: True)
    policy._check_path_text(spelling, "[deny] paths")


@pytest.mark.parametrize("spelling", ["C:Users", "Users\\me", "..\\x", "notes", "C:"])
def test_a_relative_or_drive_relative_path_is_still_refused_on_windows(monkeypatch, spelling):
    monkeypatch.setattr(policy, "_is_windows", lambda: True)
    with pytest.raises(PolicyError, match="relative paths are ambiguous"):
        policy._check_path_text(spelling, "[deny] paths")


@pytest.mark.parametrize("spelling", ["C:/Users/me", "C:\\Users\\me", "\\\\server\\share"])
def test_elsewhere_a_drive_path_is_still_refused(monkeypatch, spelling):
    monkeypatch.setattr(policy, "_is_windows", lambda: False)
    with pytest.raises(PolicyError, match="must start with ~/ or /"):
        policy._check_path_text(spelling, "[deny] paths")


def test_other_syntax_errors_get_no_windows_hint():
    with pytest.raises(PolicyError) as caught:
        parse_policy("[deny\npaths = []\n")
    assert "single quotes" not in str(caught.value)


def test_every_path_entry_of_the_file_takes_a_drive_path_on_windows_and_none_elsewhere(monkeypatch):
    body = (
        "roots = ['C:\\Users\\me\\Notes']\n"
        '[[folder]]\npath = "C:/Users/me/Notes"\nprofile = "excluded"\n'
        "[library]\nallow = ['D:\\Data']\n"
        "[deny]\npaths = ['\\\\server\\share\\Private']\n"
    )
    monkeypatch.setattr(policy, "_is_windows", lambda: True)
    parsed = parse_policy(body)
    assert parsed.roots == ("C:\\Users\\me\\Notes",)
    assert [f.path for f in parsed.folders] == ["C:/Users/me/Notes"]
    assert parsed.library_allow == ("D:\\Data",)
    assert parsed.deny_paths == ("\\\\server\\share\\Private",)
    monkeypatch.setattr(policy, "_is_windows", lambda: False)
    with pytest.raises(PolicyError, match="must start with ~/ or /"):
        parse_policy(body)


def test_home_then_a_backslash_is_the_home_folder_not_a_literal_tilde(monkeypatch, tmp_path):
    """`~\\Private` is accepted on Windows; it has to expand like `~/Private`, or the rule would match nothing."""
    monkeypatch.setattr(policy, "_is_windows", lambda: True)
    home = (tmp_path / "home").resolve()
    matcher = Matcher(parse_policy("[deny]\npaths = ['~\\Private']\n"), home)
    assert matcher.decide(home / "Private" / "a.md").reason == "user_deny"
    assert matcher.decide(home / "Other" / "a.md").allowed
