"""The calendar: a table of dated rows, and the answers built from it in code.

Every date in these answers comes from the table, so the tests write the table
`fetch_calendar.py` produces to `tmp_path` and pin today: no test touches the network, and
none calls a model. What is checked here is what a student must be able to trust — the three
date shapes the design asks for, the days count with the Arabic agreement rules, and the fixed
sentence for a date the table does not carry.
"""

import json
from datetime import date
from pathlib import Path

import pytest

import calendar_answers
import plans_answer

SOURCE_URL = "https://dar.ksu.edu.sa/ar/current"
TITLE = "التقويم الجامعي"
YEAR = "2026-2027"

# The page's rows, both calendars, as `fetch_calendar.py` writes them.
EVENTS = [
    {
        "label": "بداية الدراسة للفصل الدراسي الأول",
        "term": "الفصل الدراسي الأول",
        "start": "2026-08-23",
        "end": "2026-08-23",
        "start_hijri": "1448-03-10",
        "end_hijri": "1448-03-10",
    },
    {
        "label": "بداية إجازة الخريف",
        "term": "الفصل الدراسي الأول",
        "start": "2026-11-22",
        "end": "2026-11-22",
        "start_hijri": "1448-06-12",
        "end_hijri": "1448-06-12",
    },
    {
        "label": "بداية الاختبارات النهائية",
        "term": "الفصل الدراسي الأول",
        "start": "2026-12-13",
        "end": "2026-12-13",
        "start_hijri": "1448-07-04",
        "end_hijri": "1448-07-04",
    },
    {
        "label": "بداية إجازة منتصف العام الدراسي",
        "term": "الفصل الدراسي الأول",
        "start": "2026-12-27",
        "end": "2026-12-27",
        "start_hijri": "1448-07-18",
        "end_hijri": "1448-07-18",
    },
    {
        "label": "بداية الدراسة للفصل الدراسي الثاني",
        "term": "الفصل الدراسي الثاني",
        "start": "2027-01-10",
        "end": "2027-01-10",
        "start_hijri": "1448-08-02",
        "end_hijri": "1448-08-02",
    },
    {
        "label": "بداية إجازة عيد الفطر المبارك",
        "term": "الفصل الدراسي الثاني",
        "start": "2027-02-14",
        "end": "2027-02-14",
        "start_hijri": "1448-09-07",
        "end_hijri": "1448-09-07",
    },
    {
        "label": "بداية الاختبارات النهائية",
        "term": "الفصل الدراسي الثاني",
        "start": "2027-06-06",
        "end": "2027-06-06",
        "start_hijri": "1449-01-01",
        "end_hijri": "1449-01-01",
    },
    {
        "label": "بداية الدراسة للفصل الدراسي الصيفي",
        "term": "الفصل الدراسي الصيفي",
        "start": "2027-06-22",
        "end": "2027-06-22",
        "start_hijri": "1449-01-17",
        "end_hijri": "1449-01-17",
    },
    # Next year's first day, in the table's own fourth table: its term names an
    # academic year after the calendar's own, so a question about the next year is
    # answered from this row and never from the current year's rows.
    {
        "label": "بداية الدراسة للعام الدراسي",
        "term": "العام الدراسي 2027 / 2028 م",
        "start": "2027-08-29",
        "end": "2027-08-29",
        "start_hijri": "1449-03-27",
        "end_hijri": "1449-03-27",
    },
]

# The last day of the first term's mid-year break: the finals of term one are then
# 13 days away, and the next break 27.
TODAY = date(2026, 11, 30)


def write_calendar(
    directory: Path, *, events=None, year: str = YEAR, source_url: str = SOURCE_URL
) -> Path:
    """The parsed calendar, as `fetch_calendar.py` writes it, in `directory`."""
    path = directory / "calendar.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "id": "current",
                "title": TITLE,
                "source_url": source_url,
                "fetched_at": "2026-11-24T00:00:00Z",
                "source_sha256": "0" * 64,
                "year": year,
                "events": EVENTS if events is None else events,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def table(tmp_path):
    return calendar_answers.load(write_calendar(tmp_path))


def ask(message, path, *, today=TODAY):
    return calendar_answers.answer_calendar_question(
        message, path=path, today=today
    )


# --- the loader -------------------------------------------------------------


def test_the_loader_reads_both_calendars_as_dates(tmp_path):
    """A Hijri date as a date is what makes a comparison a date comparison."""
    table = calendar_answers.load(write_calendar(tmp_path))

    assert table.year == YEAR
    assert table.source_url == SOURCE_URL
    assert table.events[0].start == date(2026, 8, 23)
    assert table.events[0].start_hijri == date(1448, 3, 10)
    assert table.events[0].end_hijri == date(1448, 3, 10)
    assert table.events[0].term == "الفصل الدراسي الأول"
    # The second term's finals start after the first term's, in both calendars.
    assert table.events[6].start_hijri > table.events[2].start_hijri


