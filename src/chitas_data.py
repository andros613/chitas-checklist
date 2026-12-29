"""Build one Hebrew month of Chitas checklist rows from a Hebcal API snapshot.

Pure functions only (no network): `fetch_hebcal.py` downloads the snapshot, `make_month.py` wires it up.

Sources:
- Hebrew calendar math: pyluach (MIT), computed locally, used to cross-check Hebcal's Hebrew dates.
- Parsha, holidays, Tanya Yomi, Kitzur Shulchan Aruch Yomi, daily Tehillim: Hebcal REST API (CC BY 4.0).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pyluach import dates as hdates
from pyluach import hebrewcal

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Months
# ---------------------------------------------------------------------------

# slug -> (pyluach month number [Nissan=1 .. Adar=12, Adar II=13], display name)
_MONTHS: dict[str, tuple[int, str]] = {
    "tishrei": (7, "Tishrei"), "cheshvan": (8, "Cheshvan"), "kislev": (9, "Kislev"),
    "tevet": (10, "Tevet"), "shevat": (11, "Shevat"), "adar": (12, "Adar"),
    "adar_i": (12, "Adar I"), "adar_ii": (13, "Adar II"), "nissan": (1, "Nissan"),
    "iyar": (2, "Iyar"), "sivan": (3, "Sivan"), "tammuz": (4, "Tammuz"), "av": (5, "Av"),
    "elul": (6, "Elul"),
}
# Hebcal's spelling of month names (in `hdate`) -> our slug (Adar resolved per leap year).
_HEBCAL_MONTH_TO_SLUG = {
    "Tishrei": "tishrei", "Cheshvan": "cheshvan", "Kislev": "kislev", "Tevet": "tevet",
    "Sh'vat": "shevat", "Adar": "adar", "Adar I": "adar_i", "Adar II": "adar_ii", "Nisan": "nissan",
    "Iyyar": "iyar", "Sivan": "sivan", "Tamuz": "tammuz", "Av": "av", "Elul": "elul",
}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Shabbat", "Sunday"]  # date.weekday()


@dataclass(frozen=True)
class MonthSpec:
    year: int
    slug: str
    display: str
    pyluach_month: int
    file_num: int  # month position counted from Tishrei = 1 (leap-aware), used in file names
    leap: bool
    dates: tuple[date, ...]

    @property
    def stem(self) -> str:
        return f"{self.year}_{self.file_num:02d}_{self.slug}"

    @property
    def title(self) -> str:
        return f"{self.display} {self.year}"


def resolve_month(year: int, slug: str) -> MonthSpec:
    """Resolve a Hebrew year + month slug (e.g. 5787, 'adar_i') to its Gregorian dates."""
    slug = slug.lower()
    if slug not in _MONTHS:
        raise ValueError(f"Unknown Hebrew month {slug!r}; expected one of {sorted(_MONTHS)}")
    leap = hebrewcal.Year(year).leap
    if leap and slug == "adar":
        raise ValueError(f"{year} is a leap year: use adar_i or adar_ii, not adar")
    if not leap and slug in ("adar_i", "adar_ii"):
        raise ValueError(f"{year} is not a leap year: use adar, not {slug}")
    num, display = _MONTHS[slug]
    order = ["tishrei", "cheshvan", "kislev", "tevet", "shevat"]
    order += ["adar_i", "adar_ii"] if leap else ["adar"]
    order += ["nissan", "iyar", "sivan", "tammuz", "av", "elul"]
    days = tuple(d.to_pydate() for d in hebrewcal.Month(year, num).iterdates())
    return MonthSpec(year, slug, display, num, order.index(slug) + 1, leap, days)


def _slug_for_hebcal_month(name: str, leap: bool) -> str:
    if name not in _HEBCAL_MONTH_TO_SLUG:
        raise ValueError(f"Unknown Hebcal month name {name!r}")
    slug = _HEBCAL_MONTH_TO_SLUG[name]
    return "adar_i" if (slug == "adar" and leap) else slug


# ---------------------------------------------------------------------------
# Tehillim (monthly cycle by Hebrew day)
# ---------------------------------------------------------------------------

TEHILLIM = {
    1: "1-9", 2: "10-17", 3: "18-22", 4: "23-28", 5: "29-34", 6: "35-38", 7: "39-43", 8: "44-48",
    9: "49-54", 10: "55-59", 11: "60-65", 12: "66-68", 13: "69-71", 14: "72-76", 15: "77-78",
    16: "79-82", 17: "83-87", 18: "88-89", 19: "90-96", 20: "97-103", 21: "104-105", 22: "106-107",
    23: "108-112", 24: "113-118", 25: "119:1-96", 26: "119:97-176", 27: "120-134", 28: "135-139",
    29: "140-144", 30: "145-150",
}


def tehillim_for_day(day: int, month_length: int) -> str:
    """Tehillim for a Hebrew day; in a 29-day month day 29 covers 140-150."""
    if month_length not in (29, 30):
        raise ValueError(f"Invalid Hebrew month length {month_length}")
    if day > month_length or day < 1:
        raise ValueError(f"Invalid Hebrew day {day} for a month of {month_length} days (day 30?)")
    if month_length == 29 and day == 29:
        return "140-150"
    return TEHILLIM[day]


def _normalize_hebcal_psalms(title: str) -> str:
    """'Psalms 119:97-119:176' -> '119:97-176'; 'Psalms 1-9' -> '1-9'."""
    t = title.removeprefix("Psalms ").strip()
    return re.sub(r"^(\d+):(\d+)-\1:(\d+)$", r"\1:\2-\3", t)


# ---------------------------------------------------------------------------
# Tanya
# ---------------------------------------------------------------------------

Unit = Literal["Chapter", "Epistle", "Introduction"]

# Hebcal book name -> (Chabad.org book name, unit)
_TANYA_BOOKS: dict[str, tuple[str, Unit]] = {
    "Likkutei Amarim": ("Likutei Amarim", "Chapter"),
    "Shaar HaYichud VehaEmunah": ("Shaar Hayichud Vehaemunah", "Chapter"),
    "Iggeret HaTeshuvah": ("Igeret HaTeshuva", "Chapter"),
    "Iggeret HaKodesh": ("Iggeret HaKodesh", "Epistle"),
    # Kuntres Acharon is deliberately absent: Chabad.org's wording for it is unverified.
}
TANYA_SHORT_BOOK = {
    "Likutei Amarim": "Likutei Amarim",
    "Shaar Hayichud Vehaemunah": "Shaar Hayichud",
    "Igeret HaTeshuva": "Igeret HaTeshuva",
    "Iggeret HaKodesh": "Iggeret HaKodesh",
}


@dataclass(frozen=True)
class TanyaRef:
    book: str  # Chabad.org spelling
    unit: Unit
    chapter: int | None  # None for the Introduction (Chinukh Katan)
    para: int

    @property
    def section(self) -> tuple[str, str, int | None]:
        return (self.book, self.unit, self.chapter)


def parse_tanya_ref(title_orig: str) -> TanyaRef:
    """Parse Hebcal's Tanya start reference, e.g. 'Likkutei Amarim 19:7'."""
    m = re.fullmatch(r"Shaar HaYichud VehaEmunah, Chinukh Katan (\d+)", title_orig)
    if m:
        return TanyaRef("Shaar Hayichud Vehaemunah", "Introduction", None, int(m.group(1)))
    m = re.fullmatch(r"(.+?) (\d+):(\d+)", title_orig)
    if not m:
        raise ValueError(f"Cannot parse Hebcal Tanya reference {title_orig!r}")
    book, ch, para = m.group(1), int(m.group(2)), int(m.group(3))
    if book not in _TANYA_BOOKS:
        raise ValueError(f"Unknown Tanya book {book!r} in {title_orig!r}; add it to _TANYA_BOOKS")
    name, unit = _TANYA_BOOKS[book]
    return TanyaRef(name, unit, ch, para)


