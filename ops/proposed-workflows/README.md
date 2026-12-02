# Proposed workflows (not active)

Files here are not run by GitHub. They are the parts of engineering-bar item H13 that need an action whose full
commit SHA this repository does not already contain, and the rules say a SHA is never guessed. Each file marks the
missing pins as `RESOLVE_SHA_BEFORE_USE`; the line also carries the major version the SHA should belong to.

## What must be resolved before a file is moved to `.github/workflows/`

| File | Action | Version in the comment | Pin to resolve |
|---|---|---|---|
| `codeql.yml` | `github/codeql-action/init` and `github/codeql-action/analyze` | v3 | one commit SHA of github/codeql-action (the same SHA serves init, analyze and upload-sarif) |
| `scorecard.yml` | `ossf/scorecard-action` | v2 | its release commit SHA |
| `scorecard.yml` | `github/codeql-action/upload-sarif` | v3 | the same SHA as in `codeql.yml` |
| `dependency-review.yml` | `actions/dependency-review-action` | v4 | its release commit SHA |

`actions/checkout` and `actions/upload-artifact` in these files already use the SHAs found in the active workflows.

To resolve a SHA, look up the tag in the action's own repository (a release tag can point at an annotated tag object:
use the commit it points to), write the SHA and keep the version in the trailing comment. Dependabot
(`.github/dependabot.yml`, `github-actions` ecosystem) keeps pinned SHAs current afterwards.

## Before moving a file

1. Replace every `RESOLVE_SHA_BEFORE_USE`.
2. Check the YAML parses (`python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" FILE`) and, if installed, run `actionlint`.
3. `tests/test_ci_timeouts.py` requires `timeout-minutes` on every job; these files have it.

## What is not known

None of these workflows has run. Open questions to settle on the first run: whether `dependency-review-action`
accepts `base-ref` and `head-ref` outside a pull-request event as written; whether CodeQL `build-mode: none` is
accepted for this repository's Python; whether `ossf/scorecard-action` runs at all on a push to a `cloud/*` branch (not
confirmed; the file gates `publish_results` on `main`, and the action may refuse or score nothing on another branch).
If it does not, drop `cloud/**` from that file's push trigger and keep the schedule and `main`.
Code scanning and the dependency graph are repository settings the maintainer controls.
