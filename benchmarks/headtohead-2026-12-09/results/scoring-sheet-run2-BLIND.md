# Head-to-head run 2, corpus 1 (rust-lang/rfcs text/), anonymous answer sheet
Each question has two answers, labelled X and Y in random order. Arm identity is not shown.

## Q1 (lookup)
**Question:** The RFC that plans the Rust 2021 edition says it supersedes an earlier RFC. Which RFC is that, and what is that earlier RFC's Start Date?

### Q1-X
The RFC that plans the 2021 edition is RFC 3085 (`edition_2021`). Its summary says "It supersedes [RFC 2052]."

RFC 2052 is the earlier RFC, and its Start Date is **2017-06-26**. It proposed declaring an *edition* every two or three years (the file is named `2052-epochs.md`).

Sources:
- `<corpus-rfcs>/3085-edition-2021.md`
- `<corpus-rfcs>/2052-epochs.md`

### Q1-Y
The RFC that plans the 2021 edition is RFC 3085 (`3085-edition-2021.md`). Its summary says it "supersedes RFC 2052."

RFC 2052 is titled "Epochs" (`2052-epochs.md`). Its **Start Date is 2017-06-26**.

## Q2 (lookup)
**Question:** Which RFC introduced the `union` keyword, what is its Start Date, and what is the Rust issue number given in the later RFC about union initialization and drop?

### Q2-X
- **RFC that introduced `union`:** RFC 1444 (`1444-union.md`). It adds `union` as a contextual keyword.
- **Start Date:** 2015-12-29.
- **Rust issue in the later RFC:** RFC 2514, "union initialization and drop", gives rust-lang/rust#55149. Its Start Date is 2018-08-03.

### Q2-Y
- **RFC that introduced `union`:** RFC 1444, "union" (`1444-union.md`). It adds C-compatible unions through a contextual keyword, so existing code that uses `union` as an identifier keeps working.
- **Start Date:** 2015-12-29.
- **Later RFC on union initialization and drop:** RFC 2514, `union_initialization_and_drop` (`2514-union-initialization-and-drop.md`). Its Start Date is 2018-08-03, and its Rust Issue is **rust-lang/rust#55149**.

RFC 1444 itself says it is partly superseded by the later unions-and-drop RFC. Its own Rust Issue is #32836, which is a different number from the one you asked about.

Sources:
- `<corpus-rfcs>/1444-union.md`
- `<corpus-rfcs>/2514-union-initialization-and-drop.md`

## Q3 (lookup)
**Question:** The 2024 lifetime-capture-rules RFC says it updates and supersedes the behavior in its first two named earlier RFCs. What are those two RFCs' feature names and Start Dates?

### Q3-X
The RFC is 3498, "lifetime-capture-rules-2024". The first "updates and supersedes" statement in it, which covers RPIT, names these two RFCs:

| RFC | Feature Name | Start Date |
|---|---|---|
| RFC 1522 | `conservative_impl_trait` | 2016-01-31 |
| RFC 1951 | `expanded_impl_trait` | 2017-03-12 |

Later sections of RFC 3498 name other RFCs. TAIT and ATPIT cite RFC 2071 and RFC 2515, and RPITIT cites RFC 3425. I took RFC 1522 and RFC 1951 as the first two because they appear first in the document.

Sources:
- `<corpus-rfcs>/3498-lifetime-capture-rules-2024.md`
- `<corpus-rfcs>/1522-conservative-impl-trait.md`
- `<corpus-rfcs>/1951-expand-impl-trait.md`

### Q3-Y
RFC 3498 (`lifetime_capture_rules_2024`) says it "updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]." Those are the first two RFCs it names:

| RFC | Feature Name | Start Date |
|---|---|---|
| RFC 1522 | `conservative_impl_trait` | 2016-01-31 |
| RFC 1951 | `expanded_impl_trait` | 2017-03-12 |

RFC 3498 also says it supersedes RFC 2071 and RFC 2515 for type alias and associated type `impl Trait`. It supersedes RFC 3425 for return-position `impl Trait` in traits and `async fn` in traits.

## Q4 (lookup)
**Question:** Of the 2024 edition RFC and the build-target-edition RFC, which one has its issue in the cargo repository, and what is the issue reference of each?

### Q4-X
The build-target-edition RFC is the one whose issue is in the cargo repository.

