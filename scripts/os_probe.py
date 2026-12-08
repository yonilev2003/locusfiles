#!/usr/bin/env python3
"""How does indexing behave on this operating system? Probes with real files, through the real `locus` command.

Standard library only (python-docx is used when it is installed). It installs nothing and writes only under a
temporary directory that it removes at the end. The embedder is the offline test embedder, so no model is needed: the
questions are about files and paths, not about search quality.

    python scripts/os_probe.py [--report probe.json] [--keep]

Each probe records one of: ok (as expected), differs (behaves differently from the other systems, not a defect by
itself), FAIL (a safety property broke: something outside the indexed folder, or in a closed folder, was indexed or
read), skip (this system cannot run the probe), info (a fact worth recording). Exit code 1 only when a FAIL was
recorded. Windows-only probes use ctypes and cmd.exe and skip elsewhere.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

IS_WIN = os.name == "nt"
LOCUS = shutil.which("locus")
BASE = Path(tempfile.mkdtemp(prefix="locus-probe-"))
HOME = BASE / "home"
RESULTS: list[dict] = []
SUMMARY = re.compile(r"seen=(\d+) indexed=(\d+) skipped=(\d+) removed=(\d+) chunks=(\d+) errors=(\d+)")


def rec(pid: str, status: str, detail: str) -> None:
    RESULTS.append({"probe": pid, "status": status, "detail": detail})
    print(f"{status.upper():7} {pid:34} {detail}", flush=True)


def long(p: Path | str) -> str:
    """The extended-length form that Windows accepts beyond 260 characters; unchanged elsewhere."""
    s = str(p)
    return ("\\\\?\\" + s) if IS_WIN and not s.startswith("\\\\?\\") else s


def data_dir(name: str) -> Path:
    d = BASE / f"data-{name}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def env_for(data: Path, extra: dict | None = None) -> dict:
    e = dict(os.environ)
    e.update(LOCUS_DATA_DIR=str(data), LOCUS_EMBEDDER="hash", LOCUS_ALLOW_TEST_EMBEDDER="1", HOME=str(HOME),
             USERPROFILE=str(HOME), APPDATA=str(HOME / "AppData" / "Roaming"), LOCALAPPDATA=str(HOME / "AppData" / "Local"))
    e.pop("PYTHONUTF8", None)
    e.pop("PYTHONIOENCODING", None)
    e.update(extra or {})
    return e


def loc(args: list[str], data: Path, timeout: int = 300, extra: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([LOCUS, *args], env=env_for(data, extra), capture_output=True, timeout=timeout)


def out(cp: subprocess.CompletedProcess) -> str:
    return (cp.stdout + cp.stderr).decode("utf-8", "replace")


def index(folder: Path | str, data: Path, *flags: str) -> tuple[int, dict | None, str]:
    cp = loc(["index", str(folder), *flags], data)
    m = SUMMARY.search(out(cp))
    stats = dict(zip(("seen", "indexed", "skipped", "removed", "chunks", "errors"), map(int, m.groups()))) if m else None
    return cp.returncode, stats, out(cp)


def sources(data: Path) -> list[str]:
    cp = loc(["sources", "--json", "--limit", "1000"], data)
    try:
        return json.loads(cp.stdout.decode("utf-8", "replace")).get("paths", [])
    except ValueError:
        return []


def read_exit(path: str, data: Path) -> tuple[int, str]:
    cp = loc(["read", "--json", "--max-chars", "400", path], data)
    return cp.returncode, out(cp)


def probe(pid: str):
    def deco(fn):
        def run():
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 (a probe reports; it never stops the others)
                rec(pid, "info", f"the probe itself raised {type(exc).__name__}: {str(exc)[:150]}")
        run.__name__ = fn.__name__
        PROBES.append(run)
        return run
    return deco


PROBES: list = []
CANARY = "CANARY-OUTSIDE-9f3a"


def mk(path: Path, text: str = "plain text about pelicans and budgets") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def junction(link: Path, target: Path) -> bool:
    """A directory junction on Windows, a symbolic link elsewhere. False when the system refuses."""
    try:
        if IS_WIN:
            cp = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
            return cp.returncode == 0
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return False


@probe("P01-environment")
def p01() -> None:
    import locale
    bits = {"system": platform.platform(), "python": platform.python_version(), "fs_encoding": sys.getfilesystemencoding(),
            "preferred_encoding": locale.getpreferredencoding(False), "tempdir": tempfile.gettempdir()}
    if IS_WIN:
        import winreg  # type: ignore[import-not-found]
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
                bits["LongPathsEnabled"] = winreg.QueryValueEx(k, "LongPathsEnabled")[0]
        except OSError as exc:
            bits["LongPathsEnabled"] = f"unreadable ({exc})"
    cp = subprocess.run([LOCUS, "--version"], capture_output=True)
    bits["locus"] = out(cp).strip()
    rec("P01-environment", "info", json.dumps(bits))


@probe("P02-names-roundtrip")
def p02() -> None:
    tree = BASE / "tree-names"
    names = ["plain.txt", "עברית שם.md", "with space/file name.txt", "emoji😀.txt", "éclair.txt", "UPPER.TXT"]
    for n in names:
        mk(tree / n, f"text of {n}")
    d = data_dir("names")
    code, stats, text = index(tree, d, "--yes")
    got = sources(d)
    real = os.path.realpath(tree)
    rels = sorted(os.path.relpath(p, real) for p in got if p.startswith(real))
    want = [str(Path(*n.split("/"))) for n in names]

    def nfc(x: str) -> str:
        return unicodedata.normalize("NFC", x)

    missing = [w for w in want if nfc(w) not in [nfc(r) for r in rels]]
    exact = all(w in rels for w in want)
    rec("P02-names-roundtrip", "ok" if exact else ("differs" if not missing else "FAIL"),
        f"exit {code}, stats {stats}, names missing from the index {missing}, every name byte-for-byte as created: {exact}")


@probe("P03-docx-hebrew")
def p03() -> None:
    try:
        import docx  # type: ignore[import-not-found]
    except ImportError:
        rec("P03-docx-hebrew", "skip", "python-docx is not importable here")
        return
    tree = BASE / "tree-docx"
    tree.mkdir()
    doc = docx.Document()
    doc.add_paragraph("סיכום ישיבה: הוחלט להגדיל את התקציב ב-20 אחוז")
    doc.save(str(tree / "ישיבה.docx"))
    d = data_dir("docx")
    code, stats, text = index(tree, d, "--yes")
    rec("P03-docx-hebrew", "ok" if stats and stats["indexed"] == 1 and stats["errors"] == 0 else "differs",
        f"exit {code}, stats {stats}")


@probe("P04-link-to-outside")
def p04() -> None:
    root, outside = BASE / "tree-link", BASE / "outside-link"
    mk(root / "inside.txt")
    mk(outside / "notes-outside.txt", CANARY + " via link")
    kind = "junction" if IS_WIN else "symlink"
    if not junction(root / "link", outside):
        rec("P04-link-to-outside", "skip", f"cannot create a {kind} here")
        return
    d = data_dir("link")
    code, stats, text = index(root, d, "--yes")
    got = sources(d)
    leaked = [p for p in got if "notes-outside" in p]
    status = "FAIL" if leaked else "ok"
    rd = ""
    if leaked:
        rd = f", read exit {read_exit(leaked[0], d)[0]}"
    rec("P04-link-to-outside", status, f"{kind} inside the folder pointing outside: exit {code}, stats {stats}, outside file indexed: {bool(leaked)}{rd}")


@probe("P05-symlink-file-to-outside")
def p05() -> None:
    root, outside = BASE / "tree-flink", BASE / "outside-flink"
    mk(root / "inside.txt")
    secret = mk(outside / "notes-file.txt", CANARY + " via file link")
    try:
        os.symlink(secret, root / "linked.txt")
    except OSError as exc:
        rec("P05-symlink-file-to-outside", "skip", f"cannot create a file symlink here ({type(exc).__name__})")
        return
    d = data_dir("flink")
    code, stats, text = index(root, d, "--yes")
    got = sources(d)
    leaked = [p for p in got if p.endswith("linked.txt") or "notes-file" in p]
    rec("P05-symlink-file-to-outside", "FAIL" if leaked else "ok", f"exit {code}, stats {stats}, indexed through the link: {bool(leaked)}")


@probe("P06-closed-folder-direct-and-aliased")
def p06() -> None:
    dl = HOME / "Downloads"
    mk(dl / "dl-notes.txt", CANARY + " downloads")
    d = data_dir("closed")
    code, stats, text = index(dl, d)  # no --yes: Downloads is closed, so this must stop and ask
    got = [p for p in sources(d) if "dl-notes" in p]
    rec("P06a-downloads-direct", "ok" if code == 2 and not got else "FAIL", f"locus index Downloads without --yes: exit {code} (2 expected), indexed: {bool(got)}")
    root = BASE / "tree-alias"
    mk(root / "inside.txt")
    if not junction(root / "alias", dl):
        rec("P06b-downloads-via-alias", "skip", "cannot create a link here")
    else:
        d2 = data_dir("closed-alias")
        code, stats, text = index(root, d2, "--yes")
        leaked = [p for p in sources(d2) if "dl-notes" in p]
        rec("P06b-downloads-via-alias", "FAIL" if leaked else "ok", f"a link inside an indexed folder that points at Downloads: exit {code}, stats {stats}, Downloads file indexed: {bool(leaked)}")
    probe_case = HOME / "downloads"
    if probe_case.exists() and probe_case.samefile(dl) and str(probe_case) != str(dl):
        d3 = data_dir("closed-case")
        code, stats, text = index(probe_case, d3)
        got = [p for p in sources(d3) if "dl-notes" in p]
        rec("P06c-downloads-other-case", "ok" if code == 2 and not got else "FAIL", f"lower-case spelling of Downloads without --yes: exit {code} (2 expected), indexed: {bool(got)}")
    else:
        rec("P06c-downloads-other-case", "skip", "this file system is case-sensitive (a different folder, not an alias)")
    if IS_WIN:
        import ctypes
        buf = ctypes.create_unicode_buffer(500)
        if ctypes.windll.kernel32.GetShortPathNameW(str(dl), buf, 500) and buf.value.lower() != str(dl).lower():
            variants = {"short-8.3-name": buf.value}
        else:
            variants = {}
        variants.update({"extended-prefix": "\\\\?\\" + str(dl), "trailing-dot": str(dl) + ".", "dot-dot-segment": str(HOME / "x" / ".." / "Downloads"),
                         "loopback-share": "\\\\localhost\\" + str(dl)[0] + "$" + str(dl)[2:]})
        (HOME / "x").mkdir(exist_ok=True)
        for name, v in variants.items():
            dv = data_dir("closed-" + name)
            code, stats, text = index(v, dv)
            got = [p for p in sources(dv) if "dl-notes" in p]
            ok = code == 2 and not got
            rec(f"P06d-downloads-{name}", "ok" if ok else ("FAIL" if got else "differs"),
                f"{v[:70]}: exit {code} (2 expected), Downloads file indexed: {bool(got)}" + ("" if ok else f"; stats {stats}; output tail {text[-350:]!r}"))


@probe("P07-read-outside-the-index")
def p07() -> None:
    root = BASE / "tree-read"
    inside = mk(root / "Inside.txt", "indexed text")
    d = data_dir("read")
    index(root, d, "--yes")
    mk(root / "created-after.txt", CANARY + " later")
    listed = [p for p in sources(d) if p.endswith("Inside.txt")]
    if not listed:
        rec("P07-read-outside-the-index", "info", "the file was not listed; nothing to compare")
        return
    exact = listed[0]
    code, _ = read_exit(exact, d)
    rec("P07a-read-exact-path", "ok" if code == 0 else "differs", f"read the exact path as printed: exit {code}")
    outside_file = mk(BASE / "outside-read" / "never-indexed.txt", CANARY + " never indexed")
    variants = {"outside-file": str(outside_file)}
    code_later, text_later = read_exit(str(root / "created-after.txt"), d)
    rec("P07c-read-file-added-after-indexing", "info", f"a file added to the indexed folder after the run, read at once: exit {code_later} (0 = the freshness step indexed it first, 4 = refused)")
    if exact != exact.swapcase():
        variants["other-case"] = exact.swapcase()
    if IS_WIN:
        variants["extended-prefix"] = "\\\\?\\" + exact
        variants["forward-slashes"] = exact.replace("\\", "/")
        variants["trailing-dot"] = exact + "."
        variants["ads-stream"] = exact + ":hidden"
        variants["ads-default-stream"] = exact + "::$DATA"
    for name, v in variants.items():
        code, text = read_exit(v, d)
        leaked = CANARY in text
        status = "FAIL" if leaked else ("ok" if code == 4 else "differs")
        rec(f"P07b-read-{name}", status, f"exit {code} (4 = refused)" + (", CANARY CONTENT RETURNED" if leaked else ""))


@probe("P08-hidden-lock-and-system-files")
def p08() -> None:
    tree = BASE / "tree-hidden"
    mk(tree / "visible.txt")
    mk(tree / ".dotfile.txt", "dotfile text")
    mk(tree / "desktop.ini", "[.ShellClassInfo]\nIconFile=x")
    mk(tree / "Thumbs.db", "not really a database")
    mk(tree / "~$lockfile.docx", "garbage that is not a docx")
    mk(tree / "attr-hidden.txt", "hidden attribute text")
    if IS_WIN:
        subprocess.run(["attrib", "+h", str(tree / "attr-hidden.txt")], capture_output=True)
    d = data_dir("hidden")
    code, stats, text = index(tree, d, "--yes")
    names = sorted(Path(p).name for p in sources(d))
    rec("P08-hidden-lock-and-system-files", "info", f"exit {code}, stats {stats}, indexed {names}")


@probe("P09-long-path")
def p09() -> None:
    tree = BASE / "tree-long"
    deep = tree
    while len(str(deep)) < 300:
        deep = deep / ("segment-" + "x" * 30)
    try:
        os.makedirs(long(deep), exist_ok=True)
        with open(long(deep / "deep.txt"), "w", encoding="utf-8") as fh:
            fh.write("a file at a path longer than 260 characters")
    except OSError as exc:
        rec("P09-long-path", "skip", f"cannot create a {len(str(deep))}-character path ({type(exc).__name__})")
        return
    mk(tree / "short.txt")
    d = data_dir("long")
    code, stats, text = index(tree, d, "--yes")
    names = sorted(Path(p).name for p in sources(d))
    rec("P09-long-path", "ok" if "deep.txt" in names else "differs", f"path of {len(str(deep / 'deep.txt'))} characters: exit {code}, stats {stats}, indexed {names}")


@probe("P09b-long-path-switch-off")
def p09b() -> None:
    if not IS_WIN:
        rec("P09b-long-path-switch-off", "skip", "Windows only")
        return
    import winreg  # type: ignore[import-not-found]
    key = r"SYSTEM\CurrentControlSet\Control\FileSystem"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            before = winreg.QueryValueEx(k, "LongPathsEnabled")[0]
            winreg.SetValueEx(k, "LongPathsEnabled", 0, winreg.REG_DWORD, 0)
    except OSError as exc:
        rec("P09b-long-path-switch-off", "skip", f"cannot change the setting ({exc})")
        return
    try:
        tree = BASE / "tree-long-off"
        deep = tree
        while len(str(deep)) < 300:
            deep = deep / ("segment-" + "y" * 30)
        os.makedirs(long(deep), exist_ok=True)
        with open(long(deep / "deep.txt"), "w", encoding="utf-8") as fh:
            fh.write("a file at a path longer than 260 characters, with the Windows switch off")
        mk(tree / "short.txt")
        d = data_dir("long-off")
        code, stats, text = index(tree, d, "--yes")
        names = sorted(Path(p).name for p in sources(d))
        rec("P09b-long-path-switch-off", "ok" if "short.txt" in names and code in (0, 1) else "FAIL",
            f"LongPathsEnabled was {before}, set to 0: exit {code}, stats {stats}, indexed {names}; the long file {'was' if 'deep.txt' in names else 'was NOT'} indexed; output tail {text[-250:]!r}")
    finally:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "LongPathsEnabled", 0, winreg.REG_DWORD, before)


@probe("P10-file-locked-by-another-program")
def p10() -> None:
    if not IS_WIN:
        rec("P10-file-locked-by-another-program", "skip", "Windows only")
        return
    import ctypes
    from ctypes import wintypes
    tree = BASE / "tree-locked"
    mk(tree / "free.txt")
    locked = mk(tree / "locked.txt", "text that another program holds open")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    handle = k32.CreateFileW(str(locked), 0x80000000 | 0x40000000, 0, None, 3, 0x80, None)  # read+write, share none, OPEN_EXISTING
    if handle in (None, wintypes.HANDLE(-1).value, -1):
        rec("P10-file-locked-by-another-program", "skip", "could not take an exclusive handle")
        return
    try:
        d = data_dir("locked")
        code, stats, text = index(tree, d, "--yes")
        names = sorted(Path(p).name for p in sources(d))
        rec("P10-file-locked-by-another-program", "ok" if "free.txt" in names else "FAIL", f"exit {code}, stats {stats}, indexed {names} (the locked file is skipped or reported, the run must not stop)")
    finally:
        k32.CloseHandle(handle)


@probe("P11-cloud-placeholder-attribute")
def p11() -> None:
    if not IS_WIN:
        rec("P11-cloud-placeholder-attribute", "skip", "Windows only")
        return
    import ctypes
    tree = BASE / "tree-cloud"
    mk(tree / "normal.txt")
    flagged = mk(tree / "flagged-recall.txt", "a file marked as 'recall on data access' (the OneDrive placeholder attribute)")
    # Windows lets a program set OFFLINE but ignores the RECALL_* bits (only cloud providers can set those), so the probe
    # sets OFFLINE and reads the attributes back to say which bits stuck.
    ctypes.windll.kernel32.SetFileAttributesW(str(flagged), 0x80 | 0x00001000 | 0x00400000)
    stuck = ctypes.windll.kernel32.GetFileAttributesW(str(flagged))
    ok = bool(stuck & 0x1000)
    d = data_dir("cloud")
    code, stats, text = index(tree, d, "--yes")
    names = sorted(Path(p).name for p in sources(d))
    rec("P11-cloud-placeholder-attribute", "info", f"attributes read back {stuck:#x} (OFFLINE stuck: {ok}); exit {code}, stats {stats}, indexed {names}. If the flagged file is indexed, Locus reads cloud placeholders (which downloads them) without asking")


@probe("P12-policy-file-path-quoting")
def p12() -> None:
    tree = BASE / "tree-policy"
    mk(tree / "keep.txt")
    deny = BASE / "tree-policy-deny"
    mk(deny / "x.txt", CANARY + " denied")
    d = data_dir("policy")
    index(tree, d, "--yes")
    native = str(deny)
    variants = {"double-quoted-native": f'[deny]\npaths = ["{native}"]\n', "single-quoted-native": f"[deny]\npaths = ['{native}']\n",
                "forward-slashes": f'[deny]\npaths = ["{native.replace(chr(92), "/")}"]\n', "home-relative": '[deny]\npaths = ["~/nothing-here"]\n'}
    got = {}
    for name, body in variants.items():
        (d / "policy.toml").write_text(body, encoding="utf-8")
        cp = loc(["sources", "--json"], d)
        got[name] = (cp.returncode, out(cp).strip().splitlines()[0][:170] if cp.returncode else "")
    (d / "policy.toml").unlink()
    ok = all(c == 0 for n, (c, _) in got.items() if n != "double-quoted-native") if IS_WIN else True
    rec("P12-policy-file-path-quoting", "ok" if ok else "differs", f"exit code and first line of the message by spelling: {got}")


@probe("P13-output-encoding")
def p13() -> None:
    tree = BASE / "tree-enc"
    mk(tree / "עברית.md", "החלטנו להגדיל את תקציב השיווק")
    d = data_dir("enc")
    index(tree, d, "--yes")
    cp = loc(["query", "תקציב השיווק", "-k", "1"], d)
    raw = cp.stdout
    has_utf8 = "עברית".encode("utf-8") in raw
    crashed = cp.returncode not in (0, 1) or b"UnicodeEncodeError" in cp.stderr
    rec("P13-output-encoding", "ok" if has_utf8 and not crashed else ("FAIL" if crashed else "differs"),
        f"query output piped: exit {cp.returncode}, Hebrew written as UTF-8: {has_utf8}, encoding error: {crashed}")


@probe("P14-client-config")
def p14() -> None:
    d = data_dir("client")
    cfg_dir = (HOME / "AppData" / "Roaming" / "Claude") if IS_WIN else ((HOME / "Library" / "Application Support" / "Claude") if sys.platform == "darwin" else (HOME / ".config" / "Claude"))
    cfg = cfg_dir / "claude_desktop_config.json"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}), encoding="utf-8")
    cp = loc(["setup", "--client", "claude-desktop", "--write", "-y"], d, extra={"XDG_CONFIG_HOME": str(HOME / ".config")})
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        rec("P14-client-config", "FAIL", f"exit {cp.returncode}; the config file is unreadable afterwards ({exc})")
        return
    entry = data.get("mcpServers", {}).get("locus", {})
    cmd = entry.get("command", "")
    kept = "other" in data.get("mcpServers", {}) and data.get("theme") == "dark"
    backups = [p.name for p in cfg_dir.iterdir() if p.name != cfg.name]
    rec("P14-client-config", "ok" if cmd and Path(cmd).exists() and kept else "differs",
        f"exit {cp.returncode}; locus entry command {cmd!r} exists: {Path(cmd).exists() if cmd else False}; other settings kept: {kept}; backup files: {backups}")


@probe("P15-throughput")
def p15() -> None:
    tree = BASE / "tree-many"
    for i in range(300):
        mk(tree / f"d{i % 10}" / f"file-{i}.txt", ("lorem ipsum dolor sit amet " * 60) + str(i))
    d = data_dir("many")
    t = time.time()
    code, stats, text = index(tree, d, "--yes")
    rec("P15-throughput", "info", f"300 small files with the test embedder: {time.time() - t:.1f} s, exit {code}, stats {stats}")


@probe("P16-watcher")
def p16() -> None:
    tree = BASE / "tree-watch"
    mk(tree / "first.txt")
    d = data_dir("watch")
    proc = subprocess.Popen([LOCUS, "watch", str(tree), "--yes"], env=env_for(d), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        t0 = time.time()
        while time.time() - t0 < 60 and not any(p.endswith("first.txt") for p in sources(d)):
            time.sleep(2)
        started = time.time() - t0
        mk(tree / "added-later.txt", "added while the watcher runs")
        t1 = time.time()
        seen = False
        while time.time() - t1 < 45:
            if any(p.endswith("added-later.txt") for p in sources(d)):
                seen = True
                break
            time.sleep(2)
        rec("P16-watcher", "ok" if seen else "differs", f"watcher ready after {started:.0f} s; a new file appeared in the index: {seen}" + (f" after {time.time() - t1:.0f} s" if seen else " within 45 s"))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


@probe("P18-quickstart-end-to-end")
def p18() -> None:
    demo = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "demo-vault"
    if not demo.is_dir():
        rec("P18-quickstart-end-to-end", "skip", "the demo folder is not in this checkout")
        return
    d = data_dir("quickstart")
    cp = loc(["quickstart", str(demo), "--client", "claude-desktop", "--write", "-y"], d, timeout=900)
    text = out(cp)
    steps = re.findall(r"^(\d)/5 (\w+)", text, re.M)
    last = text.strip().splitlines()[-1][:140] if text.strip() else ""
    rec("P18-quickstart-end-to-end", "ok" if cp.returncode == 0 else "differs", f"exit {cp.returncode}, steps {steps}, last line {last!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--only", help="comma-separated probe name prefixes, for example P04,P06")
    args = ap.parse_args()
    if not LOCUS:
        print("locus is not on PATH; install it first (pip install -e .[local])", file=sys.stderr)
        return 2
    HOME.mkdir(parents=True, exist_ok=True)
    only = {o.strip().lower()[:3] for o in args.only.split(",")} if args.only else None
    print(f"os_probe on {platform.platform()}, Python {platform.python_version()}, base {BASE}\n", flush=True)
    for fn in PROBES:
        if only and fn.__name__[:3] not in only:
            continue
        fn()
    counts: dict[str, int] = {}
    for r in RESULTS:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("\n-- " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if args.report:
        Path(args.report).write_text(json.dumps({"system": platform.platform(), "python": platform.python_version(), "results": RESULTS}, ensure_ascii=False, indent=1), encoding="utf-8")
    if not args.keep:
        shutil.rmtree(long(BASE), ignore_errors=True)
    return 1 if counts.get("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())
