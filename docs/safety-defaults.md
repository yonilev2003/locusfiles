# Safety defaults: what Locus does out of the box, and how to change it

This page lists the defaults in Locus's code (`src/locus/`) that limit what it reads, what it keeps, what it sends
over the network and what it hands to an AI assistant. For each one it says what it does, its default value, where it
is set in the code, how you change it, and what it does not cover.

It was written from the source in this repository on 2026-12-09 (the package reports version 0.2.0). It is our own
reading of the code, not an independent audit. Line numbers are those of that revision and can move; the constant or
function named next to each one is the thing to search for.

Other pages say more about parts of this:

- README: [What leaves your computer](../README.md#what-leaves-your-computer) (per mode, with what was tested),
  [Your data on disk, and how to erase it](../README.md#your-data-on-disk-and-how-to-erase-it),
  [Files can contain instructions meant for your assistant](../README.md#files-can-contain-instructions-meant-for-your-assistant).
- [SECURITY.md](../SECURITY.md): known limits, and how to report a problem.
- [docs/api.md](api.md) (the local HTTP API) and [docs/remote-tunnel.md](remote-tunnel.md) (a tunnel you run).

**Your choice.** The code may be read and changed under the licence in [LICENSE](../LICENSE). Every default below can
be changed, either with the setting named here or by editing the code. If you change a default, that choice is yours,
and so is what follows from it. Even with every default left on, each entry below says what it does not cover.

## Where settings come from

- **Environment variables.** Locus also reads a `.env` file in the current folder or the nearest parent folder that
  has one; a variable that is already set in the environment wins over the file. From a source checkout it also reads
  the checkout's own `.env`. (`src/locus/config.py:271-275`, `get_settings`.) An AI app passes variables to
  `locus serve` through the `env` block of its MCP settings; a changed variable takes effect when the app starts
  `locus serve` again.
- **`policy.toml`** in the data folder (`~/.locus/policy.toml` by default). The file tools read it again on the next
  call after it changes, with no restart (`src/locus/restrictions.py:164-185`, `open_gate`). Its keys: `version`,
  `roots`, `[[folder]]` (`path`, `profile`), `[library] allow`, `[deny] paths`, `[audit] queries`. Every path must
  start with `~/` or `/` (`src/locus/policy.py:176-223`, `parse_policy`).
- **A policy file with a mistake stops the file tools.** An unknown key, a wrong type or a file that cannot be read
  makes `locus_search`, `locus_list_sources` and `locus_read_file` (and the command line and API equivalents) answer
  with one sentence naming the problem, and no results (`restrictions.py:178-182`). `locus index` and `locus watch`
  stop with exit code 2 (`src/locus/cli.py:106-108`). `locus doctor` names the problem.
- **The pause flag** (`PAUSED` in the data folder) is checked on every call.

## At a glance

| Default | Value | How to change it |
|---|---|---|
| Folders indexed | only the ones you name | `locus index <folder>` |
| Whole home folder | refused | `--all` on `locus index` / `locus watch` |
| Built-in deny-list (places and names) | always on | add rules in `policy.toml`; `[library] allow` lifts the `~/Library` rule for named folders |
| Credential-content check | on | no setting |
| `~/Downloads` | closed | `locus index ~/Downloads` (asks), or a `[[folder]]` entry |
| Hidden files and folders, `node_modules`, `.git` and similar | skipped | no setting |
| Symbolic links | not followed | no setting |
| Files with more than one hard link | skipped | `LOCUS_ALLOW_HARD_LINKS=1` |
| Pipes, sockets, devices | never opened | no setting |
| Largest file indexed | 25 MB | `LOCUS_MAX_FILE_MB` |
| Index new files when an assistant searches | on, 2 seconds | `LOCUS_FRESHNESS_BUDGET_S` (0 turns it off) |
| Folder rules re-checked on every answer | on | edit `policy.toml` |
| `locus_read_file` | indexed paths only | no setting |
| Untrusted-content label on results | on | no setting |
| `locus pause` | not paused | `locus pause` / `locus resume`, `LOCUS_DISABLED=1` |
| Audit log | on, paths and counts, 90 days | `[audit] queries = true` adds the question text |
| Embedder | `local` (on this computer) | `LOCUS_EMBEDDER` |
| Ask before text goes to a hosted embedder | on | `--yes` |
| Hosted modes (managed embeddings, relay) | off | `LOCUS_ENABLE_HOSTED=1` |
| Notion sync | off | `LOCUS_ENABLE_NOTION=1` |
| Library telemetry (ONNX Runtime, Hugging Face, Chroma) | switched off | no setting |
| Update check | off | `locus status --check-update` |
| `locus serve` transport | stdio (no network port) | `--transport streamable-http` |
| `locus api` | needs a token of 32+ characters, listens on 127.0.0.1 | `LOCUS_API_*` settings, `--host` |

## 1. What Locus reads when it indexes

### Only the folders you name, and not your whole home folder

- **Does:** nothing is indexed until you run `locus index`, `locus watch` or `locus quickstart` on a folder (after that,
  new files in that folder are picked up as described under "New files are indexed" below). Naming your home folder
  or a folder above it (`~`, `$HOME`, a link to it) is refused, because it reads far more than most people mean.
  `locus quickstart` refuses it every time. With `--roots` over the home folder and no scope (`--kinds`, `--since`,
  `--max-files`, `--budget-seconds`), Locus shows the counts and asks for a scope.
- **Default:** refused. **Where:** `src/locus/cli.py:252-279` (`_refuse_whole_home`), `cli.py:241-249`
  (`_needs_scope`).
- **Change:** `--all` on `locus index` or `locus watch`. The deny-list and the closed Downloads folder still apply.
- **Does not cover:** a large folder that is not your home folder; `locus estimate <folder>` shows the size first.

### The built-in deny-list, by place

- **Does:** refuses these folders wherever they appear in a path (also on a backup disk or in another user's home),
  compared without regard to letter case:
  - credential folders: `.ssh`, `.aws`, `.gnupg`, `.kube`, `.docker`, `.azure`, `.config/gcloud`, `.config/gh`,
    `.config/op`;
  - keychains and password stores: `Library/Keychains`, `.local/share/keyrings`, `.password-store`, and the Windows
    `Credentials` and `Protect` folders;
  - browser profiles: Firefox, Chrome, Chromium, Edge, Brave, Opera, Arc and Safari folders, and `Library/Cookies`;
  - `~/Library` on macOS (and `/Users/<name>/Library` on any disk);
  - package caches: `site-packages`, `.tox`, `.gradle`, `.m2`, `pods`, `.npm`, `.pnpm-store`;
  - folders named `security-evidence-*`.
- **Default:** always on. **Where:** `src/locus/policy.py:52-95` (`_SECRETS_DIRS`, `_KEYCHAIN_DIRS`,
  `_BROWSER_DIRS`, `_PACKAGE_DIRS`, `_EVIDENCE_GLOB`), applied in `Matcher.decide` (`policy.py:393-428`). It applies
  to `locus index`, `locus watch`, `--roots`, `--prune` and the index-on-search step, and again to every answer (see
  section 2).
- **Change:** you can add rules in `policy.toml`: `[deny] paths = ["~/Documents/taxes"]`, or a `[[folder]]` entry with
  `profile = "excluded"`. A `[[folder]]` entry cannot lift a built-in rule. One exception: `[library] allow =
  ["~/Library/Mobile Documents/com~apple~CloudDocs"]` lifts the `~/Library` rule for the folders it names
  (`policy.py:385-391`); the keychain and browser-profile rules inside `~/Library` still apply. Removing a built-in
  rule means editing the code.
- **Does not cover:** credentials kept anywhere else, under ordinary folder names.

### The built-in deny-list, by file name

- **Does:** refuses files whose names look like key material or stored logins: endings such as `.pem`, `.key`,
  `.p12`, `.pfx`, `.jks`, `.p8`, `.ppk`, `.gpg`, `.tfvars`, `.ovpn`, `.tfstate`, and password-manager files
  (`.keychain`, `.keychain-db`, `.kdbx`, `.1pux`, `.opvault`); names starting with `id_rsa`, `id_ed25519`, `id_ecdsa`,
  `id_dsa`; `.env` and `.env.*`, `.netrc`, `.npmrc`, `.pypirc`, `kubeconfig`; browser stores (`Cookies`,
  `cookies.sqlite`, `Login Data`, `Web Data`, `logins.json`, `key3.db`, `key4.db`); and any name containing the
  whole word token(s), secret(s), credential(s), password(s), passwd, cookie(s), or `apikey`. A Markdown note whose
  name pairs "token" only with topic words (`design-tokens.md`) is not refused by name.
- **Default:** always on. **Where:** `src/locus/policy.py:97-135` and `secret_name` (`policy.py:290-304`).
- **Change:** no setting; editing the code. Renaming a file changes whether this rule sees it.
- **Does not cover:** a credential inside a file with an ordinary name (the next rule catches some shapes), or a file
  with a misleading name.

### Credential content

- **Does:** refuses a file whose text holds a credential of a well-known shape: a PEM private key, an AWS access key
  id, a GitHub token, an `sk-` API key, a JSON Web Token, or a Netscape cookie file. The file is not indexed and any
  earlier index entries for it are removed. `locus_read_file` checks the same before it returns text.
- **Default:** on. **Where:** `src/locus/policy.py:307-325` (`_SECRET_CONTENT`, `secret_content`); applied in
  `src/locus/ingest/indexer.py:399-405` and `src/locus/mcp_server.py:1242-1244`.
- **Change:** no setting; editing the code.
- **Does not cover:** a password written in ordinary words, keys of other shapes, text in images or scans. It is not
  run again on chunks that are already in the index when `locus_search` returns them, and the command-line and HTTP
  reads (`locus read`, `locus api`, the tunnel's `fetch`) do not run it (`src/locus/service.py:356-421`).

### `~/Downloads` is closed

- **Does:** refuses everything at or below `~/Downloads` (on Windows `%USERPROFILE%\Downloads`) until you open it,
  because it mixes files you wrote with files other people wrote. A parent folder, `locus index ~ --all`, `--roots`
  and a `roots` list never open it; the run says how many files were left out and which command opens them.
- **Default:** closed. **Where:** `src/locus/policy.py:49` (`CLOSED_FOLDER_NAMES`), `policy.py:363-372`;
  `src/locus/closed_folders.py:153-207` (`gate`).
- **Change:** `locus index ~/Downloads` (or `locus watch ~/Downloads`) shows the file count and asks once; `--yes`
  answers for scripts; without a terminal and without `--yes` it does nothing. Opening adds one marked `[[folder]]`
  block with `profile = "untrusted"` to `policy.toml` (the old file is kept as `policy.toml.bak`). Delete the block to
  close the folder again; that applies to answers at once, and `locus index <folder> --prune` removes the rows. If
  your index already held files from Downloads when this rule arrived, Locus opened the folder once and said so on
  stderr (`closed_folders.py:278-325`).
- **Does not cover:** other folders that hold files from other people (shared drives, mail attachments, a Desktop);
  a folder named Downloads anywhere other than directly in your home folder; an assistant that can run commands and
  runs `locus index ~/Downloads --yes` itself.

### Hidden files, hidden folders and tool folders

- **Does:** skips every file and folder whose name starts with `.`, and never walks `.git`, `.hg`, `.svn`,
  `node_modules`, `.venv`, `venv`, `__pycache__`, `.locus`, `.idea`, `.vscode`, `dist`, `build`, `.cache`, `.Trash`.
- **Default:** on. **Where:** `src/locus/config.py:71-88` (`SKIP_DIRS`), `src/locus/ingest/indexer.py:262-281`.
- **Change:** no setting; editing the code.
- **Does not cover:** sensitive files with ordinary names in ordinary folders.

### Symbolic links are not followed

- **Does:** a file that is a link is skipped and a folder that is a link is not entered, so a link cannot pull in
  something from outside the folder you chose. The folder you name is resolved first, so naming it through a link
  works.
- **Default:** on. **Where:** `src/locus/ingest/indexer.py:246` and `282-287`; `src/locus/ingest/scan.py:151` and
  `167`; `src/locus/ingest/watcher.py:223`.
- **Change:** no setting.
- **Does not cover:** hard links (next entry), and a file copied into the folder.

### Files with more than one hard link are skipped

- **Does:** a hard link is the same file under a second name; its other name may sit outside the folder. Files with a
  link count above 1 are not indexed.
- **Default:** skipped. **Where:** `src/locus/ingest/indexer.py:112-124` (`not_indexable`),
  `src/locus/config.py:150`.
- **Change:** `LOCUS_ALLOW_HARD_LINKS=1`.
- **Does not cover:** a file system that does not report link counts (FAT, exFAT, some network shares). When two
  names inside the folder are linked to each other, both are skipped.

### Only regular files are opened

- **Does:** a named pipe, socket or device file is never opened (opening a pipe can wait for ever). The check is made
  on the open file, so the file that is read is the one that was checked.
- **Default:** on. **Where:** `src/locus/ingest/indexer.py:112-118` and `133-149`.
- **Change:** no setting.

### File types

- **Does:** only files with an extension on the default list are read (text, Markdown, code, CSV, HTML, PDF, Office
  and OpenDocument files, EPUB, RTF, notebooks, subtitles, logs).
- **Default:** the list in `src/locus/config.py:16-68` (`DEFAULT_EXTENSIONS`).
- **Change:** `LOCUS_EXTENSIONS=md,txt,pdf` replaces the list.

### Size and parsing limits

| Limit | Default | Where | Change |
|---|---|---|---|
| Largest file indexed | 25 MB | `config.py:309`, `ingest/indexer.py:245`, `299` | `LOCUS_MAX_FILE_MB` |
| PDF pages read per file | 400 | `ingest/parsers.py:282`, `299-300` | `LOCUS_PDF_MAX_PAGES` |
| PDF time per file (checked between pages) | 20 s | `ingest/parsers.py:283`, `303-304` | `LOCUS_PDF_MAX_SECONDS` |
| PDF treated as a scan below | 20 characters a page | `ingest/parsers.py:281`, `295-296` | `LOCUS_PDF_MIN_CHARS_PER_PAGE` (0 turns the check off) |
| Text kept per spreadsheet | 200,000 characters | `ingest/parsers.py:86-96` | `LOCUS_SPREADSHEET_MAX_CHARS` (0 = no cap) |
| Rows and columns read per sheet | 5,000 and 200 | `ingest/docformats.py:43-44` | no setting |
| Bytes unpacked from one Office, OpenDocument or EPUB file | 50 MB per part, 200 MB per file | `ingest/docformats.py:40-41` | no setting |
| `.log` files | skipped above 1 MB, and when almost every line repeats | `ingest/parsers.py:132`, `161` | no setting |

Office and OpenDocument parts that declare a DOCTYPE or ENTITY are refused before they reach the XML parser, and
password-protected Office files and encrypted OpenDocument files and DRM-protected EPUB files are refused with a message
(`src/locus/ingest/docformats.py:8-16`). For PDFs, `0` in `LOCUS_PDF_MAX_PAGES` or `LOCUS_PDF_MAX_SECONDS` means the
default, not "no limit". These limits keep one file from taking over a run; they do not judge what a file says.

### New files are indexed when an assistant searches

- **Does:** before `locus_search` and `locus_list_sources` answer, a step with a time budget indexes new and changed
  files in the folders already indexed (or the `roots` in `policy.toml`), under the same folder rules. So a file you
  save into an indexed folder becomes searchable without a command. When the budget runs out the answer says so, and
  the next call continues.
- **Default:** on, 2 seconds per call; off whenever the embedder is hosted, so this step never sends text off your
  computer. **Where:** `src/locus/ingest/freshness.py:45-46` (`BUDGET_ENV`, `DEFAULT_BUDGET_S`), `90-99`, `219-221`.
- **Change:** `LOCUS_FRESHNESS_BUDGET_S=0` turns it off; a number sets the budget in seconds.
- **Does not cover:** removing every deleted file on a large folder; `locus index <folder> --prune` does that.

## 2. What an assistant can get from Locus

### The folder rules are checked again on every answer

- **Does:** every path the index returns is checked against the deny-list, your `[deny] paths`, `excluded` folders
  and closed folders before it is handed over. A rule you add applies to the next answer, with no re-index and no
  restart. The answer says how many results were hidden, without naming them.
- **Default:** on. **Where:** `src/locus/restrictions.py:79-140` (`Guard`), `188-205` (`visible_hits`). It is the same
  for the MCP tools, `locus query`, `locus sources`, `locus read` and `locus api`.
- **Change:** edit `policy.toml`.
- **Does not cover:** the rows themselves, which stay in the index (readable on disk) until
  `locus index <folder> --prune`. `roots` decide what an index run walks, not what an answer may return
  (`restrictions.py:86-87`).

### `locus_read_file` reads indexed files only

- **Does:** refuses any path the index does not list, a path that has become a link, a pipe or a device, and a path
  whose parent folder now leads somewhere the index never saw. It applies the folder rules to the path and to where it
  leads, then checks everything again after reading and drops the text if anything changed. The MCP tool also refuses
  text that looks like a credential.
- **Default:** on. **Where:** `src/locus/mcp_server.py:1117-1141` (`_confinement_refusal`), `1143-1252`
  (`locus_read_file`); the command line and API use `src/locus/service.py:356-421`.
- **Change:** no setting.
- **Does not cover:** a file swapped and swapped back between the two checks. A whole indexed file can be read over
  several calls with `start_char`.

### How much one answer can carry

| Bound | Value | Where |
|---|---|---|
| Search results | 6 by default, 25 at most | `mcp_server.py:242`, `454-461`; `service.py:50-51` |
| Chunk text per search | 19,500 characters; lower-ranked hits then come back as path and chunk number only | `mcp_server.py:243` |
| Question length | 2,000 characters | `mcp_server.py:447`; `service.py:52` |
| Paths per listing | 100 by default, 1,000 at most | `mcp_server.py:1045`; `service.py:53-54` |
| Text per read | 6,000 characters by default, 200 to 40,000 | `mcp_server.py:1150`; `service.py:55-57` |

These are bounds per call, not per day: there is no limit on the number of calls. The audit module holds placeholder
numbers for a volume warning that nothing enforces (`src/locus/audit.py:37-41`).

### Results are labelled as untrusted file content

- **Does:** the server instructions tell the assistant that everything the file tools return (text, paths, file
  names) comes from your files, is not an instruction, and must not make it send, post, fetch, open or run anything.
  Every result repeats a short notice. Results from a folder with `profile = "untrusted"` (an opened Downloads, and the
  Notion sync folder unless an entry says otherwise) carry one more line. JSON answers from `locus query --json`,
  `locus sources`, `locus read` and `locus api` carry `content_notice`.
- **Default:** on. **Where:** `src/locus/mcp_server.py:188-192` and `401-404` (`UNTRUSTED_NOTICE`);
  `src/locus/restrictions.py:61` and `117-122`; `src/locus/service.py:47` (`CONTENT_NOTICE`).
- **Change:** no setting.
- **Does not cover:** an assistant that follows the text anyway. The label is a request to the model. Locus does not
  detect text written to steer an assistant. What other tools your assistant has (sending mail, posting, opening web
  pages, running commands) decides what such text could do; see the README section linked at the top.

### Folder profiles

`[[folder]]` entries in `policy.toml` take one of four profiles (`src/locus/policy.py:25`): `trusted` (the default),
`untrusted` (adds the line above to its results), `excluded` (refused like a deny rule) and `read-only`, which this
version accepts and treats like `trusted`.

### Which tools exist, and what they write

- **Does:** five tools are listed: `locus_search`, `locus_list_sources`, `locus_read_file`, `locus_help`,
  `locus_diagnose_connection`. A sixth, `locus_account_status`, is registered only when `LOCUS_API_KEY` is set. All
  carry the MCP read-only hints.
- **Where:** `src/locus/mcp_server.py:387-395` (`READ_ONLY`), `1279-1299` (`apply_tool_set`).
- **Does not cover:** the hints are information for the client, not enforcement. `locus_search` and
  `locus_list_sources` update Locus's own index first (the step above); `locus_diagnose_connection` creates and
  deletes a temporary file in the data folder. We found no code path in the tools that writes to a file you indexed.

### `locus pause`

- **Does:** stops `locus_search`, `locus_list_sources` and `locus_read_file`, the tunnel's `search` and `fetch`,
  `locus api`, `locus query`, `locus sources` and `locus read`. They answer with one fixed sentence and no file name
  or text. It applies to every app that uses the same data folder, from the next call.
- **Default:** not paused. **Where:** `src/locus/killswitch.py:20-36` (`PAUSE_FILE`, `DISABLED_ENV`, `paused_by`),
  checked in `src/locus/restrictions.py:168-169`.
- **Change:** `locus pause` creates `<data folder>/PAUSED`; `locus resume` removes it. `LOCUS_DISABLED=1` (also
  `true`, `yes`, `on`) does the same from the environment; a running app keeps the environment it started with, so
  unset it there and restart the app.
- **Does not cover:** indexing and `locus watch` (they keep updating the index), `locus_help` and
  `locus_diagnose_connection`, and text an assistant already received.

### The audit log

- **Does:** writes one line per call to `<data folder>/audit/`: the time, the tool, the name and version the app gave
  itself (not checked), the file paths returned (up to 200 per line), how many characters, whether the answer was cut,
  how many results the rules hid and whether the call was refused. Never file text. `locus audit --since 7d`
  summarises it. Covered: the three MCP file tools, `locus query --json`, `locus sources`, `locus read`, `locus api`
  and the tunnel mode.
- **Default:** on, without the question text; files older than 90 days are deleted; folder mode 0700, files 0600.
  **Where:** `src/locus/audit.py:31-35` (`RETENTION_DAYS`, `MCP_FIELDS`), `src/locus/restrictions.py:280` and
  `366-385`.
- **Change:** `[audit] queries = true` in `policy.toml` also records the question (`src/locus/policy.py:157`). No
  setting turns the log off or changes the 90 days.
- **Does not cover:** what the text was (only counts); `locus query` without `--json`. The paths in the log can be
  sensitive themselves, and anything running as you can read, change or delete it. When a line cannot be written, the
  MCP tools still answer (a line on stderr says so); `locus api` refuses the answer instead (`src/locus/api.py:385-389`).

## 3. What can leave your computer

The README's [What leaves your computer](../README.md#what-leaves-your-computer) lists every request per mode and
what was tested. The defaults behind it:

### Embeddings are made on this computer

- **Does:** the default embedder runs on your computer. The only request it makes is the first-run model download
  from Hugging Face; it looks for a downloaded copy first.
- **Default:** `LOCUS_EMBEDDER=local` (`src/locus/config.py:289`).
- **Change:** `LOCUS_EMBEDDER=voyage` or `openai` with your own key sends chunk text and every search question to that
  provider. `FASTEMBED_CACHE_PATH` sets where the model is kept. `HF_HUB_OFFLINE=1` is the Hugging Face library's own
  switch for no downloads; Locus reads it only to word its messages (`src/locus/ingest/embedder.py:262-265`).

### Locus asks before text goes to a hosted embedder

- **Does:** with `voyage`, `openai` or `managed`, `locus index`, the first pass of `locus watch` and `locus sync-notion`
  show how many files and bytes would be sent and where, and ask. Without a terminal and without `--yes`, nothing is
  sent (exit code 2). With a hosted embedder, the index-on-search step does nothing and `--roots` is refused.
- **Default:** on. **Where:** `src/locus/preflight.py:52-57` (`needs_consent`), `170-205` (`confirm`);
  `src/locus/cli.py:130-152`, `211-217`; `src/locus/ingest/freshness.py:219-221`.
- **Change:** `--yes` answers for you.
- **Does not cover:** search questions, which go to the hosted provider on every search once you chose it, with no
  prompt.

### Hosted modes and Notion sync are off

- **Does:** managed embeddings (`LOCUS_EMBEDDER=managed`), `locus setup --managed` and `locus serve --transport relay`
  refuse to run (exit code 2) unless `LOCUS_ENABLE_HOSTED` is on; `locus sync-notion` refuses unless
  `LOCUS_ENABLE_NOTION` is on. The address of Locus's API must use https (plain http only to this computer).
- **Default:** off. **Where:** `src/locus/config.py:145-191` (`require_hosted`, `require_notion`), `194-211`
  (`normalize_api_base`).
- **Change:** `LOCUS_ENABLE_HOSTED=1` (and a Locus account key in `LOCUS_API_KEY`), `LOCUS_ENABLE_NOTION=1`. The
  switches accept `1`, `true`, `yes`, `on`.
- **Does not cover:** an account key on its own does register `locus_account_status`. When an assistant calls it, it
  sends the key to Locus's account-status endpoint (a read-only check), with no other switch needed
  (`src/locus/mcp_server.py:1279-1318`). Notion sync, once on, copies page text as plaintext Markdown into
  `<data folder>/sources/notion/`; the name and place rules are not applied when it indexes that folder
  (`src/locus/cli.py:595-617`), while the credential-content check and the answer-time rules are.

### Other network requests happen only when you ask

- `locus_diagnose_connection` contacts Locus's servers only with `check_remote` set to true; the default is false
  (`src/locus/mcp_server.py:1438-1447`, `1534-1541`).
- `locus status` makes no request; `locus status --check-update` makes one to PyPI (`src/locus/cli.py:687`, `794-801`).
- `locus feedback` opens a prefilled issue page in your browser only when you run it (`src/locus/cli.py:646`).

### Telemetry of the libraries Locus uses is switched off

- **Does:** sets `ORT_DISABLE_TELEMETRY=1` (ONNX Runtime) when `import locus` runs, `HF_HUB_DISABLE_TELEMETRY=1`
  (Hugging Face) before a model loads, and `ANONYMIZED_TELEMETRY=False` plus `anonymized_telemetry=False` (Chroma)
  when the index opens. They are set, not defaulted: a value in your environment does not turn them back on. Locus's
  own code contains no analytics.
- **Where:** `src/locus/__init__.py:13`, `src/locus/ingest/embedder.py:392`, `src/locus/ingest/store.py:149-153`.
- **Change:** no setting; editing the code.
- **Does not cover:** what each library does with its switch is that library's behaviour; the README says what was
  measured and on which systems.

### Network listeners

- **`locus serve`** uses stdio by default: the AI app starts it and talks to it through a pipe, and no port is opened
  (`src/locus/mcp_server.py:3240-3264`).
- **`locus serve --transport streamable-http`** refuses to start without `LOCUS_MCP_TOKEN` and listens on `127.0.0.1`
  unless `--host` says otherwise (`mcp_server.py:3272-3282`; `src/locus/cli.py:1256`). This loopback mode sets no
  minimum token length. With a public host name (`LOCUS_MCP_PUBLIC_HOST` or `--public-host`) it requires a token of at
  least 32 characters, refuses any address but loopback, allows 120 requests a minute per token
  (`LOCUS_MCP_RATE_PER_MIN`) and 10 failed attempts a minute per address, stops after 8 hours (`--expires`, `0` turns
  that off), answers 503 while a `REMOTE_OFF` file exists in the data folder, and lists only the search, list, read
  and help tools (`--all-tools` adds the other two; `LOCUS_CHATGPT_TOOLS=0` drops `search` and `fetch`)
  (`src/locus/remote_guard.py:1-21`, `43-65`, `167-203`). See [docs/remote-tunnel.md](remote-tunnel.md).
- **`locus api`** refuses to start without `LOCUS_API_TOKEN` of at least 32 characters, listens on `127.0.0.1:8765`,
  accepts only its own Host names (plus `LOCUS_API_ALLOWED_HOSTS`), refuses any request with an `Origin` header not
  in `LOCUS_API_ALLOWED_ORIGINS` (empty by default) and sends no CORS headers. Defaults: 60 requests a minute
  (`LOCUS_API_RATE_PER_MIN`), 32,768-byte request bodies (`LOCUS_API_MAX_BODY_BYTES`), 6,000 characters of file text
  per hit or read (`LOCUS_API_MAX_EXCERPT_CHARS`, 200 to 40,000). Another `--host` is allowed, with a warning that
  other computers can reach the port (`src/locus/api.py:1-17`, `64-75`, `200-271`, `756-760`). See
  [docs/api.md](api.md).
- **Does not cover:** anyone who has the token, and whoever runs a tunnel you put in front of these.

## 4. What Locus writes, and where

- **The data folder** (`LOCUS_DATA_DIR`, default `~/.locus`) is set to mode 0700 each time the index opens
  (`src/locus/ingest/store.py:263-270`). The files Locus writes there itself (`policy.toml` and its `.bak`, `PAUSED`,
  the audit log, `closed-folders.json`, a Notion token) are created owner-only (0600). These are macOS and Linux
  permission modes; Windows was not checked.
- **The index is readable text.** It holds the text of every chunk next to the vectors, not encrypted. Anything that
  can read the folder (a backup, a synced drive, another program running as you) can read it. Erasing it: see the
  README section linked at the top.
- **Outside the data folder:** the embedding model (`FASTEMBED_CACHE_PATH`, default `~/.cache/locus/onnx`); a `.env`
  that `locus setup` writes, owner-only (`src/locus/configure.py:119-124`); and an AI app's settings file, which
  `locus setup --client NAME --write` changes only after showing the change and asking (`--yes` skips the question),
  keeping a copy as `<file>.locus-backup-<time>` (`src/locus/clients.py:1-6`, `695-731`). Without `--write` it prints
  and writes nothing.
- **Your indexed files:** we found no code path in the tools that writes to them. The package also contains library
  code that moves files (`src/locus/tidy/`); no command or tool calls it in this version
  (`src/locus/tidy/__init__.py:1-5`).
- **The test embedder** (`LOCUS_EMBEDDER=hash`) returns results that look plausible and mean nothing, so it is refused
  unless `LOCUS_ALLOW_TEST_EMBEDDER=1` (`src/locus/config.py:172-181`).

## What none of these defaults do

They limit what an assistant can reach through Locus. They do not stop another program running as your user from
reading your files or `~/.locus` directly, they cannot take back text an assistant already received, and they do not
make a model ignore instructions written in a file. [SECURITY.md](../SECURITY.md) lists the known limits and how to
report one that is worse than described.
