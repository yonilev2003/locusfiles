# Windows tests in CI

This page says which Windows test results can block a merge, which cannot, why the second group exists, and how to
run either group yourself. It is about the repository's own test suite. What has and has not been tried on Windows by
hand is in the README (Limits) and in the full guide ([Does it work on Windows or Linux?](guide.md#does-it-work-on-windows-or-linux)).

## What runs where

| Job or workflow | Runs on | Files | Blocks a merge? |
|---|---|---|---|
| `test` in `ci.yml` | Linux, Python 3.11 | every test file | yes |
| `test-windows-core` in `ci.yml` | `windows-latest`, Python 3.11 | every `tests/test_*.py` that is **not** on the list below | yes |
| `windows-known-failures.yml` | `windows-latest`, Python 3.11, every night at 03:41 UTC and on demand | the files on the list below | no |

The list is `.github/windows-known-failing.txt`: the test files that had at least one failing test on Windows, one
path per line. It is the only list. `test-windows-core` runs everything else, so a new test file is gated on Windows
from its first run unless someone puts it on the list on purpose. Taking a file off the list, in the change that makes
it pass on Windows, moves it into the gated job. `tests/test_windows_ci_split.py` checks on Linux that every entry is a
real file, that the list is sorted, and that neither workflow can hide a failure (`|| true`, a `continue-on-error` on
the blocking job or on a step).

The advisory workflow is allowed to fail at the job level (`continue-on-error: true`, as the user-journey workflow
does). That keeps the workflow run green and the job's own result red, and nothing requires it. Every run uploads an
artifact with the failing test ids (`failing-tests.txt`), the pytest log and the JUnit file, and writes the last pytest
line into the run summary. To see the nightly run itself go red instead, remove the `continue-on-error` line and the
assertion on it in `tests/test_windows_ci_split.py`, which keeps the two in step.

`test-windows-core` replaces the older `test-windows` job, which ran every file on Windows and was allowed to fail.
Between them the two Windows workflows still run every test file once, so no file lost its Windows coverage. What
changed is which result is allowed to fail: only the files on the list.

The trade: a test that passes today but sits in one of the listed files is not gated until its file comes off the list.

## After the fixes: one run each, 2026-12-12

The Windows fixes (product and test) were measured together on a throwaway measurement branch at commit `0ca7ed8`,
whose Windows code and tests are those of release 0.2.3. Added on the release branch after it, and so not part of
these runs: one diagnostic assertion message, the tests for the two site domains, the version bump to 0.2.3, the switch
of the default hosted address to `https://locusfiles.tech` and a test of the README tag pins. Each Windows job ran
**once**:

| Job | Run | Files | Result (the job's own pytest line) |
|---|---|---|---|
| `test-windows-core` (`ci.yml`) | 49028061205 | every file not on the list | `1001 passed, 30 skipped` |
| `known failures (advisory)` (`windows-known-failures.yml`) | 49027458158 | the 30 listed files | `1027 passed, 50 skipped` |
| Both | | | 2,028 passed, 0 failed, 0 errors |

What did not run on Windows: 296 tests. 79 were skipped one by one (symlinks that need a privilege on Windows 22, the
POSIX-only shared embedding helper 20, `time.tzset()` 12, POSIX permission bits and file modes 11, named pipes 8,
macOS-only tools 3, ONNX Runtime checks that need the `local` extra or a newer build 2, `SIGINT` to a child 1). One
whole file, `tests/test_search_time_filter_dst.py`, is skipped at module level because Windows has no `time.tzset()`;
pytest counts it as one skip and it holds 217 tests. 80 skips in the two pytest lines = 79 + that one.

How far this goes: one run of each job, on GitHub's `windows-latest` image with Python 3.11 and the `hash` test
embedder, not on a person's machine. The `locus watch` timing test passed in 3 of 8 earlier logs before its fix and
passed in this run; one run does not show it is no longer flaky. The list in `.github/windows-known-failing.txt` was
**not** shortened after this run: its files still run only in the advisory workflow, and moving them into the gated job
is a separate decision for the maintainer.

## Before the fixes: the numbers, and how far to trust them

These come from one CI run and a triage of its log, before the fixes above.

| What | Value | Where it comes from |
|---|---|---|
| Run | CI run 48544421528, 2026-12-10, commit `1dd8d88`, job `test-windows`, Windows Server 2025 image, Python 3.11.9 | recorded by GitHub |
| Result | `211 failed, 1757 passed, 43 skipped, 27 errors in 510.87s` | **measured** (the job's own pytest line) |
| Unique failing tests | 238 (211 failed + 27 errors, all at setup; no test both failed and errored) of 2,038 collected, 11.7% | rebuilt from the `FAILURES` and `ERRORS` sections of that log; each one matched to a real test function |
| Files with a failing test | 30 of 106 | same rebuild; this is the list |
| Files with none | 76 | same rebuild; these are what `test-windows-core` runs |
| Cause of each failure | grouped below | read from the exception text. 149 of the 238 are **confirmed** by text in the log; 89 are **inferred** (same fixture or pattern as a confirmed one, but the log shows only a test's first failing assertion) |

A failing test shows only its first failing assertion. Fixing a group can therefore reveal a different failure behind
it. The groups most likely to do so are the setup tests (`test_clients.py`) and the policy-file tests.

The table is a snapshot of that run at commit `1dd8d88`, in the present tense. The current state is the artifact of the
latest nightly run of the advisory workflow (`failing-tests.txt`), not this table.

| Group | Tests | Cause | Test or product |
|---|---:|---|---|
| `locus setup` tests | 92 | the tests pin the platform to macOS and pass a real Windows path as `--command`, which setup rightly refuses; two more hard-code `/usr/local/bin/locus` | test |
| Hard-coded `/` in assertions | 27 | `startswith("/")`, `rsplit("/")`, a `"- /"` filter, an answer key with forward slashes | test |
| Shared embedding helper | 21 | the helper is POSIX-only by design (`fcntl` and an AF_UNIX socket); the tests also hard-code `/tmp` and `os.getuid` | test (POSIX-only feature) |
| Line endings | 17 | `write_text` turns `\n` into `\r\n`; the parser returns a text file as it is | test |
| Windows path in a TOML string | 17 | a path inside a double-quoted TOML string is not valid TOML (`\U` starts an escape) | test |
| `time.tzset()` | 12 | the fixture switches the process time zone; Windows has no `tzset` | test (POSIX-only) |
| Invented POSIX paths | 11 | `/data/root1/...` fed to the store and the lexical index, which split on `os.sep` | test |
| `os.fchmod` | 9 | called without a guard in the remote audit log | product |
| Fake home with `HOME` only | 7 | Windows reads `USERPROFILE` | test |
| Policy file refuses a drive path | 7 | only `~/` and `/` are accepted | product |
| `locus tidy` execute | 6 | `ctypes.CDLL(None)` raises `TypeError` on Windows | product (no command or tool calls it yet) |
| POSIX permission bits | 4 | `chmod(0)` and `0o600` assumed | test (POSIX-only) |
| Printed re-run hints | 3 | quoted for a POSIX shell | product (minor) |
| One microsecond freshness budget | 2 | a timing assumption; the Windows clock tick is about 15 ms | unknown, probably test |
| Hebrew written with the default code page | 1 | cp1252 cannot encode it | test |
| Checkout with CRLF | 1 | the runner turns the demo vault's line endings into CRLF | environment, and test |
| `locus watch` event timing | 1 | passed in 3 of 8 logs and failed in 5 | unknown (flaky) |

## Run the same thing yourself

From the repository root, with `pip install -e ".[dev]"` and `LOCUS_EMBEDDER=hash` set.

The gated files (macOS, Linux, or Git Bash on Windows; this is the command the CI job runs):

```bash
files=$(printf '%s\n' tests/test_*.py | awk '
  FILENAME == ARGV[1] { if ($0 !~ /^[[:space:]]*(#|$)/) { sub(/\r$/, ""); skip[$0] = 1 } next }
  !($0 in skip)
' .github/windows-known-failing.txt -)
pytest -q -rs $files
```

The listed files, with the failing ids in the short summary (what the advisory workflow runs):

```bash
files=$(awk '!/^[[:space:]]*(#|$)/ { sub(/\r$/, ""); print }' .github/windows-known-failing.txt)
pytest -q -rfEs $files
```

On Linux both commands pass (checked); macOS is expected to match. On Windows, in the one run each of 2026-12-12
described above, both passed.

To work on one file: run it alone on a Windows machine, fix it, run the gated command, and remove its line from
`.github/windows-known-failing.txt` in the same change. Do not skip or delete a test to move a file. A test that cannot
work on Windows by design (the shared embedding helper, `time.tzset`, POSIX permission bits) is marked with
`pytest.mark.skipif(sys.platform == "win32", reason=...)` and a reason that says why, as the suite already does.
