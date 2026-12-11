#!/usr/bin/env python3
"""Load the academic calendar and answer a date question from it, with no model call.

This module is `calendar_answers` rather than `calendar`, which the design's name for it
suggests: `calendar` is also a standard-library module, and a file of that name in
backend/scripts — which `backend/app/__init__.py` puts on sys.path — would shadow it for
every `from calendar import ...` that runs afterwards. `http.cookiejar` makes exactly that
import (`from calendar import timegm`), so `calendar.py` here broke httpx, the endpoint
tests and every script that downloads a page. The name is the only thing that differs.

The calendar is the JSON table `fetch_calendar.py` writes under data/processed
(git-ignored):

    { "title": "...", "source_url": "...", "fetched_at": "...",
      "source_sha256": "...", "year": "2026-2027",
      "events": [ { "label": "...", "term": "...", "start": "2026-08-23",
                    "end": "2026-08-23", "start_hijri": "1448-03-10",
                    "end_hijri": "1448-03-10" } ] }

Both calendars are `date` objects once loaded, so "before" and "after" are date
comparisons and never string ones. The table is the only source of an answer built
on it, and today is Asia/Riyadh's: a calendar answer is the same for every student on
that day, and no date in it comes from a model.

These shapes are recognised, in this order:

* tomorrow — «هل بكرة دوام» — whether it is the weekend, a break the table carries
  or a working day, in one paragraph, from the table alone;
* the next academic year — «متى تبدأ الدراسة السنة الجاية» — the row whose term names
  a year after the calendar's own, and never this year's rows;
* when the final exams start — «متى الاختبارات النهائية» — the next event whose label
  names them, its date in both calendars, and the days left;
* a date the table does not carry — «متى آخر موعد للحذف والإضافة» — the fixed sentence
  `NOT_IN_TABLE`, which points at عمادة القبول والتسجيل. It is never a guess;
* a term by its own name — «متى يبدأ الفصل الثاني», «متى ينتهي الفصل الأول» — the
  term's first dated row, or its last one when the question asks when it ends;
* an event the question names — «متى إجازة عيد الفطر», «متى يبدأ الترم الثاني» — that
  event, its date and the days left; a row that has passed says how long ago it was,
  because the table does carry it;
* the next break — «متى أقرب إجازة» — the next row whose label is a break;
* the next row of any kind — «كم باقي», «وش في التقويم» — for a question that names
  no event; its label is named beside the count, because a number alone is no answer.

A question this module does not recognise answers None, so the caller falls through to
the regulation path instead of inventing an answer.

The wording follows backend/scripts/answer.py's SYSTEM_PROMPT: the explanation is in the
Saudi dialect, a quoted event label stays in formal Arabic, and a count follows the Arabic
agreement rules. The count is `plans_answer.arabic_count` itself, not a second copy of it.

Usage:
    python backend/scripts/calendar_answers.py --question "متى أقرب إجازة"
    python backend/scripts/calendar_answers.py --question "كم باقي على الاختبارات النهائية"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import plans_answer

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT = REPO_ROOT / "data" / "processed" / "calendar.json"

# Today is the kingdom's, not the server's: a calendar answer must be the same for
# every student in Riyadh, whatever the host's clock and zone say.
RIYADH = "Asia/Riyadh"

# The counted noun's four forms: «يوم واحد», «يومان», «3 أيام», «11 يومًا».
DAYS = ("يوم واحد", "يومان", "أيام", "يومًا")

# A date is spoken the way the calendar's own page writes it: the day of the week,
# then the day, the month and the year, in both calendars.
WEEKDAYS = (
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
)
GREGORIAN_MONTHS = (
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
)
HIJRI_MONTHS = (
    "محرم",
    "صفر",
    "ربيع الأول",
    "ربيع الآخر",
    "جمادى الأولى",
    "جمادى الآخرة",
    "رجب",
    "شعبان",
    "رمضان",
    "شوال",
    "ذو القعدة",
    "ذو الحجة",
)

# What a next event is called in an answer: a break is an إجازة, and anything else
# is a موعد.
BREAK = "إجازة"
EVENT = "موعد"

# The fixed answer for a date the published table does not carry. It is one sentence
# and never a guess: the table is what it is, and the deanship is who knows the rest.
NOT_IN_TABLE = (
    "الجدول المنشور في صفحة التقويم الجامعي ما يحمل هالتاريخ، فما نقدر نعطيك موعدًا "
    "ما هو موجود فيه. المواعيد اللي ما هي في الجدول، مثل الحذف والإضافة، تسأل عنها "
    "عمادة القبول والتسجيل."
)

# The words a question asks with, which name no event: «متى» and «كم باقي» ask for a
# date, and «التقويم» names the table itself.
_ASKING = frozenset(
    {
        "متي",
        "كم",
        "باقي",
        "بقي",
        "متبقي",
        "وش",
        "ايش",
        "ابي",
        "ابغي",
        "اريد",
        "هل",
        "علي",
        "عن",
        "في",
        "هو",
        "هي",
        "days",
        "how",
        "is",
        "left",
        "many",
        "the",
        "to",
        "until",
        "what",
        "when",
    }
)

# The words every event's label carries, or that say which term it belongs to: they
# name no event, so «بداية الدراسة» alone names no row of its own.
_GENERIC = frozenset(
    {
        "اسبوع",
        "اكاديمي",
        "بدايه",
        "بعد",
        "تعزيز",
        "تاريخ",
        "دراسه",
        "دراسي",
        "عام",
        "عطله",
        "اجازه",
        "اجازة",
        "فصل",
        "مبارك",
        "موعد",
        "ميلادي",
        "نهايه",
        "هجري",
        "يوم",
    }
)

# A word of a label or a question shorter than this names nothing: «عيد» and «فطر»
# are the words that tell «بداية إجازة عيد الفطر المبارك» from the other breaks.
MIN_WORD_CHARS = 3

# The words a student uses for the same thing the table names differently: a term is a
# «فصل» and a «ترم», and the summer term is the table's «الصيفي» and a student's
# «الصيف». They are one word here, so «الترم الثاني» names the row «الفصل الدراسي
# الثاني» names, and «الصيف» reaches the row «الفصل الدراسي الصيفي» reaches.
_SYNONYMS = {"ترم": "فصل", "صيف": "صيفي"}

# The article and the prepositions a word can carry: a label writes «للفصل الدراسي
# الثاني», and a student writes «الفصل الدراسي الثاني», so both are the same word once
# these are taken off.
_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")

# What a question names when it is about the calendar at all, which is what the route in
# app.intent asks this module. It is the module's own vocabulary rather than the router's, so a
# question cannot be routed here and then answered as if it were about something else. An exam is a
# topic below rather than a word here: «متى الفاينل؟» asks for a date, while «اذا غبت عن الفاينل
# بعذر كيف أقدم على اختبار بديل؟» asks what the regulation says about an alternative exam, and the
# table holds no rule.
_CALENDAR_QUESTION = re.compile(
    r"(?:ال)?تقويم"
    r"|(?:ال)?اختبارات\s*(?:ال)?نهائي[هة]"
    r"|بداي[هة]\s*(?:ال)?دراس[هة]|بداي[هة]\s*(?:ال)?فصل|بداي[هة]\s*(?:ال)?ترم"
    r"|نهاي[هة]\s*(?:ال)?(?:دراس[هة]|فصل|ترم|اختبارات)"
    r"|(?:ال)?حذف\s*و\s*(?:ال)?اضاف[هة]"
    r"|اخر\s*موعد|last\s+day"
    r"|كم\s*(?:باقي|بقي|متبقي)"
    r"|بكره|بكرة|غدا|tomorrow"
    r"|(?:ال)?سنه\s+(?:ال)?(?:جايه|قادمه|جديده)"
    r"|(?:ال)?عام\s+(?:ال)?(?:جاي|قادم|جديد)|next\s+(?:academic\s+)?year"
    r"|calendar"
)

# What a question asks with when it asks for a date: «متى إجازة الخريف» is a date question,
# and «ما مدة إجازة الوضع» is a question about a rule, which is why the break's own word is
# not enough on its own.
_DATE_ASKING = re.compile(
    r"متي|اقرب|كم\s*(?:باقي|بقي|يوم)|when|how\s+many\s+days|\bnext\b"
)

# What such a question names: a break, the final exams or an occasion. One of these
# beside a date word is a date question. A term and the study period are topics of
# their own below, because neither word is a date on its own.
_CALENDAR_TOPIC = re.compile(
    r"(?:ال)?اجاز[هة]|(?:ال)?عطل[هة]|holiday|break"
    r"|(?:ال)?اختبارات|فاينل|final\s*exams?|\bfinals?\b"
    r"|عيد|صيف|صيفي|semester|term"
)

# What a question names when it names a term: the table's «الفصل الدراسي الثاني»,
# a student's «الفصل الثاني» and «الترم الأول», and the summer term as «الفصل
# الصيفي». A «فصل» with no term word after it («متى يتم فصل الطالب من الجامعة؟»)
# names no term and takes no date route.
_TERM_TOPIC = re.compile(
    r"(?:ال)?فصل\s*(?:ال)?دراسي"
    r"|(?:ال)?فصل\s+(?:ال)?(?:اول|ثاني|صيفي|صيف)"
    r"|(?:ال)?ترم"
)

# The study period is a date only when the question asks when it starts or ends:
# «متى تبدأ الدراسة» and «متى نهاية الدراسة» are dates, and «متى أقدر أؤجل
# الدراسة؟» is a deferral rule, which is why «الدراسة» is not a date word on its own.
_STUDY_TOPIC = re.compile(r"(?:ال)?دراس[هة]")
_STUDY_WHEN = re.compile(
    r"يبدا|تبدا|يبتدي|تبتدي|بداي[هة]|ينتهي|تنتهي|نهاي[هة]"
)

# What a question says when it asks about the next academic year: «السنة الجاية»,
# «السنة القادمة» and «العام الجاي» are the next year, never the next term of this one.
# The questions arrive as typed, so both spellings of the final letter are accepted:
# «السنة الجاية» carries ة where «السنه الجايه» carries ه.
_NEXT_YEAR = re.compile(
    r"(?:ال)?سن(?:ه|ة)\s+(?:ال)?(?:جاي(?:ه|ة)|قادم(?:ه|ة)|جديد(?:ه|ة))"
    r"|(?:ال)?عام\s+(?:ال)?(?:جاي|قادم|جديد)"
    r"|next\s+(?:academic\s+)?year"
)

# What a question says when it asks about tomorrow: «بكرة» and «غدا» are the day after
# today, which is a date of its own.
_TOMORROW = re.compile(r"بكره|بكرة|غدا(?!ء)|tomorrow")

# Friday and Saturday are the weekend, which is the two days a student has no work.
FRIDAY = 4
SATURDAY = 5

# What a question about the final exams asks.
_FINALS_QUESTION = re.compile(
    r"(?:ال)?اختبارات\s*(?:ال)?نهائي[هة]|فاينل|final\s*exams?|\bfinals?\b"
)

# What a row's label says when it is the final exams, so the row is found from its own
# label rather than from its position in the table.
_FINALS_LABEL = _FINALS_QUESTION

# What a row's label says when the row is a break.
_BREAKS = re.compile(
    r"(?:ال)?اجاز[هة]|(?:ال)?عطل[هة]|\bholidays?\b|\bbreaks?\b"
)

# What a question asks for a date the table does not carry: the add and drop period
# and any other deadline are not rows of it.
_NOT_IN_TABLE = re.compile(
    r"(?:ال)?حذف|(?:ال)?اضاف[هة]|اخر\s*موعد|last\s*day"
)

# The three terms the table names, as a question names them: «الفصل الدراسي
# الأول» is «الفصل الأول» and «الترم الأول», and «الصيفي» is «الصيف».
_TERM_KEYS = frozenset({"اول", "ثاني", "صيفي"})

# What a term question asks for: «متى يبدأ الفصل الثاني» is the term's first row,
# and «متى ينتهي الفصل الأول» is its last one.
_TERM_ENDS = re.compile(r"ينتهي|تنتهي|نهاي[هة]|يخلص|تخلص")

# Everything that is not a letter or a digit: a label's parentheses and commas carry no
# meaning, so they are dropped before two labels are compared.
_NOT_A_LETTER = re.compile(r"[^0-9\u0621-\u064aa-z]+")


class CalendarError(ValueError):
    """A calendar table that is absent, unreadable, or not fit to answer from."""


@dataclass(frozen=True)
class CalendarEvent:
    """One dated row: its label, its term, and its date in both calendars."""

    label: str
    start: date
    end: date
    start_hijri: date
    end_hijri: date
    term: str = ""

    def days_from(self, today: date) -> int:
        """The whole days from `today` until this row's event, negative once past."""
        return (self.start - today).days


