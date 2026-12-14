# Head-to-head: Locus and the reference filesystem MCP server, same questions, same model (2026-12-09)

**In one paragraph.** We asked the same 10 frozen questions about 658 files of public text through two MCP servers, with
the same AI client and model, in fresh sessions, and had the answers scored by two AI scorers, with partial blinding.
When the files keep their descriptive names (corpus 1), the scores were similar (Locus 19, filesystem server 19.5 out of
20; the order changes under strict scoring); Locus names the source file path about twice as often, with 30% fewer tool
calls, and is about a quarter slower and 15% pricier per question. When the same files are renamed `doc-NNNN.md` on
purpose (corpus 1b, written down as an addendum before the renamed run, but after the results of both corpus 1 runs were
known), Locus answered 9.5 and 10 of 10 correctly against 7 and 5.5, with 70 tool calls against 4,693, $1.53 of model
cost against $13.16, and 4.9 minutes against 55, for 20 questions per arm. Real folders sit somewhere between the two
corpora. English only, one corpus, 10 questions. This is not a comparison with Claude Code's own Grep/Read: the client's
built-in tools were off in both arms.

Run and scored by AI agents (Claude) in one Linux container; no person scored, and the blinding was partial. Not
independently reproduced. Everything needed to check or repeat it is in this folder, except the raw session
transcripts (below).

## What was compared

| | Arm A | Arm B |
|---|---|---|
| MCP server | `@modelcontextprotocol/server-filesystem`, the reference filesystem server, started with `npx -y` (its `package.json` on the runner said version 1.0.0) | Locus 0.2.0 from PyPI (`locusfiles[local]`), `locus serve`, default on-device embedder (`intfloat/multilingual-e5-small`, int8 ONNX) |
| Tools the model could call | that server's tools only (read, list, search file names, directory tree) | that server's tools only (`locus_search`, `locus_read_file`, `locus_list_sources` and the help tools) |
| Index | none | the corpus folder, indexed once before the run with `locus index` |

Both arms used the same client and settings:

- Claude Code 2.1.340, headless (`claude -p`), on Linux x86_64 in a cloud container. Windows and macOS were not run.
- Model `claude-sonnet-5-5`, the same prompt (the question text, verbatim), one fresh session per question and arm.
- **The client's built-in tools were off** (`--tools ""`), only the arm's MCP server was allowed (`--strict-mcp-config`,
  `--allowedTools mcp__fs` or `mcp__locus`), no settings or project files (`--setting-sources ""`), no slash commands,
  no session persistence, at most 30 turns and $1.50 of model cost per session (`--max-budget-usd 1.5`).
