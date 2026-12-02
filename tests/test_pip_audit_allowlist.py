"""The pip-audit allowlist: every entry has a reason and an expiry date, an expired entry fails, and the script that
applies it suppresses only what a valid entry covers. Offline: no pip-audit run, no network."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / ".github" / "pip-audit-allowlist.toml"

_spec = importlib.util.spec_from_file_location("pip_audit_allowlist", ROOT / "scripts" / "pip_audit_allowlist.py")
assert _spec and _spec.loader
audit = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = audit  # a dataclass resolves its module through sys.modules
_spec.loader.exec_module(audit)

TODAY = date(2026, 12, 2)
REASON = "No fixed release exists; the affected component is not reachable in this configuration."

GOOD = f"""
[[allow]]
id = "CVE-2026-0001"
package = "examplepkg"
reason = "{REASON}"
expires = "2027-01-31"
"""

REPORT = {
    "dependencies": [
        {"name": "examplepkg", "version": "1.0", "vulns": [{"id": "PYSEC-1", "aliases": ["CVE-2026-0001"]}]},
        {"name": "other", "version": "2.0", "vulns": []},
    ]
}


def test_valid_entry_passes_and_covers_the_finding_through_its_alias():
    entries, problems = audit.parse_allowlist(GOOD)
    assert problems == []
    assert audit.expired_problems(entries, TODAY) == []
    failures, _ = audit.check(REPORT, GOOD, TODAY)
    assert failures == []


def test_entry_without_a_reason_fails():
    text = GOOD.replace(f'reason = "{REASON}"\n', "")
    _, problems = audit.parse_allowlist(text)
    assert any("reason" in p for p in problems)
    failures, _ = audit.check(REPORT, text, TODAY)
    assert failures, "an entry with no reason must fail the audit, and must not suppress the finding"
    assert any(f.startswith("unallowed:") for f in failures)


def test_entry_without_or_with_a_bad_expiry_date_fails():
    for text in (GOOD.replace('expires = "2027-01-31"\n', ""), GOOD.replace("2027-01-31", "next spring")):
        _, problems = audit.parse_allowlist(text)
        assert any("expires" in p for p in problems)


def test_expired_entry_fails_and_stops_suppressing():
    expired = GOOD.replace("2027-01-31", "2026-12-01")
    entries, problems = audit.parse_allowlist(expired)
    assert problems == []
    assert audit.expired_problems(entries, TODAY)
    failures, _ = audit.check(REPORT, expired, TODAY)
    assert any("expired" in f for f in failures)
    assert any(f.startswith("unallowed:") for f in failures)


def test_expiry_day_itself_is_still_valid():
    on_the_day = GOOD.replace("2027-01-31", TODAY.isoformat())
    failures, _ = audit.check(REPORT, on_the_day, TODAY)
    assert failures == []


def test_a_finding_no_entry_covers_fails_and_the_package_must_match():
    other = {"dependencies": [{"name": "newpkg", "version": "3", "vulns": [{"id": "GHSA-x", "aliases": []}]}]}
    failures, _ = audit.check(other, GOOD, TODAY)
    assert failures == ["unallowed: newpkg 3 GHSA-x"]
    wrong_pkg = {"dependencies": [{"name": "newpkg", "version": "3", "vulns": [{"id": "CVE-2026-0001"}]}]}
    failures, _ = audit.check(wrong_pkg, GOOD, TODAY)
    assert failures == ["unallowed: newpkg 3 CVE-2026-0001"]


def test_main_exit_codes(tmp_path):
    report = tmp_path / "report.json"
    allow = tmp_path / "allow.toml"
    report.write_text(json.dumps(REPORT), encoding="utf-8")
    allow.write_text(GOOD, encoding="utf-8")
    base = ["--report", str(report), "--allowlist", str(allow)]
    assert audit.main([*base, "--today", "2026-12-02"]) == 0
    assert audit.main([*base, "--today", "2027-02-01"]) == 1  # the entry expired on 2027-01-31


def test_package_names_are_matched_after_pep_503_normalisation():
    for spelling in ("Example_Pkg", "example.pkg", "EXAMPLE--pkg", "example-pkg"):
        allow = GOOD.replace('package = "examplepkg"', f'package = "{spelling}"')
        report = {
            "dependencies": [{"name": "example-pkg", "version": "1", "vulns": [{"id": "CVE-2026-0001"}]}],
        }
        failures, _ = audit.check(report, allow, TODAY)
        assert failures == [], spelling
    # the report may use another spelling than the entry, too
    report = {"dependencies": [{"name": "Example_Pkg", "version": "1", "vulns": [{"id": "CVE-2026-0001"}]}]}
    failures, _ = audit.check(report, GOOD.replace("examplepkg", "example-pkg"), TODAY)
    assert failures == []
    # a different package is still not covered
    report = {"dependencies": [{"name": "examplepkg2", "version": "1", "vulns": [{"id": "CVE-2026-0001"}]}]}
    failures, _ = audit.check(report, GOOD.replace("examplepkg", "example-pkg"), TODAY)
    assert failures == ["unallowed: examplepkg2 1 CVE-2026-0001"]


def test_the_real_allowlist_is_well_formed():
    """Structure only, and independent of today's date, so this blocking test cannot start failing because time
    passed. Expiry is enforced where it belongs: scripts/pip_audit_allowlist.py in the pip-audit-lock job of
    .github/workflows/supply-chain.yml (which also runs weekly), covered by the injected-date tests above."""
    text = ALLOWLIST.read_text(encoding="utf-8")
    entries, problems = audit.parse_allowlist(text)
    assert entries, "the allowlist file has no entries"
    assert problems == []  # a reason of at least MIN_REASON_CHARS and a parseable ISO expiry date on every entry
    for entry in entries:
        assert entry.id
        assert len(entry.reason) >= audit.MIN_REASON_CHARS
        assert isinstance(entry.expires, date)
