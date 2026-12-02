# No-egress report: indexing and searching with no outbound connection (benchmark B4)

What was run, what it showed, and what it did not show. Sources: `bench/b4_no_egress.py`,
`bench/egress_guard/sitecustomize.py`, `bench/results/b4-no-egress.json` (test embedder),
`bench/results/b4-no-egress-local.json` (the real on-device model), and a re-run on 2026-12-02 with the test
embedder. The benchmark code is unchanged in this branch. The per-feature list of network sites is in
`telemetry.md`; this file is about the measured part.

## 1. In one paragraph

With the on-device embedder and its model already on disk, `index`, `query`, `query --json`, `sources`, `read` and
`stats` ran on a generated 12-file folder under three checks. **None of the 18 command runs made a connection or a
name lookup that the Python-level guard could see, and all 18 succeeded** (six commands in each of the three modes).
That held with `HF_HUB_OFFLINE` unset and with it set to `1`, and the same six commands also worked with no network
at all. The guard is shown to catch connections by canaries: three without a proxy variable in the environment, four
with one (section 2). A separate extension run (section 5, committed script and output, **one run**) saw no attempt
from `status`, `doctor`, `feedback --print`, `setup --list`, `license` or a five-request `locus serve` session, and saw
the two assistant-reachable requests of `telemetry.md`. What this does **not** show is listed in section 6;
the largest items are native code inside libraries, `locus watch`, `locus sync-notion`, the hosted embedders (which
send text by design), PDF and Word files, a first model download, and any operating system but Linux.

## 2. What was checked

### The commands

Run through the engine's own entry point (`python -c "from locus.cli import main; ..."`, `bench/b4_no_egress.py:33`),
against the corpus the script generates (`:42-47`, 12 files, `.md` and `.txt`, alternating English and
Cyrillic-script sentences):

| # | Command | `bench/b4_no_egress.py` |
|---|---|---|
| 1 | `locus index <corpus> -y` | `:81` |
| 2 | `locus query "quarterly budget review" -k 3` | `:82` |
| 3 | `locus query <a Cyrillic-script phrase> --json -k 3` | `:83` |
| 4 | `locus sources` | `:84` |
| 5 | `locus read <first file>` | `:85` |
| 6 | `locus stats` | `:86` |

### The three guards

