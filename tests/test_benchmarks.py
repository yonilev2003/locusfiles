"""The published benchmarks (benchmarks/): kept out of the package, free of local paths, and the numbers the README
quotes are the ones the published files give."""

from __future__ import annotations

import contextlib
import csv
import fnmatch
import hashlib
import importlib.util
import io
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "benchmarks"
H2H = BENCH / "headtohead-2026-12-09"


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_benchmarks_are_not_in_the_wheel_or_the_sdist():
    build = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["hatch"]["build"]["targets"]
    assert build["wheel"]["packages"] == ["src/locus"]
    assert not any(p.startswith("benchmarks") for p in build["sdist"]["only-include"])
    check = _module(ROOT / "scripts" / "check_dist_contents.py", "check_dist_contents")
    for rel in ("benchmarks/README.md", "benchmarks/headtohead-2026-12-09/results/scorer2-blind.json"):
        assert not any(fnmatch.fnmatch(rel, pat) for pat in check.SDIST_ALLOWED), rel


def test_no_benchmark_file_holds_a_local_absolute_path():
    local = re.compile(r"(?<![\w.])(?:/tmp/|/home/|/Users/|/root/|[A-Z]:\\\\Users)")
    found = []
    for path in BENCH.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".json", ".py", ".csv", ".txt"}:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if local.search(line):
                    found.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:80]}")
    assert found == []


def test_the_answer_key_is_the_frozen_one():
    frozen = re.search(r"KEY_SHA256 = ([0-9a-f]{64})", (H2H / "questions-frozen.md").read_text(encoding="utf-8"))
    assert frozen and hashlib.sha256((H2H / "key" / "answer-key.md").read_bytes()).hexdigest() == frozen.group(1)


def test_the_readme_quotes_what_the_published_head_to_head_files_give():
    summarise = _module(H2H / "summarise.py", "summarise")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        summarise.main()
    rows = {
        tuple(cells[1:3]): cells[3:]
        for line in out.getvalue().splitlines()
        if (cells := [c.strip() for c in line.split("|")]) and len(cells) == 9
    }
    assert rows[("corpus 1", "A")][:4] == ["19.5 / 19.5", "23", "96", "230 s (3.8 min)"]
    assert rows[("corpus 1", "B")][:4] == ["19 / 19", "44", "67", "292 s (4.9 min)"]
    assert rows[("corpus 1b", "A")] == ["12.5 / 12.5", "12", "4,693", "3,318 s (55.3 min)", "$13.16", ""]
    assert rows[("corpus 1b", "B")] == ["19.5 / 19.5", "44", "70", "292 s (4.9 min)", "$1.53", ""]
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for claim in (
        "44 of 46 expected paths against 23 of 46",
        "Locus answered 9.5 and 10 of 10 correctly, the filesystem server 7 and 5.5",
        "70 tool calls against 4,693, $1.53 of model cost against $13.16, 4.9 minutes against 55",
        "not a comparison with Claude Code's own Grep/Read",
        "The cost is the AI model's token cost, not a Locus price",
        "The renaming was deliberate; real folders sit between the two corpora",
    ):
        assert claim in readme, claim


def test_the_readme_quotes_what_the_published_multilingual_results_give():
    with (BENCH / "multilingual-2026-12-09" / "results.csv").open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["dataset"] == "belebele" and r["task"] == "monolingual"]
    recall = {r["lang"].split(" (")[0]: float(r["recall@5"]) for r in rows}
    assert len(recall) == 26 and {int(r["n"]) for r in rows} == {900}
    rest = [v for lang, v in recall.items() if lang != "Amharic"]
    assert round(min(rest) * 100) == 82 and round(max(rest) * 100) == 97
    assert round(recall["Hebrew"] * 100, 1) == 88.6 and round(recall["Amharic"] * 100) == 69
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert (
        "top 5 for 82–97% of questions in 25 of the 26 languages tested (900 questions each); Hebrew 88.6%, Amharic 69%"
        in readme
    )