@dataclass(frozen=True)
class Calendar:
    """The academic calendar, as parsed from the page."""

    source_url: str
    year: str = ""
    title: str = ""
    fetched_at: str = ""
    source_sha256: str = ""
    events: tuple[CalendarEvent, ...] = ()


@dataclass(frozen=True)
class CalendarAnswer:
    """One answer from the calendar: its text and the page it cites."""

    text: str
    citation_title: str
    citation_url: str


# One implementation of the Arabic agreement rules, shared with the plan answers.
arabic_count = plans_answer.arabic_count
normalise = plans_answer.normalise
strip_article = plans_answer.strip_article


@lru_cache
def riyadh_zone() -> tzinfo:
    """The Asia/Riyadh zone, from the tz database when the host has one.

    A Windows host without the tzdata package has no zone database at all, and the
    kingdom has had no daylight saving since 1970, so a fixed UTC+3 is the same offset
    as the zone's on every day of the year.
    """
    try:
        return ZoneInfo(RIYADH)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=3))


def today_in_riyadh() -> date:
    """Today in Riyadh, which is the day every calendar answer is counted from."""
    return datetime.now(riyadh_zone()).date()


def is_calendar_question(message: str) -> bool:
    """Whether a question is about the calendar at all: the route's own test.

    A date word with no calendar word is no date question — «متى» alone is the plan and the
    regulation questions' word too — and a calendar word with no date word is a question about
    a rule, such as «ما مدة إجازة الوضع», rather than about a date. A bare
    «الدراسة» is a rule's word too: it is a date only beside a word that asks when it
    starts or ends.
    """
    text = normalise(message)

    if _CALENDAR_QUESTION.search(text) is not None:
        return True

    return _DATE_ASKING.search(text) is not None and (
        _CALENDAR_TOPIC.search(text) is not None
        or _TERM_TOPIC.search(text) is not None
        or (
            _STUDY_TOPIC.search(text) is not None
            and _STUDY_WHEN.search(text) is not None
        )
    )


