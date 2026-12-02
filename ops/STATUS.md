# Status

Updated: 2026-12-02, night run (see `ops/MORNING-BRIEF.md` for the one-page summary). Base: `main` at `79c69e6` (tag `v0.2.0rc3`). The night's work is integrated on `cloud/16-night-all`; the individual branches are listed in the brief.

## Steps

| # | Step | State | Result |
|---|------|-------|--------|
| 1 | Baseline from a clean Linux checkout (`scripts/baseline.sh`) | done, one open finding | 2104 passed, 0 failed, 7 skipped in 3 of 4 clean runs; 1 run had 1 flaky failure (below). Coverage 84.24% lines, 77.41% branches. Default model cannot be downloaded here. |
| 2 | B1 retrieval benchmark on public datasets (primary measure) | done with the real model for the publishable sets | Real model, English: FinQA test recall@5 650/1147 (0.567; 0.538 to 0.595), QASPER test 358/1451 (0.247; 0.225 to 0.270), combined folder test 977/2598 (0.376; 0.358 to 0.395); dev agrees. Most misses are questions that name no document, so these are lower bounds (see the error analysis). FinanceBench: internal measurement only, not published. |
| 3 | B2 kit on the same datasets (30 questions per dataset, arm C) | kit done and tested on canned data; **no assistant arm has run** (the maintainer runs them) | 30 + 30 questions drawn with seed 20261201; runner, blind-judge preparation and scorer; 34 offline tests for the whole `bench/` code (26 of them for the kit and statistics). Renamed Lift on the night of 12-01 (arms locus, files, bare; Locus lift = pass(locus) minus pass(bare)). |
| 4 | B4 no-egress test, B3 scale table, B5 one-command reproduce | done with both the test embedder and the real model | B4 with the real model present: 0 attempts in three modes, 6 of 6 commands succeed. B3 real model: 1,000 files 737 s, 10,000 files 7,436 s, index 13 times the text, known item 200/200 both. B5 (test embedder): see the brief for the latest re-run. |
| 5 | Engineering bar H1, H2, H3, H8, H9, H10, H13, H15, H17 | H1, H10, H2, H8, H9 done (night of 12-01); H3, H13, H17, H15 not started | Each with its acceptance check in its own section below. |
| 6 | Security pack | not started | |

## Environment checks (step 1, run 2026-12-01)

- Python version: 3.13.18 (project requires >= 3.11; CI uses 3.11, so this is a different interpreter from CI). Linux 6.18, x86_64, 4 CPUs, 15 GB RAM.
- Network for `pip install -e ".[dev,local]"`: works. 10 s into a fresh venv, no errors. `pypi.org` and `files.pythonhosted.org` are reachable. Installed: ruff 0.17.6 (CI pins 0.16.7), fastembed 0.9.1, onnxruntime 1.32.0, chromadb 1.5.9, mcp 2.2.0.
- Default embedding model download (`intfloat/multilingual-e5-small`, loaded through `locus.ingest.embedder.LocalEmbedder`): **fails**. fastembed reports "403 Forbidden (agent proxy: no rule or network setting allows this host)" for `huggingface.co`, then "Could not load model ... from any source"; Locus raises `LocalModelUnavailable`.
- Hosts that failed (HTTPS CONNECT refused by the sandbox egress proxy, HTTP 403): `huggingface.co`, `cdn-lfs.huggingface.co`, `cdn-lfs-us-1.hf.co`, `cas-bridge.xethub.hf.co`, `hf-mirror.com`, `zenodo.org`, `dumps.wikimedia.org`, `en.wikisource.org`, `he.wikisource.org`, `www.gutenberg.org`, `archive.org`. Reachable (an HTTP answer came back; content not checked): `pypi.org`, `files.pythonhosted.org`, `github.com`, `raw.githubusercontent.com`, `objects.githubusercontent.com`, `codeload.github.com`, `storage.googleapis.com`.
- Consequence: no real-model result can be produced in this environment. Anything that needs the model uses the deterministic test embedder and is labelled so. Datasets hosted only on the blocked hosts cannot be downloaded here.

## Step 1 result

Command: `scripts/baseline.sh` (creates `.venv`, installs `.[dev,local]`, probes hosts, tries the model, runs `pytest -q -rs` with `HF_HUB_OFFLINE=1`, optional coverage, `ruff check`, `ruff format --check`, prints one summary block). Each run below was a fresh `git clone --depth 1` of `cloud/01-baseline` from GitHub, commit `66d5cbd`, run one after the other.

| Run | passed | failed | skipped | coverage lines / branches | ruff check / format | wall-clock |
|---|---|---|---|---|---|---|
| 1 (no coverage) | 2103 | **1** | 7 | not measured | PASS / PASS | 264 s |
| 2 (no coverage) | 2104 | 0 | 7 | not measured | PASS / PASS | 273 s |
| 3 (coverage) | 2104 | 0 | 7 | 9761/11587 = 84.24% / 2886/3728 = 77.41% | PASS / PASS | 266 s |
| 4 (coverage) | 2104 | 0 | 7 | 9761/11587 = 84.24% / 2886/3728 = 77.41% | PASS / PASS | 261 s |

Do the numbers match? Coverage matches exactly across runs 3 and 4. Test counts match in runs 2, 3 and 4. **Run 1 does not match:** `tests/test_watcher.py::test_watch_respects_max_file_mb` failed ("an oversized file was indexed by the watcher", `assert 1 == 0`). Run 1 and run 2 are the pair the task asked for, so the honest answer to "do two runs match" is: no, once in four.

The 7 skips depend on the environment, not on the model: macOS only (3), running as root (3), a case-sensitive file system (1).

Open finding, not fixed (a baseline step changes no source): that test starts a watcher thread, writes a file, sleeps a fixed 1.5 s and asserts nothing was indexed. It failed in 1 of 5 full-suite runs on this machine (the four above plus one manual run that passed) and in 0 of 40 runs of the test alone on an idle machine. Failures were observed only during full-suite runs; whether load contributes is unverified. The cause is undiagnosed. One unverified hypothesis: the size check runs on the creation event, when the file may still be empty, and is not repeated when the content is read. If true this is a product defect (the watcher indexes a file over `LOCUS_MAX_FILE_MB`), not only a test problem. It needs a characterisation test with a controlled write before anyone fixes it.

Found and fixed while building the script: a first version put the venv at `.baseline/venv` inside the repository. `tests/test_licence.py::test_no_current_text_still_describes_the_earlier_licence` walks the whole tree and skips only a directory named `.venv`, so it read a dependency's licence table and failed in two clean runs. The script now uses `.venv`.

Differences from CI that matter when comparing numbers: CI installs `.[dev,relay]` on Python 3.11 with `ruff==0.16.7`; this baseline installs `.[dev,local]` on Python 3.13 with ruff 0.17.6.

## Step 2 result: B1 on public datasets

**What exists** (branch `cloud/02-b1`): `bench/fetch.py` (downloads and verifies against `bench/public/pinned.json`), `bench/corpora.py` (one document per file), `bench/b1.py` (the benchmark), `bench/stats.py`, `bench/public/SOURCES.md` (source, licence and retrieval date per dataset), 8 offline tests (`tests/test_bench_b1.py`, `tests/test_bench_corpora.py`), `bench/results/b1-hash.json`. Questions and labels are the datasets' own; nothing was written, corrected or tuned.

**Datasets** (details and what could not be verified: `bench/public/SOURCES.md`):

| Dataset | Used | Licence | In the repository |
|---|---|---|---|
| FinanceBench open sample (en) | 150 questions, 360 PDFs (700.9 MB), one expected PDF per question | none in the repo; a CC BY-NC 4.0 tag on the Hugging Face page is the maintainer's note, not verified here | nothing; fetched by script |
| ParaShoot (non-en) | 1,025 test questions; corpus = 493 Wikipedia articles from all three splits (train and dev articles are distractors) | unclear (no licence file, none in the README) | nothing; fetched by script |
| HeQ | not used: the data is not in its GitHub repository (CC BY 4.0 licence file there); presumably Hugging Face only, which is blocked here | | |
| BEIR FiQA / SciFact | not used: hosts blocked (UKP server, Hugging Face), SciFact S3 returns 403 | | |

**Results. Embedder: hash-256, the deterministic TEST embedder (hashed bag of words). This checks the harness. It is NOT a measurement of the product's model, because `huggingface.co` is blocked here.** File-level, first 5 distinct files, through `embedder.embed_query` then `store.query`, from freshly started processes, headline = median of 5 loads:

