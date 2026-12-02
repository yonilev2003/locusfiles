# Accepted exception: chromadb 1.5.9 advisories (SEC-022)

| | |
|---|---|
| Package | chromadb 1.5.9 (default install; latest release on PyPI on 2026-12-02) |
| Advisories | CVE-2026-45829 (critical), CVE-2026-45833 (critical), CVE-2026-45830 (high), CVE-2026-45831 (high) |
| Fixed version | none; the advisory records say 1.5.9 is the last affected version |
| Why accepted | The advisories concern ChromaDB's HTTP server (endpoints, tenants, its RBAC provider). Locus uses only the embedded `PersistentClient` and opens no Chroma server, so the vulnerable code path is not reachable. |
| Guard | Semgrep rule `locus-chroma-embedded-only` (`.semgrep/locus.yml`, blocking in CI) and `tests/test_chroma_embedded_only.py` fail on any HTTP or cloud client, server import or `chroma run`. |
| Review by | 2027-03-01, or earlier when a chromadb release newer than 1.5.9 appears, the rule is changed, or Locus adds any mode that starts a Chroma server. |

Details, the per-advisory explanation and the evidence: `../pip-audit.md`.
