#!/usr/bin/env python3
"""H17: rebuild every published benchmark number into docs/evidence/*.json, with a manifest of hashes.

    python scripts/rebuild_evidence.py --offline
        regenerate the evidence files from the committed bench/results/*.json: no model, no network, no benchmark run
    python scripts/rebuild_evidence.py --offline --check
        the same, but write nothing: fail if docs/evidence is stale
    python scripts/rebuild_evidence.py --verify
        check the hashes in docs/evidence/manifest.json
    python scripts/rebuild_evidence.py
        rebuild with bench/reproduce.py (fetch, B1, B3, B4, Lift draw), then write the evidence files
    python scripts/rebuild_evidence.py --quick
        the same with reproduce.py --quick (2 loads, 1,000 files only). Writes to bench/data/evidence-quick unless
        --out is given, because a quick table is partial and must not replace the published one.

What the files are. One evidence file per committed table (B1, B3, B4, the Lift draw and the other result files in
bench/results/), written as canonical JSON (sorted keys, fixed indentation, a final newline). B1 evidence carries the
counts (k of n), the Wilson 95% interval and a consistency check that recomputes the headline numbers from the stored
per-question ranks; B3 and B4 evidence carry the table, the machine, and which fields are compared exactly, within a
tolerance, or only shown. `b5-reproduce.json` holds the comparison table that `bench/reproduce.py` printed (rebuild
mode) or only the tolerances (offline mode). `manifest.json` lists every file with the command that produced the
numbers, the commit, and the sha256 of the inputs and of the file itself. Nothing in the files depends on the time of
the run, so two offline runs on the same commit are byte-identical.

What "the same numbers" means after two rebuilds. Not byte-identical files: B3 timings and B5's HNSW-dependent rankings
vary from run to run. Counts, sizes and verdicts are identical; rates agree within the tolerances in bench/reproduce.py
(constants at the top of that file), which this script imports and does not copy. Timings are shown and never compared.

The rebuild itself is bench/reproduce.py, run as a subprocess; nothing from the benchmarks is re-implemented here.
Only the standard library is used. Offline mode needs neither the engine nor its dependencies.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_REPO = HERE.parent
MANIFEST_VERSION = 1
EVIDENCE_VERSION = 1

# How each committed table is made. The command is what a maintainer runs for the full table; the rebuild column says
# whether `bench/reproduce.py` can rebuild it (the others need the real model, a logged-in assistant, or hours).
PRODUCER = {
    "b1": "python bench/b1.py --embedder {embedder}",
    "b3": "python bench/b3_scale.py --embedder {embedder} --sizes 1000 10000",
    "b4": "python bench/b4_no_egress.py",
    "b1-local-dev": "python bench/b1.py --embedder local --split dev",
    "b1-financebench-coverage": "python bench/audit_pdf_coverage.py --embedder hash",
    "batch-equivalence-local": "python bench/batch_equivalence.py --embedder local",
    "calibration-mteb": "python bench/calibrate_mteb.py --task <arguana|scidocs>",
    "quantization-check": "python bench/quantization_check.py --pages 48 --arguana",
    "throughput-local": "python bench/throughput.py --embedder local",
    "throughput-local-one-file-at-a-time": "not rebuildable from this commit: a copy of `python bench/throughput.py "
    "--embedder local` measured before the indexer batched small files (commit 995b8d8); the script now measures "
    "the batched path",
    "lift-drawn": "python bench/lift_kit.py draw",
}
B3_TIMING_FIELDS = (
    "files_per_second",
    "index_peak_rss_mb",
    "index_seconds",
    "query_first_ms",
    "query_p50_ms",
    "query_p95_ms",
    "single_cli_query_seconds",
)


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _dump(obj, level: int) -> str:
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        pad = " " * (level + 1)
        body = ",\n".join(f"{pad}{json.dumps(k, ensure_ascii=False)}: {_dump(obj[k], level + 1)}" for k in sorted(obj))
        return "{\n" + body + "\n" + " " * level + "}"
    if isinstance(obj, list) and any(isinstance(x, (dict, list)) for x in obj):
        pad = " " * (level + 1)
        return "[\n" + ",\n".join(pad + _dump(x, level + 1) for x in obj) + "\n" + " " * level + "]"
    return json.dumps(obj, ensure_ascii=False)


def canonical(obj) -> bytes:
    """Stable bytes for a JSON value: sorted keys, one space of indent, lists of numbers or strings on one line,
    UTF-8, a Unix newline at the end."""
    return (_dump(obj, 0) + "\n").encode("utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip()


def repo_state(repo: Path) -> dict:
    commit = git(repo, "rev-parse", "HEAD")
    dirty = git(repo, "status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)docs/evidence")
    return {"commit": commit or "unknown", "tracked_files_modified": (bool(dirty) if dirty is not None else None)}


def rate(k: int, n: int) -> float:
    return round(k / n, 6) if n else 0.0


def proportion(k: int, n: int, stats) -> dict:
    lo, hi = stats.wilson(k, n)
    return {"k": k, "n": n, "rate": rate(k, n), "wilson95": [round(lo, 6), round(hi, 6)]}


# ---------------------------------------------------------------- evidence tables


def b1_table(data: dict, stats) -> dict:
    """Per dataset: the counts, the intervals, and a recomputation of the headline numbers from the stored ranks."""
    out = {}
    for ds in sorted(data):
        r = data[ds]
        n = r["n_questions"]
        ranks = r.get("ranks_of_median_load") or {}
        h1 = sum(1 for v in ranks.values() if v == 1)
        h5 = sum(1 for v in ranks.values() if v)
        mrr = (sum(1 / v for v in ranks.values() if v) / len(ranks)) if ranks else None
        stored1, stored5 = r["recall_at_1"], r["recall_at_5"]
        w5 = stats.wilson(stored5[0], stored5[1])
        consistency = {
            "ranks_cover_every_question": len(ranks) == n,
            "recall_at_1_matches_ranks": h1 == stored1[0],
            "recall_at_5_matches_ranks": h5 == stored5[0],
            "mrr_at_5_matches_ranks": mrr is not None and abs(mrr - r["mrr_at_5"]) < 1e-9,
            "wilson95_matches_counts": abs(w5[0] - stored5[2]) < 1e-9 and abs(w5[1] - stored5[3]) < 1e-9,
        }
        consistency["all"] = all(consistency.values())
        row = {
            "embedder": r["embedder"],
            "language": r.get("language"),
            "split": r.get("split"),
            "loads": r["loads"],
            "n_questions": n,
            "files_in_corpus": r["files_in_corpus"],
            "files_indexed": r["files_indexed"],
            "files_not_indexed": r["files_not_indexed"],
            "index_errors": r["index_errors"],
            "pdf_truncated": r["pdf_truncated"],
            "pdf_no_text": r["pdf_no_text"],
            "questions_whose_file_is_not_indexed": r.get("questions_whose_file_is_not_indexed"),
            "recall_at_1": proportion(stored1[0], stored1[1], stats),
            "recall_at_5": proportion(stored5[0], stored5[1], stats),
            "recall_at_5_over_loads": r["recall_at_5_over_loads"],
            "mrr_at_5": round(r["mrr_at_5"], 6),
            "mrr_at_5_over_loads": r["mrr_at_5_over_loads"],
            "consistency": consistency,
        }
        out[ds] = row
    return out


def b3_table(data: dict, stats) -> dict:
    rows = []
    for r in data["rows"]:
        row = dict(r)
        k, n = r["known_item_found_at_5"]
        row["known_item_found_at_5"] = proportion(k, n, stats)
        rows.append(row)
    return {
        "corpus": data["corpus"],
        "embedder": data["embedder"],
        "machine": data["machine"],
        "rows": rows,
        "comparison_rule": {
            "exact": ["chunks", "corpus_mb", "n_files", "queries"],
            "within_tolerance": ["data_dir_mb", "known_item_found_at_5"],
            "shown_never_compared": list(B3_TIMING_FIELDS),
        },
    }


def b4_table(data: dict) -> dict:
    verdicts = {
        mode: {"passed": v["passed"], "connection_attempts": len(v.get("connection_attempts", []))}
        for mode, v in sorted(data.items())
        if isinstance(v, dict) and "passed" in v
    }
    return {
        "embedder": data.get("embedder"),
        "canaries_caught_as_expected": data["canaries"]["caught_as_expected"],
        "verdicts": verdicts,
        "result": data,
        "comparison_rule": {"exact": ["verdicts", "canaries", "attempted_targets"]},
    }


def kind_of(stem: str) -> str:
    if stem == "b1-financebench-coverage":
        return "copy"
    for prefix in ("b1", "b3", "b4"):
        if stem.startswith(prefix + "-"):
            return prefix
    return "copy"


def table_for(kind: str, data: dict, stats) -> dict:
    if kind == "b1":
        return {"datasets": b1_table(data, stats)}
    if kind == "b3":
        return b3_table(data, stats)
    if kind == "b4":
        return b4_table(data)
    return {"result": data}


def producer(stem: str, data: dict) -> str:
    kind = kind_of(stem)
    template = PRODUCER.get(stem) or PRODUCER.get(kind) or "unknown"
    emb = "hash" if "hash" in stem else "local"
    return template.format(embedder=emb)


# ---------------------------------------------------------------- reproduce.py


def normalise_command(cmd: list[str], repo: Path) -> str:
    """The command as written in the manifest: the interpreter first (it may live under the repository, for
    example in a virtual environment there), then the repository prefix of the remaining paths."""
    text = " ".join(cmd).replace(sys.executable, "python")
    return text.replace(str(repo) + "/", "")


def parse_check_table(text: str) -> list[dict]:
    """Rows of the table that bench/reproduce.py prints (its `render`): | check | committed | fresh | rule | |."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith("| check ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[4] not in ("ok", "DIFFERS"):
            continue
        rows.append(
            {"check": cells[0], "committed": cells[1], "fresh": cells[2], "rule": cells[3], "ok": cells[4] == "ok"}
        )
    return rows


