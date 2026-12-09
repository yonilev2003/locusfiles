# Head-to-head run 1, corpus 1 (rust-lang/rfcs text/), anonymous answer sheet
Each question has two answers, labelled X and Y in random order. Arm identity is not shown.

## Q1 (lookup)
**Question:** The RFC that plans the Rust 2021 edition says it supersedes an earlier RFC. Which RFC is that, and what is that earlier RFC's Start Date?

### Q1-X
The RFC that plans the 2021 Edition is RFC 3085 (`3085-edition-2021.md`). Its summary says it "supersedes RFC 2052."

RFC 2052 is titled "epochs" (`2052-epochs.md`). Its **Start Date is 2017-06-26**.

### Q1-Y
The RFC that plans the 2021 edition (RFC 3085) says it supersedes **RFC 2052**, the "epochs" RFC that proposed editions. RFC 2052's **Start Date is 2017-06-26**.

Sources:
- `<corpus-rfcs>/3085-edition-2021.md`
- `<corpus-rfcs>/2052-epochs.md`

## Q2 (lookup)
**Question:** Which RFC introduced the `union` keyword, what is its Start Date, and what is the Rust issue number given in the later RFC about union initialization and drop?

### Q2-X
- **RFC that introduced `union`:** RFC 1444 (`1444-union.md`). It added `union` as a contextual keyword.
- **Start Date:** 2015-12-29.
- **Rust issue in the later RFC:** RFC 2514, "union initialization and drop", gives rust-lang/rust#55149. Its own Start Date is 2018-08-03.

### Q2-Y
- **RFC that introduced `union`:** RFC 1444, "union" (`1444-union.md`). It defines `union` as a new contextual keyword for C-compatible unions.
- **Start Date:** 2015-12-29.
- **Later RFC on union initialization and drop:** RFC 2514, `union_initialization_and_drop` (`2514-union-initialization-and-drop.md`). Its Rust Issue is **rust-lang/rust#55149**.

RFC 1444 also notes that it was partially superseded by the later union drop RFC.

Sources:
- `<corpus-rfcs>/1444-union.md`
- `<corpus-rfcs>/2514-union-initialization-and-drop.md`

## Q3 (lookup)
**Question:** The 2024 lifetime-capture-rules RFC says it updates and supersedes the behavior in its first two named earlier RFCs. What are those two RFCs' feature names and Start Dates?

### Q3-X
RFC 3498 (`lifetime_capture_rules_2024`) says it "updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]". Those are the first two RFCs it names in that sentence.

| RFC | Feature Name | Start Date |
|---|---|---|
| RFC 1522 | `conservative_impl_trait` | 2016-01-31 |
| RFC 1951 | `expanded_impl_trait` | 2017-03-12 |

RFC 3498 also says it supersedes RFC 2071 and RFC 2515 (for type alias `impl Trait` and associated type `impl Trait`), and RFC 3425 (for `impl Trait` and `async fn` in traits).

### Q3-Y
The RFC is 3498, "lifetime-capture-rules-2024". Its first "updates and supersedes" statement comes in the section on return position `impl Trait` (RPIT). That statement names RFC 1522 and RFC 1951:

| RFC | Feature Name | Start Date |
|---|---|---|
| RFC 1522 | `conservative_impl_trait` | 2016-01-31 |
| RFC 1951 | `expanded_impl_trait` | 2017-03-12 |

The RFC repeats the phrase several more times for other features. The next ones name RFC 2071 and RFC 2515 (type alias `impl Trait` and associated type `impl Trait`), then RFC 3425 (RPITIT). I took the first pair to be the RPIT one, since that is where the phrase first appears.

Sources:
- `<corpus-rfcs>/3498-lifetime-capture-rules-2024.md`, chunk 23
- `<corpus-rfcs>/1522-conservative-impl-trait.md`, chunk 0
- `<corpus-rfcs>/1951-expand-impl-trait.md`, chunk 0

## Q4 (lookup)
**Question:** Of the 2024 edition RFC and the build-target-edition RFC, which one has its issue in the cargo repository, and what is the issue reference of each?

### Q4-X
The build-target-edition RFC (RFC 3772) is the one with its issue in the cargo repository.

