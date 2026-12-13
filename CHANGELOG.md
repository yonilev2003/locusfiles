# Changelog

All notable changes to the Locus engine, published on PyPI as `locusfiles` (the command it installs
is `locus`). Versions follow [Semantic Versioning](https://semver.org/); while the major version is
0, a minor release may change behaviour and says so here. The version has one source:
`__version__` in `src/locus/__init__.py`.

## [0.2.3] - unreleased

Windows fixes, Windows test hygiene, and the second site domain. 0.2.2 was not published on PyPI; 0.2.3 includes it.

- **Windows (product).** The remote audit log no longer crashes where `os.fchmod` is missing. The policy file accepts
  Windows paths (a drive path or a share, with `~` expanded), and a path written with single backslashes gets an error
  that says how to write it. Commands Locus prints for you to run are quoted for your shell (double quotes on
  Windows). `locus tidy` looks up libc only where it is used, so Windows reaches the link fallback. Files that exist
  only in the cloud (OneDrive Files On-Demand on Windows, iCloud Drive dataless files on macOS) are left out of
  indexing and counted, not downloaded (`LOCUS_INCLUDE_ONLINE_ONLY=1` reads them); the tests fake the markers, and a
  real OneDrive or iCloud folder has not been tried. A Windows directory junction inside an indexed folder is not
  followed. Time budgets use `perf_counter`, so a short budget expires on Windows too.
- **Windows (tests and CI).** Tests no longer assume POSIX paths, `HOME`, LF line endings or the default code page;
  POSIX-only tests (the shared embedding helper, `time.tzset()`, permission bits) are marked as such with a reason.
  The Windows job is split: `test-windows-core` in `ci.yml` runs every test file not on
  `.github/windows-known-failing.txt` and blocks; `windows-known-failures.yml` runs the listed files nightly and is
  advisory. In one run of each job on 2026-12-12, 2,028 tests passed on `windows-latest` and none failed; 296 tests did
  not run there (see `docs/windows-ci.md`). Windows is not verified beyond these runs and one end-to-end run by the
  maintainer with Claude Code on one Windows 11 machine.
- **Domains.** The default address of Locus's hosted services (the API base, `LOCUS_SITE_URL`'s fallback) is now
  `https://locusfiles.tech`, the same address as the pages Locus links people to; it was `https://locusfiles.com`
  from 0.1.1 to 0.2.2. `https://locusfiles.com` stays fully accepted: `LOCUS_API_BASE=https://locusfiles.com` (or
  `LOCUS_SITE_URL`) keeps every hosted call there. Existing installs keep using `.com` until they are upgraded, as does
  any install that sets it explicitly; both domains served the same deployment on 2026-12-13. The hosted modes stay off
  unless `LOCUS_ENABLE_HOSTED=1`. Tests cover both domains.
- The version moves to 0.2.3 in `__version__`, `server.json`, the README and guide tag examples, and the Claude Code
  plugin pin (`plugins/locus`, `.claude-plugin/marketplace.json`). The plugin pin and the `@v0.2.3` tag examples
  resolve only once 0.2.3 is published and tagged.

## [0.2.2] - unreleased

README and package metadata only; no code change.

- The PyPI page and the README now say how to move an existing install to the newest release
  (`uv tool install --reinstall "locusfiles[local]"` or `uv tool upgrade locusfiles`, then `locus --version`) and state
  what was and was not tested on Windows.
- The package metadata gains keywords and trove classifiers (development status, audience, Python 3.11 and 3.12,
  topics). It deliberately carries no `License ::` classifier (the `Apache-2.0` licence expression is the source) and
  no `Operating System ::` classifier.
- The README shows the multilingual retrieval chart, labelled as retrieval only on public passages, and describes the
  head-to-head benchmark's scope more carefully: Locus 0.2.0, one 658-file corpus, the same ten English questions run
  twice, two AI scorers with partial blinding, not independently reproduced.
- The version string (`__version__`, `server.json`) moves to 0.2.2 so the new PyPI page and metadata can be published.
  The plugin under `plugins/` stays pinned to 0.2.1.

## [0.2.1] - 2026-12-10

Update with `uv tool upgrade locusfiles` (or
`pipx upgrade locusfiles`), then restart your AI app.

- **Locus is now licensed under the Apache License 2.0 (`Apache-2.0`).** From 0.2.1 the whole repository, the engine
  and the `locusfiles` package are under Apache-2.0: anyone may use, copy, modify and distribute Locus, at work and
  in a product included, under its terms. `LICENSE` is the canonical Apache 2.0 text, `NOTICE` names the copyright
  holder and the bundled third-party material, and the package metadata carries `License-Expression: Apache-2.0`.
  `COMMERCIAL-LICENSE.md` is removed: there is nothing to buy and no other licence to ask for. Versions published
  before 0.2.1 keep the licence they were published under (0.2.0 PolyForm Noncommercial 1.0.0, 0.1.x FSL-1.1-ALv2);
  Apache-2.0 is broader, so nothing anyone already had is taken away. The name and the logo are not licensed as
  trademarks (Apache section 6). Contributions are accepted under Apache-2.0 (inbound = outbound, section 5); see
  `CONTRIBUTING.md` and `LICENSE-FAQ.md`. `locus license` and the `locus_help` article `licence` say the same.
- **Published benchmarks, with their inputs.** `benchmarks/` (not part of the package) holds two measurements with
  their protocol, inputs, scores and scripts. `headtohead-2026-12-09/`: the same 10 frozen questions through Locus and
  through the reference filesystem MCP server, in Claude Code with one model and the client's built-in tools off,
  blind-scored by two scorers, on 658 public files with descriptive names and, pre-registered, on the same files
  renamed `doc-NNNN.md`. `multilingual-2026-12-09/`: search only, the default local model on Belebele and XQuAD in 26
  languages. The README's new section "Where Locus helps most" quotes them, with their limits.
