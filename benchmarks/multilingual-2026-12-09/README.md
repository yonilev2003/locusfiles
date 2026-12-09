# Multilingual retrieval of Locus's default local model: public benchmarks, 2026-12-09

**Label: retrieval only, public passages. Measured on public benchmarks with our default model.**
Run by an agent on 2026-12-09, no paid API, everything on one machine. Not independently reproduced.

Files in this folder:

- `results.csv`: one row per language, dataset and task (`lang, family, dataset, task, n, recall@1, recall@5, mrr@10, ci_low, ci_high`). Values are fractions; `ci_low`/`ci_high` are the Wilson 95% interval of recall@5.
- `bars.png`: the chart to read. Belebele same-language recall@5 per language, sorted, with Wilson 95% whiskers, and the cross-language score (question in that language, English passages) as a diamond.
- `wordcloud.png`: a picture of the same 26 numbers as word height. Read the numbers from `bars.png` or the tables below, not from the cloud.
- `scripts/`, `logs_full.txt`, `logs_gate.txt`, `ranks/per-question-ranks.tar.gz`: the code, the run logs and the rank of the right passage for every question (see Reproducing).

## What was measured

The task is search only: given a question, rank every passage of the pool and check whether the passage the question was written about comes back in the top k. No answer is generated and nothing is reranked.

| | Belebele | XQuAD |
|---|---|---|
| Source (Hugging Face) | `facebook/belebele`, revision `c8e56b6f`, CC BY-SA 4.0 | `google/xquad`, revision `51adfef1`, CC BY-SA 4.0 |
| Questions per language | 900 | 1,190 |
| Pool searched | the 488 distinct passages of that language | the 240 distinct paragraphs of that language |
| Query text | the `question` field only (no answer options) | the `question` field |
| Gold | the passage the question belongs to | the paragraph the question belongs to |
| Alignment across languages | by (`link`, `question_number`); 13 of the 26 files are not in the English row order, so row order is not used | by XQuAD `id` |
| Languages | 21 chosen first plus 5 added (26) | all 12 |

- **Same language ("monolingual")**: question and pool in the same language.
- **Question to English ("cross_to_english")**: question in the language, pool = the 488 English Belebele passages (240 English XQuAD paragraphs); the gold is the English version of the same passage. Not computed for English itself.
- **Metrics**: recall@1, recall@5, MRR@10 (1/rank when the gold is in the top 10, else 0). Rank = 1 + the number of passages scored strictly higher than the gold. Wilson 95% interval on recall@5 with n = the number of questions. Questions share passages (900 questions over 488 passages), so these intervals are slightly too narrow, the same limitation the public README states.
- **Whole passages, not Locus chunks.** Every Belebele passage fits the model's 512-token window (longest 434 tokens). In XQuAD, 2 to 7 of the 240 paragraphs per language are longer than 512 tokens and are truncated at 512 tokens by the model; Locus itself would have split them into chunks of about 300 tokens.

## Model and code path (exactly what ships)

- Locus **0.2.0** (`locusfiles[local]` from PyPI, installed with `uv tool install`), its own Python, `import locus.ingest.embedder`. The installed `embedder.py` is byte-identical to the public source.
- `LocalEmbedder("intfloat/multilingual-e5-small")` unchanged: fastembed 0.9.1, ONNX Runtime 1.32.0.
- ONNX file **`onnx/model_qint8_avx512_vnni.onnx`** (Hugging Face revision `614241f6`, sha256 `dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88`), mean pooling, normalised, 384 dimensions.
- Prefixes from `local_prefixes()`: **`"query: "`** on questions, **`"passage: "`** on passages. Text stripped, passages embedded in length-sorted batches of 32 (`embed_documents`), each question embedded on its own (`embed_query`), as a search does. Score = dot product of the normalised vectors (cosine).
- One change, speed only: ONNX Runtime was limited to **2 threads** (Locus passes no thread count, so it uses every core). The script hands `LocalEmbedder` a fastembed `TextEmbedding` subclass whose only difference is `threads=2`.
- Machine: Linux x86_64 container, Intel Xeon @ 2.10 GHz with AVX-512 VNNI, 4 CPUs shared with other jobs. The whole run (24 Belebele languages and 12 XQuAD languages after the two-language gate) took about 26 minutes. **Timings are not representative** of a user's machine.

