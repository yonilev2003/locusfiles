# Telemetry and network requests: every place, by feature and by operating system

Version read: `0.2.0rc3`, source tree at commit `88e7cc6` (branch base), on 2026-12-02. Method: reading the code in
`src/`, not inferring from names. Every `file:line` below was opened and read against the claim next to it (the
counts and the method are in the result file of this branch). Line numbers belong to this commit and move with
edits.

## 1. The plain answer

**Locus's own code contains no telemetry.** There is no analytics call, no crash or error report, no usage counter,
no update ping, no installation or user identifier that is sent anywhere because the product is running. I found
this by listing every place in `src/` that opens a connection (urllib, httpx, http.client, sockets, a WebSocket
client, a provider SDK, a model download, a browser launch) and reading each one. There are **15** such places
(table in section 3). None of them reports usage; each does a job the user asked for.

- **One of the 15 can run in a default install with no option set:** the first-run download of the embedding model
  from Hugging Face (sites 1 and 2), and only while the model is not yet on disk. After that, indexing and searching
  open no connection in the Python code (checked, see `no-egress.md`).
- **Two more are reachable by the AI assistant, not by a setting:** `locus_diagnose_connection` with
  `check_remote=true` (site 8) sends two plain requests to Locus's website in a default install, and
  `locus_account_status` (site 7) exists once `LOCUS_API_KEY` is set and sends that key when called. Neither needs
  `LOCUS_ENABLE_HOSTED=1`. The first was run here under a guard and attempted exactly 2 connections; the second
  attempted 1. Section 3 and section 6 give the details.
- **The rest are off unless a person switches them on or runs a command for them:** your own embedding provider
  (sites 3 and 4), the hosted relay (sites 5, 9 and 10, which also need `LOCUS_ENABLE_HOSTED=1`), Notion sync
  (11, 12 and 15, which need `LOCUS_ENABLE_NOTION=1`), `locus status --check-update` (6), `locus doctor --remote`
  (13) and `locus feedback` (14).
- **Third-party libraries do have telemetry or identifiers, and Locus switches them off** (section 4): ONNX Runtime's
  uploader (macOS and Linux builds from 1.31), Hugging Face Hub's usage telemetry, and Chroma's product telemetry
  (an empty stub in the version read, switched off anyway).
- **What is not covered:** native code inside libraries was not read (only the Python parts of the installed copies),
  the provider SDKs and the Realtime client were not installed in the environment that read this, and this work ran on
  Linux only (section 7).

This is a reading of the code by an AI-assisted review. It is not an independent audit and it is not a packet capture.

## 2. How the sites were found

1. Searched `src/` for the modules that make or serve connections: `urllib`, `httpx`, `requests`, `http.client`,
   `socket`, `webbrowser`, `realtime`, `uvicorn`, `http.server`, `smtplib`, `websocket`, the provider SDK names, and
   for `telemetry`, `analytics`, `sentry`, `posthog`, `uuid`, `User-Agent`. Nothing in `src/` imports `requests`,
   `smtplib`, an analytics package or an error-reporting package.
2. Opened every hit and read the function around it.
3. Read the installed copies of the libraries that make the requests Locus asks for (fastembed 0.9.1,
   huggingface_hub 1.33.0, chromadb 1.5.9, mcp 2.2.0, ONNX Runtime 1.32.0 as a Python package) for telemetry code
   and for what they send.
4. Ran the existing offline checks (`tests/test_telemetry_off.py`, `tests/test_ort_telemetry_off.py`: 11 passed on
   Linux) and the egress guard of `bench/` on more commands (`no-egress.md`).

## 3. Every outbound site

"Default" means: happens with no option set and no command run for it. "Off" lists the switch.

