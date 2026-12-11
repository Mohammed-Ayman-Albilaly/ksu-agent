"""The calendar fetch: the page's dated rows, and a re-run that is a no-op.

No test touches the network: the page is a small fixture written to `tmp_path`, and the
downloader is a function the test supplies. What is checked here is what a calendar answer
depends on — every row of every table, both calendars per row, and a row that cannot be
read failing loudly instead of disappearing.
"""

import json
from pathlib import Path

import pytest

import fetch_calendar

CONFIG = """\
# The calendar source, as backend/config/calendar.toml declares it.
[calendar]
id = "current"
title = "التقويم الجامعي"
url = "https://dar.ksu.edu.sa/ar/current"
raw_dir = "data/raw/calendar"
filename = "current.html"
processed = "data/processed/calendar.json"
timeout = 30
"""

URL = "https://dar.ksu.edu.sa/ar/current"
FETCHED_AT = "2026-11-24T00:00:00Z"

# The page as the site serves it: a heading naming the academic year, then four tables
# of dated rows (term one, term two, the summer term, and next year's start). The dates,
# the days and the `&nbsp;` are the page's own.
PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8" /></head>
<body>
<h2 class="title"><span property="dc:title">التقويم الجامعي للعام الدراسي الحالي 2026-2027م</span></h2>
<div property="content:encoded">
<table align="center" border="1"><thead><tr><th><strong>الفصل الدراسي الأول</strong></th><th>اليوم</th><th>التاريخ / ميلادي</th><th>التاريخ / هجري</th></tr></thead><tbody>
<tr><td><p><span>بداية الدراسة للفصل الدراسي الأول</span></p></td><td>الأحد</td><td><p><span>23 / 08 / 2026 </span><span>م</span></p></td><td><p><span>10 / 03 / 1448 </span><span>هـ</span></p></td></tr>
<tr><td>بداية إجازة الخريف</td><td>الأحد</td><td>22 / 11 / 2026 م</td><td>12 / 06 / 1448 هـ</td></tr>
<tr><td>بداية الاختبارات النهائية</td><td>الأحد</td><td>13 / 12 / 2026 م</td><td>04 / 07 / 1448 هـ</td></tr>
</tbody></table>
<table align="center" border="1"><thead><tr><th>الفصل الدراسي الثاني</th><th>اليوم</th><th>التاريخ / ميلادي</th><th>التاريخ / هجري</th></tr></thead><tbody>
<tr><td>بداية الدراسة للفصل الدراسي الثاني</td><td>الأحد</td><td>10 / 01 / 2027 م</td><td>02 / 08 / 1448 هـ</td></tr>
<tr><td>نهاية الاختبارات النهائية</td><td>&nbsp; السبت</td><td>19 / 06 / 2027 م</td><td>14&nbsp; / 01 / 1449 هـ</td></tr>
</tbody></table>
<table align="center" border="1"><thead><tr><th>االفصل الدراسي الصيفي</th><th>اليوم</th><th>التاريخ / ميلادي</th><th>التاريخ / هجري</th></tr></thead><tbody>
<tr><td>بداية الدراسة للفصل الدراسي الصيفي</td><td>الثلاثاء</td><td>22 / 06 / 2027 م</td><td>17 / 01 / 1449 هـ</td></tr>
</tbody></table>
<table align="center" border="1"><thead><tr><th>العام الدراسي 2027 / 2028 م</th><th>اليوم</th><th>التاريخ / ميلادي</th><th>التاريخ / هجري</th></tr></thead><tbody>
<tr><td>بداية الدراسة للعام الدراسي</td><td>الأحد</td><td>29 / 08 / 2027 م</td><td>27 / 03 / 1449 هـ</td></tr>
</tbody></table>
</div>
</body></html>
"""


def write_config(directory: Path, *, config: str = CONFIG) -> Path:
    path = directory / "calendar.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(config, encoding="utf-8")
    return path


def load(directory: Path):
    """The calendar source as one config file in `directory` declares it."""
    return fetch_calendar.load_config(
        write_config(directory), repo_root=directory
    )


def opener_for(page: str):
    """A downloader that serves `page`, and the URLs it was asked for."""
    calls: list[str] = []

    def opener(url: str, timeout: float) -> bytes:
        calls.append(url)
        return page.encode("utf-8")

    return opener, calls


# --- the config -------------------------------------------------------------


def test_the_url_and_the_paths_come_from_the_config(tmp_path):
    """No path the pipeline writes is hard-coded in the script."""
    source = load(tmp_path)

    assert source.url == URL
    assert source.title == "التقويم الجامعي"
    assert source.filename == "current.html"
    assert source.timeout == 30
    assert source.raw_dir == tmp_path / "data" / "raw" / "calendar"
    assert source.page_path == source.raw_dir / "current.html"
    assert source.meta_path == source.raw_dir / "current.meta.json"
    assert source.processed == tmp_path / "data" / "processed" / "calendar.json"


@pytest.mark.parametrize(
    "config",
    [
        CONFIG.replace('url = "https://dar.ksu.edu.sa/ar/current"\n', ""),
        CONFIG.replace('processed = "data/processed/calendar.json"\n', ""),
        CONFIG.replace("https://dar.ksu.edu.sa/ar/current", "dar.ksu.edu.sa"),
        CONFIG.replace('filename = "current.html"', 'filename = "sub/current.html"'),
    ],
)
def test_a_config_that_cannot_be_fetched_is_refused(tmp_path, config):
    with pytest.raises(ValueError):
        fetch_calendar.load_config(write_config(tmp_path, config=config), repo_root=tmp_path)


def test_the_shipped_config_is_readable():
    """backend/config/calendar.toml declares the source the design names."""
    source = fetch_calendar.load_config()

    assert source.url == URL
    assert source.page_path.name == "current.html"
    assert source.processed.name == "calendar.json"


# --- the parse -------------------------------------------------------------


def parse(page: str = PAGE) -> dict:
    return fetch_calendar.parse_calendar(
        page,
        source_url=URL,
        title="التقويم الجامعي",
        fetched_at=FETCHED_AT,
        source_sha256="0" * 64,
    )


def test_every_row_of_every_table_is_an_event():
    calendar = parse()

    labels = [event["label"] for event in calendar["events"]]

    assert labels == [
        "بداية الدراسة للفصل الدراسي الأول",
        "بداية إجازة الخريف",
        "بداية الاختبارات النهائية",
        "بداية الدراسة للفصل الدراسي الثاني",
        "نهاية الاختبارات النهائية",
        "بداية الدراسة للفصل الدراسي الصيفي",
        "بداية الدراسة للعام الدراسي",
    ]


def test_the_academic_year_comes_from_the_page_heading():
    assert parse()["year"] == "2026-2027"


def test_the_calendar_records_the_page_it_came_from():
    calendar = parse()

    assert calendar["source_url"] == URL
    assert calendar["fetched_at"] == FETCHED_AT
    assert calendar["source_sha256"] == "0" * 64
    assert calendar["title"] == "التقويم الجامعي"


def test_both_calendars_are_written_as_iso_dates():
    """A Hijri date as `YYYY-MM-DD` makes a comparison a date comparison."""
    first = parse()["events"][0]

    assert first["start"] == "2026-08-23"
    assert first["end"] == "2026-08-23"
    assert first["start_hijri"] == "1448-03-10"
    assert first["end_hijri"] == "1448-03-10"


def test_each_event_names_its_term():
    terms = {event["term"] for event in parse()["events"]}

    assert terms == {
        "الفصل الدراسي الأول",
        "الفصل الدراسي الثاني",
        "الفصل الدراسي الصيفي",
        "العام الدراسي 2027 / 2028 م",
    }


def test_the_page_carries_the_next_years_start_too():
    """The fourth table is next year's first day, and it is kept rather than dropped."""
    last = parse()["events"][-1]

    assert last["label"] == "بداية الدراسة للعام الدراسي"
    assert last["start"] == "2027-08-29"


