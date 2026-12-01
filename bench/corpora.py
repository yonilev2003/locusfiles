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
import tarfile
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


def financebench(split: str = "test") -> tuple[Path, list[Question]]:
    if split != "test":
        raise SystemExit("financebench has no development split: it is measured, never tuned on")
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


def _write_corpus(root: Path, files: dict[str, str]) -> None:
    """Make `root` hold exactly `files` (relative path -> text); a file whose text is unchanged is not rewritten."""
    root.mkdir(parents=True, exist_ok=True)
    for f in [p for p in root.rglob("*") if p.is_file()]:
        if str(f.relative_to(root)) not in files:
            f.unlink()
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text("utf-8") != text:
            path.write_text(text, encoding="utf-8")


def parashoot(split: str = "test") -> tuple[Path, list[Question]]:
    """One text file per article title: its distinct paragraphs from all splits. Questions: the chosen split."""
    raw = DATA / "raw" / "parashoot"
    items: dict[str, list[dict]] = {
        n: json.loads((raw / f"{n}.json").read_text("utf-8"))["data"] for n in ("train", "dev", "test")
    }
    paragraphs: dict[str, OrderedDict[str, None]] = {}
    for s in ("train", "dev", "test"):
        for it in items[s]:
            paragraphs.setdefault(it["title"], OrderedDict())[it["context"]] = None

    def name(title: str) -> str:
        return f"a-{hashlib.sha1(title.encode('utf-8')).hexdigest()[:12]}.txt"

    root = DATA / "corpus" / "parashoot"
    _write_corpus(root, {name(t): f"# {t}\n\n" + "\n\n".join(ps) + "\n" for t, ps in paragraphs.items()})
    qs = [
        Question(
            f"ps-{it['id']}",
            "non-en",
            it["question"],
            name(it["title"]),
            (it["answers"]["text"][0] if it["answers"]["text"] else ""),
        )
        for it in items[split]
    ]
    return root, sorted(qs, key=lambda q: q.id)


def _finqa_name(filename: str) -> str:
    return filename.replace("/", "__").removesuffix(".pdf") + ".txt"


def finqa(split: str = "test") -> tuple[Path, list[Question]]:
    """FinQA (MIT): one text file per report page (text before the table, the table, text after it), pages from all
    splits. Questions: the chosen split; the expected file is the page the question was written about."""
    raw = DATA / "raw" / "finqa"
    items = {n: json.loads((raw / f"{n}.json").read_text("utf-8")) for n in ("train", "dev", "test")}
    pages: dict[str, str] = {}
    for n in ("train", "dev", "test"):
        for it in items[n]:
            name = _finqa_name(it["filename"])
            if name not in pages:
                table = "\n".join(" | ".join(str(cell) for cell in row) for row in it.get("table") or [])
                pre, post = "\n".join(it.get("pre_text") or []), "\n".join(it.get("post_text") or [])
                pages[name] = f"{pre}\n\n{table}\n\n{post}\n"
    root = DATA / "corpus" / "finqa"
    _write_corpus(root, pages)
    qs = [
        Question(
            "fq-" + it["id"].replace("/", "_"), "en", it["qa"]["question"], _finqa_name(it["filename"]),
            str(it["qa"].get("answer", "")),
        )
        for it in items[split]
    ]  # fmt: skip
    return root, sorted(qs, key=lambda q: q.id)


QASPER_ARCHIVES = ("qasper-train-dev-v0.3.tgz", "qasper-test-and-evaluator-v0.3.tgz")


def _qasper_papers() -> dict[str, dict[str, dict]]:
    """The three data files from the two archives (only those names are read, never a path taken from an archive)."""
    raw = DATA / "raw" / "qasper"
    out = raw / "extracted"
    out.mkdir(exist_ok=True)
    wanted = {f"qasper-{n}-v0.3.json" for n in ("train", "dev", "test")}
    if not all((out / w).exists() for w in wanted):
        for archive in QASPER_ARCHIVES:
            with tarfile.open(raw / archive) as tar:
                for member in tar.getmembers():
                    base = Path(member.name).name
                    if member.isfile() and base in wanted:
                        (out / base).write_bytes(tar.extractfile(member).read())
    return {n: json.loads((out / f"qasper-{n}-v0.3.json").read_text("utf-8")) for n in ("train", "dev", "test")}


def _qasper_text(paper: dict) -> str:
    parts = [str(paper.get("title", "")), str(paper.get("abstract", ""))]
    for sec in paper.get("full_text") or []:
        parts.append(f"## {sec.get('section_name') or ''}\n" + "\n".join(sec.get("paragraphs") or []))
    return "\n\n".join(p for p in parts if p.strip()) + "\n"


def _qasper_fact(qa: dict) -> str:
    for a in qa.get("answers") or []:
        ans = a.get("answer") or {}
        if ans.get("unanswerable"):
            return "unanswerable"
        if ans.get("extractive_spans"):
            return "; ".join(ans["extractive_spans"])[:300]
        if ans.get("free_form_answer"):
            return ans["free_form_answer"][:300]
        if ans.get("yes_no") is not None:
            return "yes" if ans["yes_no"] else "no"
    return ""


def qasper(split: str = "test") -> tuple[Path, list[Question]]:
    """QASPER (CC BY 4.0 per its card): one text file per paper (title, abstract, sections), papers from all splits.
    Questions: the chosen split, every question kept (unanswerable ones too: the paper is still its label)."""
    papers = _qasper_papers()
    root = DATA / "corpus" / "qasper"
    _write_corpus(root, {f"{pid}.txt": _qasper_text(p) for n in papers for pid, p in papers[n].items()})
    qs = [
        Question("qs-" + (qa.get("question_id") or f"{pid}-{i}"), "en", qa["question"], f"{pid}.txt", _qasper_fact(qa))
        for pid, paper in papers[split].items()
        for i, qa in enumerate(paper.get("qas") or [])
    ]
    return root, sorted(qs, key=lambda q: q.id)


def combined(split: str = "test") -> tuple[Path, list[Question]]:
    """FinQA pages and QASPER papers in one folder (`finqa/`, `qasper/`), every question of the split against it."""
    files: dict[str, str] = {}
    qs: list[Question] = []
    for tag, build in (("finqa", finqa), ("qasper", qasper)):
        root, questions = build(split)
        files |= {f"{tag}/{f.name}": f.read_text("utf-8") for f in root.iterdir()}
        qs += [Question(q.id, q.language, q.text, f"{tag}/{q.expected}", q.key_fact) for q in questions]
    root = DATA / "corpus" / "combined"
    _write_corpus(root, files)
    return root, sorted(qs, key=lambda q: q.id)


DATASETS = {
    "financebench": financebench,
    "parashoot": parashoot,
    "finqa": finqa,
    "qasper": qasper,
    "combined": combined,
}
GROUPS = {"all": ("financebench", "parashoot"), "public": ("finqa", "qasper", "combined")}  # "all" is the original pair
FETCH_DEPENDENCIES = {"combined": ("finqa", "qasper")}


def write_questions_csv(name: str, qs: list[Question], split: str = "test") -> None:
    out = DATA / "questions"
    out.mkdir(parents=True, exist_ok=True)
    suffix = "" if split == "test" else f"-{split}"
    with (out / f"{name}{suffix}.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEADER)
        for q in qs:
            w.writerow(
                [q.id, q.language, q.text, q.expected, q.key_fact, "final" if split == "test" else split, "dataset"]
            )


# --- indexing and searching ------------------------------------------------------------------------------------------
