# Head-to-head questions, corpus 1 (frozen 2026-12-05, before any run)

> **Public copy** of the frozen questions, published 2026-12-09 after the runs. Text in square brackets replaces
> internal notes (a decision reference, private repository paths, a name); nothing else differs from the original.
> SHA-256 of the original file: `9effaf084761a52fb6ecb844e9028a19b079e8c32d4e8433a2a9121edcc0160f`.

*[Internal decision reference removed]: corpus 1 of `corpus-candidates.md` [not published], `rust-lang/rfcs`, folder `text/`, commit `3413cff9191dbc3d0f3853d2dca633a48aa26fc9` (656 `.md` files, 11 MB). Protocol: `protocol.md` (pre-registered; unchanged). The answer key is stored apart from every folder an arm reads: `key/answer-key.md` in [the project's private repository]. The arms read only a read-only copy of `text/` at one fixed path. Nothing here may change after the first run except by an appended dated note.*

Mix: 4 lookup (Q1 to Q4), 4 cross-file synthesis (Q5 to Q8), 2 enumeration (Q9, Q10). Every question needs two or more files and is answerable from the corpus text alone. Questions were written from the corpus files only, before either arm ran.

Use the question text below verbatim as the prompt, in a fresh session per question.

| Q | Type | Question |
|---|---|---|
| Q1 | lookup | The RFC that plans the Rust 2021 edition says it supersedes an earlier RFC. Which RFC is that, and what is that earlier RFC's Start Date? |
| Q2 | lookup | Which RFC introduced the `union` keyword, what is its Start Date, and what is the Rust issue number given in the later RFC about union initialization and drop? |
| Q3 | lookup | The 2024 lifetime-capture-rules RFC says it updates and supersedes the behavior in its first two named earlier RFCs. What are those two RFCs' feature names and Start Dates? |
| Q4 | lookup | Of the 2024 edition RFC and the build-target-edition RFC, which one has its issue in the cargo repository, and what is the issue reference of each? |
| Q5 | synthesis | Trace the edition RFCs: the RFC that plans the 2024 edition amends one RFC, and that RFC supersedes another. Give all three RFC numbers and the tracking issue of the 2024 one. |
| Q6 | synthesis | The original `union` RFC carries a note that it has been partially superseded by something. By what, and which RFC in this corpus covers that topic, with its feature name? |
| Q7 | synthesis | Which RFC first introduced `union` and which later RFC allows `#[repr(transparent)]` on unions? Give both numbers, the start year of each, and the condition on fields that the later one requires. |
| Q8 | synthesis | For return-position `impl Trait` in traits, the 2024 lifetime-capture-rules RFC says it updates and supersedes an earlier RFC. Which RFC, what is its feature name and Start Date? |
| Q9 | enumeration | List every RFC in the corpus whose Feature Name contains the word "union". State how many you found and whether you checked all candidates. |
| Q10 | enumeration | List every RFC number that the 2024 lifetime-capture-rules RFC says it updates and supersedes, anywhere in its text. State whether you checked the whole document. |

Integrity: answer key file `[private repository]/key/answer-key.md` (published here as `key/answer-key.md`, unchanged), SHA-256 recorded below at freeze time.

```
KEY_SHA256 = 5cc514110945100212f2d2426b266febd38fdab111235c46ae600b5ac724debc
```

Not yet decided ([the maintainer] or later): the order of the arms and the two scorers (protocol: [the maintainer] plus one other person). Runs not started.
