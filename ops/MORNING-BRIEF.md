# Morning brief (night of 2026-12-01 to 12-02)

One page: where everything stands, what the evidence is, what was dropped, what needs your decision. Details and commands are in `ops/STATUS.md` (one section per item). Everything below is on `cloud/17-quantization` (= `cloud/16-night-all` plus one commit; all branches merged into it; STATUS and NIGHT-STATE conflicts resolved by keeping both sides) and also on its own branch.

## Steps of the goal list

| # | Step | State |
|---|---|---|
| 1 | Baseline | done (earlier) |
| 2 | B1 on public datasets | **done with the real model** for the publishable sets (English): FinQA, QASPER, and both in one folder |
| 3 | Assistant kit, now **Lift** | kit and Claude Code recipe done, renamed; **the arms have not run** (yours: run `check` first) |
| 4 | B4, B3, B5 | **done with the real model** for B4 and B3; B5 re-run on the integrated branch: **41 of 41 checks within tolerance** |
| 5 | Engineering bar | **H1, H10, H2, H8, H9 done**; H3, H13, H17, H15 not started (next night) |
| 6 | Security pack | not started (due 12-09) |
| 7 | Research note | not started (optional) |

## Numbers from tonight (this sandbox: 4 vCPU Xeon 2.1 GHz, 15.7 GB, Python 3.13; `intfloat/multilingual-e5-small`, int8 ONNX)

| what | result |
|---|---|
| B1 test split, FinQA | recall@5 650/1147 = 0.567 (Wilson 0.538 to 0.595), MRR@5 0.402 |
| B1 test split, QASPER | 358/1451 = 0.247 (0.225 to 0.270), MRR@5 0.189 |
| B1 test split, both in one folder (4,374 files) | 977/2598 = 0.376 (0.358 to 0.395), MRR@5 0.274 |
| Development split (used only to look, nothing tuned) | FinQA 0.567, QASPER 0.251, combined 0.389: same as test |
| B4 with the model on disk | 0 connection attempts in 3 modes (Python guard with and without `HF_HUB_OFFLINE`, network namespace); 6 of 6 commands succeed |
| B3 real model | 1,000 files: 737 s index, 1.1 GB peak, 90 MB on disk, query median 18 ms; 10,000 files: 7,436 s (about 2 h, 8.6 passages/s), 1.3 GB, 884 MB (13 times the text), median 28 ms; known item 200/200 at both sizes |
| Indexing speed after batching small files | 200 small files 8.96 s to 3.3-3.6 s (2.5-2.7 times); large files unchanged |
| Final checks, `cloud/16-night-all` | Python 3.11 full suite with CI's install and `ruff==0.16.7`: **2,228 passed, 8 skipped, 0 failed**; lint and format clean; gates pass; B5 41/41 |
| Calibration against the model card (nDCG@10) | ArguAna 37.44 against 39.06 published (-1.62); SCIDOCS 13.99 against 13.89 (+0.09); full-precision file on ArguAna 39.17: the pipeline is exact, the int8 file costs the gap |

## What the night found that you should know

1. **B1 recall on these datasets is a lower bound, not a quality score.** In about 85-90 of 100 sampled misses (one reader, me) the question names no document ("what is the percentage change in interest income from 2014 to 2015?", "What datasets are used?"), so any system can only guess. I made **no retrieval change** because nothing could be told apart from that noise; the hypotheses and the stopping rule were written before any test number existed. Use B1 to catch regressions and to compare settings, not as a headline.
2. **Batching small files is 2.5 times faster but changes vectors slightly.** The same passage embedded alone and inside a batch differs (cosine 0.997-0.998). Recall and MRR are unchanged within tolerance (235 vs 234 of 342; MRR 0.534 vs 0.529) but only 34% of questions get the identical top-5 list (two one-by-one builds agree on 96%). This was already true for any file with several passages. **Cause found (`cloud/17-quantization`)**: the shipped int8 ONNX file; the full-precision file gives the same vector alone or batched (cosine 1.00000) and reproduces the model card on ArguAna (39.17 against 39.06). The int8 file loses about 1.3-1.7 nDCG points there. It needs your decision (below).
3. **Four real defects fixed** (each test-first, in its own section): the API/CLI read path returned a file that had become a credential (H8); a file corrupted after indexing gave a raw exception in both doors (H9, 6 of 6 failed before); `locus serve --help` named Claude.ai web and ChatGPT as clients and a help article said "open source" (H10); the watcher indexed a file that grew past the size cap during its debounce (the earlier 1-in-20 flaky test came from the same cause).
4. **The second flaky watcher test is explained and fixed** (a race of the test harness with chromadb: it polled with a new client every 50 ms while the watcher opened its own; 5 of 6 failures under load before, 0 of 8 after). Not a product defect.
5. The earlier container restarts killed two background runs (QASPER dev, combined); both were resumed from the saved index and finished. Nothing in the results depends on the lost partial runs.

## Branches (all pushed; none merged into anything but `cloud/16-night-all`)

`cloud/09-night` (batching, B3/B4 real, throughput, adapters) · `cloud/10-lift` (rename) · `cloud/05-h1` → `05-h10` → `05-h2` → `05-h8` → `05-h9` (one chain) · `cloud/11-private-eval` · `cloud/12-watcher` · `cloud/13-batch-check` · `cloud/14-b1-dev` · `cloud/15-calibration` · `cloud/17-quantization` · **`cloud/17-quantization` contains everything** (it is `cloud/16-night-all` plus the quantization check).

## Decisions for you

1. Review order for Codex: ranges 2-6 were never reviewed; tonight adds `cloud/09-night..cloud/16-night-all`. Suggest starting with H8/H9/watcher (small `src/` diffs), then the indexer batching (`src/locus/ingest/indexer.py`).
2. **Keep the batching?** My recommendation: yes (2.5 times on small files, equal recall), with the finding on record. Alternative: ship it off by default (`LOCUS_INDEX_BATCH=0` already turns it off).
3. Wire `python scripts/gates.py check --expect-hash <hash>` into CI (one line; H1 is not wired, `.github/workflows` untouched).
4. Lift: run `check` on your Mac first; a Claude Code run uses your usage window.
5. Quantization: the int8 default costs about 1.3-1.7 nDCG@10 points on ArguAna and makes vectors depend on the batch (118 MB against 470 MB, and faster); whether to keep it as the default, offer fp32 as an option, or leave it (earlier note in `embedder.py`: recall@5 within 0.33 points on 900 questions). I made no change.
6. How B1 numbers may be described publicly: I suggest "English retrieval benchmark, file-level, lower bound", never as accuracy.

## Dropped or not done tonight

H3, H13, H17, H15 and the security pack (planned for the next night); any non-English measurement (by decision); the private evaluation script on a real folder (written and tested offline only; run it yourself with `bench/private_eval.py`).

## Not verified (short list; the full list is in STATUS)

Windows and macOS; the real model on PDFs and on other hardware; Lift with a real assistant; fp32 speed on this CPU and `LOCUS_LOCAL_BACKEND=torch` against the ONNX file; the effect of the new watcher check on a file that was indexed small and later grew over the cap (its old chunks stay).