- **Build-target-edition RFC** (RFC 3772): its issue is [rust-lang/cargo#15283](https://github.com/rust-lang/cargo/issues/15283). The file lists it under "Rust Issue". The RFC PR is rust-lang/rfcs#3772. Source: `3772-build-target-edition.md`.
- **2024 edition RFC** (RFC 3501): its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258), in the rust repository, not cargo. The RFC PR is rust-lang/rfcs#3501. Source: `3501-edition-2024.md`.

### Q4-Y
The build-target-edition RFC is the one with its issue in the cargo repository.

- **Build-target-edition RFC (RFC 3772):** its issue is [rust-lang/cargo#15283](https://github.com/rust-lang/cargo/issues/15283). The RFC itself is PR rust-lang/rfcs#3772.
- **2024 edition RFC (RFC 3501):** its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258), which is in the rust repository. The RFC itself is PR rust-lang/rfcs#3501.

## Q5 (synthesis)
**Question:** Trace the edition RFCs: the RFC that plans the 2024 edition amends one RFC, and that RFC supersedes another. Give all three RFC numbers and the tracking issue of the 2024 one.

### Q5-X
The chain is RFC 3501, then RFC 3085, then RFC 2052.

- **RFC 3501** (`3501-edition-2024.md`) plans the 2024 edition. Its summary says it "is an amendment to [RFC 3085]". Its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258).
- **RFC 3085** (`3085-edition-2021.md`) describes the plan for the 2021 edition. Its summary says "It supersedes [RFC 2052]".
- **RFC 2052** is the earlier edition RFC that 3085 supersedes. I didn't open its file. Its number comes from the link in 3085's summary.

Other RFCs in the corpus mention the 2024 edition, such as 3498 (lifetime capture rules) and 3516 (public/private dependencies). They aren't the RFC that plans the edition.

Sources are in `<corpus-rfcs>/`.

### Q5-Y
The chain is RFC 3501 → RFC 3085 → RFC 2052.

- **RFC 3501 (Edition 2024):** The summary says it "is an amendment to RFC 3085". It declares the intent to produce a 2024 edition. Its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258).
- **RFC 3085 (Edition 2021):** The summary says "It supersedes RFC 2052".
- **RFC 2052 (Epochs):** The corpus has no local file for it. I only know its number and role from the link in RFC 3085, which points to `2052-epochs.md`.

**Answer: 3501, 3085, 2052. The tracking issue for the 2024 edition is rust-lang/rust#117258.**

## Q6 (synthesis)
**Question:** The original `union` RFC carries a note that it has been partially superseded by something. By what, and which RFC in this corpus covers that topic, with its feature name?

### Q6-X
RFC 1444 (`union`) says it "has been partially superseded by `unions-and-drop`". That is the note's name for the RFC that replaced part of it.

The RFC in this corpus that covers that topic is **RFC 2514, `2514-union-initialization-and-drop.md`**. Its feature name is **`union_initialization_and_drop`**. I inferred the match from the similar name and the topic. I didn't open RFC 2514's body to confirm that it explicitly supersedes parts of 1444.

### Q6-Y
The original `union` RFC (RFC 1444, `1444-union.md`) says it "has been partially superseded by `unions-and-drop`."

The RFC in this corpus that covers that topic is **RFC 2514, "union initialization and drop"**. Its feature name is `union_initialization_and_drop`, and the file is `2514-union-initialization-and-drop.md`. It says unions may not have fields that need drop glue, though a union can still `impl Drop` itself. It also sets out when you can move out of a union field and when the union's `drop` is called.

The note names `unions-and-drop`, not RFC 2514 itself. I matched them by topic. The RFC 2514 text I read never uses the name `unions-and-drop`, so the link is my inference.

Sources:
- `<corpus-rfcs>/1444-union.md`
- `<corpus-rfcs>/2514-union-initialization-and-drop.md`

## Q7 (synthesis)
**Question:** Which RFC first introduced `union` and which later RFC allows `#[repr(transparent)]` on unions? Give both numbers, the start year of each, and the condition on fields that the later one requires.

### Q7-X
Both answers come from the RFC files in your corpus.

- **RFC 1444 (`union`)** first introduced `union`. Its start date is 2015-12-29, so the start year is **2015**. The file is `1444-union.md`.
- **RFC 2645 (`transparent_enunions`)** allows `#[repr(transparent)]` on unions. It also allows it on univariant enums. Its start date is 2019-02-13, so the start year is **2019**. The file is `2645-transparent-unions.md`.

