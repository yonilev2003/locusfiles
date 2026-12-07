"""The skill bundle (`src/locus/skills/<name>/SKILL.md`): structure, lint, claims pinned to code, and a prompt table.

The six skills are plain instructions for an assistant that has the Locus tools. These tests keep them well formed and
keep every statement about a tool, a parameter, a command line option or a number tied to code that exists, so a rename
cannot leave a skill telling a model to call something that is gone.

The prompt table at the end checks that the words a person would type are in the right skill's description and that the
skill names the tool the prompt needs. It does not show that a model picks the skill: that is measured on real clients.
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import re
from pathlib import Path

import pytest

from locus import cli
from locus import mcp_server as srv

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "src" / "locus" / "skills"
SKILL_NAMES = ("search-protocol", "enumeration", "hebrew-mixed", "citing", "add-folder", "troubleshooting")
MAX_NAME = 64
MAX_DESCRIPTION = 1024  # the Agent Skills limit; Claude Code cuts a skill's listing text at 1,536 characters
MAX_FILE_BYTES = 100 * 1024
PLAIN_SCALAR_STARTS = "\"'[]{}&*!|>%@`#,-?"  # a YAML plain scalar may not begin with these


def read_skill(name: str) -> tuple[dict[str, str], str, str]:
    """(front matter, body, whole text) of one skill. The front matter is read with a strict reader on purpose: only
    `key: value` lines, so a value that a real YAML parser would read differently is caught by the checks below."""
    text = (SKILLS_DIR / name / "SKILL.md").read_bytes().decode("utf-8")
    assert text.startswith("---\n"), f"{name}: no front matter"
    head, sep, body = text[4:].partition("\n---\n")
    assert sep, f"{name}: front matter is not closed"
    meta: dict[str, str] = {}
    for line in head.split("\n"):
        key, colon, value = line.partition(": ")
        assert colon and key and key not in meta, f"{name}: bad front matter line {line!r}"
        meta[key] = value
    return meta, body, text


def _tool_functions() -> dict[str, list[str]]:
    """Every `locus_*` tool function in the server module with its parameter names, read from the source."""
    tree = ast.parse((ROOT / "src" / "locus" / "mcp_server.py").read_text(encoding="utf-8"))
    found: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.name.startswith("locus_"):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            found[node.name] = [a.arg for a in args if a.arg != "ctx"]
    return found


TOOLS = _tool_functions()
PARAMS = {p for params in TOOLS.values() for p in params}
OTHER_WORDS = {"total", "modified_desc"}  # an output field and a value of `order`, named in backticks by the skills


def _cli_subcommands() -> dict[str, set[str]]:
    parser = cli.build_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return {name: {opt for a in sub._actions for opt in a.option_strings} for name, sub in action.choices.items()}


def test_the_tool_functions_the_checks_rely_on_exist():
    expected = {
        "locus_search",
        "locus_list_sources",
        "locus_read_file",
        "locus_find",
        "locus_diagnose_connection",
        "locus_help",
        "locus_account_status",
    }
    assert expected <= set(TOOLS)
    assert {"path_prefix", "top_k", "modified_after", "modified_before", "order", "pattern", "whole_word"} <= PARAMS


def test_the_bundle_holds_exactly_the_six_skills_and_nothing_else():
    assert sorted(p.name for p in SKILLS_DIR.iterdir() if p.is_dir()) == sorted(SKILL_NAMES)
    assert [p.name for p in SKILLS_DIR.iterdir() if not p.is_dir()] == []
    for name in SKILL_NAMES:
        assert [p.name for p in (SKILLS_DIR / name).iterdir()] == ["SKILL.md"], name


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_front_matter_is_well_formed(name):
    meta, _body, _text = read_skill(name)
    assert set(meta) == {"name", "description"}
    assert meta["name"] == name
    assert len(name) <= MAX_NAME and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)
    assert "anthropic" not in name and "claude" not in name  # reserved words in the API's name rules
    description = meta["description"]
    assert 0 < len(description) <= MAX_DESCRIPTION
    assert description == description.strip() and description[0] not in PLAIN_SCALAR_STARTS
    assert ": " not in description and " #" not in description and not description.endswith(":")
    assert "<" not in description and ">" not in description  # the API refuses tags in a description
    assert description.endswith(".")


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_file_shape(name):
    raw = (SKILLS_DIR / name / "SKILL.md").read_bytes()
    assert len(raw) <= MAX_FILE_BYTES
    _meta, body, text = read_skill(name)
    assert "\r" not in text and "\t" not in text
    assert text.endswith("\n") and not text.endswith("\n\n")
    assert len([ln for ln in body.split("\n") if ln.startswith("# ")]) == 1  # one title
    assert all(not ln.endswith(" ") for ln in text.split("\n"))  # no trailing spaces


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_every_tool_option_and_command_a_skill_names_exists(name):
    _meta, body, text = read_skill(name)
    for word in set(re.findall(r"\blocus_[a-z_]+\b", text)):
        assert word in TOOLS, f"{name}: {word} is not a tool of the server"
    subcommands = _cli_subcommands()
    for token in re.findall(r"`([^`\n]+)`", body):
        if token.startswith("locus "):
            parts = token.split()
            assert parts[1] in subcommands, f"{name}: `{token}`: no such command"
            for part in parts[2:]:
                if part.startswith("--"):
                    assert part.split("=")[0] in subcommands[parts[1]], f"{name}: `{token}`: no such option"
        elif re.fullmatch(r"[a-z][a-z_]*", token) and token not in TOOLS:
            assert token in PARAMS | OTHER_WORDS, f"{name}: `{token}` is not a parameter of any tool"


def test_the_numbers_the_skills_state_match_the_code():
    tools = {t.name: t for t in asyncio.run(srv.mcp.list_tools())}
    top_k = tools["locus_search"].input_schema["properties"]["top_k"]
    _meta, body, _text = read_skill("search-protocol")
    assert f"`top_k` ({top_k['minimum']} to {top_k['maximum']})" in body
    assert srv.SEARCH_DEFAULT_TOP_K == 6 and "about six chunks" in body
    assert "the full text of about six chunks" in body


FORBIDDEN = [
    re.compile(r"nothing (ever )?leaves", re.I),
    re.compile(r"never leaves", re.I),
    re.compile(r"(stays|stay|remains) on (your|the user's) (computer|machine)", re.I),
    re.compile(r"100\s?% (private|local)", re.I),
    re.compile(r"completely (private|offline)", re.I),
    re.compile(r"guarantee", re.I),
    re.compile(r"\bsecure(ly)?\b|\bencrypt", re.I),
    re.compile(r"לא (יוצא|עוזב)[^\n.]*מהמחשב"),
]


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_no_overstatement(name):
    _meta, _body, text = read_skill(name)
    for pattern in FORBIDDEN:
        assert not pattern.search(text), f"{name}: {pattern.pattern}"


TRIGGERS = {
    "search-protocol": ["my", "our", "decided", "wrote", "planned", "אני", "שלי", "שלנו"],
    "enumeration": ["list every", "which files mention", "how many", "count", "כל הקבצים", "כמה קבצים", "רשימה של כל"],
    "hebrew-mixed": ["hebrew", "mixed", "right-to-left", "עברית"],
    "citing": ["cite", "path", "where something came from", "מקור", "ציטוט", "באיזה קובץ"],
    "add-folder": ["not indexed", "add a folder", "folder", "תיקייה", "לא נמצא"],
    "troubleshooting": ["not working", "missing", "error", "installing", "לא עובד", "שגיאה", "התקנה"],
}

# (prompt, the skill it belongs to, tools that skill must name). Two per skill: one English, one Hebrew.
PROMPTS = [
    ("What have I decided about pricing, according to my planning notes?", "search-protocol", ("locus_search",)),
    (
        "List every contract that mentions Acme, and how many there are.",
        "enumeration",
        ("locus_find", "locus_list_sources"),
    ),
    (
        "Search the Hebrew and mixed-language documents in the shared drive for the budget.",
        "hebrew-mixed",
        ("locus_search",),
    ),
    ("Where did that come from? Cite the path of the source.", "citing", ("locus_search", "locus_read_file")),
    (
        "I added a new folder but it is not indexed and nothing comes back.",
        "add-folder",
        ("locus_list_sources", "locus_diagnose_connection"),
    ),
    (
        "Locus is not working: the tools are missing and I get an error.",
        "troubleshooting",
        ("locus_diagnose_connection", "locus_help"),
    ),
    ("מה החלטתי לגבי התמחור, לפי הקבצים שלי?", "search-protocol", ("locus_search",)),
    (
        "תן לי רשימה של כל החוזים שמזכירים את אקמי, וכמה קבצים יש.",
        "enumeration",
        ("locus_find", "locus_list_sources"),
    ),
    ("איך מחפשים במסמכים בעברית ובאנגלית יחד?", "hebrew-mixed", ("locus_search",)),
    ("צריך ציטוט עם מקור: באיזה קובץ זה כתוב?", "citing", ("locus_search", "locus_read_file")),
    ("הוספתי תיקייה חדשה ולא נמצא בה כלום", "add-folder", ("locus_list_sources", "locus_diagnose_connection")),
    ("Locus לא עובד ויש שגיאה בהתקנה", "troubleshooting", ("locus_diagnose_connection", "locus_help")),
]


def mentions(text: str, phrase: str) -> bool:
    """A Latin phrase must match whole words (so 'our' is not found in 'your'); Hebrew takes prefix letters, so it is
    matched as a substring."""
    low, wanted = text.lower(), phrase.lower()
    if re.fullmatch(r"[a-z\- ]+", wanted):
        return re.search(rf"(?<![a-z]){re.escape(wanted)}(?![a-z])", low) is not None
    return wanted in low


@pytest.mark.parametrize("skill", SKILL_NAMES)
def test_every_trigger_phrase_is_in_its_skills_description(skill):
    description = read_skill(skill)[0]["description"]
    missing = [p for p in TRIGGERS[skill] if not mentions(description, p)]
    assert not missing, f"{skill}: the description lacks {missing}"


def test_twelve_prompts_two_per_skill_six_in_each_language():
    assert len(PROMPTS) == 12
    assert sorted(skill for _p, skill, _t in PROMPTS) == sorted(SKILL_NAMES * 2)
    hebrew = [p for p, _s, _t in PROMPTS if re.search(r"[֐-׿]", p)]
    assert len(hebrew) == 6


@pytest.mark.parametrize("prompt, skill, tools", PROMPTS, ids=[f"{s}-{i}" for i, (_p, s, _t) in enumerate(PROMPTS)])
def test_a_prompt_maps_to_its_skill_and_the_skill_names_the_tool(prompt, skill, tools):
    scores = {name: sum(mentions(prompt, p) for p in phrases) for name, phrases in TRIGGERS.items()}
    best = max(scores.values())
    assert scores[skill] == best and list(scores.values()).count(best) == 1, scores
    _meta, body, text = read_skill(skill)
    for tool in tools:
        assert tool in body, f"{skill}: the skill does not name {tool}"
    assert text
