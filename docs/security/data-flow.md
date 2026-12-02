# Data flow: what moves where, in each mode

Companion to [threat-model.md](threat-model.md). Checked against the source at commit `88e7cc6` (engine
version `0.2.0rc3`, `src/locus/__init__.py:5`). It describes what the code in this repository does. What
Locus's hosted servers do with data is Locus's own statement and cannot be checked from this repository
(`SECURITY.md`, "Hosted services").

Two things hold in every mode and are not repeated per row:

- The raw files are not uploaded by the engine. That is not the same as saying nothing leaves the
  computer: whatever `locus_search`, `locus_read_file` and the other tools return (chunk text, file excerpts,
  file paths and names) goes to the AI app you connected and on to that app's model provider. That is the
  feature (`README.md`, "What leaves your computer"; `src/locus/support_kb/what-leaves-your-computer.md`).
- The index in the data folder (`~/.locus`, or `LOCUS_DATA_DIR`) is readable, unencrypted chunk text next to
  the vectors (`SECURITY.md`, "The index is readable text").

## Diagram

```mermaid
flowchart LR
    subgraph PC["Your computer"]
        FOLDER["Folders you chose<br/>(files on disk)"]
        subgraph ENGINE["locus engine (your user account)"]
            WALK["Walk + deny-list<br/>indexer.iter_files / policy.Matcher"]
            PARSE["Parse + chunk<br/>parsers, docformats, chunker"]
            EMB["Embedder<br/>local ONNX by default"]
            SERVE["Tools: locus_search,<br/>locus_list_sources, locus_read_file<br/>+ guard (policy.toml, PAUSED)"]
        end
        STORE[("Data folder ~/.locus<br/>Chroma: chunk text + vectors + metadata<br/>policy.toml, audit/, PAUSED")]
        CLIENT["MCP client on this computer<br/>(Claude Desktop / Code, Cursor...)"]
        API["locus api (127.0.0.1, bearer token)"]
        AUDIT[("Audit log, owner-only<br/>(in the data folder)")]
        LOCALPROG["Local program you run<br/>(script, curl)"]
    end

    FOLDER -->|"1 file bytes"| WALK --> PARSE -->|"2 chunk text"| EMB
    EMB -->|"3 vectors"| STORE
    PARSE -->|"3 chunk text + metadata"| STORE
    CLIENT -->|"4 query (stdio)"| SERVE
    SERVE -->|"5 embed query"| EMB
    SERVE <-->|"6 nearest chunks, paths"| STORE
    SERVE -->|"7 excerpts + paths, labelled untrusted"| CLIENT
    LOCALPROG <-->|"J search / list / read over HTTP 127.0.0.1"| API
    API <-->|"calls the same tools"| SERVE
    SERVE -->|"K one audit line per tool call"| AUDIT

    MODELPROVIDER["Model provider of the AI app<br/>(its own policies)"]
    CLIENT ==>|"8 excerpts the assistant received"| MODELPROVIDER

    HF["Hugging Face<br/>(model download)"]
    EMB -.->|"A first run only: IP + model name"| HF

    OWNKEY["Voyage / OpenAI<br/>(your own key)"]
    EMB -.->|"B chunk text + each query<br/>LOCUS_EMBEDDER=voyage or openai"| OWNKEY

    subgraph LOCUS["Locus hosted services (off unless LOCUS_ENABLE_HOSTED=1)"]
        RELAYEMB["Embed relay"]
        RELAYMCP["MCP relay (Vercel + Supabase)"]
        ACCT["Account-status endpoint"]
    end
    EMB -.->|"C chunk text + queries + account key<br/>LOCUS_EMBEDDER=managed"| RELAYEMB --> VOYAGE["Voyage AI"]
    SERVE <-.->|"D requests in, results out<br/>locus serve --transport relay"| RELAYMCP
    WEBAPP["Web / phone AI app"] <-.-> RELAYMCP
    SERVE -.->|"E account key (read-only check)"| ACCT

    NOTION["Notion API<br/>(off unless LOCUS_ENABLE_NOTION=1)"]
    NOTION -.->|"F page text"| STORE

    TUNNEL["Your own tunnel<br/>(streamable-http + public host)"]
    SERVE <-.->|"G requests + results<br/>bearer token, Host/Origin guard"| TUNNEL

    PYPI["PyPI<br/>(only: locus status --check-update)"]
    ENGINE -.->|"H one GET"| PYPI

    GITHUB["Browser, then GitHub<br/>(only: locus feedback)"]
    ENGINE -.->|"I prefilled issue address:<br/>versions, OS, embedder name"| GITHUB
```

