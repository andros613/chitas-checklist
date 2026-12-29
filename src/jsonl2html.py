#!/usr/bin/env python3
"""Render a month of Chitas checklist rows (JSONL from make_month.py) as a print-ready A4 HTML page."""

from __future__ import annotations

import argparse
import json
import logging
import re
import time
from datetime import date
from html import escape
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

DAY_ABBREV = {"Sunday": "Sun", "Monday": "Mon", "Tuesday": "Tue", "Wednesday": "Wed",
              "Thursday": "Thu", "Friday": "Fri", "Shabbat": "Shabbat"}
TANYA_BOOK_SHORT = {"Likutei Amarim": "Likutei Amarim", "Shaar Hayichud Vehaemunah": "Shaar Hayichud",
                    "Igeret HaTeshuva": "Igeret HaTeshuva", "Iggeret HaKodesh": "Iggeret HaKodesh"}
TANYA_POS = {"beginning": "beg.", "middle": "mid.", "end": "end", "whole": ""}

# Usable table-body height on A4 (297mm) after page margins, header, column header and footer.
TABLE_BODY_MM = 234.0
# Kitzur Shulchan Aruch simanim holding the laws of the holidays; readings from them get an asterisk.
KSA_HOLIDAY_SIMANIM = (98, 142)

CSS = """
@page { size: A4; margin: 9mm 9mm 8mm 9mm; }
* { box-sizing: border-box; }
body { font-family: 'Avenir Next', 'Avenir', 'Helvetica Neue', Arial, sans-serif; color: #1f2933;
       font-size: 8.6pt; margin: 0; }
header { display: flex; align-items: flex-end; justify-content: space-between;
         border-bottom: 2px solid #1f3a5f; padding-bottom: 2mm; margin-bottom: 2.5mm; }
header h1 { font-size: 17pt; font-weight: 600; margin: 0; color: #1f3a5f; letter-spacing: .2px; }
header h1 .month { font-weight: 400; color: #46607f; }
header .range { font-size: 8.5pt; color: #5b6b7d; margin-top: .6mm; }
header .bh { font-family: 'Arial Hebrew', 'Times New Roman', serif; font-size: 13pt; color: #1f3a5f;
             align-self: flex-start; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
thead th { font-size: 7.2pt; font-weight: 600; text-transform: uppercase; letter-spacing: .3px;
           color: #ffffff; background: #1f3a5f; padding: 1.4mm 1.2mm; text-align: left;
           line-height: 1.15; vertical-align: bottom; }
thead th.grp { text-align: right; padding-right: 1.6mm; }
thead th.rambam { text-align: center; padding: 1.4mm 0; border-left: .8pt solid #46607f; border-right: .8pt solid #46607f; }
thead th .sub { display: block; font-size: 6pt; font-weight: 400; text-transform: none;
                letter-spacing: 0; color: #c9d6e6; }
tbody td { border-bottom: .5pt solid #d5dce4; padding: 0 1.2mm; vertical-align: middle;
           line-height: 1.12; overflow: hidden; }
tbody tr { height: var(--row-h); }
tbody tr.special td { background: #e6edf6; }
tbody tr.shabbat td { background: #fbf3dc; }
tbody tr.shabbat td.day { font-weight: 600; color: #8a5a00; }
tbody tr.week-end td { border-bottom: 1.3pt solid #9aa8b8; }
tbody tr.special td.special { color: #1b5e9a; font-weight: 500; }
tbody tr.shabbat td.special { color: #8a5a00; }
td.heday { font-weight: 600; font-size: 10pt; text-align: right; padding-right: .8mm; }
td.heheb { font-family: 'Arial Hebrew', serif; font-size: 8.5pt; color: #6b7a8c; text-align: left;
           padding-left: .4mm; }
td.en, td.day { color: #5b6b7d; white-space: nowrap; }
td.special { font-size: 7.3pt; padding-left: 2mm; }
/* Study groups: [text][box], text pushed against its box, a rule closing each group. */
td.item { text-align: right; padding-right: 1.8mm; white-space: nowrap; }
td.tanya { padding-right: 2.5mm; }
td.rambam { border-left: .8pt solid #9aa8b8; background: rgba(31, 58, 95, .045); }
td.first { border-left: .6pt solid #c3ccd7; }
td.chk { text-align: center; padding: 0; border-right: .6pt solid #c3ccd7; }
td.chk span { display: inline-block; width: 3.8mm; height: 3.8mm; border: 1pt solid #52606f;
              border-radius: .6mm; background: #fff; vertical-align: middle; }
td.chumash .parsha { float: left; font-weight: 600; }
td.chumash .parsha.long { font-size: 7.2pt; letter-spacing: -.15pt; padding-right: 1mm; }
td.special .omer { color: #7b8794; font-weight: 400; white-space: nowrap; }
td.chumash .aliyah { color: #46607f; font-weight: 600; }
td.tanya .book { display: block; font-size: 6.2pt; text-transform: uppercase; letter-spacing: .3px;
                 color: #6b7f99; line-height: 1.05; }
td.ksa { font-variant-numeric: tabular-nums; font-size: 8.2pt; }
td.ksa .seasonal { color: #1b5e9a; }
td.ksa.leap { font-style: italic; }
td.ksa.long { font-size: 7.4pt; letter-spacing: -.1pt; }
td.na { color: #9aa8b8; }
col.c-heday { width: 4%; } col.c-heheb { width: 4.3%; } col.c-en { width: 6.8%; } col.c-day { width: 7%; }
col.c-special { width: 16%; } col.c-chumash { width: 11.4%; } col.c-teh { width: 9.4%; }
col.c-tanya { width: 10.7%; } col.c-ksa { width: 11.4%; } col.c-chk { width: 3.8%; }
footer { margin-top: 2mm; font-size: 6.4pt; color: #7b8794; display: flex; justify-content: space-between; }
footer .sep { margin: 0 1.6mm; color: #c3ccd7; }
thead th .he { display: none; }
"""

