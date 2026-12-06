// Two files of corpus C2 that need a real browser: a Hebrew PDF with a logical-order text layer, and the picture of a
// receipt (turned into an image-only PDF by make_c2.py). Usage: node c2_chromium.js <out.pdf> <out.png>
// Needs the `playwright` package and a Chromium (the benchmark machine has both; a plain checkout does not need to
// run this: the committed corpus is the record).
const { chromium } = require('playwright');

const [pdfPath, pngPath] = process.argv.slice(2);

const contract = `<html dir="rtl" lang="he"><head><meta charset="utf-8"><style>body{font-family:'DejaVu Sans',sans-serif;font-size:13pt;line-height:1.7;margin:40px}h1{font-size:18pt}</style></head><body>
<h1>הסכם שירות ותחזוקה - אורן טכנולוגיות בע"מ</h1>
<p>הסכם זה נחתם ביום 9 ביוני 2026 בין משרד גולן ושות' (להלן: "נותן השירות") לבין אורן טכנולוגיות בע"מ (להלן: "הלקוח").</p>
<p>1. תקופת ההסכם היא 24 חודשים ממועד החתימה.</p>
<p>2. נותן השירות מתחייב להגיב לכל תקלה קריטית בתוך 4 שעות עבודה ממועד הדיווח.</p>
<p>3. בגין כל יום איחור במתן המענה יזוכה הלקוח בפיצוי בשיעור 2% מהתשלום החודשי, ועד לתקרה של 20%.</p>
<p>4. התשלום החודשי יעמוד על 3,800 ש"ח בתוספת מע"מ.</p>
<p>5. כל צד רשאי לסיים את ההסכם בהודעה בכתב של 90 יום.</p>
</body></html>`;

const receipt = `<html dir="rtl" lang="he"><head><meta charset="utf-8"><style>
body{font-family:'DejaVu Sans',sans-serif;margin:0;background:#e9e4d6}
.page{width:640px;margin:34px auto;border:2px solid #444;padding:22px 28px;background:#fffdf4;transform:rotate(0.8deg);filter:contrast(0.92)}
h2{margin:0 0 4px 0;font-size:20pt} h3{margin:0 0 14px 0;font-size:14pt;font-weight:normal}
td{padding:5px 8px;font-size:13pt} td:first-child{color:#444;width:42%} .sum{font-weight:bold;font-size:15pt}
.stamp{margin-top:18px;border:2px solid #703030;color:#703030;display:inline-block;padding:4px 14px;transform:rotate(-4deg)}
</style></head><body><div class="page">
<h2>עיריית תל אביב-יפו</h2><h3>קבלה על תשלום ארנונה - שנת 2026</h3>
<table><tr><td>נכס</td><td>ז'בוטינסקי 12, תל אביב</td></tr>
<tr><td>משלם</td><td>משרד גולן ושות'</td></tr>
<tr><td class="sum">סכום ששולם</td><td class="sum">8,430 ש"ח</td></tr>
<tr><td>תאריך תשלום</td><td>12.10.2026</td></tr>
<tr><td>אמצעי תשלום</td><td>הוראת קבע</td></tr></table>
<div class="stamp">שולם</div></div></body></html>`;

(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 760, height: 520 }, deviceScaleFactor: 2 });
  await p.setContent(contract);
  await p.pdf({ path: pdfPath, format: 'A4' });
  await p.setContent(receipt);
  await p.screenshot({ path: pngPath });
  await b.close();
})();