- **Documentation for agents and for safety settings.** `AGENTS.md` (module map, the rules the tests enforce,
  commands), `llms.txt` and a README quick start for agents, with no prompts. `docs/safety-defaults.md` lists every
  default that limits what Locus reads, keeps, sends and hands to an assistant: its value, where it is set in the code,
  how to change it and what it does not cover. `SECURITY.md`, `docs/api.md` and the README describe this release's
  credential check on every read path and in search results.
- Tests: two tests compared file paths by splitting at `/` and failed on Windows; the BIP39 word list is kept with LF
  line endings in every checkout, so its checksum test holds on Windows.
- **Security fix: the credential check now applies to every way file text is returned.** In 0.2.0 a file whose text
  holds a credential of a well-known shape (PEM private key, AWS key id, GitHub token, `sk-` key, JWT, Netscape cookie
  jar) was kept out of the index and refused by `locus_read_file`, but `locus read`, the local API's
  `/v1/files/read` and the tunnel's `fetch` returned it when it was already in the index or gained the credential
  after indexing. They now refuse it the same way (`confinement_refused`, exit code 4, HTTP 403; the message names
  the rule, never the match). Search results (`locus_search`, `locus query` with or without `--json`, `/v1/search`)
  whose indexed text holds such a credential, which an older version could have indexed, keep their path and chunk
  number and carry a notice in place of the text; the result's note says how many. The check runs in one shared
  place (`restrictions.py`) for the MCP tools, the command line, the API and the tunnel.
- **The `read-only` folder profile is reported as having no effect.** `policy.toml` accepted
  `profile = "read-only"` for a `[[folder]]` entry, and the error for an unknown profile offered it, but nothing read
  it: no Locus tool writes to an indexed file, so such a folder was handled exactly like `trusted`, and still is. A
  policy file that names it keeps loading (rejecting it would have stopped every file tool until the file was edited);
  `locus index`, `locus watch`, `locus estimate` and `locus quickstart` now print a warning on stderr, `locus doctor`
  prints a `[WARN]` line and `locus_diagnose_connection` reports it, and the unknown-profile error lists only
  `trusted`, `untrusted` and `excluded`.
- **More file names are refused as credentials.** A Windows trial found files named for a wallet's recovery phrase, a
  private key or passwords indexed, some with Hebrew names. The name rules now also refuse two-word names such as
  `Private Key.txt`, `seed phrase.docx`, `recovery-codes.txt` and `wallet seed.md`, single words such as `privkey` and
  `passphrase`, a text document whose whole name is `seed`, `wallet` or `mnemonic` (`seed.txt`; not `seed.sql` or
  `seed-round.pdf`), and in Hebrew passwords (סיסמה, סיסמא, סיסמאות, with prefixes such as ה), private keys
  (מפתח פרטי) and recovery words or codes (מילות שחזור, קודי שחזור). Words are now split only at characters that are
  not letters or digits in any script, so a name such as `Secretária.docx` no longer counts as holding the word
  "secret". A file the new rules refuse that is already in the index is hidden at once from search, listing and
  reading; `locus index <folder> --prune` removes its entries.
- **A wallet recovery phrase in a file's text is treated as a credential.** The content check now also recognises 12,
  15, 18, 21 or 24 consecutive words from the English BIP39 word list whose BIP39 checksum is valid, or which form an
  Electrum seed, with at most one word repeated. Such a file is not indexed, every read path refuses it and search
  withholds its indexed text, as for the other shapes. Ordinary English rarely matches: the checksum has to hold, and
  a run over about 450 MB of prose, code and documentation found no match. The word list (2,048 words, MIT licence,
  from the reference implementation `python-mnemonic`) ships in the package and is listed in
  `THIRD_PARTY_LICENSES.md`.
- **The command line no longer stops on a character the output encoding cannot hold.** On Windows, output redirected
  to a file or a pipe is written in the system code page (cp1255 on a Hebrew system); a search result, file or path
  with Cyrillic, an arrow or an emoji stopped `locus query`, `locus read`, `locus sources` and other commands with
  `UnicodeEncodeError`. Such a character is now written as `?`; the encoding is unchanged, so Hebrew still prints
  as Hebrew. Set `PYTHONUTF8=1` to get every character in UTF-8. `--json` output was already UTF-8 and still is, and
  `locus serve` (whose stdout is the MCP protocol) is unchanged.