# Alternative looks, layered over CSS. Pick with --style; DEFAULT_STYLE is used otherwise.
STYLES: dict[str, str] = {
    "navy": "",
    # Default: navy colors with the siddur serif type and bilingual Hebrew/English headers.
    "navy_siddur": """
body { font-family: 'Iowan Old Style', 'Charter', Georgia, serif; font-size: 8.8pt; }
header h1 .month { font-style: italic; }
thead th { text-transform: none; font-size: 8.2pt; letter-spacing: 0; }
thead th .he { display: block; font-family: 'Arial Hebrew', serif; font-size: 8.6pt; font-weight: 400;
               color: #dbe5f1; line-height: 1.1; }
thead th.rambam .he { font-size: 5.8pt; }
thead th .sub { font-style: italic; }
td.ksa { font-size: 8.4pt; }
""",
    # Ink-saver: no fills at all, black hairlines; reads the same printed in black and white.
    "ink": """
body { color: #111; }
header { border-bottom: 1.5pt solid #111; }
header h1, header .bh { color: #111; } header h1 .month { color: #444; } header .range { color: #444; }
thead th { background: none; color: #111; border-top: 1.4pt solid #111; border-bottom: 1.4pt solid #111; }
thead th .sub { color: #555; }
thead th.rambam { border-left: .6pt solid #999; border-right: .6pt solid #999; }
tbody td { border-bottom: .4pt solid #c8c8c8; }
tbody tr.special td, tbody tr.shabbat td, td.rambam { background: none; }
tbody tr.shabbat td.day, tbody tr.shabbat td.special, tbody tr.special td.special { color: #111; }
tbody tr.special td.special { font-style: italic; }
tbody tr.week-end td { border-bottom: 1.3pt solid #111; }
td.first, td.chk, td.rambam { border-color: #b5b5b5; }
td.chk span { border-color: #222; border-radius: 0; }
td.heheb, td.en, td.day, td.chumash .aliyah, td.ksa .seasonal, td.tanya .book { color: #444; }
footer .sep { color: #999; }
""",
    # Siddur: serif type, burgundy, bilingual Hebrew/English headers, Hebrew-letter dates emphasized.
    "siddur": """
body { font-family: 'Iowan Old Style', 'Charter', Georgia, serif; color: #2b1d14; font-size: 8.8pt; }
header { border-bottom: 3pt double #7a2e2e; }
header h1 { color: #7a2e2e; font-weight: 600; } header h1 .month { color: #9a5b4a; font-style: italic; }
header .range { color: #8a6a55; } header .bh { color: #7a2e2e; }
thead th { background: #f3e9dc; color: #7a2e2e; text-transform: none; font-size: 8.2pt; letter-spacing: 0;
           border-bottom: 1pt solid #7a2e2e; }
thead th .he { display: block; font-family: 'Arial Hebrew', serif; font-size: 8.6pt; font-weight: 400;
               line-height: 1.1; }
thead th.rambam .he { font-size: 5.8pt; }
thead th .sub { color: #9a7b66; font-style: italic; }
thead th.rambam { border-color: #d9c6b0; }
tbody td { border-bottom: .4pt solid #e6d9c8; }
tbody tr.special td { background: #fbf6ef; }
tbody tr.shabbat td { background: #f5ead9; }
tbody tr.shabbat td.day, tbody tr.shabbat td.special, tbody tr.special td.special { color: #7a2e2e; }
tbody tr.week-end td { border-bottom: 1.2pt solid #b79a80; }
td.heday { font-size: 9pt; color: #8a6a55; font-weight: 400; }
td.heheb { font-size: 11pt; color: #7a2e2e; }
td.first, td.chk { border-color: #e3d5c4; }
td.rambam { background: rgba(122, 46, 46, .04); border-left-color: #cdb79f; }
td.chk span { border-color: #7a5a48; border-radius: 0; }
td.chumash .aliyah, td.ksa .seasonal { color: #7a2e2e; }
td.ksa { font-size: 8.4pt; }
footer { color: #9a7b66; } footer .sep { color: #d9c6b0; }
""",
    # Garden: modern teal, round checkboxes, alternating week bands instead of rules.
    "garden": """
body { color: #17302b; }
header { border-bottom: none; background: #0f766e; padding: 2.6mm 4mm; border-radius: 2mm; align-items: center; }
header h1 { color: #fff; } header h1 .month { color: #b7e4dc; } header .range { color: #d5f0eb; }
header .bh { color: #fff; align-self: center; }
thead th { background: none; color: #0f766e; border-bottom: 1.4pt solid #0f766e; }
thead th .sub { color: #5c8f88; }
thead th.rambam { border: none; }
tbody td { border-bottom: .4pt solid #dbe9e5; }
tbody tr.special td { background: transparent; }
tbody tr.wk-odd td { background: #f1f8f6; }
tbody tr.shabbat td { background: #d9eee9; }
tbody tr.week-end td { border-bottom: .4pt solid #dbe9e5; }
tbody tr.shabbat td.day, tbody tr.shabbat td.special, tbody tr.special td.special { color: #0f766e; }
td.first, td.chk { border-color: transparent; }
td.rambam { background: rgba(15, 118, 110, .07); border-left: none; }
td.chk span { border-radius: 50%; border: 1.1pt solid #0f766e; width: 4mm; height: 4mm; }
td.chumash .aliyah, td.ksa .seasonal, td.tanya .book { color: #0f766e; }
""",
}

