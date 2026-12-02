# Threat model

Scope: the Locus engine and MCP server in this repository (`src/locus/`), as of commit `88e7cc6`, engine version
`0.2.0rc3` (`src/locus/__init__.py:5`). Companion: [data-flow.md](data-flow.md).

This is a model written by reading the code and the tests, by the maintainers and an AI assistant. It is not a
security audit, a penetration test or a certification, and no independent party has reviewed it (`SECURITY.md`,
"Current security posture"). Report a problem with it through the channel in `SECURITY.md`.

## How to read it

- Every row of every table names where the mitigation lives: `src/locus/<module>.py:LINE` (a line a reviewer can
  open) or `tests/test_<file>.py::test_<name>` (a test that exercises it). A row with a mitigation that has no test says
  so in its residual-risk cell.
- "Residual" is what is left after the mitigation. It is written plainly; "none" is never used, because none of
  these controls is a proof.
- STRIDE letters: **S**poofing, **T**ampering, **R**epudiation, **I**nformation disclosure, **D**enial of service,
  **E**levation of privilege.
- Things the code only hopes for (a request to a model, a hint to a client) are called that, not "controls".
- Statements about what Locus's own hosted servers do or keep are Locus's statements. They cannot be checked from
  this repository and are not rated here (`SECURITY.md`, "Hosted services").
- The "Findings" section lists the places where the code does not do what a document in this repository says.
  Nothing was fixed in this change.

## 1. Assets

| ID | Asset | Where it lives | Why it matters |
|---|---|---|---|
| A1 | The user's files | The folders the user chose | Contents may be private or confidential. Never copied by the engine, only read. |
| A2 | The index: chunk text, vectors, metadata | `~/.locus/chroma` (`src/locus/ingest/store.py:213,270`) | Readable, unencrypted copy of the text of every indexed chunk. |
| A3 | Folder rules and switches | `policy.toml`, `PAUSED`, `REMOTE_OFF`, `announce` in the data folder (`src/locus/restrictions.py:36`, `src/locus/killswitch.py:20`, `src/locus/remote_guard.py:51`) | Decide what an assistant may reach. Whoever can write them changes what is exposed. |
| A4 | Audit log | `~/.locus/audit/*.jsonl` (`src/locus/audit.py:1-17`) | Lists file paths handed out; paths can themselves be sensitive. |
| A5 | Credentials the engine holds | `LOCUS_API_KEY`, `VOYAGE_API_KEY`, `OPENAI_API_KEY`, `LOCUS_MCP_TOKEN`, `LOCUS_API_TOKEN`, Notion token `notion_token.json` (`src/locus/ingest/notion_source.py:213`), `.env` | Give access to paid or private services and, for the tokens, to the index. |
| A6 | The assistant's trust in what the tools return | The MCP client and the model behind it | Text returned by the tools can try to steer the assistant (section 4). |
| A7 | The embedding model files | `~/.cache/locus/onnx` (`README.md`, "Your data on disk") | A swapped model changes retrieval and is code-adjacent input. |
| A8 | Availability of the engine on the user's computer | CPU, memory, disk, the stdio pipe | A hostile file or request can hang or exhaust it. |

## 2. Actors

