#!/usr/bin/env python3
"""Download the public benchmark datasets into bench/data/raw (git-ignored). Nothing here is committed.

    python bench/fetch.py                 # every dataset, verified against bench/public/pinned.json
    python bench/fetch.py parashoot       # one dataset
    python bench/fetch.py --pin           # record the digests of what was downloaded (a maintainer action)

Standard library only. Idempotent: a file that is already there with the right size class is not downloaded again.
A dataset's digest is the sha256 of its sorted "<relative path> <sha256>" lines. The upstream repositories have no
release tags, so the pin is what tells you the data changed under the branch name.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "data" / "raw"
PINNED = HERE / "public" / "pinned.json"

FB = "https://raw.githubusercontent.com/patronus-ai/financebench/main"
PS = "https://raw.githubusercontent.com/omrikeren/ParaShoot/master/data"
FQ = "https://raw.githubusercontent.com/czyssrs/FinQA/main/dataset"
QS = "https://qasper-dataset.s3.us-west-2.amazonaws.com"


def _financebench_files(raw: Path) -> list[tuple[str, str]]:
    """(url, relative path) for the two JSONL files and one PDF per document listed in the document table."""
    names = ("financebench_open_source", "financebench_document_information")
    files = [(f"{FB}/data/{n}.jsonl", f"data/{n}.jsonl") for n in names]
    for url, rel in files:
        _get(url, raw / rel)
    table = (raw / files[1][1]).read_text(encoding="utf-8").splitlines()
    docs = [json.loads(line)["doc_name"] for line in table if line]
    return files + [(f"{FB}/pdfs/{d}.pdf", f"pdfs/{d}.pdf") for d in sorted(set(docs))]


def _parashoot_files(raw: Path) -> list[tuple[str, str]]:
    return [(f"{PS}/{n}.json", f"{n}.json") for n in ("train", "dev", "test")]


def _finqa_files(raw: Path) -> list[tuple[str, str]]:
    return [(f"{FQ}/{n}.json", f"{n}.json") for n in ("train", "dev", "test")]


def _qasper_files(raw: Path) -> list[tuple[str, str]]:
    names = ("qasper-train-dev-v0.3.tgz", "qasper-test-and-evaluator-v0.3.tgz")
    return [(f"{QS}/{n}", n) for n in names]


DATASETS = {
    "financebench": _financebench_files,
    "parashoot": _parashoot_files,
    "finqa": _finqa_files,
    "qasper": _qasper_files,
}


def _get(url: str, dest: Path, tries: int = 4) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as resp:
                data = resp.read()
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return
        except OSError as exc:
            if attempt == tries:
                raise SystemExit(f"download failed after {tries} tries: {url} ({type(exc).__name__}: {exc})") from exc
            time.sleep(2 * attempt)


def digest(raw: Path, rels: list[str]) -> str:
    lines = []
    for rel in sorted(rels):
        lines.append(f"{rel} {hashlib.sha256((raw / rel).read_bytes()).hexdigest()}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def fetch(name: str, pin: bool) -> bool:
    raw = RAW / name
    files = DATASETS[name](raw)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda f: _get(f[0], raw / f[1]), files))
    rels = [rel for _, rel in files]
    got = {"files": len(rels), "bytes": sum((raw / r).stat().st_size for r in rels), "sha256": digest(raw, rels)}
    pinned = json.loads(PINNED.read_text()) if PINNED.exists() else {}
    if pin:
        pinned[name] = got
        PINNED.write_text(json.dumps(pinned, indent=1, sort_keys=True) + "\n")
        print(f"{name}: pinned {got}")
        return True
    want = pinned.get(name)
    if want is None:
        print(f"{name}: NOT PINNED (nothing to verify against); got {got}", file=sys.stderr)
        return False
    if want != got:
        print(f"{name}: CONTENT CHANGED. pinned {want}, downloaded {got}", file=sys.stderr)
        return False
    print(f"{name}: ok ({got['files']} files, {got['bytes'] / 1e6:.1f} MB, digest matches the pin)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("datasets", nargs="*", choices=list(DATASETS))
    ap.add_argument("--pin", action="store_true", help="record the digest of the downloaded data")
    args = ap.parse_args()
    ok = [fetch(n, args.pin) for n in args.datasets or DATASETS]
    return 0 if all(ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
