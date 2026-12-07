---
name: enumeration
description: Answer questions of the form list every, which files mention and how many about the user's files without claiming more than was checked. Use for any enumeration or count over their indexed files, for example every contract that mentions a client, how many notes mention a topic, or all files that contain a given ID (כל הקבצים, כמה קבצים, רשימה של כל). Uses locus_find when it is available, otherwise locus_list_sources and one search per candidate.
---

# Enumeration and counts

One `locus_search` does not prove completeness. A top-k cutoff hides matches, and a result listed without text has not been checked; a higher `top_k` adds paths to check, not text. So an answer to "list every", "which files mention" or "how many" must say what was checked.

## If `locus_find` is among the tools

`locus_find` is optional and off unless the user turned it on. Look at the tool list; if it is not there, use the next section.

1. Call `locus_find` with the exact words: a word, name, number, ID or phrase. Use `path_prefix` when the user named a folder. It matches the characters as written, ignoring case, and a space in the pattern matches any run of spaces or line breaks. Without `whole_word` it also matches inside a longer word, so set `whole_word` for names and IDs, or the count is inflated. It does not match synonyms, other wordings or other forms of a word, and it is not a regular expression.
2. Its answer says how many files it checked, how many contain the text, and what it did not check (hidden by the folder rules, left out of the index, or not reached before its time limit). Repeat all three in your answer. Do not claim more than it reports.
3. A long list comes in pages: call again with `offset`. `lines_per_file` set to 0 lists only the files and fits the most in one answer.
4. For other wordings of the same idea, also run `locus_search`. The two answer different questions: the exact text, and the meaning.

## Without `locus_find`

1. Call `locus_list_sources` with `path_prefix` set to the folder in scope, or without it for everything. Its `total` line is the exact number of indexed files in scope, counted past `limit`. That is the candidate count, M.
2. Search each sub-folder or each candidate file with `locus_search` and `path_prefix`, or read it with `locus_read_file`, until every candidate is checked. Keep a list of what you checked.
3. Do not stop and answer because the results "look sufficient".
4. Your answer is either complete (you accounted for every candidate file) or it says "checked N of M".

## Always say

- The scope: which folder, and that only indexed files are covered. Files left out of the index (the listing from `locus_list_sources` shows what was left out) and files hidden by the user's folder rules are not covered.
- Whether the match was by exact text or by meaning.