## Sanity gate: reproduce the published English and Hebrew numbers first

The published protocol is the one in the public README ("Retrieval quality, measured") and CHANGELOG 0.2.0: Belebele, 900 questions per language, 488 passages, recall@5. The gate was: Hebrew within 1.5 points of the published number, or stop.

| | Published, Locus's own code path, int8 file (CHANGELOG) | Published, int8 file (README table) | This run | Difference |
|---|---|---|---|---|
| English recall@5 | 96.9% | 96.9% | **97.1%** (874/900) | +0.2 pts |
| Hebrew recall@5 | 89.3% | 89.7% | **88.6%** (797/900) | -0.7 / -1.1 pts |

**Result: PASS** (Hebrew 0.7 points below the code-path figure and 1.1 below the README's int8 figure, both inside 1.5). The English-minus-Hebrew gap here is 8.6 points (published 7.6). Hebrew is 7 to 10 questions short. The cause was not isolated. Candidates, none tested: a different CPU (the published runs were probably on the Apple-silicon Mac the CHANGELOG names; dynamic int8 kernels differ by platform), a different ONNX Runtime version or thread count, or a change to the Belebele files since then. Cross-language Hebrew to English came out at 68.4%; the published 71.1% was measured with the full-precision file, so the two are not comparable.

## Results

### Belebele (900 questions, 488 passages per language; sorted by same-language recall@5)

Recall in %, Wilson 95% interval in brackets.

| Language | Code | Family | R@1 | R@5 [95% CI] | MRR@10 | Question -> English passages: R@5 [95% CI] |
|---|---|---|---|---|---|---|
| English | eng_Latn | Indo-European: Germanic | 90.1 | **97.1** [95.8, 98.0] | 93.1 | (same as left) |
| Chinese | zho_Hans | Sino-Tibetan | 87.6 | **95.1** [93.5, 96.3] | 90.8 | 78.6 [75.8, 81.1] |
| Russian | rus_Cyrl | Indo-European: Slavic | 86.8 | **95.1** [93.5, 96.3] | 90.3 | 87.2 [84.9, 89.2] |
| German | deu_Latn | Indo-European: Germanic | 87.2 | **95.0** [93.4, 96.2] | 90.7 | 90.8 [88.7, 92.5] |
| Spanish | spa_Latn | Indo-European: Romance | 87.7 | **94.9** [93.2, 96.1] | 90.6 | 90.4 [88.3, 92.2] |
| Japanese | jpn_Jpan | Japonic | 85.4 | **94.7** [93.0, 96.0] | 89.6 | 84.6 [82.0, 86.8] |
| Italian | ita_Latn | Indo-European: Romance | 86.4 | **94.7** [93.0, 96.0] | 90.0 | 88.7 [86.4, 90.6] |
| Persian | pes_Arab | Indo-European: Iranian | 85.6 | **94.1** [92.4, 95.5] | 89.5 | 82.1 [79.5, 84.5] |
| Indonesian | ind_Latn | Austronesian | 83.0 | **93.7** [91.9, 95.1] | 87.6 | 85.4 [83.0, 87.6] |
| Ukrainian | ukr_Cyrl | Indo-European: Slavic | 85.7 | **93.1** [91.3, 94.6] | 89.0 | 83.2 [80.6, 85.5] |
| Korean | kor_Hang | Koreanic | 83.4 | **92.9** [91.0, 94.4] | 87.6 | 72.0 [69.0, 74.8] |
| Portuguese | por_Latn | Indo-European: Romance | 84.0 | **92.8** [90.9, 94.3] | 87.7 | 86.7 [84.3, 88.7] |
| French | fra_Latn | Indo-European: Romance | 83.7 | **92.7** [90.8, 94.2] | 87.7 | 90.1 [88.0, 91.9] |
| Vietnamese | vie_Latn | Austroasiatic | 83.3 | **92.6** [90.7, 94.1] | 87.5 | 79.3 [76.6, 81.9] |
| Turkish | tur_Latn | Turkic | 83.4 | **92.3** [90.4, 93.9] | 87.5 | 80.2 [77.5, 82.7] |
| Thai | tha_Thai | Kra-Dai | 78.8 | **91.2** [89.2, 92.9] | 84.1 | 79.4 [76.7, 82.0] |
| Arabic | arb_Arab | Afro-Asiatic: Semitic | 79.7 | **91.1** [89.1, 92.8] | 84.4 | 77.8 [74.9, 80.4] |
| Hebrew | heb_Hebr | Afro-Asiatic: Semitic | 76.1 | **88.6** [86.3, 90.5] | 81.6 | 68.4 [65.3, 71.4] |
| Hindi | hin_Deva | Indo-European: Indo-Aryan | 76.9 | **88.3** [86.1, 90.3] | 82.1 | 83.3 [80.8, 85.6] |
| Bengali | ben_Beng | Indo-European: Indo-Aryan | 72.4 | **87.8** [85.5, 89.8] | 78.8 | 79.0 [76.2, 81.5] |
| Marathi | mar_Deva | Indo-European: Indo-Aryan | 73.6 | **86.7** [84.3, 88.7] | 79.2 | 77.3 [74.5, 79.9] |
| Tamil | tam_Taml | Dravidian | 70.0 | **85.9** [83.5, 88.0] | 77.1 | 71.7 [68.6, 74.5] |
| Swahili | swh_Latn | Niger-Congo | 69.9 | **84.8** [82.3, 87.0] | 76.6 | 64.0 [60.8, 67.1] |
| Telugu | tel_Telu | Dravidian | 64.8 | **82.4** [79.8, 84.8] | 72.6 | 72.7 [69.7, 75.5] |
| Urdu | urd_Arab | Indo-European: Indo-Aryan | 65.2 | **82.2** [79.6, 84.6] | 72.3 | 73.9 [70.9, 76.7] |
| Amharic | amh_Ethi | Afro-Asiatic: Semitic | 49.3 | **69.2** [66.1, 72.2] | 58.0 | 57.7 [54.4, 60.9] |

- The 21 languages chosen first range from 82.2% (Urdu) to 97.1% (English), mean 91.3%. With the 5 added ones (Persian, Ukrainian, Thai, Swahili, Amharic) the 26 average 90.3%; Amharic, at 69.2%, is the only language under 80%.
- Weakest five, same language: Amharic 69.2, Urdu 82.2, Telugu 82.4, Swahili 84.8, Tamil 85.9. The Wilson intervals of Urdu, Telugu, Swahili and Tamil overlap, so their order among themselves is not established.
- Searching English passages with a question in another language is weaker for every language: mean 79.4% over the 25, from 57.7% (Amharic) to 90.8% (German). The drop from same-language search ranges from 2.6 points (French) to 20.9 (Korean); Swahili (20.8), Hebrew (20.1) and Chinese (16.6) also lose more than 15.
- The 26 languages are not independent samples: the same 900 questions and 488 passages, translated.

### XQuAD cross-check (1,190 questions, 240 paragraphs per language; sorted by same-language recall@5)

| Language | Code | R@1 | R@5 [95% CI] | MRR@10 | Question -> English paragraphs: R@5 | Belebele R@5, same language |
|---|---|---|---|---|---|---|
| English | en | 94.7 | **99.7** [99.3, 99.9] | 96.8 | (same as left) | 97.1 |
| Spanish | es | 92.4 | **99.0** [98.2, 99.4] | 95.4 | 98.3 | 94.9 |
| Russian | ru | 90.3 | **98.9** [98.1, 99.4] | 94.1 | 96.1 | 95.1 |
| German | de | 90.8 | **98.5** [97.6, 99.0] | 94.4 | 97.6 | 95.0 |
| Romanian | ro | 90.8 | **98.5** [97.6, 99.0] | 94.2 | 97.0 | not in our Belebele set |
| Hindi | hi | 89.2 | **98.3** [97.4, 98.9] | 93.3 | 95.7 | 88.3 |
| Thai | th | 87.3 | **98.3** [97.4, 98.9] | 92.3 | 92.4 | 91.2 |
| Chinese | zh | 90.3 | **98.3** [97.4, 98.9] | 94.0 | 90.4 | 95.1 |
| Vietnamese | vi | 90.3 | **98.2** [97.2, 98.8] | 93.8 | 91.6 | 92.6 |
| Turkish | tr | 88.3 | **97.9** [96.9, 98.6] | 92.5 | 92.3 | 92.3 |
| Greek | el | 87.5 | **97.6** [96.6, 98.4] | 91.8 | 92.5 | not in our Belebele set |
| Arabic | ar | 86.2 | **97.3** [96.2, 98.1] | 91.1 | 89.7 | 91.1 |

- XQuAD is much easier for this task: all 12 languages are between 97.3% and 99.7%, against a smaller pool (240) of longer paragraphs, and its questions were written by people looking at the paragraph, so they share more words with it than Belebele's do. It is a check that nothing is broken outside Belebele, not a second estimate of the same quantity.
- The two orderings agree only loosely: Spearman rank correlation 0.69 over the 10 languages in both sets (with XQuAD close to its ceiling). Hindi is the clearest disagreement: 88.3% on Belebele, 98.3% on XQuAD.
- Cross-language on XQuAD: 89.7% (Arabic) to 98.3% (Spanish), mean 94.0%.

## How to quote these numbers

Use this wording, with the label, and nothing stronger: **"measured on public benchmarks with our default model"**. For example: "On the public Belebele benchmark (900 questions per language, search only), Locus's default local model put the right passage in the top 5 for 82% to 97% of questions in each of the 21 languages we tested; searching English passages with a question in another language scored lower (68% to 91% for those 20 non-English languages). Measured by us, not independently reproduced."

Do not claim:

- quality on anyone's real files or folders, at scale, or in mixed-language folders (not tested);
- "works in every language", "100 languages", or anything about languages not in the tables (Amharic shows what an untested language can look like);
- a ranking of languages by use. The chart title "Popular languages in the LLM world (our selection)" is our choice of languages, not a statistic about speakers or usage, and must not be reworded to "most spoken languages";
- that an assistant's final answer is correct, or anything about latency.

## Caveats

- **Benchmark passages are short, clean and well-formed** (FLORES-200 passages from Wikinews, Wikijunior and Wikivoyage for Belebele; Wikipedia paragraphs for XQuAD), in pools of 488 and 240. Real folders hold thousands of chunks of messy, mixed-format text; these numbers do not transfer to them.
- **No reranker, no hybrid keyword search, no chunking**: whole passages ranked by one embedding model. Locus itself chunks files at about 300 tokens.
- **Not independently reproduced.** Run once, by an agent, on one machine. The Hebrew result sits 0.7 to 1.1 points below the published figures for reasons not isolated (see the sanity gate).
- Wilson intervals treat questions as independent; they share passages, so the intervals are slightly too narrow. The 26 languages are translations of one set, not independent tests.
- int8 results can differ slightly across CPUs; this run was on x86-64 with AVX-512 VNNI.
- Colour: 15 families cannot all be told apart by colour, and certainly not under colour-vision deficiency. In `bars.png` the family is also written next to each language, so colour is only a secondary cue there. The six families with more than one language use reference categorical hues, checked with the dataviz palette validator: adjacent pairs pass, but gold and green fall in the 6-8 colour-vision floor band, acceptable only because the family is also written; the orange and gold fills are below 3:1 contrast on white, which the text labels relieve. In `wordcloud.png` the legend is the only key.
- Word cloud: word height is exactly proportional to recall@5 (font size = round(80 x recall / 97.1%) on the cloud's canvas), but long names (Vietnamese, Portuguese) look bigger than short ones (Thai, Urdu) at the same height. That is why the cloud is not the chart to read numbers from.

## Reproducing

The scripts, the run logs and the per-question ranks are in this folder (`scripts/`, `logs_*.txt`, `ranks/per-question-ranks.tar.gz`): `run_bench.py` (runs inside the Locus 0.2.0 Python: `python -I run_bench.py DATA OUT belebele|xquad LANG...`, writes a summary JSON and a per-question rank file per language) and `make_report.py` (matplotlib 3.11 and wordcloud 1.9.6 in a separate venv; writes `results.csv` and both charts). The data are the Hugging Face files named above, downloaded with `huggingface_hub` (XQuAD needed `HF_HUB_DISABLE_XET=1`, as the Xet transfer failed through this sandbox's proxy).
