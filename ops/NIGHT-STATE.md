# Night state (updated after every block)

Run: one continuous night run (maintainer override: until 07:30 local = 05:30 UTC), branch `cloud/09-night` from `cloud/08-review-fixes`. Close starts at 05:00 UTC at the latest.

| Block | State |
|---|---|
| 0 Doctor | done 21:04Z: remote branches match STATUS, 49 GB free, real model loads (dim 384), 4 CPUs, 15 GB RAM; no Codex findings pasted |
| 1 Throughput | **measured and implemented.** `bench/throughput.py`, `bench/results/throughput-local.json`: embedder alone 50 passages/s at call size 1, 84 at 8 and above; 200 small files 8.96 s = 4.27 embedder + 3.93 store upsert; 3 large files 97% in the embedder (long passages), no gain possible there. Change: small files (<= 4 passages) are embedded and written together for the on-device and test embedders, falling back to the per-file path on any failure (`src/locus/ingest/indexer.py`, `tests/test_indexer_batching.py`, 10 tests, 5 mutants caught). **Speed gain with the change not measured yet** (machine busy with block 3). |
| 2 B4 real model | code ready (`b4_no_egress.py --embedder local`); not run yet (needs a quiet moment after block 3) |
| 3 B3 real model | **running** in the background since 21:09Z (1,000 files done, 10,000 files indexing at about 8.5 passages/s, 6.4 passages per file, projected 64k passages: ends about 23:20Z). Result: `bench/results/b3-local.json`, marker file `B3REAL.done` in the scratch directory. Do not start other CPU-heavy work until it ends. |
| 4 Adapters | **done**: FinQA, QASPER, combined, `--split dev|test`, pinned digests, 17 conversion tests; conversion checked against the counts (2,789 pages, 1,585 papers; dev 883 / 1,005 questions, test 1,147 / 1,451). |
| 5 B1 dev real model | not started (after block 3) |
| 6 Error analysis | tool ready (`bench/miss_report.py`, dev only) |
| 7 Product changes | not started |
| T-B H1 gates | **done** on `cloud/05-h1` (from `cloud/10-lift`): `scripts/gates.py`, `gates/baseline.json`, `tests/test_gates.py`; acceptance (bad patch, deleted test) in STATUS; baseline sha256 79460ddd... |
| T-B Lift rename | **done** on `cloud/10-lift` (arms locus/files/bare, Locus lift metric) |
| 8 Watcher defect | not started. New observation: `tests/test_downloads_opt_in_keeps_working.py::test_A4_watch_keeps_indexing_new_files_and_a_file_moved_in_later` fails 3 of 4 runs alone on this machine under load, on the original indexer as well as the batched one: a second time-dependent watcher test. |

Resume: read `ops/NIGHT-PLAN.md`, the prompt in the maintainer's message of 2026-12-01 23:00, this file; take the first block above that is not done.
