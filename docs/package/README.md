# Locus

Ask your AI assistant about your own files. Search results name the file they came from.

Locus indexes folders you choose on your own computer and gives MCP clients that can start a local
server a semantic search tool over them (setup pages exist for Claude Code, Claude Desktop and Cursor, and
only Claude Code has a recorded run on this version; the recorded run is automated Claude Code sub-agents on one
Mac, 2026-11-14, not an interactive session). Every search result carries the file path, so an assistant can cite
its sources; whether it searches and cites is up to the assistant.

The package is `locusfiles`; the command it installs is `locus` (and `locusfiles` as an alias of it,
so `uvx --from "locusfiles[local]" locusfiles serve` runs the server without installing it).

<!-- mcp-name: io.github.yonilev2003/locusfiles -->

## Install

We recommend [uv](https://docs.astral.sh/uv/): you do not need Python installed first, because it
installs its own. [pipx](https://pipx.pypa.io) works too if you already have Python 3.11 or newer.
Either one puts `locus` in its own environment. `locusfiles` has been on PyPI since 0.1.0
(2026-09-29):

```bash
# Recommended: uv (install it first; skip if `uv --version` already works)
curl -LsSf https://astral.sh/uv/install.sh | sh   # then open a new terminal, so `uv` is found
# On-device embeddings, no account (ONNX Runtime: about 400 MB installed plus a 134 MB multilingual model on first use):
uv tool install --python 3.12 "locusfiles[local]"
uv tool update-shell               # adds ~/.local/bin to PATH; open a new terminal afterwards

# Alternative: pipx (needs Python 3.11+)
pipx install "locusfiles[local]"
```

Other extras: `voyage` or `openai` to embed with your own provider key, and `local-torch`, which adds PyTorch
(the environment is about 1.1 GB) for local models that fastembed does not list (checked against fastembed 0.9.1 on
2026-11-17): `BAAI/bge-m3`, `intfloat/multilingual-e5-base` and local model folders; the default
`multilingual-e5-small` (which Locus adds itself) and `multilingual-e5-large` use the default route.

Upgrading an existing install: running a plain `uv tool install "locusfiles[local]"` again can leave the old version in
place (uv answers that the tool is already installed). Run `uv tool install --reinstall "locusfiles[local]"` (or
`uv tool upgrade locusfiles`), then check the result with `locus --version`.

Tested on one Mac (Apple silicon, macOS). On Linux (arm64, Debian 13), the test suite (no failures, 8 tests skipped;
it needs `procps` and a raised open-file limit) and a clean install passed inside a container on 2026-11-17 (one
run); that is not a real Linux machine, not x86_64, and no assistant was tried there.
Windows: the command-line install, indexing, search and refusal were tested on one Windows 10 machine, and the end-to-end test with Claude Code (a cited two-file answer, a credential file not indexed, an out-of-index read refused; 8 of 8 checks) was run by the maintainer on one Windows 11 machine. A nightly CI journey test and a smoke test on pushes to main pass on windows-latest. In CI on 2026-12-12 (one run each of the two Windows test jobs, on a measurement branch with the same Windows changes as 0.2.3), 2,028 of the repository's tests passed on windows-latest and none failed; 296 did not run there (POSIX-only features, symlinks that need a privilege, and one time-zone test file). Other assistants were not tested on Windows, and Windows is not verified beyond these runs.

## First search

```bash
export LOCUS_EMBEDDER=local            # or voyage, openai (your own key)
locus doctor                           # checks Python, packages, settings and the embedder
locus index ~/Documents/notes --prune  # parse, chunk, embed and index a folder
locus query "what did I decide about pricing" -k 5
```

Then connect your AI assistant: it runs `locus serve` (MCP over stdio). Setup steps for each
client are on the Locus website's Connect page (https://locusfiles.tech/docs/connect).

## What leaves your computer

Checked against the code of version 0.2.0 on 2026-11-14. The repository README has the full statement.

- Local (the default): Indexing and embeddings run on your computer; the only request is the first-run
  download of the embedding model from Hugging Face. When your AI assistant searches, the matching excerpts go
  to that assistant, as they would if you pasted them in.
- ONNX Runtime (the library that runs the local embedding model): from version 1.31 its macOS and Linux builds
  include Microsoft's usage-telemetry uploader, on by default. Locus sets `ORT_DISABLE_TELEMETRY=1` when it is
  imported. Verified on macOS only (one Mac, ONNX Runtime 1.32.0); Linux and Windows are not verified. The
  repository README has the details.
- Your own key: Chunk text, and each search query, goes straight from your computer to the embedding provider
  you chose, under your own account.
- Managed (off by default: needs `LOCUS_ENABLE_HOSTED=1` and a Locus account key): Chunk text and your search queries pass through Locus's relay to Voyage
  AI to be embedded. Locus says it does not store them and keeps only usage counts; that is server behaviour
  the package's code cannot show.
- Remote (off by default: needs `LOCUS_ENABLE_HOSTED=1` and a Locus account key): When you reach your computer from a web AI app, your question and the
  matching excerpts travel through Locus's relay. Locus says they are encrypted in transit and not stored.
- Your own tunnel (`locus serve --transport streamable-http`): by default the server listens on `127.0.0.1` only
  and will not start without a token in `LOCUS_MCP_TOKEN`. If you put a tunnel in front of it, whoever runs the
  tunnel carries your traffic, and anyone who has the token can search your index.
- Local API (`locus api`): a small web server on your own computer, protected by a token you choose. Every result is
  an excerpt of your files and goes to whatever program asked for it.
- Notion sync (off by default: needs `LOCUS_ENABLE_NOTION=1`): the text of the pages you pull is copied as
  plaintext Markdown files into `~/.locus/sources/notion/` and then indexed.
- Account status: the `locus_account_status` tool exists only when `LOCUS_API_KEY` is set; it sends that key to
  Locus's account-status endpoint when asked.
- In every mode: Locus does not upload your raw files. Search results, including file text and paths, go to
  the AI app you use and on to its model provider.

The index in `~/.locus` is readable, unencrypted text (the text of every indexed chunk). To erase it, delete
that folder.

Controls: `~/Downloads` is closed until you open it on purpose (`locus index ~/Downloads`); `locus pause` stops
the file tools until `locus resume`; Locus keeps an audit log in `~/.locus/audit/` (paths and counts, never file
text). These limit what an assistant can reach through Locus. They do not stop other programs running as you. The
repository README has the details.

Indexes live in `~/.locus` (set `LOCUS_DATA_DIR` to move them). Settings are environment
variables, or a `.env` file in the directory you run `locus` from or one of its parents.

## Licence

From version 0.2.1 the `locusfiles` package is licensed under the **Apache License 2.0** (`Apache-2.0`). The full
text ships inside the package as its `LICENSE` file, with a `NOTICE` file; that text is the binding version. You may
use, copy, modify and distribute it, including commercially, under its terms. Versions published before 0.2.1 keep
the licence they were published under (0.2.0: PolyForm Noncommercial 1.0.0; 0.1.x: FSL-1.1-ALv2). The licence does
not cover the name or the logo as trademarks, and it comes with no warranty (sections 7 and 8). `locus license`
prints a short summary. The hosted relay and the website are not part of the package and are not licensed by it.
This is a summary, not legal advice.
