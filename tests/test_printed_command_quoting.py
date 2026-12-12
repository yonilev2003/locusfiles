r"""Commands Locus prints for the user to paste are quoted for the shell the user has.

POSIX shells read single quotes (`shlex.quote`). cmd.exe does not strip them, so on Windows a path printed as
'C:\Users\me\My Notes' reaches the program with the quotes in it. Both cmd.exe and PowerShell read double quotes.
The tests pick the Windows branch by replacing the platform check, so they run on any system; none has been run on
Windows."""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from locus import cli, clients, config, configure
from locus.config import get_settings


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    """No .env from the working folder or a source checkout (get_settings writes what it finds into os.environ, which
    monkeypatch does not undo), and none of the settings that would add another -e flag to a printed line."""
    saved = dict(os.environ)
    monkeypatch.setattr(config, "_SOURCE_CHECKOUT", None)
    monkeypatch.chdir(tmp_path)
    for name in ("LOCUS_COLLECTION", "LOCUS_LOCAL_MODEL"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    os.environ.clear()
    os.environ.update(saved)


def _platform(monkeypatch, name: str) -> None:
    monkeypatch.setattr(clients, "current_os", lambda: name)


@pytest.mark.parametrize("name", [clients.MACOS, clients.LINUX])
def test_posix_quoting_is_what_it_was(monkeypatch, name):
    _platform(monkeypatch, name)
    assert clients.shell_quote("/home/me/notes") == "/home/me/notes"
    assert clients.shell_quote("/home/me/my notes") == "'/home/me/my notes'"
    assert clients.shell_quote("") == "''"
    assert cli._command("locus", "index", "/my notes", flags={"--prune": True, "--yes": False}) == (
        "locus index '/my notes' --prune"
    )


@pytest.mark.parametrize(
    ("word", "printed"),
    [
        ("locus", "locus"),
        (r"C:\Users\me\Notes", r"C:\Users\me\Notes"),
        ("C:/Users/me/Notes", "C:/Users/me/Notes"),
        (r"~\Notes", r"~\Notes"),
        (r"\\server\share\Notes", r"\\server\share\Notes"),
        (r"C:\Users\me\My Notes", r'"C:\Users\me\My Notes"'),
        (r"C:\Users\me\R&D", r'"C:\Users\me\R&D"'),
        (r"C:\Users\me\Notes (old)", r'"C:\Users\me\Notes (old)"'),
        ("a,b", '"a,b"'),
        ("LOCUS_COLLECTION=locus-managed", "LOCUS_COLLECTION=locus-managed"),  # the form an existing test looks for
        (r"LOCUS_DATA_DIR=C:\Users\me\data", r"LOCUS_DATA_DIR=C:\Users\me\data"),
        ("LOCUS_API_KEY=<your key>", '"LOCUS_API_KEY=<your key>"'),
        ("", '""'),
    ],
)
def test_on_windows_a_plain_word_is_bare_and_any_other_is_in_double_quotes(monkeypatch, word, printed):
    _platform(monkeypatch, clients.WINDOWS)
    assert clients.shell_quote(word) == printed
    assert "'" not in printed


def test_the_rerun_and_resume_commands_use_the_windows_form(monkeypatch):
    _platform(monkeypatch, clients.WINDOWS)
    flags = {"--prune": True, "--yes": True}
    assert cli._command("locus", "index", r"C:\Users\me\Notes", flags=flags) == (
        r"locus index C:\Users\me\Notes --prune --yes"
    )
    assert cli._command("locus", "watch", r"C:\Users\me\My Notes", flags={"--yes": True}) == (
        r'locus watch "C:\Users\me\My Notes" --yes'
    )


def _closed_downloads(tmp_path, monkeypatch) -> Path:
    home = (tmp_path / "my home").resolve()  # a space, so the path has to be quoted
    (home / "Downloads").mkdir(parents=True)
    (home / "Downloads" / "a.md").write_text("a note", encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("LOCUS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LOCUS_EMBEDDER", "hash")
    monkeypatch.setenv("LOCUS_COLLECTION", "quoting")
    get_settings.cache_clear()
    return home


@pytest.mark.parametrize(("name", "quote"), [(clients.LINUX, "'"), (clients.WINDOWS, '"')])
def test_the_closed_folder_message_for_a_roots_run_quotes_for_the_platform(tmp_path, monkeypatch, capsys, name, quote):
    _platform(monkeypatch, name)
    home = _closed_downloads(tmp_path, monkeypatch)
    try:
        capsys.readouterr()
        with pytest.raises(SystemExit) as stop:
            cli.main(["index", "--roots", str(home / "Downloads")])  # no --yes and no terminal: asked about, not opened
        err = capsys.readouterr().err
    finally:
        get_settings.cache_clear()
    assert stop.value.code == cli.EXIT_NEEDS_YES
    wanted = f"locus index --roots {quote}{home / 'Downloads'}{quote} --yes"
    assert wanted in err
    if name == clients.WINDOWS:
        assert "'" not in wanted


def test_the_claude_code_line_printed_after_setup_quotes_for_the_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(configure, "_locus_command", lambda: r"C:\Program Files\Locus\locus.exe")
    printed = {}
    for name in (clients.LINUX, clients.WINDOWS):
        _platform(monkeypatch, name)
        out = io.StringIO()
        configure._next_steps(get_settings(), "managed", tmp_path / ".env", None, out)
        printed[name] = next(line for line in out.getvalue().splitlines() if "claude mcp add locus" in line)
    posix, windows = printed[clients.LINUX], printed[clients.WINDOWS]
    assert "-e LOCUS_EMBEDDER=managed" in posix and "-e 'LOCUS_API_KEY=<your key>'" in posix
    assert posix.endswith("-- 'C:\\Program Files\\Locus\\locus.exe' serve")
    assert "-e LOCUS_EMBEDDER=managed" in windows and '-e "LOCUS_API_KEY=<your key>"' in windows
    assert windows.endswith('-- "C:\\Program Files\\Locus\\locus.exe" serve')
    assert "'" not in windows
