# Result: security pack part 3, telemetry per operating system and the no-egress report

Branch `cloud/06-security-telemetry`, cut from `cloud/18-gates-ci` at `88e7cc6`. Step 6 of `ops/CLOUD-GOAL.md`, third
part. Documentation only: no product code, no benchmark code, no tests changed, no `gates/baseline.json` change, no
README edit (the README differences are reported below and in `docs/security/telemetry.md` section 6, not fixed).

## What was done

- `docs/security/telemetry.md`: the plain answer on whether telemetry exists; 15 numbered network sites
  with file:line, when, what is sent, default state and how to turn each off; the third-party libraries with
  telemetry or identifiers; the identifiers and headers that exist; a statement-by-statement comparison with every
  statement of the README section "What leaves your computer" (56 rows); a per-OS table (macOS, Linux, Windows); a
  not-verified list.
- `docs/security/no-egress.md`: the B4 method (commands, three guards, three or four canaries depending on a proxy
  variable, model on disk, `HF_HUB_OFFLINE`), the exact committed results, a re-run, an extension run, and the
  not-checked list.
- `scripts/egress_extension_run.py` and its output `docs/security/egress-extension-run.txt` (added in the review
  fixes): the extension run, repeatable.

## Acceptance

1. **Number of network call sites found and cited: 15** in `src/` (13 requests made by Locus code or by an SDK or
   loader it calls, plus 2 browser launches). Counting rule: one site per distinct place in `src/` where a request is
   made or a browser is asked to make one; the two model-download routes, Voyage, OpenAI, the managed relay, the PyPI
   check, the account-status call, the reachability probe, the relay token call, the relay WebSocket, the two Notion
   calls, `doctor --remote` (counted once although it has a lookup, a handshake and requests), `feedback` and the
   Notion browser step. Split by default state, counted one way everywhere: **1** can occur in a default install with no
   option set (site 1, the ONNX route, only until the model is on disk); **1** is the same download on a route a person
   has to choose (site 2, not a default-install site); **2** are reachable by the AI assistant with no
   `LOCUS_ENABLE_HOSTED` (the account-status call needs a key set, the reachability probe does not); **11** need a
   switch or a command. 1 + 1 + 2 + 11 = 15. **Telemetry in Locus's own code: none found** (no analytics, crash
   reporting, usage counter, update ping or installation identifier; nothing in `src/` imports `requests`, `smtplib`
   or an analytics package). Third-party: ONNX Runtime and Hugging Face Hub telemetry are switched off by Locus;
   Chroma's is an empty stub in 1.5.9 and switched off.
2. **README "What leaves your computer", every statement compared (56): 34 confirmed, 7 incomplete, 1 contradicted,
   1 outdated, 13 not checkable** (`docs/security/telemetry.md` section 6, one row per statement with the evidence).
   - The one contradiction: "a key alone does not switch anything on": a key alone registers `locus_account_status`,
     and calling it sends the key with no `LOCUS_ENABLE_HOSTED` check; run here, tool listed and 1 connection
     attempted. The README's own account-status bullet states this correctly.
   - Incomplete (true, omits something): the "requests it can make are the ones below" sentence (`doctor --remote` and
     `feedback` are described elsewhere in the README); "one library has telemetry" (two more carry telemetry code,
     switched off); the hosted-switch sentence (it does not say the assistant tools of sites 7 and 8 are outside the
     flag: a wording gap, not a contradiction, the account-status bullet is accurate); the Hugging Face line (user-agent);
     "asks first" (the `doctor check` and `Locus connection check.` texts); the relay key-and-version sentence (httpx
     user-agent); the relay hello (`session_id`, `started_at`, `protocol`).
   - Outdated: ONNX Runtime on Linux "not run"; the behavioural test ran and passed on Linux here (files, not traffic).
   - Not checkable: past events, macOS and Windows statements, server behaviour, third-party tunnels and policies.