def test_a_calendar_that_was_never_fetched_is_refused(tmp_path):
    with pytest.raises(FileNotFoundError):
        calendar_answers.load(tmp_path / "calendar.json")


def test_a_calendar_with_no_events_is_refused(tmp_path):
    path = write_calendar(tmp_path, events=[])

    with pytest.raises(calendar_answers.CalendarError):
        calendar_answers.load(path)


def test_an_event_that_starts_after_it_ends_is_refused(tmp_path):
    broken = [{**EVENTS[0], "start": "2026-12-27", "end": "2026-12-01"}]
    path = write_calendar(tmp_path, events=broken)

    with pytest.raises(calendar_answers.CalendarError) as error:
        calendar_answers.load(path)

    assert "2026-12-27" in str(error.value)


def test_a_calendar_with_no_source_url_cannot_be_cited(tmp_path):
    path = write_calendar(tmp_path, source_url="")

    with pytest.raises(calendar_answers.CalendarError):
        calendar_answers.load(path)


def test_an_event_with_an_unreadable_date_is_refused(tmp_path):
    broken = [{**EVENTS[0], "start": "23/08/2026"}]
    path = write_calendar(tmp_path, events=broken)

    with pytest.raises(calendar_answers.CalendarError):
        calendar_answers.load(path)


# --- today, and the three shapes --------------------------------------------


def test_today_is_riyadh_today():
    """The default today is Asia/Riyadh's, and it is a date."""
    assert isinstance(calendar_answers.today_in_riyadh(), date)


def test_the_next_break_is_the_next_event_that_is_a_break(table):
    """Today is 30 November, so the break of 22 November is behind us."""
    found = calendar_answers.next_break(table, today=TODAY)

    assert found.label == "بداية إجازة منتصف العام الدراسي"
    assert found.start == date(2026, 12, 27)
    assert calendar_answers.days_left(table, found, today=TODAY) == 27


def test_the_next_event_is_the_next_row_whatever_it_is(table):
    """The next row by date is the finals start, not the break after them.

    Today is 30 November, so the next row is the first term's final exams on 13
    December; the mid-year break on 27 December comes after them. A question that
    asks for a break is `next_break`'s, which skips to the next row that is one.
    """
    found = calendar_answers.next_event(table, today=TODAY)

    assert found.start == date(2026, 12, 13)
    assert found.label == "بداية الاختبارات النهائية"


def test_a_next_event_that_is_today_is_not_the_next_one(table):
    """«after today» is strict: the row of today is not the next row."""
    found = calendar_answers.next_event(table, today=date(2026, 12, 13))

    assert found.start == date(2026, 12, 27)


def test_the_finals_are_the_next_event_whose_label_names_them(table):
    found = calendar_answers.finals_event(table, today=TODAY)

    assert found.label == "بداية الاختبارات النهائية"
    assert found.start == date(2026, 12, 13)
    assert found.term == "الفصل الدراسي الأول"
    assert calendar_answers.days_left(table, found, today=TODAY) == 13


def test_days_left_counts_whole_days_until_an_event_named_by_its_words(table):
    days = calendar_answers.days_left(table, "إجازة عيد الفطر", today=TODAY)

    assert days == 76


def test_days_left_with_no_event_counts_to_the_next_one(table):
    """With no event named, the count is to the next row, which is the finals."""
    assert calendar_answers.days_left(table, today=TODAY) == 13


def test_days_left_names_nothing_when_the_table_holds_no_such_event(table):
    """«إجازة الربيع» is no row of the table: «الصيف» is the summer term's row."""
    assert calendar_answers.days_left(table, "إجازة الربيع", today=TODAY) is None


# --- the answers ------------------------------------------------------------


def test_the_next_holiday_answers_with_its_label_its_date_and_the_days_left(tmp_path):
    result = ask("متى أقرب إجازة؟", write_calendar(tmp_path))

    assert result is not None
    assert result.text == (
        "أقرب إجازة في التقويم: «بداية إجازة منتصف العام الدراسي» — "
        "الفصل الدراسي الأول.\n"
        "الموعد: الأحد 27 ديسمبر 2026م (18 رجب 1448هـ).\n"
        "باقي 27 يومًا."
    )


def test_a_question_about_the_second_term_names_the_second_terms_start(tmp_path):
    """«الترم الثاني» is «الفصل الدراسي الثاني»: a term is a فصل and a ترم."""
    result = ask("متى يبدا الترم الثاني", write_calendar(tmp_path))

    assert result is not None
    assert "«بداية الدراسة للفصل الدراسي الثاني»" in result.text
    assert "10 يناير 2027" in result.text


