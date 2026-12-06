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

(none yet; each addendum carries its date, the reason, and the hash change it causes)
