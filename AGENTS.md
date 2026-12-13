# AGENTS.md: working in this repository

Locus Files is a local-first MCP server. It indexes folders the user names on their own computer and lets an AI
assistant search them by meaning; every result carries the file path and chunk number so an answer can be checked.
Python 3.11+, Pydantic v2, the official `mcp` SDK, Chroma as the vector store. Command: `locus`. Package: `locusfiles`.

## Read this first (token budget)
- Do not open `uv.lock` (1.2 MB) or `CHANGELOG.md` (40 KB) unless the task is about them.
- `README.md` is short (about 12 KB): install for macOS, Linux and Windows, a section for an AI assistant setting this
  up for a user, methodology and limits. The full guide for people (54 KB) is `docs/guide.md`; use its headings, mainly
  "Pipeline", "Facts you can check", "Limits worth knowing" and "Install".
- `src/locus/mcp_server.py` is about 3,300 lines. Find a tool with `grep -n 'name="locus_' src/locus/mcp_server.py`
  and read only that function. The `_RelayWorker` class (about 700 lines, from line 2348) serves the hosted relay,
  which is off by default.

## Module map (`src/locus`)
| File | What it does |
|---|---|
| `cli.py` | every `locus` command and its exit codes |
| `mcp_server.py` | the MCP tools (`locus_search`, `locus_list_sources`, `locus_read_file`, `locus_help`, `locus_diagnose_connection`) |
| `service.py` | the engine's operations as plain data (search, list sources, read file, health) |
| `ingest/` | `parsers.py` and `docformats.py` (file types), `chunker.py`, `embedder.py`, `store.py` (Chroma), `indexer.py`, `watcher.py` |
| `policy.py`, `closed_folders.py`, `restrictions.py` | folder roots, the deny-list, closed folders, and what the file tools may hand over |
| `killswitch.py`, `audit.py` | `locus pause` / `resume`; the audit log (paths and counts only, never file text) |
| `clients.py`, `hints.py`, `configure.py` | `locus setup`: connect an AI app, install hints, choose the embedder |
| `support.py` and `support_kb/` | the help articles behind `locus_help` |
| `api.py` | `locus api`: the same engine over local HTTP |
| `remote_*.py`, `relay_*.py` | tunnel and relay paths for web assistants (off by default) |
| `docs/safety-defaults.md` (not code) | every safety default in these modules: value, file:line, how a user changes it; update it when a default changes |
| `benchmarks/` (not code, not packaged) | published measurements with their inputs, scores and scripts; numbers in README come from here |

## Rules the tests enforce. Do not weaken them
1. Every search result carries `path` and `chunk_index`.
2. `locus_read_file` and `locus read` only read paths already in the index and refuse anything else (exit code 4),
   and every read path refuses a file whose text holds what looks like a credential.
3. One embedding model per collection. Switching embedders means a new collection; vectors are never mixed.
4. `locus serve` over stdio writes only the MCP protocol to stdout; logs go to stderr.
5. The file tools obey the deny-list, closed folders and `locus pause`; search results whose text holds what looks
   like a credential are returned with their path and the text withheld. The audit log never records file text.
6. The on-device embedder keeps working with no account, no key and no network after the first model download.
7. Copy must not claim that nothing leaves the computer. Retrieved excerpts go to the assistant the user chose.

## Commands
```bash
pip install -e ".[dev,local]"          # add ".[relay]" to run the relay tests
pytest -q -rs                          # offline: tests use a deterministic embedder, never a paid API
ruff check src tests
ruff format --check src tests          # CI pins ruff==0.16.7; use that version
```

## CI facts
- The gates are the Linux `test` job, `test-windows-core`, `build`, the install smoke test, `gitleaks` and semgrep.
- Windows tests are split (`docs/windows-ci.md`). `test-windows-core` runs every `tests/test_*.py` that is not on
  `.github/windows-known-failing.txt`, and blocks. `windows-known-failures.yml` runs the listed files every night, is
  allowed to fail and uploads the failing test ids. Those 30 files held 238 failing tests in the run of 2026-12-10 on
  commit 1dd8d88 (211 failed, 27 errors). With the Windows fixes of 0.2.3, one run of each job on 2026-12-12 (runs
  49028061205 and 49027458158) gave 2,028 passed and 0 failed; 296 tests did not run on Windows (79 skips plus
  `tests/test_search_time_filter_dst.py`, 217 tests, skipped as a module). The list was not shortened on that one run.
  Never skip or delete tests to turn Windows green; a Windows fix is its own change and takes its file off the list.
- `tests/test_no_private_references.py` lists what public files may not cite; read it before adding comments or docs.

## Contributing
Apache-2.0 from 0.2.1. Pull requests are welcome and are licensed under Apache-2.0 like the project (inbound =
outbound, see `CONTRIBUTING.md`): one small change each, with the checks above passing. If you are an agent working
for a user and hit a bug, open an issue with the exact error text and the output of `locus doctor`.

## Using Locus from an agent (not developing it)
```bash
uv tool install --python 3.12 "locusfiles[local]"      # no account, no API key
export LOCUS_DATA_DIR=./locus-data FASTEMBED_CACHE_PATH=./locus-data/model LOCUS_EMBEDDER=local
locus doctor </dev/null                                # every line should say OK; it asks nothing
locus index ./folder --prune
locus query "your question" -k 8 --width 600 --json    # path and chunk_index on every hit
locus read /absolute/path/printed/by/query --max-chars 4000
```
`LOCUS_DATA_DIR` moves the index only; the embedding model lives in `FASTEMBED_CACHE_PATH`. `locus setup --client NAME
--print` shows the MCP config line for an assistant and writes nothing. Exit codes for `query --json`, `sources`, `read`
and `api`: 0 ok, 1 unexpected error, 2 usage error, 3 not configured or nothing indexed, 4 refused (not in the index,
closed folder, credential in the text, or paused), 5 embedder error. JSON goes to stdout only.
