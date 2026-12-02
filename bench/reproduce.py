#!/usr/bin/env python3
"""B5: rebuild every benchmark number from a clean checkout and compare it with the committed tables.

    pip install -e ".[dev,local]"
    python bench/reproduce.py                  # about 25 minutes with the test embedder on 4 CPUs
    python bench/reproduce.py --quick          # B1 with 2 loads, B3 at 1,000 files only; for checking the machinery
    python bench/reproduce.py --embedder local # the product's model; needs huggingface.co, compares if a table exists

What it does: fetches and verifies the datasets (pinned digests), reruns B1, B3 and B4, redraws the Lift questions,
runs the offline tests of the kit, writes the fresh results to bench/data/repro/ and compares each number with the
committed file in bench/results/ under the tolerances below. Exit code 0 only if everything is within tolerance.
Timings are machine dependent and are shown, never compared. Lift's assistant arms cannot be rebuilt here: they need a
logged-in assistant.

Tolerances (they exist because the same saved index gives slightly different rankings from process to process; they
come from what was measured, they are not a statistical bound):
  B1 recall@1 and recall@5: 2.0 percentage points   (ParaShoot spread over 18 loads of 3 builds: 1.8; FinanceBench: 0.7)
  B1 MRR@5: 0.01                                    (ParaShoot MRR@5 over the same 18 loads: 0.2022 to 0.2145)
  B1 file counts, errors, truncations, questions: exact
  B3 file and chunk counts, corpus size: exact;  B3 index size on disk: 10%  (4 runs: 574.5 to 574.8 MB at 10,000 files)
  B3 known-item found: 5 percentage points          (4 runs: 86 to 90 of 200 at 1,000 files, 56 to 62 at 10,000)
  B4 pass/fail verdicts and the canaries: exact
  Lift drawn question ids: byte-identical
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RESULTS = HERE / "results"
FRESH = HERE / "data" / "repro"

RECALL_PP = 2.0
MRR_ABS = 0.01
DISK_REL = 0.10
KNOWN_ITEM_PP = 5.0


def row(name: str, committed, fresh, rule: str, ok: bool) -> dict:
    return {"name": name, "committed": committed, "fresh": fresh, "rule": rule, "ok": bool(ok)}


def exact(name: str, committed, fresh) -> dict:
    return row(name, committed, fresh, "exact", committed == fresh)


def within_pp(name: str, committed: float, fresh: float, pp: float) -> dict:
    return row(
        name, f"{committed:.4f}", f"{fresh:.4f}", f"within {pp} points", abs(committed - fresh) * 100 <= pp + 1e-9
    )


def compare_b1(committed: dict, fresh: dict) -> list[dict]:
    rows = []
    for ds in sorted(committed):
        c, f = committed[ds], fresh.get(ds)
        if f is None:
            rows.append(row(f"b1 {ds}", "present", "missing", "exact", False))
            continue
        for key in (
            "n_questions",
            "files_in_corpus",
            "files_indexed",
            "index_errors",
            "pdf_truncated",
            "files_not_indexed",
        ):
            rows.append(exact(f"b1 {ds} {key}", c[key], f[key]))
        for key in ("recall_at_1", "recall_at_5"):
            rows.append(within_pp(f"b1 {ds} {key}", c[key][0] / c[key][1], f[key][0] / f[key][1], RECALL_PP))
        rows.append(
            row(
                f"b1 {ds} mrr_at_5",
                f"{c['mrr_at_5']:.4f}",
                f"{f['mrr_at_5']:.4f}",
                f"within {MRR_ABS}",
                abs(c["mrr_at_5"] - f["mrr_at_5"]) <= MRR_ABS,
            )
        )
    return rows


def compare_b3(committed: dict, fresh: dict) -> list[dict]:
    rows = []
    fresh_rows = {r["n_files"]: r for r in fresh["rows"]}
    for c in committed["rows"]:
        n, f = c["n_files"], fresh_rows.get(c["n_files"])
        if f is None:
            continue  # a quick run does not measure every size
        for key in ("chunks", "corpus_mb"):
            rows.append(exact(f"b3 {n} {key}", c[key], f[key]))
        rel = abs(c["data_dir_mb"] - f["data_dir_mb"]) / c["data_dir_mb"]
        rows.append(
            row(f"b3 {n} data_dir_mb", c["data_dir_mb"], f["data_dir_mb"], f"within {DISK_REL:.0%}", rel <= DISK_REL)
        )
        (ck, cn), (fk, fn) = c["known_item_found_at_5"], f["known_item_found_at_5"]
        rows.append(within_pp(f"b3 {n} known_item_found_at_5", ck / cn, fk / fn, KNOWN_ITEM_PP))
        for key in ("index_seconds", "index_peak_rss_mb", "query_p50_ms", "query_p95_ms"):  # shown, never compared
            rows.append(row(f"b3 {n} {key}", c[key], f[key], "informational (machine dependent)", True))
    return rows


def compare_b4(committed: dict, fresh: dict) -> list[dict]:
    rows = [
        exact(
            "b4 canaries caught", committed["canaries"]["caught_as_expected"], fresh["canaries"]["caught_as_expected"]
        )
    ]
    for mode in ("python_guard", "network_namespace"):
        c, f = committed[mode], fresh[mode]
        rows.append(exact(f"b4 {mode} passed", c.get("passed", "skipped"), f.get("passed", "skipped")))
        rows.append(
            exact(
                f"b4 {mode} connection attempts",
                len(c.get("connection_attempts", [])),
                len(f.get("connection_attempts", [])),
            )
        )
    probe_c, probe_f = committed["local_embedder_without_its_model"], fresh["local_embedder_without_its_model"]
    offline = "model missing, HF_HUB_OFFLINE=1"
    rows.append(
        exact(
            "b4 local embedder tries nothing with HF_HUB_OFFLINE=1",
            probe_c[offline]["attempted_targets"],
            probe_f[offline]["attempted_targets"],
        )
    )
    return rows


def render(rows: list[dict]) -> str:
    lines = ["| check | committed | fresh | rule | |", "|---|---|---|---|---|"]
    lines += [
        f"| {r['name']} | {r['committed']} | {r['fresh']} | {r['rule']} | {'ok' if r['ok'] else 'DIFFERS'} |"
        for r in rows
    ]
    bad = sum(1 for r in rows if not r["ok"])
    lines.append("")
    lines.append(f"{len(rows) - bad} of {len(rows)} checks within tolerance." + (f" {bad} DIFFER." if bad else ""))
    return "\n".join(lines)


def sh(cmd: list[str]) -> None:
    print("+", " ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True, cwd=REPO)


def load(path: Path) -> dict | None:
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", default="hash", choices=["hash", "local"])
    ap.add_argument("--quick", action="store_true", help="2 loads and 1,000 files only")
    args = ap.parse_args()
    FRESH.mkdir(parents=True, exist_ok=True)
    py, e = sys.executable, args.embedder
    sh([py, str(HERE / "fetch.py")])
    sh(
        [
            py,
            str(HERE / "b1.py"),
            "--embedder",
            e,
            "--fresh",
            "--loads",
            "2" if args.quick else "5",
            "--results-dir",
            str(FRESH),
        ]
    )
    sh(
        [
            py,
            str(HERE / "b3_scale.py"),
            "--embedder",
            e,
            "--sizes",
            *(["1000"] if args.quick else ["1000", "10000"]),
            "--out",
            str(FRESH / f"b3-{e}.json"),
        ]
    )
    sh([py, str(HERE / "b4_no_egress.py"), "--out", str(FRESH / "b4-no-egress.json")])
    rows: list[dict] = []
    for name, compare, committed_name in (
        ("b1", compare_b1, f"b1-{e}.json"),
        ("b3", compare_b3, f"b3-{e}.json"),
        ("b4", compare_b4, "b4-no-egress.json"),
    ):
        committed, fresh = load(RESULTS / committed_name), load(FRESH / committed_name)
        if committed is not None and fresh is None:
            rows.append(row(f"{name} fresh result", "present", "missing", "exact", False))
            continue
        if committed is None:
            print(f"{name}: no committed table for embedder '{e}' ({committed_name}); fresh result is in {FRESH}")
            continue
        rows += compare(committed, fresh)
    drawn_before = (HERE / "lift-drawn.json").read_text("utf-8")
    sh([py, str(HERE / "lift_kit.py"), "draw"])
    same = (HERE / "lift-drawn.json").read_text("utf-8") == drawn_before
    rows.append(exact("lift drawn ids byte-identical", True, same))
    sh(
        [
            py,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            *map(str, sorted((REPO / "tests").glob("test_bench_*.py"))),
        ]
    )
    print(render(rows))
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
