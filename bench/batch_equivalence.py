#!/usr/bin/env python3
"""Does writing small files together (indexer batching) change what is retrieved? (definition: ops/NIGHT-PLAN.md)

    python bench/batch_equivalence.py --embedder local --dataset finqa --files 300

Takes a seeded sample of one dataset's files, indexes it twice into temporary data directories, once with the indexer's
cross-file batching (the default) and once with `LOCUS_INDEX_BATCH=0` (one file at a time), and sends the dataset's
development questions whose expected file is in the sample through both. Prints, and writes to
bench/results/batch-equivalence-<embedder>.json (no question text): how many questions got the identical top-5 list,
how many the same five files in another order, how many a different set, recall@5 of each index with its Wilson
interval, and the largest difference between the stored vectors of the two indexes. A third index, built one file at a
time again, shows how much two builds of the same files differ with no batching involved (approximate search is not
exactly repeatable). A model run in a padded batch may
differ from the same text run alone in the last decimals; this measures whether that ever matters for retrieval.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from corpora import DATASETS  # noqa: E402
from stats import wilson  # noqa: E402

SEED = 20261201


def build(files: list[Path], root: Path, embedder: str, batching: bool):
    """Index `files` into a new temporary data directory; returns (settings, embedder, store, data_dir)."""
    data = Path(tempfile.mkdtemp(prefix="locus-batcheq-"))
    os.environ.update(LOCUS_DATA_DIR=str(data), LOCUS_COLLECTION="batcheq", LOCUS_EMBEDDER=embedder)
    os.environ["LOCUS_INDEX_BATCH"] = "1" if batching else "0"
    if embedder == "hash":
        os.environ["LOCUS_ALLOW_TEST_EMBEDDER"] = "1"
    from locus.config import get_settings
    from locus.ingest.collection import open_index
    from locus.ingest.indexer import index_folder

    get_settings.cache_clear()
    settings = get_settings()
    emb, store, _ = open_index(settings)
    sample = data / "sample"
    sample.mkdir()
    for f in files:
        (sample / f.name).write_text(f.read_text("utf-8"), encoding="utf-8")
    index_folder(sample, emb, store, settings, log=lambda _m: None)
    return settings, emb, store, data, sample


def vectors(store, folder: Path) -> dict[str, list[float]]:
    """Every stored vector keyed by (file relative to the sample folder, chunk index): ids differ between builds."""
    got = store._col.get(include=["embeddings", "metadatas"])
    out = {}
    for meta, vec in zip(got["metadatas"], got["embeddings"], strict=True):
        out[f"{os.path.relpath(meta['path'], folder)}#{meta['chunk_index']}"] = [float(x) for x in vec]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", choices=["hash", "local"], required=True)
    ap.add_argument("--dataset", default="finqa")
    ap.add_argument("--files", type=int, default=300)
    args = ap.parse_args()
    root, qs = DATASETS[args.dataset]("dev")
    all_files = sorted(p for p in root.iterdir() if p.is_file())
    sample = sorted(random.Random(SEED).sample(all_files, min(args.files, len(all_files))))
    names = {p.name for p in sample}
    chosen = [q for q in qs if Path(q.expected).name in names]
    import b1

    runs: dict[str, tuple[list[list[str]], dict[str, list[float]]]] = {}
    for label, batching in (("batched", True), ("one_by_one", False), ("one_by_one_again", False)):
        _settings, emb, store, data, folder = build(sample, root, args.embedder, batching)
        top = [b1.first_files(emb, store, folder.resolve(), q.text) for q in chosen]
        runs[label] = (top, vectors(store, folder.resolve()))
        shutil.rmtree(data, ignore_errors=True)

    def compare(a: str, b: str) -> dict:
        ta, tb = runs[a][0], runs[b][0]
        same = sum(x == y for x, y in zip(ta, tb, strict=True))
        reordered = sum(x != y and sorted(x) == sorted(y) for x, y in zip(ta, tb, strict=True))
        va, vb = runs[a][1], runs[b][1]
        keys = set(va) & set(vb)
        worst = max((abs(x - y) for k in keys for x, y in zip(va[k], vb[k], strict=True)), default=None)
        return {
            "identical_top5": same,
            "same_five_files_other_order": reordered,
            "different_files": len(chosen) - same - reordered,
            "passages_compared": len(keys),
            "largest_vector_difference": worst,
        }

    def recall(label: str) -> list:
        k = sum(Path(q.expected).name in [Path(f).name for f in t] for q, t in zip(chosen, runs[label][0], strict=True))
        return [k, len(chosen), [round(x, 3) for x in wilson(k, len(chosen))]]

    out = {
        "embedder": args.embedder,
        "dataset": args.dataset,
        "files": len(sample),
        "questions": len(chosen),
        "batched_vs_one_by_one": compare("batched", "one_by_one"),
        "one_by_one_vs_one_by_one_again (the build-to-build noise, no batching involved)": compare(
            "one_by_one", "one_by_one_again"
        ),
        "recall_at_5": {label: recall(label) for label in runs},
        "seed": SEED,
    }
    print(json.dumps(out, indent=1))
    (HERE / "results" / f"batch-equivalence-{args.embedder}.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