| # | Feature | Where | When | What is sent | Default? | How to turn it off |
|---|---|---|---|---|---|---|
| 1 | Model download, ONNX route (the default local embedder) | `src/locus/ingest/embedder.py:591` (local copy first, `local_files_only=True`), `:595` (download) | First load of the on-device model when it is not on disk: `locus index`, `locus query`, `locus doctor`, and the warm-up at `locus serve` start (`src/locus/mcp_server.py:332-369`, on unless `LOCUS_WARMUP=0`) | Requests to huggingface.co for the model files (repository metadata, then the files). huggingface_hub builds a user-agent of the form `unknown/None; hf_hub/<version>; python/<version>` (installed copy, `huggingface_hub/utils/_headers.py:176-189`); Locus sets `HF_HUB_DISABLE_TELEMETRY=1` (`embedder.py:392`) so it does not add the PyTorch version or a detected-agent name. Your IP address is visible to the host. No file or text from your folders. | Yes, until the model is on disk | `HF_HUB_OFFLINE=1` (or `TRANSFORMERS_OFFLINE=1`): `_hf_offline()` at `embedder.py:262-265` skips the "downloading" notice and fastembed refuses the download (exit 2 when the model is missing, `bench/results/b4-no-egress.json`). Or put the model in `FASTEMBED_CACHE_PATH` yourself. |
| 2 | Model download, PyTorch route (`LOCUS_LOCAL_BACKEND=torch`, or a model fastembed does not list) | `embedder.py:667` (local copy first), `:673` (download) | Same as 1, only for this route | Same host and same kind of requests; the files differ | Only if that route is chosen | Same as 1. |
| 3 | Your own Voyage AI key (`LOCUS_EMBEDDER=voyage`) | `embedder.py:211` (documents), `:218` (each query) through the `voyageai` SDK | Every index run and every search | Chunk text, or the search query text, under your own key. Anything the SDK adds (headers, version) was **not read**: the package is not installed here. | No (default is `local`) | Use `local` (`locus setup --local`). `locus index` shows what would be sent and where and asks first (`src/locus/preflight.py:52-57`, `confirm` at `:170`); `--yes` answers for scripts. |
| 4 | Your own OpenAI key (`LOCUS_EMBEDDER=openai`) | `embedder.py:239`, `:246` through the `openai` SDK | Same as 3 | Same as 3; SDK extras **not read** | No | Same as 3. |
| 5 | Managed embeddings (Locus relay) | `embedder.py:754` (`urllib.request.urlopen`), request built at `:741-751` | Every index run and search in `LOCUS_EMBEDDER=managed` | POST to `locusfiles.com/api/embed-relay` (or `LOCUS_API_BASE`): body `texts`, `purpose`, `input_type` (`embedder.py:737-739`); headers `Authorization: Bearer <account key>`, `Content-Type`, `X-Locus-Version: <version>` (`:746-750`); urllib adds `User-Agent: Python-urllib/3.x` (stdlib default, checked in this environment) | No: refuses to build unless `LOCUS_ENABLE_HOSTED=1` (`embedder.py:845`, `src/locus/config.py:156-165`) | Unset `LOCUS_EMBEDDER=managed` or `LOCUS_ENABLE_HOSTED`. |
| 6 | Version check | `src/locus/cli.py:692` | Only `locus status --check-update` | One GET to `https://pypi.org/pypi/locusfiles/json` (fixed, `cli.py:684`), timeout 5 s, urllib's default user-agent. Nothing but the request. Without the flag `locus status` makes none (`cli.py:794`). | No | Do not pass the flag. |
| 7 | Account status | `src/locus/support.py:293`, called from `src/locus/mcp_server.py:1324` (tool `locus_account_status`), `:1598` (`_account_access`) and `src/locus/configure.py:254` (`locus setup --managed`) | When the assistant calls `locus_account_status`, when `locus_diagnose_connection(check_remote=true)` runs with a key set, and during `locus setup --managed` (which itself needs `LOCUS_ENABLE_HOSTED=1`, `configure.py:362`) | GET to the account-status URL (default `locusfiles.com/api/support/account-status`) with `Authorization: Bearer <account key>` and urllib's default user-agent. Read-only on the server side (`support.py:283-290`). | The tool is registered whenever `LOCUS_API_KEY` is set (`mcp_server.py:1291-1293`), with **no** `LOCUS_ENABLE_HOSTED` check; nothing is sent until it is called | Do not set `LOCUS_API_KEY` on a computer that should not contact Locus. |
| 8 | Reachability probe | `mcp_server.py:1425` (`_check_reachability`), called at `:1543` and `:1546` | Only when the assistant calls `locus_diagnose_connection` with `check_remote=true` (default `false`, `:1444-1455`) | Two plain GETs, no key, to the account-status URL and the relay-token URL; only status and latency are kept, never the answer body (`:1413-1418`) | The tool is always listed; the requests need the assistant to ask for them. **No** `LOCUS_ENABLE_HOSTED` check. | Not exposed as a setting. Remove `locus_diagnose_connection` from the assistant's allowed tools in that client, or set `LOCUS_SITE_URL` / `LOCUS_API_BASE` to a host you control. |
| 9 | Relay token | `mcp_server.py:2025` (httpx POST), headers at `:2019` | `locus serve --transport relay`, at start and about every 400 s of a 600 s token (`:1867-1873`) | `Authorization: Bearer <account key>`, `X-Locus-Version`, to `locusfiles.com/api/relay/token` | No: `require_hosted` at `mcp_server.py:3263` and `cli.py:535` | Do not run the relay transport. |
| 10 | Relay channel (WebSocket) | `mcp_server.py:3184-3188` (connect), `:2471` (answers), `:2530` (hello) | While `--transport relay` runs | A WebSocket to the Realtime service at the address in `LOCUS_MCP_RELAY_SUPABASE_URL` (default in `config.py:234`, `:296`), carrying the short-lived token from site 9. On that channel the engine publishes, for each remote request it answers, the search results and file excerpts the assistant asked for (`:2466-2471`), and on each (re)join a hello with `protocol`, a random per-run `session_id`, `started_at`, the 8-hex-character computer tag from `<data dir>/device_id` and the optional `LOCUS_DEVICE_LABEL` (`:2223-2230`, `:2149-2190`). What the Realtime client library adds on its own was **not read** (not installed here). | No (same gate as 9) | Same as 9. |
| 11 | Notion sign-in, token exchange | `src/locus/ingest/notion_source.py:166` | `locus sync-notion`, first run (no stored token) | POST to `api.notion.com/v1/oauth/token` with your Notion client id and secret as HTTP Basic and the one-time code (`:151-165`) | No: `require_notion` at `cli.py:599` | Do not enable it (`LOCUS_ENABLE_NOTION`). Delete `<data dir>/notion_token.json` to forget the token. |
| 12 | Notion API | `notion_source.py:246` (request built `:233-243`) | `locus sync-notion`, every run | Search and block-listing requests with `Authorization: Bearer <Notion token>` and the Notion API version header to `api.notion.com` | No (same gate) | Same as 11. |
| 13 | `locus doctor --remote URL` | `src/locus/remote_doctor.py:83-90` (HTTP), `:137` (name lookup), `:152` (TLS handshake) | Only when you run that command, to the URL **you** give | DNS lookup, a TLS handshake, a GET without the token, then POST requests carrying your tunnel token as `Authorization: Bearer` (`remote_doctor.py:108`); no redirect is followed | No | Do not run it. |
| 14 | `locus feedback` | `cli.py:656` | Only when you run it (`--print` prints the address and opens nothing, `cli.py:648-650`) | Locus opens your browser on a prefilled GitHub new-issue page. The address holds the Locus version, Python version, OS name and release, and the embedder name (`cli.py:632-643`); GitHub receives it when the page loads, whether or not you submit. Locus itself sends nothing. | No | Do not run it, or use `--print`. |
| 15 | Notion sign-in, browser | `notion_source.py:134` | `locus sync-notion`, first run | Opens the Notion authorize page in your browser, with a loopback redirect to `127.0.0.1:53682` (`:119`, `:47-48`). Locus sends nothing itself. | No | As 11. |

