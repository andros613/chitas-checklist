# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does

Generates a monthly Chitas (daily Torah study) checklist as a printable one-page A4 PDF, one row per day of a
Hebrew month: Chumash-Rashi (parsha + aliyah = day of week), Tehillim (monthly cycle by Hebrew date), Tanya
(Chabad daily schedule), a Rambam checkbox, and Kitzur Shulchan Aruch Yomi. A small Astro site in `web/`
lists the PDFs (deployed to GitHub Pages on push to `web/**`).

## Pipeline

One command per month (uv-managed project, Python ≥ 3.11):
```bash
uv run src/make_month.py 5787 tevet shevat adar_i            # data/<y>_<nn>_<slug>.{jsonl,html,pdf}
uv run src/make_month.py 5787 adar_ii nissan --publish        # also copy PDFs to web/public/pdfs/
make test                                                     # pytest
```
Month slugs: tishrei cheshvan kislev tevet shevat adar | adar_i adar_ii (leap years) nissan iyar sivan tammuz
av elul. File numbers count from Tishrei = 01 and are leap-aware (5787: adar_i = 06, nissan = 08).

1. `make_month.py`: computes the month's Gregorian dates locally (pyluach) and makes **one** Hebcal REST
   request (`/hebcal?...&dtn=on&dksa=on&dps=on&s=on&i=off`) for the padded range, cached in
   `data/hebcal/<start>_<end>.json` (`--refresh` to refetch).
2. `chitas_data.py` (pure, tested): builds rows. Cross-checks Hebcal's Hebrew dates against pyluach and the
   Tehillim against Hebcal `dailyPsalms`; raises on any missing or inconsistent data.
3. `jsonl2html.py`: renders the HTML; all print CSS lives here (`STYLES`, default `navy_siddur`). Row height = `TABLE_BODY_MM / rows`.
4. `html2pdf.py`: WeasyPrint → PDF; raises unless exactly 1 page. `--publish` also renders a JPEG preview
   (`make_previews.py`, poppler's pdftoppm) into `web/public/previews/` for the website. On macOS it sets
   `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` itself (Homebrew pango).

## Schedule rules (see tests/test_chitas_data.py)

- Chumash: Sun–Shabbat learns that Shabbat's parsha; a Yom Tov Shabbat with no parsha borrows the following
  Shabbat's. Tishrei (Vezot Habracha) is not implemented and raises.
- Tanya: Hebcal gives only each day's start (`Likkutei Amarim 19:7`); beginning/middle/end is derived from
  today's and tomorrow's starts. This matches chabad.org for all 236 days of 5786 we scraped (fixture).
  Kuntres Acharon is not mapped yet (raises): verify chabad.org wording before adding it.
- KSA Yomi (kitzuryomi.org calendar, via Hebcal): on fasts and holidays it jumps to the relevant laws (e.g.
  10 Tevet → 121:1–5), marked `*`. 30 Adar I has no reading (shown as "—"). Leap years: the 29-day
  Option B track (review of Hilchot Brachot v'Tefilah) runs from 23 Adar I per kitzuryomi.org, then 23–29
  Adar II are the regular Pesach laws; the track is hard-coded from kitzuryomi.org's leap-year PDF
  (`KSA_LEAP_TRACK_B`) because Hebcal's copy has errors. Shown in italic.
- Tehillim: day 29 of a 29-day month = 140-150 (automatic).
- Special column: Hebcal holidays / Rosh Chodesh / Shabbat Mevarchim plus `CHABAD_DATES` in chitas_data.py.

## Data

`data/` is gitignored (generated JSONL/HTML/PDF, Hebcal cache, old 5786 chabad.org scrapes). Hebcal content
is CC BY 4.0 (credited in the PDF footer). `tests/fixtures/` holds small Hebcal snapshots and the 5786
chabad.org Tanya strings used for validation.
