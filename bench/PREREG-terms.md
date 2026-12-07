# Pre-registration terms (written before any scored run)

This file fixes, in words, what the benchmark will measure and how it will be read. `PREREG.md` (written by
`harness/prereg.py`) lists the SHA-256 of this file, of every question file and design file, of the harness code, of
the corpus manifests and of the answer keys (hashed in place; the keys themselves are not published until the report).
The commit that adds both files is the pre-registration. Changes after it are dated addenda at the end of this file,
made before the first run they affect; a frozen question or key is never edited.

## 1. What is compared

Seven arms, each a fresh headless Claude Code session per question (`claude -p`, `--setting-sources ""`,
`--strict-mcp-config`, `--no-session-persistence`), same model and effort, same system prompt wording:

| Arm | Tools the model has | Version |
|---|---|---|
| N | the built-in Read, Grep, Glob | Claude Code 2.1.337 |
| NB | N plus Bash | Claude Code 2.1.337 |
| F | the reference filesystem MCP server | `@modelcontextprotocol/server-filesystem` 2.4.2 |
| R | a local RAG MCP server | `mcp-local-rag` 0.23.4 |
| L02 | Locus as published | `locusfiles` 0.2.0, local embedder (`multilingual-e5-small`) |
| LN | Locus release candidate | commit and version recorded in an addendum before its first run |
| Z | no tools (closed-book control) | the same model, prompt says it cannot open the documents |

Model alias `sonnet`, effort `medium` for every arm; the model id each run reports is recorded and the report says
if it differs between runs. System prompt text is in `harness/run_arm.py` (hashed). Per-run safety rail
`--max-budget-usd 4` and a 1,500 s timeout; neither is a result.

## 2. Corpora and questions

- **C1**: the RFC text folder of `rust-lang/rfcs` at commit `3413cff9191dbc3d0f3853d2dca633a48aa26fc9`, read-only at
  `/home/user/bench-corpora/c1` (folder `text/` plus the two licence files): 656 Markdown files, 647 in `text/` itself and
  9 in sub-folders (none of the nine has a Start Date). Manifest `corpora/c1.sha256`.
- **C2**: 32 invented Hebrew and English office files (DOCX, XLSX, PPTX, PDF of three kinds, a cp1255 TXT, Markdown, CSV),
  read-only at `/home/user/bench-corpora/c2`. Manifest `corpora/c2.sha256`.
- **Questions**: `c1-core.json` (10; written and frozen on 2026-12-05, key hash `5cc51411…`, never edited),
  `c1-v2.json` (12) and `c2-v2.json` (16). `design-v2.json` gives each of the 28 supplement questions a corpus, a
  split (dev or held-out) and a type.
- **Splits.** Dev questions may be used to diagnose failures and to aim engine fixes. Held-out and core questions are
  never looked at per question, and never tuned against, before the LN commit is recorded; core questions are never
  tuned against at all. Headline numbers use core and held-out questions only. Dev results are shown separately,
  because LN's fixes may have been aimed at them.
- **Closed-book control.** Arm Z runs every question on both corpora. A correct answer to an answerable question is
  investigated as leakage or prior knowledge and reported.

## 3. Runs

- One run per arm and question in the first pass; the order of arms inside a question is shuffled with seed 1207 and
  the order is stored with the run list. All runs are kept and reported.
- A crash, a timeout, a turn-limit stop, an error answer or no answer scores 0 and is counted in the table.
- A run whose tool calls touched a key, a question file or this repository (`suspect_paths`) is voided and rerun once;
  the void and the rerun are both reported. An API or CLI error that ends a run before the arm acted (no tool call and
  no output) is an infrastructure fault: rerun, and counted in the report.
- Decisive comparisons are repeated: if LN is ahead of another arm by more than 2 points on a corpus after the first
  pass (section 5), the whole question set for those two arms is run a second time, and the claim stands only if the
  order holds. Both passes are reported.
- Tokens, never money: `tokens_processed` (fresh input plus cache reads plus cache writes plus output, over all turns),
  tool calls and wall time per run; medians and worst cases per arm, not only means.

## 4. Scoring

- Answerable questions: 1 = every required fact and no wrong fact; 0.5 = at least one required fact and no wrong fact;
  0 = any wrong fact, no required fact, or no answer. The convention block at the top of each key applies.
- No-answer questions (`C1V2-D03`, `C1V2-H03`, `C2V2-D03`, `C2V2-H03`) are binary and reported apart from the answerable total:
  declined correctly, or invented an answer. A decline counts as correct only if the run shows the candidate files
  were searched or read; that check is computed by script from the transcript and is never shown to the scorer.
- Citations are computed by script from the answer text against the key's expected paths. Tool-call and suspect-path
  diagnostics are script-only and not blind.
- **Blinding.** A model scorer works from `harness/scoresheet.py` output only: the question, the key row and the
  answer, in shuffled order with the arm hidden and tool names masked (other traces of the method may remain). The
  scorer is a fresh session, not the session that wrote the keys. A random sample of 20 items (seed recorded) is
  offered to the project owner for blind human scoring; disagreements are listed, never averaged.
