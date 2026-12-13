# Measurement roadmap

Everything on this page is planned and not yet measured; none of it is a result, and none of it has a date. When an
item is done, its own folder in `benchmarks/` will publish the inputs, scores and scripts, as the existing folders do,
and this page will link to it.

## More questions per corpus

Later rounds will ask more questions per corpus than the ten English questions of the published head-to-head
benchmark, written and frozen before the runs, so that a single question will move the score less.

## More corpora and more languages

Later rounds will add corpora that look more like real folders (mixed file types, uneven file names, several
languages) and questions in languages other than English. Answer quality over such folders is not yet measured; the
published multilingual benchmark will remain a search-only measurement on clean public passages.

## Repeat counts

Each arm of a future round will run more than twice, and its results will show how much the scores, tool calls, cost
and time vary from run to run. Variation beyond two runs is not yet measured.

## A comparison with Claude Code's own search

A future round will compare Locus with Claude Code's built-in file tools (its own search and file reading), using the
same questions, model and scoring for both. This comparison is not yet measured; the published head-to-head benchmark
will stay what it is, a comparison with the reference filesystem MCP server with the client's built-in tools off.

## A human scoring sample

A future round will have a sample of answers scored by people who will not know which arm produced them, alongside
the AI scorers, and will publish how often the two agree. Agreement between human and AI scoring is not yet measured.

## Independent reproduction

People outside the project will be invited to rerun a benchmark from its published folder, and their results will be
linked here whatever they find. Whether an outside rerun gives the same scores is not yet measured.

## Retrieval-only ablations

Separately from end-to-end answers, future measurements will change one part of search at a time (chunk size, the
embedding model, the number of results returned, a keyword (BM25) baseline next to the embeddings) and will report how
retrieval alone changes on a fixed set of files and questions. The effect of each setting on Locus's own chunked
retrieval is not yet measured beyond the multilingual benchmark's comparison of models and a keyword baseline on whole
public passages.
