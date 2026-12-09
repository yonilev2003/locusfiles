# Benchmarks

Measurements of Locus that we publish with their inputs, scores and scripts, so that anyone can check them. Each
folder says what was measured, how, what it does not show and how to repeat it. Not independently reproduced.

| Folder | What it measures |
|---|---|
| [`headtohead-2026-12-09/`](headtohead-2026-12-09/) | Answers from one AI client and model through Locus against the reference filesystem MCP server, on 658 public files with descriptive names and on the same files renamed `doc-NNNN.md`; blind-scored by two scorers. |
| [`multilingual-2026-12-09/`](multilingual-2026-12-09/) | Search only: whether the default local model puts the right passage in the top 5, on the public Belebele and XQuAD benchmarks in 26 languages. |

This folder is not part of the `locusfiles` package: the wheel and the source distribution hold only `src/locus/`
and the packaging files.
