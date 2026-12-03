# Study draft: can an assistant's context reduce misses? (human-rated, to be pre-registered before any run)

Idea (maintainer): a miss may be recoverable by what the assistant does with its context window (reading more returned text, searching again, reading a file). We cannot tell from retrieval scores; a human has to judge whether the final answer is right.

**Two different things called "miss".** (1) A retrieval miss: the labelled file is not in the first five. (2) An answer miss: the assistant's final answer is wrong or unsupported. The study measures (2) and relates it to (1).

**Design (draft).** Paired, blinded, per question.
- Questions: drawn by committed code with a fixed seed from the disambiguated test questions (so each has one valid file); only ids are committed. Nobody writes or chooses them.
- Arms (same questions, same index): bare assistant (no tools); assistant with Locus and a small context budget (few results, short excerpts); the same with a large budget (more results, longer excerpts, allowed to search again and read a file); optionally two assistant models. The context budget is the only difference between the Locus arms.
- Outcome: a human rater, blind to the arm, marks the answer correct, partly correct, wrong or unsupported against the source file; two raters on at least 25% of items for agreement (kappa). Secondary: whether the labelled file was among the files the assistant used.
- Analysis: paired difference in the share correct with a paired bootstrap interval and an exact McNemar test; also the share of retrieval misses that become correct answers.
- Sample size (rough): to detect a net 10-point difference in a paired proportion with about 25% discordant pairs, 80% power, two-sided alpha 0.05: about 195 questions per comparison. Fewer questions can only show a larger effect.
- Rules: hypotheses and the rater guide frozen before the first run; every arm that was run is reported; the assistant runs are made on the maintainer's machine (the cloud session cannot run them); no scores from non-commercial datasets are published.

**Open before it can start:** the disambiguated question set; the rater guide; who the raters are; a budget for the assistant runs.
