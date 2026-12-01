#!/usr/bin/env python3
"""Indexing throughput: where the time goes, for many small files and for a few large ones.

    python bench/throughput.py --embedder local        # the product's model (needs it on disk)
    python bench/throughput.py --embedder hash         # harness check only

Three measurements, all on generated English text (taken from Python's own documentation, never committed):
  1. the embedder alone: the same 256 passages sent in calls of 1, 2, 4, ... 256 passages;
  2. `index_folder` on 200 small files (one passage each), with the time inside the embedder, inside the store's
     upsert, and the rest (reading, parsing, chunking, hashing) separated by wrapping those two calls;
  3. the same on 3 large files (about a hundred passages each).
Writes bench/results/throughput-<embedder>.json (no text).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SEED = 20261201


def english_words() -> list[str]:
    import pydoc_data.topics as topics

    words = " ".join(topics.topics.values()).split()
    return [w for w in words if w.isalpha() and w.isascii()]


def make_texts(n: int, words_each: int, words: list[str]) -> list[str]:
    rng = random.Random(SEED)
    return [" ".join(rng.choices(words, k=words_each)) for _ in range(n)]


def embedder_curve(emb, texts: list[str]) -> dict:
    curve = {}
    for size in (1, 2, 4, 8, 16, 32, 64, 128, 256):
        best = None
        for _ in range(2):  # the better of two, so one stall does not decide
            start = time.perf_counter()
            for i in range(0, len(texts), size):
                emb.embed_documents(texts[i : i + size])
            took = time.perf_counter() - start
            best = took if best is None else min(best, took)
        curve[str(size)] = {"seconds": round(best, 2), "passages_per_second": round(len(texts) / best, 1)}
    return curve


def timed(obj, name: str, bucket: dict) -> None:
    original = getattr(obj, name)

    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            bucket["seconds"] += time.perf_counter() - start
            bucket["calls"] += 1

    setattr(obj, name, wrapper)


def index_run(label: str, files: dict[str, str], embedder: str) -> dict:
    import b1

    from locus.ingest.indexer import index_folder

    root = HERE / "data" / "throughput" / label
    if root.exists():
        for old in root.glob("*"):
            old.unlink()
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    settings, emb, store = b1.open_engine(f"tp-{label}", embedder, True)
    inside_embedder, inside_upsert = {"seconds": 0.0, "calls": 0}, {"seconds": 0.0, "calls": 0}
    timed(emb, "embed_documents", inside_embedder)
    timed(store, "upsert", inside_upsert)
    start = time.perf_counter()
    stats = index_folder(root, emb, store, settings, log=lambda _m: None)
    total = time.perf_counter() - start
    rest = total - inside_embedder["seconds"] - inside_upsert["seconds"]
    return {
        "files": stats.files_indexed,
        "passages": stats.chunks,
        "seconds": round(total, 2),
        "passages_per_second": round(stats.chunks / total, 1),
        "seconds_in_embedder": round(inside_embedder["seconds"], 2),
        "embedder_calls": inside_embedder["calls"],
        "seconds_in_store_upsert": round(inside_upsert["seconds"], 2),
        "store_upsert_calls": inside_upsert["calls"],
        "seconds_everything_else": round(rest, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", required=True, choices=["hash", "local"])
    args = ap.parse_args()
    import b1
    from b3_scale import machine

    words = english_words()
    _, emb, _ = b1.open_engine("tp-curve", args.embedder, True)
    curve_texts = make_texts(256, 120, words)
    emb.embed_documents(curve_texts[:8])  # warm-up: model load and first-call costs are not what is measured
    result = {"embedder": emb.name, "machine": machine(), "text": "generated from Python's own documentation"}
    result["embedder_alone"] = embedder_curve(emb, curve_texts)
    small = {f"s{i:04d}.txt": t for i, t in enumerate(make_texts(200, 120, words))}
    large = {f"l{i}.txt": t for i, t in enumerate(make_texts(3, 60000, words))}
    result["many_small_files"] = index_run("small", small, args.embedder)
    result["few_large_files"] = index_run("large", large, args.embedder)
    out = HERE / "results" / f"throughput-{args.embedder}.json"
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "machine"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
