#!/usr/bin/env python3
"""Download the academic calendar page and parse its dated rows into JSON.

`https://dar.ksu.edu.sa/ar/current` is server-rendered HTML carrying four `<table>`
elements of dated rows: the first term, the second term, the summer term and next
year's first day. Each row names an event, its day of the week, and its date in both
calendars, so the page is parsed directly and never read by a model.

The page is saved under the raw directory (default: data/raw/calendar, which is
git-ignored) next to a `current.meta.json` recording the URL, the download date and
the SHA-256, the same provenance `fetch_sources.py` keeps for the regulation. The
parsed events are written to data/processed/calendar.json, git-ignored too:

    { "title": "...", "source_url": "...", "fetched_at": "...",
      "source_sha256": "...", "year": "2026-2027",
      "events": [ { "label": "...", "term": "...", "start": "2026-08-23",
                    "end": "2026-08-23", "start_hijri": "1448-03-10",
                    "end_hijri": "1448-03-10" } ] }

Both calendars are written as ISO dates, so a comparison of two dates is a date
comparison and never a string one. A row whose dates cannot be read is an error that
names the row, never a dropped row: a calendar that silently lost a date would answer
a question from the wrong part of the table.

Re-running downloads the page and compares its SHA-256 with the one the meta file
recorded: the same hash parses nothing and says so, and `--force` re-parses anyway.
A page that cannot be parsed writes nothing, so a bad page never replaces a good table.

The URL and every path come from the calendar list (default:
backend/config/calendar.toml), never from this script.

Usage:
    python backend/scripts/fetch_calendar.py
    python backend/scripts/fetch_calendar.py --force
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tomllib
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "backend" / "config" / "calendar.toml"
DEFAULT_TIMEOUT = 60
USER_AGENT = "ksu-agent-ingest/1.0"
REQUIRED_FIELDS = ("id", "title", "url", "raw_dir", "filename", "processed")

# A dated row has four cells: the event, its day of the week, its Gregorian date
# and its Hijri date. The day of the week is the page's own and is not kept: it is
# derived from the Gregorian date when an answer needs it.
ROW_CELLS = 4

# "23 / 08 / 2026 م" and "10 / 03 / 1448 هـ". The page separates the parts with
# spaces, and a stray `&nbsp;` can land in the middle of a Hijri date.
_DATE = re.compile(r"([0-9]{1,2})\s*[/\-]\s*([0-9]{1,2})\s*[/\-]\s*([0-9]{4})")

# The page's own heading names the year: «التقويم الجامعي للعام الدراسي الحالي
# 2026-2027م». It is read from the heading rather than assumed, so a page for
# another year cannot be filed under this one.
_YEAR = re.compile(
    r"(?:ال)?عام\s*(?:ال)?دراسي[^0-9]{0,40}?([0-9]{4})\s*[-/]\s*([0-9]{4})"
)

# The summer table's heading is written «االفصل الدراسي الصيفي»: a doubled alef is a
# typing slip, and no Arabic word carries two in a row.
_REPEATED_ALEF = re.compile(r"ا{2,}")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_MARKS = re.compile(r"[\u0640\u064b-\u0655\u0670]")
_BLOCK_TAGS = {
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6",
    "li", "ul", "ol", "br", "section", "article", "tr", "table",
}


class CalendarFetchError(ValueError):
    """A calendar page that cannot be parsed into dated rows."""


@dataclass(frozen=True)
class CalendarSource:
    """The calendar page to download, as the calendar list declares it."""

    id: str
    title: str
    url: str
    raw_dir: Path
    filename: str
    processed: Path
    timeout: float = DEFAULT_TIMEOUT

    @property
    def page_path(self) -> Path:
        """Where the downloaded page is saved."""
        return self.raw_dir / self.filename

    @property
    def meta_path(self) -> Path:
        """Where the page's URL, download date and SHA-256 are recorded."""
        return self.raw_dir / f"{self.id}.meta.json"


@dataclass
class Result:
    """Outcome of one fetch: 'parsed', 'unchanged' or 'failed'."""

    status: str
    sha256: str | None = None
    events: int = 0
    error: str | None = None


def _resolve(value: object, *, repo_root: Path) -> Path:
    """One configured path, resolved against the repository root."""
    path = Path(str(value).strip())
    return path if path.is_absolute() else Path(repo_root) / path