def tanya_position(ref: TanyaRef, next_ref: TanyaRef) -> str:
    """Classify a day's portion as whole / beginning / middle / end of its chapter.

    Uses only where today's and tomorrow's portions start (that is all Hebcal gives).
    """
    if next_ref.section == ref.section:
        if next_ref.para <= ref.para:
            raise ValueError(f"Tanya schedule goes backwards: {ref} -> {next_ref}")
        return "beginning" if ref.para == 1 else "middle"
    same_book_unit = (next_ref.book, next_ref.unit) == (ref.book, ref.unit)
    skips = same_book_unit and ref.chapter is not None and next_ref.chapter is not None and (
        next_ref.chapter != ref.chapter + 1
    )
    if next_ref.para != 1 or skips:
        raise ValueError(f"Tanya portion spans more than one section, unsupported: {ref} -> {next_ref}")
    return "whole" if ref.para == 1 else "end"


def tanya_chabad_text(ref: TanyaRef, position: str) -> str:
    """Render like chabad.org's daily subtitle, e.g. 'Likutei Amarim, middle of Chapter 19'."""
    section = "Introduction" if ref.unit == "Introduction" else f"{ref.unit} {ref.chapter}"
    if position == "whole":
        return f"{ref.book}, {section}"
    return f"{ref.book}, {position} of {section}"


