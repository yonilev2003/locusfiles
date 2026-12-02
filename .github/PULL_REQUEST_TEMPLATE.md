Thank you for the pull request. Locus is not accepting outside code yet (see CONTRIBUTING.md): a contributor
agreement is being prepared, and until it exists pull requests are closed without being merged. Please open an issue
describing the problem or idea instead. If you already wrote a patch, keep it; I will ask you to re-submit it once the
agreement is live.

---

Checklist for a change by the maintainer or an agent working on a `cloud/*` branch. Tick what is true, and write what
is not under "Not verified".

- [ ] Tests: `pytest -q` passes offline (deterministic test embedder, no paid API call), and a new behaviour has a test.
- [ ] Lint: `ruff check src tests` and `ruff format --check src tests` pass.
- [ ] Gates: `python scripts/gates.py check` passes. `gates/baseline.json` is unchanged, or the change says why and updates the hash in `ci.yml` in the same commit.
- [ ] Interface snapshot: `tests/hardening/test_interface_freeze.py` passes. No tool schema or `--help` text changed, unless that is the point of this change and the snapshot was updated on purpose.
- [ ] Public-safe text: this repository is public. The change contains no private paths, personal data, secrets or references to private planning, and makes no claim that is not backed by a test or a measured result.
- [ ] No private data: no real user files, indexes or logs, and no real names or e-mail addresses in fixtures.
- [ ] Size: at most 300 changed lines and 8 files per commit.

### What was NOT verified

<!-- Be specific: what you did not run, what runs only in CI, what needs another operating system or a paid service. -->