DEFAULT_STYLE = "navy_siddur"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Render Chitas checklist JSONL as A4 HTML")
    p.add_argument("input_file", type=Path, help="JSONL from make_month.py")
    p.add_argument("-o", "--output", type=Path, default=None, help="Output HTML (default: stdout)")
    p.add_argument("--title", default=None, help="Month title, e.g. 'Tevet 5787' (default: from data)")
    p.add_argument("--style", default=DEFAULT_STYLE, choices=sorted(STYLES), help="Visual style")
    return p.parse_args()


def _fmt_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}"


def _range_text(rows: list[dict]) -> str:
    a, b = date.fromisoformat(rows[0]["en_date"]), date.fromisoformat(rows[-1]["en_date"])
    left = f"{a.strftime('%B')} {a.day}" + (f", {a.year}" if a.year != b.year else "")
    return f"{left} – {b.strftime('%B')} {b.day}, {b.year}"


def _is_omer(event: str) -> bool:
    return event.startswith("Omer tonight:")


def _special_html(events: list[str], is_shabbat: bool) -> str:
    """Escaped Special cell. On Shabbat rows the Day column already says Shabbat ('Shabbat Mevarchim' ->
    'Mevarchim'). The daily Omer count is shown muted, after the real special days."""
    if is_shabbat:
        events = [e.removeprefix("Shabbat ") for e in events]
    # Keep "Adar I" / "Adar II" together when the cell wraps.
    main = [escape(re.sub(r"Adar (I+)\b", "Adar\u00a0\\1", e)) for e in events if not _is_omer(e)]
    omer = [f'<span class="omer">{escape(e)}</span>' for e in events if _is_omer(e)]
    return " · ".join(main + omer)


