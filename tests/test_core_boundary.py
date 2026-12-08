"""The boundary of the core: modules that search, index and read import no MCP, web or hosted code.

Locus is meant to be one engine with thin adapters (the MCP server, the CLI, the local HTTP API) and one optional hosted
layer (the relay and the account tools). This test pins that shape by reading the source of every module, never by
importing it: a module that is not an adapter, a hosted module or the separate `tidy` package may import neither a web
or protocol package nor a first-party adapter, at any nesting level (a lazy import inside a function counts).

`ALLOW` lists today's violations with the reason; it may only shrink: an entry that no longer matches a real import
fails the test, so a fix has to remove its line.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "locus"

# First-party modules that are adapters or hosted code: they may import anything. Everything else is core.
ADAPTERS = {
    "locus.mcp_server",  # the MCP adapter (and, for now, the hosted relay worker)
    "locus.api",  # the local HTTP adapter
    "locus.cli",
    "locus.clients",  # writes the MCP clients' config files
    "locus.configure",
    "locus.remote_guard",  # the remote (HTTP and relay) request gate
    "locus.remote_tools",
    "locus.remote_doctor",
    "locus.relay_key",
    "locus.relay_signing",
    "locus.team_grant",  # the team-grant verifier (Ed25519, like relay_signing); its folder side is core/team_scope
    "locus.support",  # the hosted support and account tools
}
SEPARATE = ("locus.tidy",)  # the file-tidying package: not search, not core, not an adapter

# Third-party packages that mean "web server, protocol layer or hosted client": none may be imported by the core.
FORBIDDEN_PACKAGES = {"mcp", "starlette", "uvicorn", "httpx", "realtime", "cryptography"}

# (module, imported name) -> why it is still there. Empty: the core had one violation when this test was written
# (service.py loaded mcp_server on first use) and E2 removed it by moving the helpers into locus.core.
ALLOW: dict[tuple[str, str], str] = {}


def _modules() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in sorted(SRC.rglob("*.py")):
        parts = list(path.relative_to(SRC).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        found[".".join(["locus", *parts])] = path
    return found


def _is_core(module: str) -> bool:
    return module not in ADAPTERS and not any(module == s or module.startswith(s + ".") for s in SEPARATE)


def imported_names(source: str, module: str, is_package: bool = False) -> set[str]:
    """Every absolute dotted name the source imports, at any nesting level: `import a.b`, `from a import b` (as `a`
    and `a.b`), and relative imports resolved against `module`."""
    package = module if is_package else module.rsplit(".", 1)[0]
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)] + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names)
    return names


def violations(source: str, module: str, is_package: bool = False) -> list[str]:
    """The imported names a core module may not use."""
    bad = []
    for name in sorted(imported_names(source, module, is_package)):
        if name.split(".")[0] in FORBIDDEN_PACKAGES:
            bad.append(name)
        elif any(name == adapter or name.startswith(adapter + ".") for adapter in ADAPTERS):
            bad.append(name)
    return bad


def _core_violations() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for module, path in _modules().items():
        if _is_core(module):
            for name in violations(path.read_text(encoding="utf-8"), module, path.name == "__init__.py"):
                found.add((module, name))
    return found


def test_the_core_imports_no_adapter_and_no_web_or_protocol_package():
    extra = sorted(_core_violations() - set(ALLOW))
    assert not extra, (
        "These modules are core (they search, index and read) but import an adapter or a web or protocol package: "
        f"{extra}. Move the shared helper into locus/core, or, if it cannot move yet, add the pair to ALLOW with "
        "a reason."
    )


def test_every_allow_entry_is_still_a_violation():
    stale = sorted(set(ALLOW) - _core_violations())
    assert not stale, f"These ALLOW entries no longer match an import; delete them: {stale}"


def test_every_adapter_name_is_a_real_module():
    missing = sorted(a for a in ADAPTERS if a not in _modules())
    assert not missing, f"ADAPTERS names modules that do not exist: {missing}"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import mcp\n", ["mcp"]),
        ("from mcp.server.mcpserver import MCPServer\n", ["mcp.server.mcpserver", "mcp.server.mcpserver.MCPServer"]),
        ("import httpx\n", ["httpx"]),
        ("from . import mcp_server\n", ["locus.mcp_server"]),
        ("def f():\n    from .mcp_server import _parse_when\n", ["locus.mcp_server", "locus.mcp_server._parse_when"]),
        ("from locus.api import app\n", ["locus.api", "locus.api.app"]),
        ("import os\nfrom pathlib import Path\nfrom .config import get_settings\n", []),
    ],
)
def test_the_scanner_flags_what_it_should(source, expected):
    assert violations(source, "locus.service") == expected


def test_importing_the_engine_and_the_core_leaves_the_mcp_server_unloaded(tmp_path):
    target = tmp_path / "indexed.txt"
    target.write_text("x", encoding="utf-8")
    code = (
        "import os, sys, unicodedata\n"
        "import locus.service\n"
        "from locus.core import compact, confinement, formatting, timeparse\n"
        "assert compact.format_compact_results('x', []) and compact.search_format() == 'markdown'\n"
        "assert timeparse.parse_when('2026-10-22', 'x') is not None\n"
        "real = unicodedata.normalize('NFC', os.path.realpath(sys.argv[1]))\n"
        "assert confinement.confinement_refusal(os.path.realpath(sys.argv[1]), {real}) is None\n"
        "assert formatting.UNTRUSTED_NOTICE\n"
        "loaded = sorted(m for m in sys.modules if m == 'mcp' or m.startswith('mcp.') or m == 'locus.mcp_server')\n"
        "assert not loaded, loaded\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(target)], capture_output=True, text=True, cwd=SRC.parent, timeout=120
    )
    assert done.returncode == 0, done.stderr[-600:]
