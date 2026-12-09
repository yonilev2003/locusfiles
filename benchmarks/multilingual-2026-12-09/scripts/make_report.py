"""Aggregate run_bench.py outputs into results.csv and draw wordcloud.png and bars.png.

Usage: python -I make_report.py OUT_DIR REPORT_DIR
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

# code -> (English name, family)
BELEBELE = {
    "eng_Latn": ("English", "Indo-European: Germanic"),
    "zho_Hans": ("Chinese", "Sino-Tibetan"),
    "hin_Deva": ("Hindi", "Indo-European: Indo-Aryan"),
    "spa_Latn": ("Spanish", "Indo-European: Romance"),
    "fra_Latn": ("French", "Indo-European: Romance"),
    "arb_Arab": ("Arabic", "Afro-Asiatic: Semitic"),
    "ben_Beng": ("Bengali", "Indo-European: Indo-Aryan"),
    "por_Latn": ("Portuguese", "Indo-European: Romance"),
    "rus_Cyrl": ("Russian", "Indo-European: Slavic"),
    "urd_Arab": ("Urdu", "Indo-European: Indo-Aryan"),
    "ind_Latn": ("Indonesian", "Austronesian"),
    "deu_Latn": ("German", "Indo-European: Germanic"),
    "jpn_Jpan": ("Japanese", "Japonic"),
    "mar_Deva": ("Marathi", "Indo-European: Indo-Aryan"),
    "tel_Telu": ("Telugu", "Dravidian"),
    "tur_Latn": ("Turkish", "Turkic"),
    "tam_Taml": ("Tamil", "Dravidian"),
    "vie_Latn": ("Vietnamese", "Austroasiatic"),
    "kor_Hang": ("Korean", "Koreanic"),
    "ita_Latn": ("Italian", "Indo-European: Romance"),
    "heb_Hebr": ("Hebrew", "Afro-Asiatic: Semitic"),
    "pes_Arab": ("Persian", "Indo-European: Iranian"),
    "ukr_Cyrl": ("Ukrainian", "Indo-European: Slavic"),
    "tha_Thai": ("Thai", "Kra-Dai"),
    "swh_Latn": ("Swahili", "Niger-Congo"),
    "amh_Ethi": ("Amharic", "Afro-Asiatic: Semitic"),
}
XQUAD = {
    "ar": ("Arabic", "Afro-Asiatic: Semitic"),
    "de": ("German", "Indo-European: Germanic"),
    "el": ("Greek", "Indo-European: Hellenic"),
    "en": ("English", "Indo-European: Germanic"),
    "es": ("Spanish", "Indo-European: Romance"),
    "hi": ("Hindi", "Indo-European: Indo-Aryan"),
    "ro": ("Romanian", "Indo-European: Romance"),
    "ru": ("Russian", "Indo-European: Slavic"),
    "th": ("Thai", "Kra-Dai"),
    "tr": ("Turkish", "Turkic"),
    "vi": ("Vietnamese", "Austroasiatic"),
    "zh": ("Chinese", "Sino-Tibetan"),
}

# Families with several languages get the validated reference slots (blue, orange, aqua, violet, green, magenta);
# one-language families get further, darker hues. Colour is a secondary cue: bars.png also prints the family.
FAMILY_COLOUR = {
    "Indo-European: Germanic": "#257de0",
    "Indo-European: Romance": "#f47230",
    "Indo-European: Slavic": "#00a888",
    "Indo-European: Indo-Aryan": "#6a4ce2",
    "Indo-European: Iranian": "#9887ef",  # a lighter step of the Indo-Aryan violet: both Indo-Iranian
    "Afro-Asiatic: Semitic": "#008a17",
    "Dravidian": "#d28e05",
    "Sino-Tibetan": "#dc3c3d",
    "Austronesian": "#8c564b",
    "Turkic": "#0e3d7e",
    "Japonic": "#7a7a7a",
    "Koreanic": "#7b8f00",
    "Austroasiatic": "#00838f",
    "Niger-Congo": "#e24d8b",
    "Kra-Dai": "#9c27b0",
}
FAMILY_ORDER = list(FAMILY_COLOUR)

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
plt.rcParams["font.family"] = "Inter"
TITLE = "Popular languages in the LLM world (our selection)"
MODEL_LINE = ("Locus 0.2.0 default local model: intfloat/multilingual-e5-small, file onnx/model_qint8_avx512_vnni.onnx, "
              "with Locus's 'query: ' / 'passage: ' prefixes")
CAVEAT = ("Public benchmark (Belebele): short, clean passages, not real folders; search only, no reranker. "
          "Run by us on 2026-12-09; not independently reproduced.")


def load(out: Path, taskset: str, meta: dict) -> list[dict]:
    rows = []
    for code, (name, fam) in meta.items():
        p = out / taskset / f"{code}.json"
        if not p.exists():
            continue
        r = json.loads(p.read_text())
        rows.append({"code": code, "name": name, "family": fam, **r})
    return rows


def write_csv(path: Path, bel: list[dict], xq: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lang", "family", "dataset", "task", "n", "recall@1", "recall@5", "mrr@10", "ci_low", "ci_high"])
        for dataset, rows in (("belebele", bel), ("xquad", xq)):
            for r in sorted(rows, key=lambda r: -r["monolingual"]["recall@5"]):
                for task, key in (("monolingual", "monolingual"), ("cross_to_english", "cross_to_english")):
                    s = r.get(key)
                    if not s:
                        continue
                    w.writerow([f"{r['name']} ({r['code']})", r["family"], dataset, task, s["n"],
                                f"{s['recall@1']:.4f}", f"{s['recall@5']:.4f}", f"{s['mrr@10']:.4f}",
                                f"{s['ci_low']:.4f}", f"{s['ci_high']:.4f}"])


def style_axes(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, length=0)


def bars(path: Path, bel: list[dict]) -> None:
    rows = sorted(bel, key=lambda r: r["monolingual"]["recall@5"])  # lowest at the bottom
    n = len(rows)
    top_in, bottom_in, row_in, width_in = 1.75, 1.15, 0.36, 11.0
    height_in = top_in + bottom_in + row_in * n
    fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=100)
    fig.subplots_adjust(left=0.27, right=0.965, top=1 - top_in / height_in, bottom=bottom_in / height_in)
    ys = range(n)
    for y, r in zip(ys, rows):
        m = r["monolingual"]
        v = 100 * m["recall@5"]
        ax.barh(y, v, height=0.6, color=FAMILY_COLOUR[r["family"]], edgecolor="none", zorder=2)
        lo, hi = 100 * m["ci_low"], 100 * m["ci_high"]
        ax.plot([lo, hi], [y, y], color=INK, lw=1.2, zorder=4, solid_capstyle="butt")
        ax.plot([lo, lo], [y - 0.17, y + 0.17], color=INK, lw=1.2, zorder=4)
        ax.plot([hi, hi], [y - 0.17, y + 0.17], color=INK, lw=1.2, zorder=4)
        ax.text(hi + 0.8, y, f"{v:.1f}%", va="center", ha="left", fontsize=8.5, color=INK, zorder=5)
        c = r.get("cross_to_english")
        if c:
            ax.plot(100 * c["recall@5"], y, marker="D", ms=6.5, mfc="white", mec=INK, mew=1.3, zorder=6, ls="none")
    ax.set_yticks(list(ys))
    labels = [f"{r['name']}  ·  {r['family'].replace('Indo-European: ', 'IE ').replace('Afro-Asiatic: ', '')}"
              for r in rows]
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlim(0, 106)
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_xticks(range(0, 101, 10))
    ax.set_xticklabels([f"{t}%" for t in range(0, 101, 10)], fontsize=8.5)
    ax.grid(axis="x", color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    style_axes(ax)
    for t in ax.get_yticklabels():
        t.set_color(INK)
    ax.set_xlabel("Recall@5: share of questions whose own passage is among the top 5 results", fontsize=9, color=INK2)
    def y_from_top(inches: float) -> float:
        return 1 - inches / height_in
    fig.text(0.02, y_from_top(0.22), TITLE, fontsize=15, fontweight="bold", color=INK, va="top")
    fig.text(0.02, y_from_top(0.62),
             "How often Locus's default local model puts the right passage in the top 5. Belebele: 900 questions per "
             "language, searched over that language's 488 passages.",
             fontsize=9, color=INK2, va="top")
    handles = [Patch(color="#9a9a9a", label="Bar: question and passages in the same language "
                     "(colour = language family; whisker = Wilson 95% interval)"),
               Line2D([], [], marker="D", ms=6.5, mfc="white", mec=INK, mew=1.3, ls="none",
                      label="Diamond: question in this language, passages in English (same 488 passages)")]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.015, y_from_top(0.92)), fontsize=8.5,
               frameon=False, ncol=1, handlelength=1.4, labelcolor=INK)
    fig.text(0.02, 0.30 / height_in, MODEL_LINE + ".", fontsize=7.5, color=INK2, va="bottom")
    fig.text(0.02, 0.10 / height_in, CAVEAT, fontsize=7.5, color=INK2, va="bottom")
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def wordcloud(path: Path, bel: list[dict]) -> None:
    from wordcloud import WordCloud

    freqs = {r["name"]: r["monolingual"]["recall@5"] for r in bel}
    colour_of = {r["name"]: FAMILY_COLOUR[r["family"]] for r in bel}
    # wordcloud sizes each word from the previous one with rounding (relative_scaling=1), which drifts when values
    # are close. Passing the target pixel heights themselves as the "frequencies" makes every step exact, so each
    # word's font size is round(max_size * recall / best recall). Checked after layout: no word may be shrunk to fit.
    top = max(freqs.values())
    for max_size in range(150, 30, -2):
        targets = {w: round(max_size * f / top) for w, f in freqs.items()}
        wc = WordCloud(width=1300, height=600, background_color="white", font_path=FONT_BOLD, prefer_horizontal=1.0,
                       relative_scaling=1.0, max_font_size=max_size, min_font_size=6, margin=10, random_state=5,
                       scale=2, color_func=lambda word, **_: colour_of[word])
        wc.generate_from_frequencies(targets)
        placed = {w: size for (w, _f), size, _pos, _o, _c in wc.layout_}
        if placed == targets:
            break
    else:
        raise SystemExit("word cloud: could not place every word at its proportional size")
    print(f"word cloud: max font {max_size}px; every word at round(max * recall / best)")
    img = wc.to_array()
    fig = plt.figure(figsize=(13.5, 9.0), dpi=100)
    ax = fig.add_axes([0.02, 0.215, 0.96, 0.64])
    ax.imshow(img, interpolation="bilinear")
    ax.axis("off")
    fig.text(0.03, 0.965, TITLE, fontsize=20, fontweight="bold", color=INK, va="top")
    lo = min(freqs.values())
    hi = max(freqs.values())
    fig.text(0.03, 0.915,
             f"Word height is proportional to Belebele recall@5 with Locus's default local model "
             f"({100 * lo:.1f}% to {100 * hi:.1f}%; 900 questions per language). Colour = language family.",
             fontsize=11, color=INK2, va="top")
    fam_present = [f for f in FAMILY_ORDER if any(r["family"] == f for r in bel)]
    handles = [Patch(color=FAMILY_COLOUR[f], label=f) for f in fam_present]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.025, 0.075), ncol=4, fontsize=10, frameon=False,
               handlelength=1.2, columnspacing=1.6, labelcolor=INK)
    fig.text(0.03, 0.045, MODEL_LINE + ".", fontsize=8.5, color=INK2)
    fig.text(0.03, 0.02, CAVEAT + " Exact numbers and intervals: bars.png and results.csv.", fontsize=8.5,
             color=INK2)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)


def pct(x: float) -> str:
    return f"{100 * x:.1f}"


def tables(path: Path, bel: list[dict], xq: list[dict]) -> None:
    out = ["### Belebele (900 questions, 488 passages per language; sorted by same-language recall@5)", "",
           "| Language | Code | Family | R@1 | R@5 [95% CI] | MRR@10 | Question -> English passages: R@5 [95% CI] |",
           "|---|---|---|---|---|---|---|"]
    for r in sorted(bel, key=lambda r: -r["monolingual"]["recall@5"]):
        m, c = r["monolingual"], r.get("cross_to_english")
        cross = f"{pct(c['recall@5'])} [{pct(c['ci_low'])}, {pct(c['ci_high'])}]" if c else "(same as left)"
        out.append(f"| {r['name']} | {r['code']} | {r['family']} | {pct(m['recall@1'])} | "
                   f"**{pct(m['recall@5'])}** [{pct(m['ci_low'])}, {pct(m['ci_high'])}] | {pct(m['mrr@10'])} | {cross} |")
    out += ["", "### XQuAD (1,190 questions, 240 paragraphs per language; sorted by same-language recall@5)", "",
            "| Language | Code | R@1 | R@5 [95% CI] | MRR@10 | Question -> English paragraphs: R@5 | Belebele R@5, same language |",
            "|---|---|---|---|---|---|---|"]
    bel_by_name = {r["name"]: r["monolingual"]["recall@5"] for r in bel}
    for r in sorted(xq, key=lambda r: -r["monolingual"]["recall@5"]):
        m, c = r["monolingual"], r.get("cross_to_english")
        cross = pct(c["recall@5"]) if c else "(same as left)"
        b = bel_by_name.get(r["name"])
        out.append(f"| {r['name']} | {r['code']} | {pct(m['recall@1'])} | **{pct(m['recall@5'])}** "
                   f"[{pct(m['ci_low'])}, {pct(m['ci_high'])}] | {pct(m['mrr@10'])} | {cross} | "
                   f"{pct(b) if b is not None else 'not in our Belebele set'} |")
    path.write_text("\n".join(out) + "\n")


def main() -> None:
    out, rep = Path(sys.argv[1]), Path(sys.argv[2])
    rep.mkdir(parents=True, exist_ok=True)
    bel = load(out, "belebele", BELEBELE)
    xq = load(out, "xquad", XQUAD)
    write_csv(rep / "results.csv", bel, xq)
    if bel:
        bars(rep / "bars.png", bel)
        wordcloud(rep / "wordcloud.png", bel)
    tables(out / "tables.md", bel, xq)
    print(f"belebele {len(bel)} languages, xquad {len(xq)} languages")


if __name__ == "__main__":
    main()
