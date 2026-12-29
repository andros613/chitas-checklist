#!/usr/bin/env python3
"""Build a month's Chitas checklist end to end: Hebcal snapshot -> JSONL -> HTML -> PDF.

One HTTPS request per month (cached under data/hebcal/), everything else is computed locally.

Usage:
    uv run src/make_month.py 5787 tevet shevat adar_i [--publish] [--refresh]
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import time
from datetime import date, timedelta
from pathlib import Path

import requests

from chitas_data import MonthSpec, build_month_rows, resolve_month
from html2pdf import convert_html2pdf
from jsonl2html import DEFAULT_STYLE, generate_html
from make_previews import render_preview

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB_PDFS = ROOT / "web" / "public" / "pdfs"
HEBCAL_URL = "https://www.hebcal.com/hebcal"
HEBCAL_PARAMS = {
    "v": "1", "cfg": "json",
    "d": "on",  # Hebrew date of every day
    "s": "on", "leyning": "off",  # weekly parsha (no aliyah detail)
    "maj": "on", "min": "on", "nx": "on", "mf": "on", "ss": "on", "mod": "off",  # holidays
    "i": "off",  # Diaspora schedule
    "dtn": "on",  # Tanya Yomi (Chabad schedule)
    "dksa": "on",  # Kitzur Shulchan Aruch Yomi
    "dps": "on",  # daily Tehillim (monthly cycle), used as a cross-check
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build monthly Chitas checklist PDFs from Hebcal data")
    p.add_argument("year", type=int, help="Hebrew year, e.g. 5787")
    p.add_argument("months", nargs="+", help="Month slugs, e.g. tevet shevat adar_i")
    p.add_argument("--refresh", action="store_true", help="Re-download the Hebcal snapshot")
    p.add_argument("--style", default=DEFAULT_STYLE, help=f"Visual style from jsonl2html.STYLES (default: {DEFAULT_STYLE})")
    p.add_argument("--publish", action="store_true", help=f"Copy the PDF to {WEB_PDFS.relative_to(ROOT)}")
    return p.parse_args()


def snapshot_range(spec: MonthSpec) -> tuple[date, date]:
    """Sunday on/before the 1st through the Shabbat a week after the month's last week.

    The extra week lets a Yom Tov Shabbat borrow the following Shabbat's parsha.
    """
    first, last = spec.dates[0], spec.dates[-1]
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    end = last + timedelta(days=(5 - last.weekday()) % 7 + 7)
    return start, end


def fetch_hebcal(start: date, end: date, refresh: bool) -> list[dict]:
    cache = DATA / "hebcal" / f"{start.isoformat()}_{end.isoformat()}.json"
    if cache.exists() and not refresh:
        logger.info(f"Using cached Hebcal snapshot {cache.relative_to(ROOT)}")
    else:
        params = {**HEBCAL_PARAMS, "start": start.isoformat(), "end": end.isoformat()}
        logger.info(f"Fetching Hebcal {start} .. {end}")
        resp = requests.get(HEBCAL_URL, params=params, timeout=30,
                            headers={"User-Agent": "chitas-checklist/0.2"})
        resp.raise_for_status()
        payload = resp.json()
        if "items" not in payload:
            raise ValueError(f"Hebcal response has no 'items': {str(payload)[:300]}")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    return json.loads(cache.read_text(encoding="utf-8"))["items"]


def make_month(year: int, slug: str, refresh: bool, publish: bool, style: str = DEFAULT_STYLE) -> Path:
    spec = resolve_month(year, slug)
    start, end = snapshot_range(spec)
    rows = build_month_rows(spec, fetch_hebcal(start, end, refresh))

    jsonl = DATA / f"{spec.stem}.jsonl"
    jsonl.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    html = DATA / f"{spec.stem}.html"
    html.write_text(generate_html(rows, spec.title, style), encoding="utf-8")
    pdf = DATA / f"{spec.stem}.pdf"
    convert_html2pdf(html, pdf)
    logger.info(f"{spec.title}: {jsonl.name}, {html.name}, {pdf.name}")

    if publish:
        WEB_PDFS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, WEB_PDFS / pdf.name)
        render_preview(WEB_PDFS / pdf.name, force=True)
        logger.info(f"Published {pdf.name} to {WEB_PDFS.relative_to(ROOT)}")
    return pdf


def main() -> None:
    t0 = time.time()
    args = parse_args()
    for slug in args.months:
        make_month(args.year, slug, args.refresh, args.publish, args.style)
    elapsed = time.time() - t0
    logger.info(f"Completed {len(args.months)} month(s) in {int(elapsed // 60)}m {elapsed % 60:.1f}s")


if __name__ == "__main__":
    main()
