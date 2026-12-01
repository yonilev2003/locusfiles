# Benchmarks

Definitions, and the code that implements them: `fetch.py` (datasets), `b1.py` (B1), `lift_kit.py` and `lift_score.py` (the Lift kit), `stats.py`. What each script has and has not been run on is in `ops/STATUS.md`; data sources and licences are in `public/SOURCES.md`.

## Question files

CSV with header `id,language,question,expected_files,key_facts,split,origin`.
- `language`: `en` or `non-en`.
- `expected_files`: one or more paths relative to the corpus root, separated by `|`.
- `key_facts`: one or two short strings that a correct answer must contain, separated by `|`.
- `split`: `dev` or `final`. A set marked frozen is never used to choose parameters (chunk size, top-k, weights) and never edited.
- `origin`: `written`, `generated` or `dataset`. Questions made by a model are always `generated`; `dataset` means the question and its label come from a public dataset unchanged.

## Datasets

The primary measures use public datasets with their own questions and relevance labels (finance documents, non-English Wikipedia question answering, optionally one BEIR set), converted to one document per file. Nobody edits their questions or labels, and nothing is tuned on them. Because such sets are probably in model training data, every Lift question also runs with no tools; questions that the bare assistant answers correctly are reported as general knowledge, in a row of their own. A maintainer's private questions are a local demonstration only and are not part of any published number.

## How to read the published numbers

- **Held-out data only.** Published results come from the test splits of public datasets (for a dataset without splits, from the whole set). Nothing is tuned on them. Where a dataset has training and development splits, only those may be used to choose settings; the test split is used to report.
- **Multilingual by design.** Locus is built and tuned for multilingual use in general, not for any single language.
- **Private folders.** The maintainer uses Locus every day on their own folders, so settings adjusted along the way are likely to suit those folders better than anyone else's. Results on private folders are shown as a demonstration only and are never part of a published number.
- **No training code.** Locus ships a pretrained embedding model; this repository contains no model-training code.
- **Licences.** A dataset whose licence is non-commercial or unclear is used for internal measurement only: no score from it is published or used in marketing, and it is never used for tuning. It is fetched by script and never committed (`public/SOURCES.md`).

## B1: retrieval

Index the corpus, run every question through the same search path as `locus query`, keep the first 5 distinct files.
- recall@5: the share of questions whose expected file is among them. MRR: mean of 1 / rank of the first expected file (0 if absent).
- Report counts (k of n), the Wilson 95% interval, and the numbers per language. Say which embedder ran (the deterministic test embedder or the real model).
- One command reproduces the table from a clean checkout. Running it twice must give the same numbers.
- As implemented (`python bench/b1.py --embedder local|hash`): MRR is taken over the same first 5 files (MRR@5). Queries run in freshly started processes against the saved index, like `locus serve` after `locus index`, because the same saved index gives slightly different rankings from one process to the next. The headline is the median of 5 such loads and the table also shows the range; "the same numbers" therefore means within that range. `--embedder hash` is the deterministic test embedder: it checks the harness and says nothing about the product's model.

## Lift: an assistant with Locus against the same assistant without it (formerly B2; the maintainer also runs it locally on private files)

Two arms, same assistant and same model, each question in a new conversation:
- A: the assistant with Locus connected, no instruction to use it.
- B: the same assistant with ordinary read access to the same folder.

An answer passes only if all three hold: it is correct by the key facts; the passage it was given supports it; the file it cites is among `expected_files`.
For each failed answer record one cause: (a) the assistant did not search, (b) the search missed the source, (c) the source was found but the answer is wrong.
Compare A and B with the paired difference in pass rate and a 95% interval; say which method (exact paired or bootstrap). Always report the result, including an interval that contains zero.

As implemented: 30 questions per dataset, drawn by `lift_kit.py draw` with the recorded seed (the 30 ids with the smallest sha256 of `seed:id`; only ids are committed). Pass = the blind judge says correct and supported, and a cited path has the file name of an expected file. Method: percentile bootstrap over questions (seed recorded) plus the exact McNemar p-value. Nobody chooses or writes these questions, neither the maintainer nor an assistant: `lift_kit.py draw` selects them from the datasets by the recorded seed, the ids are committed, and `reproduce.py` fails if drawing again changes them. The maintainer's only inputs are the assistant commands for the three arms. Questions that arm C passes are listed as general knowledge and left out of the A-versus-B comparison. The kit is tested on canned data and a stub assistant; it has not been run against a real assistant.