- **Office lock files are left out instead of failing.** Word, Excel and PowerPoint write a small `~$` file next to a
  document while it is open (`~$Report.docx`). Locus opened it as a document and counted an error ("File is not a
  zip file"); `locus watch` tried again each time a document was opened. A file whose name starts with `~$` is now
  left out by name before it is read, by `locus index`, `locus watch`, the freshness step before a search and
  `locus estimate`; `locus index` lists such files in its end-of-run "not indexed" lines, not as errors.
- **A refused relay token request says why.** When the relay token endpoint (`locus serve --transport relay`, off
  unless `LOCUS_ENABLE_HOSTED=1`) answered a 4xx other than 401, 402 or 426, the error said only `HTTP 400`. It now
  adds the hosting platform's `x-vercel-error` code and the endpoint's own error text when the answer carries them,
  for example `the relay token endpoint returned HTTP 400 (MALFORMED_REQUEST_HEADER)`, so a request refused before it
  reached the endpoint can be told apart from one the endpoint refused. The message goes to stderr, as before.
- **`LOCUS_API_KEY` is checked before any request carries it.** On Windows PowerShell 5.1, Ctrl+V does not paste into
  a hidden prompt; it types the control character 0x16, which was saved as the key and sent to the relay as
  `Bearer` plus that character, and the answer was a bare HTTP 400. Surrounding spaces and line breaks are now
  removed when the key is read, and a key with a control character, a character outside printable ASCII, or fewer
  than 8 characters (the shortest `locus setup --managed` saves) is refused before any request with "LOCUS_API_KEY
  looks wrong: it contains a control character (length 1); the paste may have failed, set it again" on stderr. The
  message names the length, never the key. `locus serve --transport relay` and managed embeddings exit with code 2,
  `locus setup --managed` saves nothing (exit 2), `locus doctor` marks the key `[FAIL]`, and `locus_account_status`
  and the account line of `locus_diagnose_connection` (with `check_remote`) give the same line instead of calling
  Locus.
- **`locus setup` and `locus doctor` no longer ask a licence question or print a licence line.** The first-run
  "Will you use Locus for work at a company...?" prompt (0.2.0) is gone: it was the first thing a new user saw and a
  yes stopped the command. Under Apache-2.0 nothing needs asking, so neither command asks, prints a licence notice,
  writes a file or stops for the licence; the MCP server's instructions no longer carry a licence sentence. The
  `licence-ack` file from 0.2.0 is ignored and can be deleted.
- **Every link Locus prints now points at `https://locusfiles.tech`** (the server's website address, the README
  and the PyPI page). The hosted services and sign-in keep using
  `https://locusfiles.com` (`LOCUS_SITE_URL` still overrides it). The PyPI page now has project links (it had none).

## [0.2.0] - 2026-12-05

Update an existing install with
`uv tool upgrade locusfiles` (or `pipx upgrade locusfiles`), then restart your AI app.

**Migration:** the default on-device model changed (see below), and a collection records the model it was
built with, so an existing collection built with the old default stops with a message that names the fix.
Either keep the old model (`LOCUS_EMBEDDER=local` and `LOCUS_LOCAL_MODEL=BAAI/bge-small-en-v1.5`, which keeps
working) or re-index into a new collection (`LOCUS_COLLECTION=<new name>`). The two ONNX/PyTorch routes of the
same model were measured as equivalent, so that part needs no re-index.

**Behaviour change:** Downloads is a closed folder from this version on (see "Folder rules" below). If your index
already held files from Downloads, Locus carries that over once and says so on stderr; otherwise open it with
`locus index ~/Downloads --yes`.

### Since `0.2.0rc2`

- Search: identical chunks collapse into one row (`also_in` lists up to five other copies with their chunk numbers and a
  count of the rest); at most two chunks of one file in the first results while other files match, so one large
  spreadsheet cannot fill a page; parallel searches share one freshness run.
- Indexing: base64 payloads are removed and only the base64 lines of a chunk are dropped, the credential check runs on
  the text before anything is stripped, and files indexed by an older parser are indexed once more; text files in UTF-16,
  cp1255 (Hebrew Windows) or cp1252 are read when the result looks sane and skipped with a notice otherwise; the end
  of `locus index` lists skipped files by reason with names; a Markdown note named like `design-tokens.md` is no
  longer refused by name.
- Commands: `locus status` (read-only; `--check-update` is the one optional request, to PyPI), `locus quickstart`,
  `locus feedback` (the page address with version, Python, OS and embedder reaches GitHub when it opens),
  `locus --version`. The home folder is refused as a single folder to index, watch or quickstart unless `--all`.
- Setup and help: model download shows progress and gives a retry message on a timeout; reinstall hints carry
  `--prerelease allow` while a pre-release is installed; `locus setup --client claude-desktop` prints the line to paste
  into Claude's profile; `locus doctor` names the Claude Desktop log on macOS; the server announces its name, title,
  description, website and icon; the audit log marks refused calls.
- CI: a timeout on every job; the macOS jobs of the Smoke and User-journey workflows use `macos-latest`.

### Since `0.2.0rc1`

- **Security fix:** a file is now refused by content, not just by name, when it holds a credential of a
  well-known shape (PEM private key, AWS key id, GitHub token, `sk-` key, JWT, Netscape cookie jar) — a
  cookie-exporter file named something other than `cookies.txt` was indexed by `0.2.0rc1` and is not by
  this version. `locus index --prune` removes any such entry an earlier run already made.
- `config.SITE_URL` is the one place the public site address is written in code; `LOCUS_SITE_URL`
  overrides it (https only, or http to a loopback host).
- `scripts/soak_parallel_search.py`: a manual soak test for parallel search against a changing index, on
  a disposable copy of the demo vault — never the user's own index.

### Programs that do not speak MCP, and more ways to connect

- `locus query --json`, `locus sources` and `locus read` print versioned JSON (a file path and chunk number on every
  result) with stable exit codes; `locus api` starts a local web server (OpenAPI 3.1, a token you choose, Host and
  Origin checks, a rate limit, a counts-only audit log). Both run on the same index and the same folder rules as the
  MCP tools. See `docs/api.md`.
- `locus setup --list` and `locus setup --client NAME` print, or with `--write` add (after asking, with a backup),
  the `locus` entry in the config of Claude Code, Claude Desktop, Cursor, Codex, Copilot and Gemini CLI, and print the
  configuration for Windsurf, LM Studio and an AGENTS.md. It writes a configuration; it does not mean Locus was tested
  with that client.
- For a client that cannot start a local program, `locus serve --transport streamable-http` accepts a public host name
  (`LOCUS_MCP_PUBLIC_HOST`, `--public-host`) for a tunnel you run yourself: Host and Origin checks, JSON replies, a
  read-only tool list, a rate limit, a kill-switch file, an expiry and a counts-only audit log; `search` and `fetch`
  tools in the shape ChatGPT documents (not tried with ChatGPT); `locus doctor --remote URL`. Claude.ai and ChatGPT
  need a sign-in (OAuth) that this version does not have. Nothing was tried with a real client through a tunnel.

### Folder rules

- Downloads is closed until you open it on purpose; the folder rules (`policy.toml`) apply at once to what an
  assistant can search, list and read, with no re-index; `locus pause` / `locus resume` (and `LOCUS_DISABLED=1`)
  stop the file tools; hits from an opened Downloads and from the Notion folder carry an "untrusted" line; `locus audit`
  summarises the audit log in `~/.locus/audit/` (paths and counts, never text). See the README.

### Licence

- **The licence changes from FSL-1.1-ALv2 to the PolyForm Noncommercial License 1.0.0** (`PolyForm-Noncommercial-1.0.0`)
  for 0.2.0 and later. Personal, educational, charitable and public-body use stays free; work for a company, paid
  client work, and use inside a product or service, including by one person, need a separate paid commercial licence,
  which cannot be bought yet (<https://locusfiles.com/commercial>). `LICENSE` is the official PolyForm text, unchanged,
  with the line `Required Notice: Copyright 2026 Yonathan Levy (https://locusfiles.com)`. There is no later
  open-source licence. Releases 0.1.0, 0.1.3 (yanked) and 0.1.4 on PyPI were released under FSL-1.1-ALv2 and stay
  under it.
- **Soft notices, no lock:** `locus license` prints the licence in two sentences and the page; the first time
  `locus setup` or `locus doctor` runs in a terminal it asks "Will you use Locus for work at a company, for paid client
  work, or in a product or service?" (a yes stops with a pointer to the page; the answer is kept in a file in the
  data folder and sent nowhere); `locus_help` answers licence questions; the server instructions carry one sentence
  telling the assistant to mention the licence once when the user says they use Locus for work. Nothing checks a key
  and nothing refuses to search.

### Changed

- **The default on-device model is now `intfloat/multilingual-e5-small`** (MIT, about 100 languages) instead of
  the English-only `BAAI/bge-small-en-v1.5`. Why: on a public paired English/Hebrew test (900 questions) the old
  model finds the right passage in the top 5 for 95.0% of English and 12.9% of Hebrew questions; the new one for
  97.2% and 89.7%, a gap of 7.6 points (95% interval 5.5 to 9.6; under a 10-point margin chosen in advance, not
  under 5). It ships as the 118 MB int8 file of the same repository: against the fp32 file, recall@5 changed by at
  most 0.33 points on the same questions (no McNemar p below 0.37) and the English-Hebrew gap stayed under the
  margin. On Locus's own code path (prefixes, stripping, sorted batches, the int8 file) the same test gave English
  96.9% and Hebrew 89.3% at recall@5 (gap 7.6). In 12 other languages the full-precision file averaged 93% at
  recall@5, with the upper end of the gap's 95% interval under 10 points in 11 of them (not Swahili: gap 9.2,
  interval 6.9 to 11.5). First-run download 134 MB. Queries get the `query: ` prefix and passages the `passage: ` prefix the
  model was trained with, text is stripped before embedding, and batches are sorted by length (fastembed pads each
  batch to its longest text).
