#!/usr/bin/env python3
"""Does writing small files together (indexer batching) change what is retrieved? (definition: ops/NIGHT-PLAN.md)

    python bench/batch_equivalence.py --embedder local --dataset finqa --files 300

Takes a seeded sample of one dataset's files, indexes it twice into temporary data directories, once with the indexer's
cross-file batching (the default) and once with `LOCUS_INDEX_BATCH=0` (one file at a time), and sends the dataset's
development questions whose expected file is in the sample through both. Prints, and writes to
bench/results/batch-equivalence-<embedder>.json (no question text): how many questions got the identical top-5 list,
how many the same five files in another order, how many a different set, recall@5 of each index with its Wilson
interval, and the largest difference between the stored vectors of the two indexes. A model run in a padded batch may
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


def vectors(store) -> dict[str, list[float]]:
    got = store._col.get(include=["embeddings"])
    return {i: [float(x) for x in v] for i, v in zip(got["ids"], got["embeddings"], strict=True)}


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

    tops: dict[bool, list[list[str]]] = {}
    vecs: dict[bool, dict[str, list[float]]] = {}
    for batching in (True, False):
        _settings, emb, store, data, folder = build(sample, root, args.embedder, batching)
        tops[batching] = [b1.first_files(emb, store, folder.resolve(), q.text) for q in chosen]
        vecs[batching] = {k.replace(str(data), ""): v for k, v in vectors(store).items()}
        shutil.rmtree(data, ignore_errors=True)
    same_list = sum(a == b for a, b in zip(tops[True], tops[False], strict=True))
    same_set = sum(a != b and sorted(a) == sorted(b) for a, b in zip(tops[True], tops[False], strict=True))
    other = len(chosen) - same_list - same_set
    hits = {
        m: sum(Path(q.expected).name in [Path(f).name for f in t] for q, t in zip(chosen, tops[m], strict=True))
        for m in tops
    }
    keys = set(vecs[True]) & set(vecs[False])
    worst = max((abs(x - y) for k in keys for x, y in zip(vecs[True][k], vecs[False][k], strict=True)), default=0.0)
    out = {
        "embedder": args.embedder,
        "dataset": args.dataset,
        "files": len(sample),
        "questions": len(chosen),
        "passages": [len(vecs[True]), len(vecs[False])],
        "identical_top5": same_list,
        "same_five_files_other_order": same_set,
        "different_files": other,
        "recall_at_5_batched": [hits[True], len(chosen), [round(x, 3) for x in wilson(hits[True], len(chosen))]],
        "recall_at_5_one_by_one": [hits[False], len(chosen), [round(x, 3) for x in wilson(hits[False], len(chosen))]],
        "largest_vector_difference": worst,
        "seed": SEED,
    }
    print(json.dumps(out, indent=1))
    (HERE / "results" / f"batch-equivalence-{args.embedder}.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
