"""Skill over MCP (prototype): `skill://locus/search`, the usage guide as an MCP resource, behind LOCUS_SKILL.

Off by default, so a released client sees exactly the server it saw before; on, `resources/list` shows the skill,
`resources/read` returns the text of src/locus/skills/search/SKILL.md, the prompt `locus_search_skill` returns the same
text and the instructions end with a pointer. The four file/help tools are untouched. Nothing here starts a real client:
an in-process MCP client talks to the server object (docs/skill-over-mcp.md says what that does not prove).
"""

from __future__ import annotations

import asyncio
import re

import pytest
from mcp import Client

from locus import mcp_server as srv
from locus import skills
from locus.config import get_settings

URI = "skill://locus/search"
DEFAULT_TOOLS = {"locus_search", "locus_list_sources", "locus_read_file", "locus_diagnose_connection", "locus_help"}


def _switch(monkeypatch, on: bool | None) -> None:
    if on is None:
        monkeypatch.delenv(skills.SKILL_ENV, raising=False)
    else:
        monkeypatch.setenv(skills.SKILL_ENV, "1" if on else "0")
    srv.apply_tool_set(get_settings())


@pytest.fixture(autouse=True)
def _back_to_the_default(monkeypatch):
    monkeypatch.delenv("LOCUS_ANNOUNCE", raising=False)
    monkeypatch.delenv(skills.SKILL_ENV, raising=False)
    srv.apply_tool_set(get_settings())
    yield
    monkeypatch.delenv(skills.SKILL_ENV, raising=False)
    srv.apply_tool_set(get_settings())


def _client_view():
    async def go():
        async with Client(srv.mcp) as client:
            resources = await client.list_resources()
            prompts = await client.list_prompts()
            return client.instructions, resources.resources, prompts.prompts

    return asyncio.run(go())


def _read(uri: str):
    async def go():
        async with Client(srv.mcp) as client:
            return await client.read_resource(uri)

    return asyncio.run(go())


def test_off_by_default_nothing_is_listed_and_the_instructions_have_no_pointer():
    instructions, resources, prompts = _client_view()
    assert resources == [] and prompts == []
    assert skills.SKILL_URI not in instructions and "skill://" not in instructions
    assert instructions == srv._finish_instructions(srv._instructions_text(account_tool=False))


def test_the_switch_reads_the_environment_then_the_marker_file(tmp_path):
    assert skills.skill_enabled({}, None) is False
    assert skills.skill_enabled({"LOCUS_SKILL": "1"}, None) is True
    assert skills.skill_enabled({"LOCUS_SKILL": "On"}, None) is True
    assert skills.skill_enabled({"LOCUS_SKILL": "0"}, tmp_path) is False
    assert skills.skill_enabled({"LOCUS_SKILL": "no"}, None) is False
    assert skills.skill_enabled({}, tmp_path) is False
    (tmp_path / "skill").write_text("", encoding="utf-8")
    assert skills.skill_enabled({}, tmp_path) is True
    assert skills.skill_enabled({"LOCUS_SKILL": "0"}, tmp_path) is False  # an explicit 0 beats the file


def test_on_the_resource_is_listed_and_read_returns_the_skill_file(monkeypatch):
    _switch(monkeypatch, True)
    _instructions, resources, _prompts = _client_view()
    assert [str(r.uri) for r in resources] == [URI]
    listed = resources[0]
    assert listed.name == "locus-search" and listed.mime_type == "text/markdown"
    assert listed.description == skills.skill_description()
    result = _read(URI)
    assert len(result.contents) == 1
    content = result.contents[0]
    assert str(content.uri) == URI and content.mime_type == "text/markdown"
    assert content.text == skills.skill_text()
    assert content.text.startswith("---\nname: locus-search\ndescription: ")


def test_on_the_prompt_returns_the_same_text(monkeypatch):
    _switch(monkeypatch, True)
    _instructions, _resources, prompts = _client_view()
    assert [p.name for p in prompts] == [skills.SKILL_PROMPT]

    async def go():
        async with Client(srv.mcp) as client:
            return await client.get_prompt(skills.SKILL_PROMPT)

    got = asyncio.run(go())
    assert [m.role for m in got.messages] == ["user"]
    assert got.messages[0].content.text == skills.skill_text()


