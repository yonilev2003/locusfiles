<h1 align="center">Locus Files</h1>

<p align="center"><strong>Search results name the file they came from.</strong></p>

Locus Files is an open-source (Apache-2.0) tool that indexes the folders you choose, on your machine, and gives an MCP
assistant that runs it as a local server the relevant passages with their file path and chunk number, so every answer
can be checked. Command `locus`, package `locusfiles`; no account and no API key for the default local indexing.


## Install

About 530 MB in total, including a 134 MB model the first `locus doctor` downloads. `uv` brings its own Python.
Start with one small folder (`locus estimate <folder>` shows its size first).

**macOS** (Terminal). Install uv, then open a new Terminal window:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
uv tool install --python 3.12 "locusfiles[local]"
locus doctor                                         # every line should say OK
locus index ~/Documents/notes
locus query "what did I decide about pricing" -k 5
claude mcp add --scope user locus -- "$(command -v locus)" serve
```

**Linux** (shell). Install uv, then open a new shell:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```bash
uv tool install --python 3.12 "locusfiles[local]"
locus doctor                                         # every line should say OK
locus index ~/Documents/notes
locus query "what did I decide about pricing" -k 5
claude mcp add --scope user locus -- "$(command -v locus)" serve
```

**Windows** (PowerShell; see [Limits](#limits) for what was tested on Windows). Install uv, then open a new
PowerShell window:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```powershell
uv tool install --python 3.12 "locusfiles[local]"
locus doctor                                         # every line should say OK
locus index "$HOME\Documents\notes"
locus query "what did I decide about pricing" -k 5
locus setup --client claude-code --print             # run the `claude mcp add ...` line it prints
```

Then, in Claude Code, `/mcp` should show `locus` as Connected. Ask: *"Using Locus, what did I decide about pricing?"*

<p align="center">
<img src="docs/assets/languages-26-dark.png" alt="Dot chart of Belebele recall@5 for 26 languages, from English at about 97% down to Amharic at about 69%, with Hebrew at 88.6%. A filled dot is the score when question and passages are in the same language; a hollow dot is the score when the question is in that language and the passages are in English." width="420">
<br><em>retrieval only, public passages, default local model; not your files</em> &middot; <a href="benchmarks/multilingual-2026-12-09/bars.png">full chart with 95% intervals</a>
</p>


## How it looks

**Flow: ask, get passages with their file paths.**

<p align="center"><img src="docs/assets/demo-terminal.svg" alt="Terminal: locus query returns four results, each with a file path and a chunk number." width="720"></p>

**Architecture.**

<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
<img src="docs/assets/architecture-light.svg" alt="Your folder is parsed, chunked and embedded on your machine into a local store in ~/.locus. Your MCP client asks locus serve, which returns the top matches with file path, chunk number and text." width="880">
</picture>

**Demo video** (English, 47 seconds): [docs/assets/locus-demo-en.mp4](docs/assets/locus-demo-en.mp4). GitHub plays it in the browser.

## More install notes

If `uv` is not found, open a new window. If `locus` is not found, run `uv tool update-shell` and open a new
window. To upgrade: `uv tool install --reinstall "locusfiles[local]"`. To install this exact release from the
repository: `uv tool install --python 3.12 "locusfiles[local] @ git+https://github.com/yonilev2003/locusfiles@v0.2.3"`.


Other MCP clients: `locus setup --list`, then `locus setup --client NAME --print` (prints the config, writes nothing).

**Demo folder.** From a clone of this repository, `locus index tests/fixtures/demo-vault` prints
`seen=21 indexed=21 skipped=0 removed=0 chunks=22 errors=0`, and `locus query "why did the annual discount change from
two months free, and what is the new Solo annual price" -k 4` returns `meetings/2026-08-19-pricing-review.md`,
`pricing/pricing-v3.md`, `pricing/pricing-v1.md` and `research/survey-results.csv`, each with its chunk number.

## If you are an AI assistant setting this up for a user

1. **Ask the user which folder to index**: one specific folder, never their home folder or a whole drive. Do not open
   `~/Downloads` (closed by default) or pass `--all` or `--yes` unless they ask.
2. **uv**: `uv --version`. If missing, run the uv line for their OS above, then use a new shell.
3. **Install**: `uv tool install --python 3.12 "locusfiles[local]"`. Proof: `locus --version` prints a version.
4. **Check**: `locus doctor </dev/null` (PowerShell: `locus doctor`; it asks nothing). Proof: every line starts
   `[OK  ]`, the last line says `All checks passed`, exit code 0. Any FAIL line names the problem.
5. **Index**: `locus index <folder>`. Proof: the last line starts `seen=` and ends `errors=0`, exit code 0
   (for `index`: 1 all files failed, 2 configuration error, 3 stopped early on a limit, re-run to continue).
6. **Search**: `locus query "<a question about that folder>" -k 5 --json`. Proof: JSON with
   `"schema": "locus.query.v1"` and `path` and `chunk_index` on every hit.
