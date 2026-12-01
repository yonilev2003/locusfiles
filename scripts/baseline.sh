#!/usr/bin/env bash
# Baseline of a clean checkout: environment, install, model download, tests, coverage, lint, wall-clock.
#
#   scripts/baseline.sh                 # creates .venv, installs ".[dev,local]", runs everything
#
# Idempotent: a second run reuses the venv and the model cache; pip finds nothing to do. Ends with one
# summary block (look for "BASELINE SUMMARY"). The exit code is 0 only if the tests and `ruff check` pass.
#
# Environment variables (all optional):
#   PYTHON                 interpreter used to create the venv (default: python3)
#   BASELINE_VENV          the virtual environment (default: <repo>/.venv; keep that name if you keep it in the repo)
#   BASELINE_DIR           where the logs go (default: <repo>/.baseline, which ignores itself)
#   BASELINE_EXTRAS        pip extras to install (default: dev,local)
#   BASELINE_MODEL_CHECK   1 (default): try to load the default local embedding model, 0: skip the check
#   BASELINE_COVERAGE      auto (default): measure when the `coverage` module is importable in the venv;
#                          1: pip install coverage first; 0: never
#   BASELINE_PYTEST_ARGS   extra pytest arguments
#
# The tests use the deterministic test embedder and never need the network. The network checks only
# report what is reachable; a blocked host never makes the offline tests fail.

set -u -o pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2

PYTHON="${PYTHON:-python3}"
OUT="${BASELINE_DIR:-$ROOT/.baseline}"
EXTRAS="${BASELINE_EXTRAS:-dev,local}"
MODEL_CHECK="${BASELINE_MODEL_CHECK:-1}"
COVERAGE_MODE="${BASELINE_COVERAGE:-auto}"
VENV="${BASELINE_VENV:-$ROOT/.venv}"  # must be named .venv inside the repo: tests/test_licence.py skips only that name
mkdir -p "$OUT"
[ -e "$OUT/.gitignore" ] || printf '*\n' >"$OUT/.gitignore"  # the output directory ignores itself
START=$SECONDS

say() { printf '%s\n' "$*" >&2; }

# ---- environment -------------------------------------------------------------------------------
PY_VERSION="$("$PYTHON" -c 'import platform; print(platform.python_version())' 2>/dev/null || echo unknown)"
PLATFORM="$("$PYTHON" -c 'import platform; print(platform.platform())' 2>/dev/null || echo unknown)"
CPUS="$("$PYTHON" -c 'import os; print(os.cpu_count())' 2>/dev/null || echo unknown)"
GIT_COMMIT="$(git rev-parse --short=12 HEAD 2>/dev/null || echo unknown)"
GIT_DIRTY="$(git status --porcelain 2>/dev/null | grep -v '^?? \.baseline/' | wc -l | tr -d ' ')"

# ---- host reachability (any HTTP answer counts as reachable; a refused tunnel or no route does not) ----
HOSTS="pypi.org files.pythonhosted.org huggingface.co"
HOST_REPORT=""
BLOCKED_HOSTS=""
probe_hosts() {
  "$PYTHON" - "$HOSTS" <<'PY'
import sys, urllib.request, urllib.error
for host in sys.argv[1].split():
    try:
        urllib.request.urlopen(f"https://{host}/", timeout=15).close()
        state = "reachable"
    except urllib.error.HTTPError as exc:  # the server answered, so the host is reachable
        state = f"reachable (HTTP {exc.code})"
    except Exception as exc:  # tunnel refused, DNS failure, timeout
        state = f"BLOCKED ({type(exc).__name__}: {str(exc)[:90]})"
    print(f"{host}\t{state}")
PY
}
say "[1/6] probing hosts"
HOST_REPORT="$(probe_hosts)"
BLOCKED_HOSTS="$(printf '%s\n' "$HOST_REPORT" | awk -F'\t' '$2 ~ /^BLOCKED/ {printf "%s ", $1}')"

