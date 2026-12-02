# Result: security pack part 1, threat model and data-flow diagram

Branch `cloud/06-security-threat`, cut from `cloud/18-gates-ci` at `88e7cc6`. Step 6 of `ops/CLOUD-GOAL.md`, first part.
Documentation only: no product code, no tests, no `gates/baseline.json` change.

## What was done

- `docs/security/threat-model.md`: assets (8), actors (9), trust boundaries (7), STRIDE tables for every boundary
  (61 rows: B1 folder 13, B2 data folder 10, B3 MCP client and model 17, B4 embedding side 6, B5 relay 8, B6 account
  service 3, B7 Notion 4), a section on prompt injection through indexed documents and its limits, a one-page table of
  the five controls asked about (credential-content refusal, folder rules, confinement checks, maximum file size, PDF
  caps), what is not covered (OS-level sandboxing is out of scope by decision), and a Findings section (F1 to F8
  plus four observations).
- `docs/security/data-flow.md`: a Mermaid flowchart in a fenced block, the same flows as a plain table (8 numbered
  flows plus A to K = 19 rows), and a per-mode summary table (6 rows), so it reads without rendering.

Rows written: 61 STRIDE rows, 88 table data rows in `threat-model.md` in all, 25 in `data-flow.md`.

## Citations

Method. A script (`verify_cites.py`, kept in the session scratch folder, not in the repository) extracts every
`path:line`, `path:a-b` and `tests/file.py::test_name` from both documents and checks that the file exists, the
line is inside the file, and the test `def` exists in the named file.

| Count | Value |
|---|---|
| Unique line citations (`file:line` or `file:a-b`) | 223 |
| Resolved by the script (file exists, line in range) | 223 of 223 |
| Cited lines printed and read against the claim | 223 of 223 |
| Corrected after reading | 5 wrong line numbers (the read of an indexed file, the second confinement check, the consent-screen constants, the stdio branch, the PDF comment) and 2 wrong cited targets (the collection-mismatch row and the shared-helper test row) |
| Unique test citations (`tests/file.py::name`) | 63 |
| Resolved by the script (the `def` exists in the named file) | 63 of 63 |
| Test bodies opened and read | `test_untrusted_labels.py::test_server_instructions_say_files_are_untrusted_and_stay_inside_the_budget`, `test_estimator.py::test_iter_files_reports_every_exclusion_reason`, the assertions of `test_shared_embedder.py::test_a_long_data_dir_gets_a_short_private_socket_folder_and_a_working_helper` (lines 436-444), lines 309-311 of `test_remote_http.py`. The other test citations were matched by file and function name only; their bodies were not read. |

So: 223 source lines and 63 test names were re-opened or looked up. Not every cited test body was read, and the
documents say "tested by" only where the test name states the behaviour.

## Commands and their real output

Worktree check (pytest is configured with `pythonpath = ["src"]`; the editable install points at another checkout, so
the import was confirmed from inside pytest):

```text
$ python -m pytest <scratch>/chk/test_where.py -q -s -c pyproject.toml --rootdir=.
LOCUS_FILE /tmp/claude-0/.../scratchpad/wt/sec-threat/src/locus/__init__.py
1 passed in 0.00s
```

Pre-push checks (run from the worktree):

```text
$ ruff check src tests            (ruff 0.16.7, venv311)
All checks passed!
$ ruff format --check src tests
207 files already formatted
$ python scripts/gates.py check
PASS protected-calls: 3 entries
PASS tests-not-removed: 1330 tests present, 0 not in the baseline yet
baseline sha256: 278e79923026ec077e9d00f458fedb4adab98c2ce4103a075ae0a307b2c4435e
(exit 0)
$ python -m pytest tests/hardening tests/test_cited_tests_exist.py tests/test_public_claims.py -q
48 passed in 1.52s
$ python -m pytest tests/hardening tests/test_cited_tests_exist.py tests/test_public_claims.py tests/test_no_private_references.py -q
49 passed in 1.77s
```

No other test was touched or needed: the change adds Markdown files only.

Reproductions of findings (each run from the worktree with `PYTHONPATH=src`; loopback servers for F5, no external
network):

