# Night state (final for the night of 2026-12-01 to 12-02)

Closed at about 04:00 UTC (limit was 05:00). Everything is integrated on **`cloud/17-quantization`** (it contains `cloud/09-night`, `cloud/10-lift`, `cloud/05-h1` to `05-h9`, `cloud/11-private-eval`, `cloud/12-watcher`, `cloud/13-batch-check`, `cloud/14-b1-dev`, `cloud/15-calibration`, `cloud/16-night-all`); each branch is also pushed alone. Read `ops/MORNING-BRIEF.md` first.

| Block | State |
|---|---|
| 0 Doctor | done |
| 1 Indexing throughput | done: batching small files, 2.5 times faster, recall unchanged within tolerance, vectors depend on batch (cause: int8 file) |
| 2 B4 real model | done: 0 attempts in 3 modes |
| 3 B3 real model | done: 1,000 and 10,000 files |
| 4 Adapters FinQA, QASPER, combined | done |
| 5 B1 real model, dev and test | done: FinQA 0.567, QASPER 0.247, combined 0.376 (test recall@5) |
| 6 Error analysis | done: most misses are questions that name no document |
| 7 Product changes | none made (hypotheses and stopping rule written before any test number; 0 variants tried) |
| 8 Watcher defect | done, plus the second flaky test (harness race, test-only fix) |
| Tier B | H1, H10, H2, H8, H9 done; Lift rename done; calibration done (and the quantization check); private evaluation script done |
| Close | full suite on Python 3.11 with CI's install: see STATUS "Final checks"; B5 41 of 41 |

Not done (next night, in this order): H3, H13, H17, H15 (engineering bar, `ops/ENGINEERING-BAR.md`), then the security pack (due 12-09; retrieval, ranking and parsing changes stop 12-08 18:00), then the optional research note. Open decisions are in the brief.

Resume: `git checkout cloud/17-quantization`; read `AGENTS.md`, `ops/STATUS.md`, `ops/REVIEW-LOG.md`, `ops/NIGHT-PLAN.md`, `ops/MORNING-BRIEF.md`. Background runs die when the container restarts (it did twice tonight): the index-building commands resume from the saved index (`bench/b1.py` skips unchanged files), so just start them again.

## Day of 2026-12-02 (loop)

Approved by the maintainer: wire the gates into CI (done on `cloud/18-gates-ci`: `ci.yml` runs `python scripts/gates.py check --expect-hash 278e7992...`, baseline updated to 1,330 tests; the workflow only runs on pull requests and pushes to `main`, so it was verified locally, not in CI); the Codex review order; the Lift check on his Mac; the B1 wording; the next step. Keep the batching and leave the int8 default as it is until his decision on the explanation given in the chat.

Loop contract: `ops/LOOP.md`. **Next block: H3 on branch `cloud/05-h3` (from `cloud/18-gates-ci`).** Resume: take the coverage report (`python -m coverage run --branch --source=src/locus -m pytest -q`, then `coverage report -m --include='*/restrictions.py,*/closed_folders.py,*/service.py,*/mcp_server.py'`), list the uncovered security lines, write tests for them under `tests/hardening/`.

### Update (day loop, 07:55Z)
Done: H3 first iteration (`cloud/05-h3`, partial: see its STATUS section). The parallel workflow (`w283m38f7`) finished the five implementers (`cloud/05-h13`, `05-h15`, `05-h17`, `06-security-threat`, `06-security-deps`, `06-security-telemetry` pushed or about to be) and its reviewers are returning. **Next block: integration** on `cloud/19-day-all` from `cloud/18-gates-ci`: merge the item branches, keep both sides of ops conflicts, add a STATUS section from each `ops/results/*.md`, apply reviewer fixes on the item's own branch, run the full suite on Python 3.11. Then: second H3 iteration for the remaining lines (PDF notes in `locus_read_file`, index-read error mapping in `service.py`).

### Update (day loop, 08:25Z)
Done today: gates in CI (`cloud/18-gates-ci`); H3 first iteration (`cloud/05-h3`, partial); H13, H15, H17 and three security-pack drafts built in parallel, reviewed, fixed, verified; everything integrated on **`cloud/19-day-all`** (full suite on Python 3.11: 2,267 passed, 8 skipped). Always-on agents exist (`ops/LOOP.md`).
**Next block:** H3 second iteration on `cloud/05-h3` (rebase it onto nothing: it is already merged into `cloud/19-day-all`; work on a new branch `cloud/20-h3b` from `cloud/19-day-all`): the PDF notes in `locus_read_file` and `Engine.read_file`, the index-read error mapping in `service.py`, the `closed_folders.py` count limit and open-state lines. Then the leftovers from the verifiers (STATUS, "Known leftovers": the manifest commands in `docs/evidence`, `ops/results/h17.md` counts). Then security pack integration on `cloud/06-security` (merge the three `cloud/06-security-*` branches there from `cloud/19-day-all`, one more independent review, due 2026-12-09).

### Session close (2026-12-03, ~08:15Z)
Read `ops/LESSONS-2026-12-03.md` first. The next session starts by learning those lessons, then decides one final plan for the days to 2026-12-14 and runs it; **Codex is used for critical review from the next session on** (the night range `cloud/09-night..cloud/19-day-all` and the security pack are the first things to review). Open: H3 second iteration (the keeper test fire may have pushed `cloud/20-h3b`: check `git ls-remote`), H13 SHAs, int8 decision, security pack integration on `cloud/06-security`, Lift `check` on the Mac.

**Scheduled agents (2026-12-03, 08:05Z): both disabled** after their results were taken (their findings are in `ops/LESSONS-2026-12-03.md`): `trig_012zeAAekNJDHHKBK7TkMRyf` (keeper) and `trig_018idvvDRUEuEhQnkZr7n8dq` (daily doctor). To re-enable: attach the repository as a source of the routine on claude.ai, run one manual test fire (the first line of its report must say whether a push worked), then `update_trigger enabled=true`. Not touched: the maintainer's other routines (one of them, the daily status scan of the private repository, failed on 12-03 with the same access error).

**Model question (2026-12-03):** decided by an independent panel, see `ops/MODEL-DECISION-2026-12-03.md`: no training, fine-tuning or swap before the freeze; repair the instrument, one multilingual inference-only check, independent users, fp32 as opt-in. Next session writes the final plan to 2026-12-14 from this, `ops/LESSONS-2026-12-03.md` and the open items above; Codex reviews critically from then on.

**Multilingual check run (2026-12-03):** `bench/multilingual_check.py`, 10 languages from a parallel public set plus one more run locally, 900 questions and 488 passages each, the shipped int8 file against the full-precision file through the same code. Under the pre-registered rules no language was flagged (no int8 loss above 3 points with an interval excluding zero). Every language is below English on the same questions with p < 0.05 (paired exact test); the gaps differ by language. Numbers other than English stay local (`bench/data/multilingual/`, git-ignored) and are indicative and biased: the task is easy (97% in English) and the model's training data are not fully known. Next: the disambiguated test set, then a harder multilingual task (longer corpora), before any statement about languages is made publicly.