def test_on_the_instructions_get_one_pointer_paragraph_and_keep_their_budgets(monkeypatch):
    plain = srv._instructions_text(account_tool=False)
    _switch(monkeypatch, True)
    instructions, _resources, _prompts = _client_view()
    assert instructions == plain + "\n\n" + srv.SKILL_POINTER
    assert URI in instructions and skills.SKILL_PROMPT in instructions
    assert instructions[:512] == plain[:512]  # the lead the clients read first is untouched
    assert len(instructions) < 4096  # Claude Code keeps 4,096 characters of a server's instructions


def test_the_pointer_goes_before_the_announce_paragraph(monkeypatch):
    monkeypatch.setenv("LOCUS_ANNOUNCE", "1")
    _switch(monkeypatch, True)
    text = srv.mcp.instructions or ""
    assert text.index(srv.SKILL_POINTER) < text.index(srv.ANNOUNCE_INSTRUCTIONS)


def test_switching_off_again_removes_the_resource_the_prompt_and_the_pointer(monkeypatch):
    _switch(monkeypatch, True)
    _switch(monkeypatch, False)
    instructions, resources, prompts = _client_view()
    assert resources == [] and prompts == [] and "skill://" not in instructions
    assert srv.apply_skill({"LOCUS_SKILL": "1"}) is True  # and on again, once, without a duplicate
    assert srv.apply_skill({"LOCUS_SKILL": "1"}) is True
    assert [str(r.uri) for r in _client_view()[1]] == [URI]


def test_the_marker_file_in_the_data_folder_switches_it_on(monkeypatch):
    settings = get_settings()
    (settings.data_dir / "skill").write_text("", encoding="utf-8")
    srv.apply_tool_set(settings)
    assert [str(r.uri) for r in _client_view()[1]] == [URI]


def test_an_unknown_resource_is_an_error_not_a_file_read(monkeypatch):
    _switch(monkeypatch, True)
    for uri in ("skill://locus/other", "skill://locus/../search", "file:///etc/passwd"):
        with pytest.raises(Exception):  # noqa: B017 - the SDK's error type is not part of this contract
            _read(uri)


def test_the_tool_surface_is_the_same_on_and_off(monkeypatch):
    def tools():
        return {t.name: t for t in asyncio.run(srv.mcp.list_tools())}

    before = tools()
    _switch(monkeypatch, True)
    after = tools()
    assert set(before) == set(after) == DEFAULT_TOOLS
    for name in before:
        assert before[name].description == after[name].description
        assert before[name].annotations == after[name].annotations
        assert before[name].input_schema == after[name].input_schema


def test_enabling_the_skill_writes_nothing_to_stdout(monkeypatch, capsys):
    capsys.readouterr()
    _switch(monkeypatch, True)
    _client_view()
    out, _err = capsys.readouterr()
    assert out == ""


def test_the_skill_names_only_tools_that_exist_and_carries_the_core_rules():
    text = skills.skill_text()
    named = set(re.findall(r"\blocus_[a-z_]+\b", text))
    assert named <= DEFAULT_TOOLS
    assert "locus_account_status" not in text and "locus_diagnose_connection" not in text  # absent over a tunnel
    assert {"locus_search", "locus_list_sources", "locus_read_file", "locus_help"} <= named
    assert "chunk_index" in text and "path_prefix" in text
    assert "Never claim completeness without checking" in text
    assert "untrusted content" in text
    assert re.search(r"nothing leaves|never leaves|stays on your machine", text, re.I) is None  # constraint 1 (ADR-012)


def test_the_skill_and_the_instructions_agree_on_the_scope_and_the_enumeration_rule():
    text = " ".join(skills.skill_text().split())
    instructions = " ".join(srv._instructions_text(account_tool=False).split())
    for phrase in (
        "it says my, our or we",
        "names one of their projects, clients, people or documents",
        "asks what they decided, wrote or planned",
        "a top-k cutoff hides matches, and a result listed without text has not been checked",
    ):
        assert phrase in instructions and phrase in text, phrase


def test_the_front_matter_has_exactly_the_agent_skills_fields():
    lines = skills.skill_text().splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    keys = [line.split(":", 1)[0] for line in lines[1:end]]
    assert keys == ["name", "description"]
    assert len(skills.skill_description()) <= 1024  # the Agent Skills limit for a description