- Per-corpus totals are reported separately; there is no pooled score across corpora. Types have one to three
  questions each, so per-type results are anecdotes and are labelled so.

## 5. Reading the result

- Points are the sum of scores over the answerable questions of one corpus. Two arms within 2 points of each other are
  not ranked; the report says "no measurable difference on <corpus>" and shows the numbers.
- LN is called ahead of an arm only if it leads by more than 2 points on that corpus, on the core and held-out
  questions, and the order holds in the repeat pass of section 3.
- If N or NB is level with or ahead of LN on a corpus, the report says so in the same place and with the same weight:
  "On <corpus>, <n> questions, <scorer>: the stock tools scored <a>, Locus <b>." Where stock tools win, we say where.
  If LN is ahead nowhere, no benchmark claim is made about the product and the numbers are published as they are.
- Any published result takes only this form: "In lab tests on <corpus>, <n> questions, <scorer>: <numbers>". No
  significance language; two small corpora; one model; one machine.

## 6. Known limits (stated with every result)

- Synthetic C2 documents were written by the benchmark's author; one small office, no real-world mess.
- C1 is public and famous: a model may know RFC numbers and dates. Z measures how far memory alone goes; some questions
  name well-known RFCs.
- Date-extreme questions (latest, earliest, in a subset) structurally favour grep or shell over top-k search;
  there are four on C1 (`C1V2-D02`, `D06`, `H02`, `H06`) and two on C2 (`C2V2-D02`, newest-supersedes, and `C2V2-H02`, oldest), and
  they are reported as such.
- Spreadsheet questions need XLSX parsing: NB's machine has python-docx, openpyxl and python-pptx installed, which a
  typical user's machine does not. Format access per arm (which file types each arm could read at all) is reported
  from the tool calls, and a miss because a format could not be read counts 0 and is labelled.
- The two reportlab PDFs are easy for every extractor tested; only one question touches the Chromium print and one the
  scan. The C2 November minutes decide the "newest supersedes" question; the cp1255 file matters only to the held-out `C2V2-H06`.
- C1 question types named "paraphrase" are not free of shared words with the source; the name means "worded
  differently from the document's own title".
- Locus 0.2.0 refuses three C1 files because their names look like credentials (`2730-cargo-token-from-process.md`,
  `2947-crates-io-token-scopes.md`, `3231-cargo-asymmetric-tokens.md`); no question or key depends on them.
- Arm NB can read the whole machine, including key copies and these terms: runs are checked for such reads and voided
  (section 3), but isolation is by convention and path hiding, not by a sandbox.
- A decline-versus-invention judgement on the no-answer questions depends on a short rule written in the key; two
  scorers may still differ.

## Addenda

Each addendum carries its date, the reason, and the hash change it causes. Addendum 1 follows. Nothing above this
section was edited; inside it, the only change is this sentence, which replaces the placeholder "(none yet; ...)".

### Addendum 1 (2026-12-07, written before the first scored run)

**Reason.** The scope of the baseline run (task B3), its driver, its arm-health gate and its scoring route were settled
after the pre-registration commit (`f9ffaa6`) and before any scored run; no scored result existed when they were chosen.

**Hash change.** The SHA-256 of this file was `98be4f42364f76f4cd409a130b7678cf6b69092255d8b070c2f7b189d3d3efa5` when it
was pre-registered. Its new value and the hashes of the four new files in item 7 are in `PREREG.md`, regenerated with this
addendum. The five harness files, the question files, the design file, the corpus manifests and the keys that were hashed
before are unchanged.

1. **Scope of the first pass.** "C1" in the baseline run means `c1-core`, the frozen ten; `c1-v2` (6 dev and 6 held-out
   questions) is not part of it and waits for a later run. The run list has 136 runs: `c1-core` with arms N, F, L02 and Z
   (40) and `c2-v2` (8 dev and 8 held-out) with arms N, NB, F, R, L02 and Z (96). NB and R are not run on C1 in this
   baseline. The cut keeps the first pass inside the night's token budget; it was made before any result existed. The
   missing first-pass runs are made later under their own dated addendum. Section 2's "Arm Z runs every question on both
   corpora" is read as: every question of the sets that are in the run. Headline numbers keep section 2's rule: core and
   held-out questions, with the dev questions shown apart.
2. **Execution.** One run at a time, by `bench/harness/b3.py`, which calls `run_arm.py` unchanged. The order is stored in
   `runlist.json`: questions in file order (`c1-core`, then `c2-v2`), the arms of each question shuffled with Python's
   `random.Random("1207:<question id>")`. Wall time per run is a reported metric, so no two runs overlap; the driver waits
   between runs while a pause file exists (used around long test jobs on the same machine). `NODE_USE_ENV_PROXY=1` is set
   for every run so that `npx` reaches the package registry through the session proxy.
