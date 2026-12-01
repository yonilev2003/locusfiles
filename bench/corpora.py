"""The public benchmark datasets as one document per file, plus their questions (see bench/public/SOURCES.md).

    financebench: the dataset's own PDFs; a question's expected file is `<doc_name>.pdf`.
    parashoot:    one text file per Wikipedia article title (its distinct paragraphs from all three splits);
                  the questions are the test split's, the expected file is the article's file.

Questions and labels are the datasets' own and are never edited. Nothing is downloaded here: run bench/fetch.py first.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CSV_HEADER = ["id", "language", "question", "expected_files", "key_facts", "split", "origin"]


@dataclass(frozen=True)
class Question:
    id: str
    language: str
    text: str
    expected: str  # path relative to the corpus root
    key_fact: str


# --- datasets: one document per file ---------------------------------------------------------------------------------


def financebench() -> tuple[Path, list[Question]]:
    raw = DATA / "raw" / "financebench"
    rows = [
        json.loads(line) for line in (raw / "data" / "financebench_open_source.jsonl").read_text("utf-8").splitlines()
    ]
    qs = [
        Question(
            f"fb-{r['financebench_id'].removeprefix('financebench_id_')}",
            "en",
            r["question"],
            f"{r['doc_name']}.pdf",
            r["answer"],
        )
        for r in rows
    ]
    return raw / "pdfs", sorted(qs, key=lambda q: q.id)


def parashoot() -> tuple[Path, list[Question]]:
    """One text file per article title: its distinct paragraphs from all splits. Questions: the test split."""
    raw = DATA / "raw" / "parashoot"
    items: dict[str, list[dict]] = {
        n: json.loads((raw / f"{n}.json").read_text("utf-8"))["data"] for n in ("train", "dev", "test")
    }
    paragraphs: dict[str, OrderedDict[str, None]] = {}
    for split in ("train", "dev", "test"):
        for it in items[split]:
            paragraphs.setdefault(it["title"], OrderedDict())[it["context"]] = None

    def name(title: str) -> str:
        return f"a-{hashlib.sha1(title.encode('utf-8')).hexdigest()[:12]}.txt"

    root = DATA / "corpus" / "parashoot"
    root.mkdir(parents=True, exist_ok=True)
    wanted = {name(t): f"# {t}\n\n" + "\n\n".join(ps) + "\n" for t, ps in paragraphs.items()}
    for f in root.iterdir():
        if f.name not in wanted:
            f.unlink()
    for fname, text in wanted.items():
        if not (root / fname).exists() or (root / fname).read_text("utf-8") != text:
            (root / fname).write_text(text, encoding="utf-8")
    qs = [
        Question(
            f"ps-{it['id']}",
            "non-en",
            it["question"],
            name(it["title"]),
            (it["answers"]["text"][0] if it["answers"]["text"] else ""),
        )
        for it in items["test"]
    ]
    return root, sorted(qs, key=lambda q: q.id)


DATASETS = {"financebench": financebench, "parashoot": parashoot}


def write_questions_csv(name: str, qs: list[Question]) -> None:
    out = DATA / "questions"
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEADER)
        for q in qs:
            w.writerow([q.id, q.language, q.text, q.expected, q.key_fact, "final", "dataset"])


# --- indexing and searching ------------------------------------------------------------------------------------------