- **Build-target-edition RFC (3772):** its Rust Issue is [rust-lang/cargo#15283](https://github.com/rust-lang/cargo/issues/15283). The RFC itself is PR [rust-lang/rfcs#3772](https://github.com/rust-lang/rfcs/pull/3772).
- **2024 edition RFC (3501):** its Tracking Issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258). That issue is in the rust repository, not cargo. The RFC itself is PR [rust-lang/rfcs#3501](https://github.com/rust-lang/rfcs/pull/3501).

### Q4-Y
The build-target-edition RFC is the one whose issue is in the cargo repository.

- **Build-target-edition RFC (RFC 3772):** its issue is [rust-lang/cargo#15283](https://github.com/rust-lang/cargo/issues/15283). The RFC PR is rust-lang/rfcs#3772. Source: `3772-build-target-edition.md`.
- **2024 edition RFC (RFC 3501):** its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258), in the rust repository, not cargo. The RFC PR is rust-lang/rfcs#3501. Source: `3501-edition-2024.md`.

Both files are in `<corpus-rfcs>/`.

## Q5 (synthesis)
**Question:** Trace the edition RFCs: the RFC that plans the 2024 edition amends one RFC, and that RFC supersedes another. Give all three RFC numbers and the tracking issue of the 2024 one.

### Q5-X
The chain is RFC 3501 → RFC 3085 → RFC 2052.

- **RFC 3501** (2024 Edition) says it is "an amendment to RFC 3085". Its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258).
- **RFC 3085** (2021 Edition) says "It supersedes RFC 2052".
- **RFC 2052** is the original "epochs" RFC. I got this number from the link in RFC 3085, since that file isn't in the corpus.

### Q5-Y
The chain is RFC 3501, then RFC 3085, then RFC 2052.

- **RFC 3501 (2024 edition):** Its summary says it "is an amendment to [RFC 3085]". It plans the 2024 edition and sets up the project group. Its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258). The RFC PR is rust-lang/rfcs#3501. (`3501-edition-2024.md`)
- **RFC 3085 (2021 edition):** Its summary says "It supersedes [RFC 2052]". (`3085-edition-2021.md`)
- **RFC 2052:** This is the superseded RFC. I took the number from the link text in RFC 3085's summary. I didn't open RFC 2052 itself, so I haven't checked it.

All the files are in `<corpus-rfcs>/`.

## Q6 (synthesis)
**Question:** The original `union` RFC carries a note that it has been partially superseded by something. By what, and which RFC in this corpus covers that topic, with its feature name?

### Q6-X
The note in `1444-union.md` says the RFC "has been partially superseded by `unions-and-drop`."

The RFC in this corpus that covers that topic is `2514-union-initialization-and-drop.md` (RFC 2514). Its feature name is `union_initialization_and_drop`.

The RFC 1444 note doesn't give an RFC number. I matched `unions-and-drop` to RFC 2514 by topic, not by a link. RFC 2514 covers union fields with drop glue, when a union's `drop` is called, and `ManuallyDrop`. I didn't find a file named exactly `unions-and-drop` in the corpus.

Sources:
- `<corpus-rfcs>/1444-union.md`
- `<corpus-rfcs>/2514-union-initialization-and-drop.md`

### Q6-Y
The note in `1444-union.md` says: "This RFC has been partially superseded by `unions-and-drop`." That is a note about union initialization and drop behavior.

