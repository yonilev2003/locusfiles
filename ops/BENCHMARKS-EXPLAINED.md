# How our benchmarks work, what they can and cannot say

## The question each one answers

| Name | Question | Output | Can say | Cannot say |
|---|---|---|---|---|
| **B1** retrieval | When someone asks a question, is the file that holds the answer among the first five files returned? | recall@1, recall@5, MRR@5 with Wilson 95% intervals | "On these public English sets the engine finds the dataset's labelled file in the top five X% of the time" | A user's accuracy; anything about files or languages not in the sets |
| **B3** scale | What do 1,000 and 10,000 files cost in time, memory, disk and query latency, and can a planted item still be found? | table | cost and scale limits on the stated machine | speed on other hardware |
| **B4** no egress | Does indexing and searching make any outbound connection? | counts of attempts in three guard modes, four canaries | "none was seen in these modes" | "nothing leaves your machine" for the whole workflow (excerpts go to the assistant) |
| **B5** reproduce | Does one command rebuild the numbers from a clean checkout? | checks within stated tolerances | the numbers are re-derivable | that they are correct |
| **Lift** | Does an assistant answer more questions correctly with Locus than without, on the same drawn questions? | pass-rate difference with a paired interval | benefit for an assistant on those questions | anything until it is run (it has not been) |
| **Calibration** | Does our pipeline reproduce the score published for the model on a public task? | nDCG@10 against the model card | the pipeline is not broken | quality on our own use |
| **Multilingual check** | Does the shipped model retrieve in other languages, and does its int8 file lose against full precision? | per language recall and a paired difference | an indicative estimate (biased, local) | published language support |

## How a B1 number is made

1. A dataset gives questions with the file that holds the answer (the dataset's own label; nobody edits it).
2. The corpus is laid out as one document per file and indexed with the engine's own indexer.
3. Each question goes through the path `locus query` uses; the first five **distinct files** are kept. A hit is "the labelled file is among them"; recall@5 is the share of hits; MRR@5 averages 1/rank of the labelled file (0 if absent).
4. Queries run in freshly started processes (three loads), because the same saved index gives slightly different rankings between processes (approximate nearest-neighbour search); the median is reported with the range.
5. **Dev and test.** Choices are made on the development split only; the test split is run once with the unchanged product. Hypotheses are written before results. Intervals, never bare percentages.

## Why the headline is a lower bound

The label is one file, but many questions ("what is the percentage change in interest income from 2014 to 2015?", "what datasets are used?") fit many files equally well. About 85 to 90 of 100 sampled misses were of this kind (one reader). So the best possible score is far below 100%, a retrieval or model change of one or two points cannot be told from noise with about 1,000 questions, and the number is **good for catching regressions and comparing settings, not for describing accuracy**. A fix is a disambiguated copy of the test questions (the question names its document, rule frozen before results) and a bootstrap that resamples whole documents, not independent questions.

## The traps we try to avoid

- Tuning on the test split; trying several variants on the same dev questions and reporting the best (count them).
- Fitting one user: the maintainer's own folder scores higher than public sets, which may mean fit to one user; independent users are the test.
- Familiarity: public sets can overlap a model's training data; a high public score is partly that.
- Intervals that treat questions as independent when they cluster by document.
- Calling a batch or precision effect "quality": the shipped int8 file makes a passage's vector depend slightly on its batch; this showed as a changed top-five in two thirds of questions with recall equal within tolerance.
- Licences: a non-commercial dataset is measured internally only; its scores are not published.

## Languages

Published: English only. Measured so far: English on five datasets and one other language on one dataset, both run by the maintainer's side; the multilingual check (`bench/multilingual_check.py`) adds parallel data in ten languages and one more run locally. All of it is indicative and biased; numbers other than English stay local.