Counts: **15 sites**; 13 are requests Locus's code (or an SDK or model loader it calls) makes, 2 are browser launches.
By default state: 2 can occur in a default install without any option (1 and 2, only for the route in use and only
until the model is on disk); 2 more are reachable by the assistant with no hosted switch (7 needs a key, 8 does
not); 11 are off unless a person turns them on or runs the command named.

### Indirect uses of sites 3, 4 and 5 that send text without being a separate site

- `locus doctor`'s "embedder + store round-trip" embeds the fixed text `doctor check` (`cli.py:938`): with a hosted
  embedder, that text goes to the provider or relay, with no consent prompt of its own.
- `locus watch` and `locus index` send one test text, `Locus connection check.` (`src/locus/ingest/retry.py:92`,
  `:109`), after a file keeps failing, to tell a service outage from a problem with that file.
- Search queries: every `locus_search` embeds the query with the chosen embedder, so with a hosted embedder each
  query is sent (`embedder.py:216-220`, `:790-796`).
- The warm-up at `locus serve` start sends nothing to a hosted embedder: it runs a throwaway query only for `local`
  or `hash` (`mcp_server.py:353-359`).

### What looks like telemetry and is not

- `<data dir>/device_id` (8 hex characters) is created only by the relay transport, stays on disk with mode 0600 and
  is announced only on the relay channel (`mcp_server.py:2149-2190`).