3. **Not-checked list:** `docs/security/no-egress.md` section 6 (14 items) and `docs/security/telemetry.md` section 9
   (10 items). The largest: native code inside libraries; the SDKs `voyageai`, `openai`, the Realtime client and
   `sentence-transformers` (not installed, not read); `locus watch`, `sync-notion`, the relay, `locus api`; PDF and Word
   parsing; the first model download; macOS and Windows (not run); packet-level behaviour.

Acceptance check passed: the three numbers above are stated, each claim has a file:line, the not-checked list exists.

## Commands and their real output

All from the worktree of this branch, with the engine imported from this worktree's `src` (a one-line check below).

```
$ PYTHONPATH=<worktree>/src python -c "import locus,sys;print(locus.__file__, locus.__version__)"
<worktree>/src/locus/__init__.py 0.2.0rc3
$ python -m pytest -q -s -c pyproject.toml --rootdir <worktree> <scratch>/t/test_where.py   (a throw-away test printing locus.__file__)
LOCUS_FILE <worktree>/src/locus/__init__.py
1 passed in 0.00s
```

B4 re-run, test embedder (about 55 s):

```
$ PYTHONPATH=<worktree>/src python bench/b4_no_egress.py --out <scratch>/b4-hash-rerun.json
python_guard: PASS
network_namespace: PASS
canaries caught as expected: True
local embedder, model missing, HF_HUB_OFFLINE unset: exit 2, tried: ['127.0.0.1:41357']
local embedder, model missing, HF_HUB_OFFLINE=1: exit 2, tried: nothing
wrote <scratch>/b4-hash-rerun.json
$ diff <scratch>/b4-hash-rerun.json bench/results/b4-no-egress.json
23c23
<     "127.0.0.1:41357"
---
>     "127.0.0.1:42255"
```

Only the proxy port differs. The committed result file was not overwritten.

Extension run (first made with throw-away scripts, now committed as `scripts/egress_extension_run.py` with its output
in `docs/security/egress-extension-run.txt`; it reuses `bench/b4_no_egress.py`'s helpers and the unchanged guard; test
embedder, Python guard; the block below is from the first run, the committed output is a second run with the same
counts):

```
index: exit 0, guard attempts 0 []
status: exit 0, guard attempts 0 []
status --json: exit 0, guard attempts 0 []
feedback --print: exit 0, guard attempts 0 []
setup --list: exit 0, guard attempts 0 []
license: exit 0, guard attempts 0 []
doctor (stdin not a terminal): exit 0, guard attempts 0 []

serve over stdio, waiting for each answer:
initialize: ok
tools/list: ['locus_search', 'locus_list_sources', 'locus_read_file', 'locus_diagnose_connection', 'locus_help']
locus_search: answered, 2168 chars, mentions a doc path: True
locus_diagnose_connection(check_remote=false): answered
locus_help: answered
guard attempts during the serve session: 0 []

key alone (dummy LOCUS_API_KEY, no LOCUS_ENABLE_HOSTED):
tools: ['locus_search', 'locus_list_sources', 'locus_read_file', 'locus_diagnose_connection', 'locus_help', 'locus_account_status']
guard attempts before any tool call: 0
guard attempts after calling locus_account_status: 1 [('connect', '127.0.0.1:41357')]   (the proxy; the call was refused by the guard)

no key, no LOCUS_ENABLE_HOSTED, locus_diagnose_connection(check_remote=true):
tools: ['locus_search', 'locus_list_sources', 'locus_read_file', 'locus_diagnose_connection', 'locus_help']
guard attempts before any tool call: 0
guard attempts after the call: 2 [('connect', '127.0.0.1:41357'), ('connect', '127.0.0.1:41357')]
```

(The first serve attempt, with all five requests piped at once and stdin closed, answered only the first two before the
server exited at end of input; the numbers above are from the second script, which waits for each answer. The
dummy key is not a real key and the guard refuses the connection, so no request was completed.)

Telemetry tests, Linux:

```
$ python -m pytest tests/test_ort_telemetry_off.py tests/test_telemetry_off.py -v -rs
... 11 passed, 0 skipped
(test_onnxruntime_leaves_no_telemetry_state_when_locus_is_imported_first PASSED
 test_importing_the_local_embedder_stack_leaves_no_telemetry_state PASSED)
```

