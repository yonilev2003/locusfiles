# Handoff (2026-12-01, evening)

The cloud session is the main working session. This file says who does what, where outputs go, and what was checked.

## Who does what

- **Cloud session:** the ordered steps in `ops/CLOUD-GOAL.md`. It writes to `ops/STATUS.md` and to `cloud/*` branches.
- **Maintainer's machine (outside this repository):** runs the assistant arms of B2 once the kit exists (they need a logged-in assistant CLI), a small demonstration on private files that is never published as a number, and a usage log.
- **Reviewer (Codex):** `ops/CODEX-BRIEF.md`. Starts when the first cloud branch (`cloud/01-baseline`) exists.

## Where outputs go

| Output | Where |
|---|---|
| Step 1 baseline | branch `cloud/01-baseline`: `scripts/baseline.sh`; result and environment checks in `ops/STATUS.md` |
| B1 retrieval | branch `cloud/02-b1`: `bench/`, `bench/public/SOURCES.md`; the table in `ops/STATUS.md` |
| B2 kit | branch `cloud/03-b2-public`: runner, scoring script, drawn questions with their seed |
| B3, B4, B5 | branch `cloud/04-bench` |
| Engineering bar | one branch per item, `cloud/05-h<N>` |
| Security pack | branch `cloud/06-security` |
| Research note | `ops/research-local-data.md` |

## Dataset candidates (names and licence tags checked on the Hugging Face hub, 2026-12-01; contents not checked)

- FinanceBench open sample: `PatronusAI/financebench`, 150 annotated examples, licence tag CC BY-NC 4.0. Non-commercial: do not commit its text or documents; fetch by script, credit the source, and say so in `bench/public/SOURCES.md`.
- ParaShoot: `imvladikon/parashoot`, Hebrew question answering in the style of SQuAD over Wikipedia articles. The hub page shows no licence tag: check the original publication's licence before use. Hebrew Wikipedia text is CC BY-SA.
- HeQ: not found on the hub by search. Look for it elsewhere, or skip it.
- BEIR FiQA or SciFact: not checked yet.

Rule: a dataset whose licence is non-commercial or unclear stays out of the repository and is fetched by a script.
