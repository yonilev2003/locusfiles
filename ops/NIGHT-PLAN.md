# Night session plan

Goal of the night: move from the measuring framework to the product. Today built the measurement (B1, B3, B4, B5, the assistant kit); tonight changes the product where the evidence says it is weak, and measures each change on data that was not used to choose it.

Read first: `AGENTS.md`, `ops/STATUS.md`, `ops/REVIEW-LOG.md`, this file. Branch for the night: `cloud/09-night`, created from `cloud/08-review-fixes`. Rules are those in `AGENTS.md` plus the ones in "Stop rules" below.

## What the evidence says about the product

| Observation (where recorded) | Why it matters |
|---|---|
| The indexer makes one embedding call per file (`src/locus/ingest/indexer.py`, one `embed_with_retry` per file). On the maintainer's laptop, ParaShoot (1 to 2 chunks per file) ran at about 12 chunks per second with the real model; that figure is not in the repository. | **Hypothesis, not measured:** a folder of many small files (typical for notes) leaves the model's batching unused, so a batch across files would speed it up without changing what is retrieved. Folders of a few large files (FinanceBench-like, hundreds of chunks per file) would not gain. Block 1 measures it before changing anything. |
| 14 of 360 FinanceBench PDFs stop at the 400-page cap; 3 are skipped for size (25 MB); the parser also has a 20 s time cap per file (`ops/STATUS.md`, `bench/results/b1-financebench-coverage.json`). | The index depends on the machine's speed, and a skipped file is only reported at the end. No question lost its evidence here, but a user's large files would. |
| The watcher test failed once in five full runs; hypothesis: the size check happens when the file is still empty (`ops/STATUS.md`, step 1). | If true, the watcher indexes files over the size limit. A defect, not a measurement problem. |
| Rankings from one saved index differ slightly between processes with the test embedder (`ops/STATUS.md`, step 2). | With the real model the spread was small on one dataset; not known in general. |

## Order of work (time-boxed; a block is dropped, not stretched, when its time is up)

0. **Start (10 min).** Read the files above, `ops/NIGHT-STATE.md` if it exists, check `git ls-remote origin 'cloud/*'` against `ops/STATUS.md`. Write the first checkpoint.
1. **Indexing throughput (45 min).** Real model is available in this environment. Measure chunks per second on a small public set at batch sizes 1, 8, 32, 64. Write characterisation tests for the indexer's behaviour first (stop and resume, a failing file, unchanged files skipped). If the measurement shows a gain for many-small-files folders, batch across files, at most 300 lines. Accept only if the retrieved files are unchanged (same B1 table within the stated tolerance) and the speed gain is shown with the command that measured it.
2. **Datasets that can be published (60 min).** Adapters for FinQA (MIT), QASPER (CC BY 4.0, per the dataset card) and HeQ (CC BY 4.0, if the Hugging Face hosts allow the download; add a host only if the proxy names it). Each gets a `--split dev|test` switch: tuning uses `dev` only, the number reported uses `test` once. A combined folder (all documents together, all questions against it) as one more B1 row. Pin each with a digest like the others.
3. **Error analysis, then at most one product change (50 min).** On the `dev` split, read 100 misses per dataset and sort them: label is ambiguous, expected file is wrong for the question, or a real miss. Write the findings in `ops/STATUS.md`. If a pattern is a real miss that a change can fix (for example, a chunk that lacks the document's title), make that one change, measure on `dev` with an interval, keep it only if the interval excludes zero, then measure `test` once. Retrieval, ranking and parsing changes stop on 2026-12-08 18:00.
4. **Watcher defect (25 min).** A characterisation test with a controlled slow write, then the fix if the hypothesis holds; if not, say what the test shows.
5. **Rename of the assistant benchmark (20 min, mechanical).** From "B2" to the name the maintainer picks; see "Open decisions".
6. **Private evaluation tool (20 min, if time remains).** A script the maintainer runs locally on their own folder and questions; prints the same recall and MRR table; writes nothing into the repository.
7. **Close (15 min).** Full suite on Python 3.11 with CI's install and pinned `ruff`; update `ops/STATUS.md` and `ops/REVIEW-LOG.md`; write `ops/NIGHT-STATE.md`; push; write the handoff prompt (below).

Not tonight: the engineering-bar items H1 to H17 and the security pack (due 12-08 and 12-09) start the next night unless blocks 1 to 4 finish early; then H1 first.

## Open decisions (maintainer)

- **Name** for the benchmark that compares an assistant with no tools against the same assistant with Locus. Options: **Lift** (recommended: arms `bare`, `files`, `locus`; headline "Locus lift" = pass rate with Locus minus pass rate bare, on the same questions, with the paired interval; the A-versus-files comparison stays as the second row), "Bare-vs-Locus", "With-Without".
- Whether the headline counts the questions the bare assistant already answers. Recommended: report both rows (all questions; and only those the bare assistant failed), never only the flattering one.

## Stop rules for the night

- Work only on `cloud/*` branches; never merge, tag, publish, open a pull request or message anyone. At most 300 changed lines and 8 files per commit. Offline tests only; no paid API.
- Public-safe text only. Numbers from the maintainer's own folders or from Hebrew data stay out of the repository; product tuning uses English `dev` data.
- Stop at the first blocker and write it to `ops/STATUS.md`. 4 hours of wall-clock for the run, 1 run per day unless the maintainer allows more (he has, tonight, under his usage-window rules: continue only while the context window is under 90% (5-hour) and 95% (weekly), resume 5 minutes after a reset if the weekly window allows).
- The assistant cannot read those usage figures. Therefore: update `ops/NIGHT-STATE.md` after every block (what is done, what is next, the exact command to resume, what was not verified), so that an interruption loses at most the block in progress.

## Handoff prompt (written at the end of the night, 2 to 3 sentences)

Form: "Continue the night session from `ops/NIGHT-STATE.md` on branch `cloud/09-night` (read `AGENTS.md`, `ops/STATUS.md`, `ops/REVIEW-LOG.md` first). Next block: <block and the command to resume>. Open findings: <one line each>; not verified: <one line>."
