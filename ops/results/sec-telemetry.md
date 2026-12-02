# Result: security pack part 3, telemetry per operating system and the no-egress report

Branch `cloud/06-security-telemetry`, cut from `cloud/18-gates-ci` at `88e7cc6`. Step 6 of `ops/CLOUD-GOAL.md`, third
part. Documentation only: no product code, no benchmark code, no tests changed, no `gates/baseline.json` change, no
README edit (the README differences are reported below and in `docs/security/telemetry.md` section 6, not fixed).

## What was done

- `docs/security/telemetry.md` (206 lines): the plain answer on whether telemetry exists; 15 numbered network sites
  with file:line, when, what is sent, default state and how to turn each off; the third-party libraries with
  telemetry or identifiers; the identifiers and headers that exist; a line-by-line comparison with the README
  section "What leaves your computer"; a per-OS table (macOS, Linux, Windows); a not-verified list.
- `docs/security/no-egress.md` (205 lines): the B4 method (commands, three guards, four canaries, model on disk,
  `HF_HUB_OFFLINE`), the exact committed results, a re-run, an extension run, and the not-checked list.

## Acceptance

1. **Number of network call sites found and cited: 15** in `src/` (13 requests made by Locus code or by an SDK or
   loader it calls, plus 2 browser launches). Counting rule: one site per distinct place in `src/` where a request is
   made or a browser is asked to make one; the two model-download routes, Voyage, OpenAI, the managed relay, the PyPI
   check, the account-status call, the reachability probe, the relay token call, the relay WebSocket, the two Notion
   calls, `doctor --remote` (counted once although it has a lookup, a handshake and requests), `feedback` and the
   Notion browser step. Of the 15: 2 can occur in a default install with no option set (the model download, two
   routes, only for the route in use and only until the model is on disk); 2 more are reachable by the AI assistant
   with no `LOCUS_ENABLE_HOSTED` (the account-status call needs a key set, the reachability probe does not); 11 need a
   switch or a command. **Telemetry in Locus's own code: none found** (no analytics, crash reporting, usage counter,
   update ping or installation identifier; nothing in `src/` imports `requests`, `smtplib` or an analytics package).
   Third-party: ONNX Runtime and Hugging Face Hub telemetry are switched off by Locus; Chroma's is an empty stub in
   1.5.9 and switched off.
2. **README "What leaves your computer": confirmed** 8 statements and **contradicted or incomplete** 6.
   - Confirmed: local mode's only request is the first-run download, found-local-copy-first; `status --check-update`
     (one GET to PyPI, 5 s, none without the flag); managed requests carry key and version; relay sends key, version, a
     random 8-character tag and an optional label; Notion token stored 0600; `ORT_DISABLE_TELEMETRY` set when
     `import locus` runs; the account-status bullet; no analytics in Locus's own code.
   - Contradicted or incomplete: (1) "a key alone does not switch anything on": a key alone registers
     `locus_account_status`, and calling it sends the key with no `LOCUS_ENABLE_HOSTED` check; run here, tool listed and
     1 connection attempted. (2) The hosted switch does not cover `locus_diagnose_connection(check_remote=true)`: 2
     attempts in a default configuration, run here. (3) The Hugging Face line omits the user-agent (library versions).
     (4) "asks first" does not cover the `doctor check` text of `locus doctor` or the `Locus connection check.` test text.
     (5) The relay hello also carries `session_id` and `started_at`. (6) ONNX Runtime on Linux: the README says "not
     run"; the behavioural test ran and passed on Linux here (files, not traffic).
3. **Not-checked list:** `docs/security/no-egress.md` section 6 (14 items) and `docs/security/telemetry.md` section 9
   (7 items). The largest: native code inside libraries; the SDKs `voyageai`, `openai`, the Realtime client and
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

Extension run (throw-away scripts in the session scratch folder, not committed; they reuse `bench/b4_no_egress.py`'s
helpers and the unchanged guard; test embedder, Python guard):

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
dummy key is not a real key and the guard refuses the connection, so nothing left the machine.)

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
  exact user-agent.
- `locus watch`, `sync-notion`, the relay, `locus api` and `streamable-http` under any guard.
- Counts with intervals: the B4 results are zero-count pass/fail on one generated folder. 0 of 18 command runs
  attempted a connection (Wilson 95% interval 0% to 17.6%) in the real-model run and 0 of 12 (0% to 24.3%) in the
  test-embedder run; the runs are not independent draws and the intervals say only that the sample is small.
- No timing-sensitive test failed or was re-run.