def fresh_names(embedder: str) -> dict[str, str]:
    """Evidence stem -> the file reproduce.py writes into bench/data/repro for it."""
    b4 = "b4-no-egress" if embedder == "hash" else "b4-no-egress-local"
    return {f"b1-{embedder}": f"b1-{embedder}.json", f"b3-{embedder}": f"b3-{embedder}.json", b4: "b4-no-egress.json"}


def run_reproduce(repo: Path, embedder: str, quick: bool) -> tuple[int, str, list[str]]:
    cmd = [sys.executable, str(repo / "bench" / "reproduce.py"), "--embedder", embedder] + (
        ["--quick"] if quick else []
    )
    print("+", " ".join(cmd), file=sys.stderr)
    done = subprocess.run(cmd, cwd=repo, stdout=subprocess.PIPE, text=True)
    return done.returncode, done.stdout, cmd


# ---------------------------------------------------------------- build


def build(
    repo: Path,
    *,
    embedder: str = "hash",
    quick: bool = False,
    fresh: dict | None = None,
) -> dict[str, bytes]:
    """The evidence files and the manifest as {file name: bytes}. `fresh` is None for offline mode, else
    {"returncode", "stdout", "command"} of a reproduce.py run whose results are in bench/data/repro."""
    stats = _load_module(repo / "bench" / "stats.py", "_evidence_stats")
    reproduce = _load_module(repo / "bench" / "reproduce.py", "_evidence_reproduce")
    results = repo / "bench" / "results"
    repro_dir = repo / "bench" / "data" / "repro"
    files: dict[str, bytes] = {}
    entries: list[dict] = []
    wanted_fresh = fresh_names(embedder) if fresh is not None else {}

    def rel(p: Path) -> str:
        return p.relative_to(repo).as_posix()

    pinned = repo / "bench" / "public" / "pinned.json"
    sources = {p.stem: p for p in sorted(results.glob("*.json"))}
    for stem in sorted(set(sources) | set(wanted_fresh)):
        rebuilt = stem in wanted_fresh
        src = (repro_dir / wanted_fresh[stem]) if rebuilt else sources[stem]
        if not src.is_file():
            raise SystemExit(f"missing input {rel(src)} (rebuild did not produce it?)")
        data = json.loads(src.read_text("utf-8"))
        kind = kind_of(stem)
        inputs = [src] + ([pinned] if kind == "b1" and pinned.is_file() else [])
        name = f"{stem}.json"
        body = {
            "evidence_version": EVIDENCE_VERSION,
            "name": stem,
            "kind": kind,
            "source": rel(src),
            "source_sha256": sha256_file(src),
            "rebuilt_in_this_run": rebuilt,
            "quick_run": bool(rebuilt and quick),
            **table_for(kind, data, stats),
        }
        files[name] = canonical(body)
        cmd = (
            normalise_command(fresh["command"], repo)
            if rebuilt
            else producer(stem, data)
        )
        entries.append(
            {
                "file": name,
                "kind": kind,
                "command": cmd,
                "rebuilt_in_this_run": rebuilt,
                "volatile_fields": list(B3_TIMING_FIELDS) if kind == "b3" else [],
                "inputs": [
                    {"path": rel(p), "sha256": sha256_file(p), "committed": not rebuilt or p == pinned} for p in inputs
                ],
                "sha256": hashlib.sha256(files[name]).hexdigest(),
            }
        )

    # The Lift draw: reproduce.py redraws the ids and requires them byte-identical.
    lift = repo / "bench" / "lift-drawn.json"
    if lift.is_file():
        name = "lift-drawn.json"
        body = {
            "evidence_version": EVIDENCE_VERSION,
            "name": "lift-drawn",
            "kind": "copy",
            "source": rel(lift),
            "source_sha256": sha256_file(lift),
            "rebuilt_in_this_run": fresh is not None,
            "quick_run": False,
            "result": json.loads(lift.read_text("utf-8")),
        }
        files[name] = canonical(body)
        entries.append(
            {
                "file": name,
                "kind": "copy",
                "command": PRODUCER["lift-drawn"],
                "rebuilt_in_this_run": fresh is not None,
                "volatile_fields": [],
                "inputs": [{"path": rel(lift), "sha256": sha256_file(lift), "committed": True}],
                "sha256": hashlib.sha256(files[name]).hexdigest(),
            }
        )

    # B5: the comparison table of a rebuild, or only the tolerances offline.
    tolerances = {
        "recall_at_1_and_5_percentage_points": reproduce.RECALL_PP,
        "mrr_at_5_absolute": reproduce.MRR_ABS,
        "b3_index_size_relative": reproduce.DISK_REL,
        "b3_known_item_percentage_points": reproduce.KNOWN_ITEM_PP,
        "counts_verdicts_and_lift_ids": "exact",
        "timings": "shown, never compared",
    }
    b5: dict = {"evidence_version": EVIDENCE_VERSION, "name": "b5-reproduce", "tolerances": tolerances}
    if fresh is None:
        b1_consistent = all(
            d["consistency"]["all"]
            for stem, p in sources.items()
            if kind_of(stem) == "b1"
            for d in b1_table(json.loads(p.read_text("utf-8")), stats).values()
        )
        b5.update(
            {
                "mode": "offline",
                "rebuild": None,
                "note": "No benchmark was run. The tables were regenerated from the committed results; "
                "`all_b1_tables_consistent` recomputes each B1 headline from its stored per-question ranks.",
                "all_b1_tables_consistent": b1_consistent,
            }
        )
        b5_command = "python scripts/rebuild_evidence.py --offline"
    else:
        rows = parse_check_table(fresh["stdout"])
        bad = [r["check"] for r in rows if not r["ok"]]
        b5.update(
            {
                "mode": "quick rebuild" if quick else "full rebuild",
                "embedder": embedder,
                "reproduce_exit_code": fresh["returncode"],
                "checks": rows,
                "checks_total": len(rows),
                "checks_within_tolerance": len(rows) - len(bad),
                "checks_that_differ": bad,
            }
        )
        b5_command = normalise_command(fresh["command"], repo)
    files["b5-reproduce.json"] = canonical(b5)
    entries.append(
        {
            "file": "b5-reproduce.json",
            "kind": "b5",
            "command": b5_command,
            "rebuilt_in_this_run": fresh is not None,
            "volatile_fields": ["checks[].committed", "checks[].fresh (timings and HNSW-dependent rates)"]
            if fresh is not None
            else [],
            "inputs": [
                {
                    "path": "bench/reproduce.py",
                    "sha256": sha256_file(repo / "bench" / "reproduce.py"),
                    "committed": True,
                }
            ],
            "sha256": hashlib.sha256(files["b5-reproduce.json"]).hexdigest(),
        }
    )

    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "regenerate_with": "python scripts/rebuild_evidence.py --offline",
        "rebuild_with": "python scripts/rebuild_evidence.py [--quick] [--embedder hash|local]",
        "mode": "offline" if fresh is None else ("quick rebuild" if quick else "full rebuild"),
        **repo_state(repo),
        "files": sorted(entries, key=lambda e: e["file"]),
    }
    files["manifest.json"] = canonical(manifest)
    return files