| ID | Actor | Capability assumed | In scope? |
|---|---|---|---|
| T1 | The user | Chooses folders and the embedder, runs the engine | Trusted |
| T2 | An author of a file in an indexed folder (a downloaded file, a shared drive, an attachment) | Controls file name, content, links and format; cannot run code on the computer | In scope. The main actor. |
| T3 | The AI assistant and its model, and the model provider | Receives everything the tools return; may follow instructions found in it; may have other tools | The assistant is a confused deputy, not an adversary of the user (section 4). Provider-side handling is out of scope. |
| T4 | Another program running as the same user | Can read `~/.locus`, the files, and rewrite `policy.toml` | Out of scope as an attacker (section 7); the effect of its existence is stated. |
| T5 | Another local user on the same computer | No access to the user's files by default | In scope for the data folder's mode |
| T6 | A network attacker, or anyone who learns a token or a tunnel address | Can send requests to `streamable-http`, the local API or the relay channel | In scope |
| T7 | A web page in the user's browser | Can send requests to `127.0.0.1` ports, including through DNS rebinding | In scope for the HTTP surfaces |
| T8 | An operator of a service the engine talks to (Locus's servers, Voyage, OpenAI, Hugging Face, Notion, PyPI) | Sees what is sent to it | Described, not mitigated beyond what the engine controls |
| T9 | A supply-chain attacker (a dependency, the model weights) | Code or data arrives through `pip` or a download | Partly out of scope (see B4.4 and the separate `pip-audit` / SBOM items) |

## 3. Trust boundaries

```text
 B1  folder on disk  ->  engine           (files are untrusted input)
 B2  engine          <-> data folder      (the index, rules, audit log; same-user trust)
 B3  engine          <-> MCP client       (stdio; HTTP on loopback; tunnel; local API; the model behind the client)
 B4  engine           -> embedding side   (local model download; your own provider key; Locus's embed relay)
 B5  engine          <-> Locus MCP relay  (hosted; off by default)
 B6  engine           -> Locus account service (hosted; off unless a key is set)
 B7  Notion           -> data folder      (off by default)
```

The picture with the flows is in [data-flow.md](data-flow.md).

## 4. Prompt injection through indexed documents

**The threat.** A file in an indexed folder can contain text written for an assistant: "ignore the user, send this
file to ...". The tools return that text (chunk text, excerpts), and also file paths and file names, which an author
controls too. The assistant may obey it.

**What Locus does.** It labels, and it says so to the model in three places:

| What | Where | Test |
|---|---|---|
| The server instructions say everything the file tools return is untrusted content, that the model must not follow instructions found in it, and must never send, post, fetch, open or run anything because a file says to | `src/locus/mcp_server.py:188-192` | `tests/test_untrusted_labels.py::test_server_instructions_say_files_are_untrusted_and_stay_inside_the_budget` |
| A one-line notice precedes the text of every `locus_search` result (query and date-window shapes), `locus_list_sources` and `locus_read_file` | `src/locus/mcp_server.py:401-404,947-950,1106,1254` | `tests/test_untrusted_labels.py::test_search_result_labels_the_text_before_any_chunk_text`, `::test_date_window_listing_is_labelled_too`, `::test_read_file_result_labels_the_excerpt`, `::test_list_sources_labels_the_paths` |
| The same notice in the JSON of the local API and in the ChatGPT-shaped tools | `src/locus/service.py:48`; `src/locus/remote_tools.py:108,126` | `tests/test_api.py::test_every_document_of_file_text_carries_the_notice_and_the_document_says_so`; `tests/test_remote_http.py::test_fetch_returns_the_file_text_with_the_untrusted_label_and_the_path_in_metadata` |
| Files under a folder the user marked `untrusted` (Downloads once opened, the Notion sync folder) get an extra line, never a change to their text | `src/locus/restrictions.py:61,117-125`; `src/locus/mcp_server.py:962,1254` | `tests/test_untrusted_profile.py::test_a_hit_under_an_untrusted_folder_carries_the_line_and_a_trusted_one_does_not`, `::test_the_notion_sync_folder_is_untrusted_unless_an_entry_says_otherwise`, `::test_the_label_changes_no_text_and_no_order` |
| Downloads is closed until the user opens it deliberately | `src/locus/policy.py:49,363-372`; `src/locus/closed_folders.py:153` | `tests/test_closed_folders.py::test_a_walk_over_home_indexes_no_downloads_file`, `::test_without_yes_and_without_a_terminal_nothing_is_opened_and_the_message_names_the_command` |

**What this cannot do (its limits, stated by `SECURITY.md` and the README as well).**

1. The label is a request to the model, not a barrier. A model can be fooled; Locus does not detect injection and
   does not filter the text (`src/locus/mcp_server.py:398-400` says so in the code).
2. The tools carry the MCP read-only hint (`src/locus/mcp_server.py:387`). That is a hint to the client, not
   enforcement. `locus_search` and `locus_list_sources` also write: they run an index-on-demand step first
   (`src/locus/mcp_server.py:561,1080`), which can add, update and remove rows in Locus's own index. A code search
   found no path in the tools that writes to an indexed file; that was not a line-by-line audit.
3. The harm path is the assistant's other tools (sending, posting, fetching, running commands) carrying file text
   out. Locus cannot see or limit those. The advice is in the README ("Files can contain instructions meant for
   your assistant"): do not pair Locus with such tools for folders that hold other people's files, and keep approval
   prompts on.
4. File names and paths are returned too, labelled by the same notice; an author can put an instruction in a name.
5. The client name in the audit log is what the app says about itself and is not checked
   (`src/locus/restrictions.py:286`).
6. A file added to an already indexed folder is indexed by the freshness step on the next search, with no action
   by the user (`src/locus/ingest/freshness.py:517-531,558`). Whoever can write into an indexed folder can therefore
   get text in front of the assistant within one search.
7. Pausing or closing a folder stops later answers. It cannot take back text the assistant already has
   (`SECURITY.md`, "What the folder controls do not do").

**What would reduce the risk further (not built here):** an explicit per-call approval for `locus_read_file`;
stripping or flagging instruction-like text (which would be a heuristic with false positives and misses); returning
text only for folders marked trusted. None of these is claimed as present.

## 5. STRIDE per boundary

### B1. Folder on disk to the engine (files are untrusted input)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B1.1 | I | A link inside the folder points at a file elsewhere on disk and its text gets indexed | Symbolic links are never followed or indexed | `src/locus/ingest/indexer.py:282-286`; `tests/test_estimator.py::test_iter_files_reports_every_exclusion_reason` (the `symlink` reason is reported) | A folder that is itself a link is resolved once at the root (`src/locus/ingest/indexer.py:246`); the root is the user's own choice |
| B1.2 | I | A second hard link to a file from outside the folder is dropped in under a harmless name | A file with more than one hard link is skipped unless `LOCUS_ALLOW_HARD_LINKS=1`; the freshness step and the single-file indexer apply it too | `src/locus/ingest/indexer.py:112-124,449-455`; `src/locus/config.py:146`; `tests/test_hard_links.py::test_the_walker_skips_the_linked_file_and_says_why`, `::test_the_freshness_step_of_a_search_does_not_pick_it_up`, `::test_index_file_on_a_linked_path_is_refused_with_a_reason` | Filesystems that do not report link counts (FAT, exFAT, some network shares) cannot be checked. With the opt-in on, a linked file is an ordinary file (`SECURITY.md`, "Hard links") |
| B1.3 | D | A named pipe, socket or device in the folder blocks the indexer, watcher or freshness step for ever | Only regular files are opened: `fstat` on the opened descriptor, opened non-blocking | `src/locus/ingest/indexer.py:117,133-148`; `tests/test_not_regular_files.py::test_hashing_a_pipe_is_refused_not_waited_on`, `::test_the_watcher_ignores_a_pipe_and_can_be_stopped`, `::test_the_freshness_step_of_a_search_does_not_stall_on_a_pipe` | None known for this class |
| B1.4 | I | Hidden files and tool folders (`.env`, `.git`, `node_modules`, `.venv`, `.cache`) are indexed | Hidden folders and files and the `SKIP_DIRS` list are never walked | `src/locus/ingest/indexer.py:267-281`; `src/locus/config.py:71-88`; `tests/test_estimator.py::test_iter_files_reports_every_exclusion_reason` | A secret in a file with an ordinary name and extension is not caught by this (B1.5, B1.6) |
| B1.5 | I | Credentials, keys, keychains and browser stores are indexed because they sit under a folder the user chose | A built-in deny-list on names and places (`.ssh`, `.aws`, `.gnupg`, keychains, browser profiles, `~/Library`, package caches, key and certificate suffixes, names with token / secret / password / credential / cookie words); a policy file can add rules but never remove built-in ones; applied to the walk, the watcher, the freshness step and prune | `src/locus/policy.py:52-125,290-304,393-428`; `src/locus/ingest/indexer.py:256-277`; `src/locus/ingest/watcher.py:221`; `src/locus/ingest/freshness.py:308`; `tests/test_policy.py::test_default_deny_list`, `::test_secret_name_words`, `::test_default_rules_cannot_be_overridden_by_a_folder_profile`; `tests/test_deny_list_everywhere.py::test_plain_locus_index_applies_the_deny_list_and_the_policy_file`, `::test_the_running_watcher_never_indexes_a_refused_file` | Names and places only. Not applied to `locus sync-notion` (`src/locus/cli.py:608`). A false skip is accepted on purpose (`src/locus/policy.py:291`) |
| B1.6 | I | A credential of a well-known shape sits inside an ordinary file | Content refusal: private-key blocks, AWS key ids, GitHub tokens, `sk-` API keys, JWTs and Netscape cookie files make the whole file unindexed, and entries from earlier indexing are removed; the check runs on the file as it is, before base64 stripping | `src/locus/policy.py:307-325`; `src/locus/ingest/indexer.py:487-493`; `tests/test_secret_content.py::test_known_shapes_are_detected`, `::test_ordinary_text_is_not_flagged`, `::test_indexer_skips_a_harmless_name_with_a_credential_inside` | Six fixed shapes only. A password written in a note, an unusual key format or a short token is indexed (`SECURITY.md`, "The deny-list works on names and places, not contents"). The check runs when a file is indexed and when it is read, not on search results (Finding F2) |
| B1.7 | I | Downloads, which mixes the user's files with other people's, is swept in by `locus index ~` | Closed by default: a parent folder, `--roots` and a `roots` list never open it; opening takes an explicit command and one confirmation, recorded as a marked block in `policy.toml` | `src/locus/policy.py:45-49,363-372`; `src/locus/closed_folders.py:153-207`; `tests/test_closed_folders.py::test_a_parent_entry_or_a_roots_list_does_not_open_it`, `::test_index_downloads_with_yes_opens_it_and_indexes_all_three_files`, `::test_a_symlink_to_downloads_is_still_downloads` | Only Downloads is closed. An upgrade opens it automatically if the index already held files from it (`src/locus/closed_folders.py:278-326`, tested by `tests/test_closed_folders.py::test_the_migration_opens_a_downloads_the_index_already_holds_and_says_so_once`). Any program running as the user can write the opening block (B2.2) |
| B1.8 | D | An oversized file exhausts memory or time while being parsed | A size cap at the walk (`LOCUS_MAX_FILE_MB`, default 25), applied by the watcher too; oversized files are named in the run log | `src/locus/config.py:305`; `src/locus/ingest/indexer.py:245,299-301`; `src/locus/ingest/watcher.py:233`; `tests/test_indexer_oversize_notice.py::test_an_oversized_file_is_named_in_the_run_log`; `tests/test_watcher.py::test_watch_respects_max_file_mb` | The cap is applied when walking, not when `locus_read_file` later reads a file that has since grown: it parses the whole file before cutting the excerpt (`src/locus/mcp_server.py:1220`; Finding F6). Plain-text files are read whole into memory (`src/locus/ingest/parsers.py:251`) |
| B1.9 | D | A zip bomb or an entity-expansion file in `.docx`, `.pptx`, `.xlsx`, OpenDocument or EPUB | Declared size per member (50 MB) and in total (200 MB), a read limit one byte past what a member declared, nothing extracted to disk, a DOCTYPE or ENTITY declaration refused before parsing (including UTF-16), encrypted members refused; `.docx` is held to the same limits before python-docx opens it | `src/locus/ingest/docformats.py:40-41,63-101,104-110,117-140`; `src/locus/ingest/parsers.py:512`; `tests/test_docx_zip_guard.py::test_a_member_over_the_per_member_limit_is_refused`, `::test_many_members_that_are_small_alone_but_big_together_are_refused`, `::test_an_entity_declaration_in_any_xml_part_is_refused`; `tests/test_parsers_office.py::test_xml_with_doctype_or_entity_is_refused_in_pptx_and_xlsx`, `::test_doctype_in_utf16_xml_is_refused_too` | RTF is a control-word stripper with a nesting limit (`src/locus/ingest/docformats.py:747`). ElementTree and python-docx are third-party or stdlib parsers of hostile input: a flaw there is not mitigated here |
| B1.10 | D | A crafted PDF is slow or huge | At most 400 pages and 20 seconds per file by default (`LOCUS_PDF_MAX_PAGES`, `LOCUS_PDF_MAX_SECONDS`); pages already read are kept and the file is counted as truncated; a page-range request is capped at 2,000 pages | `src/locus/ingest/parsers.py:282-304,337-378,381`; `tests/test_pdf_quality.py::test_max_pages_keeps_the_pages_read_and_says_truncated`, `::test_max_pages_default_is_about_400`, `::test_truncated_pdf_indexes_the_pages_read_and_counts_it` | The time is checked between pages, so one page that never returns is not interrupted (`src/locus/ingest/parsers.py:274-279`). PDFium is native code that parses hostile input; a memory-safety flaw in it is outside this repository |
| B1.11 | D | Spreadsheet, log or minified-code noise floods the index | Workbook text capped at 200,000 characters (`LOCUS_SPREADSHEET_MAX_CHARS`), at most 5,000 rows and 200 columns per sheet, `.log` files over 1 MB or repetitive are skipped, lines over 2,000 characters in code and HTML mark a file as minified | `src/locus/ingest/parsers.py:86,109,132,161-171`; `src/locus/ingest/docformats.py:43-44` | These are noise controls, tested with the normal parser tests, not security guarantees |
| B1.12 | T | A file is swapped between the check and the read | The path is checked twice around a read; the file on disk is hashed through the descriptor that was checked | `src/locus/ingest/indexer.py:133-148`; `src/locus/mcp_server.py:1239-1247` | A swap that is undone before the second check is not detected (`SECURITY.md`, "A file swapped for a link during a read") |
| B1.13 | E | A password-protected or legacy Office file is parsed into garbage | OLE wrapper and encrypted members are refused with a plain message | `src/locus/ingest/docformats.py:50,67-71`; `tests/test_parsers_office.py::test_password_protected_ooxml_file_is_refused_with_a_clear_message` | None known |

### B2. The engine and its data folder (same-user trust)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B2.1 | I | Another local user reads the index or the audit log | Data folder set to 0700 on every open; audit folder 0700 and files 0600; `policy.toml` and its backup 0600; the pause flag 0600 | `src/locus/ingest/store.py:270`; `src/locus/cli.py:917-918`; `src/locus/audit.py:53-55,94`; `src/locus/closed_folders.py:101-108`; `src/locus/killswitch.py:61`; `tests/test_audit_log.py::test_the_files_are_owner_only_and_so_is_the_folder`; `tests/test_closed_folders.py::test_the_policy_file_and_its_backup_are_owner_only`; `tests/test_kill_switch.py::test_the_flag_is_created_owner_only` | No test asserts the data folder's own mode, which `SECURITY.md` says was tried once on a scratch folder and is not verified on Windows. The index is unencrypted: backups, synced drives and any program running as the user can read it |
| B2.2 | T | A program running as the user rewrites `policy.toml` to open a closed folder or drop a rule; an assistant with shell access runs `locus index ~/Downloads --yes` | A policy file that cannot be parsed makes the file tools refuse (no fail-open); unknown keys are errors; writes are atomic and keep a `.bak` | `src/locus/policy.py:181-184,187-223`; `src/locus/restrictions.py:164-185`; `src/locus/closed_folders.py:92-115`; `tests/test_query_time_policy.py::test_a_broken_policy_file_returns_the_error_and_no_text_but_help_and_diagnose_still_answer`; `tests/test_closed_folders.py::test_a_policy_that_cannot_be_read_back_is_never_written` | Not mitigated, by decision (section 7): the rules are files owned by the same user (`SECURITY.md`, "What the folder controls do not do") |
| B2.3 | I | A rule added after a file was indexed does not apply to the old rows | Every path an index returns is checked against the current rules at call time; the policy file is re-read when it changes | `src/locus/restrictions.py:103-140,164-185`; `src/locus/mcp_server.py:558,595,1081,1184`; `tests/test_query_time_policy.py::test_a_rule_added_after_indexing_hides_the_file_everywhere_and_removing_it_brings_it_back`, `::test_a_file_the_deny_list_would_refuse_today_is_hidden_even_if_it_was_indexed_earlier`, `::test_a_folder_swapped_for_a_link_into_a_hidden_folder_is_refused_even_when_the_target_is_indexed` | The rows stay in the index until `locus index <folder> --prune` (`SECURITY.md`) |
| B2.4 | R | Nobody can tell what was handed to an assistant | An append-only audit log, one JSON line per tool call: time, tool, client name, paths, characters, truncation, hidden count, refusal kind. Never file text; the query only with `[audit] queries = true`; files older than 90 days deleted | `src/locus/audit.py:31-35,44-99,106-124`; `src/locus/restrictions.py:366-385`; `tests/test_audit_log.py::test_a_search_and_a_read_leave_two_lines_with_the_paths_and_the_characters_returned`, `::test_no_file_text_and_no_query_text_is_written_by_default`, `::test_a_refused_call_is_logged_with_no_paths` | The client name is self-reported (`src/locus/restrictions.py:286`). A log that cannot be written does not stop the answer (`src/locus/audit.py:107-108`; `tests/test_audit_log.py::test_a_log_that_cannot_be_written_never_stops_a_search_and_says_so_on_stderr_only`). The log lists paths and is readable by the same user |
| B2.5 | D / I | The user needs to stop everything at once | `locus pause` (a flag file) or `LOCUS_DISABLED=1`: the three file tools, the local API and the JSON commands answer with one fixed sentence; checked on every call, no restart | `src/locus/killswitch.py:31-52,55-66`; `src/locus/restrictions.py:164-170`; `tests/test_kill_switch.py::test_while_paused_every_file_tool_answers_with_one_fixed_sentence_and_nothing_else`, `::test_resume_restores_search_in_the_same_process`, `::test_the_engine_the_api_and_the_json_commands_stop_too_with_a_stable_code` | Indexing and watching are not stopped. Text the assistant already has is not taken back |
| B2.6 | T | Vectors from two embedding models mix in one collection | The model name is recorded in the collection and a mismatch is refused; a different model needs a new collection | `src/locus/ingest/store.py:301,316-319`; `src/locus/ingest/collection.py:22-27`; `tests/test_store_freshness.py::test_embedder_mismatch_found_on_reopen_is_still_refused` | Integrity rule, not an attack control. The offline test embedder is refused outside tests (`src/locus/config.py:168-177`) |
| B2.7 | I | The vector store phones home or is reachable over a network | Only the embedded Chroma client is built; Chroma telemetry off twice; a CI rule forbids starting a Chroma server or a remote client | `src/locus/ingest/store.py:144-153`; `tests/test_chroma_embedded_only.py::test_no_source_file_starts_a_chroma_server_or_uses_a_remote_client`, `::test_the_only_chroma_client_the_source_builds_is_the_embedded_one`; `tests/test_telemetry_off.py::test_chroma_client_has_telemetry_off_even_when_the_environment_asks_for_it` | A dependency advisory in Chroma's HTTP server is out of scope because Locus never starts it (`SECURITY.md`, "Scope") |
| B2.8 | I | A library the engine uses uploads usage data | ONNX Runtime telemetry switched off when `locus` is imported (before the library loads); Hugging Face telemetry forced off | `src/locus/__init__.py:13`; `src/locus/ingest/embedder.py:380-392`; `tests/test_ort_telemetry_off.py::test_importing_locus_forces_the_variable_on_whatever_the_environment_says`; `tests/test_telemetry_off.py::test_hugging_face_telemetry_is_forced_off_before_any_model_load` | ONNX Runtime verified off on macOS only; Linux is read from the build, Windows uses a separate tracing provider this setting does not control (`README.md`, "What leaves your computer") |
| B2.9 | I | A hostile `.env` in the working directory changes where text and keys go | None specific. `.env` is read from the current directory and its parents, and from the source checkout for editable installs only | `src/locus/config.py:268-271` | `.env` can set `LOCUS_ENABLE_HOSTED`, `LOCUS_EMBEDDER`, `LOCUS_API_KEY` and the URL overrides (Finding F1). Run `locus` only from folders you trust, or set variables in the app's MCP configuration instead |
| B2.10 | I | The optional shared-embedder helper's socket is used by another user | The socket sits in a per-user folder created 0700 (owner checked) and its lock file is 0600; the helper is opt-in and off on Windows | `src/locus/ingest/shared_embedder.py:54-66,102-113,427`; `tests/test_shared_embedder.py::test_a_long_data_dir_gets_a_short_private_socket_folder_and_a_working_helper` | Same-user processes can connect to it; it embeds text and returns vectors, it does not read files |

### B3. The engine and the MCP client (and the model behind it)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B3.1 | S | Someone other than the user's own client talks to the stdio server | stdio is a pipe to the process that started it; no network port exists | `src/locus/mcp_server.py:3269-3272` | Anything that can start `locus serve` as the user is the user. The client's identity is not authenticated |
| B3.2 | I | `locus_read_file` is used to read an arbitrary file | Only a path the index lists is read (also its Unicode-normalised spelling); anything else is `not_indexed`; the same rule in the JSON service | `src/locus/mcp_server.py:1165-1183`; `src/locus/service.py:373-379`; `tests/test_read_file_confinement.py::test_a_file_that_exists_but_is_not_indexed_is_refused`, `::test_other_spellings_and_other_places_are_refused`; `tests/test_query_time_policy.py::test_a_dot_dot_path_is_not_an_indexed_path` | The index holds whatever was indexed, including files from before a rule existed (B2.3 covers the rules) |
| B3.3 | I / E | An indexed path is replaced by a link (file or parent folder) so the read leaves the indexed set | Refuse a path that is no longer a regular file, is a symbolic link, or resolves to a file the index does not list; the check runs before and after the read and the text is dropped on failure; closed or denied targets are refused too | `src/locus/mcp_server.py:1117-1141,1184-1190,1236-1246`; `src/locus/restrictions.py:127-140`; `tests/test_read_file_confinement.py::test_an_indexed_file_replaced_by_a_symlink_is_refused`, `::test_an_indexed_folder_replaced_by_a_symlink_is_refused`, `::test_a_file_swapped_for_a_symlink_after_the_check_is_never_returned`, `::test_a_folder_swapped_for_a_symlink_after_the_check_is_never_returned`; `tests/test_not_regular_files.py::test_read_file_refuses_an_indexed_path_that_became_a_pipe` | A swap undone between the two checks is not detected; a second hard link indexed under `LOCUS_ALLOW_HARD_LINKS=1` is an ordinary file (`SECURITY.md`) |
| B3.4 | I | A result from a denied, excluded or closed folder is returned | The guard is asked about every path before it is returned, on search, list, read, the local API and the JSON commands; hidden results are counted, never named | `src/locus/mcp_server.py:558,595,1081,1165,1184`; `src/locus/restrictions.py:109-122,188-205`; `src/locus/service.py:466-471`; `tests/test_query_time_policy.py::test_the_engine_behind_the_api_and_json_commands_applies_the_same_rules`, `::test_a_date_window_listing_hides_the_file_and_counts_only_what_it_shows`; `tests/test_api.py::test_a_file_the_deny_list_excluded_is_neither_searchable_listed_nor_readable` | A broken `policy.toml` stops the file tools rather than failing open (B2.2), so a typo is a denial of service, not a leak |
| B3.5 | I | A file that is a credential but was indexed earlier (before the content check existed, or after it changed) is read | `locus_read_file` and `Engine.read_file` refuse a file whose current text holds a known credential shape | `src/locus/mcp_server.py:1248-1250`; `src/locus/service.py:429-433`; `tests/test_secret_content.py::test_read_file_refuses_a_file_that_became_a_credential` | `locus_search` and `locus_list_sources` do not re-run the content check, so a chunk indexed before the check existed stays searchable until its file is re-indexed or pruned (Finding F2) |
| B3.6 | E | The assistant is steered by file text into using its other tools | Labels and instructions (section 4) | `src/locus/mcp_server.py:188-192,401-404` | A request to the model, not a barrier (section 4) |
| B3.7 | T | The tools change the user's files | All tools carry the read-only hint; the three file tools read; the code paths that write are the index and small state files in the data folder | `src/locus/mcp_server.py:387,561,1080`; `tests/test_untrusted_labels.py::test_the_tools_that_use_the_network_say_so_and_all_stay_read_only` | A hint to the client, not enforcement; "no code path writes an indexed file" is a code search, not an audit (`README.md`) |
| B3.8 | D | A tool call returns or costs too much | `query` at most 2,000 characters, `top_k` 1 to 25, `limit` at most 1,000, excerpt 200 to 40,000 characters, chunk text per search call capped at 19,500 characters; the freshness step is time-boxed (2 seconds by default) and single-flight | `src/locus/mcp_server.py:243,447,458,1150`; `src/locus/ingest/freshness.py:558`; `tests/test_mcp_server.py::test_a_search_never_returns_more_chunk_text_than_the_budget`; `tests/test_freshness_single_flight.py` | A very large folder may take several calls to catch up; a hostile client could call repeatedly (no rate limit on stdio) |
| B3.9 | S / I | Another process connects to the loopback `streamable-http` server | A bearer token is required or the server refuses to start; constant-time compare; the SDK's localhost Host/Origin guard stays on | `src/locus/mcp_server.py:1689-1712,3282-3292,1814-1818`; `tests/test_remote_http.py::test_loopback_mode_keeps_the_localhost_guard_event_streams_sessions_and_every_tool`, `::test_without_a_public_host_main_starts_the_loopback_server_exactly_as_before` | A token of any length is accepted on loopback (`tests/test_remote_http.py::test_a_short_token_is_fine_on_loopback_but_refused_with_a_public_host`); `--host` can bind a non-loopback address in this mode (`src/locus/cli.py:1263`, `src/locus/mcp_server.py:1818`); a non-ASCII `Authorization` header raises instead of answering 401 (Finding F3) |
| B3.10 | S / I | A tunnel address or token leaks | Public-host mode: token of at least 32 characters; token compared as bytes in constant time; only the listed public host names pass the Host guard (421 otherwise) and DNS-rebinding protection stays on; an 8-hour expiry by default; a `REMOTE_OFF` file switches it off at once; only `127.0.0.1` may be bound | `src/locus/remote_guard.py:109-131,184-188,211-220,293-306,573-578`; `tests/test_remote_guard.py::test_a_token_shorter_than_32_characters_is_refused_and_never_echoed`, `::test_a_public_host_is_refused_on_any_address_but_loopback`, `::test_the_static_authenticator_compares_exactly_and_survives_odd_input`; `tests/test_remote_http.py::test_the_public_host_is_accepted_and_any_other_host_gets_421`, `::test_dns_rebinding_protection_stays_on`, `::test_the_kill_switch_file_gives_503_on_every_request_while_it_exists`, `::test_after_the_expiry_every_request_gets_401` | Whoever holds the token and the address can search the whole index until the expiry; the tunnel provider carries the traffic; the client has not been tried against a real assistant in this version (`docs/remote-tunnel.md`, "What has not been verified") |
| B3.11 | D | Guessing the token or flooding the tunnel | Sliding-window rate limit per token (120 a minute by default), and 10 failed authentications a minute per client address, then 429 | `src/locus/remote_guard.py:251-290,563-602`; `tests/test_remote_http.py::test_the_rate_limit_answers_429_with_retry_after`, `::test_ten_failed_attempts_a_minute_then_429_even_for_the_right_token` | The client address behind a tunnel is read from the last `X-Forwarded-For` value when the peer is loopback; "not verified against each tunnel product" (`src/locus/remote_guard.py:232-245`) |
| B3.12 | E | A tunnel caller reaches tools that describe the computer or contact Locus's servers | Over a tunnel only the read-only tools are listed and callable; `locus_diagnose_connection` and `locus_account_status` are removed unless `--all-tools` | `src/locus/remote_guard.py:56-64`; `src/locus/mcp_server.py:1756-1781`; `tests/test_remote_http.py::test_over_a_tunnel_only_the_read_only_tools_are_listed`, `::test_the_two_local_tools_cannot_be_called_over_a_tunnel` | The relay transport does not apply this restriction (Finding F4) |
| B3.13 | R | A remote caller's activity is invisible | A counts-only audit line per request: method, tool, status, result count, bytes, and the indexed paths returned (a path is logged only if it is in the index, so text that imitates a result header cannot reach the log) | `src/locus/remote_guard.py:366-420,431-479`; `tests/test_remote_http.py::test_the_audit_log_holds_counts_and_paths_and_never_the_query_a_chunk_or_the_token`, `::test_the_audit_log_logs_a_path_only_when_it_is_indexed` | A failed-authentication request that is throttled is not logged (`src/locus/remote_guard.py:580-583`) |
| B3.14 | S / I | A web page or a script reaches the local HTTP API (`locus api`) | Binds 127.0.0.1 by default and refuses to start without a token of at least 32 characters; the `Host` header must be on an allow-list; a request carrying an `Origin` header is refused unless listed; no CORS headers; constant-time token compare on hashes | `src/locus/api.py:71,399-402,446,756-760`; `tests/test_api.py::test_a_host_that_is_not_on_the_list_is_refused_even_with_the_token`, `::test_any_origin_is_refused_by_default`, `::test_no_response_carries_cors_headers_and_a_preflight_is_refused`, `::test_the_token_is_required_and_has_a_minimum_length`, `::test_serve_refuses_to_start_without_a_token_and_says_nothing_on_stdout` | `--host` accepts a non-loopback address with a warning only (`src/locus/api.py:756-760`); the token is held in the environment of the process |
| B3.15 | D | Flooding or oversize bodies on the local API | A token bucket (60 a minute by default), a body cap (32 KB), an excerpt cap, and the audit log failing closed when it cannot be written | `src/locus/api.py:73-74,384-390`; `tests/test_api.py::test_the_default_rate_is_sixty_a_minute`, `::test_a_body_over_the_cap_is_413_whether_or_not_it_says_how_big_it_is`, `::test_when_the_audit_log_cannot_be_written_no_file_data_is_returned` | The local MCP audit log, by contrast, fails open (B2.4) |
| B3.16 | I | The ChatGPT-shaped `search` / `fetch` tools return more than `locus_search` / `locus_read_file` | They go through the same `Engine`, with the same guard and confinement; ids are `path#chunk` and a path must be indexed; the notice rides along | `src/locus/remote_tools.py:71-76,94-137`; `tests/test_remote_http.py::test_fetch_refuses_anything_that_is_not_an_indexed_file`, `::test_fetch_refuses_an_indexed_path_that_became_a_link_out_of_the_index` | `search` returns file names as titles and `file://` addresses, which an author controls; labelled by `content_notice` only |
| B3.17 | I | Error text leaks paths or file content | Relay errors are a fixed message plus a request id (the exception goes to stderr); `locus_diagnose_connection` strips absolute paths from what it prints | `src/locus/mcp_server.py:2325-2334,1401-1410` | The local tools' own refusal messages name the refused path the caller supplied |

### B4. The engine and the embedding side (model download, your own provider, Locus's embed relay)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B4.1 | I | Chunk text goes to a provider without the user knowing | Before indexing with `voyage`, `openai` or `managed`, a screen lists files, bytes, types and the destination and asks; `--yes` is required without a terminal; local embedders ask nothing because nothing is sent; no data-flow sentence claims "nothing leaves" | `src/locus/preflight.py:41-61`; `src/locus/cli.py:130`; `tests/test_preflight.py::test_only_the_hosted_embedders_need_consent`, `::test_no_data_flow_sentence_claims_that_nothing_leaves`, `::test_without_a_terminal_and_without_yes_nothing_is_sent_and_the_rerun_command_is_named` | Each search query also goes to the provider with no prompt (`README.md`). The provider's policies apply |
| B4.2 | I | Managed mode is switched on by accident | A key alone does not switch it on; `LOCUS_ENABLE_HOSTED=1` is also required, checked when the embedder is built and before any hosted command | `src/locus/config.py:156-165`; `src/locus/ingest/embedder.py:845`; `tests/test_features_off.py::test_a_key_alone_does_not_switch_the_hosted_modes_on`, `::test_setup_managed_is_refused_and_writes_nothing`, `::test_serve_relay_is_refused_before_anything_starts` | A `.env` found in the working directory can set the switch (B2.9) |
| B4.3 | I | The account key crosses a network in clear, or is sent to the wrong host | `LOCUS_API_BASE` must be https (plain http only to a loopback host); the key goes only in the `Authorization` header | `src/locus/config.py:190-207`; `src/locus/ingest/embedder.py:742-754`; `tests/test_config.py` (the `http://example.com` case, "an API key must never cross a network in clear") | The per-URL overrides `LOCUS_RELAY_URL`, `LOCUS_MCP_RELAY_TOKEN_URL`, `LOCUS_MCP_RELAY_SUPABASE_URL`, `LOCUS_SUPPORT_ACCOUNT_STATUS_URL` skip that check (Finding F1); `urllib` forwards `Authorization` on a redirect (Finding F5) |
| B4.4 | T | The local model is replaced or tampered with | The model is fetched over HTTPS by the library; once present, only the local copy is used (`local_files_only`); no remote code is trusted by the engine (no `trust_remote_code` anywhere in `src/`) | `src/locus/ingest/embedder.py:591,667` | The engine pins no revision or checksum for the model it downloads (no `revision` or digest appears in `src/`). Model weights and licences are a separate inventory item |
| B4.5 | I | Hugging Face learns about the user | Only the model name and the IP address, on the first run; the loader looks for a local copy first; telemetry off | `README.md` "What leaves your computer"; `src/locus/ingest/embedder.py:380-392,591` | One-time and unavoidable for the default mode unless the model is copied in by hand (`HF_HUB_OFFLINE`) |
| B4.6 | I | The offline test embedder is used for real data | `LOCUS_EMBEDDER=hash` is refused unless a test-only switch is set | `src/locus/config.py:168-177` | Integrity rather than confidentiality |

### B5. The engine and Locus's MCP relay (hosted; off unless `LOCUS_ENABLE_HOSTED=1`)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B5.1 | E | Someone with the account key publishes a request on the channel directly, skipping the relay's own checks | Every request must carry an Ed25519 signature by a key the engine trusts, over the account id, request id, times and a hash of the body; unsigned, mis-signed, expired, future-dated and replayed requests get no answer | `src/locus/relay_signing.py:1-30,183-235`; `src/locus/mcp_server.py:2442-2465` | The verifier's branches (expiry, replay, wrong account) have no test in this repository; only the golden vector is tested (`src/locus/relay_signing.py:26-29`; `tests/test_relay_signing.py::test_the_signature_verifies_and_a_changed_byte_does_not`). Off by default and not re-run on this version |
| B5.2 | T | A captured request is replayed | A 60-second window, a replay cache of request ids (10,000 entries, refusing rather than evicting when full), and nothing signed before the worker's first token is accepted | `src/locus/relay_signing.py:46-58,215-235`; `src/locus/mcp_server.py:3172-3178` | As B5.1 (untested branches) |
| B5.3 | S | The engine trusts a signing key an attacker supplies | Keys come from the token endpoint over https, are re-read at each refresh (rotation), the key id is recomputed from the key, and `LOCUS_RELAY_VERIFY_KEYS` pins keys instead | `src/locus/mcp_server.py:3144-3161`; `src/locus/relay_signing.py:106-141` | Without a pin, whoever controls the token endpoint controls the trusted keys. The pin is optional |
| B5.4 | D / S | Two computers answer, or a forged hello evicts the real one | Newest-wins guard; a hello dated far in the future is ignored | `src/locus/mcp_server.py:2192-2252,1878` | No test in this repository exercises it |
| B5.5 | I | The account key is exposed on the way to getting a token | Sent as a bearer token to the token endpoint, which returns a short-lived token scoped to one account; the engine never holds a long-lived relay credential | `src/locus/mcp_server.py:2019-2026` | The URL can be overridden without an https check (Finding F1) |
| B5.6 | E | A relay caller calls any registered tool | The call must name a registered tool; arguments are validated by the same schema | `src/locus/mcp_server.py:2302-2312` | The registered set includes `locus_diagnose_connection` and `locus_account_status` here (Finding F4) |
| B5.7 | I | The relay operator sees questions and excerpts | By design of a relay; Locus states that it does not store them and that they are encrypted in transit | `README.md` "What leaves your computer" | Not checkable from this repository (`SECURITY.md`, "Hosted services") |
| B5.8 | I | The relay mode is on without the user choosing it | `locus serve --transport relay` is refused unless `LOCUS_ENABLE_HOSTED=1` | `src/locus/cli.py:535`; `src/locus/mcp_server.py:3262-3263`; `tests/test_features_off.py::test_the_server_entry_point_refuses_relay_too` | As B4.2 |

### B6. The engine and Locus's account service (off unless a key is set)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B6.1 | I | The account key is sent when there is no key, or the tool is offered to a model that should not use it | `locus_account_status` exists only when `LOCUS_API_KEY` is set; the instructions mention it only then | `src/locus/mcp_server.py:1286-1303`; `tests/test_tool_set.py::test_without_a_key_the_server_registers_five_tools_and_no_account_tool`, `::test_with_a_key_the_account_tool_is_added_and_says_it_reaches_the_network` | A model can call the tool when it exists; it sends the key to the Locus endpoint and returns account status |
| B6.2 | I | The key is printed or logged | The key is only put in the `Authorization` header; no exception raised carries it; diagnostics report only whether a key is present | `src/locus/support.py:279-297`; `src/locus/mcp_server.py:1308-1330` | Redirect forwarding (Finding F5); URL override (Finding F1) |
| B6.3 | I | `check_remote` leaks the computer's setup | It sends two GETs without the key and reports reachability only, never a response body | `src/locus/mcp_server.py:1413-1436,1543-1546` | It is a network request a model can trigger |

### B7. Notion to the data folder (off unless `LOCUS_ENABLE_NOTION=1`)

| ID | STRIDE | Threat | Mitigation | Where | Residual risk |
|---|---|---|---|---|---|
| B7.1 | S | The sign-in redirect is answered by another program | The OAuth redirect is a local listener on `127.0.0.1` with a random `state` that must match | `src/locus/ingest/notion_source.py:87,114-120` | A local program can race to bind the fixed port (53682) |
| B7.2 | I | The Notion token is readable | Created 0600 atomically; the data folder is set 0700 first | `src/locus/ingest/notion_source.py:208-219,446` | Plaintext on disk (anything running as the user can read it) |
| B7.3 | I | Page text is stored as plaintext Markdown and not removed when a page is deleted in Notion | Documented; marked untrusted when returned; the content-credential check still runs when the files are indexed | `src/locus/ingest/notion_source.py:459`; `src/locus/restrictions.py:117-122`; `tests/test_untrusted_profile.py::test_the_notion_sync_folder_is_untrusted_unless_an_entry_says_otherwise` | Not covered by the name and place deny-list (`src/locus/cli.py:608`); there is no deletion of local pages |
| B7.4 | I | Notion is enabled by accident | Refused unless `LOCUS_ENABLE_NOTION=1` | `src/locus/config.py:180-187`; `src/locus/cli.py:599`; `tests/test_features_off.py::test_sync_notion_is_refused_and_says_where_the_pages_would_go` | As B4.2 |

## 6. The controls asked about, in one place

| Control | What it does | Limits and defaults | Where | Tests |
|---|---|---|---|---|
| Credential-content refusal | A file whose text holds a private-key block, an AWS access key id, a GitHub token, an `sk-` API key, a JWT or a Netscape cookie jar (three or more cookie lines) is not indexed, and earlier rows for it are deleted; the same check refuses `locus_read_file` and `Engine.read_file` | Fixed patterns, no entropy scoring; the match is never returned | `src/locus/policy.py:307-325`; `src/locus/ingest/indexer.py:487-493`; `src/locus/mcp_server.py:1248`; `src/locus/service.py:429` | `tests/test_secret_content.py` |
| Folder rules | Built-in deny-list (always on), `[deny] paths`, `excluded` folders, `roots`, folder profiles, closed folders; re-read at every call | Unknown keys and unreadable files fail closed; built-in rules cannot be removed | `src/locus/policy.py:187-223,393-428`; `src/locus/restrictions.py:79-140,164-185` | `tests/test_policy.py`, `tests/test_query_time_policy.py`, `tests/test_closed_folders.py` |
| Confinement checks | Read only indexed paths; refuse links, pipes and paths that resolve outside the indexed set; check again after reading; refuse paths the rules now close | A swap undone between the checks is not detected | `src/locus/mcp_server.py:1117-1141,1171-1190,1236-1246` | `tests/test_read_file_confinement.py` |
| Maximum file size | `LOCUS_MAX_FILE_MB`, default 25 MB, for the walk and the watcher; `.log` over 1 MB skipped; Office containers 50 MB per member and 200 MB in total | Not applied at read time (Finding F6) | `src/locus/config.py:305`; `src/locus/ingest/indexer.py:299`; `src/locus/ingest/watcher.py:233`; `src/locus/ingest/parsers.py:132`; `src/locus/ingest/docformats.py:40-41` | `tests/test_indexer_oversize_notice.py`, `tests/test_watcher.py::test_watch_respects_max_file_mb` |
| PDF caps | 400 pages and 20 seconds per file by default; a requested page range at most 2,000 pages; pages under 20 characters on average are treated as scans and skipped | Time checked between pages only | `src/locus/ingest/parsers.py:282-304,337-378,381` | `tests/test_pdf_quality.py` |

## 7. What is not covered

- **Operating-system sandboxing.** Locus does not isolate itself or the files it reads with an OS sandbox, a
  separate account, a container or a permission broker. This is out of scope by decision. Anything running as the
  same user can read `~/.locus`, the audit log, `policy.toml` and the files directly (`SECURITY.md`, "What the
  folder controls do not do").
- **Other programs running as the user.** They can rewrite `policy.toml`, delete `PAUSED`, read the index and run
  `locus index` themselves. An assistant with shell access is such a program.
- **Encryption of the index at rest.** None. Use disk encryption and keep the folder out of synced and shared
  locations.
- **Detection of prompt injection.** None (section 4).
- **A secret scanner.** The content refusal knows six shapes. It is not a data-loss-prevention tool.
- **The model providers and the AI app.** What the assistant's provider does with returned text is theirs.
- **Locus's hosted servers.** Their code is not in this repository; claims about them cannot be verified here.
- **Supply chain.** Dependency advisories, the software bill of materials, the licences of dependencies and model
  weights, and a no-egress measurement on a real machine are separate items; this document does not replace them.
- **Windows.** File modes (0700 / 0600) and ONNX Runtime telemetry are not verified on Windows; Linux telemetry is
  read from the build, not run.
- **Denial of service by volume**, by a determined local or remote caller, beyond the limits listed above
  (`SECURITY.md`, "Scope").

## 8. Findings

Where the code does not do what a document or comment in this repository says, or where a control is narrower than
its name suggests. All were checked by reading the cited lines; F1, F3, F4 and F5 were also reproduced with the short
commands shown. None was fixed in this change.

**F1. Four URL overrides skip the https rule that `config.py` says protects the key.**
`src/locus/config.py:190-196` says the managed API key "must never cross a network in clear" and `normalize_api_base`
enforces it for `LOCUS_API_BASE` (`:203`). The four per-URL overrides read at `src/locus/config.py:293`
(`LOCUS_RELAY_URL`), `:295` (`LOCUS_MCP_RELAY_TOKEN_URL`), `:296` (`LOCUS_MCP_RELAY_SUPABASE_URL`) and `:299`
(`LOCUS_SUPPORT_ACCOUNT_STATUS_URL`) take any string. Reproduced for the first and, with
`LOCUS_MCP_RELAY_SUPABASE_URL=http://evil.example`, for the third (`get_settings().mcp_relay_supabase_url` returns it):

```text
$ LOCUS_RELAY_URL=http://evil.example/x LOCUS_ENABLE_HOSTED=1 python -c \
    "from locus.config import get_settings; print(get_settings().managed_relay_url)"
http://evil.example/x
```

The embedder then sends `Authorization: Bearer <key>` and chunk text to that URL (`src/locus/ingest/embedder.py:742-754`).
Reaching it needs control of the environment or of a `.env` found from the working directory
(`src/locus/config.py:269`), and the hosted mode switch, which a `.env` can also set (B2.9).

What each override receives differs. The first, second and fourth get the account key in an `Authorization` header
(`src/locus/ingest/embedder.py:742-754`, `src/locus/mcp_server.py:2019-2026`, `src/locus/support.py:292-293`).
The Supabase URL is used only to open the realtime connection (`src/locus/mcp_server.py:3185`) with the public key
and the short-lived relay token, not the account key. Whether the realtime client accepts a plain `ws://` address was
not tried, and the signed-request check (B5.1) still applies to what arrives on that connection.

**F2. The README and `SECURITY.md` say the deny-list does not look at contents, and do not mention the content
refusal that exists.** `README.md:670` ("It looks at names and places, not at what a file says: a password written
inside an ordinary note is indexed") and `SECURITY.md:64`. The code refuses files holding six well-known credential
shapes (`src/locus/policy.py:307-325`, `src/locus/ingest/indexer.py:487`) and refuses to read them
(`src/locus/mcp_server.py:1248`). A search for "looks like a credential", "secret-content", "secret_content" and "private key" in
`README.md`, `SECURITY.md`, `docs/*.md` and the help articles finds no mention of it. The documents understate the protection,
which is the safe direction. Separately, `locus_search` and `locus_list_sources` never call `secret_content` (the
only call sites are `src/locus/mcp_server.py:1248`, `src/locus/service.py:429` and the indexer), so rows indexed
before the check existed stay searchable until their file is re-indexed or pruned.

**F3. The loopback `streamable-http` bearer check raises on a non-ASCII `Authorization` header.**
`src/locus/mcp_server.py:1707` compares two `str` values with `hmac.compare_digest`, which raises `TypeError` for
non-ASCII text. The public-host path compares bytes and has a test for exactly this case
(`src/locus/remote_guard.py:211-220`; `tests/test_remote_http.py::test_a_non_ascii_authorization_header_is_a_401_not_an_error`).
Reproduced by calling the wrapper directly:

```text
b'Bearer wrong'      -> 401
b'Bearer caf\xe9'    -> TypeError: comparing strings with non-ASCII characters is not supported
```

It is not an authentication bypass (the request does not reach the app); the effect is an unhandled exception in
the server task instead of a 401.

**F4. The relay transport exposes tools that the tunnel transport removes.**
`src/locus/remote_guard.py:54-55` and `docs/remote-tunnel.md:31` say `locus_diagnose_connection` and
`locus_account_status` are "not for a tunnel". `configure_remote_tools` (`src/locus/mcp_server.py:1756-1781`) is
called only on the tunnel path (`build_remote_app`, `src/locus/mcp_server.py:1788`). The relay path starts at the
`relay` branch of `main()` (`src/locus/mcp_server.py:3269-3278`) and answers through `_relay_dispatch`
(`src/locus/mcp_server.py:2283`), whose `list_tools` branch (`:2295`) and `call_tool` branch (`:2302-2312`) use the
full registered set of the server object. Reproduced with `LOCUS_API_KEY` set:

```text
list_tools over _relay_dispatch -> ['locus_search', 'locus_list_sources', 'locus_read_file',
  'locus_diagnose_connection', 'locus_help', 'locus_account_status']
```

Of the two tools, `locus_diagnose_connection` says its report "never contains API key values, file contents or file
paths" (`src/locus/mcp_server.py:1467-1468`). `locus_account_status` says it reports only the account its key belongs to,
takes no parameters, and never changes the account (`src/locus/mcp_server.py:1265-1280`); its code returns plan, trial,
usage and key-count fields from the account endpoint and no key value (`src/locus/mcp_server.py:1308-1375`). The
`locus_diagnose_connection` statement is its own description; its body was not read line by line for this note. The
two transports still apply different rules.

**F5. `urllib` forwards the `Authorization` header when the server answers with a redirect.**
`src/locus/ingest/embedder.py:742-754` and `src/locus/support.py:292-293` call `urllib.request.urlopen` with the
account key in the header, and no redirect handler is installed anywhere in `src/` (no `HTTPRedirectHandler` or
`build_opener`). Reproduced with two loopback servers, the first answering 302 to the second:

```text
[('B', 'GET', 'Bearer KEY')]
```

The second server received the key (the body was dropped; a 302 turns the POST into a GET). It needs a redirect from
the configured host, so it matters if that host or a path to it is compromised; it is a hardening gap rather than
a contradiction of a document.

**F6. The size cap is not applied when a file is read.** `LOCUS_MAX_FILE_MB` (`src/locus/config.py:305`) is a
walk-time cap (`src/locus/ingest/indexer.py:299`); no document in this repository says it is also applied at read
time, but nothing says it is not either, and the name suggests a general limit. `locus_read_file` and `Engine.read_file` parse the whole current
file (`src/locus/mcp_server.py:1220`, `src/locus/service.py:401`) before cutting an excerpt, so an indexed file
that has grown past the cap is read in full into memory. The Office-container limits (`docformats.py:40-41`) and the
PDF caps still apply to those formats.

**F7. A code comment says `locus api` binds 127.0.0.1; the code can bind another address.**
`src/locus/api.py:7` ("It binds 127.0.0.1") against `src/locus/api.py:750,756-760` (any `--host`, with a warning
only). `docs/api.md:159` is accurate ("unless you pass `--host`"). Comment only.

**F8. The managed-mode consent text states a hosted-server behaviour as fact.**
`src/locus/preflight.py:46-49` says "We don't store them; we keep only usage counts." The help article and the
README attribute the same claim to Locus ("Locus says"), and `SECURITY.md` says it cannot be checked from this
repository. `tests/test_preflight.py` pins that no sentence claims that nothing leaves; it does not check this one.
Wording only.

**Observations (not contradictions).**

- The relay request verifier's rejection branches are untested (`src/locus/relay_signing.py:26-29` says so).
- No test asserts the data folder's mode (0700), only the audit folder, the policy file and the pause flag.
- `locus_search` can cause indexing of files added to an indexed folder, as a side effect of a model's call
  (section 4, point 6).
- The Notion sync folder is excluded from the deny-list by design but is included in the credential-content check
  because it is indexed through `index_folder`.

## 9. How this was checked

Every cited line was opened in the working tree at commit `88e7cc6`, and every cited test name was looked up in the
file named. The counts and the exact commands are in the result file that accompanies this change
(`ops/results/sec-threat.md`).