- **The `local` extra now runs on ONNX Runtime (through `fastembed`) instead of PyTorch.** The whole
  environment (`locusfiles[local]`) is about 399 MB plus a 134 MB model; the PyTorch route was 1.1 GB plus a
  133 MB model. Timings, measured on 2026-11-15 on one Apple-silicon Mac (fast network, cold package cache, on
  battery power, inside a sandbox; 1 to 7 runs per step): install about 17 s, first `locus doctor` about 11 s
  including the model download, 4.0 and 4.7 s to index the 21-file demo folder, 3.5 to 4.4 s per `locus query` from
  the command line (median 4.0 s, 7 runs). A figure of about 2.6 s per query from an earlier run was not
  reproduced. Timings of the PyTorch route were not re-measured. These are first measurements, to be repeated on
  mains power and outside a sandbox.

  Parity of the two routes for the default model (multilingual-e5-small, full-precision file; the ONNX vectors
  against the PyTorch vectors of the public benchmark): minimum cosine similarity 0.99999988 over 976 passages and
  1,800 queries, and recall@5 reproduced exactly (English 97.22, Hebrew 89.67). This is a check that the two routes
  agree, not a quality claim.
- **New extra `local-torch`** keeps the PyTorch route (`sentence-transformers`) for local models that fastembed
  does not list (checked against fastembed 0.9.1 on 2026-11-17): `BAAI/bge-m3`, `intfloat/multilingual-e5-base` and
  local model folders; the default `multilingual-e5-small` (which Locus adds itself) and `multilingual-e5-large`
  use the default route. `LOCUS_LOCAL_BACKEND` (`auto`, `onnx` or `torch`) overrides the choice. The error for a
  missing dependency names `local-torch` when your model needs it.
- **ONNX models are cached in `~/.cache/locus/onnx`** (`FASTEMBED_CACHE_PATH` overrides it), because
  `fastembed`'s own default is the system temp folder, which a restart empties.

### Added

- **`locusfiles` is now also a command name** (an alias of `locus`), so `uvx --from "locusfiles[local]"
  locusfiles serve` works and MCP registry clients that run a package by its PyPI name find a command.
- **A one-line notice before the first model download:** `Locus: downloading the embedding model <name>
  (first run only) ...` on stderr, so a first run does not look hung.
- **`server.json` for the official MCP Registry** (`io.github.yonilev2003/locusfiles`), and an
  `mcp-name` line in the PyPI page for the registry's ownership check. The repository URL in it is a
  placeholder until the public repository exists.

### Fixed

- **A first-run model download could hang with no output (Hugging Face's Xet transfer path).** Plain
  HTTP is now the default (`HF_HUB_DISABLE_XET=1` is set unless you set it yourself): on one clean machine
  (2026-11-12) the Xet path stalled with no output where plain HTTP fetched the model. Not re-measured.
- **`locus doctor` and `locus setup --local` recognise `fastembed`**, not only `sentence-transformers`.

### Security

Found in a protections review on 2026-11-14 and fixed before the repository opens.

- **The deny-list now applies to `locus index <folder>`, `locus watch` and `--prune`**, not only to `--roots`. Files
  named like passwords, tokens or secrets, key files and credential or browser folders are refused; `--prune`
  removes index entries of files the rules now refuse. A malformed `policy.toml` stops the run (exit 2) instead of
  being ignored. The freshness note named `locus index --prune`, which has no folder and cannot work; it now says
  `locus index <folder> --prune`. Index entries made by an earlier version stay until you run `--prune`.
- **Returned file text, paths and names are labelled untrusted file content**, in the server instructions and in
  each `locus_search`, `locus_list_sources` and `locus_read_file` result. This is a request to the model, not a
  barrier against prompt injection. `locus_account_status` and `locus_diagnose_connection` now say they reach the
  network (`openWorldHint`).
- **`locus_read_file` checks the path again after reading** and drops the text if a file or folder was swapped for
  a link in between.
- **`.docx` files get the same zip-bomb and entity checks as the other Office formats.**
- **Telemetry is switched off explicitly:** Chroma's setting and `HF_HUB_DISABLE_TELEMETRY=1` are set, not
  defaulted, and a test indexes and searches with Python's network calls refused.
- **ONNX Runtime's own usage telemetry is switched off too.** ONNX Runtime 1.31 and later, the engine behind the
  default on-device model, includes Microsoft's usage-telemetry uploader in its macOS and Linux builds (not the
  Windows build), on by default and started when `onnxruntime` is imported. `import locus` now sets
  `ORT_DISABLE_TELEMETRY=1` before any import of it, whatever the user's environment says. A test checks that no
  device-ID file or event queue appears. Calling `onnxruntime.disable_telemetry_events()` later would not have been
  enough: by then the uploader and those files exist.