Solid arrows stay on the computer. Dotted arrows leave it, and each is off, opt-in or limited to the cases the table
names. The double arrow (8) is the one every mode has. The diagram draws every flow of the table below, numbered
and lettered the same way: 1 to 8 and A to K.

## The same flows as a table

"Default" means a fresh install with no environment variables set (`config.py:285`: `LOCUS_EMBEDDER` defaults to
`local`; `config.py:141-148`: hosted modes and Notion are off).

| # | From | To | What travels | When | Leaves the computer? | Control and where it lives |
|---|---|---|---|---|---|---|
| 1 | Folder | Engine (walk) | File bytes, names, sizes | Every index, watch pass, and the bounded freshness step before `locus_search` / `locus_list_sources` | No | Deny-list and closed folders: `src/locus/policy.py:393-428`; walker: `src/locus/ingest/indexer.py:234-302`; freshness: `src/locus/ingest/freshness.py:558` |
| 2 | Engine (parse) | Engine (embedder) | Chunk text | Indexing; also each search query | No in `local` mode | Chunk text is cut in `src/locus/ingest/chunker.py`; the embedder choice is `src/locus/ingest/embedder.py:825-870` |
| 3 | Engine | Data folder | Chunk text, vectors, metadata (path, chunk index, hash, modified time) | Indexing | No (local disk) | Folder set to mode 0700: `src/locus/ingest/store.py:270`. Not encrypted. |
| 4 | MCP client | Engine | Tool call: query text, `path_prefix`, dates, `top_k`; or a path for `locus_read_file` | Every tool call over stdio | No (local process pipe) | Field bounds: `src/locus/mcp_server.py:447,458,1150` |
| 5 | Engine | Embedder | The query text | `locus_search` with a query | No in `local` mode; yes in flows B and C | as 2 |
| 6 | Engine | Data folder | Read of nearest chunks | Every search | No | Guard on every returned path: `src/locus/restrictions.py:109-140` |
| 7 | Engine | MCP client | Chunk text, file paths, chunk numbers, file excerpts, file names, today's date | Every tool answer | Goes to the client app on this computer | Untrusted-content notice on every result: `src/locus/mcp_server.py:401-404`; `locus pause`: `src/locus/killswitch.py:31-36`; audit line: `src/locus/restrictions.py:366-385` |
| 8 | MCP client | Model provider of that AI app | Everything the assistant received in 7 and whatever the user typed | When the assistant answers | **Yes, by design, in every mode** | Not controllable by Locus. `README.md` "What leaves your computer", last bullet |
| A | Embedder | Hugging Face | Request for the model files: your IP address and the model name | First run, or when the local copy is gone | Yes (default mode, once) | Looks for a local copy first: `src/locus/ingest/embedder.py:591`; Hugging Face telemetry forced off: `src/locus/ingest/embedder.py:380-392`; ONNX Runtime telemetry forced off: `src/locus/__init__.py:13` |
| B | Embedder | Voyage AI or OpenAI | Chunk text at index time and each search query, with your own provider key | Only if `LOCUS_EMBEDDER=voyage` or `openai` | Yes | Consent screen before indexing: `src/locus/preflight.py:52-57`, `src/locus/cli.py:130`; each query is sent without a prompt |
| C | Embedder | Locus embed relay, then Voyage AI | Chunk text, queries, your Locus account key (`Authorization: Bearer`), engine version | Only if `LOCUS_EMBEDDER=managed` and `LOCUS_ENABLE_HOSTED=1` | Yes | Off switch: `src/locus/config.py:156-165`, `src/locus/ingest/embedder.py:845`; request: `src/locus/ingest/embedder.py:742-754`; no-storage claim is Locus's, not checkable here |
| D | Engine | Locus MCP relay (and a web or phone AI app behind it) | Account key to get a short-lived token; then requests in and tool results out over a WebSocket the engine opens | Only with `locus serve --transport relay` and `LOCUS_ENABLE_HOSTED=1` | Yes | Off switch: `src/locus/cli.py:535`, `src/locus/mcp_server.py:3263`; signed-request check: `src/locus/relay_signing.py:183-235`; token request: `src/locus/mcp_server.py:2019` |
| E | Engine | Locus account-status endpoint | Account key (read-only check) | `locus_account_status` (registered only when `LOCUS_API_KEY` is set), `locus setup --managed`, `locus_diagnose_connection` with `check_remote` | Yes, only when a key is set | `src/locus/support.py:279-297`; registration: `src/locus/mcp_server.py:1286-1303`. `check_remote` also sends two plain GETs without the key: `src/locus/mcp_server.py:1543-1546` |
| F | Notion | Data folder | Text of every page the integration can see, written as plaintext Markdown under `sources/notion/` | Only with `locus sync-notion` and `LOCUS_ENABLE_NOTION=1` | Notion to this computer (inbound); then flows 2 and B/C if a hosted embedder is chosen | `src/locus/config.py:180-187`, `src/locus/cli.py:599`; token file mode 0600: `src/locus/ingest/notion_source.py:213`; not covered by the deny-list: `src/locus/cli.py:608` |
| G | Tunnel client | Engine (`streamable-http`) | MCP requests with a bearer token; results back | Only with `--transport streamable-http` (loopback), or with `--public-host` through a tunnel you run | Loopback: no. Through a tunnel: yes, via whoever runs the tunnel | Token required: `src/locus/mcp_server.py:3283-3292`; public-host floor: `src/locus/remote_guard.py:109-131,521-602` |
| H | Engine | PyPI | One HTTPS GET to a fixed address | Only `locus status --check-update` | Yes (your IP address) | `src/locus/cli.py:684-692` |
| I | Engine | Browser, then GitHub | A prefilled issue address: Locus version, Python version, operating system, embedder name | Only when you run `locus feedback` | Yes, when the page opens | `src/locus/cli.py:628-656` |
| J | Local program | `locus api` | Search / list / read over HTTP, bearer token | Only when you run `locus api` | No (binds 127.0.0.1 unless `--host` says otherwise) | `src/locus/api.py:399-446,756-760` |
| K | Engine | Data folder | One audit line per tool call: time, tool, client name the app announced, paths returned, characters, hidden count, refusal. No file text; no query unless `[audit] queries = true` | Every tool call | No | `src/locus/audit.py:35,89-98`; `src/locus/restrictions.py:366-385` |

