# Agent notes

Locus is a local MCP server: you choose folders, and your AI assistant can search them and retrieve passages with references to the original files. This file is read by coding agents (Claude Code, Codex) that work on this repository.

## Read first

1. `ops/STATUS.md`: the current state. Update it after every step: counts with intervals, and what was NOT verified.
2. `ops/CLOUD-GOAL.md`: the ordered goal list and the stop rules.
3. `bench/README.md`: benchmark definitions and the rules for question sets.

## Rules

- Work only on branches named `cloud/*`. Never merge, tag, publish to PyPI, open pull requests, post or message anyone.
- No `Co-Authored-By` and no "Generated with" lines in commits.
- Public-safe text only: this repository is public. No private paths, personal data, or references to private planning.
- Tests are offline and never call a paid API. Use the deterministic test embedder in tests.
- Report numbers as counts with intervals (Wilson 95% for proportions). Never tune on a question set that is marked frozen.
- A change is at most 300 changed lines and 8 files. Do not change tool schemas or any `--help` text unless the task says so.
- If something blocks you (network, a model that cannot be downloaded, a failing baseline), write it to `ops/STATUS.md` and stop. Do not work around it by weakening a check.

## Commands

```bash
pip install -e ".[dev,local]"   # `local` brings the embedding runtime (about 530 MB installed)
pytest -q
ruff check src tests
```