- `<data dir>/licence-ack` records a "no" to the one first-run question about commercial use, as
  `noncommercial <date> <version>`, in a local file (`src/locus/licence.py:48`, `:56-71`, `:74-91`). The question is
  asked only in a terminal, by `locus setup` and `locus doctor` (`cli.py:845`, `:994`). The module makes no network
  call; the answer is not sent anywhere.
- The local audit log (`src/locus/audit.py`) and the policy file stay in the data folder.

## 4. Libraries Locus uses that have telemetry or identifiers of their own

| Library | What exists | What Locus does | What I checked |
|---|---|---|---|
| ONNX Runtime 1.31 and later (macOS and Linux builds) | A usage-telemetry uploader that starts at `import onnxruntime`, with a device-ID file and an event queue in your profile (`tests/test_ort_telemetry_off.py:3-8`) | `import locus` sets `ORT_DISABLE_TELEMETRY=1` before anything imports it (`src/locus/__init__.py:13`; set, not defaulted, so the user's environment cannot turn it on) | On this Linux machine (ONNX Runtime 1.32.0): the 2 behavioural tests in `tests/test_ort_telemetry_off.py` **ran and passed, not skipped**, which means a plain `import onnxruntime` created the device-ID file and queue here (the control) and `import locus` first did not. That is a check on files, not on network traffic. The macOS network observation is the README's, made by someone else on another day; not repeated here. Windows: the code suggests nothing to switch off (the test skips there by design); **not run on Windows**. |
| Hugging Face Hub 1.33.0 | `send_telemetry` exists (`huggingface_hub/utils/_telemetry.py:19-84`) and the download user-agent can carry the PyTorch version and a detected-agent name (`utils/_headers.py:183-189`). Its own `hf` command line also has an update check (`cli/_cli_utils.py:1118-1151`) that the library calls Locus makes do not reach. | `HF_HUB_DISABLE_TELEMETRY=1` is set before the first import, on both routes (`embedder.py:380-392`, called from `:532` and `:634`) | `grep` of the installed package: nothing in fastembed or in the download path calls `send_telemetry`. Test `tests/test_telemetry_off.py::test_hugging_face_telemetry_is_forced_off_before_any_model_load` passed. Not observed on the wire: the model host was not reachable from where this ran. |
| Chroma 1.5.9 | A product-telemetry class (`chromadb/telemetry/product/posthog.py`) whose `capture` is `pass`, and an OpenTelemetry exporter that is built only when a granularity other than `none` is configured (`chromadb/telemetry/opentelemetry/__init__.py:81-95`; endpoint default empty, `chromadb/config.py:229`) | Every client is opened in one place with `ANONYMIZED_TELEMETRY=False` and `Settings(anonymized_telemetry=False)` (`src/locus/ingest/store.py:149-153`) | Read the installed Python code. The Rust core (`chromadb.api.rust`) is native and was not read. A user who sets Chroma's own OpenTelemetry variables could turn on the exporter; not tested. |
| fastembed 0.9.1 | No telemetry code (`grep -ri telemetry fastembed`: no hits). Model download falls back to a Google Cloud Storage tarball only for a model that carries a `url` source (`fastembed/common/model_management.py:716-736`); Locus registers its default model with a Hugging Face source only (`embedder.py:509`) | Nothing needed | Read. Another fastembed model with a `url` source, chosen with `LOCUS_LOCAL_MODEL`, was not checked. |
| mcp 2.2.0 (the MCP SDK) | OpenTelemetry spans around each message (`mcp/server/_otel.py`), using only the OpenTelemetry API | Locus sets no tracer provider or exporter (no `opentelemetry` in `src/`) | Read. Spans go nowhere unless the process configures an exporter. |
| voyageai, openai, realtime (Supabase Realtime client), sentence-transformers | Unknown here | Locus passes the key and text (sites 3, 4, 10) | **Not read**: not installed in the environment this ran in. Whether they add version, platform or identifier headers was not checked. |

## 5. Identifiers and headers that do exist

- `X-Locus-Version: <version>` and `Authorization: Bearer <account key>` on sites 5 and 9 (`embedder.py:746-750`,
  `mcp_server.py:2019`); the key alone on site 7 (`support.py:292`). All three only exist in the hosted modes or
  the account tools.
- `User-Agent: Python-urllib/<major>.<minor>` on every urllib request (sites 5, 6, 7, 8, 11, 12): the standard
  library's default; Locus sets none of its own.
- The user-agent of the model download (site 1), as above: library, Hugging Face Hub and Python versions.
- The relay hello (site 10): `protocol`, `session_id` (random per run), `started_at`, `device` (random, stored),
  `label` (yours, optional). The README names the tag and label; it does not name `session_id` and `started_at`.
- No hardware id, machine name, username, path or file name is placed in any of those requests by Locus's code. The
  paths and file names that leave are the ones in search results an assistant asks for, which go to the assistant,
  and over the relay (site 10) when that is on.

## 6. Where this document disagrees with the README's "What leaves your computer"

Compared line by line on 2026-12-02 against `README.md` (the section of that name and the short list in "What
leaves the machine").

Confirmed (code agrees):
- Local mode: the only request is the first-run download, and the loader looks for a downloaded copy first
  (`embedder.py:591`, `:667`). Not repeated for the PyTorch route in the B4 runs.
- `locus status --check-update` is one HTTPS GET to PyPI with a 5 s timeout and `status` makes none without the flag
  (`cli.py:692`, `:794`).
- Managed requests carry the account key and the Locus version (`embedder.py:746-750`).
- The relay sends the key and version, a random 8-character tag and an optional label (`mcp_server.py:2019`,
  `:2223-2230`).
- The Notion token is stored under the data folder with mode 0600 and the pages are written there as Markdown
  (token file created 0600 at `notion_source.py:213`).
- `ORT_DISABLE_TELEMETRY` is set when `import locus` runs (`__init__.py:13`).
- The account-status bullet (a key is sent only when one is set; the diagnostic's `check_remote` makes two plain
  requests without it) matches `mcp_server.py:1543`, `:1546`, `:1598`.
- Locus's own code contains no analytics: confirmed by the search in section 2.

Contradicted or incomplete:
1. **"A key alone does not switch anything on."** A key alone registers `locus_account_status`
   (`mcp_server.py:1291-1293`), and calling it sends the key to Locus's account-status endpoint with no
   `LOCUS_ENABLE_HOSTED` check (`:1324`). Run here under the egress guard with a dummy key and no
   `LOCUS_ENABLE_HOSTED`: the tool was listed and calling it attempted 1 connection. The bullet on account status
   is accurate; the sentence in the intro is too broad.
2. **"Hosted modes ... refuse to run unless `LOCUS_ENABLE_HOSTED=1`"** does not cover site 8 either: a default
   install, no key, no flag, the assistant calling `locus_diagnose_connection` with `check_remote=true` attempted 2
   connections (run here, same guard). The bullet says two plain requests are made; it does not say they are not
   behind the flag.
3. **"Hugging Face sees your IP address and the model name, not your files or text."** True as to files and text;
   incomplete as to what else a request carries: the user-agent with the Hugging Face Hub and Python versions
   (site 1). The CDN hosts the files are served from were not observed.
4. **"`locus index` shows what would be sent and where, and asks first"** is right for `locus index`, `watch` and
   `sync-notion`; two small sends happen outside that prompt: `locus doctor`'s `doctor check` and the
   `Locus connection check.` test text.
5. **The relay hello** also carries `session_id` and `started_at`, which the README does not list.
6. **ONNX Runtime on Linux** is described as "read from the build and the source, not run". The behavioural
   test now ran on Linux (x86_64, ONNX Runtime 1.32.0) and passed, on files not traffic (section 4).

## 7. What differs by operating system

Run here: Linux only (a virtual machine, Linux 6.18, x86_64, Python 3.13). **Not run on macOS. Not run on Windows.**
For those two, the column says what the code suggests and cites it.

| Topic | macOS | Linux | Windows |
|---|---|---|---|
| Data folder | `~/.locus` or `LOCUS_DATA_DIR` (`config.py:283`) | same | `%USERPROFILE%\.locus` (`Path.home()`, `config.py:283`); not run on Windows |
| Folder permissions | `os.chmod(data_dir, 0o700)` (`store.py:270`, `cli.py:918`) | same | The same call; Python's `os.chmod` on Windows can only change the read-only flag (documented behaviour, not tested here), so the code suggests no per-user lock. Not run on Windows. The README says Windows is not verified. |
| Model download folder (ONNX route) | `~/.cache/locus/onnx`, **not** `~/Library/Caches` (`embedder.py:464-472`); `FASTEMBED_CACHE_PATH` or `XDG_CACHE_HOME` override | same path | `%USERPROFILE%\.cache\locus\onnx` (same code, `os.path.expanduser("~")`); not run on Windows |
| Model download folder (PyTorch route) | huggingface_hub default `~/.cache/huggingface/hub`, `HF_HOME`, `XDG_CACHE_HOME`, `HF_HUB_CACHE` override (`huggingface_hub/constants.py:159-181`, installed copy) | same | same pattern under the user folder; not run on Windows |
| ONNX Runtime telemetry | uploader in the build; switched off by `import locus`; README's macOS observation (by its author) | uploader in the build; behavioural files test ran and passed here | no uploader in the Windows build per the test's own note (`tests/test_ort_telemetry_off.py:3-8`); a separate event-tracing provider that this variable does not control is claimed in the README, from the source, not tested; not run on Windows |
| AI-app setup file written by `locus setup --client --write` | Claude Desktop: `~/Library/Application Support/Claude/claude_desktop_config.json` (`clients.py:161`) | `$XDG_CONFIG_HOME/Claude/` else `~/.config/Claude/` (`clients.py:163`, `:328-329`) | `%APPDATA%\Claude\claude_desktop_config.json`, falling back to `~\AppData\Roaming` (`clients.py:162`, `:325-326`); other clients use `~/.cursor`, `~/.codex`, `~/.copilot`, `~/.gemini` on all three (`docs/clients.md`). The command makes no network request; it prints, or with `--write` shows the change, asks, backs the file up and replaces it (`clients.py:709-723`). Not run on macOS or Windows. |
| `.env` written by `locus setup` | owner-only mode 0600 (`configure.py:86-124`) | same | same call; the mode is not meaningful on Windows (as above); not run there |
| Downloads folder opt-in | closed folder is `<home>/Downloads` by fixed name (`policy.py:49`, `:352`); opened by `locus index ~/Downloads` plus a confirmation, which writes a marked block in `<data dir>/policy.toml` (`closed_folders.py:153-200`); no network | same | same name under `%USERPROFILE%` (comment at `policy.py:46-47`). The code does not look up a moved Downloads folder (a relocated known folder, a localised Linux name), so such a folder is not the closed one; code reading, not run on Windows |
| Folder watcher (`locus watch`) | watchdog's `Observer()` picks the OS backend (`watcher.py:194`, `:332`); local only; text goes to the embedder you chose | same | same call; not run on Windows. The watcher is not a network feature on any OS. |
| Shared embedding helper (`LOCUS_SHARED_EMBEDDER=1`, off by default) | a detached helper process on a Unix socket in the data folder, mode 0600 (`shared_embedder.py:219-222`, `:322`); no TCP | same | off: without `fcntl` the helper stays off (`shared_embedder.py:58`, `:81-84`) |
| Claude Desktop log hint in `locus doctor` | prints `~/Library/Logs/Claude/mcp-server-locus.log` (`cli.py:929-932`); no network | not printed | not printed |
| Inbound listeners (not egress) | `locus api` and `--transport streamable-http` bind `127.0.0.1` by default (`cli.py:1263`, `:1304`, `api.py:718-735`); the Notion sign-in listens on `127.0.0.1:53682` only while it waits (`notion_source.py:119`) | same | same code; not run on Windows |

## 8. How to turn things off, in one place

- Everything but the model download: leave `LOCUS_ENABLE_HOSTED` and `LOCUS_ENABLE_NOTION` unset, leave
  `LOCUS_EMBEDDER` at `local`, do not set `LOCUS_API_KEY`, do not pass `--check-update`, do not run
  `locus doctor --remote` or `locus feedback`.
- The model download: set `HF_HUB_OFFLINE=1` once the model is on disk (see `no-egress.md` for what that was and was
  not shown to change), or install the model into `FASTEMBED_CACHE_PATH` from another computer.
- The assistant-reachable requests (sites 7 and 8): no setting stops site 8; the options are to deny that tool in
  the AI app or to point `LOCUS_SITE_URL` or `LOCUS_API_BASE` at a host you control. This is a gap, listed in
  section 6.
- Third-party telemetry: nothing to do, Locus sets the variables; do not override `ORT_DISABLE_TELEMETRY`
  (Locus overwrites it anyway) or `HF_HUB_DISABLE_TELEMETRY`.

## 9. Not verified

- Any packet-level behaviour. All claims are from reading code, from the egress guard (Python level) and from the
  network-namespace run (which shows the commands work with no network, not that nothing was attempted).
- Native code: ONNX Runtime, Chroma's Rust core, the tokenizers library. Only the Python packages were read.
- The provider SDKs (`voyageai`, `openai`), the Supabase Realtime client and `sentence-transformers`: not installed
  here, not read.
- What Locus's hosted servers keep or log. That code is not in this repository.
- Windows and macOS behaviour of everything in section 7 marked "not run".
- A different version of any library from the one named.
- The CDN host or hosts that serve model files after huggingface.co redirects, and the exact headers on the wire.