def is_break(event: CalendarEvent) -> bool:
    """Whether a row is a break: its own label says إجازة or عطلة."""
    return _BREAKS.search(normalise(event.label)) is not None


def names_the_finals(event: CalendarEvent) -> bool:
    """Whether a row's own label names the final exams."""
    return _FINALS_LABEL.search(normalise(event.label)) is not None


def _words(text: str) -> list[str]:
    """The letter-and-digit words of a text, in order, without its punctuation."""
    return [
        word
        for word in (
            _NOT_A_LETTER.sub("", part) for part in normalise(text).split()
        )
        if word
    ]


def _word_key(word: str) -> str:
    """One word as it is compared: no article or preposition, and the table's own word.

    «للفصل» is «فصل», and «الترم» is «فصل» too: the article and the preposition a
    word carries are taken off, and the two words a student and the table use for one
    thing are one word here.
    """
    bare = word
    for prefix in _PREFIXES:
        if bare.startswith(prefix) and len(bare) > len(prefix) + 2:
            bare = bare[len(prefix) :]
            break

    return _SYNONYMS.get(bare, bare)


def _keys(text: str) -> set[str]:
    """The words of a text that can name an event: no article, three letters or more."""
    keys = set()
    for word in _words(text):
        key = _word_key(word)
        if len(key) >= MIN_WORD_CHARS and not key.isdigit():
            keys.add(key)

    return keys