- **A named pipe, socket or device file in an indexed folder is never opened.** Opening a pipe for reading waits for a
  writer and never returns, so `locus index` hung on one. Indexing, `locus watch`, the freshness step of a search and
  `locus_read_file` now skip anything that is not a regular file before opening it; the index run says how many.
- **A malformed RTF file can no longer hang indexing.** A negative `\bin` length made the reader loop for ever; it now
  refuses that and any token that does not move forward, and the file is skipped with a message.
- **A file with more than one hard link is not indexed**, because its other name may sit outside the folder.
  `LOCUS_ALLOW_HARD_LINKS=1` allows them. A filesystem that does not report link counts (some FAT, exFAT and network
  shares) cannot be checked; two linked names inside one folder are both skipped.
- `server.json` asks for the same `fastembed` floor as the package (0.9); NOTICE and the licence inventory name the
  model the engine really downloads.
- **Managed embeddings, the remote (relay) connection and Notion sync are off by default.** `LOCUS_EMBEDDER=managed`,
  `locus setup --managed` and `locus serve --transport relay` refuse to run unless `LOCUS_ENABLE_HOSTED=1` is set (and a
  key is given); `locus sync-notion` refuses unless `LOCUS_ENABLE_NOTION=1` is set. A key or a credential alone
  switches nothing on. Notion sync copies page text as plaintext Markdown into `~/.locus/sources/notion`; the README
  says so.
- **`locus_account_status` is registered only when `LOCUS_API_KEY` is set**, so the server lists five tools by default
  (six with a key). The server instructions name only registered tools and no longer send the model to the account
  tool for general questions. The account text no longer fails when the server leaves a field out.
- **The plan, trial and refund help pages are no longer shipped**, and `locus_help` no longer lists plans, prices,
  trials or refunds as topics.
