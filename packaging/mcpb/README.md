# Locus `.mcpb` bundle (one-click install for Claude Desktop)

Status: **built and validated; handshake proven locally on Linux; UNVERIFIED in a real Claude Desktop.**
Nobody has double-clicked this file in Claude Desktop yet. Do not describe it as "works in Claude Desktop" anywhere
until the founder has run the checklist below.

## What it is

A 6 KB bundle (`manifest.json`, `server/launcher.js`, the engine's `LICENSE` and `NOTICE`). It does not contain the engine.
On start, Claude Desktop runs `node server/launcher.js`, which:

1. finds `uv` (on PATH, then in `~/.local/bin`, `~/.cargo/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, `%LOCALAPPDATA%\Programs\uv`),
2. starts `uv tool run --from "locusfiles[local]==0.2.0" locus serve` (MCP over stdio; the child inherits stdin/stdout, so the
   protocol never passes through the launcher),
3. in the background runs `locus index <chosen folder> --prune --yes`, so the first answer does not wait for the first index.

Local-first rules kept: `LOCUS_EMBEDDER=local` is forced (on-device ONNX model, no key, no hosted embedder); the user
chooses the folder in the install dialog (`user_config.folder`, type `directory`, required, **no default**, so nothing is
scanned until they pick one); the launcher writes nothing to stdout (constraint 5). `locus index` itself still refuses the
whole home folder and applies the deny-list (keys, passwords, browser profiles). `--yes` is the consent the folder
picker already represents. Retrieved excerpts still go to Claude as part of the conversation (that is the feature; do
not write "nothing leaves your machine").

## Server type: choice and trade-off

| | `uv` type (manifest 0.4) | **thin `node` launcher (chosen)** |
|---|---|---|
| Who installs Python and the packages | the host, from a `pyproject.toml` in the bundle | `uv`, from PyPI, at first run |
| User must have `uv` | spec says no (host manages it) | **yes** (or the launcher prints how to install it and exits 127) |
| Spec status | 0.4 is marked "experimental and subject to change" in the CLI's own schema; the 0.3 spec text still says `mcp_config` is optional for it, the 0.4 schema requires it. Whether the current Claude Desktop accepts manifest 0.4 / `uv` was not checkable here | 0.3, the stable manifest; `node` is the runtime Claude Desktop ships |
| Folder indexing | needs a Python entry script that also spawns the indexer | launcher does it |
| macOS GUI PATH problem (uv is in `~/.local/bin`, not on a GUI app's PATH) | not our problem if the host bundles uv | handled by the launcher's directory probe |
| Bundling site-packages (`python` type) | rejected: chromadb, onnxruntime, pydantic-core are compiled, the spec itself says compiled deps cannot be bundled portably, and the result would be hundreds of MB per platform | same |

Choice: the node launcher, because it uses only the stable 0.3 manifest and a runtime Desktop already has, and gives us control
of folder indexing and of the uv-not-found message. Cost: the user needs `uv`. If the founder's Desktop run shows
that the `uv` type works and bundles uv itself, switching removes that prerequisite; that is the first thing to
try after this one. Bundling a uv binary per platform (about 30 MB each, three bundles) is the other way out.

## Build

```
scripts/build_mcpb.sh        # needs node + npx; CLI pinned to @anthropic-ai/mcpb 2.1.2 (MCPB_CLI_VERSION to override)
```

Output: `packaging/mcpb/dist/locus-files-0.2.0.mcpb` (`dist/` is gitignored; nothing is published or uploaded). The script refuses
to build if the manifest version or the pinned `locusfiles[local]==X` differs from `src/locus/__init__.py`, or if the
bundle does not force `LOCUS_EMBEDDER=local`; it runs `node --check`, `mcpb validate` and `mcpb pack`.
Bump `manifest.json` (`version`, `LOCUSFILES_SPEC`) and the default spec in `server/launcher.js` together with the engine.

## Evidence (2026-12-06, Linux sandbox, Node 22, uv 0.11.32)

Verified:
- `mcpb validate`: "Manifest schema validation passes!" (CLI 2.1.2, manifest_version 0.3).
- `mcpb pack`: 4 files (`LICENSE`, `NOTICE`, `manifest.json`, `server/launcher.js`), 6.2 KB, unsigned (the CLI warns "Not signed").
- `python3 packaging/mcpb/handshake_check.py` (unpacks the .mcpb, runs the launcher with a GUI-like PATH `/usr/bin:/bin`, so uv is
  found by the directory probe; isolated `LOCUS_DATA_DIR`; a temp folder with two text files; cold uv and model caches):
  - `initialize` answered after 4.3 s, `serverInfo.name = locus`, version 0.2.0;
  - `tools/list` = `locus_diagnose_connection, locus_help, locus_list_sources, locus_read_file, locus_search`; equals the manifest's list;
  - stdout carried exactly 2 lines before the search call, all JSON-RPC 2.0 (constraint 5 holds; progress bars, uv output and the
    index report all went to stderr);
  - background index of the chosen folder finished (2 files, 0 errors), then `locus_search "how much does the pro plan cost per month"`
    returned a result citing `pricing.md`;
  - the launcher exited 0 when stdin closed.
  - cold-cache first run took about 12 s on a fast datacenter link (102 packages + a 134 MB model, `intfloat/multilingual-e5-small`).
- With no uv anywhere on the machine the launcher prints the install hint to stderr, writes 0 bytes to stdout, exits 127.

UNVERIFIED (not testable here):
- That Claude Desktop installs this file, shows the folder picker, passes `${user_config.folder}`, starts the launcher, and
  accepts the server (all of the checklist below).
- Whether Desktop's start-up timeout is long enough for a first run on a normal home connection (here: 12 s; a Mac on Wi-Fi may be minutes).
- macOS and Windows behaviour of the launcher (uv probe paths, `uv.exe`, spaces and non-ASCII in folder names). **Not formally tested on Windows.**
- The `compatibility.runtimes.node >=16` figure is from the spec's example, not from Desktop's actual bundled Node.
- No minimum `claude_desktop` version is declared because none is known.
- Signing (`mcpb sign`) is not done, so Desktop may show an "unsigned extension" warning.

## Founder verification (10 minutes, real Claude Desktop on the Mac)

Before: `uv --version` in Terminal. If missing: `curl -LsSf https://astral.sh/uv/install.sh | sh`. (Skipping this tests the
"uv missing" path instead: expect the extension to fail to start and the log to show the install hint.)
Get the file: run `scripts/build_mcpb.sh` and copy `packaging/mcpb/dist/locus-files-0.2.0.mcpb` to the Mac.

1. Double-click the `.mcpb` (or Settings > Extensions > Advanced > Install Extension). Note: does it open the install dialog, is there an unsigned warning, does it show name "Locus", the description and the 5 tools?
2. The dialog should ask for a folder with a picker and **no pre-filled value**; Install must not enable until one is chosen. Pick a small test folder (a few notes, not your home folder).
3. Enable the extension. Within about a minute check Settings > Extensions > Locus shows it running (not "failed"). Note the time to first "running" (first run downloads packages and a 134 MB model).
4. Logs: `~/Library/Logs/Claude/` (the `mcp-server-*` log for this extension). Expect "locus-mcpb: indexing ... in the background", the index report and "background index finished (exit 0)". Confirm no non-JSON noise is reported as a protocol error.
5. New chat, ask a question that only your test folder can answer ("what did I decide about X in my notes?"). Pass: Claude calls `locus_search` (approve the tool prompt), the answer cites a file path from that folder.
6. Ask Claude to call `locus_diagnose_connection`; it should report the local embedder and the index.
7. Quit and reopen Desktop: the extension should start without re-downloading anything (uv cache) and the same folder still answers.
8. Optional: Settings > Extensions > Locus > change the folder; confirm it restarts (see the known limitation about the old folder).
9. Write down for each step pass / fail / timing; the Desktop log lines at any failure go into `docs/reviews/`.

## Known risks and limitations

- **uv is a prerequisite** (not bundled). On macOS a GUI app does not see the shell PATH; the launcher probes the usual install directories, but a uv in an unusual place is not found. Fix: install uv with the official installer or Homebrew.
- **First run is heavy**: about 100 Python packages (onnxruntime, chromadb, numpy ...) plus a 134 MB model from Hugging Face, then indexing. If Desktop's connect timeout is shorter than that, the first start may show failed; uv's cache keeps what was downloaded, so a restart is faster. The model download is the only non-PyPI network access.
- **Index is shared**: data lives in `~/.locus` like the CLI's. One embedding model per collection (constraint 4): a user who already indexed with `voyage`/`openai` into the same data dir will get a model-mismatch error. Changing the chosen folder re-indexes the new folder but leaves the old folder's rows in the index (the launcher prunes only the current folder); search can still return those files until they are removed with the CLI.
- **Concurrency**: the background index and the server are two processes on one store (same shape as `locus watch` + `locus serve`); searches during the first minutes may see a partial index.
- **Windows**: not tested; the launcher uses `uv.exe` and `PYTHONUTF8=1`, nothing more.
- **Licence**: engine is PolyForm Noncommercial 1.0.0; the manifest says so and `LICENSE`/`NOTICE` ship in the bundle. Third-party packages are installed from PyPI at run time, not redistributed in the bundle.
- **Pinning**: the bundle pins `locusfiles[local]==0.2.0`; a new engine release needs a new bundle.
- **`tools_generated: true`**: `locus_account_status` appears only for managed-account setups and is not listed.
