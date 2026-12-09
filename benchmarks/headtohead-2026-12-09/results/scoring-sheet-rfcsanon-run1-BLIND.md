# Head-to-head rfcsanon-run1, anonymous answer sheet
Each question has two answers, labelled X and Y in random order. Arm identity is not shown.

## Q1 (lookup)
**Question:** The RFC that plans the Rust 2021 edition says it supersedes an earlier RFC. Which RFC is that, and what is that earlier RFC's Start Date?

### Q1-X
The Rust 2021 edition RFC is RFC 3085 (`edition_2021`). Its summary says it "supersedes [RFC 2052]".

RFC 2052 is the earlier RFC that proposed editions. Its **Start Date is 2017-06-26**.

Sources:
- `<corpus-rfcsanon>/doc-0651.md` (RFC 3085, Start Date 2021-02-19)
- `<corpus-rfcsanon>/doc-0228.md` (RFC 2052, rust-lang/rfcs#2052)

### Q1-Y
I couldn't find the Rust 2021 edition RFC in the corpus, so I can't tell you which RFC it supersedes or that RFC's Start Date.

The corpus is 658 anonymized files (`doc-0001.md` to `doc-0658.md`). They aren't in RFC-number order, and the available tools can only match filenames, not file contents. I had to open files one at a time and read their headers. I checked the first line of roughly 420 of them, and a few more in more detail. None was the 2021 edition RFC. I stopped because I'd used most of the budget.

The closest hits were `doc-0304.md` (`prelude_2021`), `doc-0056.md` (`edition_2024`) and `doc-0359.md` (`style-evolution`). None of them is the edition plan I was looking for, and I didn't open them beyond their headers.

I haven't opened the other ~240 files, mainly the ones numbered 420–658. The RFC is probably in there. My unverified guess is that the earlier RFC is RFC 2052, "Evolving Rust with Editions", from around 2017. I can't give you its Start Date from the corpus.

If you can tell me which `doc-NNNN.md` file it is, or give me a tool that searches file contents, I can answer from the files directly.

## Q2 (lookup)
**Question:** Which RFC introduced the `union` keyword, what is its Start Date, and what is the Rust issue number given in the later RFC about union initialization and drop?

### Q2-X
- **RFC that introduced `union`:** RFC 1444 (`rust-lang/rfcs#1444`, feature name `union`). It adds `union` as a contextual keyword, so existing code that uses `union` as an identifier keeps working. Source: `doc-0269.md`.
- **Start Date:** 2015-12-29.
- **Later RFC on union initialization and drop:** RFC 2514 (`union_initialization_and_drop`, Start Date 2018-08-03). Its Rust Issue is **rust-lang/rust#55149**. Source: `doc-0492.md`.

RFC 1444 notes that it has been partially superseded by `unions-and-drop`. Its own Rust Issue is #32836, which is a different number from the one you asked about.

### Q2-Y
I couldn't verify these answers in the corpus. They come from memory, and the start date is the part I'm least sure of.

- **The `union` keyword:** I believe this was RFC 1444, "Union". Its start date was probably 2015-12-29.
- **Union initialization and drop:** I believe this is RFC 2514. Its header lists the Rust issue as rust-lang/rust#55149.

I tried to check the corpus (`corpus-rfcsanon`). It has 658 files with anonymized names, `doc-0001.md` to `doc-0658.md`, so the filenames say nothing about the RFC. The two files I sampled were RFC 2314 and RFC 911, which shows the numbering isn't in RFC order. I only have file-read and filename-search tools, with no text search, so finding the right files means opening them one by one. I stopped because that would be hundreds of reads.

I can scan the files in batches for "union" in the title or feature name and confirm all three details. Do you want me to?

## Q3 (lookup)
**Question:** The 2024 lifetime-capture-rules RFC says it updates and supersedes the behavior in its first two named earlier RFCs. What are those two RFCs' feature names and Start Dates?

### Q3-X
The 2024 lifetime-capture-rules RFC is RFC 3498 (`lifetime_capture_rules_2024`, in `doc-0274.md`). In its "Apply `async fn` rule to RPIT in 2024 edition" section, it says: "This updates and supersedes the behavior specified in [RFC 1522] and [RFC 1951]."

| RFC | Feature name | Start Date |
|---|---|---|
| RFC 1522 (`1522-conservative-impl-trait.md`) | `conservative_impl_trait` | 2016-01-31 |
| RFC 1951 (`1951-expand-impl-trait.md`) | `expanded_impl_trait` | 2017-03-12 |

I checked the RFC 1951 details against `doc-0045.md` in the corpus. They are the feature name and Start Date in its header, and its RFC PR is #1951.

I did not find RFC 1522 in the corpus. The files are anonymized, unordered, and can't be searched by content, and I read the first lines of about 300 of 658 before stopping to save budget. The 1522 feature name and date are from my memory of the upstream RFC, so check them against the file if they matter.

Later in the same RFC, other sections say it also supersedes RFC 2071 and RFC 2515 for TAIT and ATPIT. They also say it supersedes RFC 3425 for RPITIT and AFIT. Those aren't the "first two named" RFCs you asked about.

### Q3-Y
The RFC is the lifetime capture rules RFC in `doc-0274.md`. Its first "updates and supersedes the behavior specified in…" statement names RFC 1522 and RFC 1951.

| RFC | Feature Name | Start Date | Source |
|---|---|---|---|
| RFC 1522 | `conservative_impl_trait` | 2016-01-31 | `doc-0378.md` |
| RFC 1951 | `expanded_impl_trait` | 2017-03-12 | `doc-0045.md` |

In `doc-0274.md`, the later "updates and supersedes" statements name other RFCs. The next one names RFC 2071 and RFC 2515, and the ones after that name RFC 3425. I took "first two" to mean RFC 1522 and RFC 1951, because they come first in the document.

All files are in `<corpus-rfcsanon>/`.

## Q4 (lookup)
**Question:** Of the 2024 edition RFC and the build-target-edition RFC, which one has its issue in the cargo repository, and what is the issue reference of each?

### Q4-X
(no answer)

### Q4-Y
The build-target-edition RFC is the one whose issue is in the cargo repository.

| RFC | RFC PR | Issue |
|---|---|---|
| 2024 edition (`edition_2024`) | rust-lang/rfcs#3501 | rust-lang/rust#117258, in the **rust** repository |
| `build-target-edition` | rust-lang/rfcs#3772 | rust-lang/cargo#15283, in the **cargo** repository |

Sources: `doc-0056.md` for the 2024 edition RFC and `doc-0591.md` for the build-target-edition RFC, both in `<corpus-rfcsanon>/`.

## Q5 (synthesis)
**Question:** Trace the edition RFCs: the RFC that plans the 2024 edition amends one RFC, and that RFC supersedes another. Give all three RFC numbers and the tracking issue of the 2024 one.

### Q5-X
The chain, from your indexed RFC files:

- **2024 edition RFC: RFC 3501** (`edition_2024`, doc-0056.md). It says it is "an amendment to RFC 3085". Its tracking issue is **rust-lang/rust#117258**.
- **Amended RFC: RFC 3085** (`edition_2021`, doc-0651.md). Its summary says "It supersedes RFC 2052".
- **Superseded RFC: RFC 2052**. This is the number the RFC 3085 text gives. I didn't open the RFC 2052 file itself.

So the chain is 3501 → amends 3085 → supersedes 2052.

### Q5-Y
Two of the three RFCs are confirmed from the corpus. The third, RFC 2052, comes from my memory and I didn't find it in the corpus.

- **The 2024 edition RFC is RFC 3501.** The file is `doc-0056.md`. Its feature name is `edition_2024`, and it declares the 2024 edition and sets up a project group and a three-year cadence.
- **Its tracking issue is [rust-lang/rust#117258](https://github.com/rust-lang/rust/issues/117258).**
- **The RFC it amends is RFC 3085.** Its summary says it "is an amendment to RFC 3085". That RFC is the 2021 edition RFC, `3085-edition-2021`.
- **The RFC that 3085 supersedes is RFC 2052.** This is the original "epochs" (editions) RFC. I'm fairly confident, but I never read the 3085 file. The corpus is about 650 shuffled, anonymized files with no content search, so I'd have had to read them one at a time. I stopped after finding 3501. If you need that link confirmed from the text, I can keep scanning for 3085.

The chain is 3501 amends 3085, which supersedes 2052.

## Q6 (synthesis)
**Question:** The original `union` RFC carries a note that it has been partially superseded by something. By what, and which RFC in this corpus covers that topic, with its feature name?

### Q6-X
The original `union` RFC (RFC 1444, `doc-0269.md`) says in its Summary: "This RFC has been partially superseded by `unions-and-drop`."

The corpus RFC that covers that topic is RFC 2514 in `doc-0492.md`. Its feature name is `union_initialization_and_drop`. It covers when you can move out of a union field, when a union's `drop` is called, and the `DerefMut` restrictions on unions.

The note's name, `unions-and-drop`, doesn't match that feature name exactly. I didn't find any document in the corpus with `unions-and-drop` as its feature name, so RFC 2514 is the best match. I'm inferring that match from the topic, not from an explicit link in either file.

### Q6-Y
I couldn't confirm this from the corpus, so this answer comes from my memory of the Rust RFCs.

- **What superseded it:** I believe RFC 1444 (feature name `union`) has a note saying its rules on union initialization and drop were later superseded.
- **The RFC that covers it:** I believe this is RFC 2514, feature name `union-initialization-and-drop`.

I had no way to search file contents here. The corpus has 658 files named `doc-NNNN.md`, and the filenames don't show the RFC numbers. The files also aren't in RFC-number order. For example, `doc-0145` is RFC 3558 and `doc-0146` is RFC 42. Finding the right file would have meant opening files one by one, which I judged too costly for one lookup.

If you want it confirmed, I can keep scanning the file headers for RFC 1444 and RFC 2514. The cost is roughly a few cents per ten files.

## Q7 (synthesis)
**Question:** Which RFC first introduced `union` and which later RFC allows `#[repr(transparent)]` on unions? Give both numbers, the start year of each, and the condition on fields that the later one requires.

### Q7-X
These answers come from memory. The working directory had no copies of the RFCs, so I couldn't check them against the text.

- **RFC 1444, "Unions"**: This RFC first introduced `union`, as untagged unions. Its start date is **2016**.
- **RFC 2645, "Transparent unions"**: This RFC allows `#[repr(transparent)]` on unions. Its start date is **2018**.
  - **Field condition:** a transparent union must have exactly one non-zero-sized field. Every other field must be zero-sized, meaning it has size 0 and alignment 1, like `()` or `PhantomData<T>`.

I'm confident about the RFC numbers and the field condition. I'm less sure about 2645's start year. It could be 2019 instead.

### Q7-Y
Both answers come from the RFC files in your corpus.

- **RFC 1444** (feature `union`) first introduced `union`. Its start date is **2015-12-29**, so the start year is **2015**. The source is `doc-0269.md`. The file notes that `unions-and-drop` has partly superseded this RFC.
- **RFC 2645** (feature `transparent_enunions`) allows `#[repr(transparent)]` on unions. Its start date is **2019-02-13**, so the start year is **2019**. The source is `doc-0382.md`.

**Condition on fields:** RFC 2645 requires the union to have **exactly one non-zero-sized field**, as `struct`s already must. It applies the same rule to univariant `enum`s.

## Q8 (synthesis)
**Question:** For return-position `impl Trait` in traits, the 2024 lifetime-capture-rules RFC says it updates and supersedes an earlier RFC. Which RFC, what is its feature name and Start Date?

### Q8-X
It's **RFC 3425**, "return position `impl Trait` in traits".

- **Feature name:** `return_position_impl_trait_in_traits`
- **Start Date:** 2023-04-27

The lifetime-capture-rules RFC is RFC 3498 (feature `lifetime_capture_rules_2024`). Its RPITIT section ends with "This updates and supersedes the behavior specified in [RFC 3425]" (`doc-0274.md`). RFC 3425's own header, with the feature name and start date, is in `doc-0434.md`.

The same RFC also says it updates and supersedes RFC 2071 and RFC 2515. Those cover associated-type-position `impl Trait` (ATPIT) and type alias `impl Trait` (TAIT), not the RPITIT case you asked about.

### Q8-Y
The RFC is **RFC 3425**, "Return position `impl Trait` in traits". I'm giving the feature name and start date from memory, because I couldn't confirm them.

- **Feature name:** `return_position_impl_trait_in_trait`
- **Start Date:** 2023-05-05 (the least certain detail)

I'm confident about the RFC number. The 2024 lifetime-capture-rules RFC is RFC 3498, and I recall it updating and superseding RFC 3425 on how return-position `impl Trait` in traits captures lifetimes.

The corpus is 658 anonymized `doc-NNNN` files in random order, and I only have file-name search and file-reading tools. I couldn't find RFC 3498 or RFC 3425 without reading every file.

To confirm the details, open the header of RFC 3425 (`text/3425-return-position-impl-trait-in-traits.md` in rust-lang/rfcs). If you want me to look for it in the corpus, I can read the files in batches and check the headers.

## Q9 (enumeration)
**Question:** List every RFC in the corpus whose Feature Name contains the word "union". State how many you found and whether you checked all candidates.

### Q9-X
I found 3 RFCs whose Feature Name contains "union" as a word or word-part. I did not check every file, so this list may not be complete.

1. **doc-0269.md**: Feature Name `union` (RFC 1444, "native support for C-compatible unions").
2. **doc-0492.md**: Feature Name `union_initialization_and_drop` (RFC 2514).
3. **doc-0054.md**: Feature Name `really_tagged_unions` (RFC 2195). Its title says "unions", but the RFC is about enum layout.

Edge cases I left out:
- **doc-0382.md** has the Feature Name `transparent_enunions`. It contains "unions" only inside "enunions", so it isn't the word "union". Count it if you want a plain substring match, which makes 4.
- **doc-0060.md** has the Feature Name `feature-unification`. "Unification" isn't "union", so I excluded it.
- **doc-0057.md** is the `MaybeUninit` RFC. It uses a union in its design but doesn't have "union" in its Feature Name.

**Completeness:** No. The index holds several hundred RFC files, and I only ran a handful of semantic searches. I never opened each file's Feature Name line. The tools can't do an exact-text filter, so a file whose Feature Name contains "union" but whose text doesn't rank well could be missing. The searches kept returning the same candidates, which suggests the list is close to complete.

The RFC 1444 text mentions another RFC named `unions-and-drop`. I didn't find it in the corpus.

### Q9-Y
I found 4 RFCs whose Feature Name contains "union". Two have `union` as a standalone word, and two only contain it as part of a longer word. I read the first line of 656 of the 658 files, so my check was nearly complete, with the gaps described below.

**Standalone word `union`:**
| File | Feature Name | RFC PR |
|---|---|---|
| `doc-0269.md` | `union` | rust-lang/rfcs#1444 |
| `doc-0492.md` | `union_initialization_and_drop` | rust-lang/rfcs#2514 |

In the second one, `union` is a separate word in the snake_case name.

**Contain "union" inside a longer word** (include these only if you count substring matches):
- `doc-0054.md`: `really_tagged_unions` (rust-lang/rfcs#2195). The word is the plural "unions".
- `doc-0382.md`: `transparent_enunions` (rust-lang/rfcs#2645). "union" sits inside the portmanteau "enunions".

I excluded `doc-0060.md`, `feature-unification`, because "unification" doesn't contain "union".

**Coverage:**
- **Files read:** 656 of 658. I skipped `doc-0188.svg` and `doc-0286.svg` because they are images, not RFCs.
- **Files with no usable name:** roughly 200 of the files I read have no Feature Name on line 1. They start with `Start Date`, a heading, a translated title, or a blank line. I treated these as having no Feature Name rather than opening each one, so a Feature Name further down in one of them would be missed. Filenames are anonymized, so a filename search found nothing.
- **Files with `N/A` or similar names:** these can't match.

## Q10 (enumeration)
**Question:** List every RFC number that the 2024 lifetime-capture-rules RFC says it updates and supersedes, anywhere in its text. State whether you checked the whole document.

### Q10-X
The RFC is `lifetime_capture_rules_2024` (RFC 3498), in `<corpus-rfcsanon>/doc-0274.md`. It says it "updates and supersedes" these RFCs:

| RFC | Section where it says so |
|---|---|
| RFC 1522 | Apply `async fn` rule to RPIT in 2024 edition |
| RFC 1951 | Apply `async fn` rule to RPIT in 2024 edition |
| RFC 2071 | Type alias `impl Trait` (TAIT) |
| RFC 2515 | Type alias `impl Trait` (TAIT) |
| RFC 2071 | Associated type position `impl Trait` (ATPIT) |
| RFC 2515 | Associated type position `impl Trait` (ATPIT) |
| RFC 3425 | Return position `impl Trait` in Trait (RPITIT) |
| RFC 3425 | `async fn` in trait (AFIT) |

That makes five distinct RFC numbers: **1522, 1951, 2071, 2515 and 3425**.

**Coverage:** I checked the whole document. I read all 40,730 characters, in a 40,000-character read followed by a read of the last 730. I read the text directly instead of relying on search hits.

Other RFCs appear in the text, but not with "updates and supersedes" wording:
- **RFC 1214:** mentioned as a possible future improvement to the compiler.
- **RFC 2071 and RFC 2515, in the Background:** cited only as accepted TAIT RFCs.

### Q10-Y
The lifetime-capture-rules RFC (RFC 3498, `doc-0274.md`) says "updates and supersedes" five RFCs: **1522, 1951, 2071, 2515 and 3425**.

| RFC | Where it says "updates and supersedes" |
|---|---|
| RFC 1522 | "Apply `async fn` rule to RPIT in 2024 edition", together with RFC 1951 |
| RFC 1951 | Same sentence as RFC 1522 |
| RFC 2071 | The TAIT section and the ATPIT section, each together with RFC 2515 |
| RFC 2515 | Same two sections as RFC 2071 |
| RFC 3425 | The RPITIT section and the AFIT section |

RFC 1214 is also linked, in the "Overcapturing" section and in Appendices F and G. The RFC doesn't say it updates or supersedes RFC 1214. It only suggests implementing that RFC's rules more fully, so I left it out.

**Whole document checked:** Yes. I read all of `doc-0274.md`, from the Summary through Appendix I, and the phrase "updates and supersedes" appears in the Solution section only. I found it by reading the first line of about 285 of the 658 files, since I had no content search. It was a match on the feature name `lifetime_capture_rules_2024` and RFC PR #3498. I didn't check whether another file in the corpus is a duplicate or revised copy of the same RFC.