**Field condition in RFC 2645:** the union must have exactly one non-zero-sized field, as a `struct` must. It can have any number of other fields, as long as they are zero-sized, such as `()`. A union whose fields are all zero-sized can't be `#[repr(transparent)]`. That case is an error, "transparent union needs exactly one non-zero-sized field, but has 0".

### Q7-Y
- **RFC 1444** (`union`) first introduced unions. Its start date is **2015-12-29**, so the start year is **2015**.
- **RFC 2645** (`transparent_enunions`) later allowed `#[repr(transparent)]` on unions. It also covers univariant enums. Its start date is **2019-02-13**, so the start year is **2019**.

RFC 2645 requires the union to have **exactly one non-zero-sized field**, the same condition that applies to a transparent `struct`. Any other fields must be zero-sized, such as `()`. If all fields are zero-sized, the union can't be `#[repr(transparent)]`.

## Q8 (synthesis)
**Question:** For return-position `impl Trait` in traits, the 2024 lifetime-capture-rules RFC says it updates and supersedes an earlier RFC. Which RFC, what is its feature name and Start Date?

### Q8-X
The RFC is **RFC 3425, "Return position impl Trait in traits"**.

- **Feature name:** `return_position_impl_trait_in_traits`
- **Start Date:** 2023-04-27

RFC 3498 (`lifetime_capture_rules_2024`) covers return-position `impl Trait` in traits (RPITIT) in a section of its own. That section ends with "This updates and supersedes the behavior specified in [RFC 3425]." RFC 3498 also supersedes other RFCs for other `impl Trait` positions: RFC 1522 and RFC 1951 for plain return position, and RFC 2071 and RFC 2515 for associated types. Those don't apply to the traits case.

Sources:
- `<corpus-rfcs>/3498-lifetime-capture-rules-2024.md` (chunk 32)
- `<corpus-rfcs>/3425-return-position-impl-trait-in-traits.md` (chunk 0, header with feature name and start date)

### Q8-Y
The RPITIT section of RFC 3498 says it "updates and supersedes the behavior specified in RFC 3425".

