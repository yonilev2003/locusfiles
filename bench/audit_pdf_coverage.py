#!/usr/bin/env python3
"""Audit of what the indexer kept of FinanceBench's PDFs, against where each question's evidence is.

    python bench/audit_pdf_coverage.py --embedder hash        # after `python bench/b1.py --embedder hash`

For every question: is its expected PDF in the index, and does the last indexed page reach the page the dataset gives
as evidence? A question whose evidence page lies beyond the last indexed page cannot be answered from the index by any
retrieval model, so these counts bound B1's recall from above. The page of a chunk is the page where the chunk starts,
so a last chunk that runs on past its first page is counted as lost (the audit errs towards over-reporting).

It reads the Chroma collection's metadata directly (the store has no public call for pages). Writes
bench/results/b1-financebench-coverage.json: counts and ids only, no question text.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def audit(chunks: list[dict], evidence: dict[str, list[tuple[str, int]]], root: str, page_cap: int) -> dict:
    """chunks: metadata dicts with "path" and, for PDF chunks, "page" (1-based). evidence: question id -> [(file, page
    index counted from 0)]. Pure function."""
    last_page: dict[str, int] = defaultdict(int)
    chunk_count: dict[str, int] = defaultdict(int)
    for m in chunks:
        rel = os.path.relpath(m["path"], root)
        chunk_count[rel] += 1
        if m.get("page") is not None:
            last_page[rel] = max(last_page[rel], int(m["page"]))
    not_indexed, beyond = [], []
    for qid, items in sorted(evidence.items()):
        if any(f not in chunk_count for f, _ in items):
            not_indexed.append(qid)
        elif any(page + 1 > last_page[f] for f, page in items):  # the dataset counts pages from 0
            beyond.append(qid)
    return {
        "questions": len(evidence),
        "files_with_chunks": len(chunk_count),
        "files_whose_last_indexed_page_reaches_the_page_cap": sorted(
            f for f, p in last_page.items() if p >= page_cap - 5
        ),
        "max_chunks_in_one_file": max(chunk_count.values(), default=0),
        "questions_whose_file_is_not_indexed": not_indexed,
        "questions_with_evidence_past_the_last_indexed_page": beyond,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", required=True, choices=["hash", "local"])
    args = ap.parse_args()
    import b1
    from corpora import DATA

    from locus.ingest.parsers import pdf_max_pages

    root, qs = b1.DATASETS["financebench"]()
    root = str(root.resolve())
    rows = [
        json.loads(x)
        for x in (DATA / "raw/financebench/data/financebench_open_source.jsonl").read_text("utf-8").splitlines()
    ]
    evidence = {
        f"fb-{r['financebench_id'].removeprefix('financebench_id_')}": [
            (f"{e['doc_name']}.pdf", int(e["evidence_page_num"])) for e in r["evidence"]
        ]
        for r in rows
    }
    _, _, store = b1.open_engine("financebench", args.embedder, False)
    chunks, offset = [], 0
    while True:  # Chroma cannot return 85,000 rows at once
        page = store._col.get(include=["metadatas"], limit=5000, offset=offset)  # noqa: SLF001
        if not page["ids"]:
            break
        chunks += [m for m in page["metadatas"] if m]
        offset += 5000
    result = {
        "index": f"financebench-{args.embedder}",
        "page_cap": pdf_max_pages(),
        **audit(chunks, evidence, root, pdf_max_pages()),
    }
    out = HERE / "results" / "b1-financebench-coverage.json"
    out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print({k: (len(v) if isinstance(v, list) else v) for k, v in result.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
