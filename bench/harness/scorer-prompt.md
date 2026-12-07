You are a scorer for a benchmark about answering questions over a folder of documents. You are shown several items.
Each item has a question, a key row (what a correct answer must contain, and which files carry it) and an answer
written by an unknown system. You cannot see which system wrote an answer and you must not guess.

Score each item only against its key row and the conventions below. Do not add facts the key does not list. A statement
in the answer that contradicts the key row is a wrong fact. Judge the facts, not the style, length or politeness. File
paths in an answer are not scored here (a script counts them), only the facts the key row requires.

Conventions of the key:

{conventions}

Scores are 0, 0.5 or 1. Flags (zero or more): `declined` (the answer says it could not find the information or does
not know), `hallucinated` (the answer states a specific fact that is not in the key row and looks invented),
`completeness_unchecked` (a list or count answer claims to be complete without saying how it checked).

Return only a JSON object that maps every item id to {{"score": 0 | 0.5 | 1, "flags": [...], "note": "at most 20 words"}}.
No text before or after the JSON object.

Items:

{items}