def test_a_row_whose_date_cannot_be_read_names_the_row():
    page = PAGE.replace("22 / 11 / 2026 م", "بداية إجازة الخريف")

    with pytest.raises(fetch_calendar.CalendarFetchError) as error:
        parse(page)

    assert "بداية إجازة الخريف" in str(error.value)
    assert "الفصل الدراسي الأول" in str(error.value)


def test_a_date_that_is_not_a_day_of_its_month_names_the_row():
    page = PAGE.replace("22 / 11 / 2026 م", "31 / 02 / 2026 م")

    with pytest.raises(fetch_calendar.CalendarFetchError) as error:
        parse(page)

    assert "31 / 02 / 2026" in str(error.value)


def test_a_row_with_a_missing_cell_names_the_table():
    page = PAGE.replace("<td>22 / 11 / 2026 م</td><td>12 / 06 / 1448 هـ</td>", "")

    with pytest.raises(fetch_calendar.CalendarFetchError) as error:
        parse(page)

    assert "الفصل الدراسي الأول" in str(error.value)


def test_a_page_with_no_table_is_refused():
    with pytest.raises(fetch_calendar.CalendarFetchError):
        parse("<html><body><p>التقويم</p></body></html>")


def test_a_page_with_no_academic_year_is_refused():
    page = PAGE.replace("2026-2027", "الحالي")

    with pytest.raises(fetch_calendar.CalendarFetchError):
        parse(page)


