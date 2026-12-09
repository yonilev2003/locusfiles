# Head-to-head: Locus vs the free filesystem MCP (pre-registered protocol)

> **Public copy** of the pre-registered protocol, published 2026-12-09 after the runs. Text in square brackets
> replaces internal notes (approvals, private repository paths, a name); nothing else differs from the original.
> SHA-256 of the original file: `b2bfaa2af282735eadc84388df057519c24b1a1438404ddcf37260ce5134de0b`.

*Written 2026-12-04, before any run. [Internal approval note removed.] Purpose: answer "why not the free filesystem MCP or native search?" with evidence. Nothing in this file may be edited after the first run starts, except by an appended dated note.*

## Arms
- **A (baseline):** Claude Code with the reference filesystem MCP server (`@modelcontextprotocol/server-filesystem`) on the corpus folder, no Locus.
- **B (Locus):** the same Claude Code and model, Locus 0.2.0 (or rc3) indexed on the same folder, no filesystem MCP.
- Same model, same prompt wording, fresh session per question, `--setting-sources ""` and no project CLAUDE.md, corpus copied read-only to one fixed path, answer key stored outside any folder an arm can read (the vault README warns an assistant reads a key left inside).

## Corpora
1. **Demo vault** (21 files, `tests/fixtures/demo-vault`, key `tests/fixtures/demo-vault-key.json`): a sanity check only. Expect the baseline to do well on 21 files; report that honestly.
2. **Large public corpus** (300 or more text files, public licence, not personal): [the maintainer] picks one before runs (for example a public documentation repository) and the questions below are written **before** looking at either arm's output.

## Questions
10 cross-file questions per corpus (needs 2 or more files), written and frozen first: 4 lookup, 4 cross-file synthesis, 2 "list every X" enumeration questions. Demo vault: use the key's questions (Q1, Q2, D1 and the rest). Each has a key listing the expected paths and exact facts.

## Scoring (fixed now)
Per answer: correct (all required facts, no wrong fact) = 1, partial = 0.5, wrong or missing = 0. Citation score: the right file path named = 1 per expected path. Also record: tool calls, wall time, whether the answer claims completeness it did not check. Two scorers ([the maintainer] plus one other person or model) score blind to the arm; disagreements are listed, not averaged away.

## Pass rule and reporting
- Report both arms' totals, per-question table, and all transcripts, including any question where the baseline wins or ties.
- Claim "Locus is better" only if B beats A on correct answers by at least 2 of 10 on the large corpus **and** the order holds on a second run. Otherwise report "no clear difference" and say what Locus adds (citations, speed, enumeration), if the data shows it.
- n is small: no significance language.

## Setup commands (Mac or Windows PowerShell)
Arm A: `claude mcp add fs -- npx -y @modelcontextprotocol/server-filesystem <corpus path>`.
Arm B: `uv tool install --python 3.12 "locusfiles[local]"`, `locus index <corpus path>`, `claude mcp add locus -- <path to locus> serve`. Never run both servers in one session.

Save transcripts under `[private repository]/runs/<date>/`.

---
## Appended note, 2026-12-09 (before any scored run; the protocol above is otherwise unchanged)
[Internal approval note removed.] Runner: `[private repository]/run_h2h.py` (committed with the results; published here as `run_h2h.py`). Clarifications made by Claude (Sonnet 5.5) while building the harness, to be confirmed or reversed by [the maintainer]:
1. **Built-in tools off in both arms** (`--tools ""`), only the arm's MCP server allowed (`--strict-mcp-config`, `--allowedTools mcp__fs` or `mcp__locus`), `--setting-sources ""`, `--disable-slash-commands`, `--no-session-persistence`, fresh session per question, model `claude-sonnet-5-5`, `--max-turns 30`, budget cap per session. Reason: in this container an arm with Bash/Read could read the answer key on the same disk, and this isolates the single variable the protocol asks about (filesystem MCP vs Locus). **Consequence:** this does not measure "Claude Code with its own Grep/Read", which is a stronger baseline; a second condition with built-ins on is a separate decision (cost and key isolation).
2. **Working directory = the corpus folder for both arms.** Cause: the reference filesystem MCP server takes its allowed directory from the client's roots (Claude Code's working directory) and ignores the path argument; a first pilot with a neutral working directory made arm A see an empty folder (invalid, discarded; kept as `runs-pilot-invalid-cwd-bug`). Fix: run from the corpus path.
3. **Runner is Claude Code 2.1.340 on Linux x86_64 in an Anthropic cloud container**, Locus 0.2.0 (`locusfiles[local]`, on-device ONNX embedder), `@modelcontextprotocol/server-filesystem` via `npx -y` (version recorded in the run folder). Windows and macOS are not covered.
4. **Corpus 1 copy:** `rust-lang/rfcs` `text/` at commit `3413cff9191dbc3d0f3853d2dca633a48aa26fc9`; the copy holds 658 files (the candidates note counted 656 `.md`; the two extra files are not Markdown RFCs). The answer-key SHA-256 matches the frozen value `5cc51411...debc` before the first scored run.
5. **Scoring:** the first scorer is Claude, blind to arm (shuffled anonymous answer sheet, arm map held in a separate file until all scores are fixed). The second scorer is [the maintainer] or another person; disagreements are listed.

## Pre-registration addendum 2026-12-09 (written and committed BEFORE corpus 1b was indexed or run)

**Hypothesis H-name (from run 1, not tested):** arm A's correctness on corpus 1 depends on descriptive file
names (arm A used file-name search 18 times in run 1; RFC file names such as `2514-union-initialization-and-drop.md`
give answers away). Real folders often have non-descriptive names.

**Corpus 1b:** the same 658 files of the corpus 1 copy (commit 3413cff9), flattened and renamed to
`doc-NNNN.<ext>` by a seeded shuffle (seed 20261209). Content is byte-identical. Corpus SHA-256 (names + bytes, sorted):
`f1cb5ad82f8aeedde6012f1e8eb70c1b36218a575cd2e28657e073a5e31ae77f`. The name map lives outside the corpus folder.
Known leak, accepted: some texts link to other RFCs by their original file names, and every RFC header carries its
number; this tests file-name search, not number lookup. With neutral names the 3 files Locus refused for
credential-looking names are no longer refused, so both arms see all 658 files.

**Same 10 questions and key facts**; expected paths are mapped through the name map for citation credit.
Settings identical to runs 1 and 2 (built-ins off, fresh session per question, same model, $1.5 cap).

**Predictions (fixed now):** if H-name holds, arm A's correctness on 1b falls by at least 2 points against its
runs-1/2 average (9.75) or its tool calls rise by at least 50%; arm B stays within 0.5 of its average (9.5).
**Claim rule unchanged:** "Locus better when file names are not descriptive" only if B >= A + 2 in run 1b-1 AND
the order holds in run 1b-2. Anything less is reported as measured, with no claim.
**Runs:** two (about $1.3 each). Scoring: blind, same rules, arm map sealed until scores are fixed.
