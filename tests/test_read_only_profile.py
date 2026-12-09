"""The `read-only` folder profile. No help text or document says what it does, and no code path reads it: no Locus tool
writes to an indexed file, so every folder is read-only to Locus already. It stays accepted (a policy file that names
it must keep loading: a policy file that cannot be read stops every file tool), it is handled exactly like `trusted`,
`locus index` and `locus doctor` say it has no effect, and the error for an unknown profile no longer offers it.
Offline; a fake home in tmp_path."""

from __future__ import annotations

from pathlib import Path

import pytest

from locus import cli, restrictions
from locus.config import DEFAULT_EXTENSIONS, Settings, get_settings
from locus.policy import Matcher, PolicyError, parse_policy, profile_notes

POLICY = '[[folder]]\npath = "~/Archive"\nprofile = "read-only"\n'


@pytest.fixture
def home(tmp_path: Path) -> Path:
    found = (tmp_path / "home").resolve()
    (found / "Archive").mkdir(parents=True)
    return found


def test_a_policy_file_that_names_read_only_still_loads(home):
    policy = parse_policy(POLICY)
    assert [(f.path, f.profile) for f in policy.folders] == [("~/Archive", "read-only")]


@pytest.mark.parametrize("name", ["a.md", "deep/b.pdf"])
def test_a_read_only_folder_is_handled_exactly_like_a_trusted_one(home, tmp_path, name):
    path = str(home / "Archive" / name)
    read_only = parse_policy(POLICY)
    trusted = parse_policy(POLICY.replace("read-only", "trusted"))
    assert Matcher(read_only, home).decide(path).allowed == Matcher(trusted, home).decide(path).allowed is True
    for policy in (read_only, trusted):
        guard = restrictions.Guard(policy, home, tmp_path / "data")
        assert guard.read_refusal(path) is None and guard.untrusted([path]) == frozenset()


def test_the_notes_name_the_folder_and_say_the_profile_has_no_effect():
    notes = profile_notes(parse_policy(POLICY))
    assert len(notes) == 1 and "~/Archive" in notes[0] and "has no effect" in notes[0] and '"trusted"' in notes[0]
    for other in ("trusted", "untrusted", "excluded"):
        assert profile_notes(parse_policy(POLICY.replace("read-only", other))) == []


def test_the_error_for_an_unknown_profile_offers_only_the_profiles_that_do_something():
    with pytest.raises(PolicyError) as err:
        parse_policy(POLICY.replace("read-only", "readonly"))
    assert "use one of trusted, untrusted, excluded" in str(err.value) and "read-only" not in str(err.value)


def test_doctor_the_diagnostic_and_index_say_it_has_no_effect(tmp_path, monkeypatch, capsys):
    data = tmp_path / "data"
    data.mkdir()
    (data / "policy.toml").write_text(POLICY, encoding="utf-8")
    lines = restrictions.state_lines(data)  # what locus_diagnose_connection reports
    assert any(line.startswith("folder profile: ") and "has no effect" in line for line in lines)

    settings = Settings(
        data_dir=data, collection="ro", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    folder = tmp_path / "notes"
    folder.mkdir()
    capsys.readouterr()
    assert not isinstance(cli._deny_list_for(folder, settings), int)  # still indexes: a warning, not a refusal
    err = capsys.readouterr().err
    assert "locus: warning: [[folder]] ~/Archive" in err and "has no effect" in err

    monkeypatch.setenv("LOCUS_DATA_DIR", str(data))
    monkeypatch.setenv("LOCUS_EMBEDDER", "hash")
    get_settings.cache_clear()
    try:
        with pytest.raises(SystemExit):
            cli.main(["doctor"])
    finally:
        get_settings.cache_clear()
    out = capsys.readouterr().out
    assert "[WARN] folder profile — [[folder]] ~/Archive" in out and "[OK  ] folder rules (policy.toml)" in out
