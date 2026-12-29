"""Tests for the Hebcal-based Chitas data builder (src/chitas_data.py)."""

import json
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import pytest

from chitas_data import (
    TanyaRef,
    assign_parshiyot,
    build_month_rows,
    chanukah_label,
    format_ksa,
    parse_tanya_ref,
    resolve_month,
    tanya_chabad_text,
    tanya_position,
    tehillim_for_day,
)

FIXTURES = Path(__file__).parent / "fixtures"


# ---------- month resolution ----------

def test_resolve_month_leap_year_numbers() -> None:
    tevet = resolve_month(5787, "tevet")
    assert (tevet.file_num, tevet.slug, tevet.display) == (4, "tevet", "Tevet")
    assert tevet.dates[0] == date(2026, 12, 11) and len(tevet.dates) == 29
    adar1 = resolve_month(5787, "adar_i")
    assert (adar1.file_num, adar1.display, len(adar1.dates)) == (6, "Adar I", 30)
    assert resolve_month(5787, "nissan").file_num == 8
    assert resolve_month(5786, "nissan").file_num == 7
    assert resolve_month(5786, "elul").file_num == 12


def test_resolve_month_errors() -> None:
    with pytest.raises(ValueError, match="leap year"):
        resolve_month(5787, "adar")
    with pytest.raises(ValueError, match="not a leap year"):
        resolve_month(5786, "adar_ii")
    with pytest.raises(ValueError, match="Unknown Hebrew month"):
        resolve_month(5787, "smarch")


# ---------- Tehillim ----------

@pytest.mark.parametrize(
    "day,length,expected",
    [(1, 30, "1-9"), (25, 30, "119:1-96"), (29, 30, "140-144"), (30, 30, "145-150"), (29, 29, "140-150")],
)
def test_tehillim(day: int, length: int, expected: str) -> None:
    assert tehillim_for_day(day, length) == expected


def test_tehillim_errors() -> None:
    with pytest.raises(ValueError, match="day 30"):
        tehillim_for_day(30, 29)
    with pytest.raises(ValueError, match="month length"):
        tehillim_for_day(1, 31)


# ---------- Tanya ----------

def test_parse_tanya_ref() -> None:
    assert parse_tanya_ref("Likkutei Amarim 19:7") == TanyaRef("Likutei Amarim", "Chapter", 19, 7)
    assert parse_tanya_ref("Iggeret HaKodesh 10:3") == TanyaRef("Iggeret HaKodesh", "Epistle", 10, 3)
    assert parse_tanya_ref("Shaar HaYichud VehaEmunah, Chinukh Katan 10") == TanyaRef(
        "Shaar Hayichud Vehaemunah", "Introduction", None, 10
    )
    with pytest.raises(ValueError, match="Unknown Tanya book"):
        parse_tanya_ref("Kuntres Acharon 1:1")
    with pytest.raises(ValueError, match="Cannot parse"):
        parse_tanya_ref("Likkutei Amarim")


def test_tanya_position_rules() -> None:
    la = lambda ch, p: TanyaRef("Likutei Amarim", "Chapter", ch, p)
    assert tanya_position(la(11, 1), la(12, 1)) == "whole"
    assert tanya_position(la(19, 1), la(19, 7)) == "beginning"
    assert tanya_position(la(19, 7), la(19, 10)) == "middle"
    assert tanya_position(la(19, 10), la(20, 1)) == "end"
    with pytest.raises(ValueError, match="spans"):
        tanya_position(la(19, 10), la(20, 4))
    with pytest.raises(ValueError, match="spans"):
        tanya_position(la(19, 1), la(21, 1))
    with pytest.raises(ValueError, match="backwards"):
        tanya_position(la(19, 7), la(19, 3))


def test_tanya_matches_chabad_for_all_of_5786() -> None:
    """Derived text must equal chabad.org's subtitle for every day we scraped in 5786."""
    fx = json.loads((FIXTURES / "tanya_5786.json").read_text())
    refs = [(i["date"], parse_tanya_ref(i["title_orig"])) for i in fx["hebcal_tanya"]]
    checked = 0
    mismatches = []
    for (d, ref), (_, nxt) in pairwise(refs):
        expected = fx["chabad_expected"].get(d)
        if expected is None:
            continue
        got = tanya_chabad_text(ref, tanya_position(ref, nxt))
        checked += 1
        if got != expected:
            mismatches.append((d, got, expected))
    assert checked >= 200
    assert mismatches == []