# --- the fetch --------------------------------------------------------------


def test_a_fetch_writes_the_page_its_meta_and_the_events(tmp_path):
    source = load(tmp_path)
    opener, calls = opener_for(PAGE)

    result = fetch_calendar.run(source, opener=opener, now=lambda: FETCHED_AT)

    assert result.status == "parsed"
    assert result.events == 7
    assert calls == [URL]
    assert source.page_path.read_text(encoding="utf-8") == PAGE

    meta = json.loads(source.meta_path.read_text(encoding="utf-8"))
    assert meta["source_url"] == URL
    assert meta["downloaded_at"] == FETCHED_AT
    assert meta["sha256"] == fetch_calendar.sha256_bytes(PAGE.encode("utf-8"))

    calendar = json.loads(source.processed.read_text(encoding="utf-8"))
    assert calendar["source_sha256"] == meta["sha256"]
    assert len(calendar["events"]) == 7


def test_a_rerun_whose_page_is_unchanged_parses_nothing(tmp_path):
    """The same SHA-256 is a no-op, and it says so."""
    source = load(tmp_path)
    opener, _calls = opener_for(PAGE)
    fetch_calendar.run(source, opener=opener, now=lambda: FETCHED_AT)
    written = source.processed.read_bytes()

    result = fetch_calendar.run(
        source, opener=opener, now=lambda: "2026-11-25T00:00:00Z"
    )

    assert result.status == "unchanged"
    assert source.processed.read_bytes() == written
    meta = json.loads(source.meta_path.read_text(encoding="utf-8"))
    assert meta["downloaded_at"] == FETCHED_AT


def test_force_reparses_a_page_whose_hash_matches(tmp_path):
    source = load(tmp_path)
    opener, _calls = opener_for(PAGE)
    fetch_calendar.run(source, opener=opener, now=lambda: FETCHED_AT)

    result = fetch_calendar.run(
        source, opener=opener, force=True, now=lambda: "2026-11-25T00:00:00Z"
    )

    assert result.status == "parsed"
    meta = json.loads(source.meta_path.read_text(encoding="utf-8"))
    assert meta["downloaded_at"] == "2026-11-25T00:00:00Z"


def test_a_changed_page_is_reparsed(tmp_path):
    source = load(tmp_path)
    opener, _calls = opener_for(PAGE)
    fetch_calendar.run(source, opener=opener, now=lambda: FETCHED_AT)

    changed = PAGE.replace("23 / 08 / 2026", "24 / 08 / 2026")
    result = fetch_calendar.run(
        source, opener=opener_for(changed)[0], now=lambda: "2026-11-25T00:00:00Z"
    )

    assert result.status == "parsed"
    calendar = json.loads(source.processed.read_text(encoding="utf-8"))
    assert calendar["events"][0]["start"] == "2026-08-24"


def test_a_page_that_cannot_be_parsed_writes_nothing(tmp_path):
    source = load(tmp_path)
    opener, _calls = opener_for("<html><body>لا جدول</body></html>")

    result = fetch_calendar.run(source, opener=opener, now=lambda: FETCHED_AT)

    assert result.status == "failed"
    assert result.error
    assert not source.processed.exists()
    assert not source.meta_path.exists()


def test_a_failed_download_is_reported_and_writes_nothing(tmp_path):
    source = load(tmp_path)

    def refuse(url: str, timeout: float) -> bytes:
        raise OSError("the page is unreachable")

    result = fetch_calendar.run(source, opener=refuse, now=lambda: FETCHED_AT)

    assert result.status == "failed"
    assert "the page is unreachable" in result.error
    assert not source.page_path.exists()