### Running Lift with Claude Code

The runner starts one `claude -p` process per question and arm. Three things keep the arms honest. A separate profile
(`CLAUDE_CONFIG_DIR`) so your own settings, memory and MCP servers are not loaded; `--strict-mcp-config` so only the
MCP servers named in the command exist; and a tool log in the output (`--output-format stream-json --verbose`) that the
scorer uses to check each arm (C called no tool, A only Locus's, B no MCP tool) and to label "did not search". Do not use
`--bare` with a logged-in account: it reads only `ANTHROPIC_API_KEY`, so it would bill the API. These flags were read
from `claude --help` of version 2.1.333; the output format was not available to the author, so run `check` first.

```bash
# once: a profile for the benchmark, then /login inside it and /exit
CLAUDE_CONFIG_DIR="$HOME/.claude-bench" claude

python bench/b1.py --embedder local --fresh          # builds the indexes arm A searches
python bench/lift_kit.py mcp-config --embedder local --python "$PWD/.venv/bin/python"

P="CLAUDE_CONFIG_DIR=$HOME/.claude-bench"
BASE='claude -p {prompt} --output-format stream-json --verbose --no-session-persistence --disable-slash-commands --strict-mcp-config'
A="$BASE --mcp-config {mcp} --tools '' --allowedTools mcp__locus__locus_search,mcp__locus__locus_list_sources,mcp__locus__locus_read_file"
B="$BASE --tools Read,Glob,Grep --allowedTools Read,Glob,Grep --add-dir {root}"
C="$BASE --tools ''"

python bench/lift_kit.py check --arm A --dataset parashoot --env "$P" --cmd "$A"   # one question, nothing saved
python bench/lift_kit.py check --arm B --dataset parashoot --env "$P" --cmd "$B"
python bench/lift_kit.py check --arm C --dataset parashoot --env "$P" --cmd "$C"
# when "tools called" is right for each arm, run all three
python bench/lift_kit.py run --arm A --env "$P" --cmd "$A"
python bench/lift_kit.py run --arm B --env "$P" --cmd "$B"
python bench/lift_kit.py run --arm C --env "$P" --cmd "$C"
```

Use the same `--model` in the three commands if you choose one. The assistant runs inside the dataset's folder.

## B3: scale

Index time, disk, memory and query latency (p50, p95) at 1,000 and 10,000 files with the real model; tokens per answer where measurable. Publish what you measure; the only requirement is a complete table with the machine described.

As implemented (`python bench/b3_scale.py --embedder local|hash --sizes 1000 10000`): a generated, deterministic corpus (invented words, a third in a non-Latin script, three unique marker words per document), so the table measures volume and not retrieval quality. It reports index time, peak memory of the indexing process, size of the data directory, query latency (p50, p95, the first query) in a fresh process, and the characters one answer carries. Tokens per answer are not measured (no assistant in the loop). Counts and sizes are deterministic; timings vary by about 5% between runs.

## B4: no egress

Run indexing and searching with the local embedder under a check that fails on any outbound connection. Report what was checked and what was not.

As implemented (`python bench/b4_no_egress.py`): the engine's command line (index, query, query --json, sources, read, stats) on a small generated folder, under (1) a Python-level guard that records and refuses every non-local connection or lookup, a connection to the configured proxy included, and (2) on Linux a network namespace with no network at all. Canaries show the guard can fail. Where the local model cannot be downloaded the run uses the test embedder and says so.

## B5: reproduce

A single documented command that rebuilds every number above from a clean checkout and compares it with the committed table, within a stated tolerance.

As implemented: `python bench/reproduce.py` (`--quick` for a short run). The tolerances are constants at the top of the script, derived from the spread that was measured, and are listed in its docstring. Timings are shown and never compared. The assistant arms of Lift cannot be rebuilt by a script; for Lift the command checks that the drawn questions are unchanged and runs the kit's offline tests.
