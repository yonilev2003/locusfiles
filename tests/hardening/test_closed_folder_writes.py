"""H3: the closed-folder code paths around the policy file that no test reached: a write that fails halfway must leave
the policy as it was, an answer of Ctrl-C at the question must open nothing, a folder that is already open is not
written twice, and the start-up check must never stop a command. Offline; a fake home in tmp_path."""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from locus import closed_folders
from locus.config import DEFAULT_EXTENSIONS, Settings
from locus.policy import load_policy, parse_policy


def settings_in(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data", collection="closed", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip


@pytest.fixture
def home(tmp_path) -> Path:
    h = tmp_path / "home"
    (h / "Downloads").mkdir(parents=True)
    (h / "Downloads" / "a.md").write_text("a note", encoding="utf-8")
    return h


def test_a_write_that_fails_halfway_leaves_the_policy_as_it_was_and_no_temporary_file(tmp_path, monkeypatch):
    policy = tmp_path / "policy.toml"
    policy.write_text('[deny]\npaths = ["/x"]\n', encoding="utf-8")
    before = policy.read_bytes()

    def fail(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        closed_folders.write_policy_text(policy, '[deny]\npaths = ["/y"]\n')
    assert policy.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))
    assert (tmp_path / "policy.toml.bak").read_bytes() == before  # the copy taken before the attempt


def test_a_text_that_does_not_parse_is_never_written(tmp_path):
    policy = tmp_path / "policy.toml"
    with pytest.raises(Exception):  # noqa: B017 - the parser's own error type
        closed_folders.write_policy_text(policy, "this is [not toml")
    assert not policy.exists()


def test_opening_a_folder_twice_writes_it_once_and_keeps_a_file_without_a_final_newline_valid(tmp_path, home):
    policy = tmp_path / "policy.toml"
    policy.write_text("# my own rule file", encoding="utf-8")  # no newline at the end
    folder = home / "Downloads"
    assert closed_folders.append_opt_in(policy, folder, "test", home) is True
    once = policy.read_bytes()
    assert once.startswith(b"# my own rule file\n\n") and parse_policy(once.decode("utf-8")) is not None
    assert closed_folders.append_opt_in(policy, folder, "test", home) is False
    assert policy.read_bytes() == once  # nothing written the second time


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True

    def readline(self, *_a) -> str:
        raise KeyboardInterrupt


def test_ctrl_c_at_the_question_opens_nothing(tmp_path, home):
    policy_file = tmp_path / "policy.toml"
    out = io.StringIO()
    answer = closed_folders.gate(
        home / "Downloads", settings_in(tmp_path), parse_policy(""), policy_file, home,
        assume_yes=False, command="locus index ~/Downloads", stdin=Terminal(), out=out,
    )  # fmt: skip
    assert answer == closed_folders.DECLINED and "Nothing was opened or indexed." in out.getvalue()
    assert not policy_file.exists()


def test_no_terminal_and_no_yes_opens_nothing(tmp_path, home):
    policy_file = tmp_path / "policy.toml"
    out = io.StringIO()
    answer = closed_folders.gate(
        home / "Downloads", settings_in(tmp_path), parse_policy(""), policy_file, home,
        assume_yes=False, command="locus index ~/Downloads", stdin=io.StringIO(""), out=out,
    )  # fmt: skip
    assert answer == closed_folders.NEEDS_YES and not policy_file.exists()


def test_the_start_up_check_never_stops_a_command_and_changes_nothing(tmp_path, home, monkeypatch):
    settings = settings_in(tmp_path)
    settings.data_dir.mkdir()
    policy = settings.data_dir / "policy.toml"
    policy.write_text("# nothing here\n", encoding="utf-8")

    def surprise(*_a, **_k):
        raise ValueError("an unexpected failure")

    monkeypatch.setattr(closed_folders, "load_policy", surprise)
    err = io.StringIO()
    assert closed_folders.migrate(settings, home, err) == "unchecked"
    assert "nothing was changed" in err.getvalue() and "ValueError" in err.getvalue()
    assert policy.read_text(encoding="utf-8") == "# nothing here\n"
    monkeypatch.setattr(closed_folders, "load_policy", load_policy)
