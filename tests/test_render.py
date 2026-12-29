"""Smoke tests for HTML rendering and the snapshot range (no network, no PDF)."""

import json
from datetime import date
from pathlib import Path

import pytest

from chitas_data import build_month_rows, resolve_month
from jsonl2html import generate_html, ksa_seasonal_flags
from make_month import snapshot_range

FIXTURE = Path(__file__).parent / "fixtures" / "hebcal_5787_tevet_adar1.json"


@pytest.fixture(scope="module")
def adar_rows() -> list[dict]:
    items = json.loads(FIXTURE.read_text())["items"]
    return build_month_rows(resolve_month(5787, "adar_i"), items)


def test_html_has_all_rows_and_columns(adar_rows: list[dict]) -> None:
    html = generate_html(adar_rows, "Adar I 5787")
    assert html.count("<tr") == 1 + 30  # header + days
    for header in ("Chumash", "Tehillim", "Tanya", "Ram<br>bam", "Kitzur"):
        assert header in html
    assert "Purim Katan" in html
    assert "—" in html  # 30 Adar I has no KSA reading
    assert "ב״ה" in html


def test_html_escapes_text(adar_rows: list[dict]) -> None:
    rows = [dict(r) for r in adar_rows]
    rows[0] = {**rows[0], "special_events": ["<script>x</script>"]}
    html = generate_html(rows, "A & B")
    assert "<script>x" not in html and "&lt;script&gt;" in html and "A &amp; B" in html


def test_generate_html_rejects_empty() -> None:
    with pytest.raises(ValueError, match="No rows"):
        generate_html([], "x")


def test_snapshot_range_covers_whole_weeks_plus_one() -> None:
    start, end = snapshot_range(resolve_month(5787, "tevet"))  # 1 Tevet = Fri 2026-12-11
    assert start == date(2026, 12, 6)  # Sunday before
    assert end == date(2027, 1, 16)  # Shabbat after 29 Tevet (Fri Jan 8) + 7 days


def test_ksa_seasonal_flags() -> None:
    # Tevet 5787: 10 Tevet jumps to the laws of fasts, then the sequence resumes.
    assert ksa_seasonal_flags(["37:10–38:8", "38:9–39:1", "121:1–5", "39:2–40:4"]) == [False, False, True, False]
    # A run of inserts (Purim laws) stays flagged until the regular sequence resumes; None is never flagged.
    assert ksa_seasonal_flags(["72:5–10", "140:1–141:3", "141:4–13", "72:11–19", None]) == [
        False, True, True, False, False]


def test_seasonal_footnote_only_when_needed(adar_rows: list[dict]) -> None:
    assert "† Holiday" in generate_html(adar_rows, "Adar I 5787")
    plain = [{**r, "ksa": "1:1–2"} for r in adar_rows]
    assert "† Holiday" not in generate_html(plain, "Adar I 5787")


def test_every_style_renders_and_unknown_style_raises(adar_rows: list[dict]) -> None:
    from jsonl2html import STYLES

    for style in STYLES:
        assert "Kitzur Shulchan Aruch" in generate_html(adar_rows, "Adar I 5787", style)
    with pytest.raises(ValueError, match="Unknown style"):
        generate_html(adar_rows, "Adar I 5787", "neon")
