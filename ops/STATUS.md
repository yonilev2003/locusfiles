# Status

Updated: 2026-12-01, after step 4. Base: `main` at `79c69e6` (tag `v0.2.0rc3`). Step 1 is on `cloud/01-baseline`, step 2 on `cloud/02-b1`, step 3 on `cloud/03-b2-public` (built on step 2), step 4 on `cloud/04-bench` (built on step 3).

## Steps

| # | Step | State | Result |
|---|------|-------|--------|
| 1 | Baseline from a clean Linux checkout (`scripts/baseline.sh`) | done, one open finding | 2104 passed, 0 failed, 7 skipped in 3 of 4 clean runs; 1 run had 1 flaky failure (below). Coverage 84.24% lines, 77.41% branches. Default model cannot be downloaded here. |
| 2 | B1 retrieval benchmark on public datasets (primary measure) | harness done and run; **real-model numbers not obtainable here** | FinanceBench (en, 150 questions, 360 PDFs) and ParaShoot (non-en, 1,025 questions, 493 articles) fetched from GitHub and pinned; run with the deterministic test embedder only. Maintainer runs `--embedder local` locally. |
| 3 | B2 kit on the same datasets (30 questions per dataset, arm C) | kit done and tested on canned data; **no assistant arm has run** (the maintainer runs them) | 30 + 30 questions drawn with seed 20261201; runner, blind-judge preparation and scorer; 34 offline tests for the whole `bench/` code (26 of them for the kit and statistics). |
| 4 | B4 no-egress test, B3 scale table, B5 one-command reproduce | done with the test embedder (real model unavailable) | B4: 0 attempts in both guards, canaries caught. B3: 1,000 and 10,000 files, 4 runs each. B5: clean clone, run twice, 41 of 41 checks within tolerance both times (21 min each). |
| 5 | Engineering bar H1, H2, H3, H8, H9, H10, H13, H15, H17 | not started | |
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

**What exists** (branch `cloud/03-b2-public`): `bench/b2_kit.py` (draw, prompts, runner), `bench/b2_score.py` (blind judge items, scorer), `bench/b2-drawn.json` (seed and ids only, no question text), `bench/stats.py`, and offline tests (`tests/test_bench_b2_kit.py` 12, `tests/test_bench_b2_score.py` 11, `tests/test_bench_stats.py` 3; with the 8 from step 2, 34 in all). No assistant was run: the arms are for the maintainer's machine.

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

### B3: scale (`python bench/b3_scale.py`, result in `bench/results/b3-hash.json` = run A)

Generated corpus (invented words, a third in a non-Latin script, 600 to 1,200 words per document, seed 20261201), so it measures volume, not quality. Machine: Intel Xeon 2.30 GHz, 4 vCPUs, 16 GB RAM, Linux 6.18 virtual machine, Python 3.13.18, locusfiles 0.2.0rc3, chromadb 1.5.9, onnxruntime 1.32.0, fastembed 0.9.1.

| files | corpus | chunks | index time (4 runs) | files/s | peak memory of `locus index` (4 runs) | data directory | query p50 / p95 (run A) | first query | known-item found in top 5 (4 runs) |
|---|---|---|---|---|---|---|---|---|---|
| 1,000 | 6.6 MB | 3,247 | 59.7, 61.9, 57.2, 58.4 s | 16.8 | 146, 152, 169, 161 MB | 59.8 MB | 9.2 / 12.6 ms | 52.8 ms | 90, 86, 87, 87 of 200 |
| 10,000 | 65.7 MB | 32,386 | 668.1, 635.6, 631.7, 636.3 s | 15.0 | 201, 213, 224, 223 MB | 574.7 MB | 11.2 / 15.5 ms | 111 ms | 61, 62, 56, 58 of 200 |

Runs: A and B were the first two (same checkout); the third and fourth are inside the two clean-clone B5 runs. Chunk counts and corpus sizes were identical in all four, index size varied by 0.3 MB; index time varies by up to 8% (57.2 to 61.9 s at 1,000 files) and peak memory by up to 16% (146 to 169 MB). The index on disk is about 9 times the size of the text (8.7 at 10,000 files), with 256-dimension test vectors; a real model's vectors are larger (not measured). The query timing is embed-query plus store-query in one process (200 queries after 5 warm-up); with the real model the query embedding will add to it (not measured). The same query's JSON answer was 1,553 characters in run A and 1,550 in B at 1,000 files, and 3,243 versus 1,556 at 10,000: the top-5 differ between builds, the same effect as in B1. Tokens per answer: not measured (no assistant in the loop). The known-item rate falls from about 44% to about 30% as the folder grows tenfold, which is a property of the hashed-bag-of-words test embedder, not of the product.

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

## Not verified

- Anything that needs the real embedding model (blocked, see above). The test suite passing says nothing about retrieval quality with the real model.
- Python 3.11 (the CI interpreter), macOS and Windows. The 3 macOS-only tests did not run.
- Whether `scripts/baseline.sh` works when the network is fully off (the fallback path for a failed install was written but not exercised).
- The flaky watcher test: its cause, and its rate on other machines.
- Coverage was measured over `src/locus` with `coverage run --branch`. The `coverage` package is not in the `dev` extra, so the script installs it only with `BASELINE_COVERAGE=1` or when it is already present.
- Step 2: any number with the product's real embedding model; FinanceBench's licence (only the maintainer's note says CC BY-NC); ParaShoot's licence; HeQ and BEIR data; the cause of the run-to-run variation in query results; behaviour of `bench/b1.py` on macOS and Windows; that `--embedder local` runs end to end (it was never started here).
- Step 3: any run of the kit against a real assistant (the command templates, the output format of any assistant CLI, whether tool results appear in stdout); the blind judge as a process (the reviewer's output format is taken from its brief, never produced by it); the kit on macOS and Windows; whether arm C really has no tools in the maintainer's setup.
- Step 4: see the "Not verified (step 4)" line in its section.
