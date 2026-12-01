#!/usr/bin/env python3
"""Retrieval check on your own folder and your own questions. Writes nothing into this repository.

    python bench/private_eval.py --folder ~/Documents/notes --questions ~/questions.csv --embedder local

`questions.csv` (UTF-8, with a header row) has two columns: `question` and `expected`. `expected` is the file that
holds the answer, as a path relative to --folder (or absolute); several acceptable files can be separated by `|`.
A `.jsonl` file with the same two keys per line works too.

The folder is indexed with the engine's own indexer into a temporary data directory (outside this checkout, deleted at
the end unless --keep), every question goes through the path `locus query` uses, and the first 5 distinct files are
compared with `expected`. The output is the same table as B1: recall@1, recall@5 with a Wilson 95% interval, MRR@5, how
many expected files are not in the index at all. It prints no question text and no file name; `--misses` lists the row
numbers of the questions that missed, so you can look them up in your own file. Nothing is sent anywhere by this
script; with `--embedder local` the model runs on this machine; with a hosted embedder (`voyage`) chunk text goes to
its API, as it does when you use Locus with that key.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True  # no __pycache__ next to the code, wherever this is run from

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from stats import wilson  # noqa: E402

TOP_FILES = 5


def inside_repo(path: Path) -> bool:
    return path.resolve() == REPO or REPO in path.resolve().parents


def read_questions(path: Path) -> list[tuple[str, list[str]]]:
    """(question, [acceptable files]) per row; a row missing either value is an error, with its row number only."""
    if path.suffix.lower() == ".jsonl":
        raw = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    else:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            raw = list(csv.DictReader(handle))
    rows = []
    for n, row in enumerate(raw, 1):
        question, expected = (row.get("question") or "").strip(), (row.get("expected") or "").strip()
        if not question or not expected:
            raise SystemExit(f"row {n} of the questions file needs both `question` and `expected`")
        rows.append((question, [e.strip() for e in expected.split("|") if e.strip()]))
    if not rows:
        raise SystemExit("the questions file has no rows")
    return rows


def rank_of(files: list[str], accepted: list[str]) -> int:
    """1..5 for the best-ranked acceptable file, 0 when none is in the first five."""
    ranks = [files.index(a) + 1 for a in accepted if a in files]
    return min(ranks) if ranks else 0


def summarise(ranks: list[int]) -> dict:
    n = len(ranks)
    r1, r5 = sum(1 for r in ranks if r == 1), sum(1 for r in ranks if r)
    return {
        "questions": n,
        "recall_at_1": r1,
        "recall_at_5": r5,
        "recall_at_5_wilson95": [round(x, 3) for x in wilson(r5, n)],
        "mrr_at_5": round(sum(1 / r for r in ranks if r) / n, 4),
    }


def table(summary: dict, unindexed: int, embedder_name: str, files_indexed: int) -> str:
    n = summary["questions"]
    lo, hi = summary["recall_at_5_wilson95"]
    return "\n".join(
        [
            "| embedder | files indexed | questions | recall@1 | recall@5 (Wilson 95%) | MRR@5 | not indexed |",
            "|---|---|---|---|---|---|---|",
            f"| {embedder_name} | {files_indexed} | {n} | {summary['recall_at_1']}/{n} | "
            f"{summary['recall_at_5']}/{n} ({summary['recall_at_5'] / n:.3f}; {lo:.3f} to {hi:.3f}) | "
            f"{summary['mrr_at_5']:.3f} | {unindexed} |",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--folder", required=True, type=Path)
    ap.add_argument("--questions", required=True, type=Path)
    ap.add_argument("--embedder", choices=["local", "voyage", "hash"], default="local")
    ap.add_argument("--workdir", type=Path, help="where the temporary index goes (default: a new temporary folder)")
    ap.add_argument("--keep", action="store_true", help="keep the temporary index")
    ap.add_argument("--misses", action="store_true", help="print the row numbers of the questions that missed")
    args = ap.parse_args(argv)

    folder, questions_file = args.folder.expanduser().resolve(), args.questions.expanduser().resolve()
    if not folder.is_dir():
        raise SystemExit("--folder is not a folder")
    if inside_repo(questions_file) or inside_repo(folder):
        raise SystemExit("keep your folder and your questions outside this repository: they must not end up in git")
    workdir = args.workdir.expanduser().resolve() if args.workdir else Path(tempfile.mkdtemp(prefix="locus-private-"))
    if inside_repo(workdir):
        raise SystemExit("--workdir must be outside this repository")
    workdir.mkdir(parents=True, exist_ok=True)
    rows = read_questions(questions_file)

    os.environ.update(LOCUS_DATA_DIR=str(workdir), LOCUS_COLLECTION="private_eval", LOCUS_EMBEDDER=args.embedder)
    if args.embedder == "hash":
        os.environ["LOCUS_ALLOW_TEST_EMBEDDER"] = "1"
    try:
        import b1  # noqa: PLC0415  (its first_files is the same query path B1 uses)

        from locus.config import get_settings
        from locus.ingest.collection import open_index
        from locus.ingest.indexer import index_folder

        get_settings.cache_clear()
        settings = get_settings()
        emb, store, _ = open_index(settings)
        index_folder(folder, emb, store, settings, prune=True, log=lambda _msg: None)
        indexed = {os.path.relpath(p, folder) for p in store.list_paths()}
        ranks, unindexed = [], 0
        for _question, accepted in rows:
            accepted = [os.path.relpath(a, folder) if os.path.isabs(a) else os.path.normpath(a) for a in accepted]
            unindexed += not any(a in indexed for a in accepted)
            ranks.append(rank_of(b1.first_files(emb, store, folder, _question), accepted))
        print(table(summarise(ranks), unindexed, emb.name, len(indexed)))
        if args.misses:
            print(
                "missed rows (1 = first data row):",
                ", ".join(str(i) for i, r in enumerate(ranks, 1) if r == 0) or "none",
            )
        return 0
    finally:
        if not args.keep:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
