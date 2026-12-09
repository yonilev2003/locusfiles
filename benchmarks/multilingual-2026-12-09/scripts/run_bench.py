"""Multilingual retrieval benchmark for Locus 0.2.0's default local embedder.

Runs inside the installed Locus 0.2.0 environment and embeds through `locus.ingest.embedder.LocalEmbedder`
unchanged (query/passage prefixes, strip, length-sorted batches of 32, the int8 ONNX file). The only change is
the ONNX Runtime thread count (2 instead of all cores), made by handing LocalEmbedder a TextEmbedding subclass
that defaults `threads=2`; it does not change what is computed.

Usage: python -I run_bench.py DATA_DIR OUT_DIR TASKSET LANG [LANG ...]
  TASKSET: belebele | xquad
Writes OUT_DIR/<taskset>/<lang>.json (summary) and OUT_DIR/<taskset>/<lang>.ranks.csv (per question).
Vectors are cached in OUT_DIR/vectors/.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the model is already cached; no network for the model

import numpy as np  # noqa: E402

import locus  # noqa: E402
import locus.ingest.embedder as emb  # noqa: E402

THREADS = 2


def _patch_threads() -> None:
    from fastembed import TextEmbedding

    class TextEmbedding2Threads(TextEmbedding):  # type: ignore[misc]
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("threads", THREADS)
            super().__init__(*args, **kwargs)

    original = emb.local_backend

    def local_backend(model: str):
        kind, te = original(model)
        if kind == "onnx":
            return kind, TextEmbedding2Threads
        return kind, te

    emb.local_backend = local_backend


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def load_belebele(data: Path, lang: str):
    """Rows aligned to English by (link, question_number); passage ids from the English passage text."""
    def rows(code):
        with open(data / "belebele" / "data" / f"{code}.jsonl", encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    en = rows("eng_Latn")
    pid: dict[str, int] = {}
    for r in en:
        pid.setdefault(r["flores_passage"], len(pid))
    key_gold = {(r["link"], r["question_number"]): pid[r["flores_passage"]] for r in en}
    key_order = [(r["link"], r["question_number"]) for r in en]
    lr = {(r["link"], r["question_number"]): r for r in rows(lang)}
    passages: dict[int, str] = {}
    questions, gold = [], []
    for k in key_order:
        r = lr[k]
        g = key_gold[k]
        prev = passages.setdefault(g, r["flores_passage"])
        assert prev == r["flores_passage"], (lang, k)
        questions.append(r["question"])
        gold.append(g)
    ids = sorted(passages)
    return [passages[i] for i in ids], questions, np.array(gold), [f"{a}#{b}" for a, b in key_order]


def load_xquad(data: Path, lang: str):
    """Rows aligned to English by XQuAD id; paragraph ids from the English context text."""
    def rows(code):
        with open(data / "xquad_jsonl" / f"{code}.jsonl", encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    en = rows("en")
    pid: dict[str, int] = {}
    for r in en:
        pid.setdefault(r["context"], len(pid))
    gold_by_id = {r["id"]: pid[r["context"]] for r in en}
    order = [r["id"] for r in en]
    lr = {r["id"]: r for r in rows(lang)}
    passages: dict[int, str] = {}
    questions, gold = [], []
    for qid in order:
        r = lr[qid]
        g = gold_by_id[qid]
        prev = passages.setdefault(g, r["context"])
        assert prev == r["context"], (lang, qid)
        questions.append(r["question"])
        gold.append(g)
    ids = sorted(passages)
    return [passages[i] for i in ids], questions, np.array(gold), order


def ranks_of(qv: np.ndarray, pv: np.ndarray, gold: np.ndarray) -> np.ndarray:
    scores = qv @ pv.T
    gs = scores[np.arange(len(gold)), gold]
    return 1 + (scores > gs[:, None]).sum(axis=1)  # 1-based rank of the gold passage


def summarise(ranks: np.ndarray) -> dict:
    n = int(len(ranks))
    r1 = int((ranks <= 1).sum())
    r5 = int((ranks <= 5).sum())
    mrr10 = float(np.where(ranks <= 10, 1.0 / ranks, 0.0).mean())
    lo, hi = wilson(r5, n)
    return {"n": n, "hits@1": r1, "hits@5": r5, "recall@1": r1 / n, "recall@5": r5 / n, "mrr@10": mrr10,
            "ci_low": lo, "ci_high": hi}


class Cache:
    def __init__(self, out: Path, embedder) -> None:
        self.dir = out / "vectors"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.e = embedder

    def passages(self, name: str, texts: list[str]) -> tuple[np.ndarray, float]:
        p = self.dir / f"{name}.passages.npy"
        if p.exists():
            return np.load(p), 0.0
        t = time.perf_counter()
        v = np.asarray(self.e.embed_documents(texts), dtype="float32")
        dt = time.perf_counter() - t
        np.save(p, v)
        return v, dt

    def queries(self, name: str, texts: list[str]) -> tuple[np.ndarray, float]:
        p = self.dir / f"{name}.queries.npy"
        if p.exists():
            return np.load(p), 0.0
        t = time.perf_counter()
        v = np.asarray([self.e.embed_query(q) for q in texts], dtype="float32")  # one search at a time, as Locus does
        dt = time.perf_counter() - t
        np.save(p, v)
        return v, dt


def main() -> None:
    data, out, taskset, langs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
    _patch_threads()
    model = emb.DEFAULT_LOCAL_MODEL
    e = emb.LocalEmbedder(model)
    meta = {
        "locus_version": locus.__version__,
        "model": model,
        "model_file": emb._CUSTOM_ONNX[model]["model_file"],
        "prefixes": list(emb.local_prefixes(model)),
        "onnx_threads": THREADS,
        "embedder_name": e.name,
    }
    print(json.dumps(meta), file=sys.stderr, flush=True)
    cache = Cache(out, e)
    load = load_belebele if taskset == "belebele" else load_xquad
    en_code = "eng_Latn" if taskset == "belebele" else "en"
    en_passages, _, _, _ = load(data, en_code)
    en_pv, en_dt = cache.passages(f"{taskset}.{en_code}", en_passages)
    (out / taskset).mkdir(parents=True, exist_ok=True)
    for lang in langs:
        passages, questions, gold, qids = load(data, lang)
        pv, pdt = cache.passages(f"{taskset}.{lang}", passages)
        qv, qdt = cache.queries(f"{taskset}.{lang}", questions)
        mono = ranks_of(qv, pv, gold)
        cross = ranks_of(qv, en_pv, gold)  # same passage ids: the English version of the gold passage
        res = {
            **meta, "taskset": taskset, "lang": lang, "n_passages": len(passages), "n_questions": len(questions),
            "seconds_embed_passages": round(pdt, 1), "seconds_embed_queries": round(qdt, 1),
            "monolingual": summarise(mono),
            "cross_to_english": summarise(cross) if lang != en_code else None,
        }
        (out / taskset / f"{lang}.json").write_text(json.dumps(res, indent=1))
        with open(out / taskset / f"{lang}.ranks.csv", "w", encoding="utf-8") as f:
            f.write("question_key,gold_passage_id,rank_monolingual,rank_cross_to_english\n")
            for k, g, a, b in zip(qids, gold, mono, cross):
                f.write(f"\"{k}\",{g},{a},{b}\n")
        m = res["monolingual"]
        c = res["cross_to_english"] or {}
        print(f"{taskset} {lang}: n={m['n']} P={len(passages)} R@1={m['recall@1']:.4f} R@5={m['recall@5']:.4f} "
              f"MRR@10={m['mrr@10']:.4f} CI=[{m['ci_low']:.4f},{m['ci_high']:.4f}] cross R@5={c.get('recall@5', float('nan')):.4f} "
              f"(embed P {pdt:.0f}s Q {qdt:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