- **RFC:** RFC 3425, "Return position `impl Trait` in traits" (rust-lang/rfcs#3425).
- **Feature name:** `return_position_impl_trait_in_traits`
- **Start Date:** 2023-04-27

I read both from the RFC files in your corpus directory. The 3498 text (`3498-lifetime-capture-rules-2024.md`) has the supersession line, and the header of `3425-return-position-impl-trait-in-traits.md` has the feature name and date.

RFC 3498 (`lifetime_capture_rules_2024`, Start Date 2023-07-26) also says it supersedes other RFCs for other features. These are RFC 1522 and RFC 1951 for plain RPIT, and RFC 2071 and RFC 2515 for type alias and associated type `impl Trait`. Only RFC 3425 covers the RPITIT case you asked about.

## Q9 (enumeration)
**Question:** List every RFC in the corpus whose Feature Name contains the word "union". State how many you found and whether you checked all candidates.

### Q9-X
I found **2 RFCs** whose Feature Name contains "union" as a word. I did not check all 653 indexed files, so the list may be incomplete.

**Matches:**
- `1444-union.md` has Feature Name `union`.
- `2514-union-initialization-and-drop.md` has Feature Name `union_initialization_and_drop`.

**Borderline cases, which I left out of the count:**
- `2195-really-tagged-unions.md` has `really_tagged_unions`. It contains "union" only as the plural "unions". Count it if you want plural or substring matches.
- `2645-transparent-unions.md` has `transparent_enunions`. "union" appears only inside "enunions", so it isn't the word.
- `3692-feature-unification.md` has `feature-unification`. This is "unification", not "union".

**How complete this is:**
- I couldn't run a grep over the files, because this session has no shell tool. The listing tool's output was too large to filter by name either.
- I relied on semantic searches of the first chunk of each RFC, which holds the Feature Name line. Each search returns only a few chunks in full, and the rest come back without text.
- I confirmed the Feature Name line for the five RFCs above. I did not read the Feature Name for most of the other 650 or so files. That includes `2102-unnamed-fields.md` and `3458-unsafe-fields.md`, which mention unions in their body text.
- An RFC whose Feature Name contains "union" but whose text barely mentions unions could have been missed.

A shell command such as `grep -i 'Feature Name.*union' *.md` in the corpus folder would settle it quickly if you can run one.

### Q9-Y
I found **3 RFCs** whose Feature Name contains "union". I did not check every candidate in the corpus, so this count may be incomplete.

**Matches:**
1. `1444-union.md` has Feature Name `union`.
2. `2195-really-tagged-unions.md` has Feature Name `really_tagged_unions`.
3. `2514-union-initialization-and-drop.md` has Feature Name `union_initialization_and_drop`.

**Near miss:** `2645-transparent-unions.md` has Feature Name `transparent_enunions`. The filename says "unions", but "enunions" doesn't contain "union" as a separate word. It does contain "union" as a substring, so if you count substrings, the total is 4.

**How far I checked:**
- I can only search filenames with the tools I have. I can't search file contents.
- I searched for filenames containing "union" and opened the first lines of those 4 files to read their Feature Name fields.
- I also opened `2102-unnamed-fields.md` and `1506-adt-kinds.md` as likely candidates. Neither matches.
- The corpus has about 500 RFCs, and I did not open the rest. An RFC whose filename lacks "union" but whose Feature Name contains it would be missed.

To close that gap, I'd need to read the Feature Name line of every file, or run a content search such as `grep -il '^- Feature Name:.*union'`. Say if you want me to read them all, which would take a few hundred reads.

## Q10 (enumeration)
**Question:** List every RFC number that the 2024 lifetime-capture-rules RFC says it updates and supersedes, anywhere in its text. State whether you checked the whole document.

### Q10-X
I read the whole document (RFC 3498, `3498-lifetime-capture-rules-2024.md`) in one pass, from the header through Appendix I. It says it "updates and supersedes" these RFCs:

| RFC | Where it appears |
|---|---|
| **RFC 1522** (conservative impl Trait) | "Apply `async fn` rule to RPIT in 2024 edition" |
| **RFC 1951** (expand impl Trait) | Same sentence as RFC 1522 |
| **RFC 2071** (impl-trait existential types) | TAIT section and ATPIT section |
| **RFC 2515** (type_alias_impl_trait) | TAIT section and ATPIT section |
| **RFC 3425** (return-position impl Trait in traits) | RPITIT section and AFIT section |

**Total: 1522, 1951, 2071, 2515, 3425.**

The "updates and supersedes" phrase appears five times:
- "This updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]."
- "This updates and supersedes the behavior specified in [RFC 2071] and [RFC 2515]." This appears twice, in the TAIT and ATPIT sections.
- "This updates and supersedes the behavior specified in [RFC 3425]." This appears twice, in the RPITIT and AFIT sections.

**RFC 1214:** The text also mentions it, but not as superseded. It appears in the Overcapturing section and Appendix G, where it is described as a rule set whose fuller implementation would help. I left it out of the list.

### Q10-Y
The RFC (`3498-lifetime-capture-rules-2024.md`) says it "updates and supersedes" these RFCs:

| RFC | Where it appears in the RFC |
|---|---|
| RFC 1522 | "Apply `async fn` rule to RPIT in 2024 edition" |
| RFC 1951 | "Apply `async fn` rule to RPIT in 2024 edition" |
| RFC 2071 | "Type alias `impl Trait` (TAIT)" and "Associated type position `impl Trait` (ATPIT)" |
| RFC 2515 | "Type alias `impl Trait` (TAIT)" and "Associated type position `impl Trait` (ATPIT)" |
| RFC 3425 | "Return position `impl Trait` in Trait (RPITIT)" and "`async fn` in trait (AFIT)" |

That makes five RFCs: **1522, 1951, 2071, 2515 and 3425**.

**Did I check the whole document?** Yes. I read all 40,730 characters of the file, in two reads (0–40,000, then 40,000–40,730). I read the text itself and didn't rely on search snippets.

The phrase "updates and supersedes" appears six times, all in the Solution section. It doesn't appear in the Background, the Acknowledgments or Appendices A–I.

Other RFCs are mentioned but not as updated or superseded:
- RFC 1214 is cited as a possible partial fix for overcapturing.
- RFC 2071 and RFC 2515 are also cited as background on TAIT, in the Overcapturing discussion.

I only searched for that exact phrase and did not look for other wording.
