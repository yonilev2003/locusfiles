# Security pack: dependency evidence

| File | What it is |
|---|---|
| `pip-audit.md` | Every advisory found, explained (reachability, exposure, action). |
| `pip-audit-lock-1.json`, `pip-audit-lock-2.json`, `pip-audit-installed.json` | pip-audit's raw JSON output. |
| `sbom.cdx.json` | CycloneDX 1.5 SBOM of the whole lock: default install and every extra (174 components). Each component carries `locus:installed-with` (`default`, or the extras that pull it in) and its published licence. |
| `sbom-default.cdx.json` | The same, for the default install only (101 components). |
| `sbom-installed.cdx.json` | An independent SBOM of an installed `.[dev,local,relay]` environment (110 components), made from the installed metadata. |
| `licences.md`, `licences.json` | Licence inventory of every dependency and of the model weights; the raw per-package records. |
| `exceptions/chromadb.md` | The accepted-exception note that `.semgrep/locus.yml` refers to. |
| `check_chroma_embedded.py` | Re-runnable check that the embedded Chroma client opens no TCP/UDP socket and that `trust_remote_code` is absent from the installed chromadb package and from `src/` (Linux). |
| `build_inventory.py` | Derives the pin files, the enriched SBOM and the licence table from `uv.lock` (standard library only). |

The files were produced on 2026-12-02 from `uv.lock` as committed. The advisory data is live, so
`pip-audit.md` is a statement about that day; re-run the commands to refresh it.

**Regeneration was tested end to end** (2026-12-02, in a fresh copy of the committed tree, with the tool versions
below): every command in the next section was run in order. `licences.md` and `licences.json` came out
byte-identical. The five other generated files (the three SBOMs, `pip-audit-lock-1.json`,
`pip-audit-installed.json`) differ from the committed ones only in the SBOM `serialNumber` and `metadata.timestamp`
and in the order of the `aliases` list of each advisory (pip-audit builds it from a set); with those normalised, all
five are equal as parsed JSON. `pip-audit-lock-2.json` came out identical. Not tested: a different platform or
Python minor version, or any later date (advisory and PyPI data are live).

## Versions used

`pip-audit` 2.10.1, `cyclonedx-bom` 9.0.2 (`cyclonedx-py`; `cyclonedx-python-lib` 11.14.0 with its JSON-schema
validation extra), `pip-licenses` 6.0.0, `uv` 0.11.32, Python 3.11.18 for the installed environment and 3.13 for
`build_inventory.py` (any 3.11+ works). Install the tools into a throwaway environment, not into the repository:

```bash
SEC=$(mktemp -d)                       # any scratch directory outside the repository
python3.11 -m venv $SEC/tools
$SEC/tools/bin/pip install pip-audit==2.10.1 cyclonedx-bom==9.0.2 pip-licenses==6.0.0 "cyclonedx-python-lib[json-validation]==11.14.0"
```

## Regenerating, step by step (run from the repository root)

```bash
SEC=${SEC:?set SEC as in the install step}
T=$SEC/tools/bin
W=$SEC/work && mkdir -p $W

# 1. Audit the lock. Two pin files, because uv.lock holds numpy, scipy and networkx twice.
python3 docs/security/build_inventory.py pins $W
$T/pip-audit -r $W/lock-pins-1.txt --no-deps --disable-pip -f json -o docs/security/pip-audit-lock-1.json   # exit 1 while advisories exist
$T/pip-audit -r $W/lock-pins-2.txt --no-deps --disable-pip -f json -o docs/security/pip-audit-lock-2.json

# 2. Audit an installed environment (the lock's exact versions, Python 3.11).
UV_PROJECT_ENVIRONMENT=$W/installed uv sync --frozen --python 3.11 --extra dev --extra local --extra relay
$T/pip-audit --path $W/installed/lib/python3.11/site-packages -f json -o docs/security/pip-audit-installed.json

# 3. SBOMs. The lock-derived ones come from uv, then build_inventory.py adds licences and `locus:installed-with`.
uv export --frozen --format cyclonedx1.5 --all-extras -o $W/everything.json
uv export --frozen --format cyclonedx1.5 --no-emit-project -o $W/default.json
python3 docs/security/build_inventory.py sbom $W/everything.json docs/security/sbom.cdx.json
python3 docs/security/build_inventory.py sbom $W/default.json docs/security/sbom-default.cdx.json
$T/cyclonedx-py environment --sv 1.5 --of JSON --pyproject pyproject.toml --mc-type application --validate \
  -o docs/security/sbom-installed.cdx.json $W/installed/bin/python
python3 docs/security/build_inventory.py compact docs/security/sbom-installed.cdx.json   # one line, like the others

# 4. Licence table (one PyPI JSON request per package version; rewrites the block between the markers in licences.md
#    and licences.json). The hand-written parts of licences.md (model weights, summary) are not touched.
python3 docs/security/build_inventory.py tables
$T/pip-licenses --python $W/installed/bin/python --from=mixed --format=csv     # cross-check on the installed set
```

The generated JSON files (SBOMs, `licences.json`) are written on one line each, so a regeneration is one changed
line per file in a diff, not thousands; use `python3 -m json.tool FILE` to read one. The pip-audit commands exit 1 when they find anything; that is the expected result today. The SBOM files carry a
timestamp, so they differ between runs even when nothing else changed.

## The reachability check

```bash
$W/installed/bin/python docs/security/check_chroma_embedded.py   # exit 0 when all three checks pass
```

## Checks that were made on the results

- Every SBOM validates against the CycloneDX 1.5 JSON schema (`cyclonedx.validation.json.JsonStrictValidator`,
  `SchemaVersion.V1_5`).
- The 174 `name==version` pairs audited from the lock equal the 174 components of `sbom.cdx.json` (set equality).
- Every package in the installed environment (110 third-party) is a component of `sbom.cdx.json`.
- The default-install count agrees between two methods: 101 components from `uv export` and 101 packages tagged
  `default` by `build_inventory.py` from the lock's dependency edges.

## Limits

- Licence strings are what the packages publish, read by a script; the flags are text matches, not legal advice.
- The model-weight section of `licences.md` and the reachability analysis in `pip-audit.md` are written by hand
  from the code and the Hugging Face and GitHub advisory records as of the date above; they do not regenerate.
- Network needed: PyPI (pip-audit, licence lookups, wheel metadata), `raw.githubusercontent.com` (advisory
  records) and `huggingface.co` (model cards). `api.osv.dev` and the GitHub REST API for advisories and
  Dependabot alerts were refused in the session that produced these files.