Neither behavioural test skipped, which by their own design means a plain `import onnxruntime` created the device-ID
file and queue on this Linux machine (the control) and `import locus` first did not.

Library reads (installed copies in the scratch virtual environment; versions from `pip list`):

```
chromadb 1.5.9: chromadb/telemetry/product/posthog.py: class Posthog.capture(self, event): pass
chromadb 1.5.9: config.py:229 chroma_otel_collection_endpoint default "" ; otel exporter built only if granularity != none
fastembed 0.9.1: grep -rli telemetry fastembed -> no files
huggingface_hub 1.33.0: utils/_headers.py:176-189 user-agent; constants.py:244 HF_HUB_DISABLE_TELEMETRY; send_telemetry not called by fastembed
urllib default header on Python 3.13: [('User-agent', 'Python-urllib/3.13')]
```

Gates and style, exactly as CI:

```
$ ruff check src tests            -> All checks passed!
$ ruff format --check src tests   -> 207 files already formatted
$ python scripts/gates.py check
PASS protected-calls: 3 entries
PASS tests-not-removed: 1330 tests present, 0 not in the baseline yet
baseline sha256: 278e79923026ec077e9d00f458fedb4adab98c2ce4103a075ae0a307b2c4435e
$ python -m pytest tests/hardening tests/test_cited_tests_exist.py tests/test_public_claims.py \
      tests/test_no_private_references.py tests/test_telemetry_off.py tests/test_ort_telemetry_off.py \
      tests/test_bench_b4.py -q
68 passed in 5.25s
```

(I did not run the whole suite: only documentation changed.)

## Citations

A small script (in the session scratch folder, not in the repository) extracted every `file:line` or `file:a-b`
citation in `docs/security/telemetry.md` and printed the cited lines.

| Count | Value |
|---|---|
| Unique `src/locus` and `tests` line citations extracted from `telemetry.md` | 72 |
| In range (file exists, line inside the file) | 72 of 72 |
| Printed and read against the claim after the first draft | 72 of 72 |
| Wrong after reading, corrected | about 20 line numbers (for example the account-status call, the two reachability lines, the consent-screen lines, the warm-up lines, the payload line, the chmod line), and 1 content error (2 behavioural ORT tests, not 3) |
| Claims I had written and could not support, so removed | 2 (that a permission test and the watcher tests "ran here") |

Not covered by the script: citations of installed-library files (`huggingface_hub/...`, `chromadb/...`,
`fastembed/...`), which I read with `sed` and `grep` while researching and re-checked by line range; citations into
`bench/` in `no-egress.md`, which I read against `cat -n` output of `bench/b4_no_egress.py` and
`bench/egress_guard/sitecustomize.py` (counts and ranges match). Test files cited: `tests/test_telemetry_off.py`, `tests/test_ort_telemetry_off.py`, `tests/test_bench_b4.py`, and one test function name (`test_hugging_face_telemetry_is_forced_off_before_any_model_load`); all exist (also enforced by `tests/test_cited_tests_exist.py`, which passed).

## Not verified

