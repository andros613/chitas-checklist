#!/usr/bin/env python3
"""Render a month of Chitas checklist rows (JSONL from make_month.py) as a print-ready A4 HTML page."""

from __future__ import annotations

import argparse
import json
import logging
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

# Usable table height on A4 (297mm) after page margins, header, column header and footer.
TABLE_BODY_MM = 236.0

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
thead th { font-size: 7.4pt; font-weight: 600; text-transform: uppercase; letter-spacing: .35px;
           color: #ffffff; background: #1f3a5f; padding: 1.4mm 1.2mm; text-align: left;
           line-height: 1.15; vertical-align: bottom; }
thead th.chk { text-align: center; padding: 1.4mm 0; }
thead th .sub { display: block; font-size: 6pt; font-weight: 400; text-transform: none;
                letter-spacing: 0; color: #c9d6e6; }
tbody td { border-bottom: .5pt solid #d5dce4; padding: 0 1.2mm; vertical-align: middle;
           line-height: 1.12; overflow: hidden; }
tbody tr { height: var(--row-h); }
tbody tr.shabbat td { background: #fbf3dc; }
tbody tr.shabbat td.day { font-weight: 600; color: #8a5a00; }
tbody tr.week-end td { border-bottom: 1.3pt solid #9aa8b8; }
tbody tr.special td.special { color: #1b5e9a; font-weight: 500; }
td.heday { font-weight: 600; font-size: 10pt; text-align: right; padding-right: .8mm; }
td.heheb { font-family: 'Arial Hebrew', serif; font-size: 8.5pt; color: #6b7a8c; text-align: left; padding-left: .4mm; }
td.en { color: #5b6b7d; white-space: nowrap; }
td.day { color: #5b6b7d; }
td.special { font-size: 7.4pt; }
td.chumash .parsha { font-weight: 600; }
td.chumash .aliyah { float: right; color: #46607f; font-weight: 600; }
td.tanya .book { display: block; font-size: 6.4pt; text-transform: uppercase; letter-spacing: .3px;
                 color: #8a5a00; line-height: 1.05; }
td.ksa { font-variant-numeric: tabular-nums; }
td.na { color: #9aa8b8; text-align: center; }
td.chk { text-align: center; padding: 0; }
td.chk span { display: inline-block; width: 3.3mm; height: 3.3mm; border: .9pt solid #6b7a8c;
              border-radius: .7mm; background: #fff; vertical-align: middle; }
col.c-heday { width: 4.5%; } col.c-heheb { width: 4.5%; } col.c-en { width: 6.5%; } col.c-day { width: 6.5%; }
col.c-special { width: 15%; } col.c-chumash { width: 12%; } col.c-teh { width: 9%; }
col.c-tanya { width: 13%; } col.c-ksa { width: 11%; } col.c-chk { width: 3.6%; }
footer { margin-top: 2.2mm; font-size: 6.3pt; color: #7b8794; text-align: center; line-height: 1.35; }
footer strong { color: #46607f; }
"""


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Render Chitas checklist JSONL as A4 HTML")
    p.add_argument("input_file", type=Path, help="JSONL from make_month.py")
    p.add_argument("-o", "--output", type=Path, default=None, help="Output HTML (default: stdout)")
    p.add_argument("--title", default=None, help="Month title, e.g. 'Tevet 5787' (default: from data)")
    return p.parse_args()


def _fmt_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}"


def _range_text(rows: list[dict]) -> str:
    a, b = date.fromisoformat(rows[0]["en_date"]), date.fromisoformat(rows[-1]["en_date"])
    left = f"{a.strftime('%B')} {a.day}" + (f", {a.year}" if a.year != b.year else "")
    return f"{left} – {b.strftime('%B')} {b.day}, {b.year}"


def _chk() -> str:
    return '<td class="chk"><span></span></td>'


def generate_html(rows: list[dict], title: str) -> str:
    """Build the full HTML document. `title` is the month, e.g. 'Tevet 5787'."""
    if not rows:
        raise ValueError("No rows to render")
    row_h = TABLE_BODY_MM / len(rows)
    out = [
        "<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="UTF-8">',
        f"<title>Chitas Checklist {escape(title)}</title>",
        f"<style>:root {{ --row-h: {row_h:.2f}mm; }}{CSS}</style>", "</head>", "<body>",
        "<header><div>",
        f'<h1>Chitas Checklist <span class="month">· {escape(title)}</span></h1>',
        f'<div class="range">{escape(_range_text(rows))}</div>',
        '</div><div class="bh">ב״ה</div></header>',
        "<table>",
        "<colgroup>",
        '<col class="c-heday"><col class="c-heheb"><col class="c-en"><col class="c-day">'
        '<col class="c-special"><col class="c-chumash"><col class="c-chk"><col class="c-teh">'
        '<col class="c-chk"><col class="c-tanya"><col class="c-chk"><col class="c-chk">'
        '<col class="c-ksa"><col class="c-chk">',
        "</colgroup>",
        "<thead><tr>",
        '<th colspan="2">Hebrew</th><th>Date</th><th>Day</th><th>Special</th>',
        '<th colspan="2">Chumash<span class="sub">with Rashi</span></th>',
        '<th colspan="2">Tehillim</th>',
        '<th colspan="2">Tanya</th>',
        '<th class="chk">Ram<br>bam</th>',
        '<th colspan="2">Kitzur SA<span class="sub">siman:se\'if</span></th>',
        "</tr></thead>", "<tbody>",
    ]

    prev_parsha = prev_book = None
    for r in rows:
        is_shabbat = r["day_of_week"] == "Shabbat"
        classes = [c for c, on in (("shabbat", is_shabbat), ("week-end", is_shabbat),
                                   ("special", bool(r["special_events"]))) if on]
        cls = f' class="{" ".join(classes)}"' if classes else ""

        if r["parsha"] != prev_parsha:
            chumash = (f'<td class="chumash"><span class="parsha">{escape(r["parsha"])}</span>'
                       f'<span class="aliyah">{r["aliyah"]}</span></td>')
        else:
            chumash = f'<td class="chumash cont"><span class="aliyah">{r["aliyah"]}</span></td>'
        prev_parsha = r["parsha"]

        t = r["tanya"]
        section = "Intro" if t["unit"] == "Introduction" else (
            f'{"Ep." if t["unit"] == "Epistle" else "Ch."} {t["chapter"]}')
        tanya_txt = f'{TANYA_POS[t["position"]]} {section}'.strip()
        book = (f'<span class="book">{escape(TANYA_BOOK_SHORT[t["book"]])}</span>'
                if t["book"] != prev_book else "")
        prev_book = t["book"]

        ksa = f'<td class="ksa">{escape(r["ksa"])}</td>' if r["ksa"] else '<td class="ksa na">—</td>'
        out += [
            f"<tr{cls}>",
            f'<td class="heday">{r["he_day"]}</td><td class="heheb" dir="rtl">{escape(r["he_day_hebrew"])}</td>',
            f'<td class="en">{_fmt_date(r["en_date"])}</td>',
            f'<td class="day">{DAY_ABBREV[r["day_of_week"]]}</td>',
            f'<td class="special">{escape(", ".join(r["special_events"]))}</td>',
            chumash, _chk(),
            f'<td class="teh">{escape(r["tehillim"])}</td>', _chk(),
            f'<td class="tanya">{book}{escape(tanya_txt)}</td>', _chk(),
            _chk(),
            ksa, _chk() if r["ksa"] else '<td class="chk"></td>',
            "</tr>",
        ]

    out += [
        "</tbody></table>",
        "<footer>",
        "<strong>CC BY-SA 4.0</strong> · Data: Hebcal.com (CC BY 4.0) and pyluach. "
        "Chitas and Rambam (1 chapter) per the Chabad daily schedule; Kitzur Shulchan Aruch Yomi per "
        "kitzuryomi.org. Created with the help of Claude Code. "
        "Amichai Andy Rosenbaum &lt;andros613@proton.me&gt;",
        "</footer>",
        "</body></html>",
    ]
    return "\n".join(out)


def main() -> None:
    t0 = time.time()
    args = parse_args()
    if not args.input_file.exists():
        raise ValueError(f"Input file not found: {args.input_file}")
    rows = [json.loads(line) for line in args.input_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    title = args.title or f'{rows[0]["he_month"]}'
    html = generate_html(rows, title)
    if args.output:
        args.output.write_text(html, encoding="utf-8")
        logger.info(f"Output written to {args.output}")
    else:
        print(html)
    elapsed = time.time() - t0
    logger.info(f"Completed in {int(elapsed // 60)}m {elapsed % 60:.2f}s")


if __name__ == "__main__":
    main()
