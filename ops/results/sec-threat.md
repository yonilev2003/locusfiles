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
- `docs/security/data-flow.md`: a Mermaid flowchart in a fenced block that draws every flow of the table (1 to 8 and A to K), the same flows as a plain table (8 numbered
  flows plus A to K = 19 rows), and a per-mode summary table (6 rows), so it reads without rendering.

Rows written: 61 STRIDE rows; the totals of 88 table data rows in `threat-model.md` and 25 in `data-flow.md` were counted by hand and are approximate (header and separator lines make a mechanical count differ by one or two).

## Citations

Method. `scripts/check_citations.py` (standard library only, committed in this branch) reads a Markdown file and
extracts two kinds of citation with two regular expressions, `LINE_RE` and `TEST_RE` in the script:

- `LINE_RE`: a path ending in `.py`, `.md`, `.toml`, `.json`, `.yml`, `.yaml`, `.sh`, `.csv`, `.ts` or `.txt`, then
  `:` and a comma list of lines or ranges (`src/locus/config.py:296`, `...:190-207`, `...:109-131,521-602`). Each number
  or range in the list is one citation. A bare file name (`config.py:285`) is accepted only when exactly one file of
  that name exists.
- `TEST_RE`: `tests/<path>.py::name`, plus a following `::name` in the same cell, read against the same test file.

It then checks that the file exists, that every cited line is between 1 and the file's line count, and that the
test `def` exists. It does not read the line, so it cannot say whether a line supports its claim; that was done by
a person and is described below. Run it from a clean checkout:

```text
$ python scripts/check_citations.py docs/security/threat-model.md docs/security/data-flow.md
docs/security/threat-model.md: 352 lines, 216 unique line citations, 116 unique test citations, 0 failing
docs/security/data-flow.md: 133 lines, 43 unique line citations, 1 unique test citations, 0 failing
all files together: 232 unique line citations, 117 unique test citations
```

The first version of this file said 223 line citations and 63 test citations, from a script that was not committed.
Those numbers are withdrawn. The review recounted 215 with a similar expression; the committed script finds 232
unique line citations over the two documents (the documents also changed in the review fixes, which added a few). The
older 63 counted only the fully spelled `tests/<file>.py::<name>` form; the script also reads the `::name` continuations
inside one table cell, which is why its test count is 117.

| Count | Value |
|---|---|
| Unique line citations over both documents (script output above) | 232, 0 failing |
| Unique test citations over both documents (script output above) | 117, 0 failing (the `def` exists in the named file) |
| Cited lines read against the claim by a person | The first version's 223 were printed and read; the lines added or changed in the review fixes (F1, F4, the two mcp_server.py account-tool ranges and the Supabase line) were opened and read again. The unchanged remainder was not read a second time. |
| Corrected after reading (first version) | 5 wrong line numbers (the read of an indexed file, the second confinement check, the consent-screen constants, the stdio branch, the PDF comment) and 2 wrong cited targets (the collection-mismatch row and the shared-helper test row) |
| Test bodies opened and read | `test_untrusted_labels.py::test_server_instructions_say_files_are_untrusted_and_stay_inside_the_budget`, `test_estimator.py::test_iter_files_reports_every_exclusion_reason`, the assertions of `test_shared_embedder.py::test_a_long_data_dir_gets_a_short_private_socket_folder_and_a_working_helper` (lines 436-444), lines 309-311 of `test_remote_http.py`. The other test citations were matched by file and function name only; their bodies were not read. |

Not every cited test body was read, and the documents say "tested by" only where the test name states the behaviour.

## Commands and their real output

Import check: pytest is configured with `pythonpath = ["src"]`, and the editable install of the tool environment points
at another checkout, so the code under test was confirmed to be this branch's `src/locus/__init__.py` from inside pytest
(path not reproduced here).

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

