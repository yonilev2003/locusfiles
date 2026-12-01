# Cloud goal

Goal until 2026-12-10: make the product measurably better, and produce benchmark evidence that an outside reader can re-run with one command. You have no access to private files or private planning; do not ask for them.

Read first: `AGENTS.md`, `ops/STATUS.md`, `bench/README.md`.

Hard rules: work only on branches `cloud/*`; never merge, tag, publish to PyPI, open pull requests, post or message anyone; no `Co-Authored-By` or "Generated with" lines; public-safe text only; offline tests, no paid API calls; at most 300 changed lines and 8 files per change; interface frozen (tool schemas and every `--help` text) unless a step says otherwise.

Stop rules: 4 hours wall-clock per run; at most one run per day unless the maintainer says otherwise; stop at the first blocker and write it to `ops/STATUS.md`. After each step write its result to `ops/STATUS.md` (counts with intervals, and what was NOT verified), commit and push to the step's branch.

## First task (do it before anything else)

Step 1, branch `cloud/01-baseline`: baseline from a clean Linux checkout.
- Record the environment checks in `ops/STATUS.md`: Python version; whether `pip install -e ".[dev,local]"` works (network); whether the default embedding model downloads; which hosts failed.
- Write `scripts/baseline.sh` (idempotent; ends with one summary block: tests passed, failed and skipped; coverage lines and branches if the tooling is present; ruff result; wall-clock time).
- Run it twice from a fresh clone of the base branch and report whether the numbers match.
- If the network is blocked, say exactly which hosts, and run the offline subset.
Report step 1 before starting step 2.

## Then, in order

2. B1 retrieval benchmark on public datasets (this is the primary measure), branch `cloud/02-b1`. Build it from scratch. Choose, after checking licence and availability (record each in `bench/public/SOURCES.md` with source URL, licence, retrieval date): an English finance set (FinanceBench open sample, one PDF per document); a Hebrew question-answering set over Hebrew Wikipedia (HeQ or ParaShoot, one file per article); optionally one BEIR set (FiQA or SciFact). At most 50 MB in the repository; larger material is fetched by a script. Convert each set into a folder tree with one document per file. Questions and expected files come from the dataset; nobody writes or corrects them. If a download is impossible, say so and use synthetic documents labelled "generated". Metrics per `bench/README.md` (file-level recall@5, MRR, Wilson 95%), reported per dataset and per language. One command reproduces. Due 2026-12-03.
3. B2 kit on the same datasets, branch `cloud/03-b2-public`: draw 30 questions per dataset with a fixed, recorded seed; write the runner and the scoring script following `bench/README.md` and test them on canned data. You cannot run the assistant arms yourself; the maintainer runs them locally. Datasets like these are likely in model training data, so the kit must include arm C (no tools) on every drawn question; a question that C answers correctly is reported separately as general knowledge. Private files and the maintainer's own questions never enter the repository. Due 2026-12-07.
4. Branch `cloud/04-bench`: B4 no-egress test (index and search with the local embedder, no outbound connection), B3 scale table at 1,000 and 10,000 files with the real model (if the model cannot be downloaded say so and use the deterministic test embedder, labelled), B5 one-command reproduce from a clean checkout. Due 2026-12-08.
5. Engineering bar, one branch per item (`cloud/05-h<N>`): the nine items, their order and their acceptance checks are in `ops/ENGINEERING-BAR.md`. Characterisation tests first, then fixes. Changes that affect retrieval, ranking or parsing stop on 2026-12-08 18:00.
6. Security pack, branch `cloud/06-security`: threat model, data-flow diagram, `pip-audit` output with each advisory explained, SBOM, licence inventory including model weights, telemetry per operating system, no-egress report. Due 2026-12-09.
7. Last, only if time remains: a short research note `ops/research-local-data.md` with sourced figures on how many organisations still keep working files on local drives or file servers: link, date and what each figure measures; mark anything you could not verify.
