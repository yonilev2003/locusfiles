# Locus licence: questions and answers

Copyright 2026 Yonathan Levy. This page explains the licence in plain words. It is not legal advice and it does not
change the licence; if it and [`LICENSE`](LICENSE) ever disagree, the LICENSE file wins.

## Which licence?

From version 0.2.1, Locus is licensed under the **Apache License 2.0** (`Apache-2.0`): the engine in `src/locus/`
(published on PyPI as `locusfiles`) and everything else in this repository. The text is [`LICENSE`](LICENSE), the
canonical Apache text, unchanged; the package ships the same file and the [`NOTICE`](src/locus/NOTICE). You may use,
copy, modify and distribute Locus, including commercially, under its terms. It is open source. Third-party material
keeps its own licence: the bundled BIP39 word list (MIT, see the NOTICE) and the public datasets and documents that
[`benchmarks/`](benchmarks/) refers to (each named there with its licence).

## What about versions published before 0.2.1?

Versions published before 0.2.1 keep the licence they were published under: 0.2.0 under the PolyForm Noncommercial
License 1.0.0, and 0.1.0, 0.1.3 and 0.1.4 under FSL-1.1-ALv2. The licence inside each package is the one that applies
to that package. Apache-2.0 is broader than both, so nothing anyone already had is taken away; to use Locus under
Apache-2.0, use 0.2.1 or later.

## May I use the name and the logo?

The licence covers the code and documentation, not the name "Locus" or the logo as trademarks (section 6 of the
licence). Saying truthfully that your work is based on Locus is fine; presenting your product as Locus is not.

## Is there a warranty?

No. Locus is provided "as is", without warranties or conditions of any kind, and the licence limits liability for
damages. See sections 7 and 8 of the licence. The hosted services (the relay, the website) are not covered by this
licence; their own terms apply.

## What must I keep if I redistribute it?

A copy of the licence, the `NOTICE` file, and a notice in each file you change saying that you changed it (section 4).
Third-party packages that Locus depends on keep their own licences: see
[`src/locus/THIRD_PARTY_LICENSES.md`](src/locus/THIRD_PARTY_LICENSES.md).

## How are contributions licensed?

Under Apache-2.0, the same as the project (section 5 of the licence). See [CONTRIBUTING.md](CONTRIBUTING.md).