# ---------------------------------------------------------------------------
# Kitzur Shulchan Aruch Yomi, special days
# ---------------------------------------------------------------------------

_KSA_RE = re.compile(r"(\d+):(\d+)-(?:(\d+):)?(\d+|E)")


def format_ksa(title: str) -> str:
    """Hebcal KSA title -> display: '51:8-E' -> '51:8–end', '43:4-44:4' -> '43:4–44:4'."""
    if title == "Klalim":
        return title
    if not _KSA_RE.fullmatch(title):
        raise ValueError(f"Unexpected Kitzur Shulchan Aruch reference {title!r}")
    m = _KSA_RE.fullmatch(title)
    if m.group(3) is None and m.group(4) != "E" and int(m.group(4)) < int(m.group(2)):
        raise ValueError(f"Kitzur reference {title!r} runs backwards; add a KSA_CORRECTIONS entry")
    start, end = title.split("-")
    end = re.sub(r"(^|:)E$", r"\1end", end)
    return f"{start}–{end}"


# Leap years: kitzuryomi.org has no Adar II calendar. Its Leap-Year-Schedule.pdf gives two 29-day tracks
# and says to start on 23 Adar I, "before Hilchos Pesach begins". We use Option B (review of Hilchot
# Brachot v'Tefilah, i.e. Kitzur simanim), transcribed from that PDF. Hebcal's copy of Option B has errors
# (days 2, 3, 8, 9, 27) and places the track in Adar II instead, so we do not use Hebcal for these days.
KSA_LEAP_TRACK_B = [
    "6:1-4", "6:5-10", "6:11-7:E", "14:1-8", "15:1-6", "15:7-E", "16:1-E", "17:1-7", "17:8-18:2", "18:3-9",
    "18:10-14", "18:15-E", "19:1-7", "19:8-E", "43:1-E", "44:1-11", "44:12-E", "50:1-10", "50:11-51:1",
    "51:2-7", "51:8-E", "52:1-7", "52:8-15", "52:16-53:2", "53:3-54:3", "54:4-55:1", "55:2-56:4",
    "56:5-57:1", "57:2-E",
]
# Regular-calendar 23-29 Adar (laws of Pesach), learned on 23-29 Adar II in a leap year. Matches both
# kitzuryomi.org's yearly calendar and Hebcal's regular Adar.
KSA_ADAR_23_29 = ["107:1-108:3", "108:4-109:6", "109:7-110:5", "110:6-12", "110:13-111:6", "111:7-13",
                  "111:14-112:4"]


