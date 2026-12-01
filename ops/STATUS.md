# Status

Updated: 2026-12-01, after step 1. Base: `main` at `79c69e6` (tag `v0.2.0rc3`). Step 1 is on branch `cloud/01-baseline`.

## Steps

| # | Step | State | Result |
|---|------|-------|--------|
| 1 | Baseline from a clean Linux checkout (`scripts/baseline.sh`) | done, one open finding | 2104 passed, 0 failed, 7 skipped in 3 of 4 clean runs; 1 run had 1 flaky failure (below). Coverage 84.24% lines, 77.41% branches. Default model cannot be downloaded here. |
| 2 | B1 retrieval benchmark on public datasets (primary measure) | not started | |
| 3 | B2 kit on the same datasets (30 questions per dataset, arm C) | not started | |
| 4 | B4 no-egress test, B3 scale table, B5 one-command reproduce | not started | |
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

## Not verified

- Anything that needs the real embedding model (blocked, see above). The test suite passing says nothing about retrieval quality with the real model.
- Python 3.11 (the CI interpreter), macOS and Windows. The 3 macOS-only tests did not run.
- Whether `scripts/baseline.sh` works when the network is fully off (the fallback path for a failed install was written but not exercised).
- The flaky watcher test: its cause, and its rate on other machines.
- Coverage was measured over `src/locus` with `coverage run --branch`. The `coverage` package is not in the `dev` extra, so the script installs it only with `BASELINE_COVERAGE=1` or when it is already present.
