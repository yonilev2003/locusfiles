"""H3: the security-relevant read-path lines that no test reached (found from the coverage report of the full suite):
the second folder-rule check after the bytes are read, a file that cannot be opened or read, the second spelling of a
name, a path that leads into a closed folder through a link, and the audit lines that must never break a call. Both
doors (`locus_read_file` and `Engine.read_file`, which the HTTP API and the CLI use) are held to the same answer.
Offline: HashEmbedder, a fake home."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

from locus import mcp_server as srv  # noqa: E402
from locus import restrictions, service  # noqa: E402
from locus.service import ServiceError  # noqa: E402

from ..test_query_time_policy import PLAN, World  # noqa: E402


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch)
    w.index()
    return w


def refused_by_service(world: World, path: str, **kw) -> ServiceError:
    with pytest.raises(ServiceError) as caught:
        world.engine.read_file(path, **kw)
    return caught.value


def test_a_rule_that_closes_the_folder_while_the_file_is_read_refuses_both_doors(world, monkeypatch):
    """The first check passes, the second (after the read) finds the folder closed: nothing is returned."""
    plan = str(world.notes / "plan.md")
    real = restrictions.Guard.read_refusal
    calls: list[str] = []

    def closes_after_the_read(self, path):
        calls.append(path)
        return None if len(calls) % 2 == 1 else "the folder was closed meanwhile"

    monkeypatch.setattr(restrictions.Guard, "read_refusal", closes_after_the_read)
    text = world.read(plan)
    assert text.startswith("Error:") and "changed while it was being read" in text and PLAN not in text
    calls.clear()
    err = refused_by_service(world, plan)
    assert err.code == "confinement_refused" and "changed while it was being read" in err.message
    assert PLAN not in err.message
    monkeypatch.setattr(restrictions.Guard, "read_refusal", real)
    assert PLAN in world.read(plan)  # the same file reads again when the rule is gone


@pytest.mark.parametrize(
    ("error", "mcp_words", "code"),
    [
        (PermissionError(13, "denied"), "no access to it on disk now", "file_unreadable"),
        (FileNotFoundError(2, "gone"), "can no longer be read on disk", "file_unreadable"),
    ],
)
def test_a_file_that_cannot_be_opened_gets_a_refusal_in_both_doors(world, monkeypatch, error, mcp_words, code):
    plan = str(world.notes / "plan.md")

    def fails(*_a, **_k):
        raise error

    monkeypatch.setattr(srv, "parse_file", fails)
    monkeypatch.setattr(service, "parse_file", fails)
    text = world.read(plan)
    assert text.startswith("Error:") and mcp_words in text and "Traceback" not in text and PLAN not in text
    err = refused_by_service(world, plan)
    assert err.code == code and PLAN not in err.message


def test_the_other_unicode_spelling_of_an_indexed_name_reads_the_indexed_file_in_both_doors(world):
    composed = unicodedata.normalize("NFC", "café-notes.md")
    note = world.notes / composed
    note.write_text("notes about the café menu and zebras", encoding="utf-8")
    world.index()
    decomposed = str(world.notes / unicodedata.normalize("NFD", composed))
    assert decomposed != str(note) and str(note) in world.store.list_paths()
    assert "café menu" in world.read(decomposed)
    got = world.engine.read_file(decomposed)
    assert got.path == str(note) and "café menu" in got.text  # the answer names the indexed spelling


def test_a_long_file_says_where_to_continue_in_both_doors(world):
    long_note = world.notes / "long.md"
    long_note.write_text("zebra stripes camouflage savanna herd " * 80, encoding="utf-8")
    world.index()
    text = world.read(str(long_note), max_chars=300)
    assert "more chars; call again with start_char=" in text
    got = world.engine.read_file(str(long_note), max_chars=300)
    assert got.more is True and got.next_start_char == 300 and len(got.text) == 300
    rest = world.engine.read_file(str(long_note), start_char=got.next_start_char, max_chars=40000)
    assert rest.more is False and rest.next_start_char is None


def test_a_path_that_leads_into_a_closed_folder_through_a_linked_folder_is_refused(world):
    """`work` becomes a link to `private`, which the rules close: the path looks open, where it leads is not."""
    world.policy(f'[deny]\npaths = ["{world.notes / "private"}"]\n')
    work = world.notes / "work"
    for child in work.iterdir():
        child.unlink()
    work.rmdir()
    work.symlink_to(world.notes / "private", target_is_directory=True)
    guard = restrictions.open_gate(restrictions.data_dir_of(world.settings))
    why = guard.read_refusal(str(work / "diary.md"))
    assert why is not None and "now leads into" in why and "diary" not in why.replace("diary.md", "")


def test_a_failing_audit_never_breaks_a_command_line_call(world, monkeypatch):
    def broken(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(restrictions.audit, "log_call", broken)
    data_dir = restrictions.data_dir_of(world.settings)
    got = world.engine.read_file(str(world.notes / "plan.md"))
    assert restrictions.audit_service(data_dir, "read", got) is None
    assert restrictions.audit_refused(data_dir, "read", "folder_rules") is None
    assert PLAN in got.text


def test_the_guard_signature_of_an_unreadable_policy_file_is_a_marker_not_a_crash(tmp_path, monkeypatch):
    policy = tmp_path / "policy.toml"
    policy.write_text("[deny]\npaths = []\n", encoding="utf-8")
    real_stat = Path.stat

    def refuse(self, *a, **k):
        if self == policy:
            raise PermissionError(13, "denied")
        return real_stat(self, *a, **k)

    monkeypatch.setattr(Path, "stat", refuse)
    assert restrictions._signature(policy) == (-1, -1)