- **Test files that code, comments or CI cited and that were not in the tree** are written (config, preflight consent
  screen, input_type policy, Chroma embedded-only guard, search budget, demo vault key, relay signing vector) or the
  claim is removed (the relay's tests: the relay is off); a test now fails if a comment cites a test that is missing.

### Documentation

- The README says per mode what leaves your computer (dated, checked against the code), how to erase `~/.locus`
  and that the index is readable text, where the deny-list applies, and the prompt-injection risk; SECURITY.md has
  a "Known limits" section; installs from the repository are pinned to the `v0.2.0` tag. The erase steps also say
  that deleting `~/.locus` does not remove the downloaded embedding model in `~/.cache/locus/onnx`.
- The README is rewritten for the public repository: a first screen that answers what it is, whether it
  works and how to try it, a runnable demo with real output, an architecture diagram with light and dark
  variants, and the same caveats as before. The PyPI page is updated for the new extras.
- `LICENSE.md` is removed; `LICENSE` is the binding text and its copyright line now sits at the top of
  `LICENSE-FAQ.md`.

## [0.1.4] - 2026-10-07

Update an existing install with `uv tool upgrade locusfiles` (or `pipx upgrade locusfiles`), then restart your
AI app.

### Fixed

- **A text file with one invalid byte was indexed as garbage from start to end.** A UTF-8 file that
  failed strict decoding (one stray byte, or a character cut in half at the end) was read as
  Windows-1252 as a whole, so a Hebrew transcript came out as mojibake and could not be found by
  search. A file that is mostly valid UTF-8 (at most 5% of its non-ASCII characters invalid) is now
  read as UTF-8, with the bad bytes shown as `�`; genuine Windows-1252 files are read as before.
  Files already indexed that way are skipped by `locus index` while their content is unchanged, so
  they stay garbled until the collection is rebuilt.
- **A crash or hang on the first search right after your AI app connects (macOS, Apple Silicon).**
  The engine warms up its on-device embedder in a background thread while your AI app can already
  call `locus_search`. In 0.1.3 both could run the embedder at once; on a MacBook (M4, Apple GPU)
  that crashed the process with a segmentation fault or closed the connection. The on-device
  embedder now runs one encode at a time. On the same Mac, 110 of 110 serial runs passed with this
  change (default and Python 3.12, with and without waiting for warm-up), against 1 of 8 for 0.1.3
  when the first search came right after connecting. The first search after a fresh install still
  loads the model and can take over a minute; later searches take about 8 to 17 seconds on that Mac.

### Changed

- **New on-device collections cut files into shorter chunks.** When the on-device model reads at most 512 tokens
  (`BAAI/bge-small-en-v1.5`, `intfloat/multilingual-e5-small` and `-base`), a collection created from this version on
  uses 300-token chunks instead of 700, because the model only reads the first part of a longer chunk. On a synthetic
  Hebrew and English course, right-file-in-the-top-5 with `multilingual-e5-small` went from 0.67 to 0.82 (same-language
  questions; a synthetic test, not your files). **An index you already have does not change:** a collection built before
  this version keeps 700-token chunks for the files it indexes later. To get 300 on an existing index, index into a new
  collection (`LOCUS_COLLECTION`). `LOCUS_CHUNK_TOKENS` still overrides, and `locus index --dry-run` and
  `locus estimate` now say which chunk size the collection will use.
- **`bge-m3` no longer gets the English BGE query instruction.** Only the English `bge-small/base/large-en` models do.
  Search results for a `bge-m3` collection can change; no re-index is needed.
- **The assistant is told to search in both languages for Hebrew or mixed material** (one sentence in the server's
  guidance).

## [0.1.3] - 2026-10-04 (yanked)

**Yanked from PyPI** (reason given there: first-call hang or crash on macOS MPS, use 0.1.4); 0.1.4 fixes it.
**Versions 0.1.1 and 0.1.2 were never published:** PyPI goes from 0.1.0 straight to 0.1.3, so every change listed
under 0.1.1 and 0.1.2 below first shipped here, together with the changes in this section. Files of the new types
are picked up the next time you run `locus index <folder>`.

### Added

- **`locus setup --managed`: a Locus plan in one step.** It takes `LOCUS_API_KEY` if it is
  already set, or asks for it without showing what you type. It checks the key with Locus's
  account-status endpoint, which spends nothing (no embedding call), and shows your plan. Then it
  writes `LOCUS_EMBEDDER=managed` and the key into the `.env` file Locus reads in that folder: a
  new file is readable only by you, and an existing one keeps every other line. Last, it prints the
  next steps: index a folder, and the settings to give your AI app. The key is never printed. A key
  Locus does not accept, or a check that cannot reach Locus, saves nothing (`--skip-check` saves
  without checking when you are offline; `--new-key` replaces a key that is already set).
- **`locus setup --local`** does the same for on-device embeddings, with no key and no network
  call. If the `local` extra is not installed, it says how to add it.
- **No silent model switch:** if your index was built with another embedder, `locus setup` changes
  nothing and tells you to re-index into a new collection (`--collection NAME`, saved as
  `LOCUS_COLLECTION`). Your old index stays as it is.

### Changed

- **`locus_diagnose_connection` says where the relay's public key comes from.** The line
  `MCP relay configured: yes/no` is now `MCP relay public key: set by LOCUS_MCP_RELAY_SUPABASE_ANON_KEY`
  or `MCP relay public key: not set here; ...` (the relay supplies it at start). The key itself is
  never shown.
- **When to use Locus, said more concretely and more briefly.** The server instructions and the
  opening of the `locus_search`, `locus_list_sources` and `locus_read_file` descriptions now name
  the cues that mean a question is about your own material: "my", "our" or "we", one of your
  projects, clients, people or documents, or what you decided, wrote or planned. They still say what
  Locus is not for (general knowledge, current events). The instructions are shorter (1,955
  characters, down from 2,286) so that Claude Code, which keeps 2,048 characters of a server's
  instructions, no longer cuts off their last paragraph, and their first paragraph (470 characters)
  holds the whole rule. Tool descriptions are sent without the docstring indentation, the same on
  every Python version. Locus's hosted relay sends the same instructions and description openings to
  Claude.ai and ChatGPT whatever engine version you run.
- **Clearer answers when a search cannot give results.** `locus_search` now tells these apart:
  - **no access**: the API key was not accepted, or the plan or trial is not active;
  - **a used-up limit**, with the time it resets (or, for a limit with no reset time, what to do
    instead);
  - **an embedding service that did not answer**;
  - **an empty index** ("nothing indexed yet");
  - **a folder with nothing indexed in it** (with `path_prefix`).
  Each says that nothing was searched, so an assistant cannot report it as "no matching files".
  A computer that is offline is still reported by the hosted relay, as before.
- **"Update Locus" when Locus's service needs a newer version.** When the hosted relay refuses
  this version (HTTP 426, code `client_outdated`), `locus index`, `locus watch`, `locus_search` and
  `locus serve --transport relay` say so and show the update commands: `uv tool upgrade locusfiles`
  (or `pipx upgrade locusfiles`), then restart. Indexing stops once instead of failing file by
  file, and the relay worker exits with code 2 instead of 1, so a supervisor does not restart it in
  a loop. `locus serve` still writes nothing to stdout.
- **Stale results are flagged.** When a result's file changed on disk or was deleted after it was
  indexed, `locus_search` ends with a "Stale index" line that names those files. Re-run
  `locus index <folder> --prune`, or keep `locus watch` running.
- **`locus_read_file`** says "no access" when the operating system refuses to let Locus read an
  indexed file (for example a macOS privacy setting), instead of saying the file was moved.
- **`locus_diagnose_connection`** adds an "index state" line: `not_indexed`, `stale` (how many
  indexed files changed or are gone), or `ready`, plus when the index last changed. It shows counts
  only, never paths. With `check_remote=true` it also says whether Locus accepts this computer's
  key and the plan is active.
- `locus index` now records the new modified time of a file that was touched but not changed
  (same content). It does not embed the file again.
- **Reinstall hints lead with uv.** When `locus serve --transport relay` is missing the `relay`
  extra, or the bundled help articles cannot be read, the message now shows the
  `uv tool install --reinstall --python 3.12` command first and pipx as the alternative, as the
  README does. The relay hint also names `"locusfiles[local,relay]"`, so a reinstall does not drop
  on-device embeddings. The same order now holds when an embedder's optional dependency is missing
  (`LOCUS_EMBEDDER=local`, `voyage` or `openai`) and on `locus doctor`'s dependency FAIL lines;
  the `pip install -e` command for a source checkout comes last.
- **Help articles (`locus_help`) cover the new commands and answers.** The install, embedder, API
  key, trial and connect articles explain `locus setup --managed` and `--local`. The troubleshooting
  articles explain each answer `locus_search` now gives instead of results (empty index, a folder
  with nothing indexed, no access to the index folder, no access by key or plan, stale index), the
  index states `locus_diagnose_connection` reports, and what to do when the on-device model cannot
  be downloaded.

### Fixed

- **`locus serve --transport relay` starts without a hand-set key (connector gap G1).** Versions
  up to 0.1.0 refused to start unless `LOCUS_MCP_RELAY_SUPABASE_ANON_KEY` was set, and no public page
  named it, so Claude.ai and ChatGPT on the web failed for everyone who followed the Connect page.
  The value is the Locus project's public key (not a secret: it is the same value the Locus website
  sends to every browser). Now the relay's token answer (`/api/relay/token`) carries it as
  `realtime_public_key`, and Locus uses it when the variable is not set. The variable, when set, is
  still used first, so a staging relay or a pinned value works as before. Locus takes only that key
  from the answer, never an address, checks that it is shaped like a public key (and refuses a
  privileged one), and never prints it. If neither the variable nor the answer gives a usable key,
  the relay still stops with exit code 2 and the message now names the page that shows the value
  (`https://locusfiles.com/docs/connect#relay-key`). The token endpoint is now asked before that
  check, so a relay outage at start shows its own error (exit code 1, safe to restart) instead of
  a missing-variable error. Needs a Locus website that publishes the field; against a site that does
  not yet, set the variable as before.