def _phrase_words(text: str) -> list[str]:
    """A question's own words in order, without the words it asks with."""
    return [word for word in _words(text) if _word_key(word) not in _ASKING]


def _label_key(label: str) -> str:
    """One label as it is compared: no article, no punctuation, one space."""
    return " ".join(_word_key(word) for word in _words(label))


def events_named(table: Calendar, text: str) -> list[CalendarEvent]:
    """The rows a question names, by the words only those rows carry.

    «إجازة عيد الفطر» names one row by «عيد» and «فطر», because «إجازة» is a word
    every break shares. «بداية الدراسة» names no row on its own words, so it names the
    rows whose label begins with it, and the caller takes the next of them: a question
    about when study starts asks for the next time it starts, not the last.
    """
    asked = _keys(text) - _GENERIC - _ASKING
    scored: list[tuple[int, CalendarEvent]] = []

    for event in table.events:
        shared = (_keys(event.label) - _GENERIC) & asked

        if shared:
            scored.append((len(shared), event))

    if scored:
        best = max(score for score, _ in scored)
        return [event for score, event in scored if score == best]

    phrase = " ".join(_phrase_words(text))
    if not phrase:
        return []

    return [
        event for event in table.events if _label_key(event.label).startswith(phrase)
    ]


def next_event(
    table: Calendar, *, today: date | None = None, breaks_only: bool = False
) -> CalendarEvent | None:
    """The next row whose start is after today, or None when the table has none.

    The row of today is not the next row: «after today» is strict, so a question asked
    on the day of a break answers the next one rather than the one that has begun.
    """
    day = today if today is not None else today_in_riyadh()
    upcoming = [
        event
        for event in table.events
        if event.start > day and (not breaks_only or is_break(event))
    ]

    return min(upcoming, key=lambda event: event.start, default=None)