The RFC in this corpus that covers that topic is `2514-union-initialization-and-drop.md` (RFC #2514). Its feature name is `union_initialization_and_drop`.

The corpus has no file named `unions-and-drop`. I matched 2514 to the note by topic and didn't read the body of 2514 to confirm what it supersedes. The other union RFCs here are 2195 (really-tagged-unions) and 2645 (transparent-unions). Their titles suggest they cover different topics, but I didn't open them.

## Q7 (synthesis)
**Question:** Which RFC first introduced `union` and which later RFC allows `#[repr(transparent)]` on unions? Give both numbers, the start year of each, and the condition on fields that the later one requires.

### Q7-X
Both answers come from the RFC files in your indexed folder.

- **RFC 1444** (`union`) first introduced unions. Its start date is **2015** (2015-12-29). Its summary says it provides native support for C-compatible unions through a new "contextual keyword" `union`. The file notes that `unions-and-drop` has partially superseded it. The source is `1444-union.md`.
- **RFC 2645** (`transparent_enunions`) later allows `#[repr(transparent)]` on unions. Its start date is **2019** (2019-02-13). The source is `2645-transparent-unions.md`. It also covers univariant enums.

**Field condition:** the union must have exactly one non-zero-sized field. This is the same rule that applies to a transparent `struct`. Other fields may exist, but they must all be zero-sized, such as `()`. If every field is zero-sized, the union can't be `#[repr(transparent)]`. The RFC gives the error "transparent union needs exactly one non-zero-sized field, but has 0".

### Q7-Y
- **RFC 1444** (`union`) first introduced unions. Its start date is **2015-12-29**, so the start year is **2015**.
- **RFC 2645** (`transparent_enunions`) later allowed `#[repr(transparent)]` on unions, and on univariant enums. Its start date is **2019-02-13**, so the start year is **2019**.

**Field condition:** RFC 2645 says a transparent union must follow the same rules as a transparent `struct`. It must have **exactly one non-zero-sized field**, and any other fields must be zero-sized, like `()`. A union whose fields are all zero-sized can't be `#[repr(transparent)]`.

There is one exception. If the union is generic over `T` and has a field of type `T`, it may be transparent even when `T` is a zero-sized type.

## Q8 (synthesis)
**Question:** For return-position `impl Trait` in traits, the 2024 lifetime-capture-rules RFC says it updates and supersedes an earlier RFC. Which RFC, what is its feature name and Start Date?

### Q8-X
It's **RFC 3425**, "return position `impl Trait` in traits". It's in your corpus at `corpus-rfcs/3425-return-position-impl-trait-in-traits.md`.

- **Feature name:** `return_position_impl_trait_in_traits`
- **Start Date:** 2023-04-27
- **RFC PR:** rust-lang/rfcs#3425

RFC 3498 (`lifetime_capture_rules_2024`, in `corpus-rfcs/3498-lifetime-capture-rules-2024.md`) has a section on RPITIT. It ends with the line "This updates and supersedes the behavior specified in [RFC 3425]."

The same RFC also says it supersedes RFC 2071 and RFC 2515, but those lines are about type alias `impl Trait` (TAIT), not RPITIT.

### Q8-Y
The RFC is **RFC 3425**, "Return position `impl Trait` in traits". It's in `3425-return-position-impl-trait-in-traits.md`.

- **Feature name:** `return_position_impl_trait_in_traits`
- **Start Date:** 2023-04-27
- **RFC PR:** rust-lang/rfcs#3425

The RPITIT section of RFC 3498 (`lifetime_capture_rules_2024`, Start Date 2023-07-26) ends with "This updates and supersedes the behavior specified in [RFC 3425]." The section on `async fn` in traits ends with the same sentence.

RFC 3498 says something similar elsewhere, but about different RFCs. The general RPIT section says it "updates and supersedes the behavior specified in RFC 1522 and RFC 1951." Those cover plain return-position `impl Trait`, not the in-traits case you asked about.

## Q9 (enumeration)
**Question:** List every RFC in the corpus whose Feature Name contains the word "union". State how many you found and whether you checked all candidates.

### Q9-X
I found 3 RFCs whose Feature Name contains "union" as a whole word or word-part. I did not check every one of the 653 indexed files, so the list may be incomplete.

**Matches**
1. `1444-union.md` has Feature Name `union`.
2. `2514-union-initialization-and-drop.md` has Feature Name `union_initialization_and_drop`.
3. `2195-really-tagged-unions.md` has Feature Name `really_tagged_unions`. This one contains the plural "unions".

**Near-misses I excluded**
- `2645-transparent-unions.md` has Feature Name `transparent_enunions`. "union" appears only inside the portmanteau "enunions", not as its own word. If you count substrings, the total is 4.
- `3692-feature-unification.md` has Feature Name `feature-unification`. "unification" is a different word.
- `2102-unnamed-fields.md` (`unnamed_fields`) discusses unions in its text, but "union" is not in its name.

**How complete this is**
- I couldn't scan the 653 files in order. The index only offers semantic search, with no keyword or Feature Name filter.
- I ran four searches aimed at Feature Name lines containing "union". I read the Feature Name header of every file that surfaced from them.
- A few lower-ranked hits came back without text, and I didn't open them. These were `0090-lexical-syntax-simplification.md`, `2091-inline-semantic.md`, `2957-cargo-features2.md` and `3672-Project-Goals-2024h2.md`. They are unlikely to match, because their filenames have no "union" in them.
- Another RFC could still have "union" in its Feature Name and not have surfaced. For a definitive answer, run `grep -il "^- Feature Name:.*union" *.md` in the corpus folder. I have no shell tool in this session.

### Q9-Y
I found 4 RFCs whose Feature Name contains "union" as a substring, but I did not check every RFC in the corpus.

| RFC | Feature Name | Contains "union" as a word? |
|---|---|---|
| 1444-union.md | `union` | Yes |
| 2514-union-initialization-and-drop.md | `union_initialization_and_drop` | Yes, as an underscore-separated word |
| 2195-really-tagged-unions.md | `really_tagged_unions` | Only as the plural "unions" |
| 2645-transparent-unions.md | `transparent_enunions` | No, it's a substring of "enunions" |

By the strictest reading (the exact word "union"), the count is 2: RFCs 1444 and 2514. Counting plurals gives 3, and counting any substring gives 4. Note that RFC 2645's file name says "unions", but its Feature Name is `transparent_enunions`.

**What I checked:**
- **Candidates:** I found them by searching file names for "union". I then read the Feature Name line in each of those four files.
- **Other files:** I had no content-search tool, such as grep, and reading all ~600 RFC files was impractical. So I did not open any of the other files. I also read `2102-unnamed-fields.md` as a topical guess. Its Feature Name is `unnamed_fields`, which doesn't match.
- **What I could miss:** An RFC whose Feature Name contains "union" but whose file name doesn't would not appear in this list.
- **Not covered:** I didn't look inside the `2856-project-groups`, `3392-leadership-council` and `3606-temporary-lifetimes-in-tail-expressions` subdirectories.

If you need a complete answer, a content search such as `grep -il "^- Feature Name:.*union"` over the corpus would give one.

## Q10 (enumeration)
**Question:** List every RFC number that the 2024 lifetime-capture-rules RFC says it updates and supersedes, anywhere in its text. State whether you checked the whole document.

### Q10-X
The RFC (`3498-lifetime-capture-rules-2024.md`) says it "updates and supersedes" these RFC numbers:

- **RFC 1522** (RPIT): "This updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]."
- **RFC 1951** (RPIT): same sentence as RFC 1522.
- **RFC 2071** (TAIT and ATPIT): "This updates and supersedes the behavior specified in [RFC 2071] and [RFC 2515]." The sentence appears in both the TAIT and ATPIT sections.
- **RFC 2515** (TAIT and ATPIT): same sentence as RFC 2071.
- **RFC 3425** (RPITIT and AFIT): "This updates and supersedes the behavior specified in [RFC 3425]." The sentence appears in both the RPITIT and AFIT sections.

That makes five distinct RFCs: 1522, 1951, 2071, 2515 and 3425.

RFC 1214 is also cited, but only as a related rule to implement more fully (in Overcapturing and Appendix G). The text doesn't say it updates or supersedes it, so I left it out.

I checked the whole document. I read all 40,730 characters, in one read of the first 40,000 and a second read of the last 730. I didn't rely only on search snippets. The file is the only copy of this RFC in the index.

### Q10-Y
The RFC says it "updates and supersedes" these RFCs: **1522, 1951, 2071, 2515 and 3425**.

I read the whole document in one pass. I found three kinds of passage that use the "updates and supersedes" wording:

- **RFC 1522 and RFC 1951:** the section "Apply `async fn` rule to RPIT in 2024 edition" says "This updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]."
- **RFC 2071 and RFC 2515:** the "Type alias `impl Trait` (TAIT)" section and the "Associated type position `impl Trait` (ATPIT)" section each say "This updates and supersedes the behavior specified in [RFC 2071] and [RFC 2515]."
- **RFC 3425:** the "Return position `impl Trait` in Trait (RPITIT)" section and the "`async fn` in trait (AFIT)" section each say "This updates and supersedes the behavior specified in [RFC 3425]."

RFC 1214 also appears, in the "Overcapturing" background section and in Appendix G. Those passages only discuss implementing its rules more fully, so I left it out.

The file is `3498-lifetime-capture-rules-2024.md`. Searching for "capture" also matched 0151, 0231 and 2229, which are unrelated RFCs.
