"""Skill over MCP: the usage guide for the Locus tools, served as an MCP resource (prototype, off by default).

The text lives in one file, `skills/search/SKILL.md` (Agent Skills layout: front matter with `name` and `description`,
then Markdown), and is package data like `support_kb/*.md`. `mcp_server.apply_skill()` registers it as the resource
`skill://locus/search` (and as the prompt `locus_search_skill`) only when `LOCUS_SKILL=1` or the file
`<data folder>/skill` exists; the default is off, so a released client sees exactly the server it saw before.
Whether any client reads the resource unprompted is not verified: see docs/skill-over-mcp.md.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path

SKILL_ENV = "LOCUS_SKILL"
SKILL_MARKER = "skill"  # `<data folder>/skill`: a file whose presence switches the skill on, like `announce`
SKILL_URI = "skill://locus/search"
SKILL_NAME = "locus-search"
SKILL_PROMPT = "locus_search_skill"
SKILL_FILE = "search/SKILL.md"
SKILL_MIME = "text/markdown"

_TRUE = {"1", "true", "yes", "on"}


def skill_enabled(env: dict[str, str] | None = None, data_dir: Path | None = None) -> bool:
    """LOCUS_SKILL=1 (0 forces it off) or the file `<data folder>/skill`. Off when neither is there."""
    value = (os.environ if env is None else env).get(SKILL_ENV)
    if value is not None and value.strip():
        return value.strip().lower() in _TRUE
    return data_dir is not None and (Path(data_dir).expanduser() / SKILL_MARKER).is_file()


def skill_text() -> str:
    """The whole SKILL.md, front matter included (the same bytes a client would find in a skills folder)."""
    return resources.files(__package__).joinpath(SKILL_FILE).read_text(encoding="utf-8")


def skill_description() -> str:
    """The `description:` line of the front matter: what the resource list shows next to the name."""
    for line in skill_text().splitlines()[1:]:
        if line.strip() == "---":
            break
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip()
    raise ValueError("SKILL.md has no description in its front matter")