def leap_ksa(slug: str, day: int) -> tuple[str | None, str] | None:
    """Leap-year Adar override: (reading or None, kind) with kind 'leap_review' or 'regular'; else None."""
    if slug == "adar_i" and day >= 23:
        return (None, "none") if day == 30 else (KSA_LEAP_TRACK_B[day - 23], "leap_review")
    if slug == "adar_ii":
        if day <= 22:
            return KSA_LEAP_TRACK_B[day + 6], "leap_review"
        return KSA_ADAR_23_29[day - 23], "regular"
    return None


def omer_count_tonight(d: date) -> int | None:
    """Sefirat HaOmer count said on the evening that ends date `d` (1 on the evening of 15 Nissan ... 49)."""
    local = hdates.HebrewDate.from_pydate(d)
    start = hdates.HebrewDate(local.year, 1, 15).to_pydate()  # Nissan = 1 in pyluach
    n = (d - start).days + 1
    return n if 1 <= n <= 49 else None


def chanukah_label(title: str) -> str:
    """Hebcal labels Chanukah by the candles lit on that date's evening; we label the daytime day."""
    if m := re.fullmatch(r"Chanukah: (\d) Candles?", title):
        n = int(m.group(1))
        return "Erev Chanukah" if n == 1 else f"Chanukah day {n - 1}"
    if m := re.fullmatch(r"Chanukah: (\d)(?:st|nd|rd|th) Day", title):
        return f"Chanukah day {m.group(1)}"
    raise ValueError(f"Unrecognized Chanukah title {title!r}")


# Chabad dates not in Hebcal, keyed by (pyluach month number, day). Adar-only dates omitted on purpose.
CHABAD_DATES: dict[tuple[int, int], str] = {
    (7, 6): "Rebbetzin Chana yahrzeit",
    (7, 13): "Rebbe Maharash yahrzeit",
    (8, 20): "Chof Cheshvan",
    (9, 10): "Yud Kislev",
    (9, 19): "Yud-Tes Kislev",
    (10, 5): "Hei Tevet",
    (10, 24): "Alter Rebbe yahrzeit",
    (11, 10): "Yud Shevat",
    (11, 22): "Kaf-Beis Shevat",
    (1, 2): "Rebbe Rashab yahrzeit",
    (1, 11): "Yud-Alef Nissan",
    (1, 13): "Tzemach Tzedek yahrzeit",
    (2, 2): "Rebbe Maharash birthday",
    (4, 3): "Gimmel Tammuz",
    (4, 12): "Yud-Beis Tammuz",
    (4, 13): "Yud-Gimmel Tammuz",
    (5, 20): "Chof Av",
    (6, 18): "Chai Elul",
}
# Hebcal spelling -> spelling used on Chabad calendars.
PARSHA_SPELLING = {
    "Shmini": "Shemini", "Achrei Mot": "Acharei Mot", "Nasso": "Naso", "Beha'alotcha": "Behaalotecha",
    "Sh'lach": "Shelach", "Vaetchanan": "Va'etchanan", "Ki Teitzei": "Ki Teitzei", "Ha'azinu": "Haazinu",
}
HOLIDAY_SPELLING = {"Ta'anit Esther": "Fast of Esther", "Ta'anit Bechorot": "Fast of the Firstborn"}
_HEBCAL_TO_DISPLAY_MONTH = {"Sh'vat": "Shevat", "Iyyar": "Iyar", "Tamuz": "Tammuz", "Nisan": "Nissan"}
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}


def festival_label(title: str) -> str:
    """'Pesach III (CH''M)' -> 'Chol HaMoed Pesach'; 'Pesach VII' -> 'Pesach day 7'; others unchanged."""
    m = re.fullmatch(r"(Pesach|Sukkot|Shavuot) ([IVX]+)( \(CH''M\))?", title)
    if not m:
        return title
    if m.group(3):
        return f"Chol HaMoed {m.group(1)}"
    return f"{m.group(1)} day {_ROMAN[m.group(2)]}"


# Known typos in the KSA Yomi calendar itself (kitzuryomi.org yearly PDF and Hebcal agree on the typo).
# Keyed by (month slug, Hebrew day).
KSA_CORRECTIONS = {("iyar", 2): "80:27-35"}  # source: "80 267-35"; 1 Iyar ends at 80:26
_SKIP_HOLIDAYS = {"Chag HaBanot", "Rosh Hashana LaBehemot", "Leil Selichot"}