def next_break(
    table: Calendar, *, today: date | None = None
) -> CalendarEvent | None:
    """The next break after today, or None when the table carries none."""
    return next_event(table, today=today, breaks_only=True)


def finals_event(
    table: Calendar, *, today: date | None = None
) -> CalendarEvent | None:
    """The next row whose label names the final exams, or None when there is none.

    The row of today counts: on the first day of the exams the answer is that they
    start today, and the days left are none.
    """
    day = today if today is not None else today_in_riyadh()
    upcoming = [
        event
        for event in table.events
        if names_the_finals(event) and event.start >= day
    ]

    return min(upcoming, key=lambda event: event.start, default=None)


def _years(text: str) -> tuple[int, ...]:
    """The four-digit years a text carries: «2027 / 2028» is (2027, 2028)."""
    return tuple(int(part) for part in re.findall(r"[0-9]{4}", text))


def next_year_event(
    table: Calendar, *, today: date | None = None
) -> CalendarEvent | None:
    """The row naming an academic year after the calendar's own, or None.

    The table carries next year's first day as a row of its own, whose term names
    2027 / 2028 where the calendar's year is 2026-2027. A question about the next
    year is answered from that row and never from this year's rows, so it is never
    answered with a term that has already begun. The row of today counts, and the
    earliest such row answers when none is still ahead.
    """
    day = today if today is not None else today_in_riyadh()
    own = _years(table.year)
    if not own:
        return None

    later = [
        event
        for event in table.events
        if (named := _years(event.term) or _years(event.label))
        and min(named) > own[0]
    ]
    if not later:
        return None

    upcoming = [event for event in later if event.start >= day]

    return (
        min(upcoming, key=lambda event: event.start)
        if upcoming
        else min(later, key=lambda event: event.start)
    )


def tomorrow_text(table: Calendar, day: date) -> str:
    """Whether tomorrow is a working day, in one paragraph, from the table alone.

    Tomorrow is the weekend when it falls on a Friday or a Saturday, a break when the
    table carries one that covers it, and otherwise a working day unless the university
    announces one. The table is all that is said here, and no model is asked.
    """
    tomorrow = day + timedelta(days=1)
    when = date_text(tomorrow)

    if tomorrow.weekday() in (FRIDAY, SATURDAY):
        return f"بكرة {when}: الويكند، وما فيه دوام."

    inside = [
        event for event in table.events if event.start <= tomorrow <= event.end
    ]
    breaks = [event for event in inside if is_break(event)]

    if breaks:
        return f"بكرة {when}: إجازة «{breaks[0].label}»."

    return (
        f"بكرة {when}: الجدول ما فيه إجازة على هالتاريخ، "
        "فاليوم دوام إلا إذا أعلنت الجامعة غير ذلك."
    )


def named_event(
    table: Calendar, text: str, *, today: date | None = None
) -> CalendarEvent | None:
    """The row a question names, the next one of them when several answer it.

    A row that has already passed is the answer too, because the table carries its
    date: the answer says how long ago it was rather than pretending it is ahead.
    """
    day = today if today is not None else today_in_riyadh()
    candidates = events_named(table, text)

    if not candidates:
        return None

    upcoming = [event for event in candidates if event.start >= day]

    if upcoming:
        return min(upcoming, key=lambda event: event.start)

    return max(candidates, key=lambda event: event.start)


def term_key(text: str) -> str | None:
    """The term a text names, or None when it names none.

    «الفصل الدراسي الأول», «الفصل الأول» and «الترم الأول» are one term, and
    «الصيفي» is the summer term. A term's row in the table carries its term, so the
    rows of the term are the rows whose own term names it.
    """
    return next((key for key in _keys(text) if key in _TERM_KEYS), None)


