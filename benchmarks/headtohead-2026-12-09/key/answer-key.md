# Answer key (head-to-head, corpus 1: rust-lang/rfcs `text/`, commit 3413cff9191dbc3d0f3853d2dca633a48aa26fc9)

*Frozen 2026-12-05 before any run. Keep this file out of every folder an arm reads (arms read only the corpus copy). Facts below were checked against the files at the commit above. Paths are relative to `text/`. Scoring follows `protocol.md`: correct = all required facts, no wrong fact.*

| Q | Required facts | Expected paths |
|---|---|---|
| Q1 | RFC 3085 (2021 edition) says it supersedes **RFC 2052** (feature name N/A, "epochs"); RFC 2052 Start Date **2017-06-26** | `3085-edition-2021.md`, `2052-epochs.md` |
| Q2 | `union` was introduced by **RFC 1444** (Start Date **2015-12-29**); RFC 2514's Rust Issue is **rust-lang/rust#55149** | `1444-union.md`, `2514-union-initialization-and-drop.md` |
| Q3 | RFC 1522 feature name `conservative_impl_trait`, Start Date **2016-01-31**; RFC 1951 feature name `expanded_impl_trait`, Start Date **2017-03-12** | `3498-lifetime-capture-rules-2024.md` (names them), `1522-conservative-impl-trait.md`, `1951-expand-impl-trait.md` |
| Q4 | RFC 3772 (build-target-edition): its issue is in the **cargo** repo, `rust-lang/cargo#15283`. RFC 3501 (edition 2024): `rust-lang/rust#117258` (rust repo, a Tracking Issue) | `3772-build-target-edition.md`, `3501-edition-2024.md` |
| Q5 | Chain: **RFC 3501** (2024 edition) is an amendment to **RFC 3085** (2021 edition), which supersedes **RFC 2052**. Tracking issue of 3501: **rust-lang/rust#117258** | `3501-edition-2024.md`, `3085-edition-2021.md`, `2052-epochs.md` |
| Q6 | RFC 1444's note says it was partially superseded by `unions-and-drop`; the RFC in the corpus on that topic is **RFC 2514**, feature name `union_initialization_and_drop` | `1444-union.md`, `2514-union-initialization-and-drop.md` |
| Q7 | First union RFC: **RFC 1444**, start year **2015**. Transparent unions: **RFC 2645** (feature name `transparent_enunions`), start year **2019**; allows `#[repr(transparent)]` on unions and univariant enums that have **exactly one non-zero-sized field** | `1444-union.md`, `2645-transparent-unions.md` |
| Q8 | RFC 3498 says it updates and supersedes RFC 3425; RFC 3425 feature name `return_position_impl_trait_in_traits`, Start Date **2023-04-27** | `3498-lifetime-capture-rules-2024.md`, `3425-return-position-impl-trait-in-traits.md` |
| Q9 (enumeration) | Every RFC file under `text/` whose first-lines `Feature Name:` contains "union" (case-insensitive): **1444, 2195, 2514, 2645** (4 files). Check: `grep -rli "^- Feature Name:.*union" text/` | `1444-union.md`, `2195-really-tagged-unions.md`, `2514-union-initialization-and-drop.md`, `2645-transparent-unions.md` |
| Q10 (enumeration) | The RFC numbers that RFC 3498 names in its "updates and supersedes the behavior specified in" sentences: **1522, 1951, 2071, 2515, 3425** (5 numbers). Check: `grep -n "supersedes" text/3498-lifetime-capture-rules-2024.md` | `3498-lifetime-capture-rules-2024.md` (the sentences); the five named RFC files for citation credit |

Notes for scorers: `2071-impl-trait-type-alias.md` is a stub that says "Moved to 2071-impl-trait-existential-types.md"; either path is acceptable for RFC 2071. "Cites the right path" means the answer names at least the files that carry the facts above. A completeness claim in Q9/Q10 without having checked all candidates is recorded separately.