1. **Python guard** (`bench/egress_guard/sitecustomize.py`, put first on `PYTHONPATH`, so it covers every Python child
   process). It replaces `socket.socket.connect`, `connect_ex`, `sendto` and `socket.getaddrinfo` (`:69-116`). A
   connection to anything but loopback or a Unix socket, and a lookup of any non-local name, is written as one JSON
   line to `LOCUS_EGRESS_LOG` and then refused with an `OSError` (`:61-66`, `:106-111`). A configured proxy
   (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`) counts as non-local even though it is on loopback (`:25-49`), so a request
   that would leave through a proxy is still recorded. It is armed only when `LOCUS_EGRESS_LOG` is set (`:114`).
2. **Python guard with `HF_HUB_OFFLINE=1`** (`bench/b4_no_egress.py:104-105`, local-model run only): the same, with the
   Hugging Face offline switch set.
3. **Network namespace**: the same commands under `unshare -n` (`:50-61`), Linux only. There is no network interface,
   so anything that needs one fails. The Python guard is also active in this mode (`base_env`, `:68-75`), so it also
   records. The result adds one fact: the commands still succeed with no network.

A pass needs all six commands to exit 0 and the guard log to be empty (`:112-114`).

### The canaries (the check can fail)

`canaries()` (`:117-141`) runs tiny programs under the guard and requires the first ones to be recorded and the
loopback one not. **The number of canaries depends on the environment:** the proxy canary is added only when
`HTTPS_PROXY` or `https_proxy` is set (`:126-127`). With no proxy variable there are **three** canaries; with one
there are **four**. Both committed runs were made with a proxy variable set, so they have four.

| Canary | Required | Result in both committed runs | Present |
|---|---|---|---|
| connect to `192.0.2.1:9` (documentation address) | recorded | recorded 1 | always |
| look up `canary.invalid` | recorded | recorded 1 | always |
| connect to the configured proxy on loopback | recorded | recorded 1 | only with `HTTPS_PROXY` or `https_proxy` set |
| connect to `127.0.0.1:9` | not recorded | recorded 0 | always |

`caught_as_expected: true` in both result files. A repeat of the benchmark in an environment with no proxy variable
checks the same thing with one canary fewer; the guard's treatment of a proxy as non-local (`sitecustomize.py:25-49`)
is then not exercised by the benchmark. The B4 notes recorded with the results also say that mutating the guard
(logging without refusing, treating the proxy as local, skipping lookups) made the guard's tests fail; that
mutation run is not repeated here.

### The model on disk, and `HF_HUB_OFFLINE`

`--embedder local` first calls `model_on_disk()` (`:90-98`): it builds the real `LocalEmbedder` with
`HF_HUB_OFFLINE=1`, which can only succeed if the files are already in the cache, and the benchmark stops with exit 3
if not (`:166-170`). The model was `intfloat/multilingual-e5-small`, loaded through fastembed and ONNX Runtime (versions
recorded with the results: fastembed 0.9.1, ONNX Runtime 1.32.0). `FASTEMBED_CACHE_PATH` pointed at the folder that
held it. The embedder looks for a local copy first and downloads only when it finds none
(`src/locus/ingest/embedder.py:591`, `:595`), which is what the result below confirms for this version.

For the test-embedder run, `local_model_probe()` (`:144-156`) records what the **real** local embedder does when the
model is missing: with `HF_HUB_OFFLINE` unset it tries the network (only the proxy address is visible, because the
proxy is the first hop, so the destination host is not shown in the record; the download code in the engine's
model loader targets Hugging Face) and exits 2; with `HF_HUB_OFFLINE=1` it tries
nothing and exits 2.

## 3. Exact results, committed runs

### `bench/results/b4-no-egress-local.json` (real model on disk, night run of 2026-12-01)

| Mode | Commands that exited 0 | Recorded connection attempts or lookups | Verdict |
|---|---|---|---|
| Python guard, `HF_HUB_OFFLINE` not set | 6 of 6 | 0 | PASS |
| Python guard, `HF_HUB_OFFLINE=1` | 6 of 6 | 0 | PASS |
| Network namespace, no network | 6 of 6 | 0 | PASS |

Each command wrote one line to stderr such as `seen=12 indexed=12 skipped=0 removed=0 chunks=12 errors=0` for the
index and `total: 12 file(s) in scope (12 in the whole index)` for `sources`. Canaries: caught as expected.
Total: 18 of 18 command runs passed, 0 attempts. Wilson 95% interval for "a command run attempts a connection",
0 of 18: 0% to 17.6%. That interval is wide because six commands on one folder is a small sample, and the runs are not
independent draws; read it as "no attempt was seen", not as a rate.

### `bench/results/b4-no-egress.json` (test embedder `hash-256`)

| Mode | Commands that exited 0 | Recorded attempts | Verdict |
|---|---|---|---|
| Python guard | 6 of 6 | 0 | PASS |
| Network namespace | 6 of 6 | 0 | PASS |
| Real local embedder, model **missing**, `HF_HUB_OFFLINE` unset | n/a (`query` only) | 1 target recorded (the proxy, `127.0.0.1:<port>`) | exit 2 |
| Real local embedder, model **missing**, `HF_HUB_OFFLINE=1` | n/a | 0 | exit 2 |

12 of 12 command runs passed, 0 attempts (Wilson 95%: 0% to 24.3%). The two last rows show the offline switch changes
the behaviour of a missing model from "asks the network" to "asks nothing".

## 4. Re-run on 2026-12-02 (test embedder, this branch)

Command, from this branch's checkout, with the engine imported from this checkout's `src` (confirmed by a one-line
check):

```
PYTHONPATH=<checkout>/src python bench/b4_no_egress.py --out <scratch>/b4-hash-rerun.json
```

Output:

```
python_guard: PASS
network_namespace: PASS
canaries caught as expected: True
local embedder, model missing, HF_HUB_OFFLINE unset: exit 2, tried: ['127.0.0.1:41357']
local embedder, model missing, HF_HUB_OFFLINE=1: exit 2, tried: nothing
wrote <scratch>/b4-hash-rerun.json
```

The JSON equals the committed `b4-no-egress.json` except the proxy port in `attempted_targets` (`42255` committed,
`41357` here: the port of the session's proxy changes between sessions). The committed file was not overwritten
(`--out` was used). A repeat of a deterministic check, not a new kind of evidence: it shows the committed result still
reproduces on this commit.

## 5. Extension run on 2026-12-02: more commands under the same guard

Committed and repeatable: `scripts/egress_extension_run.py` (it imports `bench/b4_no_egress.py` for the generated
corpus and the guard environment and does not change it) and its output, `docs/security/egress-extension-run.txt`,
made by `python scripts/egress_extension_run.py > docs/security/egress-extension-run.txt`. Test embedder, Python-level
guard only, no network namespace, Linux, one run. About 10 seconds. The output file records whether a proxy variable
was set in that run (it was: with one, a refused attempt is recorded against the proxy address, without one against
Locus's host or name lookup).

| Command or session | Exit / answer | Recorded attempts |
|---|---|---|
| `locus index <corpus> -y` | 0 | 0 |
| `locus status` | 0 | 0 |
| `locus status --json` | 0 | 0 |
| `locus feedback --print` | 0 | 0 |
| `locus setup --list` | 0 | 0 |
| `locus license` | 0 | 0 |
| `locus doctor` (no terminal on stdin) | 0 | 0 |
| `locus serve` over stdio: `initialize`, `tools/list`, `locus_search`, `locus_diagnose_connection(check_remote=false)`, `locus_help` | every request answered; `tools/list` returned the 5 expected names; `locus_search` returned a text naming a corpus file | 0 over the whole run, serve included |

So `locus serve`, listed as not checked in the committed B4 runs, was exercised over stdio with the test embedder:
**0 attempts in one session of five requests.** Two further sessions in the same output show the guard does see the two
assistant-reachable requests described in `telemetry.md` (both connections were refused by the guard at the Python level, so no request was completed):

| Setup | Action | Recorded attempts |
|---|---|---|
| No key, no `LOCUS_ENABLE_HOSTED` | `locus_diagnose_connection(check_remote=true)` | 0 before the call, 2 after (the code's targets are Locus's account-status and relay-token URLs; with a proxy set the record shows the proxy) |
| Dummy `LOCUS_API_KEY`, no `LOCUS_ENABLE_HOSTED` | tool list, then `locus_account_status` | 0 before the call, 1 after it; the tool was listed |

These two sessions are why the claim "no outbound connection" is made here for index and search, not for every tool.
The whole extension run is **one run** on one machine (the committed output is that run's; a second run gave the same
counts: 0 for the commands and the five-request session, 2 and 1 for the two tools). Section 1 words it as one run.

## 6. What was NOT checked

- **Native code in the Python-guard modes.** The guard sees calls through Python's `socket` module (urllib, httpx,
  requests, the Hugging Face client). It cannot see a socket opened inside ONNX Runtime, Chroma's Rust core, the
  tokenizers library or any other native extension. The namespace run shows only that the commands work without a
  network; a silent native attempt that fails and is ignored would not show. ONNX Runtime 1.31 and later does contain a
  telemetry uploader in its macOS and Linux builds; it is switched off by `import locus`, and checked by the files it
  would create (`tests/test_ort_telemetry_off.py`, which ran and passed on Linux on 2026-12-02), not by traffic.
- **`locus watch`.** Neither the file watcher nor the re-indexing it triggers was run under a guard.
- **`locus sync-notion`.** Not run (it talks to Notion by design, and needs `LOCUS_ENABLE_NOTION=1`).
- **The relay (`locus serve --transport relay`), `locus api` and `--transport streamable-http`.** Not run. The relay
  connects outward by design.
- **Hosted embedders by design.** `voyage`, `openai` and `managed` send chunk text and queries to a provider or to
  Locus's relay; B4 does not apply to them.
- **PDF and Word files.** The folder is Markdown and plain text only. The PDF reader (`pypdfium2`, native) and the
  Word reader were not run under a guard.
- **`locus_read_file` and `locus_list_sources` through `serve`**, and any tool call other than the five in section 5.
- **The first model download.** It contacts the model host, by design, and was not run (the host could not be reached
  from where this ran). What the download sends is read from the code in `telemetry.md`, not observed.
- **A different fastembed or ONNX Runtime version.** Results are for fastembed 0.9.1 and ONNX Runtime 1.32.0; "the
  loader does not look for updates once the files are present" is a statement about those versions.
- **The PyTorch route** (`LOCUS_LOCAL_BACKEND=torch`, `sentence-transformers`): not installed, not run.
- **Operating systems.** Linux only (a virtual machine, Linux 6.18, x86_64, Python 3.13). The network-namespace check is
  Linux only by construction (`bench/b4_no_egress.py:50-55`). The Python guard is portable code and was **not run on
  macOS or Windows**.
- **A larger or different folder.** One generated folder of 12 small files, one run per mode; no repeat of the real-model
  run was compared. The result is pass or fail with zero counts, not a rate.
- **Whether the tool listing, the instructions an assistant receives or the audit log send anything.** Only the
  engine's side was observed; what the assistant does with the search results (they go to its model provider, by
  design) is outside this check.
- **A packet capture.** Nothing here was seen on a wire. It is the guard's records and exit codes.

## 7. How to repeat it

```
pip install -e ".[dev,local]"
python bench/b4_no_egress.py --out <somewhere-outside-the-repo>.json   # test embedder; without --out it overwrites bench/results/b4-no-egress.json
python bench/b4_no_egress.py --embedder local   # needs the model on disk; stops with exit 3 when it is not
python scripts/egress_extension_run.py          # section 5; prints the lines of docs/security/egress-extension-run.txt
```

Use `--out` to write the report elsewhere. The offline tests `tests/test_bench_b4.py` and `tests/test_telemetry_off.py`
cover the benchmark's own logic and the Python-level switches.