| dataset | lang | questions | files indexed / in corpus | recall@1 | recall@5 (Wilson 95%) | recall@5 over the 5 loads | MRR@5 |
|---|---|---|---|---|---|---|---|
| financebench, run A | en | 150 | 355 / 360 | 2/150 = 0.013 | 6/150 = 0.040 (0.018 to 0.085) | 6 to 6 | 0.022 |
| financebench, run B | en | 150 | 355 / 360 | 3/150 = 0.020 | 5/150 = 0.033 (0.014 to 0.076) | 5 to 5 | 0.024 |
| parashoot, run A | non-en | 1025 | 493 / 493 | 162/1025 = 0.158 | 317/1025 = 0.309 (0.282 to 0.338) | 306 to 321 | 0.212 |
| parashoot, run B | non-en | 1025 | 493 / 493 | 161/1025 = 0.157 | 318/1025 = 0.310 (0.283 to 0.339) | 314 to 323 | 0.212 |

Runs A and B were two runs of the same command in one checkout, each with `--fresh` (the index deleted and rebuilt); they were not separate clones. `bench/results/b1-hash.json` holds run A (the first, not the better-looking one). Wall-clock: 474 s and 496 s for both datasets, 5 loads each, 4 CPUs. Run B's results, both runs' index and chunk counts (85,182 FinanceBench chunks) and the eight extra loads are in `bench/results/history/`. The low FinanceBench figure is what a 256-bucket bag of words gives over 85,182 chunks of near-identical filing text; read it as "the harness runs", nothing more.

