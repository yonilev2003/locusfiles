#!/usr/bin/env python3
"""Is the batch dependence of the shipped model's vectors, and part of its calibration gap, caused by int8 quantization?

    python bench/quantization_check.py --pages 48            # alone-versus-batch cosine for the fp32 and the int8 file
    python bench/quantization_check.py --arguana             # also nDCG@10 on ArguAna for both files (about 30 minutes)

Runs the two ONNX files published in the model's repository (`onnx/model.onnx`, full precision, and
`onnx/model_qint8_avx512_vnni.onnx`, the one Locus ships) through the same minimal code (tokenizer, ONNX Runtime, mean
pooling, normalisation, `query: ` / `passage: ` prefixes), so the only difference between the two runs is the file.
Part 1: texts from the FinQA corpus embedded alone and inside a batch of 32; cosine between the two vectors of the same
text, for each file. Part 2 (--arguana): nDCG@10 as in bench/calibrate_mteb.py. Writes
bench/results/quantization-check.json. Needs numpy, onnxruntime, tokenizers, huggingface_hub (installed with fastembed).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
MODEL = "intfloat/multilingual-e5-small"
FILES = {"fp32": "onnx/model.onnx", "int8": "onnx/model_qint8_avx512_vnni.onnx"}


class Onnx:
    def __init__(self, file: str):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        self.session = ort.InferenceSession(hf_hub_download(MODEL, file), providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(hf_hub_download(MODEL, "onnx/tokenizer.json"))
        self.tok.enable_truncation(512)
        self.names = {i.name for i in self.session.get_inputs()}

    def embed(self, texts: list[str]):
        import numpy as np

        self.tok.enable_padding(pad_id=1, pad_token="<pad>")  # XLM-R: <pad> has id 1
        enc = self.tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.names:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = self.session.run(None, feed)[0]
        pooled = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)


def batch_dependence(model: Onnx, texts: list[str]) -> dict:
    import numpy as np

    alone = np.vstack([model.embed([t]) for t in texts[:32]])
    again = np.vstack([model.embed([t]) for t in texts[:32]])
    batch = model.embed(texts[:32])
    cos = (alone * batch).sum(1)
    return {
        "min_cosine_alone_vs_batch32": round(float(cos.min()), 5),
        "mean_cosine_alone_vs_batch32": round(float(cos.mean()), 5),
        "largest_component_difference": round(float(np.abs(alone - batch).max()), 5),
        "alone_twice_largest_difference": float(np.abs(alone - again).max()),
    }


def arguana(model: Onnx) -> float:
    import numpy as np
    from calibrate_mteb import load, ndcg_at_10

    corpus, queries, qrels = load("arguana")
    queries = {q: t for q, t in queries.items() if q in qrels}
    ids = list(corpus)
    order = sorted(range(len(ids)), key=lambda i: len(corpus[ids[i]]))  # similar lengths together: little padding
    vecs = np.zeros((len(ids), 384), dtype=np.float32)
    for start in range(0, len(ids), 32):
        chunk = order[start : start + 32]
        vecs[chunk] = model.embed(["passage: " + corpus[ids[i]] for i in chunk])
    scores = []
    for qid, text in queries.items():
        q = model.embed(["query: " + text])[0]
        top = np.argsort(-(vecs @ q))[:11]
        scores.append(ndcg_at_10([ids[i] for i in top if ids[i] != qid][:10], qrels[qid]))
    return round(100 * sum(scores) / len(scores), 2)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pages", type=int, default=48)
    ap.add_argument("--arguana", action="store_true")
    args = ap.parse_args()
    from corpora import DATASETS

    root, _ = DATASETS["finqa"]("dev")
    files = sorted(p for p in root.iterdir() if p.is_file())
    random.Random(1).shuffle(files)
    texts = ["passage: " + f.read_text("utf-8")[:1500] for f in files[: max(args.pages, 32)]]
    out: dict = {"pages": len(texts), "model": MODEL}
    for label, file in FILES.items():
        model = Onnx(file)
        out[label] = {"file": file, **batch_dependence(model, texts)}
        if args.arguana:
            out[label]["arguana_ndcg_at_10"] = arguana(model)
        print(label, json.dumps(out[label]), flush=True)
    path = HERE / "results" / "quantization-check.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