def write_files(out: Path, files: dict[str, bytes]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, blob in files.items():
        (out / name).write_bytes(blob)


def _comparable(name: str, blob: bytes):
    """The manifest records the commit it was made on, which moves with every commit; everything else must match."""
    if name != "manifest.json":
        return blob
    data = json.loads(blob)
    data.pop("commit", None)
    data.pop("tracked_files_modified", None)
    return data


def stale(out: Path, files: dict[str, bytes]) -> list[str]:
    """Names of the files in `out` that differ from `files` (the commit fields of the manifest are ignored)."""
    differ = [
        n
        for n, blob in files.items()
        if not (out / n).is_file() or _comparable(n, (out / n).read_bytes()) != _comparable(n, blob)
    ]
    return sorted(differ) + sorted(p.name for p in out.glob("*.json") if p.name not in files)


def verify(repo: Path, out: Path) -> list[str]:
    """Problems found when the hashes in out/manifest.json are checked against the files on disk."""
    mpath = out / "manifest.json"
    if not mpath.is_file():
        return [f"{mpath} does not exist"]
    manifest = json.loads(mpath.read_text("utf-8"))
    problems = []
    listed = {e["file"] for e in manifest["files"]}
    for extra in sorted(p.name for p in out.glob("*.json") if p.name != "manifest.json" and p.name not in listed):
        problems.append(f"{extra}: not listed in the manifest")
    for e in manifest["files"]:
        f = out / e["file"]
        if not f.is_file():
            problems.append(f"{e['file']}: missing")
        elif sha256_file(f) != e["sha256"]:
            problems.append(f"{e['file']}: sha256 differs from the manifest")
        for inp in e["inputs"]:
            p = repo / inp["path"]
            if not p.is_file():
                if inp["committed"]:
                    problems.append(f"{e['file']}: input {inp['path']} is missing")
            elif sha256_file(p) != inp["sha256"]:
                problems.append(f"{e['file']}: input {inp['path']} changed since the manifest was written")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--offline", action="store_true", help="regenerate from the committed bench/results only")
    ap.add_argument(
        "--check", action="store_true", help="with --offline: write nothing, fail if the files on disk differ"
    )
    ap.add_argument("--verify", action="store_true", help="check the hashes in the manifest and exit")
    ap.add_argument("--quick", action="store_true", help="reproduce.py --quick (2 loads, 1,000 files only)")
    ap.add_argument("--embedder", default="hash", choices=["hash", "local"])
    ap.add_argument(
        "--out", type=Path, help="output directory (default docs/evidence; bench/data/evidence-quick with --quick)"
    )
    ap.add_argument("--repo", type=Path, default=DEFAULT_REPO, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    if args.quick and args.offline:
        ap.error("--quick and --offline exclude each other (offline runs no benchmark)")
    if args.check and not args.offline:
        ap.error("--check needs --offline")
    out = (args.out or repo / ("bench/data/evidence-quick" if args.quick else "docs/evidence")).resolve()

    if args.verify:
        problems = verify(repo, out)
        for p in problems:
            print("FAIL", p)
        print(f"manifest in {out}: {'all hashes match' if not problems else f'{len(problems)} problem(s)'}")
        return 1 if problems else 0

    if args.offline:
        files = build(repo)
        if args.check:
            diff = stale(out, files)
            print("stale: " + ", ".join(diff) if diff else f"{out} is up to date with the committed results")
            return 1 if diff else 0
        write_files(out, files)
        bad = json.loads(files["b5-reproduce.json"])["all_b1_tables_consistent"] is not True
        print(f"wrote {len(files)} files to {out}" + ("; a B1 table is NOT consistent with its ranks" if bad else ""))
        return 1 if bad else 0

    repro = repo / "bench" / "data" / "repro"
    for fresh_file in fresh_names(args.embedder).values():  # never reuse the results of an earlier run
        (repro / fresh_file).unlink(missing_ok=True)
    rc, stdout, cmd = run_reproduce(repo, args.embedder, args.quick)
    sys.stdout.write(stdout)
    if not parse_check_table(stdout):
        print("reproduce.py printed no comparison table (it failed before the end); nothing written", file=sys.stderr)
        return rc or 1
    files = build(
        repo, embedder=args.embedder, quick=args.quick, fresh={"returncode": rc, "stdout": stdout, "command": cmd}
    )
    write_files(out, files)
    print(f"wrote {len(files)} files to {out}; reproduce.py exit code {rc}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