**Reproducibility finding (not diagnosed).** Running the benchmark twice does **not** give the same numbers, even offline with a deterministic embedder.
- The index builds are identical in structure (files, chunks, errors, truncations).
- Querying one saved index from separate fresh processes changes rankings: ParaShoot recall@5 was 306 to 323 of 1,025 across the 10 loads of the two builds, and 306 to 324 in eight earlier loads of a third build (1.7 to 1.8 points: about two-thirds of the +/-2.8 points half-width of one load's Wilson interval, so comparable in size, not as wide). FinanceBench was constant within a build (6 each time, then 5 each time) and differed by one question between the two builds.
- Two earlier runs that queried in the same process that built the index, on two fresh builds, differed by 1 question in 1,025 (the first build's ranks are in `bench/results/history/b1-hash-parashoot-extra-loads.json`; the second build's logs were not kept, so that comparison cannot be checked from this repository). Repeating queries inside one process was not tested.
- Cause unknown. Consistent with approximate nearest-neighbour search whose result depends on how the index is loaded or built, and with near-tied scores from the weak embedder; neither is tested. Whether the real model shows the same spread is unknown.
- Consequence: B5 must compare within a stated tolerance, and every published recall@5 needs its range over loads. The runner reports both.

**Coverage ceiling on FinanceBench** (`bench/audit_pdf_coverage.py`, result in `bench/results/b1-financebench-coverage.json`, run on the test-embedder index; it reads Chroma metadata directly): with default settings 355 of 360 PDFs are indexed. The 5 not indexed (3 Intel 10-Ks of 28 to 36 MB over the 25 MB default cap, and 2 Intel 8-Ks; the run also reports 2 index errors, and which files they are was not recorded) are the expected file of 0 of the 150 questions. 14 PDFs are truncated at the page cap; 0 of 150 questions have their evidence on a page beyond the last indexed page. So the product's defaults cost no question here. The largest single file holds 774 chunks, so no query in these runs could have been affected by the old 4,096-chunk cutoff in `first_files` (fixed on `cloud/08-review-fixes`). The PDF parser also has a 20 s time cap per file, so truncation can differ on a slower machine.

**Maintainer: the real-model run** (needs `huggingface.co`; measured nothing yet):

```bash
pip install -e ".[dev,local]"
python bench/fetch.py
python bench/b1.py --embedder local --fresh
```

The hash run indexes the 85,182 FinanceBench chunks in about 6 minutes; the real model will be slower (not measured).

## Step 3 result: B2 kit on FinanceBench and ParaShoot

**What exists** (branch `cloud/03-b2-public`): `bench/b2_kit.py` (draw, prompts, runner), `bench/b2_score.py` (blind judge items, scorer), `bench/b2-drawn.json` (seed and ids only, no question text), `bench/stats.py`, and offline tests (`tests/test_bench_lift_kit.py` 12, `tests/test_bench_lift_score.py` 11, `tests/test_bench_stats.py` 3; with the 8 from step 2, 34 in all). No assistant was run: the arms are for the maintainer's machine.

**Draw.** 30 questions per dataset, the 30 ids with the smallest `sha256("20261201:<id>")` over all 150 FinanceBench and all 1,025 ParaShoot test questions. No filtering, so no cherry-picking; the seed is the date the kit was written and is recorded in the file. Only ids are committed (FinanceBench is non-commercial, ParaShoot's licence is unclear); question text is re-derived from the pinned data by `fetch.py` and `corpora.py`.

**Arms** (same assistant and model, a new process per question):
- A: Locus connected; the prompt is the question plus an answer format ("Answer from the user's own files", a final `SOURCES:` line). It does not mention Locus.
- B: ordinary read access to the same folder; the prompt is identical to A's.
- C (mandatory): no tools; the prompt says so. A question C passes is reported as general knowledge and is left out of the A-versus-B comparison.

**Scoring.** A pass needs: the blind judge says correct and supported by the returned passage, and a cited path has the file name of an expected file. The judge's output format is the one in `ops/CODEX-BRIEF.md` (`{"id", "pass", "reason"}`, plus an optional `cause` a/b/c). Reported per dataset and pooled: pass rates with Wilson 95% intervals, failure causes as the judge gave them (unlabelled failures show as "unclassified"), and the paired difference A minus B with a percentile-bootstrap 95% interval (10,000 resamples, seed recorded) and the exact McNemar p-value. An interval that contains zero is reported like any other. Missing runs or judgments stop the scorer unless `--allow-incomplete`, which counts them as failures and prints a warning.

**Maintainer: how to run it** (the `--cmd` templates are yours to write; `{prompt}` becomes one argument with no shell, `{root}` is the dataset folder):

```bash
python bench/fetch.py && python bench/b2_kit.py draw   # draw is already committed; re-running must change nothing
python bench/b2_kit.py run --arm A --cmd '<assistant with Locus connected> {prompt}'
python bench/b2_kit.py run --arm B --cmd '<assistant with read access to {root}> {prompt}'
python bench/b2_kit.py run --arm C --cmd '<assistant with no tools> {prompt}'
python bench/b2_score.py judge-items        # give the judge only bench/data/b2/judge-items.jsonl
python bench/b2_score.py score --judgments judged.jsonl
```

Before Locus can be arm A the folder must be indexed with the real model: `python bench/b1.py --embedder local` builds `bench/data/index/<dataset>-local`; point the assistant's Locus at that data directory with collection `bench_b1`.

**Wiring check.** The whole chain (draw, run all three arms on the 60 drawn questions with a stub assistant, resume, judge items, scoring) ran once on the real drawn questions. The judgments in that check were fabricated (alternating pass and fail) to exercise the code, the output file was deleted, and none of its numbers mean anything. Mutating the scorer (ignoring the cited file, keeping general-knowledge questions in the comparison, a one-sided p-value) or telling arm A to use Locus each made the tests fail.

**Things to know before trusting a result:**
- FinanceBench's `key_facts` is the dataset's full gold answer (often several lines), not one or two short strings. ParaShoot's is the first annotated answer span.
- "Supported by the returned passage" can only be judged if the assistant's transcript contains the tool results. The runner stores whatever the command prints to stdout; use the assistant's mode that prints tool output. If it prints only the final answer, the judge cannot check support and results will be wrong in an unknown direction.
- Arm C is only as good as the command: check that the transcripts show no tool calls.
- Both datasets are probably in the assistants' training data; that is why C exists, and a high C pass rate is expected.

**Interpretation of the size limit.** For the benchmark steps (2 to 4) I applied "at most 300 changed lines and 8 files" per commit, not per branch: the B1 and B2 code and tests cannot fit in 300 lines in total. Every commit on `cloud/02-b1` and `cloud/03-b2-public` is within it (check with `git show --shortstat`). For the engineering-bar items, where the rule names one branch per item, it will apply per branch.

## Step 4 result: B4 no egress, B3 scale, B5 reproduce

All with the deterministic TEST embedder (hash-256), because the real model cannot be downloaded here. Branch `cloud/04-bench`, built on step 3.

### B4: no outbound connection (`python bench/b4_no_egress.py`, result in `bench/results/b4-no-egress.json`)

Checked: the engine's own command line (`index`, `query`, `query --json`, `sources`, `read`, `stats`) on a generated 12-file English and non-Latin-script folder, under two guards.
- Python guard (`bench/egress_guard/`): records and refuses every non-local connection or name lookup made by Python code in the commands, a connection to the configured proxy counting as non-local even though it is on loopback. **0 attempts; all 6 commands succeed.**
- Network namespace (`unshare -n`, Linux): the same commands with no network at all. **All 6 succeed; 0 attempts.** This also covers native code, but only as "it still works without a network"; a silent native attempt would not be seen.
- The check can fail: 4 canaries (a connection to a documentation address, a name lookup, the configured proxy, and a loopback connection that must not be flagged) all behave as expected, and mutating the guard (log without refusing, treat the proxy as local, skip recording lookups) makes its tests fail.
- The real local embedder when its model is missing: with `HF_HUB_OFFLINE` unset it tries the network (here only the configured proxy is visible, at `127.0.0.1:<port>`, so the destination host is not shown; step 1 showed it is `huggingface.co`); with `HF_HUB_OFFLINE=1` it tries nothing and exits 2.

**Not checked:** the local embedder with its model present (the model host is blocked), so ONNX Runtime and fastembed runtime behaviour is untested here; PDF and DOCX parsing (the folder is md and txt); `locus serve` (MCP over stdio), `watch`, `sync-notion`, the hosted and managed embedders (which send text by design); any egress from native code in the Python-guard mode; macOS and Windows (the namespace check is Linux only; the Python guard is portable but was not run there); a larger folder.

### B4 with the on-device model present (night run, 2026-12-01; `bench/results/b4-no-egress-local.json`)

`python bench/b4_no_egress.py --embedder local` with `intfloat/multilingual-e5-small` already on disk (`FASTEMBED_CACHE_PATH` set; the model had been downloaded earlier, from a different step). Same 6 commands (`index`, `query`, `query --json`, `sources`, `read`, `stats`) on the same generated 12-file folder, under three guards:

| mode | result |
|---|---|
| Python guard, `HF_HUB_OFFLINE` not set | **PASS**: 0 connection attempts or name lookups, 6 of 6 commands exit 0 |
| Python guard with `HF_HUB_OFFLINE=1` | **PASS**: 0 attempts, 6 of 6 |
| network namespace (`unshare -n`, no network at all) | **PASS**: 6 of 6 commands succeed, 0 attempts recorded |

The 4 canaries behave as expected again (documentation address, name lookup and configured proxy are recorded; loopback is not). So, with the model on disk, indexing 12 files and searching them made no outbound connection in the Python code, **including when `HF_HUB_OFFLINE` is not set** (the model loader does not look for updates once the files are present, in this version), and the commands also work with no network at all. This closes the gap named in step 4 ("the local embedder with its model present") for the CLI path.

**Not checked:** egress from native code in the Python-guard modes (the namespace mode shows the commands work without a network, not that nothing was attempted); `locus serve` (MCP over stdio), `watch`, `sync-notion`, the hosted and managed embedders (they send text by design); PDF and DOCX parsing (the folder is Markdown and text); the first model download (it does contact the model host, by design); a different fastembed or onnxruntime version (here 0.9.1 and 1.32.0); macOS and Windows; a larger folder. One run, so no repeat was compared (the result is pass/fail with zero counts, not a rate).

### B3: scale (`python bench/b3_scale.py`, result in `bench/results/b3-hash.json` = run A)

Generated corpus (invented words, a third in a non-Latin script, 600 to 1,200 words per document, seed 20261201), so it measures volume, not quality. Machine: Intel Xeon 2.30 GHz, 4 vCPUs, 16 GB RAM, Linux 6.18 virtual machine, Python 3.13.18, locusfiles 0.2.0rc3, chromadb 1.5.9, onnxruntime 1.32.0, fastembed 0.9.1.

| files | corpus | chunks | index time (4 runs) | files/s | peak memory of `locus index` (4 runs) | data directory | query p50 / p95 (run A) | first query | known-item found in top 5 (4 runs) |
|---|---|---|---|---|---|---|---|---|---|
| 1,000 | 6.6 MB | 3,247 | 59.7, 61.9, 57.2, 58.4 s | 16.8 | 146, 152, 169, 161 MB | 59.8 MB | 9.2 / 12.6 ms | 52.8 ms | 90, 86, 87, 87 of 200 |
| 10,000 | 65.7 MB | 32,386 | 668.1, 635.6, 631.7, 636.3 s | 15.0 | 201, 213, 224, 223 MB | 574.7 MB | 11.2 / 15.5 ms | 111 ms | 61, 62, 56, 58 of 200 |

Runs: A and B were the first two (same checkout); the third and fourth are inside the two clean-clone B5 runs. Chunk counts and corpus sizes were identical in all four, index size varied by 0.3 MB; index time varies by up to 8% (57.2 to 61.9 s at 1,000 files) and peak memory by up to 16% (146 to 169 MB). The index on disk is about 9 times the size of the text (8.7 at 10,000 files), with 256-dimension test vectors; a real model's vectors are larger (not measured). The query timing is embed-query plus store-query in one process (200 queries after 5 warm-up); with the real model the query embedding will add to it (not measured). The same query's JSON answer was 1,553 characters in run A and 1,550 in B at 1,000 files, and 3,243 versus 1,556 at 10,000: the top-5 differ between builds, the same effect as in B1. Tokens per answer: not measured (no assistant in the loop). The known-item rate falls from about 44% to about 30% as the folder grows tenfold, which is a property of the hashed-bag-of-words test embedder, not of the product.

### B3 with the real model (night run, 2026-12-01; `bench/results/b3-local.json`)

`python bench/b3_scale.py --embedder local` on the generated corpus, one run, model `intfloat/multilingual-e5-small` (dimension 384), this sandbox: 4 vCPU Intel Xeon @ 2.10 GHz, 15.7 GB RAM, Python 3.13, fastembed 0.9.1, onnxruntime 1.32.0, chromadb 1.5.9 (full machine block in the JSON). The machine ran one other light job (tests, edits) at times.

| | 1,000 files | 10,000 files | same corpus, test embedder (run A) |
|---|---|---|---|
| passages indexed | 6,432 | 64,145 | 3,247 / 32,386 (the test embedder counts words, not model tokens) |
| index time | 736.6 s (8.7 passages/s, 1.4 files/s) | 7,435.5 s (8.6 passages/s, 1.3 files/s) | 59.7 s / 668.1 s |
| peak memory of the index run | 1,124 MB | 1,275 MB | 146 MB / 201 MB |
| data directory | 90.1 MB (13.7 times the 6.6 MB of text) | 883.5 MB (13.4 times the 65.7 MB) | 59.8 / 574.7 MB |
| query, median / 95th percentile (200 queries after warm-up) | 17.7 / 25.6 ms | 27.8 / 36.9 ms | 9.2 / 11.2 ms (median) |
| first query in a process | 135 ms | 642 ms | not recorded |
| one `locus query` command, start to answer | 2.6 s | 3.0 s | not recorded |
| known item found in the top 5 (200 queries; Wilson 95%) | 200 of 200 (0.981 to 1.000) | 200 of 200 (0.981 to 1.000) | 90 of 200 (0.383 to 0.519) / 61 of 200 (0.245 to 0.372) |

Reading: with the real model the 10,000-file corpus takes about two hours on 4 vCPUs, linear in the number of passages (8.7 and 8.6 passages per second), and the index on disk is about 13 times the size of the text (the 384-dimension vectors are stored as 4-byte floats plus the HNSW graph and the text). Query time grows from 18 to 28 ms median, so search is not the cost; building is. The known-item rate does not fall from 1,000 to 10,000 files with the real model (it did with the test embedder, which was a property of that embedder). The known-item task is easy by construction (each query is a distinctive phrase from one generated file), so 200 of 200 says "the pipeline finds a planted item at this scale", not that real questions are answered at this rate; B1 is the retrieval measure.

**Caveats, stated plainly:** one run per size, so no spread is known (the test-embedder runs varied by up to 8% in time and 16% in memory between repeats, the same may hold here). Both indexes were built by the one-file-at-a-time indexer: the 1,000- and 10,000-file index processes started at about 21:10Z and 21:21Z, before the batching change was committed (22:07Z); this follows from the timeline, and the result file does not record the indexer version. The batched indexer's speed on the same corpus was **not** measured here (see its own section when present). The generated corpus is plain Markdown, not PDF-heavy. Other hardware (a laptop with a faster CPU or an Apple chip) will differ, probably by a factor, in time and not in size.

### B5: one command from a clean checkout (`python bench/reproduce.py`)

Clean clone of `cloud/04-bench` at `ecca07b` from GitHub, new virtual environment (`pip install -e ".[dev,local]"`), datasets downloaded by the script, then the command run twice in a row, indexes rebuilt each time:

| run | wall-clock | checks within tolerance | exit code |
|---|---|---|---|
| 1 | 1,279 s | 41 of 41 | 0 |
| 2 | 1,264 s | 41 of 41 | 0 |

The two runs did not give identical numbers (they never could, see B1): ParaShoot recall@5 0.3102 and 0.3034 against 0.3093 committed, MRR@5 0.2114 and 0.2057 against 0.2116, the 10,000-file known-item rate 0.280 and 0.290 against 0.305; every count, size and verdict (files indexed, errors, truncations, the 5 un-indexed PDFs, B4 results, the redrawn B2 ids) was identical. The 55 offline tests of `tests/test_bench_*.py` passed inside each run.

The tolerances are constants at the top of `bench/reproduce.py` (B1 recall 2 points, MRR 0.01; B3 known-item 5 points, disk 10%; counts exact; timings shown, not compared). They were set from the spread I measured, so they detect drift from these runs, not a statistical bound, and `ops/STATUS.md` does not claim more. The comparison logic is tested on canned data at and beyond each edge; whether the full run would flag a real regression in the product was not tested.

**CI-compatibility check (end of the run).** My first versions of the benchmark tests would have failed the project's CI: `machine()` assumed `/proc` and optional packages, and three tests used Unix-only calls (`os.wait4`, `AF_UNIX`, POSIX command splitting). Fixed (the helpers degrade gracefully, the Unix-only tests are skipped on Windows). Then, on Python 3.11.18 with CI's install (`pip install -e ".[dev,relay]"` and `ruff==0.16.7`): `ruff check src tests` and `ruff format --check src tests` pass and the whole suite gives **2,158 passed, 8 skipped, 0 failed** in 200 s (the 55 benchmark tests included; the extra skip is the fastembed test, since that environment lacks the `local` extra). The Windows and macOS CI jobs were not run; I only made the code skip what those platforms lack.

**Not verified (step 4):** everything with the real model (including `--embedder local` in `reproduce.py`, which never ran); macOS and Windows (CI jobs for them did not run); B3 on other hardware and on PDF-heavy folders; B5 on a machine other than this sandbox.

## After step 4: decisions, network, and proposals (2026-12-01, evening)

- **Real model, maintainer's machine.** B1 with `--embedder local` ran there for ParaShoot; the numbers stay with the maintainer by decision and are not recorded in this repository. FinanceBench with the real model is running overnight there.
- **Real model, this environment.** The environment now allows `huggingface.co`, its download host `us.aws.cdn.hf.co`, `spdx.org` and `creativecommons.org` (set by the maintainer's approval). Checked: `LocalEmbedder("intfloat/multilingual-e5-small")` loads here (dimension 384, 5.5 s). Not checked: downloading the HeQ dataset, which may need another host.
- **FinanceBench licence, verified.** Hub card `cc-by-nc-4.0`, SPDX `CC-BY-NC-4.0`, legal code read (details in `bench/public/SOURCES.md`). Decision: internal measurement only; no score is published or used in marketing, named or not.
- **Published headline numbers** come from datasets under MIT or CC BY (planned: FinQA, TAT-QA, QASPER, HeQ). Languages to publish: English; other languages only as an indicative, biased estimate.
- **B2 with Claude Code** (`cloud/05-b2-claude-code`): the kit now reads the CLI's `stream-json` output, logs each answer's tool calls, runs the assistant inside the dataset's folder with its own environment, writes the MCP configuration for arm A, has a one-question `check` command, and flags any run that breaks its arm (C called a tool, A a non-Locus tool, B an MCP tool). 64 offline tests, and the recipe's commands ran end to end against a stub. **Not verified:** the real CLI's output shape (the parser is tolerant, `check` confirms it), that `CLAUDE_CONFIG_DIR` isolates the profile as intended, and the flag names on the maintainer's version (read from `claude --help` of 2.1.333). `--bare` is deliberately not used: it reads only `ANTHROPIC_API_KEY`.
- **Proposals, not merged:** `cloud/06-notice-alias` (the copyright notice text; licence tests and the packaging check pass, wheel and sdist rebuilt) and `cloud/07-readme-second-language` (language labels in the README; full suite passes on Python 3.11 with CI's install).
- **Next session (night):** HeQ, FinQA, QASPER adapters and a combined-folder B1, then steps 5 to 7. The assistant keeps a checkpoint file so a stop costs little.

## Indexing batch change: speed and what it does to retrieval (night run, branch `cloud/13-batch-check`, from `cloud/09-night`)

**Speed** (`bench/throughput.py --embedder local`, three runs after the change; before-change result kept in `bench/results/throughput-local-one-file-at-a-time.json`; same machine as B3): 200 small files (1 passage each) took **8.96 s before, 3.26 / 3.33 / 3.62 s after** (2.5 to 2.7 times faster; embedder calls 200 to 7, store writes 200 to 7; passages per second 22 to 55-61). Three large files (860 passages): 41.8 s before, 39.7 / 41.2 / 40.0 s after: no change, as predicted (they were never limited by call overhead). So the gain exists exactly where the hypothesis said: folders of many small files.

**Retrieval** (`bench/batch_equivalence.py --embedder local --dataset finqa --files 1000`, result `bench/results/batch-equivalence-local.json`; a seeded sample of 1,000 FinQA pages, the 342 development questions whose expected page is in it, indexed three times: batched, one file at a time, one file at a time again as a control; a first run with 300 pages and 104 questions agreed):

| | recall@5 (Wilson 95%) | MRR@5 |
|---|---|---|
| batched | 235 of 342 (0.636 to 0.734) | 0.5343 |
| one file at a time | 234 of 342 (0.633 to 0.731) | 0.5285 |
| one file at a time, built again | 234 of 342 | 0.5278 |

Paired: 5 questions hit only with batching, 4 only without, 302 of 342 had the same rank. **Within the B5 tolerance (2 points recall, 0.01 MRR): yes** (difference +0.3 points and +0.006).

**But the retrieved lists are not identical, and this is a finding:** only 116 of 342 questions (34%) got the same top-5 list from the batched and the one-by-one index, 89 the same five files in a different order, 137 a different set of files (against 329 identical, 2 reordered, 11 different between the two one-file-at-a-time builds, which are bit-identical in their vectors). The cause is not the batching logic: the stored vectors of the same passages differ between the two indexes (largest component difference 0.021 over 4,571 compared passages). Direct check on 48 pages: the same text embedded alone and inside a batch of 32 has cosine similarity 0.9968 to 0.9976 (batch of 8: 0.9973 to 0.998), and embedding the same text alone twice gives identical vectors. So **in this model stack (fastembed 0.9.1, onnxruntime 1.32.0, multilingual-e5-small) a passage's vector depends slightly on the other passages in its call** (padding to the batch's longest). This was already true before the change for every file with more than one passage (they are embedded together in batches of 32), so the one-at-a-time index is not a "pure" reference either. What the batching changes is which passages share a call.

Decision: the change stays (2.5 to 2.7 times faster on many small files, retrieval quality equal within the tolerance on this dataset), and the difference above is disclosed here. **Not verified:** other datasets (PDFs, long documents, the maintainer's own folders, other languages); other fastembed or onnxruntime versions or CPUs (the padding effect may differ); one sample of 1,000 pages, one seed; whether the padding effect costs retrieval quality in general (it would be a separate question: embedding each passage alone is the other possible reference, and nobody has shown it better). A 0.3-point recall difference on 342 questions is not distinguishable from zero.

## B1 on the development split with the real model, error analysis, and what it allows (night run; branch `cloud/14-b1-dev`; written BEFORE any test-split number was produced for the real model)

**Development-split results** (`python bench/b1.py --embedder local --dataset <d> --split dev --loads 3`; model `intfloat/multilingual-e5-small`; `bench/results/b1-local-dev.json`; the index is built from all pages or papers of all splits, the questions are the development ones):

| dataset | questions | recall@1 | recall@5 (Wilson 95%) | MRR@5 | loads |
|---|---|---|---|---|---|
| FinQA (2,789 pages) | 883 | 247 (0.280) | 501 (0.567; 0.534 to 0.600) | 0.389 | recall@5 501 to 502 over 3 |
| QASPER (1,585 papers) | 1,005 | 167 (0.166) | 252 (0.251; 0.225 to 0.278) | 0.197 | 252 in all 3 |

(The QASPER indexing was interrupted by a container restart halfway and resumed from the saved index: the indexer skips unchanged files, the result file shows 819 files indexed in the resumed run and 766 kept.)

**Error analysis** (`bench/miss_report.py`, 100 of the 382 FinQA and 100 of the 753 QASPER misses, drawn with seed 20261201; read by one reader, me, so the classes below are one person's judgement and were not double-checked; the text of the misses stays in the git-ignored `bench/data/misses/`):
- **FinQA:** the question names no company in 97 of 100 (a company code appears in 3); typical question: "what is the percentage change in interest income from 2014 to 2015?". Many pages of many companies answer such a question equally well; the dataset's label is the one page the writer had in front of them. I count about 85 of 100 as "label is one of many equally valid pages" and about 10 as questions with a distinctive entity (a named subsidiary, a product line) where a real miss is plausible; I did not verify the rest. The mechanical check "answer text inside the expected file" is false in 96 of 100 because FinQA answers are computed numbers, so it says nothing here.
- **QASPER:** the questions were written about the title and abstract and almost never name the paper ("What datasets are used?", "What was the baseline?", "What is the size of this dataset?"): about 90 of 100 are of that kind. In the ones with distinctive content (the six I read) the file ranked first was on a different topic than the expected paper, and the answer sits deep in a long paper: a real retrieval miss of a small model, not a label problem. "Answer text inside the expected file" is false in 67 of 100 because QASPER's short answers are free-text summaries.
- Consequence for how B1 is read: **file-level recall@5 on these two datasets is a lower bound on what the product does for a user who asks a question that identifies its document**, and it cannot be pushed close to 1 by any retrieval change, because for most questions no retrieval system can know which document is meant. B1's value is to detect changes and regressions (and to compare configurations on the same questions), not as an absolute quality number.

**Hypotheses considered, and the decision (written before any test number for the real model exists):**
1. *Prepend the document's title or file name to the text each passage is embedded with* (the plan's example of "a chunk that lacks its document's title"). Not tried: the question does not contain the title or the company in the large majority of misses, so the added words would not meet any question word; in FinQA the file name already holds company and year and the question names neither. A test on these data would measure noise. It may help for folders whose questions name the document (the maintainer's private folders); that needs his own questions (`bench/private_eval.py`), not these datasets.
2. *Smaller or larger passages (700-token default).* Not tried tonight: one setting per full re-index of QASPER costs about one hour, and with 85 to 90% of misses undecidable by retrieval, a difference of the size a passage setting could make (a point or two) cannot be told from the label noise with 1,005 questions. Each variant tried on the same development questions would count as another test.
3. *Re-ranking or query rewriting.* Out of scope for tonight (new components, not a tuning of an existing step).

**Stopping rule and decision:** a product change would be kept only if its paired difference on the development split had a 95% interval excluding zero, and then measured once on the test split. No candidate passed the "can the data tell it apart from noise" check above, so **no retrieval, ranking or parsing change was made tonight, and nothing was tried and discarded** (the number of variants tried on the development split is 0). The test split of FinQA and QASPER is run once, unchanged product, to get the headline numbers; the result is reported below when it exists.

**Test split, unchanged product, run once with the real model** (`python bench/b1.py --embedder local --dataset <d> --split test --loads 3`; `bench/results/b1-local.json`; same indexes as the development runs, no code changed between them):

| dataset | questions | recall@1 | recall@5 (Wilson 95%) | MRR@5 | loads |
|---|---|---|---|---|---|
| FinQA | 1,147 | 347 (0.303) | **650 (0.567; 0.538 to 0.595)** | 0.402 | 650 in all 3 |
| QASPER | 1,451 | 226 (0.156) | **358 (0.247; 0.225 to 0.270)** | 0.189 | 358 in all 3 |

Development and test agree (0.567 and 0.567; 0.251 and 0.247), as they should when nothing was tuned. These are English-only numbers from datasets under MIT (FinQA) and CC BY 4.0 (QASPER, per its card) and are the first publishable real-model B1 numbers. Read them with the error analysis above: they are lower bounds, because most questions do not identify their document. They were measured on this sandbox (4 vCPU, Python 3.13, fastembed 0.9.1); three loads gave the same recall each time here (the variation seen with the test embedder did not appear with the real model on these runs). **Not verified:** other languages (not measured here, by decision); macOS and Windows; other onnxruntime versions; the effect of the cap on file size or PDFs (both corpora are plain text).

## Calibration of the embedding pipeline against the model card (night run, branch `cloud/15-calibration`)

`bench/calibrate_mteb.py --task <t>`: the shipped model embeds an MTEB retrieval task with the same `embed_documents` / `embed_query` the indexer and `locus query` call, cosine over the whole corpus, nDCG@10 on the test queries as BEIR and MTEB compute it (a document with the query's own id is skipped), compared with the figure on the model card of `intfloat/multilingual-e5-small` (its `model-index` block). Tasks: ArguAna and SCIDOCS (Hub tag CC BY-SA 4.0; the other candidates SciFact, FiQA, Quora were tagged `unknown` and NFCorpus, Touche2020 had no tag, so they were not used). `bench/results/calibration-mteb.json`.

| task | documents | queries | ours (nDCG@10) | model card | difference |
|---|---|---|---|---|---|
| ArguAna | 8,674 | 1,406 | 37.44 | 39.06 | -1.62 |
| SCIDOCS | 25,657 | 1,000 | 13.99 | 13.89 | +0.09 |

Reading: the pipeline is not broken. A missing `query:` or `passage:` prefix, wrong pooling or a wrong truncation would cost many points, not 0.1 to 1.6; SCIDOCS matches the card to a tenth of a point. ArguAna is 1.6 points lower. A plausible cause (tested in the next section, `cloud/17-quantization`): the shipped build is the int8-quantized ONNX file (`onnx/model_qint8_avx512_vnni.onnx`, `src/locus/ingest/embedder.py`) while the card's figures come from the original full-precision model; ArguAna has long, argumentative passages where the quantization error may matter more. The same quantization may also explain the batch-composition finding above (a dynamically quantized model scales activations per batch), but that too is untested; a full-precision run (`sentence-transformers`, not installed here) would settle both. **Not verified:** other tasks and languages; whether 1.6 points on ArguAna matters for the product's own questions; the card's own protocol details (sequence length, batch size). These scores are on public data under the licences above, but they check our pipeline and are not offered as a benchmark of the model.

**Combined folder (FinQA pages and QASPER papers in one index, 4,374 files; same real-model runs, 3 loads):** development 734 of 1,888 (0.389; 0.367 to 0.411), MRR@5 0.277; test, once, 977 of 2,598 (0.376; 0.358 to 0.395), MRR@5 0.274. Mixing the two corpora lowers each one's recall (FinQA alone 0.567, QASPER alone 0.25 on test: the combined number is below their question-weighted mean of about 0.38 by a small amount only), as one would expect from more distractors. The committed combined rows print "4374 / 2" under "files indexed / in corpus": the second number counted top-level folders (2) instead of files; fixed in `bench/b1.py` for future runs, the committed result files keep the old value.
## Engineering bar H1: gates script and baseline hash (night run, branch `cloud/05-h1`)

`scripts/gates.py` (`check`, `update`, `summary --base REF`), `gates/baseline.json`, `tests/test_gates.py` (10 tests). No change under `src/`. Two gates, each named in its failure line: **protected-calls** (parsed from the source: `locus_read_file` must call `guard.read_refusal` at least twice and `secret_content` once; `read_file` in `service.py` must call `guard.read_refusal` at least twice) and **tests-not-removed** (all 1,302 test function names in `tests/`, per file, must still exist; added tests pass and are counted). `check --expect-hash H` adds a third gate: the baseline file's sha256 must equal the one a reviewer expects, so a change cannot pass by weakening the baseline in the same commit. `check` always prints the baseline sha256: `79460ddd306d7dc2a4a09d0f09a8ec66093977ae0f9f9d1eaf1d765797cd99ab`.

Acceptance, run on a throwaway worktree of this commit (`python scripts/gates.py check`):

| change | result |
|---|---|
| none | `PASS protected-calls: 3 entries`, `PASS tests-not-removed: 1302 tests present`, exit 0 |
| `guard.read_refusal(` removed from `service.read_file` | `FAIL protected-calls: src/locus/service.py::read_file calls guard.read_refusal 1 time(s); the baseline needs 2 (...)`, exit 1 |
| `test_a_bad_search_request_gets_a_named_error` renamed (a deleted test reads the same) | `FAIL tests-not-removed: tests/test_api.py::test_a_bad_search_request_gets_a_named_error`, exit 1 |

**Limits, stated plainly:** the gate counts calls in the function body; it does not prove the call runs (a call inside `if False:` or after an early return would pass). It guards against the call being deleted or the function being renamed, not against every way of neutralising it. It is not wired into CI (`.github/workflows` untouched): that is a one-line `python scripts/gates.py check --expect-hash <hash>` step the maintainer can add. The baseline is changed only by `python scripts/gates.py update`, deliberately. `summary` was run once against `cloud/10-lift`; its test-added/removed counts come from diff lines and were not tested on a real change. The interpreter used was 3.12 here; `gates.py` is standard library only and was not run on 3.11 yet.

## Engineering bar H10: claims in `--help` and the help articles (night run, branch `cloud/05-h10`, from `cloud/05-h1`)

Reproduced first (new tests in `tests/test_public_claims.py`, run before any fix): two failures. (1) `locus serve --help` and the `serve` summary line named "Claude.ai web / ChatGPT" as clients of the `streamable-http` and `relay` transports. (2) The help article `licence.md` contained "Is it open source?" (the answer was No, but the phrase is on the forbidden list). Fixes: the serve help now describes the transports without naming web apps (`streamable-http` "for your own tunnel", `relay` "via the Locus service"; exit codes and requirements unchanged); the article's question is "Can I read and change the code?" and says it is source-available under a noncommercial licence, not an OSI-approved one. The interface freeze is lifted for this step only; no tool schema changed.

Acceptance: the test list is 6 forbidden phrases (the 6 in the bar; "no telemetry" is allowed only when qualified with "by default", "unless", "except", "beyond", "other than" or "when") searched in `locus --help` and the help of every subcommand at any depth (found by walking the parser: at least 15 texts), in every `src/locus/support_kb/*.md` article and in `SECURITY.md`; plus `locus serve --help` has no "claude.ai" or "chatgpt". `pytest tests/test_public_claims.py` gives 45 passed (it was 2 failed, 43 passed before the fixes); `ruff check src tests` and `ruff format --check src tests` pass; `python scripts/gates.py check` still passes (tests only added).

**Limits:** the article front matter's `keywords:` line still contains "open source" on purpose (it is what makes the article found when a user asks that question); the test strips that line and says so. The README, which is not a help text, still discusses "open source" in order to deny it; it is outside H10's list and was not changed. The check is a phrase list: it cannot find a claim made in other words. Only the 6 phrases were checked; the bar's other wording rules (if any exist elsewhere) were not.

## Engineering bar H2: interface snapshot (night run, branch `cloud/05-h2`, from `cloud/05-h10`, snapshot taken after H10)

`tests/hardening/test_interface_freeze.py` and `tests/hardening/interface.json` (32 lines, one per tool and per command; 33 KB). The snapshot holds, for each of the 5 MCP tools (`locus_search`, `locus_list_sources`, `locus_read_file`, `locus_help`, `locus_diagnose_connection`): the description, the input schema and the annotations; and, for `locus` and each of its 20 subcommands: the description, the one-line summary, and every option's flags, help string, choices, default, metavar, nargs and required flag. Help is stored as the strings the parser holds, not as rendered text, so it does not depend on terminal width or on the Python version's help layout. The test fails with a diff of the changed lines and the instruction to set `LOCUS_UPDATE_INTERFACE_SNAPSHOT=1` for a deliberate change.

Acceptance, run on this branch (`pytest tests/hardening -x`):

| change | exit code |
|---|---|
| none | 0 (2 passed) |
| one character added to the `locus_read_file` description | 1 |
| one character added to the help of `locus read --start-char` | 1 |
| both reverted | 0 |

The snapshot also passed with `HOME`, `LOCUS_DATA_DIR`, `COLUMNS` and `LOCUS_EMBEDDER` set differently.

**Limits:** the tool schemas come from the installed `mcp` SDK (2.2.0 here) and `pydantic` (2.14.4): a newer release that words a generated schema differently (titles, defaults) would fail this test without any change of ours, and the fix is to review and update the snapshot. Not run on Python 3.11 yet (CI's interpreter), where the same strings are expected. The tools added only by the remote/ChatGPT registration (`register_chatgpt_tools`) are not in the snapshot: they exist only on the relay path. The default values of options are recorded as they are at parse-build time, so an option whose default comes from an environment variable would record the value in the environment that generated the snapshot (none of the 20 commands showed this in the check above, which changed `HOME` and `LOCUS_DATA_DIR`).

## Engineering bar H8: the API and CLI read path refuses a credential (night run, branch `cloud/05-h8`, from `cloud/05-h2`)

Reproduced first: a strict-xfail test in `tests/test_service.py` (`test_a_file_that_became_a_credential_is_refused_like_the_mcp_tool_refuses_it`): index a file, change it to hold an AWS-key-shaped string (assembled from fragments, so the test file holds none), then read it through `locus_read_file` (refused, "secret-content") and through `Engine.read_file`. Before the fix: XFAIL with `DID NOT RAISE ServiceError` under `--runxfail`, i.e. the API and CLI path returned the text of a file the MCP tool refuses. The fix is 6 lines in `src/locus/service.py` (`Engine.read_file`, after the second folder-rules check, on the text just read): `if secret_content(text): raise ServiceError("confinement_refused", "<path> holds what looks like a credential (secret-content), so it was not returned.")`. The same error code is reused, so no new code, and the H2 interface snapshot is unchanged. The message names the path (which the caller supplied) and never the matched text. The marker was removed once the fix was in.

Acceptance: `pytest tests/test_service.py tests/test_secret_content.py tests/test_api.py tests/test_cli*.py tests/hardening tests/test_public_claims.py` gives 553 passed; `ruff check src tests` and `ruff format --check src tests` pass; `python scripts/gates.py check` passes. `cmd_read` in the CLI and the API's read route both go through `Engine.read_file` (checked by reading the call sites, not by a test per door), and they map `confinement_refused` to exit code `EXIT_REFUSED` and HTTP 403 as before.

**Limits:** the MCP tool also records the refusal in its per-session restriction counters (`_restr.mark_refused("secret_content")`); the service path records none for any of its refusals, and I did not add that. "The parity suite" named in the bar was taken to be the service-versus-MCP tests in `tests/test_service.py` (the file's existing read tests pass); there is no file of that name. Not run: the full suite on Python 3.11.

## Engineering bar H9: a file damaged after indexing gives a refusal, not a traceback (night run, branch `cloud/05-h9`, from `cloud/05-h8`)

Reproduced first (tests added to `tests/test_service.py`, run before any fix): three files are indexed (a DOCX made with `python-docx`, an `.ipynb`, a PDF made with `tests/pdf_helpers.py`) and then overwritten with junk bytes; each is read through `locus_read_file` and through `Engine.read_file`. Before the fix: **6 of 6 failed** with raw exceptions (`BadZipFile`, `JSONDecodeError`, `PdfiumError`) leaving both doors. The fix adds one `except Exception` after the existing `OSError` branch in each door (6 lines each): the MCP tool returns `Error: <path> is in the index but can no longer be read: it is damaged or in an unexpected format now (<ExceptionType>), so nothing was read...`; `Engine.read_file` raises `ServiceError("file_unreadable", ...)` with the same advice. Only the exception's type name is put in the message, never its text, so no file content can reach it (the tests assert that the junk bytes are not in the message and that there is no "Traceback"). No new error code, no schema change (the H2 snapshot is unchanged).

Acceptance: `pytest tests/test_service.py tests/test_mcp_server.py tests/test_secret_content.py tests/test_api.py tests/hardening tests/test_public_claims.py tests/test_gates.py` gives 328 passed (72 in `test_service.py`; the 6 new cases pass); `ruff check src tests` and `ruff format --check src tests` pass; `python scripts/gates.py check` passes.

**Limits:** the broad `except Exception` also catches a genuine bug in a parser and reports it as "damaged"; the exception type is in the message so it can be told apart, but it is not logged (no logging was added). Only a DOCX, an `.ipynb` and a PDF were tried; other readers in `_DOCUMENT_READERS` (and spreadsheet/presentation formats) go through the same `try` but were not each exercised. A file that is damaged *while* being indexed is a separate path (the indexer records an error per file) and was not changed. Not run: the full suite on Python 3.11.
## Private evaluation script (night run, branch `cloud/11-private-eval`, from `cloud/10-lift`)

`bench/private_eval.py` and `tests/test_bench_private_eval.py` (10 tests): the maintainer runs `python bench/private_eval.py --folder <folder> --questions <questions.csv|.jsonl> --embedder local` on his own folder and his own questions (columns `question`, `expected`; several acceptable files separated by `|`). It indexes the folder with the engine's own indexer into a temporary data directory, sends each question through the path B1 uses (`b1.first_files`) and prints one table row: files indexed, questions, recall@1, recall@5 with the Wilson 95% interval, MRR@5, and how many expected files are not in the index. `--misses` prints only row numbers.

What the tests show (all offline, test embedder): a tiny folder gives the right counts (3 of 4 questions hit, 1 expected file not indexed); the output holds no question text, no file name and no folder path; the repository tree has exactly the same files before and after a run (bytecode writing is switched off); a folder, a questions file or a work directory inside this repository is refused; the temporary index is deleted unless `--keep`; JSONL works; a malformed row is reported by row number only. A smoke run from the command line on a throwaway folder printed the table and left `git status` clean.

**Not verified:** a run with the real model (`--embedder local`) on a real folder; a run on macOS or Windows; very large folders or questions files; Hebrew or other non-English input (the CSV is read as UTF-8 with an optional BOM, nothing more). One test-only wrinkle: Chroma caches its client per path inside one process, so reusing a deleted work directory in the same process fails; the script runs once per process, and the test uses two different directories.
## Watcher defect: the size cap was only checked at the first event (night run, branch `cloud/12-watcher`, from `cloud/10-lift`)

Hypothesis from step 1 (a size check made while the file is still empty) **held, in a slightly different form**, found by reading `src/locus/ingest/watcher.py`: `wanted()` (extension, deny-list, size cap) runs when a filesystem event arrives; if it passes, a debounce timer starts. A later event that finds the file over the cap does not cancel the timer, and the timer's `run()` called `index_file` without checking again (`index_file` has no size check; only `index_folder`'s walk has one). So a file that is small at its first event and over the cap when the timer fires was indexed.

Characterisation test (controlled slow write, `tests/test_watcher.py`): a 104-byte cap, a 50-byte file written, 0.4 s later grown to about 450 bytes, debounce 1 s. Before the fix it failed 3 of 3 runs as a strict xfail (`assert 2 == 0`: two chunks of an over-cap file were in the index, checked with `--runxfail`). The fix is 2 lines in `run()`: `if not wanted(path): return`, after the "gone or replaced by a link" check and before the pause queue. It also re-applies the deny-list and file-type rules at indexing time. A second test shows a file that grows but stays under the cap is still indexed with its final text. Full `tests/test_watcher.py`: 14 passed, three times in a row.

The earlier flaky test `test_watch_respects_max_file_mb` (it writes with `write_text`, which can produce its create event before the content is written): 1 failure in 20 runs with the original watcher, 0 in 20 with the fix, on this machine while another job used the CPU. Twenty runs cannot prove a rate of one in twenty has gone; the mechanism is the evidence, the counts only agree with it.

**Limits:** a file that was indexed small and later grows over the cap keeps its old chunks (no removal was added; `locus index --prune` behaves the same way for it); the second time-dependent test noted earlier (`test_A4_watch_keeps_indexing_new_files_and_a_file_moved_in_later` in `tests/test_downloads_opt_in_keeps_working.py`, failing 3 of 4 runs under load) was not investigated and not changed. Not run: the full suite on Python 3.11, macOS and Windows watchers (different event timing).

## Final checks on the integrated branch `cloud/16-night-all` (night run, 2026-12-02)

- **Full suite on Python 3.11.18** (repeated on the final commit of `cloud/17-quantization`: the same result, 2,228 passed, 8 skipped, in 220 s) with the CI install (`ruff==0.16.7`; the project installed in editable mode): **2,228 passed, 8 skipped, 0 failed** in 220 s; `ruff check src tests` and `ruff format --check src tests` pass. A first run of the integrated tree failed 1 test (`tests/test_cited_tests_exist.py`: STATUS still cited the pre-rename `tests/test_bench_b2_*.py` names, and `tests/test_gates.py` held a string that looked like a citation of a test file that does not exist); both were fixed on the integration branch (`scripts/gates.py` also now writes POSIX paths, so its baseline holds on Windows). The macOS and Windows CI jobs did not run.
- **B5 (`python bench/reproduce.py`, test embedder), on this branch after the Lift rename, the batching change and the other night changes: 41 of 41 checks within tolerance**, exit 0. The B3 known-item rates (0.450 and 0.335 against 0.450 and 0.305 committed) and sizes are within the tolerances; counts are exact. The index times in that run (35 s and 396 s for 1,000 and 10,000 files against 60 s and 668 s committed) are lower with the test embedder: that is the cross-file batching and the single store write per group, on a machine that was otherwise idle; timings are informational and the two runs are not the same machine state, so the factor (about 1.7) is indicative only.
- `python scripts/gates.py check`: pass (baseline sha256 `79460ddd306d7dc2a4a09d0f09a8ec66093977ae0f9f9d1eaf1d765797cd99ab`; the integration branch has about 28 tests that are not in the baseline yet: added, none removed).

## Quantization check: the int8 file explains the batch dependence and most of the ArguAna gap (night run, branch `cloud/17-quantization`)

`bench/quantization_check.py --pages 48 --arguana` (result `bench/results/quantization-check.json`): the two ONNX files in the model's repository, full precision (`onnx/model.onnx`) and the int8 file Locus ships (`onnx/model_qint8_avx512_vnni.onnx`), run through the same minimal code (tokenizer, ONNX Runtime, mean pooling, normalisation, `query: ` / `passage: ` prefixes), so the file is the only difference.

| | full precision | int8 (shipped) |
|---|---|---|
| same text alone versus inside a batch of 32 (32 FinQA pages): mean / minimum cosine | 1.00000 / 1.00000 (largest component difference below 5e-6) | 0.99752 / 0.99639 (largest component difference 0.0134) |
| ArguAna nDCG@10 (1,406 queries, 8,674 documents) | **39.17** (model card: 39.06) | 37.82 (through `LocalEmbedder`: 37.44) |

Conclusions, each limited to what was measured: (1) **the batch dependence of the vectors is a property of the int8 file**: the full-precision file gives the same vector alone or in a batch, the int8 file does not; embedding the same text alone twice gives identical vectors in both. The likely mechanism is that the dynamically quantized model scales its activations per batch, which I did not inspect. (2) **The pipeline is exact**: in full precision it reproduces the model card to 0.11 points on ArguAna, so the prefixes, pooling and truncation are right. (3) **The shipped int8 file costs about 1.3 to 1.7 nDCG@10 points on ArguAna** (37.82 and 37.44 against 39.17 and 39.06; the 0.4 between the two int8 numbers is the difference between this script's batching and tokenizer calls and `LocalEmbedder`'s). On SCIDOCS the int8 path was within 0.1 of the card. The file is 118 MB against 470 MB, and the earlier note in `src/locus/ingest/embedder.py` (2026-11-12) measured recall@5 within 0.33 points on 900 questions; this is another data point on the same trade, not a reason to change it tonight. **Not verified:** full-precision speed on the same CPU (not timed); other tasks than ArguAna; whether `LOCUS_LOCAL_BACKEND=torch` (sentence-transformers) matches the ONNX full-precision file (not installed here); any effect on the product's own questions.

## The second time-dependent watcher test: a harness race, not a product defect (night run, branch `cloud/17-quantization`)

`tests/test_downloads_opt_in_keeps_working.py::test_A4_watch_keeps_indexing_new_files_and_a_file_moved_in_later` failed 3 of 4 runs on this machine under load. Reproduced with 6 busy loops on the 4 CPUs: **5 of 6 runs failed** at its first wait (the initial pass never appeared in the index within 15 s; 2 of 6 still failed with the budget raised to 90 s, which showed it is not slowness). Printing the exception of the watch thread (it was swallowed) showed `KeyError: <data dir>/chroma` raised inside chromadb (`SharedSystemClient._create_system_if_not_exists`) in the **watcher's** thread while it opened the index: the test polled the index with a **new Chroma client every 50 ms** from its own thread while the watcher thread opened its own, and two threads creating a client for the same path at the same moment can hit a race inside chromadb. The watcher thread then died and nothing was ever indexed. The product opens one client in one thread, so this is a race of the test harness (and of chromadb's thread-safety), not a watcher defect. Fix (test only, 8 lines): the test opens one reader store before starting the watcher and polls through it. Under the same load that failed 5 of 6 before: **0 of 8 failures**; idle, the file passes. **Not verified:** whether a user who starts two Locus processes (for example `locus watch` and `locus serve`) at the same instant can hit the same chromadb race (separate processes, so a different path through the code; not tried); whether newer chromadb versions fix it.

## Engineering bar H3: tests for the uncovered security lines (day of 2026-12-02, branch `cloud/05-h3` from `cloud/18-gates-ci`; first iteration of the loop, **partly done**)

Method: `python -m coverage run --branch --source=src/locus -m pytest -q` on the integrated tree (2,229 passed, 7 skipped), `coverage report -m` for `restrictions.py`, `closed_folders.py`, `service.py` and `mcp_server.py`; the uncovered lines were read one by one and the security-relevant ones given tests in `tests/hardening/test_read_paths.py` (8 tests) and `tests/hardening/test_closed_folder_writes.py` (6 tests): the second folder-rule check after the bytes are read (both doors: a rule that closes the folder while the file is read returns nothing), a file that cannot be opened or read (permission, gone), the other Unicode spelling of an indexed name, the continuation marker, a path that leads into a closed folder through a linked folder, audit failures that must never break a call, an unreadable policy file's signature, a policy write that fails halfway (old file and `.bak` intact, no temporary file), an already-open folder written once, a file without a final newline, Ctrl-C at the question (nothing opened), no terminal and no `--yes` (nothing opened), and a start-up check that hits an unexpected error (command not stopped, nothing changed).

Result of the second full run (same command; 2,243 passed, 7 skipped): statements missed in the four modules **908 to 879**, branch partials 57 to 50:

| module | missed before | missed after | lines still uncovered (after) |
|---|---|---|---|
| `closed_folders.py` | 17 (90%) | 6 (96%) | 113-114 (the temporary file could not be removed after a failed write), 142 (count limit), 240, 299, 303->297, 315 |
| `restrictions.py` | 14 (92%) | 5 (96%) | 232-234 (doctor, unreadable policy), 301-302, 316-333, 350 (call-context helpers) |
| `service.py` | 21 (92%) | 18 (93%) | 200-201, 287-288, 334-335, 371-372, 455-456, 503-504 (index-read error mapping), 392-396 (PDF notes), 515 |
| `mcp_server.py` | 856 (48%) | 850 (48%) | in `locus_read_file`: 1167 (not configured), 1206 and 1215 (PDF page and truncation notes); the rest of the 850 is code outside the read path (the relay and ChatGPT registration, the account and help tools, the search tool) |

**Mutants** (each a one-line change to `src/`, run against the new tests, then reverted): second folder check removed in `locus_read_file`; the same in `Engine.read_file`; the link-into-closed-folder check removed; the NFC spelling mapping removed; the temporary-file cleanup removed; the Ctrl-C handler removed (the test run was aborted by the interrupt: caught, but not as a clean failure); the newline repair removed (first survived: the test was strengthened to require the blank line, then caught); the generic start-up failure re-raised; the already-open short circuit removed. **9 of 9 caught** after one test was strengthened. No mutation tool is installed here, so this is a hand-picked sample, not a mutation score.

**Acceptance as written ("every uncovered security line in those modules runs under a test") is NOT yet met**: the lines listed above remain (PDF notes, index-read error mapping, call-context helpers, doctor's unreadable-policy check). The two known defects were fixed earlier with strict-xfail tests (H8, H9). There is no coverage floor setting in this repository (`pyproject.toml` and `ci.yml` have none; only `scripts/baseline.sh` measures), so none was raised. **Not verified:** that the remaining lines are not security-relevant beyond my reading of them; the tests under Windows and macOS; the full suite on Python 3.11 after these tests (run at integration).

## Day of 2026-12-02: parallel items, independent reviews, integration (`cloud/19-day-all`)

Seven branches were built in parallel, each in its own worktree, each then **independently reviewed** by a fresh agent that tried to refute its claims, then **fixed** on its own branch and **verified** by another fresh agent (one more review round than usual; the findings below are the ones that survived). All five reviews returned "accept with fixes"; no hard rule was broken; the reviews found, among others, a sandbox path and a private-planning word in public text, a test that would have failed the blocking suite from 2027-03-02, wrong counts, and uncommitted evidence scripts. The per-item evidence is in `ops/results/<item>.md` (each has a "Review fixes" section). The integration merged `cloud/05-h3`, `05-h13`, `05-h15`, `05-h17`, `06-security-threat`, `06-security-deps`, `06-security-telemetry` into `cloud/19-day-all` from `cloud/18-gates-ci` with no merge conflict.

- **H13 (`cloud/05-h13`), partly met.** Active workflows: a macOS test job (non-blocking), a job installing from `uv.lock` and running the suite, `pip-audit` on the exported lock with an allowlist (`.github/pip-audit-allowlist.toml`; each entry has a reason and an expiry date, applied by `scripts/pip_audit_allowlist.py`), SBOM generation, Dependabot for `github-actions` and `uv`, and a `cloud/**` push trigger. **Not active:** CodeQL, OpenSSF Scorecard and dependency review are in `ops/proposed-workflows/` because no valid commit SHA for their actions could be taken from this repository and none was invented (their pins read `RESOLVE_SHA_BEFORE_USE`). **They ran on GitHub** for the pushes of this branch (read with `gh api`): the uv-lock job 2,240 passed and 5 skipped, the macOS job 2,244 passed and 1 skipped, pip-audit 5 findings, all in chromadb 1.5.9 (four advisories, one listed twice because GHSA and PYSEC are separate records of the same vulnerability), 0 allowlist failures; the Windows job (report-only, existing) fails (216 failed, 27 errors; one cause is `time.tzset` in `tests/test_search_time_filter.py`; not investigated). The allowlist expiry 2027-03-01 is my choice: from 2027-03-02 the pip-audit job goes red until an entry is renewed (the blocking test suite does not depend on the date any more). **Not fixed:** the `uv` and `pip-audit` pins are exact but unhashed; the upstream version labels on the three action SHAs are unverified.
- **H15 (`cloud/05-h15`), met (files only):** `.github/CODEOWNERS` and a checklist in the existing pull-request template. Not checked on GitHub (that the handle is accepted and the template renders). Branch protection is the maintainer's setting.
- **H17 (`cloud/05-h17`), met with limits:** `scripts/rebuild_evidence.py` rebuilds `docs/evidence/*.json` (15 files plus `manifest.json` with each file's command, commit and input hashes) from the committed results (`--offline`, no model, no network, byte-identical when run twice, tested) or through `bench/reproduce.py` (`--quick` or full). Quick mode twice: 33 of 33 checks within tolerance both times (753 s and 693 s); counts, sizes and verdicts identical; rates within the stated tolerance (for example FinanceBench recall@5 6 and 7 of 150). **Not verified:** the full (non-quick) rebuild, `--embedder local`, any run on a second machine; the quick-run numbers are summarised in `docs/evidence/quick-runs.md` and are not part of the manifest. Known leftovers from the verifier, not fixed here: the manifest command of `b4-no-egress-local` lacks `--embedder local` and the one of `calibration-mteb` holds a placeholder for the task; `ops/results/h17.md` still states some test counts from before the review fixes.
- **Security pack, first drafts (step 6, due 12-09; branches `cloud/06-security-threat`, `-deps`, `-telemetry`, in `docs/security/`):** (1) threat model with 61 STRIDE rows and a data-flow document, 8 findings, every citation checked by `scripts/check_citations.py` (it counts 232 line and 117 test citations over both documents, 0 failing; the first version's "223 of 223" was withdrawn: its script was not committed and a reviewer counted 215); (2) `pip-audit` on the lock with each advisory explained, two SBOMs (CycloneDX), a licence inventory including the model weights (not redistributed by Locus; downloaded from the model host on first use), a regeneration script and README; the match with GitHub's "4 default-branch vulnerabilities" rests on count and severity only (the Dependabot endpoint answered 403); (3) telemetry per operating system from the code (network call sites with file and line, what each sends, which are on by default, a line-by-line comparison with the README section "What leaves your computer") and the no-egress report (B4 results and what was not checked), with `scripts/egress_extension_run.py` and its output committed. Everything in them is from reading code and running tools on Linux in this sandbox; **nothing was run on macOS or Windows**, and the hosted services (relay, account service, embedding relay) are outside this repository and not examined.
- **Full suite on Python 3.11.18 (CI install, `ruff==0.16.7`) on `cloud/19-day-all`: 2,267 passed, 8 skipped, 0 failed** (229 s); `ruff check src tests` and `ruff format --check src tests` pass. A first run of the same tree was cut short (the process received a termination signal, exit 143) after one failure near 91% whose test name was not captured (that run had no failure listing); the rerun, with `-rf`, had none. So one unexplained failure of unknown test stays on record: it may be one of the timing tests, it was not reproduced.
- **Integration fixes applied on `cloud/19-day-all`:** the citation checker's docstring read like a citation of a test file that does not exist (it failed `tests/test_cited_tests_exist.py`); the stale "223 of 223" acceptance line; the allowlist header that still said the test checks dates; the unlabelled pre-fix test output in `h13.md`; the B4 repeat command that would overwrite the committed result; long lines in new scripts.

## Not verified

- Anything that needs the real embedding model (blocked, see above). The test suite passing says nothing about retrieval quality with the real model.
- Python 3.11 (the CI interpreter), macOS and Windows. The 3 macOS-only tests did not run.
- Whether `scripts/baseline.sh` works when the network is fully off (the fallback path for a failed install was written but not exercised).
- The flaky watcher test: its cause, and its rate on other machines.
- Coverage was measured over `src/locus` with `coverage run --branch`. The `coverage` package is not in the `dev` extra, so the script installs it only with `BASELINE_COVERAGE=1` or when it is already present.
- Step 2: any number with the product's real embedding model; FinanceBench's licence (only the maintainer's note says CC BY-NC); ParaShoot's licence; HeQ and BEIR data; the cause of the run-to-run variation in query results; behaviour of `bench/b1.py` on macOS and Windows; that `--embedder local` runs end to end (it was never started here).
- Step 3: any run of the kit against a real assistant (the command templates, the output format of any assistant CLI, whether tool results appear in stdout); the blind judge as a process (the reviewer's output format is taken from its brief, never produced by it); the kit on macOS and Windows; whether arm C really has no tools in the maintainer's setup.
- Step 4: see the "Not verified (step 4)" line in its section.