7. **Connect**: `locus setup --client claude-code --print`, then run the `claude mcp add ...` line it prints (Locus
   never runs `claude` itself). Proof: after a restart of Claude Code, `/mcp` shows `locus` as Connected.
8. Keep the default data folder here. `LOCUS_DATA_DIR` set only in your shell is not seen by the server the assistant
   starts; the scratch-folder variant in [AGENTS.md](AGENTS.md) is for command-line use.

Exit codes for `query --json`, `sources`, `read` and `api`: 0 ok, 1 unexpected error, 2 usage error, 3 not configured
or nothing indexed, 4 refused (not in the index, closed folder, credential in the text, or paused), 5 embedder error.
JSON goes to stdout only. More: [AGENTS.md](AGENTS.md) and [llms.txt](llms.txt).

## How it works

Folder → parse → chunk → embed on your computer (`intfloat/multilingual-e5-small` through ONNX Runtime) → a local
Chroma store in `~/.locus` holding chunk text, vectors and metadata. Locus does not copy your files there (one
exception, off by default: `locus sync-notion` writes each Notion page it pulls as a plaintext Markdown file there). A
new collection made with the default model uses 300 "tokens" per chunk (about 4 characters each, estimated); 700
applies to collections made before 0.1.4, to a large-window model or a hosted provider; `locus index --dry-run` says
which size (300 tokens or 700) a collection will use. One embedding model per collection.

The three file tools are `locus_search`, `locus_list_sources` and `locus_read_file`; every result carries a file path
and a chunk number, and `locus_read_file` reads only files already in the index. `locus_help` and
`locus_diagnose_connection` never read your files. A sixth tool, `locus_account_status`, is registered
only when `LOCUS_API_KEY` is set.

A built-in deny-list leaves out keys, passwords and browser profiles by name and place, and files matching its
credential rules are blocked; this is not a guarantee that every secret is detected. Locus opens only regular files: a
named pipe, socket or device is skipped, and so is a file with more than one hard link (set
`LOCUS_ALLOW_HARD_LINKS=1` to index those). A filesystem that does not report link counts cannot be checked, and when
two names inside the folder are linked to each other, both are skipped.

## What leaves your computer

Indexing runs on your machine; the passages the assistant retrieves go to the assistant you chose.
Checked against the code of version 0.2.0 on 2026-11-14, by reading the source; not independently audited.

- **Local (the default):** the only request is the first-run model download from Hugging Face. ONNX Runtime's own
  telemetry is switched off by Locus (verified on macOS only).
- **Your own provider key (`voyage`, `openai`):** chunk text and queries go to that provider; `locus index` asks first.
- **Managed embeddings** and the **Remote connection** (relay): off unless `LOCUS_ENABLE_HOSTED=1`; the hosted relay's
  code is not in this repository, so you cannot check what it does.
- **Your own tunnel (`locus serve --transport streamable-http`):** whoever runs the tunnel carries your traffic.
- **Notion sync (off unless `LOCUS_ENABLE_NOTION=1`):** copies the text of every page it reads as
  plaintext Markdown files into `~/.locus/sources/notion/`.
- **Account status:** only when `LOCUS_API_KEY` is set, the key goes to Locus's account-status endpoint when an
  assistant calls `locus_account_status`. A key alone does not switch anything on.
- **In every mode,** search results (chunk text, excerpts, file paths and names) go to the AI app you use and on to its
  model provider. That is the feature.

## Security

Locus is careful by default, and we wrote down every default with its place in the code. This is our own reading of
the source, not an independent audit.

- **Only what you name.** Nothing is indexed until you point `locus index` at a folder. The home folder is refused,
  `~/Downloads` is closed by default, and a built-in deny-list leaves out keys, passwords and browser profiles by name
  and place.
- **Credentials are checked three times:** when indexing, on every read, and in search results. A file whose text
  looks like a credential is refused; a search hit keeps its path while its text is withheld. The check is
  rule-based; it is not a guarantee that every secret is detected.
- **The assistant cannot read arbitrary files.** `locus_read_file` reads only files already in the index and refuses
  everything else (exit code 4). Symbolic links are not followed; pipes, sockets and devices are never opened.
- **One command stops it.** `locus pause` stops every file tool at once; `locus resume` turns them back on.
- **An audit log without your text.** By default it records paths and counts, never file contents.
- **Results are labelled untrusted.** A file can contain text written to steer an assistant; Locus marks results as
  file content, which is a request to the model, not a barrier.
- **No usage telemetry from the index:** Chroma's telemetry is switched off in the code.

Every default, where it is set and how to change it: [docs/safety-defaults.md](docs/safety-defaults.md). Known limits
and how to report a problem: [SECURITY.md](SECURITY.md).

## Your data on disk, and how to erase it

`~/.locus` (or `LOCUS_DATA_DIR`; `%USERPROFILE%\.locus` on Windows) holds the index. It is readable text:
Locus does not encrypt it, so use disk encryption and keep it out of synced folders. Synced Notion pages sit there as
plaintext Markdown. To erase: quit your AI app, `rm -rf ~/.locus`, delete the model cache `~/.cache/locus/onnx` if
you want it gone, remove the Locus entry from your AI app, then `uv tool uninstall locusfiles`. This does not reach
excerpts an assistant already received or backups, and a normal delete is not a secure wipe on an SSD.