- **`locus serve --transport relay` survives a network loss of any length.** Before, a computer
  that was offline or asleep for longer than a relay token lasts (about ten minutes) stopped with
  "could not refresh the relay token before it expired … Restart", and stayed off until someone
  restarted it. Now the relay waits it out. It prints one line, `relay offline: <reason>; retrying
  every ≤60 s`, and tries again after 1 s, 2 s, 4 s and so on, then every 60 s (each wait a little
  shorter at random, so computers do not all retry at once), for as long as it takes. Once the
  network is back it gets a fresh token, joins its channel again and prints `relay back online
  after Nm`. When the realtime connection gives up reconnecting by itself ("Connection failed
  permanently"), Locus opens a new connection. While offline, only the first few retries print a
  line, then at most one line a minute, and the connection library's own retry lines are muted.
  This covers an unreachable server, DNS failures, timeouts and server errors (5xx), including a
  relay that Locus has paused (503 `paused`). A rejected key (401, after two retries), an inactive
  plan (402) or an engine that is too old (426) still stops the relay with exit code 2. Exit code
  1 is now left for a relay that cannot be reached at startup, or one that keeps refusing the
  channel although it carries fresh tokens. `locus serve` still writes nothing to stdout.
- **No traceback when the on-device model cannot be downloaded.** With `LOCUS_EMBEDDER=local`, the
  first run downloads the model from huggingface.co. When that fails (offline, a proxy or firewall
  that blocks huggingface.co, or `HF_HUB_OFFLINE` set before any copy is on the computer),
  `locus index`, `watch` and `query` now say what failed and what to do, and exit with code 2:
  check the connection or the proxy (`HTTPS_PROXY`), set `HF_HUB_OFFLINE=1` when a copy is already
  downloaded, or use a Locus plan with `locus setup --managed`. Before, this was a long traceback,
  or "no such folder" with `HF_HUB_OFFLINE` set. `locus serve` answers with the same text, writes
  nothing to stdout, and tries the download again on the next request, so no restart is needed
  once the computer is back online. `locus doctor` shows the same text on its FAIL line.

## [0.1.2] - not published

Never published; these changes first ship in 0.1.3.

### Added

- **More file types, read with the Python standard library only (no new dependencies):**
  - PowerPoint `.pptx`: the text of each slide in slide order under a `Slide N` line, and the
    speaker notes under `Notes:`.
  - Excel `.xlsx`: each sheet as `Sheet: <name>` followed by its non-empty rows, cells separated
    by tabs. A sheet is cut at 5,000 rows and 200 columns, a whole workbook at 200,000
    characters by default, and the text says so; set `LOCUS_SPREADSHEET_MAX_CHARS` to a higher number
    (or `0` for no limit) to index more. Dates come through as the
    number Excel stores.
  - OpenDocument `.odt`, `.ods` and `.odp` (LibreOffice and OpenOffice): the same text, sheet and
    slide rules.
  - `.epub` books in reading order, and `.rtf` documents (including Hebrew and other legacy code
    pages).
  - Jupyter `.ipynb` notebooks: the Markdown and code cells, not their outputs.
  - `.markdown`, `.mdx`, `.org`, `.tex` and `.tsv` text files.
  - `.log`, `.ini` and `.cfg` can be read too but are not indexed by default (logs are large and
    noisy, config files often hold credentials); list them in `LOCUS_EXTENSIONS`, together with the
    other extensions you want, to include them.
- **Safety for these files:** a zip member that unpacks to more than 50 MB (or 200 MB in total) is
  refused, as is any XML part that declares a DOCTYPE or entities. Password-protected files, DRM
  EPUBs and corrupt files are reported as errors by `locus index`, which goes on with the rest of
  the folder, like a damaged PDF. Their earlier chunks, if any, stay in the index.
- **A new help article for `locus_help`** (21 bundled now): "The assistant didn't use Locus, or the
  first remote question timed out". It says what to try today in a web AI app with many connectors
  (say "use Locus", name the connector, add a line to the project or custom instructions, switch off
  connectors you do not need, ask again after a cold start), without promising that the app will
  pick Locus.

### Changed

- **Assistants reach for Locus on their own:** the descriptions of `locus_search`,
  `locus_list_sources` and `locus_read_file`, and the server instructions, now say plainly that
  Locus covers the user's own documents, notes and files on their computer, and that an assistant
  should search it first whenever a question could be answered from that material (projects, plans,
  meetings, notes, drafts, reports, code), even when you do not say "Locus" or "my files". They also
  say what it is not for: general knowledge, current events and questions about the outside world.
  Before this, a Claude.ai chat asked "Which two documents disagree about the launch date?" searched
  Google Drive and past chats and never called Locus until it was told to. The descriptions stay
  static text: no folder or file names are added to them.

- **A faster first answer after `locus serve` starts:** the server now loads the search model and
  opens your index in a background thread the moment it starts (stdio, `--transport relay` and
  `--transport streamable-http`), instead of on your first question. A cold local model could take
  longer than Claude.ai or ChatGPT wait for the relay, so the first remote question failed with
  "did not answer within 25 seconds" and the retry worked. The connection is never delayed by it, a
  failure is only logged to stderr (the first question then does the work as before), a hosted
  embedder is not called, and nothing is created when you have not indexed anything yet. Turn it off
  with `LOCUS_WARMUP=0`.

### Unchanged, for the record

- Legacy binary Office files (`.doc`, `.xls`, `.ppt`), Apple iWork files and images are still not
  read, and a scanned PDF still has no text to index.
- A big workbook can be a lot of text to embed. On a hosted embedder or a Locus plan, run
  `locus estimate <folder>` before the first index of a folder with large spreadsheets.

## [0.1.1] - not published

Never published; these changes first ship in 0.1.3.

### Added

- **`locus_help`, a sixth read-only tool:** ask your assistant how to do something with Locus or
  what an error means, and it answers from help articles that ship inside the engine. It covers
  installing and updating, indexing, connecting each AI app, local and managed embeddings, plans,
  limits and the trial, API keys, what leaves your computer, cancelling, deleting an account,
  teams, common errors and how to reach a person. Each answer names the page on the Locus website
  it comes from. It works offline and without an account, and it never mixes in your own files.
- **Answers in your language:** `locus_help` and `locus_account_status` now end with a short note
  asking the assistant to relay the answer in the language of your conversation, keeping Locus's
  product terms in English in brackets. The help articles themselves are in English.

### Changed

- **Default address of Locus's hosted services:** `https://locusfiles.com` (was the temporary
  `https://locus-rwhy.vercel.app`). It is used only by the `managed` embedder, the relay transport
  and the support tools. Version 0.1.0 installs keep working against the old address. Set
  `LOCUS_API_BASE` to override it, as before.
