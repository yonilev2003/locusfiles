---
name: citing
description: How to cite the user's files when an answer draws on Locus results. Use whenever you answer from locus_search, locus_find or locus_read_file output, and whenever the user asks where something came from (מקור, ציטוט, באיזה קובץ). Cite the path and the chunk, page or line the tool returned, quote little and exactly, and never cite text that was not returned.
---

# Citing the user's files

Every answer built on the user's files names the files it came from, so the user can open them and check.

## What to cite

- From `locus_search`: the file path and the chunk number shown on each result. When a PDF result shows a page (p.N), give the page too.
- From `locus_find` (when it is among the tools): the path with the line number it reports (plain-text files), or the chunk number and page for other formats.
- From `locus_read_file`: the path and the part you read (the character range, or the PDF pages).
- Use the path exactly as returned. Do not shorten, translate or retype it, and do not build a path from a file name.

## What not to do

- Never cite a path or a passage that you did not get from a tool result in this conversation. A result listed with "text not included" has not been read: read it first, or say that you did not.
- Do not present your inference as the file's content. Keep what the text says (a quotation or close paraphrase, with its citation) apart from what you conclude from it.
- Quote the fewest words that carry the point, copy them exactly, and mark any omission.

## Dates and conflicts

- A result's modified time is when the file last changed on disk. Say "last modified", not "written on", unless the text itself carries a date.
- When two files disagree, give both with their paths and modified times and say that they disagree. Do not pick one silently.

## When there is nothing to cite

Say that the indexed files returned nothing relevant, what you searched for and where (the folder or `path_prefix`), and that the answer is therefore not from the user's files.
