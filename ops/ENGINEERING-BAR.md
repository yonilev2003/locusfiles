# Engineering bar: nine items

One branch per item (`cloud/05-h<N>`). For each: characterisation tests first, then the fix, at most 300 changed lines and 8 files. Order: H1, H10, H2, H8, H9, H3, H13, H17, H15. An item is done when its acceptance check is shown, with the command and its output, in `ops/STATUS.md`.

| Item | Where | Acceptance check |
|---|---|---|
| H1 | `scripts/gates.py`, `gates/baseline.json`, a generator for a one-page change summary; no `src/` change | A deliberately bad patch (drop the `guard.read_refusal` call) and a deleted test each fail, and the failure names the gate. The baseline hash is printed. |
| H10 | `cli.py` help strings, `SECURITY.md`, `tests/test_public_claims.py` | Zero hits from the forbidden-phrase list in every `--help` text and every help article. Forbidden phrases: "your files never leave your machine"; "no telemetry" without a qualification; "open source"; "permission-aware"; "enterprise-grade"; "works with every". `locus serve --help` must not advertise claude.ai on the web or ChatGPT as supported clients. |
| H2 | `tests/hardening/test_interface_freeze.py` | A snapshot of every tool schema and every `--help` text; changing one character of a tool description fails the test. Take the snapshot after H10. |
| H8 | `service.py` `Engine.read_file` (about 10 lines) | The read path of the API and the CLI refuses a file whose current content matches a credential shape, exactly as `locus_read_file` in `mcp_server.py` does. A strict-xfail test written first now passes; the parity suite passes. |
| H9 | read functions in `mcp_server.py` and `service.py` | A file corrupted after indexing (for example a DOCX that is no longer a valid zip) gives a refusal text or `file_unreadable` in both doors. No traceback. |
| H3 | `tests/hardening/` for `restrictions`, `closed_folders`, `service` and the `mcp_server` read paths | Every uncovered security line in those modules runs under a test (list them from the coverage report first); the two known defects above are strict-xfail before their fixes; coverage floors rise accordingly. If a mutation tool is available, run a sample before and after and report both. |
| H13 | `.github/workflows/`, `.github/dependabot.yml` | A macOS test job, a job that installs from `uv.lock`, CodeQL, Scorecard, SBOM generation, dependency review, and `pip-audit` on the lock with an allowlist whose entries carry a reason and an expiry date, all running on a push to a `cloud/*` branch. If the push of workflow files is refused, put the exact files in `ops/proposed-workflows/` and say so. |
| H17 | `scripts/`, `docs/evidence/` | One command rebuilds every published number from a clean checkout into `docs/evidence/*.json`; run twice on a clean machine it gives the same numbers (same as B5 in `bench/README.md`). |
| H15 | `.github/CODEOWNERS`, a pull request template | Files only. The branch-protection setting is the maintainer's. |
