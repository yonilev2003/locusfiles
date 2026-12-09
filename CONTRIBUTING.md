# Contributing to Locus

Thank you for looking. Locus is early, open-source software under the Apache License 2.0 (`Apache-2.0`, see
[LICENSE](LICENSE)) from version 0.2.1, maintained by one person.

## Issues are welcome

The most useful things you can send:

- **Install problems.** Tell me your operating system, your MCP client (Claude Code, Claude Desktop, Cursor or
  other), how you installed Locus and which Locus version (`locus --version`, or the `locus_diagnose_connection` tool). Paste the exact error text and the output of `locus doctor`. Please remove
  personal file names and paths before pasting.
- **Wrong or missing answers.** Say what you asked, which file you expected, and which file Locus returned. Do not
  paste private document contents; describe them, or use the demo folder in `tests/fixtures/demo-vault`.
- **Ideas.** One idea per issue. There is no promise to build it, and some ideas will be declined to keep the
  project small.

Security problems: do not open a public issue. Follow [SECURITY.md](SECURITY.md).

Please be kind. This is a one-person project and replies can take a day or two.

## Pull requests

Pull requests are welcome. Keep each one small and about one thing; for anything larger than a fix, open an issue
first so we can agree on the approach before you spend time on it. There is no promise to merge, and some changes
will be declined to keep the project small.

Before you open one, run the offline checks (they never call a paid API):

```bash
pip install -e ".[dev,local]"
pytest -q
ruff check src tests
ruff format --check src tests
```

[AGENTS.md](AGENTS.md) lists the rules the tests enforce (every result carries a path and a chunk number, reads stay
inside the index, nothing but the MCP protocol on stdout in `locus serve`, and the rest).

## How contributions are licensed

Inbound = outbound: a contribution you submit is licensed under the Apache License 2.0, the same licence as the
project, as section 5 of the licence says. There is no separate contributor agreement. Submit only work you have the
right to license that way, and say so in the pull request if any part of it comes from somewhere else.