Reproductions of findings (each run from the checkout with `PYTHONPATH=src`; loopback servers for F5, no external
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
Result: passed for the stated method. `scripts/check_citations.py` resolves every line citation and every test citation in
both documents (232 line and 117 test citations, 0 failing, see "Citations"); the 223 and 63 of the first version are
withdrawn. The first rendering is plain Markdown; the Mermaid block was not
rendered by any tool here (see Not verified).

## Findings (details and exact lines are in `docs/security/threat-model.md`, section 8)

| ID | One line | Reproduced? |
|---|---|---|
| F1 | `LOCUS_RELAY_URL`, `LOCUS_MCP_RELAY_TOKEN_URL`, `LOCUS_MCP_RELAY_SUPABASE_URL` and `LOCUS_SUPPORT_ACCOUNT_STATUS_URL` (`src/locus/config.py:293,295,296,299`) skip the https rule that `src/locus/config.py:190-207` enforces for `LOCUS_API_BASE`; the account key and chunk text would go to an `http://` host (the Supabase one gets the public key and the short-lived relay token, not the account key) | Yes (first and Supabase overrides) |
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

- The Mermaid diagram was syntax-checked with the Mermaid 10.9.1 parser under Node (`mermaid.parse` returned true) but was not rendered to an image, so its layout and legibility were not seen. The table beneath it carries the same 19 flows (1 to 8, A to K).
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
- The Supabase override in F1 (`LOCUS_MCP_RELAY_SUPABASE_URL`): that an `http://` value is accepted was reproduced;
  whether the realtime client then connects over plain `ws://` was not tried.
- The body of `locus_diagnose_connection`: its "never contains API key values" statement is the tool's own
  description; the body was not read line by line.
- `scripts/check_citations.py` proves that a cited line exists, not that it supports the claim. The claim-to-line
  reading was done by hand for the first version and again only for the lines changed in the review fixes.
- The row totals (88 and 25 data rows) are hand counts and approximate; the STRIDE total of 61 and the per-boundary
  splits were confirmed by the reviewer.

## Review fixes (2026-12-02)

| Problem | Status | Evidence |
|---|---|---|
| Sandbox path printed in this file | FIXED | The block now says the import was confirmed from inside pytest and prints no path. A search of this branch's tracked text for temporary-directory, scratch-folder and home-directory paths finds nothing this branch introduced (older hits in tests and a script are not from this branch). |
| Citation script not in the repository; 223 vs 215; placeholders look like citations | FIXED | `scripts/check_citations.py` committed (stdlib only, runs from a clean checkout); its real output and regexes are in "Citations"; the 223 and 63 figures are withdrawn and replaced by the script's numbers (232 line, 117 test citations over both documents, 0 failing). The placeholders `src/locus/file.py:LINE` and `tests/file.py` are gone from the documents and this file; the script run over this file reports 0 failing. |
| Diagram omits I and K and draws J unlabelled; sentence says "the same flows" | FIXED | The Mermaid block now draws I (feedback to a browser and GitHub), J (a local program to `locus api`, labelled J) and K (audit line written to the audit log); the sentence under it says the diagram draws every flow of the table, 1 to 8 and A to K. The block parses under the Mermaid 10.9.1 parser; it was not rendered to an image. |
| F4 citations loose | FIXED | The relay path now cites `main()`'s relay branch (`src/locus/mcp_server.py:3269-3278`), `_relay_dispatch` (`:2283`) and its `list_tools` and `call_tool` branches (`:2295`, `:2302-2312`); B5.6 cites `:2302-2312`. The description of `locus_account_status` is cited (`:1265-1280`, body `:1308-1375`) next to `locus_diagnose_connection` (`:1467-1468`). The claim is worded as the tools' own statement. The F4 repro output was not re-run in this round. |
| F1 lists three overrides, omits the Supabase URL | FIXED | F1 now lists four, including `src/locus/config.py:296`; reproduced with `LOCUS_MCP_RELAY_SUPABASE_URL=http://evil.example` (accepted unchanged). What each override receives is stated: the Supabase URL gets the public key and the short-lived token, not the account key (`src/locus/mcp_server.py:3185`). B4.3 lists it too. |
| Local row of the mode table can be read as "nothing leaves" | FIXED | The row now says "Not to an embedding service" and that excerpts go to the chosen AI app and its model provider (7, 8); a sentence above the table says a "No" means not to that service. |
| Row counts only approximately confirmable | NOT FIXED, wording changed | A mechanical count depends on how header and separator lines are treated. This file now calls the 88 and 25 totals hand counts and approximate. The 61 STRIDE rows and per-boundary splits stand. |
| Eight assets, nine actors, seven boundaries not independently confirmed | NOT FIXED | Counts of IDs A1-A8, T1-T9, B1-B7 are in the document; no check beyond that was added, and nothing is claimed beyond the IDs. |
