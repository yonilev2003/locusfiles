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
| Licence | **CC BY-NC 4.0, verified 2026-12-01.** The dataset card `PatronusAI/financebench` on Hugging Face (public, not gated, last modified 2024-11-17) carries the tag `cc-by-nc-4.0`, read through the Hub API. SPDX lists `CC-BY-NC-4.0` (Creative Commons Attribution Non Commercial 4.0 International; not OSI-approved). The legal code (creativecommons.org) grants the right to reproduce and share the material and adapted material "for NonCommercial purposes only", defines NonCommercial as "not primarily intended for or directed towards commercial advantage or monetary compensation", and requires attribution. The GitHub repository has no licence file of its own (`LICENSE`, `LICENSE.md`, `LICENSE.txt`, `license.md`, `COPYING` return 404 on `main`; `LICENSE` on `master`). The PDFs are public SEC filings; `financebench_document_information.jsonl` gives each one's original `doc_link`. |
| Used for | B1 and Lift: question text, gold answer and `doc_name` (the expected file is `pdfs/<doc_name>.pdf`). One `doc_name` per question; no question in the sample has evidence in a second document. |
| Decision (maintainer, 2026-12-01) | **Internal measurement only.** No FinanceBench score is published or used in marketing, named or unnamed: the licence restricts the use, not the naming, so leaving the name out would not change that. Nothing from the dataset is committed; `bench/fetch.py` downloads it for local use. Published headline numbers come from datasets under MIT or CC BY. This is a reading of the licence text, not legal advice. |

### ParaShoot (non-English, Wikipedia question answering)

| | |
|---|---|
| Source | https://github.com/omrikeren/ParaShoot, files fetched from `raw.githubusercontent.com/omrikeren/ParaShoot/master/data/{train,dev,test}.json` |
| Paper | Keren and Levy, MRQA workshop 2021, arXiv:2109.11314 (not opened: blocked) |
| Size | README: 3,038 items over 493 articles (train 1,792, dev 221, test 1,025). The files are a flat list of `{title, context, question, answers, id}`. |
| Licence | **Unclear, so treated as restricted.** No licence file in the repository (same names as above, `main` and `master`), none in the README, and the maintainer's note says the Hugging Face page shows no licence tag (not re-checked). The contexts are Wikipedia text, which Wikipedia publishes under CC BY-SA, but whether the annotators' questions and answers carry their own terms is not stated anywhere I could read. |
| Used for | B1 and Lift: the 1,025 test-split questions. The expected file is the article's file (one file per Wikipedia article title, built by `bench/b1.py` from the paragraphs of all three splits; articles from train and dev serve as distractors, their questions are not used). |

## Looked at and not used

| Dataset | Why not |
|---|---|
| HeQ (https://github.com/NNLP-IL/Hebrew-Question-Answering-Dataset) | The repository's `LICENSE` is the full text of Creative Commons Attribution 4.0 International, which is better than ParaShoot's position. But the repository holds only the README, the licence and a quality-control notebook that downloads a sample from Google Drive; about 270 guessed data paths (folder and file names under `main` and `master`) all returned 404, and archive and tree downloads of that repository are refused by the sandbox. The data is presumably on Hugging Face, which is blocked. Whether that CC BY covers the Geektime articles in HeQ is not stated. If the maintainer fetches it elsewhere, it is a better set in the same language than ParaShoot. |
| BEIR FiQA / SciFact | The files are hosted on `public.ukp.informatik.tu-darmstadt.de` and Hugging Face (blocked); the SciFact S3 tarball returns 403. The BEIR repository (Apache-2.0 code) contains no data. Optional in the task, skipped. |

## Candidates for later (looked at 2026-12-01, not used yet)

What I read: licence files and READMEs on `raw.githubusercontent.com`, the counts by downloading the data and counting, other statements from search results (marked). Reachability is from the sandbox this was checked in; the maintainer's machine may reach more (Hugging Face in particular).

| Dataset | Licence, and how I know | Size (counted unless marked) | Hosting / reachable here | Fit and caveats |
|---|---|---|---|---|
| FinQA | MIT: `LICENSE` file in the repository (czyssrs/FinQA) | 8,281 questions (train 6,251, dev 883, test 1,147) over 2,789 distinct report pages from 799 reports | GitHub raw: yes | Each document is one report page, already extracted to text and a table (not a PDF), so the PDF parser is not exercised. The expected file is the page (`filename`). Whether a question names its company, and so whether the page is the only right answer, was not measured. |
| TAT-QA | MIT: `LICENSE` file in the repository (NExTplusplus/TAT-QA). The data's own terms are not stated separately in what I read. | 16,552 questions (train 13,215, dev 1,668, test 1,669) over 2,757 table-plus-text contexts | GitHub raw: yes (test labels released January 2024) | Same shape as FinQA, with no document ids: a context is the unit. Many questions probably do not name a company (not measured). |
| QASPER | CC BY 4.0 per the dataset card, **read through a search result only** (the archive's own README states no licence) | 5,049 questions over 1,585 NLP papers (train 2,593 / 888 papers, dev 1,005 / 281, test 1,451 / 416) | `qasper-dataset.s3.us-west-2.amazonaws.com`: yes | Full-text papers as structured JSON, one file per paper. Questions were written from title and abstract, so some ("what datasets are used?") fit many papers: at corpus level the label is not always unique (not measured). |
| HeQ | CC BY 4.0: `LICENSE` file in its GitHub repository, and the `cc-by-4.0` tag on its Hugging Face mirror (search result) | 30,147 questions; Hugging Face card (search result, not checked): train 27,142, validation 1,501, test 1,504. Wikipedia and Geektime news in similar numbers. | Data on Hugging Face only: blocked here | The best candidate in its language by size and licence. Whether the CC BY covers the Geektime articles is not stated. |
| Belebele (one language of 122) | The README has a License section that I did not read | 900 questions over 488 passages, in 122 languages with the same passages and questions in each, English included | `dl.fbaipublicfiles.com`: blocked here | The same questions in two languages allow a controlled language comparison. Small corpus of short passages. Test only (the authors say not to train on it). |
| MKQA | Code: Apache-2.0 (`LICENSE`). The data's terms: not read. | 10,000 queries in 26 languages | GitHub: yes | Answers only, no documents: unusable for file retrieval without building a corpus. |
| LegalBench-RAG | CC BY 4.0 per **one secondary source**, not checked in its repository | 6,858 queries over legal documents of more than 79 million characters (search result) | not checked | Closest to "files on disk" with labelled passages; hosting not checked. |

## Embedding model

The product's default model is `intfloat/multilingual-e5-small`, downloaded from `huggingface.co`, which is blocked in this sandbox. Every number produced here uses the deterministic test embedder and says so. Licence of the model weights: not checked here (the security pack owns that inventory).