# ---- install -----------------------------------------------------------------------------------
say "[2/6] installing .[${EXTRAS}] into $VENV"
INSTALL_STATE="ok"
if [ ! -x "$VENV/bin/python" ]; then
  "$PYTHON" -m venv "$VENV" >"$OUT/venv.log" 2>&1 || INSTALL_STATE="FAILED (venv, see $OUT/venv.log)"
fi
if [ "$INSTALL_STATE" = "ok" ]; then
  "$VENV/bin/python" -m pip install --disable-pip-version-check -e ".[${EXTRAS}]" >"$OUT/install.log" 2>&1 \
    || INSTALL_STATE="FAILED (pip, see $OUT/install.log)"
fi
if [ "$INSTALL_STATE" != "ok" ]; then
  # Offline subset: fall back to whatever interpreter already has the dependencies, if it does.
  if "$PYTHON" -c 'import pytest, locus' >/dev/null 2>&1; then
    VPY="$PYTHON"; INSTALL_STATE="$INSTALL_STATE; using $PYTHON with its existing packages"
  else
    VPY=""
  fi
else
  VPY="$VENV/bin/python"
fi

# ---- default local embedding model --------------------------------------------------------------
say "[3/6] default embedding model"
MODEL_STATE="not checked (BASELINE_MODEL_CHECK=0)"
if [ -n "$VPY" ] && [ "$MODEL_CHECK" = "1" ]; then
  MODEL_STATE="$(timeout 300 "$VPY" - 2>"$OUT/model.log" <<'PY'
import sys
try:
    from locus.config import DEFAULT_LOCAL_MODEL
    from locus.ingest.embedder import LocalEmbedder
    model = DEFAULT_LOCAL_MODEL
    dim = len(LocalEmbedder(model).embed_query("hello"))
    print(f"loaded {model} (dim {dim})")
except Exception as exc:
    first = (str(exc).splitlines() or [type(exc).__name__])[0]
    print(f"NOT AVAILABLE ({type(exc).__name__}: {first[:160]})")
PY
  )"
  [ -n "$MODEL_STATE" ] || MODEL_STATE="NOT AVAILABLE (check timed out after 300 s, see $OUT/model.log)"
fi
# Hosts named in the failure log, for the report.
MODEL_HOSTS="$(grep -ohE '(huggingface\.co|cdn-lfs[a-z0-9.-]*|cas-bridge[a-z0-9.-]*|hf\.co)' "$OUT/model.log" 2>/dev/null | sort -u | tr '\n' ' ')"

# ---- tests (with coverage when available) ---------------------------------------------------------
say "[4/6] tests"
TESTS_LINE="not run"; PASSED=0; FAILED=0; SKIPPED=0; ERRORS=0; DESELECTED=0; TEST_RC=99
COV_STATE="not measured (coverage not installed; pip install coverage or BASELINE_COVERAGE=1)"
SKIP_REASONS=""
if [ -n "$VPY" ]; then
  if [ "$COVERAGE_MODE" = "1" ]; then
    "$VPY" -m pip install --disable-pip-version-check coverage >"$OUT/coverage-install.log" 2>&1 || true
  fi
  USE_COV=0
  if [ "$COVERAGE_MODE" != "0" ] && "$VPY" -c 'import coverage' >/dev/null 2>&1; then USE_COV=1; fi
  # HF_HUB_OFFLINE: a test that wrongly needs the model fails at once instead of retrying a blocked host.
  # shellcheck disable=SC2086
  if [ "$USE_COV" = "1" ]; then
    rm -f "$OUT/.coverage"
    COVERAGE_FILE="$OUT/.coverage" HF_HUB_OFFLINE=1 "$VPY" -m coverage run --branch --source=src/locus \
      -m pytest -q -rs -p no:cacheprovider ${BASELINE_PYTEST_ARGS:-} >"$OUT/pytest.log" 2>&1
  else
    HF_HUB_OFFLINE=1 "$VPY" -m pytest -q -rs -p no:cacheprovider ${BASELINE_PYTEST_ARGS:-} >"$OUT/pytest.log" 2>&1
  fi
  TEST_RC=$?
  TESTS_LINE="$(grep -E '^(=+ )?[0-9]+ (passed|failed|skipped|error|deselected)|^(=+ )?no tests ran' "$OUT/pytest.log" | tail -1)"
  count() { printf '%s\n' "$TESTS_LINE" | grep -oE "[0-9]+ $1" | head -1 | grep -oE '^[0-9]+' || echo 0; }
  PASSED="$(count passed)"; FAILED="$(count failed)"; SKIPPED="$(count skipped)"; ERRORS="$(count 'errors?')"
  DESELECTED="$(count deselected)"
  SKIP_REASONS="$(grep -E '^SKIPPED' "$OUT/pytest.log" | sed -E 's/^SKIPPED \[([0-9]+)\] /\1x /' | sort | head -12)"
  if [ "$USE_COV" = "1" ]; then
    COVERAGE_FILE="$OUT/.coverage" "$VPY" -m coverage json -q -o "$OUT/coverage.json" >/dev/null 2>&1
    COV_STATE="$("$VPY" - "$OUT/coverage.json" 2>/dev/null <<'PY' || echo "coverage report failed"