# ---------- KSA, Chanukah ----------

@pytest.mark.parametrize(
    "title,expected",
    [("43:4-44:4", "43:4–44:4"), ("139:5-11", "139:5–11"), ("51:8-E", "51:8–end"),
     ("63:2-64:E", "63:2–64:end"), ("Klalim", "Klalim")],
)
def test_format_ksa(title: str, expected: str) -> None:
    assert format_ksa(title) == expected


def test_chanukah_label() -> None:
    assert chanukah_label("Chanukah: 8 Candles") == "Chanukah day 7"
    assert chanukah_label("Chanukah: 8th Day") == "Chanukah day 8"
    assert chanukah_label("Chanukah: 1 Candle") == "Erev Chanukah"
    with pytest.raises(ValueError, match="Chanukah"):
        chanukah_label("Chanukah: lots")


# ---------- parsha assignment ----------

def test_assign_parshiyot_regular_and_yomtov() -> None:
    sat1, sat2, sat3 = date(2026, 3, 28), date(2026, 4, 4), date(2026, 4, 11)
    days = [date(2026, 3, 22) + timedelta(days=i) for i in range(21)]  # Sun 3/22 .. Sat 4/11
    got = assign_parshiyot(days, {sat1: "Tzav", sat2: None, sat3: "Shemini"})
    assert got[date(2026, 3, 22)] == ("Tzav", 1)
    assert got[sat1] == ("Tzav", 7)
    assert got[date(2026, 3, 29)] == ("Shemini", 1)  # Pesach Shabbat -> next week's parsha
    assert got[sat2] == ("Shemini", 7)
    assert got[sat3] == ("Shemini", 7)


def test_assign_parshiyot_missing_saturday_raises() -> None:
    with pytest.raises(ValueError, match="No Shabbat"):
        assign_parshiyot([date(2026, 3, 22)], {})
    with pytest.raises(ValueError, match="following"):
        assign_parshiyot([date(2026, 3, 29)], {date(2026, 4, 4): None})


# ---------- end to end on a real Hebcal snapshot ----------

def _hebcal_items() -> list[dict]:
    return json.loads((FIXTURES / "hebcal_5787_tevet_adar1.json").read_text())["items"]


def test_build_tevet_5787() -> None:
    rows = build_month_rows(resolve_month(5787, "tevet"), _hebcal_items())
    assert len(rows) == 29
    first, last = rows[0], rows[-1]
    assert (first["he_date"], first["en_date"], first["day_of_week"]) == ("1 Tevet", "2026-12-11", "Friday")
    assert (first["parsha"], first["aliyah"]) == ("Miketz", 6)
    assert "Rosh Chodesh" in first["special_events"] and "Chanukah day 7" in first["special_events"]
    assert last["tehillim"] == "140-150"  # 29-day month
    by_day = {r["he_day"]: r for r in rows}
    assert by_day[10]["special_events"] == ["Asara B'Tevet (fast)"]
    assert "Yahrzeit of the Alter Rebbe" in by_day[24]["special_events"]
    assert by_day[18]["ksa"] == "43:4–44:4"
    assert all(r["tanya"]["text"] for r in rows)


def test_build_adar_i_5787_missing_ksa_on_30th() -> None:
    rows = build_month_rows(resolve_month(5787, "adar_i"), _hebcal_items())
    assert len(rows) == 30
    assert rows[-1]["ksa"] is None
    assert all(r["ksa"] for r in rows[:-1])
    assert "Purim Katan" in rows[13]["special_events"]


def test_build_raises_on_missing_tanya() -> None:
    items = [i for i in _hebcal_items() if not (i["category"] == "tanyaYomi" and i["date"] == "2027-01-12")]
    with pytest.raises(ValueError, match="tanyaYomi.*2027-01-12"):
        build_month_rows(resolve_month(5787, "shevat"), items)


def test_build_raises_on_hebrew_date_mismatch() -> None:
    items = [dict(i) for i in _hebcal_items()]
    for i in items:
        if i["category"] == "hebdate" and i["date"] == "2027-01-12":
            i["hdate"] = "5 Sh'vat 5787"
    with pytest.raises(ValueError, match="disagree"):
        build_month_rows(resolve_month(5787, "shevat"), items)
