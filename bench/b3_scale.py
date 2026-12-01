#!/usr/bin/env python3
"""B3: scale table (definition: bench/README.md). Index time, memory, disk and query latency at N files.

    python bench/b3_scale.py --embedder hash --sizes 1000 10000
    python bench/b3_scale.py --embedder local --sizes 1000 10000     # the product's model (needs huggingface.co)

The corpus is GENERATED and deterministic (seed 20261201): documents of 600 to 1,200 words of invented English-like
and non-Latin-script words, a third of the documents in that script, each with three unique marker words in its first
line. Nothing is real text, so the numbers measure volume, not retrieval quality; the known-item check (a query made
of one document's markers) is only a sanity signal.

Measured: wall-clock time of `locus index` in its own process, that process's peak resident memory (Linux and macOS
only: it uses wait4), the data directory's size on disk, and for 200 queries (after 5 warm-up) the time of
embed-query plus store-query in a fresh process (p50 and p95), the cold first query, and the characters one answer
carries. Tokens per answer are NOT measured: that needs an assistant in the loop.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / "results" / "b3-scale.json"
SEED = 20261201
QUERIES = 200
CLI = [sys.executable, "-c", "import sys; from locus.cli import main; sys.exit(main())"]

WORKER = r"""
import json, os, sys, time
sys.path.insert(0, sys.argv[2])
import b1
from locus.config import get_settings
from locus.ingest.collection import open_index
queries = json.load(open(sys.argv[1]))
root = os.path.realpath(sys.argv[3])
emb, store, _ = open_index(get_settings())
times, found, chars = [], 0, []
for n, q in enumerate(queries):
    t0 = time.perf_counter()
    files = b1.first_files(emb, store, root, q["text"])
    times.append(time.perf_counter() - t0)
    found += q["expected"] in files
