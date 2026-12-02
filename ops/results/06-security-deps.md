# 06-security-deps: security pack part 2 (dependency advisories, SBOM, licences)

Item 06-security-deps, 2026-12-02. Files are under `docs/security/`; how each was
produced, with exact commands and tool versions, is `docs/security/README.md`.

## What was done

- `pip-audit.md` and raw JSON: pip-audit 2.10.1 on the lock (174 pins, two files because `uv.lock` holds numpy, scipy
  and networkx twice) and on an installed `.[dev,local,relay]` environment built with `uv sync --frozen` (Python 3.11.18).
- SBOMs (CycloneDX 1.5): `sbom.cdx.json` (whole lock, every extra, 174 components, with licence and
  `locus:installed-with` per component), `sbom-default.cdx.json` (default install, 101), `sbom-installed.cdx.json`
  (independent, from the installed environment with `cyclonedx-py environment`, 110).
- `licences.md` and `licences.json`: every lock entry's licence as published, flags, and the model weights (licence from
  the Hub API, size, source, when downloaded, not redistributed).
- `exceptions/chromadb.md`: the note `.semgrep/locus.yml` already refers to and that did not exist.
- `build_inventory.py`: derives pin files, enriched SBOM and licence table from `uv.lock`.

## Real output

```
$ pip-audit -r lock-pins-1.txt --no-deps --disable-pip -f json -o pip-audit-lock-1.json
Found 5 known vulnerabilities in 1 package          (exit 1; 171 dependencies audited)
$ pip-audit -r lock-pins-2.txt --no-deps --disable-pip -f json -o pip-audit-lock-2.json
                                                    (exit 0; 3 dependencies audited, no vulnerabilities)
$ pip-audit --path <installed>/lib/python3.11/site-packages -f json -o pip-audit-installed.json
Found 5 known vulnerabilities in 1 package          (exit 1; 111 dependencies audited, none skipped)
```

All findings: chromadb 1.5.9 (default install). 5 entries = 4 distinct vulnerabilities (PYSEC-2026-311 is listed twice):
CVE-2026-45829 (critical), CVE-2026-45833 (critical), CVE-2026-45830 (high), CVE-2026-45831 (high); severities from the
GitHub advisory database records. No fixed version exists (`last_affected` 1.5.9 is also the newest release on PyPI).

Cross-checks:

```
lock audit pairs 174, sbom components 174, unique 174, equal True, symmetric difference: set()
installed audit 111 (incl. the project itself), installed sbom 110; the only difference is locusfiles 0.2.0rc3
installed packages all in sbom.cdx.json: True
default install: 101 components from uv export, 101 tagged "default" by build_inventory.py
sbom.cdx.json, sbom-default.cdx.json, sbom-installed.cdx.json: valid against CycloneDX 1.5 (JsonStrictValidator)
pip-licenses 6.0.0 on the installed environment: 111 rows, UNKNOWN only for py_rust_stemmers (resolved by reading its wheel's licence file: MIT)
```

Licence flags over the 174 lock entries: 154 none, 4 weak copyleft (MPL-2.0: certifi, orjson, tqdm, pathspec), 15
proprietary (NVIDIA CUDA runtime packages, only through the `local-torch` extra), 1 unknown (`cuda-toolkit` 13.2.2, a
meta-package). No GPL, AGPL, SSPL, EUPL or non-commercial licence text.

Repository checks run in this worktree before pushing:
ruff check, ruff format --check, `scripts/gates.py check`, `pytest tests/hardening tests/test_cited_tests_exist.py
tests/test_public_claims.py tests/test_licence.py tests/test_chroma_embedded_only.py`. No source or test file was
changed; `gates/baseline.json` was not touched. Output:

```
ruff check src tests            -> All checks passed!
ruff format --check src tests   -> 207 files already formatted
scripts/gates.py check          -> PASS (tests-not-removed: 1330 tests present, 0 not in the baseline yet)
pytest (the five paths above)   -> 88 passed in 1.98s
```

## Acceptance

| Requirement | Result |
|---|---|
| pip-audit exit code and counts | Lock: exit 1 and 0 (two files), 5 findings in 1 package = 4 distinct vulnerabilities; installed: exit 1, same 5. |
| Each advisory explained | 4 of 4 (package, version, id and aliases, fixed version, reachability, exposure, action with expiry date 2027-03-01). |
| SBOM component count vs the audit's package list | 174 = 174 pairs, set equality (lock); installed 110 = 110 third-party of the 111 audited. |
| The repository's 4 default-branch vulnerabilities (2 critical, 2 high) | Consistent by count, package and severity only; the advisory-to-alert mapping is not confirmed because the alert list could not be read (403). |

