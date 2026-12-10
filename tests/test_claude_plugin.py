"""The Claude Code plugin (plugins/locus) and its marketplace entry stay in step with the package.

The plugin starts the published package with an exact pin (the plugin directory holds unpinned launchers),
so these three places must agree, and the pin must never point at a release newer than this tree.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "locus"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text.split("+")[0].split("rc")[0])[:3])


def _package_version() -> str:
    init = (ROOT / "src" / "locus" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', init)
    assert match, "no __version__ in src/locus/__init__.py"
    return match.group(1)


def test_plugin_and_marketplace_agree() -> None:
    plugin = _json(PLUGIN / ".claude-plugin" / "plugin.json")
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    entry = market["plugins"][0]
    assert plugin["name"] == entry["name"] == "locus"
    assert plugin["version"] == entry["version"]
    assert plugin["license"] == entry["license"] == "Apache-2.0"
    assert entry["source"] == "./plugins/locus"
    assert (PLUGIN / "README.md").read_text(encoding="utf-8").split().__len__() >= 40
    assert (PLUGIN / ".claude-plugin" / "icon.svg").is_file()


def test_launcher_is_pinned_to_one_exact_release_not_ahead_of_the_tree() -> None:
    plugin = _json(PLUGIN / ".claude-plugin" / "plugin.json")
    server = plugin["mcpServers"]["locus"]
    assert server["command"] == "uvx"
    args = server["args"]
    spec = args[args.index("--from") + 1]
    match = re.fullmatch(r"locusfiles\[local\]==(\d+\.\d+\.\d+)", spec)
    assert match, f"the uvx package must be pinned with == to one exact release, got {spec!r}"
    pinned = match.group(1)
    assert pinned == plugin["version"], "plugin version and the uvx pin must move together"
    assert _version_tuple(pinned) <= _version_tuple(_package_version()), "the pin names a release newer than this tree"
    assert args[-2:] == ["locus", "serve"]
    readme = (PLUGIN / "README.md").read_text(encoding="utf-8")
    assert f"locusfiles[local]=={pinned}" in readme, "plugin README must show the same pin"