def test_a_question_about_when_a_term_starts_names_its_first_row(tmp_path):
    """«الفصل الثاني» is «الفصل الدراسي الثاني»: a term is a فصل plus الثاني."""
    result = ask("متى يبدأ الفصل الثاني؟", write_calendar(tmp_path))

    assert result is not None
    assert "«بداية الدراسة للفصل الدراسي الثاني»" in result.text
    assert "10 يناير 2027" in result.text


def test_a_question_about_when_a_term_ends_names_its_last_row(tmp_path):
    """«ينتهي الفصل الأول» is that term's last dated row: the break after it."""
    result = ask("متى ينتهي الفصل الأول", write_calendar(tmp_path))

    assert result is not None
    assert "«بداية إجازة منتصف العام الدراسي»" in result.text
    assert "27 ديسمبر 2026" in result.text


# The three ways a student says «the next academic year»: none of them means the
# next term of the current one, and the table carries that year's own first day.
NEXT_YEAR_QUESTIONS = (
    "متى تبدأ الدراسة السنة الجاية",
    "متى تبدأ الدراسة السنة القادمة",
    "متى بداية الدراسة العام الجاي",
)


@pytest.mark.parametrize("question", NEXT_YEAR_QUESTIONS)
def test_a_question_about_the_next_year_names_that_years_row(question, tmp_path):
    result = ask(question, write_calendar(tmp_path))

    assert result is not None
    assert "«بداية الدراسة للعام الدراسي»" in result.text
    assert "29 أغسطس 2027" in result.text
    assert "العام الدراسي 2027 / 2028 م" in result.text


def test_a_bare_days_left_question_answers_to_the_nearest_row(tmp_path):
    """«كم باقي» with no event named is a days-left question, not a fallback."""
    result = ask("كم باقي", write_calendar(tmp_path))

    assert result is not None
    assert "باقي 13 يومًا." in result.text
    assert "«بداية الاختبارات النهائية»" in result.text


# The three ways a student says «the summer term starts», all of them the row whose
# label names the summer term: «الصيفي» is the table's word and «الصيف» the student's.
SUMMER_QUESTIONS = (
    "متى بداية الصيفي",
    "متى بداية الصيف",
    "متى يبدأ الفصل الصيفي",
)


@pytest.mark.parametrize("question", SUMMER_QUESTIONS)
def test_the_summer_terms_start_is_found_by_its_own_words(question, tmp_path):
    result = ask(question, write_calendar(tmp_path))

    assert result is not None
    assert "«بداية الدراسة للفصل الدراسي الصيفي»" in result.text
    assert "22 يونيو 2027" in result.text


# «بكرة» and «غدا» ask about tomorrow, which is answered from the table in code:
# 2 December is a Wednesday, so tomorrow is a Thursday with no row on it.
TOMORROW_QUESTIONS = ("هل بكرة دوام", "هل غدا دوام", "هل الدوام بكرة")


@pytest.mark.parametrize("question", TOMORROW_QUESTIONS)
def test_a_question_about_tomorrow_answers_from_the_table(question, tmp_path):
    result = ask(question, write_calendar(tmp_path), today=date(2026, 12, 2))

    assert result is not None
    assert "الخميس 3 ديسمبر 2026م" in result.text
    assert "ما فيه إجازة" in result.text
    assert "دوام" in result.text


def test_a_question_about_tomorrow_that_is_the_weekend_says_so(tmp_path):
    """3 December is a Thursday, so tomorrow is a Friday: the weekend, no work."""
    result = ask("هل بكرة دوام", write_calendar(tmp_path), today=date(2026, 12, 3))

    assert result is not None
    assert "الجمعة 4 ديسمبر 2026م" in result.text
    assert "الويكند" in result.text
    assert "ما فيه دوام" in result.text


def test_a_question_about_tomorrow_that_is_a_break_names_the_break(tmp_path):
    """26 December is a Saturday, so tomorrow is the mid-year break's first day."""
    result = ask("هل بكرة دوام", write_calendar(tmp_path), today=date(2026, 12, 26))

    assert result is not None
    assert "الأحد 27 ديسمبر 2026م" in result.text
    assert "«بداية إجازة منتصف العام الدراسي»" in result.text


def test_the_days_left_to_the_finals_answer_with_the_count(tmp_path):
    result = ask("كم باقي على الاختبارات النهائية؟", write_calendar(tmp_path))

    assert result is not None
    assert result.text == (
        "الاختبارات النهائية — الفصل الدراسي الأول:\n"
        "تبدأ الأحد 13 ديسمبر 2026م (4 رجب 1448هـ).\n"
        "باقي 13 يومًا."
    )


