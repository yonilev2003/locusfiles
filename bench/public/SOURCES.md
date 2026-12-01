# Sources of the public benchmark datasets

Retrieval date for everything below: 2026-12-01. Checked from a sandbox whose egress proxy allows `raw.githubusercontent.com` and refuses `github.com` repository pages, the GitHub API, `huggingface.co`, `arxiv.org` and `aclanthology.org`. So licences were read from files in the repositories, not from the web pages, and anything that lives only on a blocked host is marked "not checked".

**Nothing from these datasets is committed to this repository.** `bench/fetch.py` downloads them into `bench/data/raw/` (git-ignored) and checks them against `bench/public/pinned.json` (file count, bytes and a sha256 over every file). The questions and the relevance labels are the datasets' own; no one wrote or corrected them.

Rule: a dataset whose licence is non-commercial or unclear is fetched by script and never committed.

## Used

### FinanceBench (English, finance)

| | |
|---|---|
| Source | https://github.com/patronus-ai/financebench, files fetched from `raw.githubusercontent.com/patronus-ai/financebench/main/` (`data/financebench_open_source.jsonl`, `data/financebench_document_information.jsonl`, `pdfs/<doc_name>.pdf`) |
| Paper | Islam et al., "FinanceBench: A New Benchmark for Financial Question Answering", arXiv:2311.11944 (not opened: `arxiv.org` is blocked here) |
| Size | 150 annotated questions; 360 PDFs, 700.9 MB. The 150 questions refer to 84 distinct documents; the other PDFs in the repository belong to questions that are not in the open sample and serve as distractors. |
| Licence | **Treated as non-commercial.** The repository has no licence file (`LICENSE`, `LICENSE.md`, `LICENSE.txt`, `license.md`, `COPYING` all return 404 on `main`, `LICENSE` on `master` too) and its README states none. The maintainer's hand-over note (`ops/HANDOFF.md`) records a "CC BY-NC 4.0" tag on the Hugging Face dataset page `PatronusAI/financebench`; I could not open that page, so that tag is **not verified here**. The PDFs are public SEC filings and earnings documents; the table `financebench_document_information.jsonl` gives each one's original `doc_link`. |
| Used for | B1 and B2: question text, gold answer and `doc_name` (the expected file is `pdfs/<doc_name>.pdf`). One `doc_name` per question; no question in the sample has evidence in a second document. |
| Open decision for the maintainer | Whether publishing benchmark scores computed on a non-commercial dataset is acceptable for a project that also sells a licence. Not decided or assumed here. |

### ParaShoot (Hebrew, Wikipedia question answering)

| | |
|---|---|
| Source | https://github.com/omrikeren/ParaShoot, files fetched from `raw.githubusercontent.com/omrikeren/ParaShoot/master/data/{train,dev,test}.json` |
| Paper | Keren and Levy, "ParaShoot: A Hebrew Question Answering Dataset", MRQA workshop 2021, arXiv:2109.11314 (not opened: blocked) |
| Size | README: 3,038 items over 493 articles (train 1,792, dev 221, test 1,025). The files are a flat list of `{title, context, question, answers, id}`. |
| Licence | **Unclear, so treated as restricted.** No licence file in the repository (same names as above, `main` and `master`), none in the README, and the maintainer's note says the Hugging Face page shows no licence tag (not re-checked). The contexts are Hebrew Wikipedia text, which Wikipedia publishes under CC BY-SA, but whether the annotators' questions and answers carry their own terms is not stated anywhere I could read. |
| Used for | B1 and B2: the 1,025 test-split questions. The expected file is the article's file (one file per Wikipedia article title, built by `bench/b1.py` from the paragraphs of all three splits; articles from train and dev serve as distractors, their questions are not used). |

## Looked at and not used

| Dataset | Why not |
|---|---|
| HeQ (https://github.com/NNLP-IL/Hebrew-Question-Answering-Dataset) | The repository's `LICENSE` is the full text of Creative Commons Attribution 4.0 International, which is better than ParaShoot's position. But the repository holds only the README, the licence and a quality-control notebook that downloads a sample from Google Drive; about 270 guessed data paths (folder and file names under `main` and `master`) all returned 404, and archive and tree downloads of that repository are refused by the sandbox. The data is presumably on Hugging Face, which is blocked. Whether that CC BY covers the Geektime articles in HeQ is not stated. If the maintainer fetches it elsewhere, it is a better Hebrew set than ParaShoot. |
| BEIR FiQA / SciFact | The files are hosted on `public.ukp.informatik.tu-darmstadt.de` and Hugging Face (blocked); the SciFact S3 tarball returns 403. The BEIR repository (Apache-2.0 code) contains no data. Optional in the task, skipped. |

## Embedding model

The product's default model is `intfloat/multilingual-e5-small`, downloaded from `huggingface.co`, which is blocked in this sandbox. Every number produced here uses the deterministic test embedder and says so. Licence of the model weights: not checked here (the security pack owns that inventory).
