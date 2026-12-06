# Corpus C2: a synthetic Hebrew and English office folder

32 invented files for a small accounting office ("Golan and Partners"): people, firm, amounts and dates are made up for
this benchmark. The point is the mix of formats and languages, not the content.

| Folder | Files |
|---|---|
| `חוזים` (contracts) | 2 rental agreements (DOCX), an employment agreement (DOCX), a service agreement (PDF, Chromium print), a confidentiality agreement (PDF, reportlab), an insurance certificate (PDF, reportlab) |
| `כספים` (finance) | budget 2026 (XLSX, two sheets), expense reports for August, September, October (XLSX), three near-identical price lists 2025, 2026, 2027-draft (XLSX) |
| `מצגות` (presentations) | Q2 and Q3 reviews, marketing plan, new-hire training (PPTX) |
| `פרוטוקולים` (minutes) | September (TXT, cp1255), October (Markdown), November (DOCX) |
| `לקוחות` (clients) | two meeting summaries and a price quote (DOCX), client list (CSV), one English client note (Markdown) |
| `נהלים` (procedures) | month-end close (Markdown, Hebrew), travel policy (DOCX, English), IT policy (Markdown, English) |
| `סרוקים` (scans) | a property-tax receipt as an image-only PDF: no text layer, needs OCR or a model that reads images |
| `notes` | vendor list, onboarding checklist (English), a scratch note (Hebrew and English) |

What each kind of file tests:

- **Near-duplicates**: the three price lists differ only in numbers; the three minutes and the three expense reports
  need the right file, and "newest" or "oldest" needs the dates inside the documents (file times are all the same).
- **Hebrew prefixes and mixed languages**: natural Hebrew with prefixed words (`בחוזה`, `להסכם`), English documents
  next to Hebrew ones, a Hebrew question about an English document.
- **PDF producers**: the Chromium print comes out of PDFium with displaced brackets and numbering marks (the defect
  the engine's Hebrew text-order repair targets); the two reportlab PDFs place Hebrew glyphs in visual order and
  both poppler and PDFium return them in logical order (producer variety, not a defect); the scan has no text.
- **Spreadsheets**: sums over several cells or several files; a draft sheet marked as not approved.

Generation and checks: `python bench/corpora/make_c2.py --generate DIR` rebuilds the folder (needs python-docx,
openpyxl, python-pptx, reportlab, and Node with Playwright and Chromium for the two browser-made files);
`--install DIR` copies the committed folder `bench/corpora/c2/` to a fixed read-only path and verifies it against
`c2.sha256`. 30 of the 32 files regenerate byte for byte; the Chromium print and the receipt differ by timestamp, so
the committed bytes are the corpus of record.

Limits to state with any result: synthetic documents written by the benchmark author; one small office; the machine
that runs the shell arm may have python-docx, openpyxl and python-pptx installed, which a typical user's machine does
not; two PDFs of the four are easy for every extractor tested.
