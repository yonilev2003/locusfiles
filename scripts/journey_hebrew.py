#!/usr/bin/env python3
"""A Hebrew vault and the journey steps that use it (standard library only).

What a Hebrew-speaking person's folder really holds, in one place: Hebrew file, folder and data-folder names with
spaces; CRLF line ends (Windows editors); UTF-8 with a byte-order mark (Notepad, Excel exports); UTF-16 with and
without a byte-order mark (PowerShell redirection, "Unicode" saves, some exports); and cp1255, the Hebrew Windows
"ANSI" code page (old text files and Word exports). Every file carries one fact that no other file has, and a
question that only that file answers, so "the right file came first" and "the text arrived as it was written" are
both checkable.

`build(root)` writes the vault. `run_steps(...)` indexes it into a Hebrew-named data folder and asks it questions the
way a person and an MCP client do: the command line in text mode and as JSON, then `locus serve` over stdio with raw
newline-delimited JSON-RPC (Hebrew sent as UTF-8, not as \\u escapes). It runs in two places with the same code:

  * scripts/user_journey.py, against the real embedding model and an installed `locus` (the per-OS journey);
  * tests/test_hebrew_vault.py, against the offline test embedder, so the steps themselves are tested on every push.

The caller decides the environment. The journey strips PYTHONIOENCODING and PYTHONUTF8, so a Windows console code
page or a cp1252 pipe is what the commands really get; the test sets PYTHONIOENCODING=cp1252 to stand in for it.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

VAULT_NAME = "ספריית בדיקה עם רווחים"  # "a test library with spaces"
DATA_NAME = "נתונים של לוקוס"  # "Locus data"
HIT_HEAD = re.compile(r"^## (\d+)\. (.+?)  \(chunk (\d+)", re.MULTILINE)  # the header of a markdown search hit
REQUIRED_TOOLS = {"locus_search", "locus_list_sources", "locus_read_file"}


@dataclass(frozen=True)
class Item:
    """One file of the vault: where it goes, how its bytes are written, what it says, and the question it answers."""

    relpath: str  # forward slashes, relative to the vault folder
    encoding: str  # utf-8 | utf-16-le | cp1255
    bom: bool
    newline: str  # "\n" or "\r\n"
    text: str  # what it says, written with "\n" line ends
    query: str  # a question only this file answers
    marker: str  # a phrase from the file that the answer must carry, exactly as written
    variant: str  # what the file is there to prove

    @property
    def name(self) -> str:
        return self.relpath.rsplit("/", 1)[-1]

    def encoded(self) -> bytes:
        body = self.text.replace("\n", self.newline)
        if self.encoding == "utf-8":
            return (b"\xef\xbb\xbf" if self.bom else b"") + body.encode("utf-8")
        if self.encoding == "utf-16-le":
            return (b"\xff\xfe" if self.bom else b"") + body.encode("utf-16-le")
        return body.encode(self.encoding)


ITEMS: tuple[Item, ...] = (
    Item(
        "תקציב-אוריון.md", "utf-8", False, "\n",
        "# תקציב ההשקה של אוריון\n\n"
        'אישור התקציב הסופי להשקת אוריון נחתם ב-3 במרץ. הסכום שאושר הוא 48,000 ש"ח.\n\n'
        "הסכום כולל הפקת סרטון הסבר, קמפיין ממומן ושלושה אירועי היכרות עם לקוחות.\n",
        "מתי נחתם אישור התקציב של אוריון", "נחתם ב-3 במרץ", "Hebrew file name, UTF-8, LF",
    ),
    Item(
        "סיכום-פגישת-מוצר.txt", "utf-8", False, "\r\n",
        "סיכום פגישת צוות המוצר\n\n"
        "הוחלט להקדים את שחרור הגרסה החדשה לשבוע השני של אפריל. נועה אחראית על בדיקות הקבלה, "
        "ודניאל על התיעוד למשתמשים.\n\n"
        "פעולה פתוחה: לתאם עם התמיכה מי עונה ללקוחות בימי השחרור.\n",
        "מי אחראית על בדיקות הקבלה לפני שחרור הגרסה", "נועה אחראית על בדיקות הקבלה", "CRLF line ends",
    ),
    Item(
        "הסכם-שכירות.md", "utf-8", True, "\n",
        "# הסכם שכירות לדירה ברחוב הרצל\n\n"
        'דמי השכירות החודשיים הם 6,400 ש"ח. כל צד רשאי לסיים את ההסכם בהודעה מוקדמת של 60 יום בכתב.\n\n'
        "הפיקדון הוא שלושה חודשי שכירות ויוחזר בתוך 14 יום מפינוי הדירה.\n",
        "כמה ימי הודעה מוקדמת בהסכם השכירות לדירה ברחוב הרצל", "הודעה מוקדמת של 60 יום", "UTF-8 with a byte-order mark",
    ),
    Item(
        "יומן-אימונים.txt", "utf-16-le", True, "\r\n",
        "יומן אימונים לשבוע הראשון של דצמבר\n\n"
        "ביום שלישי רצתי עשרה קילומטרים בפארק הירקון בקצב נוח. ביום חמישי שחיתי ארבעים דקות בבריכה.\n\n"
        "מטרה לשבוע הבא: להגיע לשנים עשר קילומטרים בלי לעצור.\n",
        "כמה קילומטרים רצתי ביום שלישי בפארק", "רצתי עשרה קילומטרים",
        "UTF-16 little-endian with a byte-order mark, CRLF",
    ),
    Item(
        "רשימת-קניות.txt", "utf-16-le", False, "\n",
        "רשימת קניות לארוחת שבת\n\n"
        "חלות, יין אדום, ארבעה לימונים, פטרוזיליה ושני קילו עגבניות לסלט. לא לשכוח נרות ומפית לשולחן.\n\n"
        "את הדגים מזמינים ביום חמישי בבוקר מהדגים של אברהם.\n",
        "איזה פירות וירקות ברשימת הקניות לארוחת שבת", "ארבעה לימונים", "UTF-16 little-endian with no byte-order mark",
    ),
    Item(
        "פתקים-ישנים.txt", "cp1255", False, "\r\n",
        "פתקים מהמחשב הישן\n\n"
        "המפתח הרזרבי של הדירה נמצא אצל השכנה מקומה שנייה. מספר הלקוח בחברת החשמל הוא 2207.\n\n"
        "את הטלפון של הנגר צריך לחפש בדף הכתום שעל המקרר.\n",
        "אצל מי נמצא המפתח הרזרבי של הדירה", "המפתח הרזרבי של הדירה", "cp1255 (Hebrew Windows code page), CRLF",
    ),
    Item(
        "Q4 תכנית עבודה.md", "utf-8", False, "\n",
        "# תכנית עבודה לרבעון הרביעי\n\n"
        "שלוש משימות מרכזיות: להשיק את האתר החדש, לסגור שלושה לקוחות פיילוט ולהכין את הדוח השנתי.\n",
        "מה שלוש המשימות המרכזיות ברבעון הרביעי", "לסגור שלושה לקוחות פיילוט",
        "Latin and Hebrew in one file name, spaces",
    ),
    Item(
        "תיקיית משנה/נספח א - ספקים.md", "utf-8", False, "\n",
        "# נספח א: ספקים מאושרים\n\n"
        "רשימת הספקים המאושרים לשנת 2027: מדפיס אורנים, חברת ההסעות הצפון ושירות הקייטרינג של מרים.\n",
        "מי הספקים המאושרים לשנת 2027", "מדפיס אורנים", "Hebrew sub-folder, spaces and a hyphen in the name",
    ),
    Item(
        "English notes/venue shortlist.md", "utf-8", False, "\n",
        "# Venue shortlist\n\n"
        "We shortlisted the harbour warehouse for the offsite. The deposit of 1,200 dollars is due on 14 January.\n",
        "when is the venue deposit due", "deposit of 1,200 dollars", "English file in an English-named sub-folder",
    ),
)  # fmt: skip


def build(root: Path) -> list[Path]:
    """Write the vault under *root* (created) and return the path of each item, in ITEMS order."""
    paths = []
    for item in ITEMS:
        path = root.joinpath(*item.relpath.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(item.encoded())
        paths.append(path)
    return paths


class RawMcp:
    """`locus serve` over stdio, spoken to as a client does: newline-delimited JSON-RPC, Hebrew as raw UTF-8."""

    def __init__(self, cmd: list[str], env: dict[str, str]) -> None:
        self.proc = subprocess.Popen(
            cmd + ["serve"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )  # fmt: skip
        self.lines: queue.Queue[str] = queue.Queue()
        self.seen: list[str] = []
        self._id = 0
        threading.Thread(target=lambda: [self.lines.put(x) for x in self.proc.stdout], daemon=True).start()

    def send(self, message: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict | None = None, wait: float = 120.0) -> dict | None:
        self._id += 1
        want = self._id
        self.send({"jsonrpc": "2.0", "id": want, "method": method, "params": params or {}})
        end = time.time() + wait
        while time.time() < end:
            try:
                raw = self.lines.get(timeout=0.5)
            except queue.Empty:
                if self.proc.poll() is not None:
                    return None
                continue
            self.seen.append(raw)
            try:
                obj = json.loads(raw)
            except ValueError:
                return {"_not_json": raw}
            if obj.get("id") == want:
                return obj
        return None

    def tool(self, name: str, arguments: dict, wait: float = 120.0) -> str:
        """The text a tool call returned ('' when nothing came back; 'ERROR: ...' for a protocol error)."""
        reply = self.request("tools/call", {"name": name, "arguments": arguments}, wait)
        if not reply or "result" not in reply:
            return "ERROR: " + json.dumps(reply, ensure_ascii=False)[:300]
        return "".join(c.get("text", "") for c in reply["result"].get("content", []) if c.get("type") == "text")

    def start(self) -> bool:
        reply = self.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "hebrew-journey", "version": "1"},
            },
        )
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return bool(reply and "result" in reply)

    def close(self) -> None:
        try:
            assert self.proc.stdin is not None
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            self.proc.kill()


def _run(cmd: list[str], env: dict[str, str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, env=env, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL,
    )  # fmt: skip


Record = Callable[[str, bool, str, float], bool]


def run_steps(cmd: list[str], env: dict[str, str], work: Path, record: Record, timeout: int = 900) -> list[Path]:
    """Index the vault into a Hebrew-named data folder and question it. *cmd* is the `locus` command (a list, so the
    test can use `python -c ...`), *env* the whole environment of every child (LOCUS_EMBEDDER and the rest, set by the
    caller), *record(name, ok, detail, started)* takes each result. Returns the vault paths of the items."""
    vault = work / VAULT_NAME
    paths = build(vault)
    env = dict(env, LOCUS_DATA_DIR=str(work / DATA_NAME))
    first, english = ITEMS[0], ITEMS[-1]

    t = time.time()
    r = _run(cmd + ["index", str(vault)], env, timeout)
    out = r.stdout + r.stderr
    counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", out.strip().splitlines()[-1] if out.strip() else "")}
    ok = r.returncode == 0 and counts.get("indexed") == len(ITEMS) and counts.get("errors") == 0
    record(
        "hebrew: index the vault into a Hebrew-named data folder", ok,
        f"{len(ITEMS)} files expected; {out.strip().splitlines()[-1] if out.strip() else '(no output)'}", t,
    )  # fmt: skip
    if not ok:
        return paths

    t = time.time()
    r = _run(cmd + ["query", first.query, "-k", "3"], env, 300)
    record(
        "hebrew: ask in Hebrew, text mode, piped stdout",
        r.returncode == 0 and first.name in r.stdout and first.marker in r.stdout,
        f"exit {r.returncode}" + ("" if r.returncode == 0 else f": {r.stderr.strip()[-150:]}"), t,
    )  # fmt: skip
    t = time.time()
    r = _run(cmd + ["query", english.query, "-k", "3"], env, 300)
    record(
        "hebrew: ask in English, text mode, piped stdout",
        r.returncode == 0 and english.name in r.stdout and english.marker in r.stdout,
        f"exit {r.returncode}" + ("" if r.returncode == 0 else f": {r.stderr.strip()[-150:]}"), t,
    )  # fmt: skip
    t = time.time()
    r = _run(cmd + ["query", first.query, "-k", "3", "--json"], env, 300)
    try:
        hits = json.loads(r.stdout)["results"]
        ok = bool(hits) and hits[0]["path"].endswith(first.name) and first.marker in hits[0]["text"]
        detail = f"{len(hits)} hits; first {Path(hits[0]['path']).name if hits else '-'}"
    except Exception as exc:  # noqa: BLE001
        ok, detail = False, f"{type(exc).__name__}: {r.stdout[:100]!r}"
    record("hebrew: ask as JSON, the right Hebrew file first", ok, detail, t)

    t = time.time()
    mcp = RawMcp(cmd, env)
    try:
        started = mcp.start()
        names = {x["name"] for x in ((mcp.request("tools/list") or {}).get("result") or {}).get("tools", [])}
        record("hebrew: mcp initialize, tools listed", started and REQUIRED_TOOLS <= names, f"got {sorted(names)}", t)
        t = time.time()
        wrong, garbled, indexed_paths = [], [], {}
        for item in ITEMS:
            text = mcp.tool("locus_search", {"query": item.query})
            head = HIT_HEAD.search(text)
            hit_path = head.group(2) if head else ""
            indexed_paths[item.relpath] = hit_path
            if not hit_path.endswith(item.name):
                wrong.append(item.name)
            if item.marker not in text or "�" in text:
                garbled.append(item.name)
        record(
            "hebrew: mcp search puts each file first", not wrong,
            f"{len(ITEMS) - len(wrong)} of {len(ITEMS)}" + (f"; wrong: {', '.join(wrong)}" if wrong else ""), t,
        )  # fmt: skip
        record(
            "hebrew: mcp chunk text arrives intact (UTF-8, no U+FFFD)", not garbled,
            f"{len(ITEMS) - len(garbled)} of {len(ITEMS)}" + (f"; changed: {', '.join(garbled)}" if garbled else ""), t,
        )  # fmt: skip
        t = time.time()
        listed = mcp.tool("locus_list_sources", {})
        missing = [i.name for i in ITEMS if i.name not in listed]
        record("hebrew: mcp list_sources names every Hebrew file", not missing, ", ".join(missing) or "all listed", t)
        t = time.time()
        unread = []
        for item in ITEMS:
            path = indexed_paths.get(item.relpath)
            body = mcp.tool("locus_read_file", {"path": path}) if path else ""
            if item.marker not in body or "�" in body:
                unread.append(item.name)
        record(
            "hebrew: mcp read_file returns each file as written", not unread,
            f"{len(ITEMS) - len(unread)} of {len(ITEMS)}" + (f"; changed: {', '.join(unread)}" if unread else ""), t,
        )  # fmt: skip
        t = time.time()
        sub = next(i for i in ITEMS if "/" in i.relpath and not i.relpath.startswith("English"))
        folder = str(Path(indexed_paths[sub.relpath]).parent)
        scoped = mcp.tool("locus_search", {"query": sub.query, "path_prefix": folder})
        heads = [m.group(2) for m in HIT_HEAD.finditer(scoped)]
        inside = bool(heads) and all(h.startswith(folder) for h in heads) and sub.marker in scoped
        record(
            "hebrew: mcp path_prefix names a Hebrew folder", inside, f"{len(heads)} hits under {Path(folder).name}", t
        )
        bad = [x for x in mcp.seen if not x.lstrip().startswith("{")]
        detail = f"{len(mcp.seen)} lines" if not bad else bad[0][:100]
        record("hebrew: mcp stdout carries only protocol", not bad, detail, t)
    finally:
        mcp.close()
    return paths


def clean_env(env: dict[str, str]) -> dict[str, str]:
    """*env* without the variables that would hide an encoding defect: what a Windows pipe really has."""
    return {k: v for k, v in env.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONLEGACYWINDOWSSTDIO")}


if __name__ == "__main__":  # a vault to look at: python scripts/journey_hebrew.py OUTDIR
    import sys

    target = Path(sys.argv[1] if len(sys.argv) > 1 else VAULT_NAME)
    for written in build(target):
        print(os.fspath(written))
