#!/usr/bin/env python3
"""Apply the pip-audit allowlist to a pip-audit JSON report.

    pip-audit -r requirements.txt --no-deps --disable-pip --format json -o report.json
    python scripts/pip_audit_allowlist.py --report report.json --allowlist .github/pip-audit-allowlist.toml

Exit 0 when every finding is covered by a valid allowlist entry. Exit 1 when

  * the allowlist itself is invalid (an entry without a reason, without a date, with an unparsable date, or whose
    expiry date has passed), or
  * the report holds a finding that no valid entry covers.

An entry that is expired or invalid never suppresses anything: the finding comes back. Entries are matched on the
advisory id or on any of its aliases (a PYSEC, GHSA or CVE id), and on the package name (PEP 503 normalised: case,
hyphen, underscore and dot are equivalent) when the entry names one.

Allowlist format (TOML), one table per accepted advisory:

    [[allow]]
    id = "CVE-2026-00000"
    package = "example"            # optional
    reason = "why this is accepted and what would change that"
    expires = "2027-01-31"         # ISO date; the entry stops working the day after

Standard library only (Python 3.11+).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MIN_REASON_CHARS = 20


def normalize_name(name: str) -> str:
    """PEP 503 normalisation: runs of `-`, `_` and `.` become one `-`, and case is ignored."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


@dataclass(frozen=True)
class Entry:
    id: str
    package: str
    reason: str
    expires: date | None


def parse_allowlist(text: str) -> tuple[list[Entry], list[str]]:
    """Parse the TOML text. Returns (entries, problems); problems are format errors, not expiry."""
    problems: list[str] = []
    entries: list[Entry] = []
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return [], [f"allowlist is not valid TOML: {exc}"]
    raw = data.get("allow", [])
    if not isinstance(raw, list):
        return [], ["`allow` must be an array of tables ([[allow]])"]
    for index, item in enumerate(raw, start=1):
        label = f"entry {index}"
        if not isinstance(item, dict):
            problems.append(f"{label}: not a table")
            continue
        advisory = str(item.get("id", "")).strip()
        if advisory:
            label = f"entry {index} ({advisory})"
        else:
            problems.append(f"{label}: missing `id`")
        reason = str(item.get("reason", "")).strip()
        if len(reason) < MIN_REASON_CHARS:
            problems.append(f"{label}: missing or too short `reason` (at least {MIN_REASON_CHARS} characters)")
        expires = _parse_date(item.get("expires"))
        if expires is None:
            problems.append(f"{label}: missing or unparsable `expires` (use an ISO date, YYYY-MM-DD)")
        entries.append(Entry(advisory, normalize_name(str(item.get("package", ""))), reason, expires))
    return entries, problems


def _parse_date(value: object) -> date | None:
    if isinstance(value, date):  # TOML dates arrive as datetime.date
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def expired_problems(entries: list[Entry], today: date) -> list[str]:
    return [
        f"entry ({e.id}): expired on {e.expires.isoformat()} (today is {today.isoformat()}); "
        "renew it with a new reason and date, or remove it"
        for e in entries
        if e.expires is not None and e.expires < today
    ]


def active(entries: list[Entry], today: date) -> list[Entry]:
    """Entries that may suppress a finding: an id, a reason, and an expiry date that has not passed."""
    return [
        e
        for e in entries
        if e.id and len(e.reason) >= MIN_REASON_CHARS and e.expires is not None and e.expires >= today
    ]


def findings(report: dict) -> list[tuple[str, str, str, set[str]]]:
    """(package, version, advisory id, every id it is known by) for each vulnerability in a pip-audit JSON report."""
    out = []
    for dep in report.get("dependencies", []):
        for vuln in dep.get("vulns", []) or []:
            ids = {vuln["id"], *vuln.get("aliases", [])}
            out.append((dep["name"], dep.get("version", "?"), vuln["id"], ids))
    return out


def uncovered(report: dict, entries: list[Entry], today: date) -> list[tuple[str, str, str]]:
    live = active(entries, today)
    result = []
    for package, version, advisory, ids in findings(report):
        covered = any(e.id in ids and (not e.package or e.package == normalize_name(package)) for e in live)
        if not covered and (package, version, advisory) not in result:
            result.append((package, version, advisory))
    return result


def check(report: dict, allowlist_text: str, today: date) -> tuple[list[str], list[str]]:
    """Returns (failures, notes). An empty failure list means the audit passes."""
    entries, problems = parse_allowlist(allowlist_text)
    problems += expired_problems(entries, today)
    failures = [f"allowlist: {p}" for p in problems]
    failures += [f"unallowed: {p} {v} {a}" for p, v, a in uncovered(report, entries, today)]
    seen_ids = set().union(*(ids for *_, ids in findings(report))) if findings(report) else set()
    notes = [
        f"allowlist entry {e.id} matches no finding in this report (stale?)" for e in entries if e.id not in seen_ids
    ]
    return failures, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report", required=True, type=Path, help="pip-audit --format json output")
    parser.add_argument("--allowlist", required=True, type=Path)
    parser.add_argument("--today", help="override today's date (YYYY-MM-DD); for tests")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.today) if args.today else date.today()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    failures, notes = check(report, args.allowlist.read_text(encoding="utf-8"), today)
    total = len(findings(report))
    for note in notes:
        print(f"note: {note}")
    for failure in failures:
        print(f"FAIL: {failure}")
    print(f"pip-audit allowlist: {total} finding(s) in report, {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