# ---------------------------------------------------------------------------
# Parsha
# ---------------------------------------------------------------------------

def _shabbat_of_week(d: date) -> date:
    return d + timedelta(days=(5 - d.weekday()) % 7)


def aliyah_for(d: date) -> int:
    """Chitas aliyah = weekday number, Sunday = 1 ... Shabbat = 7."""
    return (d.weekday() + 1) % 7 + 1


def assign_parshiyot(days: list[date], shabbat_parsha: dict[date, str | None]) -> dict[date, tuple[str, int]]:
    """Map each day to (parsha learned in Chitas, aliyah).

    `shabbat_parsha[sat]` is the parsha read that Shabbat, or None when Shabbat is a Yom Tov. Then Chitas
    learns the following Shabbat's parsha (it is learned twice).
    """
    out = {}
    for d in days:
        sat = _shabbat_of_week(d)
        if sat not in shabbat_parsha:
            raise ValueError(f"No Shabbat data for {sat} (week of {d}); fetch a wider Hebcal range")
        parsha = shabbat_parsha[sat]
        if parsha is None:
            nxt = sat + timedelta(days=7)
            parsha = shabbat_parsha.get(nxt)
            if parsha is None:
                raise ValueError(f"Shabbat {sat} has no parsha and neither does the following one ({nxt})")
        out[d] = (parsha, aliyah_for(d))
    return out


# ---------------------------------------------------------------------------
# Hebcal snapshot -> rows
# ---------------------------------------------------------------------------

class HebcalItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    date: date
    category: str
    subcat: str | None = None
    title_orig: str | None = None
    hdate: str | None = None


def _clean(s: str) -> str:
    return s.replace("\u2019", "'")


