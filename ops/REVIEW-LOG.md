# Review log

Each independent review (`ops/CODEX-BRIEF.md`) is answered here: accept, reject with reasons, or what would make the claim checkable. Every accepted finding states the mistake, its cause, the fix and the prevention. Fixes for findings go on `cloud/08-review-fixes` (the tip of the stack).

## Range `cloud/01-baseline...cloud/02-b1` (verdict BLOCK, 5 findings, all accepted)

| # | Finding | Check I ran | Answer |
|---|---|---|---|
| 1 | `bench/b1.py` `first_files` stops at 4,096 chunks and can return fewer than five distinct files, scoring an expected file as absent. | Reproduced the reviewer's input: it returned `['a']`. | **Accepted, real defect.** Cause: a fixed cap not tied to the index size. Fix: ask for more chunks up to the number the index holds (`store.count()`), three new tests that fail on the old code. Impact on published numbers: none; the largest file in the FinanceBench index holds 774 chunks, so four files hold at most 3,096 chunks, fewer than the old cutoff (`bench/results/b1-financebench-coverage.json`); ParaShoot has 509 chunks in total across 493 files (`bench/results/history/b1-hash-index-logs.txt`). Prevention: loops with a limit get a test at the limit. |
| 2 | `bench/README.md` describes the B2 kit as implemented, but at the tip of `cloud/02-b1` its scripts, draw and tests do not exist. | `git ls-tree` on that tip: confirmed. | **Accepted, not fixable in place.** Cause: the README note for B2 was written in the step 2 commit, before step 3 existed. It is true from `cloud/03-b2-public` on, and rewriting pushed history is not allowed. Prevention: a description goes in the same commit as the code it describes; branches in a stack are reviewed at their own tip against what they contain. |
| 3 | `ops/STATUS.md`: "as wide as the Wilson interval" is numerically wrong (spread 1.7 to 1.8 points, interval 5.65 points wide). | Computed from `b1-hash.json`: half-width 2.8 points, spread about two-thirds of it. | **Accepted.** Cause: I compared the spread with the wrong quantity. Fix: sentence corrected. Prevention: a comparison of two widths is computed, not remembered. |
| 4 | Run B, historical timings, the 85,182 chunks and the earlier loads are not verifiable from the repository. | Only run A was committed. | **Accepted.** Cause: evidence kept in a scratch directory. Fix: run B, the index and timing lines of both runs, and the eight extra loads are now in `bench/results/history/`. One claim stays unverifiable and is marked so in STATUS: the second in-process build (its logs were not kept). Prevention: a number in STATUS must have a committed file, or say it does not. |
| 5 | "0 of 150 questions lose evidence to truncation" is not verifiable: no committed audit. | The check had been a throwaway script. | **Accepted.** Fix: `bench/audit_pdf_coverage.py` with tests and its result file. It confirms 0 of 150 (and 0 not indexed) on the test-embedder index; it says nothing about an index built with another embedder, since page coverage was not compared across embedders. |

## Not yet reviewed

Ranges 2 to 6 of the review prompt (`cloud/02-b1...cloud/03-b2-public` up to the two proposal branches).