## Not verified

- The mapping to the repository's own Dependabot alerts (the endpoint returned HTTP 403 for this session): matched by
  count, package and severity only.
- No second advisory source: `api.osv.dev` was refused (HTTP 403); the GitHub REST advisory endpoint also.
- Whether a tampered local `~/.locus/chroma` could make the embedded client load an attacker-chosen embedding function
  (not examined). "No listener" was checked on Linux with one client only.
- The text of NVIDIA's licence terms (the 15 proprietary entries) and of any licence beyond what the packages' metadata
  state; the licences of the model weights' training data (the e5 card lists datasets such as MS MARCO and Reddit;
  whether they restrict use of the weights was not examined).
- Model revisions are not pinned in `src/`; the downloaded files can change when the Hub repository changes.
- The licence strings are text matches over published metadata, not legal advice. Advisory data is live: results hold
  for 2026-12-02.
- No allowlist for these advisories is in this tree; one is proposed in a separate change and was not run here.
  `pip-audit.md` carries the four ids, the reason and the proposed review date 2027-03-01.
- Platform coverage: the installed audit and the installed SBOM are Linux x86-64, Python 3.11 only.
- The reachability script `docs/security/check_chroma_embedded.py` was run once in one environment (Linux, Python
  3.11.18, chromadb 1.5.9). The original "no listening socket" observation was made by hand and is not the same run
  as the committed script's.
- The regeneration test (see below) covers one platform and one day; it does not show the same output on another
  platform or after the advisory data changes.

## Review fixes (2026-12-02)

1. Wording aimed at one kind of reader in `pip-audit.md` and `licences.md`: FIXED. Now "a reviewer or downstream
   user" and "anyone relying on the weights commercially".
2. References to a file and branch names that exist only elsewhere (the allowlist on another working branch, the
   base branch name): FIXED. `pip-audit.md` now says an allowlist for these advisories is proposed in a separate
   change and is not in this tree, and carries the four CVE ids, the reason and the 2027-03-01 date itself. Branch
   names removed from `pip-audit.md` and from this file.
3. "Accounted for" for the repository's 4 alerts: FIXED. Qualified in `pip-audit.md` and in the Acceptance table:
   count and severity are consistent; the advisory-to-alert mapping is not confirmed (Dependabot endpoint 403).
4. "Produced on ... from uv.lock as committed" with untested regeneration steps: FIXED by running them. In a fresh copy
   of the tree: `build_inventory.py pins`, both `pip-audit` runs, `uv sync --frozen --python 3.11 --extra dev --extra
   local --extra relay`, the installed audit, both `uv export` SBOMs plus `build_inventory.py sbom`, `cyclonedx-py
   environment` plus `compact`, and `build_inventory.py tables`. Result: `licences.md`, `licences.json` and
   `pip-audit-lock-2.json` byte-identical; the other five generated files equal as parsed JSON after ignoring the SBOM
   `serialNumber` and `metadata.timestamp` and the order of each advisory's `aliases` list. `README.md` now states
   this and its limits. Its example commands no longer use fixed scratch paths (they use `mktemp -d`).
5. "No listening socket" and "trust_remote_code absent from the installed package" were hand evidence: FIXED.
   Committed as `docs/security/check_chroma_embedded.py` (output on 2026-12-02: all three checks "ok"; 3 to 4 socket
   descriptors, none TCP/UDP; the detection was confirmed on a deliberate loopback listener). `pip-audit.md` says
   the original observation was manual and the script is a re-run.
6. Why PYSEC-2026-311 appears twice: FIXED. Verified in PyPI's JSON for `chromadb/1.5.9` (8 records, a GHSA and a
   PYSEC record per vulnerability; only `GHSA-f4j7-r4q5-qw2c` lists the PYSEC id as an alias) and in pip-audit 2.10.1's
   source (PYSEC-named results are kept without merging in a first pass; the three other GHSA records are named by
   CVE and merged in a second pass). The reviewer's "GHSA and PYSEC records of the same vulnerability" is right; the
   incomplete part was why only this one shows twice, now explained in `pip-audit.md`.
7. One-line SBOM and JSON files (diffs unreviewable): NOT FIXED, deliberate and already disclosed in `README.md`
   (it keeps each regeneration to one changed line per file and the commits under the 300-line limit);
   `python3 -m json.tool FILE` reads one.