def term_event(table: Calendar, text: str) -> CalendarEvent | None:
    """The row a term question asks for: the term's first row or its last one.

    «متى يبدأ الفصل الثاني» is when the term's study begins, and «متى ينتهي
    الفصل الأول» is its last dated row, which is the break that follows it. A
    question that names no term is None, and so is a table with no row of it.
    """
    key = term_key(text)

    if key is None:
        return None

    rows = [event for event in table.events if term_key(event.term) == key]

    if not rows:
        return None

    if _TERM_ENDS.search(normalise(text)) is not None:
        return max(rows, key=lambda event: event.start)

    return min(rows, key=lambda event: event.start)


def days_left(
    table: Calendar,
    event: CalendarEvent | str | None = None,
    *,
    today: date | None = None,
) -> int | None:
    """The whole days from today until an event, or None when there is no such row.

    With no event, the count is to the next row of the table. A row that has passed
    counts negative, which is what a past date's answer says.
    """
    day = today if today is not None else today_in_riyadh()

    if event is None:
        found = next_event(table, today=day)
    elif isinstance(event, CalendarEvent):
        found = event
    else:
        found = named_event(table, str(event), today=day)

    return None if found is None else found.days_from(day)


def date_text(day: date) -> str:
    """One Gregorian date, the way the calendar's page writes it."""
    return (
        f"{WEEKDAYS[day.weekday()]} {day.day} "
        f"{GREGORIAN_MONTHS[day.month - 1]} {day.year}م"
    )


def hijri_text(day: date) -> str:
    """One Hijri date, the way the calendar's page writes it."""
    return f"{day.day} {HIJRI_MONTHS[day.month - 1]} {day.year}هـ"


def citation_title(table: Calendar) -> str:
    """The calendar's own name and year, which an answer is cited against."""
    title = (table.title or "التقويم الجامعي").strip()
    year = table.year.strip()

    return f"{title} {year}م" if year else title


def load(path: Path = DEFAULT) -> Calendar:
    """Load the parsed calendar.

    Raises FileNotFoundError when the page has not been fetched yet, and
    CalendarError when the table cannot be cited, carries no events, or carries an
    event whose start is after its end.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found; run fetch_calendar.py")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CalendarError(f"{path} is not readable JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise CalendarError(f"{path} does not hold a calendar object")

    if not str(data.get("source_url") or "").strip():
        raise CalendarError(
            f"{path} has no source_url, so an answer from it cannot be cited"
        )

    raw_events = data.get("events")
    if not isinstance(raw_events, list) or not raw_events:
        raise CalendarError(f"{path} has no events")

    return Calendar(
        source_url=str(data["source_url"]),
        year=str(data.get("year") or ""),
        title=str(data.get("title") or ""),
        fetched_at=str(data.get("fetched_at") or ""),
        source_sha256=str(data.get("source_sha256") or ""),
        events=tuple(_event_from_json(event) for event in raw_events),
    )


def _date(value: object, *, label: str) -> date:
    """One ISO date of a row, or a CalendarError naming the row."""
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise CalendarError(
            f"{label}: {value!r} is not an ISO date ({exc})"
        ) from None


def _event_from_json(data: object) -> CalendarEvent:
    """One row of the table, its four dates as dates."""
    if not isinstance(data, dict):
        raise CalendarError(f"an event is not an object: {data!r}")

    label = str(data.get("label") or "").strip()
    if not label:
        raise CalendarError("an event has no label")

    try:
        start = _date(data["start"], label=label)
        end = _date(data["end"], label=label)
        start_hijri = _date(data["start_hijri"], label=label)
        end_hijri = _date(data["end_hijri"], label=label)
    except KeyError as exc:
        raise CalendarError(f"{label} has no date {exc}") from None

    if start > end:
        raise CalendarError(
            f"{label} starts {start.isoformat()} and ends {end.isoformat()}, "
            "which is before its start"
        )

    return CalendarEvent(
        label=label,
        start=start,
        end=end,
        start_hijri=start_hijri,
        end_hijri=end_hijri,
        term=str(data.get("term") or ""),
    )


def _answer(table: Calendar, text: str) -> CalendarAnswer:
    """One answer from the table, cited against the page it came from."""
    return CalendarAnswer(
        text=text,
        citation_title=citation_title(table),
        citation_url=table.source_url,
    )


def _fallback(table: Calendar) -> CalendarAnswer:
    """The fixed sentence for a date the table does not carry, cited against it."""
    return _answer(table, NOT_IN_TABLE)


def _label_line(event: CalendarEvent) -> str:
    """The event's own label in formal Arabic, and the term it falls in."""
    label = f"«{event.label}»"

    return f"{label} — {event.term}." if event.term else f"{label}."


