# Night session plan

Goal of the night: move from the measuring framework to the product. Yesterday built the measurement (B1, B3, B4, B5, the assistant kit); tonight changes the product where the evidence says it is weak, and measures each change on data that was not used to choose it. About 11 hours, in **three runs of at most 4 hours**, separated by the maintainer's usage-window resets.

Read first: `AGENTS.md`, `ops/STATUS.md`, `ops/REVIEW-LOG.md`, this file, and `ops/NIGHT-STATE.md` if it exists (it says which run this is and what to do next). Work branch: `cloud/09-night`, created from `cloud/08-review-fixes` in run 1 and continued in runs 2 and 3.

## What the evidence says about the product

| Observation (where recorded) | Why it matters |
|---|---|
| The indexer makes one embedding call per file (`src/locus/ingest/indexer.py`, one `embed_with_retry` per file). On the maintainer's laptop, ParaShoot (1 to 2 chunks per file) ran at about 12 chunks per second with the real model; that figure is not in the repository. | **Hypothesis, not measured:** a folder of many small files leaves the model's batching unused, so a batch across files would speed it up without changing what is retrieved. Folders of a few large files (hundreds of chunks per file) would not gain. Block 2 measures before changing anything. |
| 14 of 360 FinanceBench PDFs stop at the 400-page cap; 3 are skipped for size (25 MB); the parser also has a 20 s time cap per file (`ops/STATUS.md`, `bench/results/b1-financebench-coverage.json`). | The index depends on the machine's speed, and a skipped file is only reported at the end. No question lost its evidence here; a user's large files could. |
| The watcher test failed once in five full runs; hypothesis: the size check happens when the file is still empty (`ops/STATUS.md`, step 1). | If true, the watcher indexes files over the size limit: a defect. |
| The privacy check B4 ran only with the test embedder; the local embedder with its model present was not checked (`ops/STATUS.md`, step 4). The real model now loads in this environment. | The strongest public claim of the product is untested exactly where it matters. |
| The scale table B3 uses the test embedder; index size on disk was 9 times the text (`ops/STATUS.md`, step 4). | Real model, real vector size, real time are unmeasured. |
| The engineering-bar items have written acceptance checks and a deadline of 2026-12-08 (`ops/ENGINEERING-BAR.md`): H8 (the API and CLI read path should refuse credential-shaped content like the MCP read path), H9 (a corrupted file should give a refusal, not a traceback), H10 (claims in `--help`). The bar states these as defects; they have not been reproduced yet, and the first step of each is to reproduce it. | Concrete defects and claims with checks that pass or fail. |

## Run 1 (about 4 h): measure the real model, make the data publishable

1. **Start (10 min).** Read the files above; compare `git ls-remote origin 'cloud/*'` with `ops/STATUS.md`; write the first checkpoint. If Codex findings were pasted in the start prompt, answer them in `ops/REVIEW-LOG.md` first (verify each, as before) and fix what is real.
2. **Indexing throughput (45 min).** Measure chunks per second with the real model at batch sizes 1, 8, 32, 64 on a many-small-files set and on a few-large-files set. Characterisation tests for the indexer first (stop and resume, a failing file, unchanged files skipped). Only if the measurement shows a gain: batch across files, at most 300 lines, accepted only if the retrieved files are unchanged within the B5 tolerance.
3. **B4 with the real model (40 min).** Download the model once, then run the existing no-egress check with `LOCUS_EMBEDDER=local` under both guards (Python guard and network namespace, with `HF_HUB_OFFLINE=1` and also without it, to see whether anything is attempted after the model is on disk). Report what was checked and what was not.
4. **B3 with the real model (60 min, the machine otherwise idle).** The 1,000 and 10,000 file table as before, with the real model; machine described; the test-embedder table stays for comparison.
5. **Datasets that can be published (75 min).** Adapters for FinQA (MIT), QASPER (CC BY 4.0, per its card) and HeQ (CC BY 4.0, if the Hugging Face hosts allow it; add a host only when the proxy names it), each with `--split dev|test` and a pinned digest. Tuning uses `dev` only; the number reported uses `test`, once.
6. **Checkpoint and handoff** (10 min).