- **Clearer tool descriptions:** each tool now says when to use it and which tool to use instead,
  so assistants pick `locus_search` for your files and the support tools for questions about Locus.
  `locus_account_status` points to `locus_help` for how plans work, and `locus_diagnose_connection`
  reports how many help articles are bundled.
- **Wording about managed embeddings:** the notice `locus index` shows before it sends anything
  now says that, on managed plans, your search queries pass through Locus's relay to Voyage AI
  too, not only chunk text. This is what already happened; the notice now says it.

### Fixed

- `locus serve --transport relay` without the `relay` extra installed now exits with code 2 and
  prints the install command, instead of a traceback and exit code 1.

### Unchanged, for the record

- The relay transport still runs only remote requests the hosted relay has signed, and still
  exits at start while the relay publishes no signing key.

## [0.1.0] - 2026-09-29

First public release.

### Added

- **Install from PyPI** as `locusfiles` with pipx or `uv tool`. Extras:
  - `local`: on-device embeddings (sentence-transformers; downloads PyTorch);
  - `relay`: a Locus plan (managed embeddings, remote connection), no PyTorch;
  - `voyage`, `openai`: embed with your own provider key.
  Python 3.11 or newer. macOS and Linux are the tested platforms; Windows is not yet verified.
- **Indexing:**
  - `locus index <folder> [--prune]` parses, chunks, embeds and indexes a folder into a local
    Chroma store under `~/.locus` (`LOCUS_DATA_DIR`). Only chunk text, vectors and metadata are
    stored there, never copies of your files.
  - Re-runs skip unchanged files (content hash); `--prune` removes files that no longer exist.
  - `--dry-run`, and `locus estimate <folder>`, show what would be indexed and sent before anything
    is embedded.
  - With a hosted embedder, `locus index` shows what will be sent and where, and asks first
    (`--yes` to skip the prompt).
- **Search and serving:**
  - `locus query "<question>" -k 5` searches from the terminal.
  - `locus serve` runs the MCP server over stdio for local MCP clients (Claude Desktop, Claude Code,
    Cursor and others that can start a local server), with the tools `locus_search`,
    `locus_list_sources` and `locus_read_file`.
  - Every search result carries the file `path` and `chunk_index`, so the assistant can cite its
    source.
  - `locus_read_file` reads only files that are already in the index.
  - Two support tools: `locus_account_status` and `locus_diagnose_connection`.
- **Keeping the index current:** `locus watch <folder>` indexes a folder and then re-indexes it
  when files change.
- **Diagnostics:** `locus doctor` checks Python, packages, settings, the data directory and an
  embedder round trip. `locus stats` shows what is indexed.
- **Embedders:**
  - `local`: bge-small, English-only; the default.
  - `managed`: a Locus plan with `LOCUS_API_KEY`.
  - `voyage` and `openai`: your own key.
  One embedding model per index; switching models means re-indexing into a new collection.
- **Notion:** `locus sync-notion` pulls and indexes Notion pages. It needs your own Notion
  integration: set `NOTION_ACCESS_TOKEN`, or `NOTION_CLIENT_ID` and `NOTION_CLIENT_SECRET` for a
  one-time OAuth sign-in.
- **Remote transports for web assistants:**
  - `locus serve --transport relay`: outbound-only, through Locus's hosted relay. Needs a Locus
    plan, `LOCUS_API_KEY`, `LOCUS_MCP_RELAY_SUPABASE_ANON_KEY` (a public value) and the `relay`
    extra. The engine runs only remote requests the relay has signed.
  - `--transport streamable-http`: for a tunnel you run yourself; needs `LOCUS_MCP_TOKEN`.
  - Web assistants are not yet verified end to end with this release.
- **Licence:** FSL-1.1-ALv2. Each version converts to Apache-2.0 two years after it is made
  available. The wheel and sdist ship the licence, a NOTICE and the third-party licence inventory.

### Deprecated

- `locus_list_sources`' `prefix` argument is an alias for `path_prefix`. It is kept for the 0.1.x
  releases and removed in 0.2.

### Known limitations

- Windows is not yet verified.
- The relay transport exits at start ("the Locus relay published no request-signing key") until
  the hosted relay signs requests. That is switched on server side; no new release is needed.
- The engine reaches Locus's hosted services, which are used only by the `managed` embedder, the
  relay transport and the two support tools, at a temporary address
  (`https://locus-rwhy.vercel.app`). A later release moves the default to the permanent domain.
  The temporary address is not redirected for these requests when the domain moves, and
  `LOCUS_API_BASE` overrides the address.
