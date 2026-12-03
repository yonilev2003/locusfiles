#!/usr/bin/env python3
# ruff: noqa: E501
"""Indicative multilingual retrieval check (pre-registered in ops/MODEL-DECISION-2026-12-03.md, step "multilingual").

    python bench/multilingual_check.py                       # the pre-registered default languages
    python bench/multilingual_check.py --languages eng_Latn xyz_Latn   # any Belebele language codes

Data: Belebele (CC BY-SA 4.0), a parallel set: the same 900 reading-comprehension questions and the same passages in
122 languages. Used here as a retrieval task: the query is the question, the corpus is the language's distinct
passages, the label is the passage the question was written about. Because the data are parallel, differences between
languages are not caused by different content, and each question can be compared with its English twin.

Two files of the shipped model are run through the SAME code (tokenizer, ONNX Runtime, mean pooling, `query: ` and
`passage: ` prefixes): the int8 file Locus ships and the full-precision file, so the only difference is the file.
Per language: recall@1, recall@5, MRR@10 (Wilson 95% for recall@5), the paired int8-minus-fp32 difference with a paired
bootstrap interval (2,000 resamples, fixed seed), and a paired exact McNemar test of each language's recall@5 against
the same questions in English.

Pre-registered reading rules (written before any run): (1) this is INDICATIVE and BIASED: Belebele passages come from a
widely used public corpus and the model's training data are not fully known, so a high score may be partly familiarity;
(2) a language is FLAGGED when int8 recall@5 is below fp32 by more than 3 points with an interval that excludes zero;
(3) only English numbers are ever published; other languages stay local: results are written to bench/data/multilingual/
(git-ignored) and nothing here prints or stores question text.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stats import exact_mcnemar_p, wilson  # noqa: E402

OUT = HERE / "data" / "multilingual"
SEED = 20261203
DEFAULT_LANGUAGES = [
    "eng_Latn",  # the control: every other language is compared with it, question by question
    "spa_Latn", "fra_Latn", "deu_Latn", "rus_Cyrl", "arb_Arab", "hin_Deva", "zho_Hans", "jpn_Jpan", "tur_Latn",
]  # fmt: skip


def load(lang: str) -> tuple[list[str], list[str], list[int]]:
    """(distinct passages, questions, index of each question's passage)."""
    from huggingface_hub import hf_hub_download

    path = hf_hub_download("facebook/belebele", f"data/{lang}.jsonl", repo_type="dataset")
    rows = [json.loads(line) for line in Path(path).read_text("utf-8").splitlines() if line.strip()]
    passages: list[str] = []
    index: dict[str, int] = {}
    questions, gold = [], []
    for r in rows:
        p = r["flores_passage"]
        if p not in index:
            index[p] = len(passages)
            passages.append(p)
        questions.append(r["question"])
        gold.append(index[p])
    return passages, questions, gold


def embed(model, texts: list[str], prefix: str):
    import numpy as np

    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths together: little padding
    out = np.zeros((len(texts), 384), dtype=np.float32)
    for start in range(0, len(texts), 32):
        chunk = order[start : start + 32]
        out[chunk] = model.embed([prefix + texts[i] for i in chunk])
    return out


def ranks_of_gold(model, passages, questions, gold) -> list[int]:

    p = embed(model, passages, "passage: ")
    q = embed(model, questions, "query: ")
    scores = q @ p.T
    out = []
    for i, g in enumerate(gold):
        out.append(int((scores[i] > scores[i, g]).sum()) + 1)  # 1 = the label is ranked first
    return out


def summarise(ranks: list[int]) -> dict:
    n = len(ranks)
    r1, r5 = sum(r == 1 for r in ranks), sum(r <= 5 for r in ranks)
    return {
        "n": n,
        "recall_at_1": round(r1 / n, 4),
        "recall_at_5": round(r5 / n, 4),
        "recall_at_5_wilson95": [round(x, 4) for x in wilson(r5, n)],
        "mrr_at_10": round(sum(1 / r for r in ranks if r <= 10) / n, 4),
    }


def paired_bootstrap(a: list[int], b: list[int], reps: int = 2000) -> dict:
    """int8 (a) minus fp32 (b): recall@5 and MRR@10, percentile interval over question resamples."""
    n = len(a)
    hit = [(x <= 5) - (y <= 5) for x, y in zip(a, b, strict=True)]
    rr = [(1 / x if x <= 10 else 0.0) - (1 / y if y <= 10 else 0.0) for x, y in zip(a, b, strict=True)]
    rng = random.Random(SEED)
    stats = {"recall_at_5": hit, "mrr_at_10": rr}
    out = {}
    for name, v in stats.items():
        means = sorted(sum(v[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
        out[name] = {
            "diff": round(sum(v) / n, 4),
            "ci95": [round(means[int(0.025 * reps)], 4), round(means[int(0.975 * reps) - 1], 4)],
        }
    return out


def run_language(lang: str, models: dict) -> dict:
    passages, questions, gold = load(lang)
    ranks = {name: ranks_of_gold(m, passages, questions, gold) for name, m in models.items()}
    diff = paired_bootstrap(ranks["int8"], ranks["fp32"])
    flagged = diff["recall_at_5"]["diff"] < -0.03 and diff["recall_at_5"]["ci95"][1] < 0
    return {
        "language": lang,
        "passages": len(passages),
        "questions": len(questions),
        "int8": summarise(ranks["int8"]),
        "fp32": summarise(ranks["fp32"]),
        "int8_minus_fp32": diff,
        "flagged": flagged,
        "ranks": {k: v for k, v in ranks.items()},  # ranks only, no text: needed for the paired test against English
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--languages", nargs="+", default=DEFAULT_LANGUAGES)
    args = ap.parse_args()
    from quantization_check import FILES, Onnx

    OUT.mkdir(parents=True, exist_ok=True)
    models = {"int8": Onnx(FILES["int8"]), "fp32": Onnx(FILES["fp32"])}
    results = {}
    for lang in args.languages:
        path = OUT / f"{lang}.json"
        if path.exists():  # resumable: a container restart loses at most one language
            results[lang] = json.loads(path.read_text("utf-8"))
            continue
        results[lang] = run_language(lang, models)
        path.write_text(json.dumps(results[lang]), encoding="utf-8")
        r = results[lang]
        print(
            f"{lang}: int8 {r['int8']['recall_at_5']:.3f} fp32 {r['fp32']['recall_at_5']:.3f}",
            file=sys.stderr,
            flush=True,
        )
    base = results.get("eng_Latn")
    lines = [
        "| language | passages | questions | int8 recall@5 (Wilson 95%) | fp32 recall@5 | int8 MRR@10 | int8-fp32 recall@5 (95% CI) | vs English, same questions (only int8 right / only English right, p) | flag |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for lang, r in results.items():
        vs = "control"
        if base is not None and lang != "eng_Latn":
            a, e = r["ranks"]["int8"], base["ranks"]["int8"]
            only_lang = sum(x <= 5 and y > 5 for x, y in zip(a, e, strict=True))
            only_en = sum(x > 5 and y <= 5 for x, y in zip(a, e, strict=True))
            vs = f"{only_lang} / {only_en}, p={exact_mcnemar_p(only_lang, only_en):.3g}"
        d = r["int8_minus_fp32"]["recall_at_5"]
        w = r["int8"]["recall_at_5_wilson95"]
        lines.append(
            f"| {lang} | {r['passages']} | {r['questions']} | {r['int8']['recall_at_5']:.3f} ({w[0]:.3f} to {w[1]:.3f}) "
            f"| {r['fp32']['recall_at_5']:.3f} | {r['int8']['mrr_at_10']:.3f} | {d['diff']:+.3f} ({d['ci95'][0]:+.3f} to {d['ci95'][1]:+.3f}) "
            f"| {vs} | {'FLAG' if r['flagged'] else ''} |"
        )
    text = "\n".join(lines)
    (OUT / "summary.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
