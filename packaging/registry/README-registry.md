# Listing `locusfiles` in the official MCP Registry (prepared 2026-12-06; nothing here has been run)

Docs used (fetched 2026-12-06):
- Quickstart: https://modelcontextprotocol.io/registry/quickstart
- Package types / PyPI verification: https://modelcontextprotocol.io/registry/package-types.md
- Schema in force: https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json (JSON Schema draft-07)

## Key finding: no new PyPI release is needed
The PyPI page for `locusfiles` 0.2.0 (uploaded 2026-12-05) ALREADY contains the line
`<!-- mcp-name: io.github.yonilev2003/locusfiles -->` (checked via https://pypi.org/pypi/locusfiles/0.2.0/json).
It comes from `docs/package/README.md` (pyproject `readme`). So `version: 0.2.0` in server.json is correct and
steps for README edit / version bump / upload are only needed if you want a different version. The repo-root
`README.md` is not the PyPI README and needs no marker. Snippet if ever needed: `readme-marker-snippet.md`
(must sit on its own line or in an HTML comment, never glued to a trailing period).

## Files
- `server.json` (this folder): identical to the repo-root `server.json`; validated against the 2025-12-11 schema, 0 errors.
  Name `io.github.yonilev2003/locusfiles` (GitHub auth requires the `io.github.<github-user>/` prefix; must equal the README marker).
  Description is 91 characters (limit 100). Package: pypi / `locusfiles` / 0.2.0 / stdio; `runtimeHint: uvx`.
- Command: pyproject defines console scripts `locus` and `locusfiles` (same entry `locus.cli:main`); the alias
  `locusfiles` exists so `uvx locusfiles serve` works. `packageArguments` passes `serve`.
- Extras: the registry has NO field for extras in `identifier`. The `[local]` extra (fastembed) is approximated with
  `runtimeArguments: --with fastembed>=0.9,<1` (uvx flag). If a client ignores runtimeArguments, `uvx locusfiles serve` runs
  without fastembed and falls back to whatever LOCUS_EMBEDDER can do (UNVERIFIED behaviour; test it).

## Founder steps (ALL FOUNDER-ONLY; agents must not run them)
1. FOUNDER-ONLY: Confirm the marker is live: `curl -s https://pypi.org/pypi/locusfiles/0.2.0/json | grep -o 'mcp-name: [^ ]*'`.
   If present (expected), skip steps 2-3.
2. FOUNDER-ONLY (only if absent / new version wanted): add the line from `readme-marker-snippet.md` to `docs/package/README.md`.
3. FOUNDER-ONLY (same condition): bump `__version__` in `src/locus/__init__.py` to X.Y.Z, build, upload to PyPI; set both
   `version` fields in server.json to X.Y.Z. The registry checks the published PyPI description, so upload comes first.
4. FOUNDER-ONLY: install the publisher: `brew install mcp-publisher` (or the release tarball from
   https://github.com/modelcontextprotocol/registry/releases/latest).
5. FOUNDER-ONLY: from `packaging/registry/`: `mcp-publisher validate` (checks server.json without publishing).
6. FOUNDER-ONLY: `mcp-publisher login github` (device code at https://github.com/login/device, as account yonilev2003).
7. FOUNDER-ONLY: `mcp-publisher publish`.
8. FOUNDER-ONLY: verify: `curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.yonilev2003/locusfiles"`.

## Unverified
- `mcp-publisher validate` / publish were not run; server-side checks may differ from the local schema check.
- Whether the registry or downstream clients honour `--with` in runtimeArguments for uvx.
- Registry is in preview (breaking changes / data resets possible, per quickstart).
- Whether the GitHub repo is public and the account name case matches `yonilev2003` (namespace check is against GitHub login).
- The "title" field "Locus": public name is IP-009 preliminary RED per AGENTS.md; consider whether to list under it.
- A version already published to the registry cannot be re-published with the same version string (assumption; check docs).