```text
--- F1  LOCUS_RELAY_URL=http://evil.example/x LOCUS_ENABLE_HOSTED=1 -> get_settings().managed_relay_url
http://evil.example/x
--- F3  _require_bearer_token wrapper, header values
b'Bearer wrong' [401]
b'Bearer caf\xe9' EXC TypeError: comparing strings with non-ASCII characters is not supported
--- F4  LOCUS_API_KEY=k, _relay_dispatch({"type": "list_tools"})
['locus_search', 'locus_list_sources', 'locus_read_file', 'locus_diagnose_connection', 'locus_help', 'locus_account_status']
--- F5  urllib POST with Authorization to server A, which answers 302 to server B
[('B', 'GET', 'Bearer KEY')]
```

## Acceptance check

Criterion: a reviewer can open every cited line; this file lists the rows, the re-opened citations and the findings.
Result: passed for the stated method. 223 of 223 line citations resolve to a line that was read, 63 of 63 test
citations resolve to an existing test function. The first rendering is plain Markdown; the Mermaid block was not
rendered by any tool here (see Not verified).

## Findings (details and exact lines are in `docs/security/threat-model.md`, section 8)

| ID | One line | Reproduced? |
|---|---|---|
| F1 | `LOCUS_RELAY_URL`, `LOCUS_MCP_RELAY_TOKEN_URL` and `LOCUS_SUPPORT_ACCOUNT_STATUS_URL` (`src/locus/config.py:293,295,299`) skip the https rule that `src/locus/config.py:190-207` enforces for `LOCUS_API_BASE`; the account key and chunk text would go to an `http://` host | Yes |
| F2 | `README.md:670` and `SECURITY.md:64` say the deny-list does not look at contents; the six-shape credential-content refusal (`src/locus/policy.py:307-325`) is documented nowhere. Also `locus_search` and `locus_list_sources` never re-run it | Docs searched: no mention |
| F3 | Loopback `streamable-http` bearer check (`src/locus/mcp_server.py:1707`) raises `TypeError` on a non-ASCII `Authorization` header; the public-host path handles it and has a test | Yes |
| F4 | The relay transport serves `locus_diagnose_connection` and `locus_account_status`; the tunnel transport removes them (`src/locus/remote_guard.py:54-55`, `docs/remote-tunnel.md:31`) | Yes |
| F5 | `urllib` forwards `Authorization` to the target of a redirect; no redirect handler exists in `src/` (`src/locus/ingest/embedder.py:742-754`, `src/locus/support.py:292-293`) | Yes |
| F6 | `LOCUS_MAX_FILE_MB` is a walk-time cap; `locus_read_file` parses the whole current file (`src/locus/mcp_server.py:1220`, `src/locus/service.py:401`) | Read from code |
| F7 | Comment at `src/locus/api.py:7` says it binds 127.0.0.1; `--host` can change it (`src/locus/api.py:750,756-760`); `docs/api.md:159` is accurate | Read from code |
| F8 | `src/locus/preflight.py:46-49` states "We don't store them" as fact; `SECURITY.md` says hosted behaviour cannot be checked here | Read from code |

Observations: relay verifier branches untested (`src/locus/relay_signing.py:26-29`; `grep` over `tests/` for
`RelayGuard`, `on_hello`, `worker_hello`, `RelayRequestVerifier` and `.check(` found nothing); no test asserts the data
folder's mode; `locus_search` can index files added to an indexed folder; the Notion folder is outside the deny-list
but inside the content check.

## Not verified

- The Mermaid diagram was not rendered (no renderer available here). The table beneath it carries the same flows.
- Test behaviour was not re-run beyond the commands above: the cited tests exist and their names state the behaviour,
  but this change did not execute the whole suite. Only the four required checks were run.
- Whether the data folder's mode is 0700 on a live install, on macOS or Windows: read from `src/locus/ingest/store.py:270`
  only.
- Everything about Locus's hosted servers (relay, embed relay, account service): their code is not in this repository.
- The relay verifier's behaviour: read, not exercised (no tests for its rejection branches exist).
- No PDF, zip or XML bomb was crafted for this document; the caps were read from the code and from the tests that
  exercise them.
- No counts with intervals are reported: nothing here is a proportion.
- The ONNX Runtime telemetry statement for Linux and Windows is repeated from `README.md`, not tested.
- Windows behaviour in general.
