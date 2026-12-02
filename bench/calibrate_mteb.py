#!/usr/bin/env python3
"""Calibration: does our embedding pipeline reproduce the score published for the shipped model on a public task?

    python bench/calibrate_mteb.py --task arguana                 # the on-device model, nDCG@10 on the test queries
    python bench/calibrate_mteb.py --task arguana --embedder hash --limit-docs 300   # offline check of the script
    (set HF_HUB_DISABLE_XET=1 where the xet download host is not reachable)

The point is to catch a broken pipeline (a missing `query:` / `passage:` prefix, wrong pooling or truncation), not
to publish a number. The task is an MTEB retrieval task (corpus, queries, qrels of the Hub dataset `mteb/<task>`),
embedded with the same `embed_documents` / `embed_query` the indexer and `locus query` call, ranked by cosine
similarity over the whole corpus (no index), scored with nDCG@10 as BEIR and MTEB do (a document with the query's own
id is skipped, which ArguAna needs). The published figure is read from the model card's `model-index` block.

Licence of the data (Hub tag at the time of writing): ArguAna and SCIDOCS CC BY-SA 4.0. Others (SciFact, FiQA, Quora
`unknown`; NFCorpus and Touche2020 no tag) were not used. Needs numpy, huggingface_hub, pyyaml and the engine.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CARD = {"arguana": "MTEB ArguAna", "scidocs": "MTEB SCIDOCS"}
MODEL = "intfloat/multilingual-e5-small"


def published_ndcg10(task: str) -> float:
    import yaml
    from huggingface_hub import hf_hub_download

    text = Path(hf_hub_download(MODEL, "README.md")).read_text("utf-8")
    meta = yaml.safe_load(text.split("---")[1])
    for r in meta["model-index"][0]["results"]:
        if r["dataset"]["name"] == CARD[task] and r["dataset"].get("split") == "test":
            return float({m["type"]: m["value"] for m in r["metrics"]}["ndcg_at_10"])
    raise SystemExit(f"no published figure for {task} on the model card")


def load(task: str):
    from huggingface_hub import hf_hub_download

    def fetch(name: str) -> Path:
        return Path(hf_hub_download(f"mteb/{task}", name, repo_type="dataset"))

    corpus = {}
    for line in fetch("corpus.jsonl").read_text("utf-8").splitlines():
        row = json.loads(line)
        corpus[str(row["_id"])] = f"{row.get('title', '')} {row.get('text', '')}".strip()
    queries = {}
    for line in fetch("queries.jsonl").read_text("utf-8").splitlines():
        row = json.loads(line)
        queries[str(row["_id"])] = row["text"]
    qrels: dict[str, dict[str, int]] = {}
    with fetch("qrels/test.tsv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            qrels.setdefault(str(row["query-id"]), {})[str(row["corpus-id"])] = int(row["score"])
    return corpus, queries, qrels


def ndcg_at_10(ranked: list[str], rels: dict[str, int]) -> float:
    dcg = sum(rels.get(doc, 0) / math.log2(i + 2) for i, doc in enumerate(ranked[:10]))
    ideal = sorted(rels.values(), reverse=True)[:10]
    idcg = sum(r / math.log2(i + 2) for i, r in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", choices=sorted(CARD), required=True)
    ap.add_argument("--embedder", choices=["local", "hash"], default="local")
    ap.add_argument(
        "--limit-docs", type=int, help="offline check: keep only this many documents (the judged ones first)"
    )
    ap.add_argument("--out", type=Path, default=HERE / "results" / "calibration-mteb.json")
    args = ap.parse_args()
    import numpy as np

    from locus.ingest.embedder import HashEmbedder, LocalEmbedder

    emb = LocalEmbedder(MODEL) if args.embedder == "local" else HashEmbedder()
    corpus, queries, qrels = load(args.task)
    queries = {q: t for q, t in queries.items() if q in qrels}
    if args.limit_docs:
        judged = [d for rels in qrels.values() for d in rels]
        keep = list(dict.fromkeys(judged + list(corpus)))[: args.limit_docs]
        corpus = {d: corpus[d] for d in keep if d in corpus}
        queries = {q: t for q, t in queries.items() if any(d in corpus for d in qrels[q])}
    ids = list(corpus)
    doc_vecs = np.array(emb.embed_documents([corpus[d] for d in ids]), dtype=np.float32)
    doc_vecs /= np.linalg.norm(doc_vecs, axis=1, keepdims=True) + 1e-12
    scores = []
    for qid, text in queries.items():
        v = np.array(emb.embed_query(text), dtype=np.float32)
        v /= np.linalg.norm(v) + 1e-12
        order = np.argsort(-(doc_vecs @ v))[:11]
        ranked = [ids[i] for i in order if ids[i] != qid][:10]  # a document with the query's own id is not a result
        scores.append(ndcg_at_10(ranked, qrels[qid]))
    ours = 100 * sum(scores) / len(scores)
    out = {
        "task": args.task,
        "embedder": emb.name,
        "documents": len(ids),
        "queries": len(queries),
        "ndcg_at_10": round(ours, 2),
    }
    if args.embedder == "local" and not args.limit_docs:
        pub = published_ndcg10(args.task)
        out |= {"published_on_model_card": round(pub, 2), "difference": round(ours - pub, 2)}
    print(json.dumps(out, indent=1))
    if args.embedder == "local" and not args.limit_docs:
        results = json.loads(args.out.read_text("utf-8")) if args.out.exists() else {}
        results[args.task] = out
        args.out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("LOCUS_ALLOW_TEST_EMBEDDER", "1")
    raise SystemExit(main())