import json, sys
t = json.load(open(sys.argv[1]))["totals"]
ln, br = t["covered_lines"], t["num_statements"]
bc, bn = t.get("covered_branches", 0), t.get("num_branches", 0)
print(f"lines {ln}/{br} = {100*ln/br:.2f}%; branches {bc}/{bn} = {100*bc/bn if bn else 0:.2f}%")
PY
)"
  fi
fi

# ---- ruff -----------------------------------------------------------------------------------------
say "[5/6] ruff"
RUFF_STATE="not run (no interpreter)"; RUFF_FMT="not run"; RUFF_RC=99; RUFF_VERSION="unknown"
if [ -n "$VPY" ] && "$VPY" -m ruff --version >/dev/null 2>&1; then
  RUFF_VERSION="$("$VPY" -m ruff --version | awk '{print $2}')"
  "$VPY" -m ruff check src tests >"$OUT/ruff.log" 2>&1; RUFF_RC=$?
  if [ "$RUFF_RC" = "0" ]; then RUFF_STATE="PASS (ruff check src tests)"; else
    RUFF_STATE="FAIL: $(grep -E '^Found [0-9]+ error' "$OUT/ruff.log" | tail -1) (see $OUT/ruff.log)"; fi
  if "$VPY" -m ruff format --check src tests >"$OUT/ruff-format.log" 2>&1; then RUFF_FMT="PASS"; else
    RUFF_FMT="FAIL: $(tail -1 "$OUT/ruff-format.log")"; fi
fi

# ---- summary ---------------------------------------------------------------------------------------
say "[6/6] summary"
ELAPSED=$((SECONDS - START))
{
  echo
  echo "=================== BASELINE SUMMARY ==================="
  echo "commit:        $GIT_COMMIT (uncommitted changes outside .baseline/: $GIT_DIRTY)"
  echo "python:        $PY_VERSION on $PLATFORM, $CPUS CPUs"
  echo "install:       .[${EXTRAS}] -> $INSTALL_STATE"
  echo "hosts:         $(printf '%s' "$HOST_REPORT" | tr '\t\n' ' ;' | sed 's/;/; /g')"
  echo "blocked hosts: ${BLOCKED_HOSTS:-none}"
  echo "model:         $MODEL_STATE${MODEL_HOSTS:+ [hosts named in the error: $MODEL_HOSTS]}"
  echo "tests:         passed=$PASSED failed=$FAILED skipped=$SKIPPED errors=$ERRORS deselected=$DESELECTED (pytest exit $TEST_RC)"
  if [ -n "$SKIP_REASONS" ]; then printf '%s\n' "$SKIP_REASONS" | sed 's/^/  skipped: /'; fi
  echo "coverage:      $COV_STATE"
  echo "ruff $RUFF_VERSION:     check: $RUFF_STATE; format --check: $RUFF_FMT"
  echo "wall-clock:    ${ELAPSED} s"
  echo "========================================================"
} | tee "$OUT/summary.txt"

if [ "$TEST_RC" = "0" ] && [ "$RUFF_RC" = "0" ]; then exit 0; fi
exit 1