- The working directory was the corpus folder for both arms (the filesystem server takes its allowed folder from the
  client's roots).
- The answer key was kept outside every folder either arm could read.

So this compares two MCP servers under one client. It does not measure Claude Code with its own Grep and Read, which
is a stronger baseline than the reference filesystem server, and it says nothing about other clients or models.

## The two corpora

**Corpus 1: descriptive names.** The `text/` folder of [rust-lang/rfcs](https://github.com/rust-lang/rfcs) at commit
`3413cff9191dbc3d0f3853d2dca633a48aa26fc9`: 658 files (656 Markdown RFCs and 2 SVG diagrams), 11 MB, with names
such as `2514-union-initialization-and-drop.md`. Five of the Markdown files are translations of one RFC (Japanese,
Korean, Russian, two Chinese); everything else, the questions and every file in the answer key are English. Locus
indexed 653 of the 656 Markdown files: it refused 3 because "token" in their names looks like a credential file to
its deny-list (`2730-cargo-token-from-process.md`, `2947-crates-io-token-scopes.md`,
`3231-cargo-asymmetric-tokens.md`); none of them is in the answer key. Locus does not index `.svg`. The filesystem
server could read all 658 files.

**Corpus 1b: the same files, names that say nothing.** Written down as an addendum to the protocol before this copy was
indexed or run (see `protocol.md`), but after the results of both corpus 1 runs were known: the idea of renaming came
from the first corpus 1 run, where the filesystem arm leaned on file-name search. The 658 files were flattened and
renamed `doc-0001.md` to `doc-0658.md` (the SVGs keep `.svg`) by a seeded shuffle (seed 20261209); the content is
byte-identical. The name map is `results/rfcsanon-name-map.json`; `make_corpus_1b.py` rebuilds the copy from corpus 1
and checks its SHA-256 (`f1cb5ad82f8aeedde6012f1e8eb70c1b36218a575cd2e28657e073a5e31ae77f`). With neutral names Locus
refused nothing and indexed all 656 Markdown files. Known leak, accepted before the run: every RFC's text still carries
its number, and some texts link to other RFCs by their original file names. Corpus 1b tests what happens without
file-name search; it does not hide which RFC a file is.

The renaming was deliberate. It is one synthetic condition: a real folder has some descriptive names and some that
say nothing (`final_v2.docx`, `Scan 0042.pdf`), so real folders sit between corpus 1 and corpus 1b.

## Questions, key and runs

- **10 questions, frozen 2026-12-05 before any run** (`questions-frozen.md`, machine-readable in
  `questions-rfcs.json`; `questions-rfcsanon.json` is the same file): 4 lookups, 4 cross-file syntheses and 2
  "list every X" enumerations. Each needs two or more files.
- **Answer key** (`key/answer-key.md`): the required facts and the expected files per question. Its SHA-256,
  `5cc514110945100212f2d2426b266febd38fdab111235c46ae600b5ac724debc`, was recorded in `questions-frozen.md` at freeze
  time and matched before the first scored run; the file here is unchanged. For corpus 1b the expected files map
  through the name map (`results/rfcsanon-key-paths.md`).
- **Runs:** two runs per corpus, each with a fresh session per question and arm: 4 runs, 80 sessions. A 21-file
  sanity run on the demo vault in `tests/fixtures/` came first; it was not scored and is not published here.

## Scoring

- **Rules, fixed in the protocol before any run:** per answer, 1 = all required facts and no wrong fact, 0.5 =
  partial, 0 = wrong or missing. Citations: one point per expected file whose path or file name the answer writes.
  Completeness claims that were not checked are recorded separately.
- **Blind:** `make_sheet.py` put the two answers to each question on an anonymous sheet as X and Y in random order and
  wrote the X/Y-to-arm map to a separate file (`results/arm-map-*-SEALED.json`). Scores were written before the maps
  were opened. In the published sheets the absolute folder of the corpus is replaced by `<corpus-rfcs>` or
  `<corpus-rfcsanon>`; nothing else in them was changed.
- **Two scorers, both Claude agents:**
  - corpus 1: scorer 1 was the Claude session that ran the benchmark, scoring from the anonymous sheet with the map
    still sealed (`results/rfcs-run1-scored.json`, `results/rfcs-run2-scored-blind.json`); scorer 2 was an
    independent agent that saw only the anonymous sheets and the key (`results/scorer2-blind.json`);
  - corpus 1b: two independent agents, each given only the anonymous sheets, the key and the name map, neither
    with access to the other's file (`results/rfcsanon-scorer1-blind.json`, `results/rfcsanon-scorer2-blind.json`).
- **Agreement:** on each corpus the two scorers gave the same correctness score to all 40 answers. They differ under
  the strict "no wrong fact" reading in three places, all listed below.
- **Deviation from the protocol:** the protocol planned one of the two scorers to be a person. No person scored.
- **Blinding is partial:** some answers mention their tool ("chunk 23", "I have no shell tool"), so a scorer could
  sometimes guess the arm.

## Results

Arm A = reference filesystem MCP server, arm B = Locus. `python summarise.py` prints these tables from the files in
`results/` and `sessions/`.

### Per run

| Run | Arm | Correct, scorer 1 | Correct, scorer 2 | Strict (s1 / s2) | Paths named (s1 / s2) | Tool calls | Wall time (s) | Model cost (USD) | Stopped by the cost cap |
|---|---|---|---|---|---|---|---|---|---|
| corpus 1, run 1 | A | 10 | 10 | - / 9.5 | 11 / 11 | 50 | 121 | 0.66 | 0 |
| corpus 1, run 1 | B | 9.5 | 9.5 | - / 9.5 | 22 / 22 | 34 | 145 | 0.74 | 0 |
| corpus 1, run 2 | A | 9.5 | 9.5 | - / 9 | 12 / 11 | 46 | 109 | 0.56 | 0 |
| corpus 1, run 2 | B | 9.5 | 9.5 | - / 9.5 | 22 / 22 | 33 | 147 | 0.66 | 0 |
| corpus 1b, run 1 | A | 7 | 7 | 7 / 7 | 8 / 8 | 2,448 | 1,732 | 6.81 | 1 |
| corpus 1b, run 1 | B | 9.5 | 9.5 | 9.5 / 9.5 | 22 / 22 | 38 | 153 | 0.84 | 0 |
| corpus 1b, run 2 | A | 5.5 | 5.5 | 5.5 / 5.5 | 4 / 4 | 2,245 | 1,585 | 6.35 | 0 |
| corpus 1b, run 2 | B | 10 | 10 | 9.5 / 10 | 22 / 22 | 32 | 140 | 0.69 | 0 |

- Correct is out of 10. "Paths named" is out of 23 per run on corpus 1 (scorer 1 counted Q10 as one expected file)
  and out of 28 per run on corpus 1b (Q10 counts the RFC that names the five earlier RFCs plus those five).
- **Strict differences.** Corpus 1: both arm A answers to Q5 say RFC 2052 has no file in the corpus, which is false.
  Scorer 2 gave a strict 0.5 for each; scorer 1 kept no strict column for corpus 1 and later agreed with that reading
  (strict totals A 9.5 and 9.0, B 9.5 and 9.5). Corpus 1b, run 2, Q5 for Locus: scorer 1 read "the indexed files give
  only its number" as a false claim that RFC 2052 is absent (0.5); scorer 2 read it as "the files I retrieved" (1).
- Wall time and cost are summed over the 10 sessions of the run. Cost is `total_cost_usd` as Claude Code reported it.
- One session hit the $1.50 cap: arm A, corpus 1b run 1, Q4, after 601 tool calls; it returned no answer and scored 0.
  The cap stops a session after it is crossed, so that session cost $1.52.
- Arm B's tool calls include 3 attempts to call a shell tool that did not exist (refused by the client).

### Both runs together (scorer 1; scorer 2 gives the same correctness)

| Corpus | Arm | Correct (of 20) | Paths named | Tool calls | Wall time | Model cost |
|---|---|---|---|---|---|---|
| 1, descriptive names | A: filesystem server | 19.5 | 23 of 46 | 96 | 230 s (3.8 min) | $1.22 |
| 1, descriptive names | B: Locus | 19 | 44 of 46 | 67 | 292 s (4.9 min) | $1.39 |
| 1b, names replaced | A: filesystem server | 12.5 | 12 of 56 | 4,693 | 3,318 s (55.3 min) | $13.16 |
| 1b, names replaced | B: Locus | 19.5 | 44 of 56 | 70 | 292 s (4.9 min) | $1.53 |

On corpus 1, Locus used 30% fewer tool calls, took 27% longer and cost 14% more ($1.39 against $1.22; about 15%
with the per-run figures rounded to cents). Counting an RFC number as a citation as well as a path, both arms named
about the same number of expected files on corpus 1 (scorer 2, per run: filesystem 27, Locus 28, of 28): the
difference is that Locus answers name the file you can open, while on this corpus the filesystem arm usually named the
RFC number instead. In a folder without document numbers, only the path identifies the source.

### Correctness per question (scorer 1)

| Run | Arm | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | Q9 | Q10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| corpus 1, run 1 | A | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| corpus 1, run 1 | B | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0.5 | 1 |
| corpus 1, run 2 | A | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0.5 | 1 |
| corpus 1, run 2 | B | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0.5 | 1 |
| corpus 1b, run 1 | A | 0.5 | 1 | 1 | 0 | 1 | 0.5 | 0.5 | 0.5 | 1 | 1 |
| corpus 1b, run 1 | B | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0.5 | 1 |
| corpus 1b, run 2 | A | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 1 |
| corpus 1b, run 2 | B | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |

Q9 asks for every RFC whose feature name contains "union" (key: 4). It is the only question on which the filesystem
server scored higher than Locus in any run (corpus 1 run 1 and corpus 1b run 1): in three of the four runs Locus's
list missed one or two of the four.

## The claim rule and the predictions

- **Claim rule (protocol, before any run):** say "Locus is better" only if Locus beats the filesystem server by at
  least 2 of 10 correct answers on the large corpus, and the order holds in a second run.
  - Corpus 1: **not met.** A tie (19.5 against 19; strict 18.5 against 19). No accuracy claim either way.
  - Corpus 1b: **met.** +2.5 in run 1 and +4.5 in run 2 (+4.0 under scorer 1's strict reading).
- **Predictions for corpus 1b (addendum, written after both corpus 1 runs and before corpus 1b was indexed or run):**
  - "Arm A's correctness falls by at least 2 points from its corpus 1 average (9.75), or its tool calls rise by at
    least 50%": **both held.** Arm A averaged 6.25 (a fall of 3.5), and its calls went from 96 to 4,693 for 20
    questions.
  - "Arm B stays within 0.5 of its corpus 1 average (9.5)": **held**, at 9.75.

What drove the difference, read from the session logs and not tested separately: on corpus 1 the filesystem arm
found most answers with file-name search (`search_files`), because RFC file names describe the RFC. On corpus 1b it
had to list and open files one by one, hundreds of reads per question on Q1, Q3, Q4, Q9 and Q10, and it answered from
the model's memory or stopped short where it ran out of turns or budget. Locus's calls and cost barely moved between
the corpora (67 to 70 calls, $1.39 to $1.53).

## Limits

- One corpus, English only (apart from five translated files that no question touches), one client, one model,
  10 questions, two runs per corpus. n is small, so there is no significance testing.
- Corpus 1b is one synthetic condition. Real folders, with mixed names, formats and languages, were not tested.
- Both scorers are models. No person scored, and blinding is partial.
- Arm A is the reference filesystem server with no index. The client's built-in Grep and Read were off in both arms,
  so this is not a comparison with Claude Code's own tools, with other search tools, or with other MCP servers.
- One machine (Linux x86_64). Wall times include the local embedding of each query in arm B and depend on the machine.

## What the cost figures are

The cost columns are the AI model's token cost for each session, as the client reported it. They are not a Locus
price: Locus's default local embedder runs on the computer and costs nothing per query. A search result from Locus
carries chunk text, the likely reason arm B cost more than arm A on corpus 1 despite fewer calls. All four scored
runs together cost about $17 of model use, most of it arm A on corpus 1b.

## Files in this folder

| File | What it is |
|---|---|
| `protocol.md` | The protocol as written before any run, with its appended dated notes and the corpus 1b addendum (written after both corpus 1 runs and before corpus 1b was indexed or run). Public copy: internal notes replaced in square brackets, original SHA-256 given at the top. |
| `questions-frozen.md` | The frozen questions with the answer-key hash. Public copy, same treatment. |
| `key/answer-key.md` | The answer key, unchanged (its SHA-256 matches the frozen value). |
| `questions-rfcs.json`, `questions-rfcsanon.json` | The questions as the runner reads them (identical). |
| `armA-*.json`, `armB-*.json` | The MCP configurations per arm and corpus, with absolute paths replaced by `/ABSOLUTE/PATH/TO/...`. |
| `run_h2h.py` | The runner, as run (only its docstring's path to the protocol was shortened). |
| `make_sheet.py` | Builds the anonymous answer sheet and the sealed arm map for a run. |
| `make_corpus_1b.py` | Rebuilds corpus 1b from corpus 1 with the name map and checks its SHA-256. |
| `summarise.py` | Prints the tables above from `results/` and `sessions/`. |
| `results/scoring-sheet-*-BLIND.md` | The four anonymous answer sheets the scorers read (corpus folder shown as `<corpus-rfcs>`/`<corpus-rfcsanon>`). |
| `results/arm-map-*-SEALED.json` | Which of X and Y was which arm, per question. |
| `results/*scored*.json`, `results/*scorer*.json` | The scores, with each scorer's reasons. |
| `results/rfcsanon-name-map.json`, `results/rfcsanon-key-paths.md` | Corpus 1b's name map and the expected files under their new names. |
| `sessions/<run>/Q<n>-<arm>.json` | What the runner kept per session: the answer, the tools called in order, tool-call count, turns, wall time, cost, exit status. |

The raw stream of each session (every tool call and result, about 5 MB compressed for the four runs) is not in this
repository; it is available on request through a GitHub issue.

The answers quote short passages of the RFCs. rust-lang/rfcs says in its README that it is being licensed under
Apache-2.0 or MIT. Everything else here is under this repository's licence.

## How to reproduce

You need Claude Code with access to `claude-sonnet-5-5` (model use costs money: about $2.60 for both corpus 1 runs,
about $15 for both corpus 1b runs), Node.js for `npx`, and Locus 0.2.0.

```bash
git clone https://github.com/rust-lang/rfcs && git -C rfcs checkout 3413cff9191dbc3d0f3853d2dca633a48aa26fc9
cp -r rfcs/text corpus-rfcs                      # corpus 1: 658 files
python make_corpus_1b.py corpus-rfcs corpus-rfcsanon   # corpus 1b; prints the SHA-256 and whether it matches
uv tool install --python 3.12 "locusfiles[local]==0.2.0"
LOCUS_DATA_DIR=$PWD/data-rfcs locus index corpus-rfcs
LOCUS_DATA_DIR=$PWD/data-rfcsanon locus index corpus-rfcsanon
```

Put the corpus folders next to `run_h2h.py` (it runs each session from `corpus-<name>` beside it), replace the
`/ABSOLUTE/PATH/TO/...` placeholders in the four `arm*.json` files, then run one corpus at a time:

```bash
python run_h2h.py rfcs runs/rfcs-run1            # 20 sessions; writes Q<n>-<arm>.json and .jsonl per session
python make_sheet.py rfcs runs/rfcs-run1 rfcs-run1   # blind/scoring-sheet-rfcs-run1.md and a sealed arm map
```

Score the sheet against `key/answer-key.md` before opening the arm map. Results will differ from ours in detail:
the model is not deterministic, and the filesystem server that `npx -y` fetches may be a newer version.
