# Safety defaults: what Locus does out of the box, and how to change it

This page lists the defaults in Locus's code (`src/locus/`) that limit what it reads, what it keeps, what it sends
over the network and what it hands to an AI assistant. For each one it says what it does, its default value, where it
is set in the code, how you change it, and what it does not cover.

It was written from the source in this repository on 2026-12-09, for 0.2.1, and brought up to date for 0.2.3 on
2026-12-13: two new defaults below (cloud-only files are skipped, Windows directory junctions are not followed) were
added, and every file:line citation was carried over to the 0.2.3 source by a line-by-line comparison of each cited file
with the 0.2.1 revision. It is our own reading of the code, not an independent audit. Line numbers can move again; the
constant or function named next to each one is the thing to search for.

Other pages say more about parts of this:

- Full guide: [What leaves your computer](guide.md#what-leaves-your-computer) (per mode, with what was tested),
  [Your data on disk, and how to erase it](guide.md#your-data-on-disk-and-how-to-erase-it),
  [Files can contain instructions meant for your assistant](guide.md#files-can-contain-instructions-meant-for-your-assistant).
- [SECURITY.md](../SECURITY.md): known limits, and how to report a problem.
- [docs/api.md](api.md) (the local HTTP API) and [docs/remote-tunnel.md](remote-tunnel.md) (a tunnel you run).

**Your choice.** The code may be read and changed under the licence in [LICENSE](../LICENSE). Every default below can
be changed, either with the setting named here or by editing the code. If you change a default, that choice is yours,
and so is what follows from it. Even with every default left on, each entry below says what it does not cover.

## Where settings come from

- **Environment variables.** Locus also reads a `.env` file in the current folder or the nearest parent folder that
  has one; a variable that is already set in the environment wins over the file. From a source checkout it also reads
  the checkout's own `.env`. (`src/locus/config.py:309-313`, `get_settings`.) An AI app passes variables to
  `locus serve` through the `env` block of its MCP settings; a changed variable takes effect when the app starts
  `locus serve` again.
- **`policy.toml`** in the data folder (`~/.locus/policy.toml` by default). The file tools read it again on the next
  call after it changes, with no restart (`src/locus/restrictions.py:186-207`, `open_gate`). Its keys: `version`,
  `roots`, `[[folder]]` (`path`, `profile`), `[library] allow`, `[deny] paths`, `[audit] queries`. Every path must
  start with `~/` or `/`; on Windows a drive path (`C:/Users/me/Notes`), a share (`\\server\share`) or `~\` is also
  accepted (`src/locus/policy.py:226-284`, `_check_path_text`, `parse_policy`).
- **A policy file with a mistake stops the file tools.** An unknown key, a wrong type or a file that cannot be read
  makes `locus_search`, `locus_list_sources` and `locus_read_file` (and the command line and API equivalents) answer
  with one sentence naming the problem, and no results (`restrictions.py:200-204`). `locus index` and `locus watch`
  stop with exit code 2 (`src/locus/cli.py:107-109`). `locus doctor` names the problem.
- **The pause flag** (`PAUSED` in the data folder) is checked on every call.

## At a glance

| Default | Value | How to change it |
|---|---|---|
| Folders indexed | only the ones you name | `locus index <folder>` |
| Whole home folder | refused | `--all` on `locus index` / `locus watch` |
| Built-in deny-list (places and names) | always on | add rules in `policy.toml`; `[library] allow` lifts the `~/Library` rule for named folders |
| Credential-content check (indexing, every read, search results) | on | no setting |
| `~/Downloads` | closed | `locus index ~/Downloads` (asks), or a `[[folder]]` entry |
| Hidden files and folders, Office `~$` lock files, `node_modules`, `.git` and similar | skipped | no setting |
| Symbolic links | not followed | no setting |
| Windows directory junctions | not followed | no setting |
| Files with more than one hard link | skipped | `LOCUS_ALLOW_HARD_LINKS=1` |
| Files that exist only in the cloud (OneDrive, iCloud Drive placeholders) | skipped, counted | `LOCUS_INCLUDE_ONLINE_ONLY=1` |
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
| A `LOCUS_API_KEY` that cannot be a key (control character, non-ASCII, under 8 characters) | refused before any request | set the key again |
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
- **Default:** refused. **Where:** `src/locus/cli.py:264-291` (`_refuse_whole_home`), `cli.py:253-261`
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
- **Default:** always on. **Where:** `src/locus/policy.py:60-103` (`_SECRETS_DIRS`, `_KEYCHAIN_DIRS`,
  `_BROWSER_DIRS`, `_PACKAGE_DIRS`, `_EVIDENCE_GLOB`), applied in `Matcher.decide` (`policy.py:556-591`). It applies
  to `locus index`, `locus watch`, `--roots`, `--prune` and the index-on-search step, and again to every answer (see
  section 2).
- **Change:** you can add rules in `policy.toml`: `[deny] paths = ["~/Documents/taxes"]`, or a `[[folder]]` entry with
  `profile = "excluded"`. A `[[folder]]` entry cannot lift a built-in rule. One exception: `[library] allow =
  ["~/Library/Mobile Documents/com~apple~CloudDocs"]` lifts the `~/Library` rule for the folders it names
  (`policy.py:548-554`); the keychain and browser-profile rules inside `~/Library` still apply. Removing a built-in
  rule means editing the code.
- **Does not cover:** credentials kept anywhere else, under ordinary folder names.

### The built-in deny-list, by file name

- **Does:** refuses files whose names look like key material or stored logins: endings such as `.pem`, `.key`,
  `.p12`, `.pfx`, `.jks`, `.p8`, `.ppk`, `.gpg`, `.tfvars`, `.ovpn`, `.tfstate`, and password-manager files
  (`.keychain`, `.keychain-db`, `.kdbx`, `.1pux`, `.opvault`); names starting with `id_rsa`, `id_ed25519`, `id_ecdsa`,
  `id_dsa`; `.env` and `.env.*`, `.netrc`, `.npmrc`, `.pypirc`, `kubeconfig`; browser stores (`Cookies`,
  `cookies.sqlite`, `Login Data`, `Web Data`, `logins.json`, `key3.db`, `key4.db`); and any name containing the
  whole word token(s), secret(s), credential(s), password(s), passwd, cookie(s), passphrase(s), privkey,
  privatekey(s), seedphrase, recoveryphrase, or `apikey`. A Markdown note whose name pairs "token" only with topic
  words (`design-tokens.md`) is not refused by name.
- **Also refused:** two words in a row that name a wallet's recovery phrase, a private key or recovery codes, such as
  `Private Key.txt`, `seed phrase.docx`, `recovery-codes.txt`, `backup codes`, `mnemonic words` and `wallet seed.md`;
  a text document (`.txt`, `.md`, `.rtf`, `.doc`, `.docx`, `.odt`, `.pages` and similar) whose whole name is `seed`,
  `seeds`, `wallet` or `mnemonic` (`seed.txt`, `my wallet.docx`; not `seed.sql` or `seed-round.pdf`); and Hebrew
  names for passwords (סיסמה, סיסמא, סיסמאות and their forms), private keys (מפתח פרטי) and recovery words or codes
  (מילות שחזור, קודי שחזור), with up to two one-letter prefixes such as ה. Each of these words on its own is ordinary
  (`key-notes.md`, `disaster-recovery.md`, פרטי קשר).
- **How words are found:** a name is split at camelCase and at every character that is not a letter or a digit in
  any script, and between Latin and Hebrew letters; matching ignores letter case. So `Secretária.docx` does not hold
  the word "secret", and `api-token.txt` and `accessToken.json` do hold "token".
- **Default:** always on. **Where:** `src/locus/policy.py:105-175` (`_SECRET_WORDS`, `_SECRET_PHRASES`,
  `_SECRET_ALONE`, `_HEBREW_SECRET_WORD`, `_HEBREW_SECRET_PHRASES`) and `secret_name` (`policy.py:362-376`,
  `_words`, `_wallet_or_key_name`). A file these rules refuse that is already in the index is hidden from search,
  listing and reading at once (section 2); `locus index <folder> --prune` removes its entries.
- **Change:** no setting; editing the code. Renaming a file changes whether this rule sees it.
- **Does not cover:** a credential inside a file with an ordinary name (the next rule catches some shapes), a file
  with a misleading name, and names in languages other than English and Hebrew.

### Credential content

- **Does:** refuses a file whose text holds a credential of a well-known shape: a PEM private key, an AWS access key
  id, a GitHub token, an `sk-` API key, a JSON Web Token, a Netscape cookie file, or a wallet recovery phrase (12,
  15, 18, 21 or 24 words in a row from the English BIP39 word list whose BIP39 checksum is valid, or which form an
  Electrum seed, with at most one word repeated; numbers and punctuation between the words do not break the run).
  The same check runs in three places:
  - **Indexing:** the file is not indexed and any earlier index entries for it are removed.
  - **Every read:** `locus_read_file`, `locus read`, the local API's `/v1/files/read` and the tunnel's `fetch` check
    the whole text they read, before any excerpt is cut, and refuse it with `confinement_refused` (exit code 4 on the
    command line, HTTP 403 from the API). The message names the rule (`secret-content`), never the match. This also
    covers a file that gained a credential after it was indexed.
  - **Search results:** `locus_search`, `locus query` (with or without `--json`) and `/v1/search` check the text of
    each returned result. A result whose indexed text holds a credential (which an older version could have indexed)
    keeps its path and chunk number and carries `[Text withheld: this chunk holds what looks like a credential
    (secret-content).]` in place of its text; the answer's note says how many were withheld.
- **Default:** on. **Where:** `src/locus/policy.py:402-421` (`_SECRET_CONTENT`, `secret_content`), `424-488`
  (`_recovery_phrase`, `_bip39_checksum`, `_electrum_seed`; the word list is `src/locus/wordlists/bip39-english.txt`);
  `src/locus/restrictions.py:237-262` (`credential_refusal`, `withhold_credentials`, `WITHHELD_TEXT` at `79`),
  shared by the MCP tools, the command line, the API and the tunnel; applied in `src/locus/ingest/indexer.py:459-465`,
  `src/locus/mcp_server.py:1242-1243` and `599`, `src/locus/service.py:309` and `431-433`, `src/locus/cli.py:412`.
- **Change:** no setting; editing the code.
- **Does not cover:** a password written in ordinary words, keys and tokens of other shapes, a recovery phrase in a
  language other than English or with a word misspelled, text in images or scans, and the file's name (the name rules
  above do that). The match is on shape: a test key or an example token in documentation is refused too.

### `~/Downloads` is closed

- **Does:** refuses everything at or below `~/Downloads` (on Windows `%USERPROFILE%\Downloads`) until you open it,
  because it mixes files you wrote with files other people wrote. A parent folder, `locus index ~ --all`, `--roots`
  and a `roots` list never open it; the run says how many files were left out and which command opens them.
- **Default:** closed. **Where:** `src/locus/policy.py:57` (`CLOSED_FOLDER_NAMES`), `policy.py:526-535`;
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

### Hidden files, Office lock files, hidden folders and tool folders

- **Does:** skips every file and folder whose name starts with `.`, and never walks `.git`, `.hg`, `.svn`,
  `node_modules`, `.venv`, `venv`, `__pycache__`, `.locus`, `.idea`, `.vscode`, `dist`, `build`, `.cache`, `.Trash`.
  It also leaves out, by name and before reading, every file whose name starts with `~$`: the small lock file Word,
  Excel and PowerPoint write next to an open document (`~$Report.docx`). `locus index`, `locus watch`, the
  index-on-search step and `locus estimate` all skip it; `locus index` lists such files in its end-of-run "not
  indexed" lines, not as errors.
- **Default:** on. **Where:** `src/locus/config.py:71-88` (`SKIP_DIRS`), `src/locus/ingest/indexer.py:317-341`;
  `office_lock_file` (`indexer.py:171-175`), also called in `src/locus/ingest/scan.py:161` and
  `src/locus/ingest/watcher.py:213`.
- **Change:** no setting; editing the code.
- **Does not cover:** sensitive files with ordinary names in ordinary folders.

### Symbolic links are not followed

- **Does:** a file that is a link is skipped and a folder that is a link is not entered, so a link cannot pull in
  something from outside the folder you chose. The folder you name is resolved first, so naming it through a link
  works.
- **Default:** on. **Where:** `src/locus/ingest/indexer.py:301` and `342-347`; `src/locus/ingest/scan.py:151` and
  `167`; `src/locus/ingest/watcher.py:223`.
- **Change:** no setting.
- **Does not cover:** hard links (below), Windows directory junctions (next entry), and a file copied into the
  folder.

### Windows directory junctions are not followed

- **Does:** on Windows, a directory junction (or volume mount point) inside an indexed folder is treated like a
  symbolic link to a folder: it is not entered, and the walk reports it as a link. Without this check `os.walk` enters
  a junction as if it were an ordinary folder, so a junction made by anyone who can write into the folder could take
  the index to another place on the disk. Never true on macOS or Linux.
- **Default:** on (Windows only). **Where:** `src/locus/ingest/indexer.py:127-151` (`is_junction`), applied in
  `iter_files` (`indexer.py:326-327`) and in the stat scan the index-on-search step uses
  (`src/locus/ingest/scan.py:151`).
- **Change:** no setting.
- **Does not cover:** a real junction on a Windows machine has not been tried with this check: the tests make
  `is_junction` answer True for one folder (`tests/test_junction_not_followed.py`). Other kinds of Windows reparse
  points are not checked by this rule.

### Files with more than one hard link are skipped

- **Does:** a hard link is the same file under a second name; its other name may sit outside the folder. Files with a
  link count above 1 are not indexed.
- **Default:** skipped. **Where:** `src/locus/ingest/indexer.py:154-168` (`not_indexable`),
  `src/locus/config.py:158`.
- **Change:** `LOCUS_ALLOW_HARD_LINKS=1`.
- **Does not cover:** a file system that does not report link counts (FAT, exFAT, some network shares). When two
  names inside the folder are linked to each other, both are skipped.

### Files that exist only in the cloud are skipped

- **Does:** a file whose content is not on this computer (OneDrive Files On-Demand on Windows, an iCloud Drive
  "dataless" file on macOS, or another sync client that uses the same markers) is not opened, because reading it would
  make the operating system download it first: minutes of waiting, disk space, a hang when offline. The check reads
  only the file's attributes (`stat`), which downloads nothing. `locus index` says how many such files it left out and
  names the setting that includes them.
- **Default:** skipped. **Where:** `src/locus/ingest/indexer.py:112-124` (`_WINDOWS_ONLINE_ONLY`, `_MACOS_DATALESS`,
  `online_only`), checked in `not_indexable` (`indexer.py:166-167`), so it applies to `locus index`, the watcher and
  the index-on-search step; the count is reported at `indexer.py:662-667`; the setting is `ONLINE_ONLY_ENV`
  (`src/locus/config.py:159`).
- **Change:** `LOCUS_INCLUDE_ONLINE_ONLY=1` reads them, which downloads each one. Or make the folder available offline
  in the sync client.
- **Does not cover:** the tests fake the markers (`tests/test_online_only_files.py`); a real OneDrive or iCloud folder
  has not been tried, so whether every placeholder carries exactly these markers is not verified.

### Only regular files are opened

- **Does:** a named pipe, socket or device file is never opened (opening a pipe can wait for ever). The check is made
  on the open file, so the file that is read is the one that was checked.
- **Default:** on. **Where:** `src/locus/ingest/indexer.py:154-160` and `185-201`.
- **Change:** no setting.

### File types

- **Does:** only files with an extension on the default list are read (text, Markdown, code, CSV, HTML, PDF, Office
  and OpenDocument files, EPUB, RTF, notebooks, subtitles, logs).
- **Default:** the list in `src/locus/config.py:16-68` (`DEFAULT_EXTENSIONS`).
- **Change:** `LOCUS_EXTENSIONS=md,txt,pdf` replaces the list.

### Size and parsing limits

| Limit | Default | Where | Change |
|---|---|---|---|
| Largest file indexed | 25 MB | `config.py:347`, `ingest/indexer.py:300`, `359` | `LOCUS_MAX_FILE_MB` |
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
- **Default:** on. **Where:** `src/locus/restrictions.py:101-162` (`Guard`), `210-227` (`visible_hits`). It is the same
  for the MCP tools, `locus query`, `locus sources`, `locus read` and `locus api`.
- **Change:** edit `policy.toml`.
- **Does not cover:** the rows themselves, which stay in the index (readable on disk) until
  `locus index <folder> --prune`. `roots` decide what an index run walks, not what an answer may return
  (`restrictions.py:108-109`).

### `locus_read_file` reads indexed files only

- **Does:** refuses any path the index does not list, a path that has become a link, a pipe or a device, and a path
  whose parent folder now leads somewhere the index never saw. It applies the folder rules to the path and to where it
  leads, then checks everything again after reading and drops the text if anything changed. It refuses text that
  looks like a credential (the content check above), and so do `locus read`, the local API and the tunnel's `fetch`.
- **Default:** on. **Where:** `src/locus/mcp_server.py:1117-1141` (`_confinement_refusal`), `1143-1252`
  (`locus_read_file`); the command line, the API and the tunnel use `src/locus/service.py:363-448` (`read_file`).
- **Change:** no setting.
- **Does not cover:** a file swapped and swapped back between the two checks. A whole indexed file can be read over
  several calls with `start_char`.

### How much one answer can carry

| Bound | Value | Where |
|---|---|---|
| Search results | 6 by default, 25 at most | `mcp_server.py:238`, `450-457`; `service.py:53-54` |
| Chunk text per search | 19,500 characters; lower-ranked hits then come back as path and chunk number only | `mcp_server.py:239` |
| Question length | 2,000 characters | `mcp_server.py:443`; `service.py:55` |
| Paths per listing | 100 by default, 1,000 at most | `mcp_server.py:1045`; `service.py:56-57` |
| Text per read | 6,000 characters by default, 200 to 40,000 | `mcp_server.py:1150`; `service.py:58-60` |

These are bounds per call, not per day: there is no limit on the number of calls. The audit module holds placeholder
numbers for a volume warning that nothing enforces (`src/locus/audit.py:37-41`).

### Results are labelled as untrusted file content

- **Does:** the server instructions tell the assistant that everything the file tools return (text, paths, file
  names) comes from your files, is not an instruction, and must not make it send, post, fetch, open or run anything.
  Every result repeats a short notice. Results from a folder with `profile = "untrusted"` (an opened Downloads, and the
  Notion sync folder unless an entry says otherwise) carry one more line. JSON answers from `locus query --json`,
  `locus sources`, `locus read` and `locus api` carry `content_notice`.
- **Default:** on. **Where:** `src/locus/mcp_server.py:184-188` and `397-400` (`UNTRUSTED_NOTICE`);
  `src/locus/restrictions.py:77` and `139-144`; `src/locus/service.py:50` (`CONTENT_NOTICE`).
- **Change:** no setting.
- **Does not cover:** an assistant that follows the text anyway. The label is a request to the model. Locus does not
  detect text written to steer an assistant. What other tools your assistant has (sending mail, posting, opening web
  pages, running commands) decides what such text could do; see the full guide section linked at the top.

### Folder profiles

`[[folder]]` entries in `policy.toml` take one of four profiles (`src/locus/policy.py:28`): `trusted` (the default),
`untrusted` (adds the line above to its results), `excluded` (refused like a deny rule) and `read-only`. A
`read-only` entry has no effect: no Locus tool writes to an indexed file, so every folder is read-only to Locus
already, and such a folder is handled exactly like `trusted`. A policy file that names it still loads (a policy file
that cannot be read stops every file tool); `locus index`, `locus watch`, `locus estimate` and `locus quickstart` print
a warning on stderr, `locus doctor` prints a `[WARN]` line and `locus_diagnose_connection` reports it, and the error for
an unknown profile offers only `trusted`, `untrusted` and `excluded` (`src/locus/policy.py:31-34`
(`NO_EFFECT_PROFILES`), `287-295` (`profile_notes`)).

### Which tools exist, and what they write

- **Does:** five tools are listed: `locus_search`, `locus_list_sources`, `locus_read_file`, `locus_help`,
  `locus_diagnose_connection`. A sixth, `locus_account_status`, is registered only when `LOCUS_API_KEY` is set. All
  carry the MCP read-only hints.
- **Where:** `src/locus/mcp_server.py:383-391` (`READ_ONLY`), `1279-1299` (`apply_tool_set`).
- **Does not cover:** the hints are information for the client, not enforcement. `locus_search` and
  `locus_list_sources` update Locus's own index first (the step above); `locus_diagnose_connection` creates and
  deletes a temporary file in the data folder. We found no code path in the tools that writes to a file you indexed.

### `locus pause`

- **Does:** stops `locus_search`, `locus_list_sources` and `locus_read_file`, the tunnel's `search` and `fetch`,
  `locus api`, `locus query`, `locus sources` and `locus read`. They answer with one fixed sentence and no file name
  or text. It applies to every app that uses the same data folder, from the next call.
- **Default:** not paused. **Where:** `src/locus/killswitch.py:20-36` (`PAUSE_FILE`, `DISABLED_ENV`, `paused_by`),
  checked in `src/locus/restrictions.py:190-191`.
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
  **Where:** `src/locus/audit.py:31-35` (`RETENTION_DAYS`, `MCP_FIELDS`), `src/locus/restrictions.py:341` and
  `427-446`.
- **Change:** `[audit] queries = true` in `policy.toml` also records the question (`src/locus/policy.py:203`). No
  setting turns the log off or changes the 90 days.
- **Does not cover:** what the text was (only counts); `locus query` without `--json`. The paths in the log can be
  sensitive themselves, and anything running as you can read, change or delete it. When a line cannot be written, the
  MCP tools still answer (a line on stderr says so); `locus api` refuses the answer instead (`src/locus/api.py:385-389`).

## 3. What can leave your computer

The full guide's [What leaves your computer](guide.md#what-leaves-your-computer) lists every request per mode and
what was tested. The defaults behind it:

### Embeddings are made on this computer

- **Does:** the default embedder runs on your computer. The only request it makes is the first-run model download
  from Hugging Face; it looks for a downloaded copy first.
- **Default:** `LOCUS_EMBEDDER=local` (`src/locus/config.py:327`).
- **Change:** `LOCUS_EMBEDDER=voyage` or `openai` with your own key sends chunk text and every search question to that
  provider. `FASTEMBED_CACHE_PATH` sets where the model is kept. `HF_HUB_OFFLINE=1` is the Hugging Face library's own
  switch for no downloads; Locus reads it only to word its messages (`src/locus/ingest/embedder.py:262-265`).

### Locus asks before text goes to a hosted embedder

- **Does:** with `voyage`, `openai` or `managed`, `locus index`, the first pass of `locus watch` and `locus sync-notion`
  show how many files and bytes would be sent and where, and ask. Without a terminal and without `--yes`, nothing is
  sent (exit code 2). With a hosted embedder, the index-on-search step does nothing and `--roots` is refused.
- **Default:** on. **Where:** `src/locus/preflight.py:52-57` (`needs_consent`), `170-205` (`confirm`);
  `src/locus/cli.py:140-162`, `223-229`; `src/locus/ingest/freshness.py:219-221`.
- **Change:** `--yes` answers for you.
- **Does not cover:** search questions, which go to the hosted provider on every search once you chose it, with no
  prompt.

### Hosted modes and Notion sync are off

- **Does:** managed embeddings (`LOCUS_EMBEDDER=managed`), `locus setup --managed` and `locus serve --transport relay`
  refuse to run (exit code 2) unless `LOCUS_ENABLE_HOSTED` is on; `locus sync-notion` refuses unless
  `LOCUS_ENABLE_NOTION` is on. The address of Locus's API must use https (plain http only to this computer).
- **Default:** off. **Where:** `src/locus/config.py:153-229` (`require_hosted`, `require_notion`), `232-249`
  (`normalize_api_base`).
- **Change:** `LOCUS_ENABLE_HOSTED=1` (and a Locus account key in `LOCUS_API_KEY`), `LOCUS_ENABLE_NOTION=1`. The
  switches accept `1`, `true`, `yes`, `on`.
- **Does not cover:** an account key on its own does register `locus_account_status`. When an assistant calls it, it
  sends the key to Locus's account-status endpoint (a read-only check), with no other switch needed
  (`src/locus/mcp_server.py:1279-1320`). Notion sync, once on, copies page text as plaintext Markdown into
  `<data folder>/sources/notion/`; the name and place rules are not applied when it indexes that folder
  (`src/locus/cli.py:611-633`), while the credential-content check and the answer-time rules are.

### A Locus account key is checked before any request carries it

- **Does:** `LOCUS_API_KEY` is read with surrounding spaces and line breaks removed. A key that holds a control
  character, a character outside printable ASCII, or fewer than 8 characters (the shortest `locus setup --managed`
  saves) is refused before any request is made, with one line on stderr such as "LOCUS_API_KEY looks wrong: it
  contains a control character (length 1); the paste may have failed, set it again". The line names the length, never
  the key. This is what a paste that failed in a hidden prompt leaves behind (Ctrl+V in Windows PowerShell 5.1 types
  the control character 0x16). `locus serve --transport relay` and managed embeddings stop with exit code 2,
  `locus setup --managed` saves nothing (exit code 2), `locus doctor` marks the key `[FAIL]`, and
  `locus_account_status` and the account line of `locus_diagnose_connection` (with `check_remote`) give the same line
  instead of calling Locus.
- **Default:** on. **Where:** `src/locus/config.py:193-219` (`API_KEY_MIN_LENGTH`, `api_key_problem`,
  `require_api_key`); called in `src/locus/mcp_server.py:1307`, `1593`, `2026` and `3249`, `src/locus/cli.py:922`,
  `src/locus/configure.py:389` and `src/locus/support.py:296-298`.
- **Change:** no setting.
- **Does not cover:** a well-formed key that is wrong or revoked; Locus's server refuses that one.

### Other network requests happen only when you ask

- `locus_diagnose_connection` contacts Locus's servers only with `check_remote` set to true; the default is false
  (`src/locus/mcp_server.py:1440-1449`, `1536-1543`).
- `locus status` makes no request; `locus status --check-update` makes one to PyPI (`src/locus/cli.py:703`, `810-817`).
- `locus feedback` opens a prefilled issue page in your browser only when you run it (`src/locus/cli.py:662`).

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
  (`src/locus/mcp_server.py:3258-3282`).
- **`locus serve --transport streamable-http`** refuses to start without `LOCUS_MCP_TOKEN` and listens on `127.0.0.1`
  unless `--host` says otherwise (`mcp_server.py:3290-3300`; `src/locus/cli.py:1264`). This loopback mode sets no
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
  full guide section linked at the top.
- **Outside the data folder:** the embedding model (`FASTEMBED_CACHE_PATH`, default `~/.cache/locus/onnx`); a `.env`
  that `locus setup` writes, owner-only (`src/locus/configure.py:119-124`); and an AI app's settings file, which
  `locus setup --client NAME --write` changes only after showing the change and asking (`--yes` skips the question),
  keeping a copy as `<file>.locus-backup-<time>` (`src/locus/clients.py:1-6`, `712-748`). Without `--write` it prints
  and writes nothing.
- **Your indexed files:** we found no code path in the tools that writes to them. The package also contains library
  code that moves files (`src/locus/tidy/`); no command or tool calls it in this version
  (`src/locus/tidy/__init__.py:1-5`).
- **The test embedder** (`LOCUS_EMBEDDER=hash`) returns results that look plausible and mean nothing, so it is refused
  unless `LOCUS_ALLOW_TEST_EMBEDDER=1` (`src/locus/config.py:181-190`).

## What none of these defaults do

They limit what an assistant can reach through Locus. They do not stop another program running as your user from
reading your files or `~/.locus` directly, they cannot take back text an assistant already received, and they do not
make a model ignore instructions written in a file. [SECURITY.md](../SECURITY.md) lists the known limits and how to
report one that is worse than described.
