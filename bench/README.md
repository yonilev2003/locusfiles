# Benchmarks

Definitions only. The code is written by the tasks in `ops/CLOUD-GOAL.md`. Nothing here has been run.

## Question files

CSV with header `id,language,question,expected_files,key_facts,split,origin`.
- `language`: `he` or `en`.
- `expected_files`: one or more paths relative to the corpus root, separated by `|`.
- `key_facts`: one or two short strings that a correct answer must contain, separated by `|`.
- `split`: `dev` or `final`. A set marked frozen is never used to choose parameters (chunk size, top-k, weights) and never edited.
- `origin`: `written` or `generated`. Questions made by a model are always `generated`.

## Datasets

The primary measures use public datasets with their own questions and relevance labels (finance documents, Hebrew Wikipedia question answering, optionally one BEIR set), converted to one document per file. Nobody edits their questions or labels, and nothing is tuned on them. Because such sets are probably in model training data, every B2 question also runs with no tools (arm C); questions that C answers correctly are reported as general knowledge, outside the A-versus-B comparison. A maintainer's private questions are a local demonstration only and are not part of any published number.

## B1: retrieval

Index the corpus, run every question through the same search path as `locus query`, keep the first 5 distinct files.
- recall@5: the share of questions whose expected file is among them. MRR: mean of 1 / rank of the first expected file (0 if absent).
- Report counts (k of n), the Wilson 95% interval, and the numbers per language. Say which embedder ran (the deterministic test embedder or the real model).
- One command reproduces the table from a clean checkout. Running it twice must give the same numbers.

## B2: end to end (the corpus kit; the maintainer also runs it locally on private files)

Two arms, same assistant and same model, each question in a new conversation:
- A: the assistant with Locus connected, no instruction to use it.
- B: the same assistant with ordinary read access to the same folder.

An answer passes only if all three hold: it is correct by the key facts; the passage it was given supports it; the file it cites is among `expected_files`.
For each failed answer record one cause: (a) the assistant did not search, (b) the search missed the source, (c) the source was found but the answer is wrong.
Compare A and B with the paired difference in pass rate and a 95% interval; say which method (exact paired or bootstrap). Always report the result, including an interval that contains zero.

## B3: scale

Index time, disk, memory and query latency (p50, p95) at 1,000 and 10,000 files with the real model; tokens per answer where measurable. Publish what you measure; the only requirement is a complete table with the machine described.

## B4: no egress

Run indexing and searching with the local embedder under a check that fails on any outbound connection. Report what was checked and what was not.

## B5: reproduce

A single documented command that rebuilds every number above from a clean checkout and compares it with the committed table, within a stated tolerance.