## Methodology

<p align="center">
<img src="docs/assets/benchmark-head-to-head.svg" alt="Bar chart: with file names replaced, Locus got 19.5 of 20 answers right against 12.5 for the filesystem MCP server, with 70 tool calls against 4,693, $1.53 against $13.16 and 4.9 minutes against 55.3. With descriptive file names the scores were similar (19 against 19.5), and Locus cost more ($1.39 against $1.22) and ran slower (4.9 against 3.8 minutes)." width="880">
</p>

In the published Linux benchmark of Locus 0.2.0, with the client's built-in tools disabled, Locus averaged 9.75/10
against 6.25/10 for the reference filesystem MCP server, at 88% lower model cost when file names were deliberately
neutral. It was one 658-file public corpus, the same ten English questions run twice, and two AI scorers with partial
blinding; it has not been independently reproduced. With descriptive file names the scores were similar, and Locus
cost more and ran slower. It does not measure Claude Code's native search or Locus 0.2.1.

- Neutral names (`doc-NNNN.md`, questions and rule frozen before the runs): Locus answered 9.5 and 10 of 10 correctly,
  the filesystem server 7 and 5.5. For 20 questions per arm: 70 tool calls against 4,693, $1.53 of model cost against
  $13.16, 4.9 minutes against 55.
- Descriptive names: Locus 19 against 19.5 of 20 for the filesystem server, over two runs of the same ten questions
  (the order changes under strict scoring); Locus named 44 of 46 expected paths against 23 of 46, and was about 25%
  slower and 15% pricier per question.
- The renaming was deliberate; real folders sit between the two corpora. This is not a comparison with Claude Code's
  own Grep/Read. The cost is the AI model's token cost, not a Locus price. Protocol, answer sheets, scores and scripts:
  [benchmarks/headtohead-2026-12-09](benchmarks/headtohead-2026-12-09/).
- Search only, on the public Belebele benchmark: the default local model puts the right passage in the top 5 for
  82–97% of questions in 25 of the 26 languages tested (900 questions each); Hebrew 88.6%, Amharic 69%. Clean text,
  not your files: [benchmarks/multilingual-2026-12-09](benchmarks/multilingual-2026-12-09/).
- Planned, not yet measured: how the measurement will grow (more questions, corpora and languages, repeats, a
  comparison with Claude Code's own search, human scoring, independent reproduction): [benchmarks/ROADMAP.md](benchmarks/ROADMAP.md).

## Limits

- Tested with Claude Code on one Mac (Apple silicon, macOS 26) and on Linux. Other MCP clients have setup
  instructions; they were not tested on this version. Web assistants (claude.ai, ChatGPT) are not supported today: it
  needs a hosted relay, which is not verified on 0.2.x.
- Windows: the command-line install, indexing, search and refusal were tested on one Windows 10 machine, and the
  end-to-end test with Claude Code (a cited two-file answer, a credential file not indexed, an out-of-index read
  refused; 8 of 8 checks) was run by the maintainer on one Windows 11 machine. A nightly CI journey test and a smoke
  test on pushes to main pass on windows-latest. In CI on 2026-12-12 (one run each of the two Windows test jobs, on a
  measurement branch with the same Windows changes as 0.2.3), 2,028 of the repository's tests passed on windows-latest
  and none failed; 296 did not run there (79 skipped one by one, mostly POSIX-only features and symlinks that need a
  privilege, and one time-zone test file of 217 tests skipped as a whole). Details: [docs/windows-ci.md](docs/windows-ci.md).
  Other assistants were not tested on Windows, and Windows is not verified beyond these runs.
- Assistants do not always call Locus by themselves. If yours answers from memory, say "search my files with Locus".
- Scans and photos are not read (no OCR); email, calendars and the web are not searched.
- A file can contain text written to steer an assistant. Locus labels results as untrusted file content; that is a
  request to the model, not a barrier.

## Full guide, feedback, licence

- **Full guide** (every command, safety defaults, closed folders, `locus pause` and the audit log, file types, FAQ):
  [docs/guide.md](docs/guide.md). Every safety default: [docs/safety-defaults.md](docs/safety-defaults.md).
- **Feedback**: `locus feedback` opens a prefilled GitHub issue (version, OS, embedder; no paths or text). Tried it?
  [One short form](https://github.com/yonilev2003/locusfiles/issues/new?template=i-tried-it.yml) (a public issue).
- **Contributing**: [CONTRIBUTING.md](CONTRIBUTING.md). **Security**: [SECURITY.md](SECURITY.md).

### Licence

From version 0.2.1, Locus Files is licensed under the [Apache License 2.0](LICENSE) (`Apache-2.0`); see the
[NOTICE](src/locus/NOTICE) and [LICENSE-FAQ.md](LICENSE-FAQ.md). Versions published before 0.2.1 keep the licence
they were published under.

