# Should Locus train, fine-tune or swap its embedding model? (decision of 2026-12-03)

Method: five analysts, one per option (improve the pipeline around the current model; swap to another pre-trained model; fine-tune the current model; train from scratch; no model work), each written without seeing the others and without an earlier conclusion; then three judges with different lenses (scientific validity, feasibility by 2026-12-10 on 4 CPU cores and an occasionally available laptop, honesty and value). Their analyses are estimates, not measurements: where a number is a guess it is labelled so below.

**Result, unanimous on the first place:** no model work before the 2026-12-08 freeze (scores 8.5, 7.5 and 8.5 out of 10); pipeline changes 5 to 6.5; swapping the model 4 to 5; fine-tuning 2.5 to 3.5; training from scratch 0.5.

Why:
1. **The instrument cannot show a model effect.** About 85 to 90 percent of the sampled misses on the public sets are questions that name no document, so file-level recall@5 is a lower bound and differences of one or two points are not distinguishable from label noise with about 1,000 questions per set.
2. **No training run exists**, so no text may say "trained" or "fine-tuned"; the repository has no training code.
3. **Time and compute:** one week, 4 CPU cores, no GPU; a clean train, development and test discipline for a fine-tune does not fit before the freeze.

What the judges asked for instead (to do before any model work):
- Repair the instrument: a disambiguated copy of the test questions (the question names its document, rule frozen before any result), and a cluster bootstrap by filing or paper instead of intervals that treat questions as independent.
- One pre-registered, inference-only multilingual check: about five languages from a public set with a verified licence, the shipped int8 file against the full-precision file, paired difference with a bootstrap interval, labelled indicative and biased; English remains the only language whose numbers are published.
- Five to eight independent users, pre-registered, using their own files (the product was only ever tried by its author on his own data).
- The full-precision file as an **opt-in** setting (470 MB instead of 118 MB; slower to index, not yet timed; needs a re-index), because it removes the batch dependence of the vectors and recovers about 1.3 to 1.7 nDCG@10 points on one task.
- A fine-tune only as a gated, unshipped experiment, after the freeze and only if the repaired instrument shows headroom.

Unknowns recorded by the judges: every speed and size ratio for larger models, the throughput of CPU training, and the gains claimed for hybrid retrieval or a reranker were guesses; the licences of public multilingual sets were not verified here; the int8 loss was measured on one task only.