def ksa_seasonal_flags(readings: list[str | None]) -> list[bool]:
    """Flag readings from the Kitzur's holiday chapters (simanim 98-142: Yom Tov, Pesach, Omer, fasts,
    Rosh Hashanah, Yom Kippur, Sukkot, Chanukah, Purim), which the KSA Yomi calendar learns out of sequence
    before each holiday."""
    flags = []
    for r in readings:
        m = re.match(r"(\d+):", r or "")
        flags.append(bool(m) and KSA_HOLIDAY_SIMANIM[0] <= int(m.group(1)) <= KSA_HOLIDAY_SIMANIM[1])
    return flags


def _chk(extra: str = "") -> str:
    return f'<td class="chk{" " + extra if extra else ""}"><span></span></td>'


def generate_html(rows: list[dict], title: str, style: str = DEFAULT_STYLE) -> str:
    """Build the full HTML document. `title` is the month, e.g. 'Tevet 5787'."""
    if not rows:
        raise ValueError("No rows to render")
    if style not in STYLES:
        raise ValueError(f"Unknown style {style!r}; expected one of {sorted(STYLES)}")
    row_h = TABLE_BODY_MM / len(rows)
    is_leap = [r.get("ksa_kind") == "leap_review" for r in rows]
    seasonal = ksa_seasonal_flags([None if lp else r["ksa"] for r, lp in zip(rows, is_leap, strict=True)])
    first_book = TANYA_BOOK_SHORT[rows[0]["tanya"]["book"]]
    out = [
        "<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="UTF-8">',
        f"<title>Chitas Checklist {escape(title)}</title>",
        f"<style>:root {{ --row-h: {row_h:.2f}mm; }}{CSS}{STYLES[style]}</style>", "</head>", "<body>",
        "<header><div>",
        f'<h1>Chitas Checklist <span class="month">· {escape(title)}</span></h1>',
        f'<div class="range">{escape(_range_text(rows))}</div>',
        '</div><div class="bh">ב״ה</div></header>',
        "<table>",
        "<colgroup>",
        (
            '<col class="c-heday"><col class="c-heheb"><col class="c-en"><col class="c-day">'
            '<col class="c-special"><col class="c-chumash"><col class="c-chk"><col class="c-teh">'
            '<col class="c-chk"><col class="c-tanya"><col class="c-chk"><col class="c-chk">'
            '<col class="c-ksa"><col class="c-chk">'
        ),
        "</colgroup>",
        "<thead><tr>",
        '<th colspan="2"><span class="he">תאריך</span>Hebrew</th><th>Date</th><th>Day</th><th>Special</th>',
        '<th colspan="2"><span class="he">חומש</span>Chumash<span class="sub">parsha · aliyah, with Rashi</span></th>',
        '<th colspan="2" class="grp"><span class="he">תהלים</span>Tehillim</th>',
        f'<th colspan="2" class="grp"><span class="he">תניא</span>Tanya<span class="sub">{escape(first_book)}</span></th>',
        '<th class="rambam"><span class="he">רמב״ם</span>Ram<br>bam</th>',
        '<th colspan="2" class="grp ksa-h"><span class="he">קיצור שולחן ערוך</span>Kitzur Shulchan Aruch'
        '<span class="sub">Yomi · siman:se\'if</span></th>',
        "</tr></thead>", "<tbody>",
    ]

    prev_parsha, prev_book = None, rows[0]["tanya"]["book"]  # first book is named in the header
    week = 0
    for r, ksa_seasonal, ksa_leap in zip(rows, seasonal, is_leap, strict=True):
        is_shabbat = r["day_of_week"] == "Shabbat"
        classes = [c for c, on in (("shabbat", is_shabbat), ("week-end", is_shabbat),
                                   ("special", any(not _is_omer(e) for e in r["special_events"])))
                   if on]
        classes.append("wk-odd" if week % 2 else "wk-even")
        week += is_shabbat
        cls = f' class="{" ".join(classes)}"' if classes else ""

        long_name = " long" if len(r["parsha"]) > 10 else ""
        parsha = (f'<span class="parsha{long_name}">{escape(r["parsha"])}</span>'
                  if r["parsha"] != prev_parsha else "")
        prev_parsha = r["parsha"]

        t = r["tanya"]
        section = "Intro" if t["unit"] == "Introduction" else (
            f'{"Ep." if t["unit"] == "Epistle" else "Ch."} {t["chapter"]}')
        tanya_txt = f'{TANYA_POS[t["position"]]} {section}'.strip()
        book = (f'<span class="book">{escape(TANYA_BOOK_SHORT[t["book"]])}</span>'
                if t["book"] != prev_book else "")
        prev_book = t["book"]

        if r["ksa"]:
            mark = '<span class="seasonal">*&#8202;</span>' if ksa_seasonal else ""
            leap = (" leap" if ksa_leap else "") + (" long" if len(r["ksa"]) + bool(ksa_seasonal) > 12 else "")
            ksa = f'<td class="item first ksa{leap}">{mark}{escape(r["ksa"])}</td>' + _chk()
        else:
            ksa = '<td class="item first ksa na">—</td><td class="chk"></td>'
        out += [
            f"<tr{cls}>",
            f'<td class="heday">{r["he_day"]}</td>'
            f'<td class="heheb" dir="rtl">{escape(r["he_day_hebrew"])}</td>',
            f'<td class="en">{_fmt_date(r["en_date"])}</td>',
            f'<td class="day">{DAY_ABBREV[r["day_of_week"]]}</td>',
            f'<td class="special">{_special_html(r["special_events"], is_shabbat)}</td>',
            f'<td class="item first chumash">{parsha}<span class="aliyah">{r["aliyah"]}</span></td>', _chk(),
            f'<td class="item first teh">{escape(r["tehillim"].replace("-", "–"))}</td>', _chk(),
            f'<td class="item first tanya">{book}{escape(tanya_txt)}</td>', _chk(),
            _chk("rambam"),
            ksa,
            "</tr>",
        ]

    notes = []
    if any(seasonal):
        notes.append("* Holiday reading in the Kitzur cycle")
    if any(is_leap):
        notes.append("<i>Italic</i>: leap-year Kitzur track, review of Hilchot Brachot v'Tefillah")
    note = " · ".join(notes)
    out += [
        "</tbody></table>",
        f'<footer><span>{note}</span><span>Sources: Chabad.org · Hebcal.com (CC BY 4.0) · kitzuryomi.org'
        '<span class="sep">|</span>CC BY-SA 4.0 · Amichai Rosenbaum</span></footer>',
        "</body></html>",
    ]
    return "\n".join(out)


def main() -> None:
    t0 = time.time()
    args = parse_args()
    if not args.input_file.exists():
        raise ValueError(f"Input file not found: {args.input_file}")
    rows = [json.loads(line) for line in args.input_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    title = args.title or f'{rows[0]["he_month"]} {rows[0]["he_year"]}'
    html = generate_html(rows, title, args.style)
    if args.output:
        args.output.write_text(html, encoding="utf-8")
        logger.info(f"Output written to {args.output}")
    else:
        print(html)
    elapsed = time.time() - t0
    logger.info(f"Completed in {int(elapsed // 60)}m {elapsed % 60:.2f}s")


if __name__ == "__main__":
    main()