## Run 2 (about 3.5 h): find the product's real misses, change at most what the data supports

7. **B1 with the real model on `dev`** for the three datasets (English `dev` for product tuning; Hebrew data stays private). A combined folder (all documents together, all questions against it) as one more row.
8. **Error analysis (50 min).** Read 100 misses per dataset: ambiguous label, wrong label, or a real miss. Write the findings, and **the hypotheses and the stopping rule, in `ops/STATUS.md` before looking at any `test` result**.
9. **At most two product changes**, each for one written hypothesis (for example a chunk that lacks its document's title). Each is measured on `dev` with an interval and kept only if the interval excludes zero; then `test` once. Several candidates tried on the same `dev` set count as several tests: say how many were tried. Retrieval, ranking and parsing changes stop on 2026-12-08 18:00.
10. **Watcher defect (30 min).** A characterisation test with a controlled slow write, then the fix if the hypothesis holds; if not, say what the test shows.
11. **Checkpoint and handoff.**

## Run 3 (about 3.5 h): the engineering bar and the renamed benchmark

12. **Engineering bar** in the written order, one branch per item, characterisation tests first: **H1** (gates script and baseline hash), **H10** (claims in `--help` and `SECURITY.md`; the interface freeze is lifted for exactly this step), **H2** (interface snapshot, taken after H10), then **H8** and **H9** if time remains. Each is done only when its acceptance check is shown in `ops/STATUS.md` with the command and output.
13. **Lift (mechanical rename plus one metric, 45 min).** "B2" becomes **Lift**: arms `bare` (no tools), `files` (read access), `locus`. Headline "Locus lift" = pass rate with Locus minus pass rate bare, on the same questions, paired interval; a second row for the questions the bare assistant failed; both always reported. The Claude Code recipe, the draw file (`seed` unchanged) and the tests follow the new names.
14. **Calibration against a public benchmark (45 min, drop if it does not fit).** Run the shipped model on two retrieval tasks of the MTEB package whose licence allows it and compare with the scores published for the model (on its card, if they are there); the point is to check our pipeline, not to publish.
15. **Private evaluation tool (20 min).** A script the maintainer runs locally on his own folder and questions; prints the same recall and MRR table; writes nothing into the repository.
16. **Close (20 min).** Full suite on Python 3.11 with CI's install and the pinned `ruff`; update `ops/STATUS.md` and `ops/REVIEW-LOG.md`; write `ops/NIGHT-STATE.md`; push; the handoff prompt.

Not tonight: H3, H13, H17, H15 and the security pack (due 12-08 and 12-09); they start the next night.

## Stop rules

- Work only on `cloud/*` branches; never merge, tag, publish, open a pull request or message anyone. At most 300 changed lines and 8 files per commit. Offline tests only; no paid API.
- Public-safe text only. Numbers from the maintainer's own folders or from Hebrew data stay out of the repository.
- Stop at the first blocker and write it to `ops/STATUS.md`. Each run is at most 4 hours of wall-clock. The maintainer allowed several runs tonight under his usage-window rules: continue only while the context window is under 90% (5-hour) and 95% (weekly), and resume 5 minutes after a window reset if the weekly window allows.
- The assistant cannot read those figures. So `ops/NIGHT-STATE.md` is updated after **every numbered block**: what is done, what is next, the exact command to resume, what was not verified. An interruption then loses at most the block in progress. A block that runs out of its time is dropped and noted, not stretched.

## Handoff prompt (written at the end of each run, 2 to 3 sentences)

Form: "Continue the night session (run N of 3) from `ops/NIGHT-STATE.md` on branch `cloud/09-night`; read `AGENTS.md`, `ops/STATUS.md`, `ops/REVIEW-LOG.md` and `ops/NIGHT-PLAN.md` first. Next block: <number, title and the command to resume>. Open findings: <one line each>; not verified: <one line>."