def test_the_days_left_with_no_event_names_the_row_it_counts_to(tmp_path):
    """A number alone is not an answer: the row it counts to is named beside it."""
    result = ask("كم باقي على التقويم؟", write_calendar(tmp_path))

    assert result is not None
    assert "باقي 13 يومًا." in result.text
    assert "«بداية الاختبارات النهائية»" in result.text
    assert "13 ديسمبر 2026" in result.text


def test_when_the_finals_start_answers_with_the_event_and_the_days_left(tmp_path):
    result = ask("متى الاختبارات النهائية؟", write_calendar(tmp_path))

    assert result is not None
    assert "بداية الاختبارات النهائية" not in result.text
    assert "13 ديسمبر 2026" in result.text
    assert "باقي 13 يومًا." in result.text


def test_a_question_naming_an_event_answers_that_event(tmp_path):
    result = ask("متى إجازة عيد الفطر؟", write_calendar(tmp_path))

    assert result is not None
    assert "«بداية إجازة عيد الفطر المبارك»" in result.text
    assert "14 فبراير 2027" in result.text
    assert "7 رمضان 1448هـ" in result.text
    assert "باقي 76 يومًا." in result.text


def test_a_question_naming_the_start_of_study_answers_the_next_one(tmp_path):
    """«بداية الدراسة» is a phrase of several rows: the next one after today answers."""
    result = ask("متى بداية الدراسة؟", write_calendar(tmp_path))

    assert result is not None
    assert "«بداية الدراسة للفصل الدراسي الثاني»" in result.text
    assert "10 يناير 2027" in result.text


def test_a_break_that_has_passed_answers_how_long_ago_it_was(tmp_path):
    result = ask(
        "متى إجازة الخريف؟",
        write_calendar(tmp_path),
        today=date(2027, 3, 1),
    )

    assert result is not None
    assert "«بداية إجازة الخريف»" in result.text
    assert "22 نوفمبر 2026" in result.text
    assert "مضى 99 يومًا." in result.text


def test_an_event_that_is_today_says_so(tmp_path):
    result = ask(
        "متى الاختبارات النهائية؟",
        write_calendar(tmp_path),
        today=date(2026, 12, 13),
    )

    assert result is not None
    assert "الموعد اليوم." in result.text


def test_the_days_count_follows_the_arabic_agreement_rules(tmp_path):
    """«يوم واحد», «يومان», «3 أيام» and «11 يومًا», from the same table."""
    path = write_calendar(tmp_path)
    expected = {
        date(2026, 12, 12): "باقي يوم واحد.",
        date(2026, 12, 11): "باقي يومان.",
        date(2026, 12, 10): "باقي 3 أيام.",
        date(2026, 12, 2): "باقي 11 يومًا.",
    }

    for today, sentence in expected.items():
        result = ask("كم باقي على الاختبارات النهائية؟", path, today=today)

        assert result is not None
        assert sentence in result.text, f"{today}: {result.text}"


def test_the_count_is_plans_answer_s_own_function():
    """One implementation of the agreement rules, not a second one."""
    assert calendar_answers.arabic_count is plans_answer.arabic_count


def test_a_date_the_table_does_not_carry_answers_the_fixed_fallback(tmp_path):
    result = ask("متى آخر موعد للحذف والإضافة؟", write_calendar(tmp_path))

    assert result is not None
    assert result.text == calendar_answers.NOT_IN_TABLE
    assert "عمادة القبول والتسجيل" in result.text


def test_the_fallback_is_fixed_whatever_the_question(tmp_path):
    path = write_calendar(tmp_path)

    first = ask("متى آخر موعد للحذف والإضافة؟", path)
    second = ask("متى آخر موعد لسداد الرسوم؟", path)

    assert first.text == second.text == calendar_answers.NOT_IN_TABLE


def test_a_question_the_calendar_does_not_recognise_answers_nothing(tmp_path):
    """No calendar word at all: the caller falls through to the regulation."""
    result = ask("كم المعدل المطلوب عشان أتخرج؟", write_calendar(tmp_path))

    assert result is None


def test_an_answer_cites_the_page_it_came_from(tmp_path):
    result = ask("متى أقرب إجازة؟", write_calendar(tmp_path))

    assert result.citation_title == "التقويم الجامعي 2026-2027م"
    assert result.citation_url == SOURCE_URL


def test_the_fallback_cites_the_page_too(tmp_path):
    result = ask("متى آخر موعد للحذف والإضافة؟", write_calendar(tmp_path))

    assert result.citation_url == SOURCE_URL


def test_a_calendar_that_cannot_be_loaded_is_not_answered(tmp_path):
    """An absent table is an error for the caller to fall back on, not an answer."""
    with pytest.raises(FileNotFoundError):
        ask("متى أقرب إجازة؟", tmp_path / "calendar.json")
