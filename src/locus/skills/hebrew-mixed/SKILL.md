---
name: hebrew-mixed
description: Search and answer over Hebrew, English and mixed Hebrew and English files with Locus. Use when the user writes in Hebrew, asks about Hebrew documents, or their files mix both languages (עברית, מסמכים, חיפוש בקבצים). Covers searching in both languages, Hebrew word forms, dates phrased in Hebrew, and keeping right-to-left text and file paths readable when quoting.
---

# Hebrew and mixed-language material

Locus indexes and searches Hebrew and English text. Whether a search finds a document written in the other language depends on the embedding model in use, so do not assume that a Hebrew question will find an English document, or the reverse.

## Searching

1. Search (`locus_search`) with both Hebrew and English terms and combine the results: the user's wording, the wording the document is likely to use, and the other language's version of each. One topic per call.
2. A Hebrew word often carries a prefix letter (ב, ל, כ, מ, ה, ש, ו). If one form finds nothing, try the bare word and the other forms.
3. `locus_find`, when it is available, matches the letters it is given. A bare word also matches the same word with a prefix letter attached unless `whole_word` is set, while a form that includes a prefix does not match the bare word. Search the bare word first.
4. If a Hebrew question finds nothing, repeat it in English with the terms the document would use, and the reverse, before saying the information is absent.
5. Dates: turn "אתמול", "שבוע שעבר" or "מאז יום שני" into ISO 8601 dates for `modified_after` and `modified_before`, as in the search-protocol skill.

## Answering and quoting

- Answer in the language the user wrote in, unless they ask for another.
- Quote Hebrew text exactly as returned. Do not retype it, change it, or translate inside a quotation. Mark your own translation as a translation.
- Put each file path on its own line or inside backticks. A path is left-to-right text, and in the middle of a right-to-left sentence it can display in a different order.
- Copy numbers, dates, IDs, file names and English terms inside Hebrew sentences exactly as they are.
- Cite as in the citing skill.
