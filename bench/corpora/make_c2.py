#!/usr/bin/env python3
# ruff: noqa: E501
"""Generate benchmark corpus C2: a synthetic Hebrew and English accounting-office folder (32 files).

    python bench/corpora/make_c2.py --generate bench/corpora/c2     # regenerate the committed corpus
    python bench/corpora/make_c2.py --write-manifest                # rewrite bench/corpora/c2.sha256 from bench/corpora/c2
    python bench/corpora/make_c2.py --install /home/user/bench-corpora/c2   # copy the committed corpus to a fixed read-only path and verify
    python bench/corpora/make_c2.py --verify /home/user/bench-corpora/c2

Everything in this folder is invented for the test (people, firm, amounts, dates); nothing is a real record. The formats
are the point: DOCX, XLSX, PPTX, a cp1255 text file, Hebrew and English Markdown and CSV, and four PDFs of three kinds:
a Chromium print (PDFium returns it with displaced brackets and numbering marks, the defects the engine's Hebrew
text-order repair targets), two PDFs written by reportlab with the glyphs placed in visual order (a different
producer; poppler and PDFium both return them in logical order, so they test producer variety, not a defect), and
one image-only PDF with no text layer at all (a scan; needs OCR or a model that reads images). The committed bytes
are the corpus of record: the Chromium print carries a creation time, and
zlib output can differ between versions, so a regeneration is equivalent in content but its SHA-256 values may differ.
OOXML files are normalised (fixed timestamps) so most of them regenerate byte for byte on the same library versions.

Limits to state with any result: synthetic documents written by the benchmark author, one small office, one language
mix; the machine that runs the shell arm may have python-docx, openpyxl and python-pptx installed, which a typical
user's machine does not.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMITTED = HERE / "c2"
MANIFEST = HERE / "c2.sha256"
EXPECTED_FILES = 32
FIXED = datetime(2026, 11, 20, 12, 0, 0)
FIXED_ISO = "2026-11-20T12:00:00Z"
ZIP_DT = (2026, 11, 20, 12, 0, 0)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
HEB = re.compile(r"[֐-׿]")

DIRS = ["חוזים", "כספים", "מצגות", "פרוטוקולים", "לקוחות", "נהלים", "סרוקים", "notes"]


# ---------------------------------------------------------------- helpers


def normalise_ooxml(path: Path) -> None:
    """Rewrite a DOCX/XLSX/PPTX zip with fixed entry timestamps and fixed core-property dates."""
    with zipfile.ZipFile(path) as zin:
        items = [(i.filename, zin.read(i.filename)) for i in zin.infolist()]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in items:
            if name == "docProps/core.xml":
                text = data.decode("utf-8")
                text = re.sub(
                    r"(<dcterms:(created|modified)[^>]*>)[^<]*(</dcterms:\2>)", rf"\g<1>{FIXED_ISO}\g<3>", text
                )
                data = text.encode("utf-8")
            info = zipfile.ZipInfo(name, date_time=ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zout.writestr(info, data)
    tmp.replace(path)


def make_docx(path: Path, title: str, paras: list[str], table: list[list[str]] | None = None, rtl: bool = True) -> None:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    d = docx.Document()
    d.core_properties.author = "Golan and Partners (synthetic)"
    d.core_properties.last_modified_by = "synthetic"
    d.core_properties.created = FIXED
    d.core_properties.modified = FIXED
    d.add_heading(title, 1)
    for p in paras:
        para = d.add_paragraph(p)
        if rtl:
            para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if table:
        t = d.add_table(rows=len(table), cols=len(table[0]))
        for i, row in enumerate(table):
            for j, cell in enumerate(row):
                t.cell(i, j).text = str(cell)
    d.save(path)
    normalise_ooxml(path)


def make_xlsx(path: Path, sheets: list[tuple[str, list[list]]]) -> None:
    import openpyxl

    wb = openpyxl.Workbook()
    wb.properties.creator = "synthetic"
    wb.properties.created = FIXED
    wb.properties.modified = FIXED
    first = True
    for name, rows in sheets:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = name
        for r in rows:
            ws.append(r)
    wb.save(path)
    normalise_ooxml(path)


def make_pptx(path: Path, slides: list[tuple[str, list[str]]]) -> None:
    from pptx import Presentation

    prs = Presentation()
    prs.core_properties.author = "synthetic"
    prs.core_properties.created = FIXED
    prs.core_properties.modified = FIXED
    for title, bullets in slides:
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        tf = s.placeholders[1].text_frame
        tf.text = bullets[0]
        for b in bullets[1:]:
            tf.add_paragraph().text = b
    prs.save(path)
    normalise_ooxml(path)


def visual_token(tok: str) -> str:
    """A token as a visual-order (left to right) string: Hebrew runs reversed, digit runs kept."""
    if not HEB.search(tok):
        return tok
    parts = re.split(r"(\d[\d,.:/%]*)", tok)
    out = []
    for i, part in enumerate(parts):
        out.append(part if i % 2 else part[::-1])
    return "".join(reversed(out))


def visual_line(line: str) -> str:
    return " ".join(visual_token(t) for t in reversed(line.split(" ")))


def make_visual_pdf(path: Path, title: str, lines: list[str]) -> None:
    """A PDF written by reportlab with Hebrew glyphs placed in visual order (extractors return logical order)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("DejaVu", FONT))
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    c.setTitle(title)
    c.setAuthor("synthetic")
    width, height = A4
    right = width - 60
    y = height - 90
    c.setFont("DejaVu", 18)
    c.drawRightString(right, y, visual_line(title))
    y -= 40
    c.setFont("DejaVu", 13)
    for para in lines:
        words, cur = para.split(" "), ""
        wrapped = []
        for w in words:
            trial = (cur + " " + w).strip()
            if pdfmetrics.stringWidth(trial, "DejaVu", 13) > width - 120 and cur:
                wrapped.append(cur)
                cur = w
            else:
                cur = trial
        wrapped.append(cur)
        for ln in wrapped:
            c.drawRightString(right, y, visual_line(ln))
            y -= 22
        y -= 8
    c.showPage()
    c.save()


