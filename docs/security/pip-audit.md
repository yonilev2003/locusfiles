# Dependency advisories (pip-audit)

Run on 2026-12-02 against the dependency lock (`uv.lock`) and against an installed environment
(`.[dev,local,relay]` on Python 3.11.18). Tools and exact commands: `README.md`. Raw output:
`pip-audit-lock-1.json`, `pip-audit-lock-2.json` and `pip-audit-installed.json` (pip-audit's own JSON, unedited).

## Result

| Run | Packages audited | pip-audit exit code | pip-audit's summary line |
|---|---|---|---|
| Lock, file 1 (171 pins) | 171 | 1 | "Found 5 known vulnerabilities in 1 package" |
| Lock, file 2 (3 pins) | 3 | 0 | no vulnerabilities |
| Installed `.[dev,local,relay]` | 111 (110 third-party plus the project itself, `locusfiles 0.2.0rc3`) | 1 | "Found 5 known vulnerabilities in 1 package" |

The lock is audited as two files because `uv.lock` holds `numpy`, `scipy` and `networkx` twice (one version for
Python below 3.12, one for 3.12 and above) and pip-audit refuses a duplicate name in one requirements file. Together
the two files are the 174 `name==version` pairs of the lock: the same 174 pairs as the 174 components of
`sbom.cdx.json` (checked as set equality, nothing missing either way). No package was skipped by pip-audit.

All findings are in one package: **chromadb 1.5.9**, in the default install. They are **4 distinct vulnerabilities**.
pip-audit prints 5 entries because it lists PYSEC-2026-311 twice. Checked on 2026-12-02 against PyPI's JSON for
`chromadb/1.5.9` (`https://pypi.org/pypi/chromadb/1.5.9/json`, field `vulnerabilities`): it returns 8 records, a GHSA
record and a PYSEC record for each of the 4 vulnerabilities, with no fixed version in any of them. Each PYSEC record
lists its CVE and its GHSA id as aliases. Of the four GHSA records, only `GHSA-f4j7-r4q5-qw2c` also lists the PYSEC id
as an alias (the other three list only their CVE). pip-audit 2.10.1 (`pip_audit/_service/interface.py` and
`_audit.py`) names each record by its PYSEC id when it has one, keeps every PYSEC-named record in a first pass
without merging them, and only merges the remaining records by shared alias in a second pass. So the GHSA-f4j7
record is named PYSEC-2026-311 and kept next to the real PYSEC-2026-311 record (the same vulnerability twice); the
other three GHSA records are named by their CVE, are merged into their PYSEC record in the second pass, and
show once. The duplicate is therefore an artefact of how pip-audit combines the two records, not a fifth
vulnerability. The other 173 lock entries (170 packages besides chromadb's one) have no
known advisory in the service pip-audit queried. No advisory has a fixed version.

## The four advisories

Severity, CVSS and affected ranges are from the GitHub advisory database records
(`github/advisory-database`, `advisories/github-reviewed/2026/...`), read on 2026-12-02. pip-audit itself reports
no severity and no fix version.

| CVE | GHSA | PYSEC | Severity (GitHub) | CVSS | Weakness | Affected range (GitHub) | Fixed version |
|---|---|---|---|---|---|---|---|
| CVE-2026-45829 | GHSA-f4j7-r4q5-qw2c | PYSEC-2026-311 | **Critical** | v3.1 `AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H`; v4.0 `AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:H/SI:H/SA:H/E:P` | CWE-502, CWE-94 | 1.0.0 through 1.5.9 | none |
| CVE-2026-45833 | GHSA-36p7-vc44-83pf | PYSEC-2026-3814 | **Critical** | v4.0 `AV:N/AC:L/AT:N/PR:L/UI:N/VC:H/VI:H/VA:H/SC:H/SI:H/SA:H` | CWE-94 | 0.4.17 through 1.5.9 | none |
| CVE-2026-45830 | GHSA-2wm9-hf6c-p5cr | PYSEC-2026-3813 | **High** | v3.1 `AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`; v4.0 `AV:N/AC:L/AT:P/PR:L/UI:N/VC:H/VI:H/VA:N/SC:H/SI:H/SA:N` | CWE-266, CWE-639 | 0.4.17 through 1.5.9 | none |
| CVE-2026-45831 | GHSA-xph7-9rjv-w5fr | PYSEC-2026-3815 | **High** | v3.1 `AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`; v4.0 `AV:N/AC:L/AT:P/PR:L/UI:N/VC:H/VI:H/VA:N/SC:H/SI:H/SA:N` | CWE-863 | 0.5.0 through 1.5.9 | none |

"Fixed version: none" means: the advisory records name no first-patched version and give `last_affected: 1.5.9`;
chromadb 1.5.9 (uploaded 2026-05-05) is also the newest release on PyPI (checked 2026-12-02). `pyproject.toml`
pins `chromadb>=1.5,<1.6`, so there is nothing in range to upgrade to, and no later release exists. The GitHub
records for CVE-2026-45830 and CVE-2026-45831 point at an upstream pull request
(`chroma-core/chroma` #7602); its state was not checked.

### What each advisory is

1. **CVE-2026-45829 (critical).** Per the advisory: a pre-authentication code injection in the ChromaDB HTTP
   server; an unauthenticated attacker sends a malicious model repository with `trust_remote_code` set to the
   collection-creation endpoint (`/api/v2/tenants/{tenant}/databases/{db}/collections`) and runs code on the
   server.
2. **CVE-2026-45833 (critical).** Same class, behind authentication: a user holding the `UPDATE_COLLECTION`
   permission can do the same through the collection-update endpoint of the HTTP server.
3. **CVE-2026-45830 (high).** Missing tenant isolation in the HTTP server: any authenticated user can read, write,
   update or delete data in any tenant's collection.
4. **CVE-2026-45831 (high).** `SimpleRBACAuthorizationProvider`, the server's role-based authorisation provider,
   checks that a user holds a permission but not which tenant, database or collection it applies to, so
   cross-tenant actions pass.

### Is the vulnerable code reachable from Locus

No. Evidence, each item checked on 2026-12-02 against this tree:

- All four describe the **ChromaDB server** (HTTP endpoints, tenants, its RBAC provider). Locus runs Chroma
  **embedded**: the only place `src/` uses chromadb is `src/locus/ingest/store.py`, which calls
  `chromadb.PersistentClient(path=..., settings=Settings(anonymized_telemetry=False))` (line 153). `src/` has no
  `HttpClient`, `AsyncHttpClient`, `CloudClient`, import of `chromadb.server`, `chromadb.app` or `chromadb.cli`,
  `chroma run`, or `chroma_api_impl` setting; `src/locus/cli.py` line 861 only imports the module to check that it
  is installed. The `uvicorn` servers in `src/locus/mcp_server.py` and `src/locus/api.py` serve Locus's own
  endpoints, not Chroma's.
- The invariant is enforced in CI on the base branch: Semgrep rule `locus-chroma-embedded-only`
  (`.semgrep/locus.yml`, blocking) and `tests/test_chroma_embedded_only.py`.
- Runtime check, committed as `docs/security/check_chroma_embedded.py` (run it with the Python of an environment
  that has chromadb installed; Linux only, it reads `/proc`). It opens a `PersistentClient` in a throwaway
  directory, creates a collection, adds one vector, then matches the process's socket descriptors against
  `/proc/net/tcp`, `tcp6`, `udp` and `udp6`. Re-run on 2026-12-02 in the installed `.[dev,local,relay]`
  environment (Python 3.11.18, chromadb 1.5.9): 3 to 4 socket descriptors held (it varied between runs), none of
  them a TCP or UDP socket (no listener, no connection); the script's detection was confirmed on a deliberate
  loopback listener. That shows the embedded client opens no network endpoint on this platform and version; it
  does not show it for other platforms. The first version of this result was a one-off manual observation; the
  committed script is a re-run of the same idea, not that original run.
- `trust_remote_code` is not set anywhere in `src/`, and the string does not occur in the text files of the
  installed chromadb Python package either (same script, check 1; the script's check 2 repeats the `src/` search).
  The mechanism in advisories 1 and 2 needs the server endpoint to receive attacker input, which an embedded
  client does not expose.
- Locus passes its own vectors to Chroma (`embeddings=` on add, `query_embeddings=` on query), so no Chroma
  embedding function runs on user data.

### Exposure for a local-first tool

For a person who installs Locus: none from these four, because there is no Chroma server process to connect to,
no port, no tenant or authorisation layer, and the index is a directory the same user already owns
(`~/.locus/chroma`). The residual case is someone who can already write to that directory, who can read or
alter the index directly without any of these flaws. For a reviewer or downstream user: the vulnerable code is present in
the installed package (it is a transitive part of every default install and shows in every dependency scanner),
so the finding is reported and accepted, not absent; the acceptance depends on Locus never running Chroma in
server mode, which is why the CI guard exists. Not determined: whether a tampered `~/.locus/chroma` could make the
embedded client load an attacker-chosen embedding-function configuration (a local-write case, outside the stated
threat model; not examined).

### Recommended action (all four)

**Accept, with a guard and an expiry date.** Reason: no fixed release exists; the code path is not reachable
because Locus uses the embedded client only; a CI rule and a test keep it that way. Expiry (review) date:
**2027-03-01**. An allowlist for these advisories, with the same four CVE ids (CVE-2026-45829, CVE-2026-45830,
CVE-2026-45831, CVE-2026-45833), the same reason (the HTTP-server code path is not reachable from the embedded
client) and that expiry date, is proposed in a separate change; it is **not** in this tree, so nothing here
suppresses these findings and a plain pip-audit run keeps reporting them. This document is the evidence that
change relies on. The date is a review date, not a prediction of when a fix appears. Review sooner if any of
these happens: a chromadb release newer than 1.5.9 appears (a re-run of the commands in `README.md` will show
it), the Semgrep rule is weakened or removed, or Locus adds any mode
that starts a Chroma server. Upgrading is not available; pinning does not help (the whole 1.5 series up to
1.5.9 is affected); replacing the vector store is the only structural remedy (a `lancedb` extra exists in `pyproject.toml`) and is
out of scope for this pack.

## The repository's 4 default-branch vulnerabilities

The repository page reported 4 vulnerabilities on the default branch: 2 critical and 2 high. These results
are consistent with them by count, package and severity: 4 distinct vulnerabilities, all in chromadb, 2 critical
(CVE-2026-45829, CVE-2026-45833) and 2 high (CVE-2026-45830, CVE-2026-45831). The alert list itself was **not**
readable from this session (the Dependabot alerts endpoint of the repository returned HTTP 403, "Resource not
accessible by integration"), so the advisory-to-alert mapping is **not confirmed**: it rests on the matching count and severities, not on the
alert numbers or the manifest each alert names. If the page shows a different set, this file does not explain it.

## What could not be determined

- A second advisory source: pip-audit was run with its default service (PyPI's JSON API, which carries the PyPA
  advisory database). The OSV API (`api.osv.dev`) was refused by the session's network policy (HTTP 403), so no
  cross-check against OSV was made directly (the PyPI service itself cites OSV as its source).
- The GitHub Dependabot alert list for the repository (above).
- Whether a fixed chromadb exists on a branch or in a pull request upstream (only PyPI releases were checked).
- Packages that pip-audit cannot match: none were skipped, but advisories published after 2026-12-02 are not
  covered. Transitive packages outside Python (the native libraries inside wheels such as pypdfium2's PDFium,
  onnxruntime, or chromadb's Rust bindings) are covered only to the extent the PyPI advisory data names them.
- The lock was audited for all platforms and Python versions it covers; the installed audit is one platform
  (Linux x86-64, Python 3.11.18) and excludes the `local-torch`, `lancedb`, `voyage` and `openai` extras, which
  the lock audit does cover.