def load_config(
    config_path: Path = DEFAULT_CONFIG, *, repo_root: Path = REPO_ROOT
) -> CalendarSource:
    """Read and validate the calendar list."""
    config_path = Path(config_path)
    with config_path.open("rb") as handle:
        data = tomllib.load(handle)

    entry = data.get("calendar")
    if not isinstance(entry, dict):
        raise ValueError(f"{config_path}: no [calendar] section found")

    missing = [field for field in REQUIRED_FIELDS if not entry.get(field)]
    if missing:
        raise ValueError(
            f"{config_path}: [calendar] is missing {', '.join(missing)}"
        )

    url = str(entry["url"]).strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError(f"{config_path}: url must be http(s), got {url!r}")

    filename = str(entry["filename"]).strip()
    if Path(filename).name != filename:
        raise ValueError(
            f"{config_path}: filename must be a bare file name, got {filename!r}"
        )

    try:
        timeout = float(entry.get("timeout", DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        raise ValueError(
            f"{config_path}: timeout is not a number ({entry.get('timeout')!r})"
        ) from None

    return CalendarSource(
        id=str(entry["id"]).strip(),
        title=str(entry["title"]).strip(),
        url=url,
        raw_dir=_resolve(entry["raw_dir"], repo_root=repo_root),
        filename=filename,
        processed=_resolve(entry["processed"], repo_root=repo_root),
        timeout=timeout,
    )


def sha256_bytes(data: bytes) -> str:
    """SHA-256 of a page, as it was downloaded."""
    return hashlib.sha256(data).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_text(text: str) -> str:
    """Normalise HTML text: NFKC, no tatweel or harakat, ASCII digits, one space.

    A date cell can be `23 / 08 / 2026 م`, with a stray `&nbsp;` inside the Hijri
    date, so every run of whitespace becomes one space before a date is read.
    """
    folded = unicodedata.normalize("NFKC", text).replace("\xa0", " ")
    folded = _MARKS.sub("", folded).translate(_ARABIC_DIGITS)
    return " ".join(folded.split())


def _cell_text(cell: list[str]) -> str:
    """One cell's text, its runs joined, with a doubled alef folded.

    A cell's runs are joined with nothing between them rather than with a space:
    the page splits the article off its word — `<strong>ا</strong><span>لعام
    الدراسي 2027 / 2028</span>` — so a space there would turn «العام» into «ا
    لعام». The page writes the spaces between its own words, as in «23 / 08 / 2026
    » and «م».
    """
    return _REPEATED_ALEF.sub("ا", clean_text("".join(cell)))


def _label_text(cell: list[str]) -> str:
    """One label, without the asterisk the page marks its footnotes with."""
    return _cell_text(cell).rstrip("* ").strip()


class _CalendarHTMLParser(HTMLParser):
    """Collect the page's tables, and the text outside them, in document order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[list[str]]]] = []
        self.text: list[str] = []
        self._depth = 0
        self._nested = False
        self._rows: list[list[list[str]]] | None = None
        self._row: list[list[str]] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK_TAGS:
            self.text.append(" ")
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self._rows = []
                self.tables.append(self._rows)
            else:
                self._nested = True
        elif tag == "tr" and self._rows is not None and not self._nested:
            self._row = []
            self._rows.append(self._row)
        elif tag in ("td", "th") and self._row is not None and not self._nested:
            self._cell = []
            self._row.append(self._cell)

    def handle_endtag(self, tag):
        if tag in _BLOCK_TAGS:
            self.text.append(" ")
        if tag == "table":
            self._depth -= 1
            if self._depth == 0:
                self._rows = None
                self._nested = False
        elif tag == "tr":
            self._row = None
        elif tag in ("td", "th"):
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)
        elif self._depth == 0:
            self.text.append(data)


def _date(text: str, *, where: str, calendar: str) -> date:
    """The date a cell carries, or an error naming the row it is on."""
    found = _DATE.search(clean_text(text))
    if found is None:
        raise CalendarFetchError(
            f"{where}: no readable {calendar} date ({text!r})"
        )

    day, month, year = (int(part) for part in found.groups())
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise CalendarFetchError(
            f"{where}: {calendar} date {text!r} is not a date ({exc})"
        ) from None


def _year_from_text(text: str) -> str:
    """The academic year the page's own heading names, as «2026-2027»."""
    found = _YEAR.search(clean_text(text))
    if found is None:
        raise CalendarFetchError(
            "the page's heading names no academic year, so its rows cannot be filed"
        )

    return f"{found.group(1)}-{found.group(2)}"


def _events_from_table(rows: list[list[list[str]]], *, index: int) -> list[dict]:
    """Every dated row of one table, its heading's term read from its first row."""
    if len(rows) < 2:
        raise CalendarFetchError(f"table {index} carries no dated row")

    term = _cell_text(rows[0][0]) if rows[0] else ""
    if not term:
        raise CalendarFetchError(f"table {index} has no heading naming its term")

    events: list[dict] = []
    for offset, row in enumerate(rows[1:], start=2):
        where = f"table {index} ({term}), row {offset}"
        if len(row) < ROW_CELLS:
            raise CalendarFetchError(
                f"{where}: {len(row)} cell(s), expected {ROW_CELLS}"
            )

        label = _label_text(row[0])
        if not label:
            raise CalendarFetchError(f"{where}: the row has no label")

        start = _date(_cell_text(row[2]), where=where, calendar="Gregorian")
        start_hijri = _date(_cell_text(row[3]), where=where, calendar="Hijri")
        # The page gives one date per row, so the row's event begins and ends on
        # it. Both are written, so a later page that spans days needs no change
        # here: it fills `end` with the day the row's event ends.
        events.append(
            {
                "label": label,
                "term": term,
                "start": start.isoformat(),
                "end": start.isoformat(),
                "start_hijri": start_hijri.isoformat(),
                "end_hijri": start_hijri.isoformat(),
            }
        )

    return events


def parse_calendar(
    html: str,
    *,
    source_url: str,
    title: str,
    fetched_at: str,
    source_sha256: str,
) -> dict:
    """The page's dated rows, as the JSON every calendar answer reads."""
    parser = _CalendarHTMLParser()
    parser.feed(html)
    parser.close()

    if not parser.tables:
        raise CalendarFetchError("the page carries no <table>")

    year = _year_from_text(" ".join(parser.text))
    events: list[dict] = []
    for index, rows in enumerate(parser.tables, start=1):
        events.extend(_events_from_table(rows, index=index))

    if not events:
        raise CalendarFetchError("the page's tables carry no dated row")

    return {
        "title": title,
        "source_url": source_url,
        "fetched_at": fetched_at,
        "source_sha256": source_sha256,
        "year": year,
        "events": events,
    }


def read_meta(path: Path) -> dict | None:
    """The meta file for the page, or None when it is absent or unreadable."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_bytes(path: Path, data: bytes) -> None:
    """Write a file atomically, so a failed write leaves no half page behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.part")
    tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _write_json(path: Path, payload: dict) -> None:
    """Write a JSON file atomically, with the keys in a stable order."""
    _write_bytes(
        path,
        (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )


def _download(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    """The page's body, read in full so its hash is the whole page's."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def run(
    source: CalendarSource,
    *,
    force: bool = False,
    opener: Callable[[str, float], bytes] | None = None,
    now: Callable[[], str] = _utc_now,
) -> Result:
    """Fetch the page and re-parse it only when its SHA-256 changed.

    The same hash as the meta file recorded, with the parsed events already on
    disk, is a no-op: the page is not parsed again and the run says so. `force`
    parses it anyway. A page that cannot be parsed writes nothing, so the table a
    calendar answer reads is never replaced by one built from a bad page.
    """
    fetch = opener or _download

    try:
        page = fetch(source.url, source.timeout)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        return Result(status="failed", error=f"{type(exc).__name__}: {exc}")

    digest = sha256_bytes(page)
    meta = read_meta(source.meta_path)
    # The page is the one the meta file recorded when the URL and the hash are the
    # same: a re-run then has nothing to parse, unless it was asked to.
    same_page = (
        meta is not None
        and meta.get("source_url") == source.url
        and meta.get("sha256") == digest
    )
    if same_page and not force and source.processed.exists():
        return Result(status="unchanged", sha256=digest)

    # A page that did not change but is parsed again keeps its download date: the
    # day it was downloaded is the day it came from.
    fetched_at = (
        str(meta["downloaded_at"])
        if same_page and not force and meta.get("downloaded_at")
        else now()
    )

    try:
        calendar = parse_calendar(
            page.decode("utf-8"),
            source_url=source.url,
            title=source.title,
            fetched_at=fetched_at,
            source_sha256=digest,
        )
    except (UnicodeDecodeError, CalendarFetchError) as exc:
        return Result(status="failed", error=f"{type(exc).__name__}: {exc}")

    _write_bytes(source.page_path, page)
    _write_json(
        source.meta_path,
        {
            "id": source.id,
            "title": source.title,
            "source_url": source.url,
            "filename": source.filename,
            "downloaded_at": fetched_at,
            "sha256": digest,
            "bytes": len(page),
        },
    )
    _write_json(source.processed, calendar)

    return Result(status="parsed", sha256=digest, events=len(calendar["events"]))


def _report(source: CalendarSource, result: Result) -> None:
    if result.status == "failed":
        print(f"failed      {source.id}  {result.error}")
    elif result.status == "unchanged":
        print(
            f"unchanged   {source.id}  {source.filename}  "
            f"sha256={result.sha256}  (page unchanged, nothing re-parsed)"
        )
    else:
        print(
            f"parsed      {source.id}  {source.filename}  "
            f"sha256={result.sha256}  {result.events} events  -> {source.processed}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download the academic calendar page and parse its dated rows "
        "into the JSON the calendar answers read."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"calendar list file (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-parse even when the page's SHA-256 matches the recorded one",
    )
    args = parser.parse_args(argv)

    # An event label is Arabic: do not let a redirected stdout on Windows turn
    # that into a UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        source = load_config(args.config)
    except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    result = run(source, force=args.force)
    _report(source, result)

    if result.status == "failed":
        print(f"error: {result.error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
