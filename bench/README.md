# bench: benchmark harness

Scripts that run one question through one "arm" (stock Claude Code tools, the reference filesystem MCP,
mcp-local-rag, or Locus) with headless Claude Code, and record tokens, tool calls and time. It is not part of the
installed package (the wheel and the sdist do not include it).

| Path | What |
|---|---|
| `harness/run_arm.py` | one question, one arm, fresh session; writes the transcript and a summary JSON |
| `harness/recorder.py` | stream-json transcript to tokens, tool calls, time; flags reads of key or question files |
| `harness/prereg.py` | writes and verifies `PREREG.md` (SHA-256 of every question file and key) |
| `harness/aggregate.py` | one row per run, or per arm: median and worst case |
| `corpora/fetch_c1.py`, `corpora/c1.sha256` | corpus C1: the RFC text folder of `rust-lang/rfcs` at one pinned commit, fetched and verified |
| `corpora/make_c2.py`, `corpora/c2/`, `corpora/c2.sha256`, `corpora/README-c2.md` | corpus C2: 32 invented Hebrew and English office files (DOCX, XLSX, PPTX, four PDFs of three kinds, cp1255 TXT, Markdown, CSV), committed with a SHA-256 manifest |
| `probe/` | three questions used only to measure what one run costs; never scored, never in a result table |

Rules the harness enforces or records:

- Same system prompt, model and effort for every arm; a fresh session per question; `--setting-sources ""`; one
  server per session.
- The corpus is used read-only at one fixed path; the answer key is stored outside every folder an arm can read.
  A run whose tool calls touch a key, a question file or this repository is listed under `suspect_paths`.
- Tokens, never money: `tokens_processed` is fresh input plus cache reads plus cache writes plus output over all
  turns. The summary has no cost field.
- Questions and keys are hashed and committed (`PREREG.md`) before the first run; a frozen question is never edited.
- Report medians and worst cases, not only means. With this few questions there is no significance language.

A result may be stated only as: "In lab tests on <corpus>, <n> questions, <scorer>: <numbers>."

```
python bench/corpora/fetch_c1.py --dest /path/to/c1
python bench/harness/run_arm.py --arm N --qid Q1 --questions bench/questions/c1.json --corpus /path/to/c1 --out runs/
python bench/harness/aggregate.py runs/ --summary
```