json.dump({"times": times, "found": found, "chunks": store.count()}, open(sys.argv[4], "w"))
"""


def words(rng: random.Random, alphabet: list[str], size: int, lo: int, hi: int) -> list[str]:
    return ["".join(rng.choice(alphabet) for _ in range(rng.randint(lo, hi))) for _ in range(size)]


def generate(n: int, root: Path) -> tuple[list[dict], int]:
    """n deterministic files under root (100 per folder). Returns known-item queries and the corpus size in bytes."""
    rng = random.Random(SEED)
    en = words(rng, list("abdeghiklmnoprstuvz"), 4000, 3, 8)
    alt = words(rng, [chr(c) for c in range(0x05D0, 0x05EB)], 4000, 2, 6)
    weights = [1 / (i + 1) for i in range(4000)]
    total, picks = 0, []
    for i in range(n):
        folder = root / f"d{i // 100:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        vocab = alt if i % 3 == 0 else en
        body = rng.choices(vocab, weights, k=rng.randint(600, 1200))
        marks = [f"mk{i:05d}{c}" for c in "xyz"]
        text = " ".join(marks) + "\n\n" + " ".join(body[: len(body) // 2]) + "\n\n" + " ".join(body[len(body) // 2 :])
        path = folder / f"doc{i:05d}.{'md' if i % 2 else 'txt'}"
        path.write_text(text + "\n", encoding="utf-8")
        total += path.stat().st_size
        picks.append({"text": " ".join(marks), "expected": str(path.relative_to(root))})
    chosen = random.Random(SEED + 1).sample(picks, min(QUERIES + 5, n))
    return chosen, total


def _cpu() -> str:
    try:
        return next(x.split(":", 1)[1].strip() for x in open("/proc/cpuinfo") if x.startswith("model name"))
    except (OSError, StopIteration):
        return platform.processor() or "unknown"


def _ram_mb() -> int | None:
    try:
        return next(int(x.split()[1]) // 1024 for x in open("/proc/meminfo") if x.startswith("MemTotal"))
    except (OSError, StopIteration):
        pass
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20
    except (ValueError, OSError, AttributeError):
        return None


def machine() -> dict:
    from importlib.metadata import PackageNotFoundError, version

    def installed(name: str) -> str:
        try:
            return version(name)
        except PackageNotFoundError:
            return "not installed"

    libs = {p: installed(p) for p in ("locusfiles", "chromadb", "onnxruntime", "fastembed", "pypdfium2")}
    return {
        "cpu": _cpu(),
        "cpus": os.cpu_count(),
        "ram_mb": _ram_mb(),
        "os": platform.platform(),
        "python": platform.python_version(),
        **libs,
    }


def timed_child(cmd: list[str], env: dict) -> dict:
    """Run cmd; its wall-clock seconds, exit code and peak resident memory (MB)."""
    start = time.monotonic()
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _, status, usage = os.wait4(proc.pid, 0)
    per_mb = 1024 if sys.platform != "darwin" else 1024 * 1024  # ru_maxrss is in KB on Linux, in bytes on macOS
    return {
        "seconds": round(time.monotonic() - start, 1),
        "exit_code": os.waitstatus_to_exitcode(status),
        "peak_rss_mb": round(usage.ru_maxrss / per_mb),
    }


def dir_mb(path: Path) -> float:
    return round(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6, 1)


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(p * len(ordered)))]


def measure(n: int, embedder: str, work: Path) -> dict:
    root, data = work / f"corpus{n}", work / f"data{n}"
    root.mkdir()
    queries, corpus_bytes = generate(n, root)
    env = dict(os.environ, LOCUS_DATA_DIR=str(data), LOCUS_EMBEDDER=embedder, LOCUS_COLLECTION="bench_b3")
    if embedder == "hash":
        env["LOCUS_ALLOW_TEST_EMBEDDER"] = "1"
    index = timed_child([*CLI, "index", str(root), "-y"], env)
    if index["exit_code"] != 0:
        return {"n_files": n, "failed": f"locus index exited {index['exit_code']}"}
    qfile, rfile = work / f"q{n}.json", work / f"r{n}.json"
    qfile.write_text(json.dumps(queries[5:]), encoding="utf-8")
    worker = [sys.executable, "-c", WORKER, str(qfile), str(HERE), str(root), str(rfile)]
    done = subprocess.run(worker, env=env, capture_output=True, text=True)
    if done.returncode != 0:
        return {"n_files": n, "failed": "query worker: " + (done.stderr.strip().splitlines() or ["?"])[-1]}
    res = json.loads(rfile.read_text("utf-8"))
    ms = [t * 1000 for t in res["times"]]
    cli = timed_child([*CLI, "query", queries[0]["text"], "-k", "5"], env)
    answer = subprocess.run(
        [*CLI, "query", queries[0]["text"], "--json", "-k", "5"], env=env, capture_output=True, text=True
    )
    return {
        "n_files": n,
        "corpus_mb": round(corpus_bytes / 1e6, 1),
        "chunks": res["chunks"],
        "index_seconds": index["seconds"],
        "files_per_second": round(n / index["seconds"], 1),
        "index_peak_rss_mb": index["peak_rss_mb"],
        "data_dir_mb": dir_mb(data),
        "query_p50_ms": round(percentile(ms, 0.5), 1),
        "query_p95_ms": round(percentile(ms, 0.95), 1),
        "query_first_ms": round(ms[0], 1),
        "queries": len(ms),
        "known_item_found_at_5": [res["found"], len(ms)],
        "single_cli_query_seconds": cli["seconds"],
        "answer_characters_json_k5": len(answer.stdout),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", required=True, choices=["hash", "local"], help="hash = deterministic TEST embedder")
    ap.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000])
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    report = {
        "embedder": "hash-256 (deterministic TEST embedder)" if args.embedder == "hash" else "local",
        "corpus": "generated",
    }
    report["machine"] = machine()
    with tempfile.TemporaryDirectory(prefix="locus-b3-") as tmp:
        report["rows"] = [measure(n, args.embedder, Path(tmp)) for n in args.sizes]
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if all("failed" not in r for r in report["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