- Anything on macOS or Windows. The OS table says "not run" and gives the code reading for each cell.
- Packet-level behaviour: no capture was made; everything is code reading, exit codes and the Python-level guard.
- Native code (ONNX Runtime, Chroma's Rust core, tokenizers, `pypdfium2`).
- The SDKs and clients for sites 3, 4 and 10: not installed here, not read.
- What the hosted servers keep or log (the code is not in this repository).
- The first model download on the wire (the model host was not reachable from where this ran), the CDN hosts, the
  exact user-agent (the form in the docs is from huggingface_hub's code, not from a request).
- The headers the Realtime WebSocket client adds (site 10); the httpx user-agent of site 9 was read from the installed
  httpx 0.29.0, not from a request.
- Whether B4 still passes end to end after the review fixes: the benchmark was not re-run (about 55 s); the committed
  JSON files were read.
- `locus watch`, `sync-notion`, the relay, `locus api` and `streamable-http` under any guard.
- Counts with intervals: the B4 results are zero-count pass/fail on one generated folder. 0 of 18 command runs
  attempted a connection (Wilson 95% interval 0% to 17.6%) in the real-model run and 0 of 12 (0% to 24.3%) in the
  test-embedder run; the runs are not independent draws and the intervals say only that the sample is small.
- No timing-sensitive test failed or was re-run.

## Review fixes (2026-12-02)

An independent review returned "accept with fixes" with 9 problems. Each, with its disposition:

1. **Site 9 omits the httpx `User-Agent`: FIXED.** Checked in the installed httpx: 0.29.0 sends `python-httpx/0.29.0`
   (`httpx.Client().headers["user-agent"]`). Added to the site 9 row and to section 5 of `telemetry.md`; row 35 of the
   section 6 table says the key-and-version sentence is incomplete for it. The WebSocket client's headers stay listed as
   not read (section 9).
2. **Contradiction #2 overstated: FIXED.** The README's account-status bullet is accurate; the gap is that the
   hosted-switch sentence does not mention the two assistant tools. Reclassified as Incomplete (row 8), not Contradicted.
   Item 6 (ONNX Linux "not run") is reclassified Outdated, not Contradicted. The counts that depended on it are changed
   in `telemetry.md` section 6, in this file (Acceptance 2) and nowhere else (checked by grep for "6 contradicted" and
   "8 confirmed"). Contradicted is now 1 of 56.
3. **Section 6 not a full line-by-line comparison: FIXED.** Rewritten as 56 rows, one per statement of the README
   section in order, each with Confirmed, Incomplete, Contradicted, Outdated or Not checkable and the line or reason.
   This adds the streamable-http bullet (rows 38 to 40), the Notion bullet (rows 41 to 49: plaintext Markdown, deny-list,
   deleted page), the Windows event-tracing statement (row 19) and "does not upload your raw files" (row 55). Reading
   the Notion code found the deny-list and deleted-page claims are accurate (`cli.py:608-616`, `notion_source.py:433-465`).
4. **B4 canary count depends on the environment: FIXED.** `no-egress.md` now says three canaries without a proxy
   variable and four with one (`bench/b4_no_egress.py:126-127`), that both committed runs had four, and that a repeat
   without a proxy variable does not exercise the proxy rule.
5. **Extension run not reproducible: FIXED.** The scripts are committed as `scripts/egress_extension_run.py` (one
   script, imports the benchmark file unchanged) with the output in `docs/security/egress-extension-run.txt`.
   `no-egress.md` section 5 refers to both, labels it one run, and section 1 words it that way. The script was run
   with and without a proxy variable set; the committed output is the run with one.
6. **"One of the 15" versus "2 can occur": FIXED.** Counting rule stated once: site 1 is the only default-install site;
   site 2 is the same download on a route a person must choose; 1 + 1 + 2 + 11 = 15, the same wording in section 1,
   the end of section 3 and Acceptance 1 above.
7. **huggingface_hub user-agent form presented as fact: FIXED.** Labelled "from the installed code, not observed on the
   wire" in the site 1 row, in section 5 and in row 13; added to the not-verified list with the point that fastembed's
   download call was not shown to leave `library_name` unset.
8. **Line-number slips: FIXED.** Site 9: the POST is `mcp_server.py:2026`, inside the `async with` at `:2025`.
   `licence.py`: `:56-57` is the check, the write is at `:69` inside `_record` (`:60-71`).
9. **The reviewer did not re-run B4 end to end: NOT FIXED (nothing to fix).** This is a statement about the review, not
   a defect in the files. B4 was not re-run again here; the committed JSON files were not touched.

Also changed, same kind: the extension-run `locus_search` result length now comes from the committed output; row 4
of section 6 records that `doctor --remote` and `feedback` are described elsewhere in the README (`README.md:492`,
`:694`); the Not verified list above was extended (user-agent, Realtime client headers, B4 not re-run after the fixes).
