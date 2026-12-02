"""H2: the public interface is frozen. A snapshot of every MCP tool (name, description, input schema, annotations) and
of every command-line option and help string; changing one character of any of them fails this test.

The help is snapshotted as the strings the parser holds (description, option names, help, choices, defaults), not as
the rendered text, so the snapshot does not depend on the terminal width or the Python version's help layout.

To change the interface on purpose, run `LOCUS_UPDATE_INTERFACE_SNAPSHOT=1 pytest tests/hardening` and review the diff
of `tests/hardening/interface.json` like any other change to the product's public surface.
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import json
import os
from pathlib import Path

from locus import mcp_server
from locus.cli import build_parser

SNAPSHOT = Path(__file__).with_name("interface.json")
UPDATE = "LOCUS_UPDATE_INTERFACE_SNAPSHOT"


def tools() -> dict[str, dict]:
    listed = asyncio.run(mcp_server.mcp.list_tools())
    out = {}
    for tool in sorted(listed, key=lambda t: t.name):
        data = tool.model_dump(mode="json", exclude_none=True, by_alias=True)
        data.pop("name")
        out[tool.name] = data
    return out


def option(action: argparse.Action) -> dict:
    return {
        "flags": list(action.option_strings) or [action.dest],
        "help": action.help,
        "choices": None
        if action.choices is None or isinstance(action, argparse._SubParsersAction)
        else list(action.choices),
        "default": action.default
        if isinstance(action.default, str | int | float | bool | type(None))
        else repr(action.default),
        "metavar": action.metavar,
        "nargs": action.nargs,
        "required": getattr(action, "required", False),
    }


def commands(parser: argparse.ArgumentParser, name: str = "locus") -> dict[str, dict]:
    out = {
        name: {
            "description": parser.description,
            "options": [option(a) for a in parser._actions if not isinstance(a, argparse._SubParsersAction)],
        }
    }
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            summaries = {a.dest: a.help for a in action._get_subactions()}
            for child_name, child in action.choices.items():
                child_key = f"{name} {child_name}"
                out.update(commands(child, child_key))
                out[child_key]["summary"] = summaries.get(child_name)
    return out


def current() -> dict:
    return {"tools": tools(), "commands": commands(build_parser())}


def render(snapshot: dict) -> str:
    """One line per tool and per command, so a change shows up as a small diff."""
    lines = ["{", ' "tools": {']
    lines += [",\n".join(f"  {json.dumps(k)}: {json.dumps(v, sort_keys=True)}" for k, v in snapshot["tools"].items())]
    lines += [" },", ' "commands": {']
    lines += [
        ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, sort_keys=True)}" for k, v in snapshot["commands"].items())
    ]
    lines += [" }", "}"]
    return "\n".join(lines) + "\n"


def test_the_interface_matches_the_snapshot():
    now = render(current())
    if os.environ.get(UPDATE):
        SNAPSHOT.write_text(now, encoding="utf-8")
    frozen = SNAPSHOT.read_text(encoding="utf-8")
    if now != frozen:
        diff = "\n".join(
            difflib.unified_diff(frozen.splitlines(), now.splitlines(), "snapshot", "now", n=0, lineterm="")
        )
        raise AssertionError(f"the public interface changed (set {UPDATE}=1 to accept it on purpose):\n{diff[:3000]}")


def test_the_snapshot_covers_the_tools_and_every_command():
    frozen = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert {"locus_search", "locus_list_sources", "locus_read_file"} <= set(frozen["tools"])
    assert all(t.get("description") and t.get("inputSchema") for t in frozen["tools"].values())
    assert {"locus", "locus index", "locus query", "locus serve", "locus doctor"} <= set(frozen["commands"])
    assert all("options" in c for c in frozen["commands"].values())
    assert "locus_read_file" in frozen["tools"] and "annotations" in frozen["tools"]["locus_read_file"]