def _when_line(event: CalendarEvent) -> str:
    """When the event is, in both calendars."""
    return f"الموعد: {date_text(event.start)} ({hijri_text(event.start_hijri)})."


def _days_sentence(event: CalendarEvent, day: date) -> str:
    """How many days are between today and the event, in the Arabic agreement forms."""
    days = event.days_from(day)

    if days == 0:
        return "الموعد اليوم."

    if days < 0:
        return f"مضى {arabic_count(-days, *DAYS)}."

    return f"باقي {arabic_count(days, *DAYS)}."


def _next_text(event: CalendarEvent, day: date, kind: str) -> str:
    """The next break, or the next row of any kind, with its date and days left."""
    return "\n".join(
        [
            f"أقرب {kind} في التقويم: " + _label_line(event),
            _when_line(event),
            _days_sentence(event, day),
        ]
    )


def _finals_text(event: CalendarEvent, day: date) -> str:
    """When the final exams start, and the days left."""
    first = (
        f"الاختبارات النهائية — {event.term}:"
        if event.term
        else "الاختبارات النهائية:"
    )

    return "\n".join(
        [
            first,
            f"تبدأ {date_text(event.start)} ({hijri_text(event.start_hijri)}).",
            _days_sentence(event, day),
        ]
    )


def _event_text(event: CalendarEvent, day: date) -> str:
    """One event the question names, its date and the days left."""
    return "\n".join(
        [_label_line(event), _when_line(event), _days_sentence(event, day)]
    )


def answer_calendar_question(
    message: str,
    *,
    path: Path = DEFAULT,
    today: date | None = None,
) -> CalendarAnswer | None:
    """The answer for one question, or None when it names no date at all.

    No model is called: the table holds every date the answer states, so the text is
    built here. A question that names a date the table does not carry answers the fixed
    sentence rather than a guess, and a question this module does not recognise answers
    None, so the caller falls through to the regulation path.
    """
    if not is_calendar_question(message):
        return None

    text = normalise(message)
    table = load(path)
    day = today if today is not None else today_in_riyadh()

    if _TOMORROW.search(text):
        return _answer(table, tomorrow_text(table, day))

    if _NEXT_YEAR.search(text):
        found = next_year_event(table, today=day)

        return _answer(table, _event_text(found, day)) if found else _fallback(table)

    if _FINALS_QUESTION.search(text):
        found = finals_event(table, today=day)

        return _answer(table, _finals_text(found, day)) if found else _fallback(table)

    if _NOT_IN_TABLE.search(text):
        return _fallback(table)

    term = term_event(table, text)

    if term is not None:
        return _answer(table, _event_text(term, day))

    found = named_event(table, text, today=day)

    if found is not None:
        return _answer(table, _event_text(found, day))

    if _BREAKS.search(text):
        upcoming = next_break(table, today=day)

        return (
            _answer(table, _next_text(upcoming, day, BREAK))
            if upcoming
            else _fallback(table)
        )

    upcoming = next_event(table, today=day)

    if upcoming is None:
        return _fallback(table)

    return _answer(table, _next_text(upcoming, day, EVENT))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Answer one academic calendar question from the calendar "
        "table, with no model call."
    )
    parser.add_argument("--question", required=True, help="the student's question")
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT,
        help=f"the parsed calendar (default: {DEFAULT})",
    )
    parser.add_argument(
        "--today",
        help="count from this day (YYYY-MM-DD) instead of today in Riyadh",
    )
    args = parser.parse_args(argv)

    # An event label is Arabic: do not let a redirected stdout on Windows turn that
    # into a UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        today = date.fromisoformat(args.today) if args.today else None
    except ValueError as exc:
        print(f"error: --today is not a date ({exc})", file=sys.stderr)
        return 2

    try:
        result = answer_calendar_question(
            args.question, path=args.path, today=today
        )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if result is None:
        print("no answer from the calendar table", file=sys.stderr)
        return 2

    print(result.text)
    print(f"\nالمصدر: {result.citation_title} — {result.citation_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
