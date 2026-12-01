"""Dataset conversion (bench/corpora.py) on canned data: one file per article, the test questions only, stable files.
No network and no dataset download."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import corpora  # noqa: E402


def _para(path: Path, split: str, rows: list[tuple[str, str, str, str]]) -> None:
    data = [
        {"title": t, "context": c, "question": q, "answers": {"text": [a], "answer_start": [0]}, "id": f"{split}-{i}"}
        for i, (t, c, q, a) in enumerate(rows)
    ]
    path.joinpath(f"{split}.json").write_text(json.dumps({"version": "x", "data": data}), encoding="utf-8")


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    folder = tmp_path / "raw" / "parashoot"
    folder.mkdir(parents=True)
    return folder


def test_parashoot_makes_one_file_per_article_and_asks_only_the_test_questions(raw, tmp_path):
    _para(raw, "train", [("Alpha", "alpha one", "q?", "x"), ("Beta", "beta one", "q?", "x")])
    _para(raw, "dev", [("Alpha", "alpha two", "q?", "x")])
    _para(raw, "test", [("Alpha", "alpha one", "who?", "ans-a"), ("Gamma", "gamma one", "where?", "ans-g")])
    root, qs = corpora.parashoot()
    files = sorted(f.name for f in root.iterdir())
    assert len(files) == 3  # Alpha (merged across splits), Beta, Gamma
    assert {q.text for q in qs} == {"who?", "where?"}  # train and dev questions are not asked
    assert {q.key_fact for q in qs} == {"ans-a", "ans-g"}
    alpha = next(q for q in qs if q.text == "who?")
    body = (root / alpha.expected).read_text("utf-8")
    assert body.startswith("# Alpha") and "alpha one" in body and "alpha two" in body
    assert body.count("alpha one") == 1  # a paragraph shared by two items appears once
    assert all(q.language == "non-en" for q in qs)


def test_parashoot_rebuild_is_stable_and_removes_stale_files(raw):
    _para(raw, "train", [("Alpha", "alpha", "q?", "x")])
    _para(raw, "dev", [])
    _para(raw, "test", [("Alpha", "alpha", "who?", "a")])
    root, _ = corpora.parashoot()
    (root / "stale.txt").write_text("left over", encoding="utf-8")
    kept = next(root.glob("a-*.txt"))
    before = kept.stat().st_mtime_ns
    root, _ = corpora.parashoot()
    assert not (root / "stale.txt").exists()
    assert kept.stat().st_mtime_ns == before  # unchanged content is not rewritten, so the index stays valid


def test_financebench_ids_and_expected_files(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    data = tmp_path / "raw" / "financebench" / "data"
    data.mkdir(parents=True)
    rows = [
        {"financebench_id": "financebench_id_00002", "question": "q2?", "answer": "a2", "doc_name": "ACME_2020_10K"},
        {"financebench_id": "financebench_id_00001", "question": "q1?", "answer": "a1", "doc_name": "ACME_2019_10K"},
    ]
    (data / "financebench_open_source.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    root, qs = corpora.financebench()
    assert root == tmp_path / "raw" / "financebench" / "pdfs"
    assert [(q.id, q.expected, q.language) for q in qs] == [
        ("fb-00001", "ACME_2019_10K.pdf", "en"),
        ("fb-00002", "ACME_2020_10K.pdf", "en"),
    ]


# --- FinQA, QASPER, the combined folder and the split switch ----------------------------------------------------------


def _finqa_item(item_id: str, filename: str, question: str, answer: str, pre="Before the table.", post="After it."):
    return {
        "id": item_id,
        "filename": filename,
        "pre_text": [pre],
        "post_text": [post],
        "table": [["year", "2019", "2018"], ["revenue", "10", "8"]],
        "qa": {"question": question, "answer": answer},
    }


@pytest.fixture
def finqa_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    raw = tmp_path / "raw" / "finqa"
    raw.mkdir(parents=True)
    data = {
        "train": [_finqa_item("ACME/2019/page_3.pdf-1", "ACME/2019/page_3.pdf", "What was revenue in 2019?", "10")],
        "dev": [_finqa_item("BETA/2018/page_9.pdf-1", "BETA/2018/page_9.pdf", "What changed from 2018?", "2")],
        "test": [
            _finqa_item("GAMMA/2017/page_1.pdf-2", "GAMMA/2017/page_1.pdf", "Growth rate in 2017?", "5%", "Pre G."),
            _finqa_item("GAMMA/2017/page_1.pdf-3", "GAMMA/2017/page_1.pdf", "Revenue in 2017?", "9", "Pre G."),
        ],
    }
    for name, items in data.items():
        (raw / f"{name}.json").write_text(json.dumps(items), encoding="utf-8")
    return raw


def test_finqa_makes_one_file_per_page_with_text_table_and_text(finqa_raw, tmp_path):
    root, qs = corpora.finqa("test")
    assert sorted(f.name for f in root.iterdir()) == [
        "ACME__2019__page_3.txt",
        "BETA__2018__page_9.txt",
        "GAMMA__2017__page_1.txt",
    ]  # pages of every split are in the corpus; two questions share one page
    page = (root / "GAMMA__2017__page_1.txt").read_text("utf-8")
    assert page.index("Pre G.") < page.index("revenue | 10 | 8") < page.index("After it.")
    assert [(q.id, q.expected, q.key_fact, q.language) for q in qs] == [
        ("fq-GAMMA_2017_page_1.pdf-2", "GAMMA__2017__page_1.txt", "5%", "en"),
        ("fq-GAMMA_2017_page_1.pdf-3", "GAMMA__2017__page_1.txt", "9", "en"),
    ]


def test_the_split_switch_picks_the_questions_and_never_the_documents(finqa_raw):
    root_dev, dev = corpora.finqa("dev")
    root_test, test = corpora.finqa("test")
    assert [q.expected for q in dev] == ["BETA__2018__page_9.txt"] and len(test) == 2
    assert root_dev == root_test and len(list(root_dev.iterdir())) == 3


def _tgz(path: Path, members: dict[str, dict | str]) -> None:
    import io
    import tarfile

    with tarfile.open(path, "w:gz") as tar:
        for name, body in members.items():
            data = (body if isinstance(body, str) else json.dumps(body)).encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def _paper(title: str, qas: list[dict]) -> dict:
    return {
        "title": title,
        "abstract": f"Abstract of {title}.",
        "full_text": [{"section_name": "Intro", "paragraphs": ["First paragraph.", "Second paragraph."]}],
        "qas": qas,
    }


def _answer(**kw):
    return {"answer": {"unanswerable": False, "extractive_spans": [], "free_form_answer": "", "yes_no": None, **kw}}


@pytest.fixture
def qasper_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    raw = tmp_path / "raw" / "qasper"
    raw.mkdir(parents=True)
    train = {"1001.0001": _paper("Train paper", [{"question_id": "q-t", "question": "Which data?", "answers": []}])}
    dev = {
        "2002.0002": _paper(
            "Dev paper",
            [
                {"question_id": "q-a", "question": "Is it big?", "answers": [_answer(yes_no=True)]},
                {"question_id": "q-b", "question": "Which spans?", "answers": [_answer(extractive_spans=["x", "y"])]},
                {"question_id": "q-c", "question": "Anything?", "answers": [_answer(unanswerable=True)]},
                {"question_id": "q-d", "question": "Explain.", "answers": [_answer(free_form_answer="Because.")]},
            ],
        )
    }
    test = {"3003.0003": _paper("Test paper", [{"question_id": "q-e", "question": "Why?", "answers": []}])}
    _tgz(
        raw / "qasper-train-dev-v0.3.tgz",
        {"qasper-train-v0.3.json": train, "qasper-dev-v0.3.json": dev, "README.md": "x"},
    )
    _tgz(
        raw / "qasper-test-and-evaluator-v0.3.tgz",
        {"qasper-test-v0.3.json": test, "qasper_evaluator.py": "# code", "../../outside.json": "{}"},
    )
    return raw


def test_qasper_makes_one_file_per_paper_and_a_key_fact_for_every_answer_kind(qasper_raw, tmp_path):
    root, qs = corpora.qasper("dev")
    assert sorted(f.name for f in root.iterdir()) == ["1001.0001.txt", "2002.0002.txt", "3003.0003.txt"]
    text = (root / "2002.0002.txt").read_text("utf-8")
    assert (
        text.startswith("Dev paper\n\nAbstract of Dev paper.")
        and "## Intro\nFirst paragraph.\nSecond paragraph." in text
    )
    assert [(q.id, q.key_fact) for q in qs] == [
        ("qs-q-a", "yes"),
        ("qs-q-b", "x; y"),
        ("qs-q-c", "unanswerable"),
        ("qs-q-d", "Because."),
    ]
    assert all(q.expected == "2002.0002.txt" for q in qs)


def test_qasper_reads_only_the_three_data_files_from_the_archives(qasper_raw, tmp_path):
    corpora.qasper("test")
    extracted = sorted(p.name for p in (qasper_raw / "extracted").iterdir())
    assert extracted == ["qasper-dev-v0.3.json", "qasper-test-v0.3.json", "qasper-train-v0.3.json"]
    assert not (tmp_path / "outside.json").exists() and not (qasper_raw.parent.parent / "outside.json").exists()


def test_combined_puts_both_corpora_in_one_folder_with_prefixed_paths(finqa_raw, qasper_raw, tmp_path):
    root, qs = corpora.combined("dev")
    names = sorted(str(p.relative_to(root)) for p in root.rglob("*.txt"))
    assert names[:2] == ["finqa/ACME__2019__page_3.txt", "finqa/BETA__2018__page_9.txt"] and len(names) == 6
    assert {q.expected.split("/")[0] for q in qs} == {"finqa", "qasper"} and len(qs) == 5
    assert all((root / q.expected).is_file() for q in qs)


def test_a_dataset_without_a_development_split_refuses_it(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    with pytest.raises(SystemExit, match="no development split"):
        corpora.financebench("dev")


def test_the_original_pair_stays_what_all_and_the_committed_draw_mean():
    assert corpora.GROUPS["all"] == ("financebench", "parashoot")
    assert set(corpora.DATASETS) >= {"financebench", "parashoot", "finqa", "qasper", "combined"}
    assert corpora.FETCH_DEPENDENCIES["combined"] == ("finqa", "qasper")