def make_image_pdf(path: Path, png: Path) -> None:
    """A PDF that is only a picture of a page: no text layer."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    width, height = A4
    c.drawImage(str(png), 30, height - 30 - 400, width=width - 60, height=400, preserveAspectRatio=True, mask=None)
    c.showPage()
    c.save()


# ---------------------------------------------------------------- content


def build(dest: Path) -> None:
    for d in DIRS:
        (dest / d).mkdir(parents=True, exist_ok=True)

    # --- contracts
    make_docx(
        dest / "חוזים" / "הסכם-שכירות-לוי.docx",
        "הסכם שכירות בלתי מוגנת - משפחת לוי",
        [
            "הסכם זה נערך ונחתם בתל אביב ביום 3 במרץ 2026 בין המשכיר, משרד גולן ושות', לבין השוכרים, יעל ואבי לוי.",
            "המושכר: דירת שלושה חדרים ברחוב הירקון 114, תל אביב.",
            'דמי השכירות החודשיים יעמדו על 6,400 ש"ח וישולמו עד ה-5 בכל חודש.',
            "צד המבקש לסיים את ההסכם לפני תום התקופה ימסור לצד השני הודעה מוקדמת בכתב של 60 יום לפחות.",
            "להבטחת התחייבויותיהם יפקידו השוכרים ערבות בגובה שלושה חודשי שכירות.",
            'איחור בתשלום דמי השכירות יחויב בקנס של 150 ש"ח לכל יום איחור.',
        ],
        table=[["סעיף", "ערך"], ["תקופת השכירות", "12 חודשים"], ["אופציה", "שנה נוספת"]],
    )
    make_docx(
        dest / "חוזים" / "הסכם-שכירות-כהן.docx",
        "הסכם שכירות בלתי מוגנת - דניאל כהן",
        [
            "הסכם זה נערך ונחתם ברמת גן ביום 18 במאי 2026 בין המשכיר, משרד גולן ושות', לבין השוכר, דניאל כהן.",
            "המושכר: דירת שני חדרים ברחוב ביאליק 27, רמת גן.",
            'דמי השכירות החודשיים יעמדו על 5,200 ש"ח וישולמו עד ה-1 בכל חודש.',
            "צד המבקש לסיים את ההסכם לפני תום התקופה ימסור לצד השני הודעה מוקדמת בכתב של 30 יום לפחות.",
            "להבטחת התחייבויותיו יפקיד השוכר ערבות בגובה שני חודשי שכירות.",
        ],
    )
    make_docx(
        dest / "חוזים" / "הסכם-העסקה-שגיא.docx",
        "הסכם העסקה - דנה שגיא",
        [
            "הסכם זה נחתם בתל אביב ביום 12 בדצמבר 2024 בין משרד גולן ושות' (להלן: המעסיק) לבין גב' דנה שגיא (להלן: העובדת).",
            "העובדת תועסק בתפקיד מנהלת משרד, החל מיום 1 בינואר 2025.",
            'השכר החודשי ברוטו יעמוד על 14,500 ש"ח.',
            "תקופת ההודעה המוקדמת לסיום ההעסקה היא 45 יום.",
            "העובדת זכאית ל-22 ימי חופשה שנתית בתשלום.",
            "המעסיק יפריש לקרן ההשתלמות 7.5% מהשכר והעובדת 2.5%.",
        ],
        table=[["נושא", "פרט"], ["תפקיד", "מנהלת משרד"], ["היקף משרה", "100%"]],
    )
    make_visual_pdf(
        dest / "חוזים" / "הסכם-סודיות-רוזן.pdf",
        "הסכם סודיות",
        [
            "הסכם זה נחתם ביום 22 ביולי 2026 בין משרד גולן ושות' לבין מרפאת שיניים ד\"ר רוזן.",
            "המשרד מתחייב לשמור בסוד כל מידע פיננסי ואישי של המרפאה ושל מטופליה.",
            "חובת הסודיות תחול למשך 3 שנים ממועד החתימה.",
            'הפרת ההסכם תחייב את המפר בפיצוי מוסכם בסך 25,000 ש"ח.',
            "סמכות השיפוט הבלעדית נתונה לבתי המשפט בתל אביב.",
        ],
    )
    make_visual_pdf(
        dest / "חוזים" / "אישור-ביטוח-הפניקס.pdf",
        "אישור ביטוח אחריות מקצועית",
        [
            "המבטחת: הפניקס חברה לביטוח.",
            "המבוטח: משרד גולן ושות'.",
            "מספר פוליסה: 7741920",
            "תחילת הביטוח ב-1 בינואר 2027 למשך שנה.",
            'גבול האחריות לאירוע: 2,000,000 ש"ח',
            'הפרמיה השנתית: 18,400 ש"ח',
            "האישור הונפק ביום 3 בנובמבר 2026.",
        ],
    )

    # --- finance
    make_xlsx(
        dest / "כספים" / "תקציב-2026.xlsx",
        [
            (
                "תקציב",
                [
                    ["סעיף", "רבעון 1", "רבעון 2", "רבעון 3", "רבעון 4"],
                    ["שכר", 210000, 210000, 225000, 225000],
                    ["שיווק", 30000, 36000, 48000, 52000],
                    ["נסיעות", 4000, 4500, 3800, 5000],
                    ["תוכנה ומנויים", 9000, 9000, 9600, 9600],
                ],
            ),
            ("הנחות יסוד", [["הנחה", "ערך"], ["גידול במספר הלקוחות", "8% בשנה"], ["מדד", "2.5%"]]),
        ],
    )
    make_xlsx(
        dest / "כספים" / "דוח-הוצאות-אוגוסט.xlsx",
        [
            (
                "אוגוסט",
                [
                    ["תאריך", "ספק", "תיאור", "סכום"],
                    ["2026-08-03", "בזק", "תקשורת", 412],
                    ["2026-08-11", "אופיס דיפו", "ציוד משרדי", 1290],
                    ["2026-08-20", "רב-קו", "נסיעות", 260],
                ],
            )
        ],
    )
    make_xlsx(
        dest / "כספים" / "דוח-הוצאות-ספטמבר.xlsx",
        [
            (
                "ספטמבר",
                [
                    ["תאריך", "ספק", "תיאור", "סכום"],
                    ["2026-09-02", "בזק", "תקשורת", 412],
                    ["2026-09-09", "אופיס דיפו", "ציוד משרדי", 2340],
                    ["2026-09-17", "גט מוניות", "נסיעות", 185],
                    ["2026-09-28", "מאפיית הכפר", "כיבוד", 640],
                ],
            )
        ],
    )
    make_xlsx(
        dest / "כספים" / "דוח-הוצאות-אוקטובר.xlsx",
        [
            (
                "אוקטובר",
                [
                    ["תאריך", "ספק", "תיאור", "סכום"],
                    ["2026-10-04", "בזק", "תקשורת", 412],
                    ["2026-10-12", "פייסבוק", "פרסום", 3800],
                    ["2026-10-21", "לשכת רואי החשבון", "הדרכה מקצועית", 1650],
                    ["2026-10-30", "גט מוניות", "נסיעות", 220],
                ],
            )
        ],
    )
    for year, label, vals in (
        ("2025", "", (95, 1100, 6500, 450)),
        ("2026", "", (105, 1180, 7200, 480)),
        ("2027-טיוטה", "טיוטה לדיון - טרם אושרה", (115, 1250, 7800, 520)),
    ):
        rows = ([[label]] if label else []) + [
            ["שירות", 'מחיר בש"ח'],
            ["חשבות שכר - לעובד", vals[0]],
            ["הנהלת חשבונות חודשית", vals[1]],
            ["דוח שנתי לחברה", vals[2]],
            ["ייעוץ מס - לשעה", vals[3]],
        ]
        make_xlsx(dest / "כספים" / f"מחירון-{year}.xlsx", [("שירותים", rows)])

    # --- presentations
    make_pptx(
        dest / "מצגות" / "סקירת-רבעון-3.pptx",
        [
            ("סקירת רבעון שלישי 2026", ["משרד גולן ושות'", "הוצג להנהלה באוקטובר 2026"]),
            ("לקוחות", ["שיעור הנטישה ירד מ-7% ל-4.5%", "נוספו 11 לקוחות חדשים", "מדד שביעות הרצון עמד על 41"]),
            ("החלטות", ["פתיחת הסניף בחיפה נדחית למרץ 2027", "גיוס מנהלת חשבונות נוספת אושר"]),
        ],
    )
    make_pptx(
        dest / "מצגות" / "סקירת-רבעון-2.pptx",
        [
            ("סקירת רבעון שני 2026", ["משרד גולן ושות'", "הוצג להנהלה ביולי 2026"]),
            ("לקוחות", ["שיעור הנטישה עמד על 7%", "נוספו 6 לקוחות חדשים", "מדד שביעות הרצון עמד על 38"]),
            ("החלטות", ["הקמת צוות שכר נפרד", "בחינת מעבר למשרד חדש נדחית לרבעון הבא"]),
        ],
    )
    make_pptx(
        dest / "מצגות" / "תוכנית-שיווק.pptx",
        [
            ("תוכנית שיווק 2027", ["טיוטה לדיון"]),
            ("ערוצים", ["המלצות מלקוחות קיימים", "הרצאות בלשכת המסחר", "ניוזלטר חודשי"]),
        ],
    )
    make_pptx(
        dest / "מצגות" / "הדרכת-עובדים-חדשים.pptx",
        [
            ("קליטת עובדים חדשים", ["משרד גולן ושות'", "תהליך בן 90 יום"]),
            ("שבוע ראשון", ["היכרות עם מערכת חילן", "מעבר על נוהל סגירת חודש"]),
            ("חודש שני", ["ליווי של רואה חשבון בכיר", "השתתפות בשיחות לקוח"]),
            ("יום 90", ["שיחת הערכה עם נועם גולן", "קביעת יעדים לשנה"]),
        ],
    )

    # --- minutes
    (dest / "פרוטוקולים" / "ישיבת-הנהלה-2026-09.txt").write_bytes(
        (
            "פרוטוקול ישיבת הנהלה - 14 בספטמבר 2026\r\n"
            "נוכחים: נועם גולן, דנה שגיא, אורי בן דוד\r\n\r\n"
            "1. ביטוח אחריות מקצועית\r\n"
            "לאחר השוואת שלוש הצעות הוחלט להעביר את הפוליסה לחברת הפניקס החל מ-1 בינואר 2027.\r\n"
            "דנה אחראית על ביצוע המעבר ועל ביטול הפוליסה הקיימת.\r\n\r\n"
            "2. כוח אדם\r\n"
            "אושר גיוס של מנהלת חשבונות שנייה.\r\n"
        ).encode("cp1255")
    )
    (dest / "פרוטוקולים" / "ישיבת-הנהלה-2026-10.md").write_text(
        "# פרוטוקול ישיבת הנהלה - 19 באוקטובר 2026\n\n"
        "נוכחים: נועם גולן, דנה שגיא\n\n"
        '## תמחור\n\nהוחלט להעלות את המחיר של הנהלת חשבונות חודשית ל-1,250 ש"ח החל מפברואר 2027.\n\n'
        "## קליטת לקוחות\n\nכל לקוח חדש יקבל שיחת פתיחה של חצי שעה ורשימת מסמכים נדרשים.\n",
        encoding="utf-8",
    )
    make_docx(
        dest / "פרוטוקולים" / "ישיבת-הנהלה-2026-11.docx",
        "פרוטוקול ישיבת הנהלה - 16 בנובמבר 2026",
        [
            "נוכחים: נועם גולן, דנה שגיא, אורי בן דוד.",
            "1. מקום המשרד: הוחלט שלא לחדש את חוזה השכירות ברחוב ז'בוטינסקי 12 ולעבור למשרד חדש ברחוב הרצל 40 ברמת גן. "
            'המעבר ייכנס לתוקף ב-1 באפריל 2027 ודמי השכירות החודשיים יעמדו על 11,200 ש"ח.',
            "2. תמחור: בהמשך להחלטת ישיבת אוקטובר, מועד העלאת המחיר של הנהלת חשבונות חודשית נדחה מפברואר 2027 לאפריל 2027.",
            "3. תוכנה: אושרה רכישת רישיונות ל-12 משתמשים. אורי בן דוד אחראי על הביצוע.",
        ],
    )

    # --- clients
    make_docx(
        dest / "לקוחות" / "סיכום-פגישה-מזרחי.docx",
        "סיכום פגישת היכרות - מזרחי יבוא ושיווק",
        [
            "בפגישה השתתפו רונית מזרחי ונועם גולן. החברה מייבאת כלי בית ומעסיקה 14 עובדים.",
            "הלקוחה מבקשת הנהלת חשבונות חודשית ודוח רווח והפסד רבעוני.",
            "סוכם שנשלח הצעת מחיר עד סוף השבוע.",
        ],
    )
    make_docx(
        dest / "לקוחות" / "סיכום-פגישה-רוזן.docx",
        'סיכום פגישת היכרות - מרפאת שיניים ד"ר רוזן',
        [
            'בפגישה השתתפו ד"ר מיכל רוזן ונועם גולן. המרפאה בנתניה ומעסיקה 6 עובדים.',
            "הלקוחה מבקשת שירותי שכר בלבד, עם הפקת תלושים עד ה-9 בכל חודש.",
            "פגישת המשך נקבעה ל-24 בנובמבר 2026.",
        ],
    )
    make_docx(
        dest / "לקוחות" / "הצעת-מחיר-פרחי-הגליל.docx",
        'הצעת מחיר - פרחי הגליל בע"מ',
        [
            "ההצעה ניתנה ביום 5 באוקטובר 2026 ותקפה ל-30 יום.",
        ],
        table=[
            ["שירות", "מחיר חודשי"],
            ["הנהלת חשבונות חודשית", '1,180 ש"ח'],
            ["חשבות שכר ל-5 עובדים", '525 ש"ח'],
            ['סה"כ לחודש', '1,705 ש"ח'],
        ],
    )
    with open(dest / "לקוחות" / "רשימת-לקוחות.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["לקוח", "תחום", "סוג שירות", "מאז"])
        w.writerow(["מזרחי יבוא ושיווק", "יבוא", "הנהלת חשבונות", "2026"])
        w.writerow(["אורן טכנולוגיות", "תוכנה", "ייעוץ מס ושירות שוטף", "2025"])
        w.writerow(["קפה נחלת", "מסעדנות", "שכר", "2024"])
    (dest / "לקוחות" / "halevi-logistics-client-notes.md").write_text(
        "# Halevi Logistics, client notes\n\n"
        "Freight forwarder, 23 employees, client since March 2024. Main contact: Tamar Halevi.\n"
        "Invoices are issued on the 25th of each month with payment terms of net 45 days.\n"
        "Late payments carry interest of 1.5% per month. The annual audit is scheduled every April.\n",
        encoding="utf-8",
    )

    # --- procedures
    (dest / "נהלים" / "נוהל-סגירת-חודש.md").write_text(
        "# נוהל סגירת חודש\n\nסגירת החודש מתבצעת בשלבים קבועים:\n\n"
        "1. ריכוז חשבוניות וקבלות מהלקוח עד היום ה-3 בחודש העוקב.\n"
        "2. התאמות בנק עד היום ה-5.\n"
        '3. סגירת החודש וחישוב מע"מ עד היום ה-7.\n'
        "4. שליחת הדוח ללקוח עד היום ה-9.\n\n"
        "במקרה של איחור מעל יומיים יש לעדכן את נועם גולן.\n",
        encoding="utf-8",
    )
    make_docx(
        dest / "נהלים" / "travel-policy.docx",
        "Travel and expenses policy",
        [
            "Domestic overnight trips are reimbursed at a per-diem of 380 NIS.",
            "Hotel nights are capped at 750 NIS.",
            "Flights are economy class only.",
            "Receipts are required for any expense above 80 NIS.",
            "Trips longer than 3 days need approval from the managing partner, Noam Golan.",
        ],
        rtl=False,
    )
    (dest / "נהלים" / "it-security-policy.md").write_text(
        "# IT and security policy\n\n"
        "- Backups run every Friday at 02:00 to the encrypted NAS in the server closet.\n"
        "- Passwords are kept in the office password manager; MFA is mandatory for e-mail and for the tax authority portal.\n"
        "- Laptops are replaced every 4 years.\n"
        "- A lost device must be reported to Dana Sagi within 24 hours.\n",
        encoding="utf-8",
    )

    # --- notes
    (dest / "notes" / "vendor-list.md").write_text(
        "# Vendor list\n\n- Payroll software: Hilan\n- Document scanning: ScanSnap service, monthly visit\n"
        "- IT support: Bar Networks, 4 hours a month\n",
        encoding="utf-8",
    )
    (dest / "notes" / "onboarding-checklist.md").write_text(
        "# New client onboarding\n\n1. Signed engagement letter\n2. Power of attorney for the tax authority\n"
        "3. Bank statements for the last 12 months\n",
        encoding="utf-8",
    )
    (dest / "notes" / "meeting-ideas-scratch.txt").write_text(
        "רעיונות לישיבה הבאה\n- לבדוק מחירי חניה ליד הרצל 40\n- להזמין עוגה לסיום הרבעון\n"
        "- Ask Uri about the Hilan license count\n",
        encoding="utf-8",
    )

    # --- Chromium-made files: the logical-order PDF and the picture of a receipt
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "receipt.png"
        script = HERE / "c2_chromium.js"
        subprocess.run(
            ["node", str(script), str(dest / "חוזים" / "הסכם-שירות-אורן-טכנולוגיות.pdf"), str(png)], check=True
        )
        make_image_pdf(dest / "סרוקים" / "קבלה-ארנונה-2026.pdf", png)


# ---------------------------------------------------------------- manifest


def file_hashes(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def verify(root: Path) -> int:
    got = file_hashes(root)
    want = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if digest and name:
            want[name] = digest
    bad = sorted(n for n in want if got.get(n) != want[n])
    extra = sorted(set(got) - set(want))
    print(f"files {len(got)} (expected {EXPECTED_FILES}), differing {len(bad)}, extra {len(extra)}")
    for n in (bad + extra)[:10]:
        print("  ", n)
    return 0 if not bad and not extra and len(got) == EXPECTED_FILES else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--generate", type=Path, metavar="DIR", help="build the corpus into an empty DIR")
    g.add_argument("--write-manifest", action="store_true", help="hash the committed corpus into c2.sha256")
    g.add_argument("--install", type=Path, metavar="DIR", help="copy the committed corpus to DIR and verify")
    g.add_argument("--verify", type=Path, metavar="DIR")
    a = ap.parse_args(argv)
    if a.generate:
        if a.generate.exists() and any(a.generate.iterdir()):
            raise SystemExit(f"{a.generate} is not empty")
        build(a.generate)
        print(f"generated {len(file_hashes(a.generate))} files in {a.generate}")
        return 0
    if a.write_manifest:
        hashes = file_hashes(COMMITTED)
        MANIFEST.write_text("".join(f"{h}  {n}\n" for n, h in hashes.items()), encoding="utf-8")
        print(f"wrote {MANIFEST} ({len(hashes)} files)")
        return 0
    if a.install:
        if a.install.exists() and any(a.install.iterdir()):
            raise SystemExit(f"{a.install} is not empty; use --verify")
        shutil.copytree(COMMITTED, a.install, dirs_exist_ok=True)
        for p in a.install.rglob("*"):
            p.chmod(0o555 if p.is_dir() else 0o444)
        return verify(a.install)
    return verify(a.verify)


if __name__ == "__main__":
    sys.exit(main())