def build_month_rows(spec: MonthSpec, raw_items: list[dict]) -> list[dict]:
    """Build the checklist rows for one Hebrew month. Raises on any missing or inconsistent data."""
    items = [HebcalItem.model_validate(i) for i in raw_items]
    by_cat: dict[tuple[str, date], list[HebcalItem]] = {}
    for it in items:
        by_cat.setdefault((it.category, it.date), []).append(it)

    def one(cat: str, d: date) -> HebcalItem:
        found = by_cat.get((cat, d), [])
        if len(found) != 1:
            raise ValueError(f"Expected exactly 1 Hebcal {cat} item on {d}, found {len(found)}")
        return found[0]

    if spec.slug == "tishrei":
        raise ValueError("Tishrei is unsupported: Chitas Vezot Habracha / Bereishit schedule not implemented")

    month_len = len(spec.dates)

    # Hebrew dates: Hebcal must agree with pyluach.
    for d in spec.dates:
        hd = one("hebdate", d).hdate or ""
        m = re.fullmatch(r"(\d+) (.+) (\d{4})", hd)
        if not m:
            raise ValueError(f"Cannot parse Hebcal hdate {hd!r} on {d}")
        local = hdates.HebrewDate.from_pydate(d)
        hebcal_slug = _slug_for_hebcal_month(m.group(2), spec.leap)
        if (int(m.group(1)), hebcal_slug, int(m.group(3))) != (local.day, spec.slug, local.year):
            raise ValueError(f"Hebcal ({hd}) and pyluach ({local}) disagree on the Hebrew date of {d}")

    # Parsha per Shabbat (None = Shabbat without a weekly reading).
    shabbat_parsha: dict[date, str | None] = {}
    sats = {_shabbat_of_week(d) for d in spec.dates}
    for sat in sats | {s + timedelta(days=7) for s in sats}:
        if (("hebdate", sat)) not in by_cat:
            continue  # outside the snapshot; assign_parshiyot raises if it is actually needed
        p = by_cat.get(("parashat", sat), [])
        name = _clean(p[0].title).removeprefix("Parashat ") if p else None
        shabbat_parsha[sat] = "-".join(PARSHA_SPELLING.get(x, x) for x in name.split("-")) if name else None
    parshiyot = assign_parshiyot(list(spec.dates), shabbat_parsha)

    # Tanya refs for every day plus the day after the month (position needs tomorrow's start).
    tanya_refs = {}
    for d in [*spec.dates, spec.dates[-1] + timedelta(days=1)]:
        found = by_cat.get(("tanyaYomi", d), [])
        if len(found) != 1:
            raise ValueError(f"Missing Hebcal tanyaYomi item for {d}")
        tanya_refs[d] = parse_tanya_ref(found[0].title_orig or found[0].title)

    rows = []
    skipped_ksa = 0
    for d in spec.dates:
        local = hdates.HebrewDate.from_pydate(d)
        day = local.day

        teh = tehillim_for_day(day, month_len)
        hebcal_teh = _normalize_hebcal_psalms(one("dailyPsalms", d).title)
        if hebcal_teh != teh:
            raise ValueError(f"Tehillim mismatch on {d} (day {day}): ours {teh!r}, Hebcal {hebcal_teh!r}")

        ref = tanya_refs[d]
        pos = tanya_position(ref, tanya_refs[d + timedelta(days=1)])

        ksa_items = by_cat.get(("kitzurShulchanAruch", d), [])
        ksa_kind = "regular"
        if (override := leap_ksa(spec.slug, day)) is not None:
            raw, ksa_kind = override
            ksa = format_ksa(raw) if raw else None
            if raw is None:
                skipped_ksa += 1
                logger.info(f"No Kitzur Shulchan Aruch reading on 30 Adar I ({d}), as expected")
        elif (fix := KSA_CORRECTIONS.get((spec.slug, day))) is not None:
            logger.info(f"Correcting KSA {spec.display} {day}: {ksa_items[0].title if ksa_items else None!r} -> {fix!r}")
            ksa = format_ksa(fix)
        elif ksa_items:
            ksa = format_ksa(ksa_items[0].title)
        else:
            raise ValueError(f"Missing Hebcal kitzurShulchanAruch item for {d}")

        events: list[str] = []
        for it in by_cat.get(("roshchodesh", d), []):
            rc = _clean(it.title)
            for heb, disp in _HEBCAL_TO_DISPLAY_MONTH.items():
                rc = rc.replace(heb, disp)
            events.append("Rosh Chodesh" if day == 1 else rc)
        for it in by_cat.get(("holiday", d), []):
            title = _clean(it.title_orig or it.title)
            if title in _SKIP_HOLIDAYS:
                continue
            title = HOLIDAY_SPELLING.get(title, title)
            if title.startswith("Chanukah"):
                title = chanukah_label(title)
            elif it.subcat == "fast" and "Fast" not in title:
                title = f"{title} (fast)"
            events.append(festival_label(title))
        if by_cat.get(("mevarchim", d)):
            events.append("Shabbat Mevarchim")
        if omer := omer_count_tonight(d):
            events.append(f"Omer tonight: {omer}")
        if chabad := CHABAD_DATES.get((spec.pyluach_month, day)):
            events.append(chabad)

        parsha, aliyah = parshiyot[d]
        rows.append({
            "en_date": d.isoformat(),
            "he_day": day,
            "he_day_hebrew": local.hebrew_day(),
            "he_month": spec.display,
            "he_year": spec.year,
            "he_date": f"{day} {spec.display}",
            "day_of_week": DAY_NAMES[d.weekday()],
            "parsha": parsha,
            "aliyah": aliyah,
            "special_events": events,
            "tehillim": teh,
            "tanya": {
                "book": ref.book, "unit": ref.unit, "chapter": ref.chapter, "para": ref.para,
                "position": pos, "text": tanya_chabad_text(ref, pos),
            },
            "ksa": ksa,
            "ksa_kind": ksa_kind,
        })
    logger.info(f"Built {len(rows)} rows for {spec.title}; {skipped_ksa} day(s) without a KSA reading")
    return rows