## What each mode sends, in one place

A "No" in the first three columns means "not to that service". It does not mean that no data leaves the computer: in every mode the
excerpts the assistant retrieves go to the AI app you chose and on to its model provider (flows 7 and 8).

| Mode (how selected) | Chunk text off the computer? | Queries off the computer? | Account key off the computer? | Other outbound requests |
|---|---|---|---|---|
| Local (default) | Not to an embedding service. The excerpts the assistant retrieves do go to the AI app you chose and on to its model provider (7, 8) | Not to an embedding service. The assistant's question reaches Locus from the app you chose (4) | No | Model download from Hugging Face on first run (A) |
| Your own key (`LOCUS_EMBEDDER=voyage` or `openai`) | Yes, to that provider (B) | Yes, to that provider (B) | No | None beyond the above; your provider's SDK makes the request |
| Managed (`LOCUS_EMBEDDER=managed`, `LOCUS_ENABLE_HOSTED=1`) | Yes, via Locus's relay to Voyage AI (C) | Yes (C) | Yes (C) | As above |
| Remote relay (`--transport relay`, `LOCUS_ENABLE_HOSTED=1`) | Not by itself; the embedder mode decides | The remote model's queries arrive through the relay (D) | Yes (D) | Results go back through the relay (D) |
| Your own tunnel (`--transport streamable-http --public-host`) | Not by itself | Queries arrive through the tunnel (G) | No | Whoever runs the tunnel carries the traffic |
| Notion sync (`LOCUS_ENABLE_NOTION=1`) | Notion text comes in (F); then the mode above applies to it | n/a | n/a | Notion API and the sign-in page in your browser |

## What was and was not checked for this document

- Every "No (local ...)" above is read from the code that was cited. One test exercises the claim for the default
  mode end to end: `tests/test_telemetry_off.py::test_indexing_and_searching_make_no_network_call`. It runs with
  the offline test embedder, not with the downloaded model.
- A machine-level check that no connection is opened while indexing with the real model is a separate item
  (the no-egress report) and is not part of this document.
- Flows C, D and E talk to servers whose code is not in this repository. Only the engine's side is described.
- ONNX Runtime telemetry is verified off on macOS only (`README.md`, "What leaves your computer"); Linux and
  Windows are read from the build and the source.
