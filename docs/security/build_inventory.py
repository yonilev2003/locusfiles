#!/usr/bin/env python3
"""Build the lock-derived parts of the security pack (SBOM, licence table, pip-audit pin files).

    python docs/security/build_inventory.py pins   OUTDIR            # name==version files for pip-audit
    python docs/security/build_inventory.py sbom   UV_EXPORT.json OUT.json   # enrich a `uv export` CycloneDX file
    python docs/security/build_inventory.py tables                   # write the table block of licences.md
    python docs/security/build_inventory.py compact FILE...          # rewrite JSON files on one line

Everything is derived from uv.lock (the single source of the versions), plus one PyPI JSON request per
package version for the licence as published. Standard library only (Python 3.11+). See README.md.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOCK = ROOT / "uv.lock"
PROJECT = "locusfiles"
EXTRAS = ["voyage", "openai", "local", "local-torch", "lancedb", "relay", "dev"]

CLASSIFIER_SPDX = {
    "MIT License": "MIT",
    "Apache Software License": "Apache-2.0",
    "BSD License": "BSD (variant not stated)",
    "ISC License (ISCL)": "ISC",
    "Python Software Foundation License": "PSF-2.0",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0",
    "GNU Lesser General Public License v2 or later (LGPLv2+)": "LGPL-2.0-or-later",
    "GNU General Public License v3 (GPLv3)": "GPL-3.0",
    "The Unlicense (Unlicense)": "Unlicense",
    "Public Domain": "Public Domain",
    "Eclipse Public License 2.0 (EPL-2.0)": "EPL-2.0",
}
STRONG = re.compile(r"\bA?GPL|(?<![L])GPL|GNU General Public|\bSSPL\b|\bEUPL\b", re.I)
WEAK = re.compile(r"\bLGPL|Lesser General|\bMPL|Mozilla Public|\bEPL|Eclipse Public|\bCDDL", re.I)
NONCOMM = re.compile(r"-NC\b|NonCommercial|Non-Commercial|Commons Clause", re.I)
PROPRIETARY = re.compile(r"proprietary", re.I)

# Facts the package metadata does not state, read by hand from the package itself on 2026-12-02.
OVERRIDES = {
    "py-rust-stemmers": ("MIT", "licence file in the wheel (metadata declares none)"),
}


def load_lock() -> list[dict]:
    return tomllib.loads(LOCK.read_text())["package"]


def key(p: dict) -> str:
    return f"{p['name']}@{p['version']}"


def closures(pkgs: list[dict]) -> dict[str, set[str]]:
    """For default and each extra: the set of `name@version` reachable from the project, markers ignored.

    uv.lock lists a package once per resolution fork (numpy, scipy, networkx twice). An edge that names
    only a package name is followed to every fork, so the closure can include both versions of those
    three: an upper bound for the platforms and Python versions the lock covers."""
    by_name: dict[str, list[dict]] = {}
    for p in pkgs:
        by_name.setdefault(p["name"], []).append(p)
    proj = by_name[PROJECT][0]

    def walk(roots: list[dict]) -> set[str]:
        seen: set[str] = set()
        todo = [(d["name"], tuple(d.get("extra", ()))) for d in roots]
        done: set[tuple] = set()
        while todo:
            name, extra = todo.pop()
            if (name, extra) in done:
                continue
            done.add((name, extra))
            for p in by_name.get(name, []):
                seen.add(key(p))
                edges = list(p.get("dependencies", []))
                for e in extra:
                    edges += p.get("optional-dependencies", {}).get(e, [])
                for d in edges:
                    todo.append((d["name"], tuple(d.get("extra", ()))))
        return seen

    out = {"default": walk(proj.get("dependencies", []))}
    for e in EXTRAS:
        out[e] = walk(proj.get("optional-dependencies", {}).get(e, []))
    return out


def installed_with(pkgs: list[dict]) -> dict[str, list[str]]:
    cl = closures(pkgs)
    res: dict[str, list[str]] = {}
    for p in pkgs:
        if p["name"] == PROJECT:
            continue
        k = key(p)
        res[k] = ["default"] if k in cl["default"] else [e for e in EXTRAS if k in cl[e]]
    return res


def fetch(p: dict) -> dict:
    url = f"https://pypi.org/pypi/{p['name']}/{p['version']}/json"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                info = json.load(r)["info"]
            break
        except Exception as exc:  # noqa: BLE001 - recorded in the output, not hidden
            if attempt == 3:
                return {"key": key(p), "error": f"{type(exc).__name__}: {exc}"}
    classifiers = [c.split(" :: ")[-1] for c in info.get("classifiers", []) if c.startswith("License :: ")]
    lic = (info.get("license") or "").strip()
    expr = (info.get("license_expression") or "").strip()
    wheel_src = False
    if not (lic or expr or classifiers):
        # PyPI's JSON describes one file of the release; the wheel's own METADATA (PEP 658) can say more.
        wheels = [w["url"] for w in p.get("wheels", []) if "x86_64" in w["url"] or "none-any" in w["url"]]
        for wurl in wheels[:1]:
            try:
                with urllib.request.urlopen(wurl + ".metadata", timeout=30) as r:
                    head = r.read().decode("utf-8", "replace").split("\n\n")[0]
            except Exception:  # noqa: BLE001
                continue
            for line in head.splitlines():
                if line.startswith("License-Expression:"):
                    expr = line.split(":", 1)[1].strip()
                elif line.startswith("License:"):
                    lic = line.split(":", 1)[1].strip()
                elif line.startswith("Classifier: License ::"):
                    classifiers.append(line.split(" :: ")[-1].strip())
            wheel_src = bool(lic or expr or classifiers)
    return {
        "key": key(p),
        "license_expression": expr,
        "from_wheel_metadata": wheel_src,
        "license_field": lic if len(lic) <= 80 and "\n" not in lic else f"(licence text, {len(lic)} characters)",
        "classifiers": classifiers,
    }


def classify(rec: dict) -> tuple[str, str, str]:
    """(licence as published, where it came from, flag)."""
    if rec.get("error"):
        return "unknown (PyPI request failed)", "-", "UNKNOWN"
    name = rec["key"].split("@")[0]
    if name in OVERRIDES:
        return OVERRIDES[name][0], OVERRIDES[name][1], ""
    if rec["license_expression"]:
        text, src = rec["license_expression"], "License-Expression"
    elif rec["license_field"] and not rec["license_field"].startswith("(licence text"):
        text, src = rec["license_field"], "License field"
    elif rec["classifiers"]:
        names = [c for c in rec["classifiers"] if c != "OSI Approved"]
        text, src = " OR ".join(CLASSIFIER_SPDX.get(c, c) for c in names), "classifier"
    elif rec["license_field"]:
        text, src = rec["license_field"], "License field (full text)"
    else:
        return "not declared in PyPI metadata", "-", "UNKNOWN"
    if rec.get("from_wheel_metadata"):
        src += " (wheel METADATA)"
    both = text + " " + " ".join(rec["classifiers"])
    if PROPRIETARY.search(both):
        flag = "PROPRIETARY"
    elif STRONG.search(both) and "LGPL" not in both.upper():
        flag = "COPYLEFT"
    elif NONCOMM.search(both):
        flag = "NON-COMMERCIAL"
    elif WEAK.search(both):
        flag = "weak copyleft"
    else:
        flag = ""
    return text, src, flag


def cmd_pins(outdir: str) -> None:
    """Two pin files because uv.lock holds numpy, scipy and networkx twice (Python < 3.12 and >= 3.12)
    and pip-audit refuses a duplicate name inside one requirements file."""
    pkgs = [p for p in load_lock() if p["name"] != PROJECT]
    seen: set[str] = set()
    first: list[str] = []
    second: list[str] = []
    for p in sorted(pkgs, key=lambda p: (p["name"], p["version"])):
        (second if p["name"] in seen else first).append(f"{p['name']}=={p['version']}")
        seen.add(p["name"])
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "lock-pins-1.txt").write_text("\n".join(first) + "\n")
    (out / "lock-pins-2.txt").write_text("\n".join(second) + "\n")
    print(f"{len(first)} + {len(second)} = {len(first) + len(second)} pinned name==version pairs")


def licence_records(pkgs: list[dict]) -> list[dict]:
    todo = [p for p in pkgs if p["name"] != PROJECT]
    with ThreadPoolExecutor(8) as ex:
        return list(ex.map(fetch, todo))


def cmd_sbom(src: str, out: str) -> None:
    pkgs = load_lock()
    where = installed_with(pkgs)
    recs = {r["key"]: r for r in licence_records(pkgs)}
    bom = json.loads(Path(src).read_text())
    version = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "src/locus/__init__.py").read_text()).group(1)
    bom["metadata"]["component"]["version"] = version
    for c in bom["components"]:
        k = f"{c['name']}@{c['version']}"
        text, _src, flag = classify(recs[k])
        props = c.setdefault("properties", [])
        props.append({"name": "locus:installed-with", "value": ",".join(where[k])})
        if flag:
            props.append({"name": "locus:licence-flag", "value": flag})
        if text and not text.startswith(("unknown", "not declared")):
            c["licenses"] = [{"license": {"name": text}}]
    Path(out).write_text(json.dumps(bom, separators=(",", ":")) + "\n")
    print(f"{len(bom['components'])} components written")


def cmd_tables() -> None:
    pkgs = load_lock()
    where = installed_with(pkgs)
    recs = {r["key"]: r for r in licence_records(pkgs)}
    rows = []
    for p in sorted((p for p in pkgs if p["name"] != PROJECT), key=lambda p: p["name"].lower()):
        k = key(p)
        text, src, flag = classify(recs[k])
        rows.append((p["name"], p["version"], text.replace("|", "/"), src, ", ".join(where[k]), flag))
    lines = [
        "| Package | Version | Licence as published | Read from | Installed with | Flag |",
        "|---|---|---|---|---|---|",
    ]
    lines += [f"| {a} | {b} | {c} | {d} | {e} | {f} |" for a, b, c, d, e, f in rows]
    flagged = [r for r in rows if r[5]]
    by_flag: dict[str, int] = {}
    for r in rows:
        by_flag[r[5] or "none"] = by_flag.get(r[5] or "none", 0) + 1
    summary = f"{len(rows)} lock entries; flags: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_flag.items()))
    block = summary + "\n\n" + "\n".join(lines) + "\n"
    target = HERE / "licences.md"
    text = target.read_text()
    a, b = "<!-- BEGIN PACKAGE TABLE -->", "<!-- END PACKAGE TABLE -->"
    new = text.split(a)[0] + a + "\n" + block + b + text.split(b)[1]
    target.write_text(new)
    (HERE / "licences.json").write_text(json.dumps({k: recs[k] for k in sorted(recs)}, separators=(",", ":")) + "\n")
    print(summary)
    for r in flagged:
        print("  FLAG", r)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "pins" and len(sys.argv) == 3:
        cmd_pins(sys.argv[2])
    elif cmd == "sbom" and len(sys.argv) == 4:
        cmd_sbom(sys.argv[2], sys.argv[3])
    elif cmd == "compact" and len(sys.argv) > 2:
        for f in sys.argv[2:]:
            Path(f).write_text(json.dumps(json.loads(Path(f).read_text()), separators=(",", ":")) + "\n")
    elif cmd == "tables":
        cmd_tables()
    else:
        sys.exit(__doc__)
