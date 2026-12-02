#!/usr/bin/env python3
"""B1: file-level retrieval on public datasets (definition: bench/README.md, sources: bench/public/SOURCES.md).

    python bench/b1.py --embedder hash                 # offline harness check: the deterministic TEST embedder
    python bench/b1.py --embedder local                # the product's default model (needs huggingface.co)
    python bench/b1.py --embedder local --dataset parashoot

For each dataset the script fetches and verifies the data (bench/fetch.py), lays it out as one document per file,
indexes that folder with the engine's own indexer into a private data directory, then sends every question through
the path `locus query` uses (embed the query, ask the store for chunks) and keeps the first 5 distinct files.
Questions and labels are the dataset's own; nothing is edited or tuned. Running it twice gives the same table.

The result is printed as markdown and written, without any question text, to bench/results/b1-<embedder>.json.
Stdlib plus the installed engine (`pip install -e ".[dev,local]"`).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
sys.path.insert(0, str(HERE))
from corpora import DATA, DATASETS, FETCH_DEPENDENCIES, GROUPS, write_questions_csv  # noqa: E402
from stats import wilson  # noqa: E402

TOP_FILES = 5


def open_engine(name: str, embedder: str, fresh: bool):
    index_dir = DATA / "index" / f"{name}-{embedder}"
    if fresh and index_dir.exists():
        shutil.rmtree(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)
    os.environ.update(LOCUS_DATA_DIR=str(index_dir), LOCUS_COLLECTION="bench_b1", LOCUS_EMBEDDER=embedder)
    if embedder == "hash":
        os.environ["LOCUS_ALLOW_TEST_EMBEDDER"] = "1"  # the engine refuses this embedder outside tests unless told
    from locus.config import get_settings
    from locus.ingest.collection import open_index

    get_settings.cache_clear()
    settings = get_settings()
    emb, store, _ = open_index(settings)
    return settings, emb, store


def first_files(emb, store, root: Path, text: str) -> list[str]:
    """The first TOP_FILES distinct files for a query, as paths relative to the corpus root. The number of chunks asked
    for grows (64, 256, ...) until five files appear or every chunk in the index has been asked for."""
    vector = emb.embed_query(text)
    total = store.count()
    k = min(64, total)
    while True:
        hits = store.query(vector, k=k)
        files: list[str] = []
        for h in hits:
            rel = os.path.relpath(h.path, root)
            if rel not in files:
                files.append(rel)
        if len(files) >= TOP_FILES or len(hits) < k or k >= total:
            return files[:TOP_FILES]
        k = min(k * 4, total)


def score(ranks: dict[str, int]) -> dict:
    n = len(ranks)
    h1 = sum(1 for r in ranks.values() if r == 1)
    h5 = sum(1 for r in ranks.values() if r)
    return {"recall_at_1": h1, "recall_at_5": h5, "mrr_at_5": sum(1 / r for r in ranks.values() if r) / n}


def rank_all(name: str, embedder: str, split: str = "test") -> dict[str, int]:
    """Rank every question against the saved index (1..5, or 0 when the expected file is not in the first 5)."""
    root, qs = DATASETS[name](split)
    root = root.resolve()
    _, emb, store = open_engine(name, embedder, False)
    ranks = {}
    for q in qs:
        files = first_files(emb, store, root, q.text)
        ranks[q.id] = files.index(q.expected) + 1 if q.expected in files else 0
    return ranks


def ranks_in_new_process(name: str, embedder: str, split: str = "test") -> dict[str, int]:
    """Query from a freshly started process, which is what `locus serve` does after `locus index`. The same saved index
    gives slightly different rankings from one process to the next (see STATUS.md), so one load is not enough."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "ranks.json"
        cmd = [sys.executable, __file__, "--worker", name, "--embedder", embedder, "--split", split, "--out", str(out)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        return json.loads(out.read_text("utf-8"))


def run_dataset(name: str, embedder: str, fresh: bool, verify: bool, loads: int, split: str = "test") -> dict:
    import fetch

    fetched = [fetch.fetch(dep, pin=False) for dep in FETCH_DEPENDENCIES.get(name, (name,))]
    if not all(fetched) and verify:
        raise SystemExit(f"{name}: data does not match bench/public/pinned.json; refusing to report (use --no-verify)")
    root, qs = DATASETS[name](split)
    root = root.resolve()
    write_questions_csv(name, qs, split)
    settings, emb, store = open_engine(name, embedder, fresh)
    from locus.ingest.indexer import index_folder

    t0 = time.monotonic()
    stats = index_folder(root, emb, store, settings, prune=True, log=lambda _msg: None)
    index_s = time.monotonic() - t0
    indexed = {os.path.relpath(p, root) for p in store.list_paths()}
    embedder_name = emb.name
    t0 = time.monotonic()
    runs = [ranks_in_new_process(name, embedder, split) for _ in range(loads)]
    query_s = time.monotonic() - t0
    n = len(qs)
    scores = [score(r) for r in runs]
    order = sorted(range(loads), key=lambda i: (scores[i]["recall_at_5"], scores[i]["mrr_at_5"]))
    mid = order[loads // 2]  # the median load by recall@5 (then MRR): the headline row
    h1, h5 = scores[mid]["recall_at_1"], scores[mid]["recall_at_5"]
    missing = [q.id for q in qs if q.expected not in indexed]
    print(
        f"[{name}] index: {stats.summary()} in {index_s:.0f}s; {loads} loads x {n} queries in {query_s:.0f}s",
        file=sys.stderr,
    )
    return {
        "dataset": name,
        "split": split,
        "language": qs[0].language,
        "embedder": embedder_name,
        "n_questions": n,
        "files_in_corpus": sum(1 for p in root.rglob("*") if p.is_file()),
        "files_indexed": len(indexed),
        "skipped_by_reason": {k: len(v) for k, v in sorted(stats.skipped_files.items())},
        "index_errors": len(stats.errors),
        "files_not_indexed": sorted({f.name for f in root.iterdir()} - indexed),
        "pdf_truncated": stats.pdf_truncated,
        "pdf_no_text": stats.pdf_no_text,
        "questions_whose_file_is_not_indexed": len(missing),
        "loads": loads,
        "recall_at_1": [h1, n, *wilson(h1, n)],
        "recall_at_5": [h5, n, *wilson(h5, n)],
        "mrr_at_5": scores[mid]["mrr_at_5"],
        "recall_at_5_over_loads": sorted(s["recall_at_5"] for s in scores),
        "mrr_at_5_over_loads": sorted(round(s["mrr_at_5"], 5) for s in scores),
        "ranks_of_median_load": runs[mid],
    }


def dump_results(payload: dict) -> str:
    """Stable JSON for the committed file: sorted keys, one line per dataset field, each ranks table on one line."""
    text = json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False)
    compact = lambda m: m.group(1) + json.dumps(json.loads(m.group(2)), separators=(",", ":"), sort_keys=True)  # noqa: E731
    return re.sub(r'("ranks_of_median_load": )(\{[^{}]*\})', compact, text) + "\n"


def markdown(results: list[dict], embedder_note: str) -> str:
    lines = [
        embedder_note,
        "",
        "Headline = the median of the loads (a load is a freshly started process querying the same saved index).",
        "",
        "| dataset | language | questions | files indexed / in corpus | recall@1 | recall@5 (95% Wilson) "
        "| recall@5 over loads | MRR@5 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        (h1, n, *_), (h5, _, lo, hi) = r["recall_at_1"], r["recall_at_5"]
        over = r["recall_at_5_over_loads"]
        lines.append(
            f"| {r['dataset']} | {r['language']} | {n} | {r['files_indexed']} / {r['files_in_corpus']} | "
            f"{h1}/{n} = {h1 / n:.3f} | {h5}/{n} = {h5 / n:.3f} ({lo:.3f} to {hi:.3f}) | "
            f"{over[0]} to {over[-1]} of {n} ({r['loads']} loads) | {r['mrr_at_5']:.3f} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", required=True, choices=["hash", "local"], help="hash = deterministic TEST embedder")
    ap.add_argument("--dataset", choices=[*DATASETS, *GROUPS], default="all")
    ap.add_argument("--split", choices=["test", "dev"], default="test", help="dev is for tuning only")
    ap.add_argument("--fresh", action="store_true", help="delete and rebuild the index first")
    ap.add_argument("--no-verify", action="store_true", help="report even if the data does not match the pin")
    ap.add_argument("--loads", type=int, default=5, help="fresh processes that query the saved index (default 5)")
    ap.add_argument("--results-dir", default=str(RESULTS), help="where b1-<embedder>.json is written")
    ap.add_argument("--worker", choices=list(DATASETS), help=argparse.SUPPRESS)  # internal: query in this process
    ap.add_argument("--out", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.worker:
        Path(args.out).write_text(json.dumps(rank_all(args.worker, args.embedder, args.split)), encoding="utf-8")
        return 0
    names = GROUPS.get(args.dataset, (args.dataset,))
    results = [run_dataset(n, args.embedder, args.fresh, not args.no_verify, args.loads, args.split) for n in names]
    note = (
        "**Embedder: hash-256, the deterministic test embedder (hashed bag of words). This checks the harness. It is "
        "NOT a measurement of the product's embedding model.**"
        if args.embedder == "hash"
        else f"Embedder: {results[0]['embedder']}."
    )
    print(markdown(results, note))
    Path(args.results_dir).mkdir(parents=True, exist_ok=True)
    suffix = "" if args.split == "test" else f"-{args.split}"
    out = Path(args.results_dir) / f"b1-{args.embedder}{suffix}.json"
    payload = json.loads(out.read_text("utf-8")) if out.exists() else {}
    payload.update({r["dataset"]: r for r in results})  # a one-dataset run keeps the other dataset's numbers
    out.write_text(dump_results(payload), encoding="utf-8")
    print(f"\nwrote {out.relative_to(HERE.parent)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
