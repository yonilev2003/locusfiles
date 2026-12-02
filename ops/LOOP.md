# Loop contract (the day of 2026-12-02 and after)

## Goal (measurable; every agent and loop iteration works toward it)

By the end of 2026-12-02 (maintainer's local time): engineering-bar items **H3, H13, H15, H17 done**, each with its acceptance check shown in `ops/STATUS.md` (command, output, what was not verified), on its own pushed branch; the **security pack** (threat model and data-flow diagram, pip-audit with each advisory explained, SBOM, licence inventory including model weights, telemetry per operating system, no-egress report) **drafted on pushed branches** and reviewed by an independent agent, to be integrated on `cloud/06-security` and finished by 2026-12-09; the **full suite on Python 3.11** (CI install, `ruff==0.16.7`) green on the integration branch; no rule of `AGENTS.md` broken (cloud/* only, no merge, tag, PR or message, no attribution trailers, public-safe text, at most 300 lines and 8 files per commit). Not in scope today: any retrieval, ranking or parsing change (they stop on 2026-12-08 18:00).

## How the work is run

- **Main session loop** (this contract): H3 on `cloud/05-h3`, then integration of the results below.
- **Parallel workflow** (independent worktrees, one branch each, each independently reviewed): H13+H15, H17, and three parts of the security pack. Their results are in `ops/results/<item>.md` on their own branches; the main session merges them into the integration branch and writes the STATUS sections, so parallel work never edits `ops/STATUS.md`.
- **Always-on scheduled agents** (fresh session per fire; both obey this file): a daily doctor pass and a three-hourly keeper that continues the next block only when nothing was pushed to any `cloud/*` branch in the last 90 minutes. Both stop after 2026-12-10. Scheduled-task ids (to disable with `update_trigger enabled=false` or in the claude.ai routines list): `trig_018idvvDRUEuEhQnkZr7n8dq` (daily doctor, 07:17 Asia/Jerusalem, writes `ops/DAILY-<date>.md` on `cloud/daily-doctor`), `trig_012zeAAekNJDHHKBK7TkMRyf` (keeper, every 3 hours from 09:08Z). The first keeper fire is 09:08Z; it does nothing while any `cloud/*` branch was pushed in the last 90 minutes.

The maintainer's laptop access is limited, so work runs as short loops in the cloud session. One iteration is one bounded block; the state lives in git, never in the conversation, because a container restart kills running jobs (it did twice on the night of 12-01).

**Each iteration, in this order:**
1. `git fetch`, check out the branch named in `ops/NIGHT-STATE.md` under "Next block"; read that block's definition (below and `ops/ENGINEERING-BAR.md`). Take only that block.
2. Characterisation tests first, then the change. At most 300 changed lines and 8 files per commit. Interface (tool schemas, `--help`) frozen: `tests/hardening/test_interface_freeze.py` must pass. Offline tests only.
3. Before the commit: `ruff check src tests`, `ruff format --check src tests`, the touched tests, `python scripts/gates.py check`. Every 3rd iteration, and before the final summary: the full suite on Python 3.11 (`venv311`), about 4 minutes.
4. Write the result into `ops/STATUS.md` with the command and its output and **what was not verified**; update `ops/NIGHT-STATE.md` ("Done", "Next block", the exact command to resume); commit; push the branch.
5. A block that runs past 40 minutes is stopped, written down as unfinished, and not stretched.

**Stop the loop (end the turn without scheduling another) when:** a blocker appears (write it to STATUS); the list below is done; a test that passed before fails and the cause is not understood within one iteration; any step would need the maintainer's laptop, a paid API, a merge, a tag, a pull request, or a message to anyone; or the 5-hour or weekly usage window is near its limit (the assistant cannot read it: stop after 4 iterations in a row and report, the maintainer restarts the loop).

**Order of blocks today:** H3 (security-module tests, from the coverage report) → H13 (workflows) → H17 (evidence rebuild) → H15 (CODEOWNERS and PR template) → start of the security pack (step 6, due 12-09). Retrieval, ranking and parsing changes stop on 2026-12-08 18:00; none are planned.

**What needs the maintainer's laptop (one window, about 15 minutes):** the Lift `check` on his Mac (recipe in `bench/README.md`, three `check` commands, one question each), the Codex review of `cloud/09-night..cloud/17-quantization`, and the FinanceBench real-model result from his overnight run if it finished. Nothing in the loop waits for these.