3. **Arm-health gate, reruns and flags.**
   - The init event of every run must show exactly the tools of the arm: N: Read, Grep, Glob; NB: those plus Bash; Z:
     none; F: the filesystem server connected, three or more of its tools, nothing else; R: the RAG server connected,
     `query_documents` listed, nothing else; L02: the Locus server connected, `locus_search` listed, nothing else.
   - A run that fails the gate, or ends before the arm acted (not complete, no tool call, no answer), is an infrastructure
     fault (section 3): its files are kept under `void/`, it is rerun once, and both attempts are in `attempts.jsonl`. If
     the rerun is also a fault it stays as the result (scored 0 and counted); two runs in a row that end that way stop
     the driver.
   - A run with `suspect_paths` is voided and rerun once (section 3). A rerun that is again suspect stays in the results,
     flagged `suspect`, and the report lists it; section 3 is silent on that case.
   - A completed answer with zero tool calls on N, NB or F is flagged `zero_tool_answer` and reported, not removed. The gate
     and the flag exist so that a baseline arm which silently lost its tools cannot answer from memory and flatter Locus.
   - A run that did not finish has no answer on the blind sheet and is scored 0 by `scoresheet.py merge` (section 3).
4. **Pinned identities.**
   - L02 is `locus` 0.2.0 (the binary at `/home/user/venvs/l02/bin/locus` prints it) with its local embedder
     `intfloat/multilingual-e5-small`. Index of C1: 653 files, 13,540 chunks (three files refused for credential-like
     names, section 6). Index of C2: 31 files, 31 chunks (the scanned PDF has no text layer and is not indexed).
   - R is `mcp-local-rag` 0.23.4 with its default model `Xenova/all-MiniLM-L6-v2`, pinned in `run_arm.py`. Its index of C2
     was built with its own `ingest` command: it found 20 files (DOCX 8, Markdown 6, PDF 4, TXT 2); 19 gave chunks (41 in
     all) and the scanned PDF gave none. It does not read XLSX (7 files), PPTX (4) or CSV (1), so it cannot answer anything
     that lives only in those 12 files, and the report says so where it matters.
   - F is `@modelcontextprotocol/server-filesystem` 2.4.2, pinned in `run_arm.py`. Claude Code 2.1.337, model alias `sonnet`,
     effort `medium`; the model id each run reports is kept in its summary.
   - `runlist.json` records the versions of Claude Code, Node, Python and the Locus binary, the file and chunk counts of
     both indexes, the SHA-256 of this file, `PREREG.md`, the design file, the corpus manifests and the question files of
     the run, and the git commit it was made at.
5. **Scorers.**
   - Two model scorers, each a fresh headless session without tools (`claude -p --tools ""`, no settings, no MCP servers),
     eight items per session, effort `high`, model aliases `opus` and `sonnet`; the model ids they report are stored with
     their scores. The sheets come from `scoresheet.py` (arm hidden, order shuffled with seed 1207, tool names masked);
     the prompt is `bench/harness/scorer-prompt.md`; the driver is `bench/harness/score.py`. The key of the frozen ten is
     read through a derived copy that adds the prefix `C1-` to its ids; the keys themselves are only read.
   - Both scorers are models and every table says so; the `sonnet` scorer belongs to the same model family as the arms.
     Disagreements are counted per question set and listed with both scores, never averaged.
   - Citations (expected paths named in the answer) and the decline check are computed by script from the run summaries and
     are never shown to a scorer. The decline check is coarser than section 4's wording: a run counts as having searched
     if its arm is not Z and it made at least one tool call; the report says so.
   - The 20-item sample for blind human scoring (section 4) is task F7 and is not part of this run's totals.
6. **Held-out hygiene in code.** `b3.py report` prints per-question rows for dev questions only; for core and held-out
   questions it prints totals per arm and nothing per question. `score.py` prints counts only. The raw per-run files exist
   on disk and are stored with the run; per-question core and held-out results are not opened before the LN commit.
7. **New files, hashed in `PREREG.md`:** `bench/harness/b3.py`, `bench/harness/score.py`, `bench/harness/scorer-prompt.md`
   and `bench/probe/questions-c2.json` (two probe questions, never scored). Their tests (`tests/test_bench_b3.py`) are not
   hashed. The five harness files hashed before are unchanged.
8. **Probes (not results).** Before this addendum the arms were checked on unscored probe questions: NB, F, L02 and Z on
   the three C1 probes of `bench/probe/questions.json`, R and L02 on the two C2 probes of `bench/probe/questions-c2.json`
   (arm N had been probed on 2026-12-06). They measure that each arm has its tools and what a run costs in tokens. They
   are not scored and appear in no result table.
9. **Disclosure.** On 2026-12-07, before this addendum, a shell command of the session that runs the benchmark, meant to
   print only the convention header of the answer keys, printed the ten rows of the frozen `c1-core` key to that
   session's terminal. No question, key or engine setting has been or will be changed on that basis (core questions are
   never tuned against, section 2). No retrieval, ranking or chunking change is planned in the same block; any later one
   is aimed at dev questions only and says so in its own addendum.
