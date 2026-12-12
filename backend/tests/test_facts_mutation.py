"""Tests added from the mutation run on app/facts.py (docs/mutation-report.md).

Each test pins a boundary or an output field that a surviving mutant changed without any
test failing: an equality at a threshold, the exact keys the answer templates read, the
English fields of the week plan, and the Arabic counted forms.
"""

import dataclasses
from datetime import datetime, timedelta, timezone

import pytest

from app import facts

RIYADH = timezone(timedelta(hours=3))
NOW = datetime(2026, 11, 22, 8, 0, tzinfo=RIYADH)  # a Sunday, 08:00

LIMITS = {
    "absence_limit_percent": facts.Threshold(value=25, article=25),
    "warning_gpa": facts.Threshold(value=2.0, article=13),
    "max_term_load": facts.Threshold(value=20, article=24),
    "max_term_load_exception": facts.Threshold(value=24, article=24),
}


# --- absences: status and "near the limit" at their edges ----------------------------


def _absence(percent):
    data = {"get_absences": {"courses": [
        {"code": "CSC 111", "name": "Programming", "absence_percent": percent}
    ]}}
    return facts.absences_facts(data, LIMITS)


@pytest.mark.parametrize(
    "percent, margin, status, near",
    [
        (24.5, 0.5, "below", True),   # under one point below is still below
        (25, 0.0, "at", True),        # at the limit is near it, not over it
        (25.5, -0.5, "over", False),  # over the limit is no longer "near"
        (20, 5.0, "below", True),     # exactly NEAR_LIMIT_PERCENT away is near
        (19.5, 5.5, "below", False),  # beyond it is not
    ],
)
def test_absence_status_and_near_limit_edges(percent, margin, status, near):
    course = _absence(percent)["courses"][0]
    assert course["margin_percent"] == margin
    assert course["status"] == status
    assert course["near_limit"] is near


def test_absence_margin_is_rounded_to_two_places():
    assert _absence(24.333)["courses"][0]["margin_percent"] == 0.67


def test_absence_entry_keeps_the_course_code_and_name():
    course = _absence(10)["courses"][0]
    assert course["code"] == "CSC 111"
    assert course["name"] == "Programming"
    assert set(course) == {
        "code", "name", "absence_percent", "limit_percent",
        "margin_percent", "status", "near_limit",
    }


def test_absence_at_the_limit_is_not_over():
    assert _absence(25)["any_over"] is False


def test_absence_without_a_limit_leaves_near_limit_empty():
    data = {"get_absences": {"courses": [{"code": "A", "absence_percent": 30}]}}
    result = facts.absences_facts(data, {})
    assert result["courses"][0]["near_limit"] is None
    assert result["reason"] == "not_in_regulation"


# --- academic warning -----------------------------------------------------------------


def test_gpa_equal_to_the_warning_threshold_is_not_below_it():
    data = {"get_gpa": {"cumulative_gpa": "2,00", "scale": 5}}
    result = facts.academic_warning_facts(data, LIMITS)
    assert result["below"] is False
    assert result["threshold_article"] == 13
    assert result["scale"] == 5.0


def test_warning_facts_keys_without_a_threshold():
    result = facts.academic_warning_facts({"get_gpa": {"cumulative_gpa": 3}}, {})
    assert set(result) == {
        "kind", "cumulative_gpa", "scale", "threshold", "threshold_article", "below", "reason",
    }


# --- GPA target -----------------------------------------------------------------------


def test_required_average_equal_to_the_scale_is_possible():
    # 15 earned hours at 4.00, target 4.50 over the next 15 hours needs exactly 5.00.
    data = {"get_gpa": {"cumulative_gpa": 4, "earned_hours": 15, "scale": 5}}
    result = facts.gpa_target_facts(data, LIMITS, "أبغى 4.5")
    by_hours = {entry["next_hours"]: entry for entry in result["required_average"]}
    assert by_hours[15]["required_average"] == 5.0
    assert by_hours[15]["impossible"] is False
    assert result["scale"] == 5.0


def test_target_equal_to_the_scale_is_possible_when_an_average_reaches_it():
    data = {"get_gpa": {"cumulative_gpa": 5, "earned_hours": 30, "scale": 5}}
    assert facts.gpa_target_facts(data, LIMITS, "5")["target_possible"] is True


@pytest.mark.parametrize(
    "gpa_data",
    [
        {"cumulative_gpa": 3.5, "scale": 5},  # hours missing
        {"earned_hours": 30, "scale": 5},     # GPA missing
    ],
)
def test_target_with_either_number_missing_is_data_missing(gpa_data):
    result = facts.gpa_target_facts({"get_gpa": gpa_data}, LIMITS, "4.5")
    assert result["reason"] == "data_missing"
    assert result["required_average"] == []


# --- graduation -------------------------------------------------------------------------


def test_remaining_hours_equal_to_the_exception_need_the_exception():
    assert facts.load_status(24, 20, 24) == "needs_exception"
    assert facts.load_status(20, 20, 24) == "within"
    assert facts.load_status(25, 20, 24) == "over"


def test_graduation_lists_only_courses_typed_mandatory():
    data = {"get_plan_progress": {"remaining_hours": 12, "remaining_courses": [
        {"name": "مشروع تخرج -1", "type": "إجباري"},
        {"name": "مقرر حر", "type": None},
        {"name": "اختياري تخصص", "type": "اختياري"},
    ]}}
    result = facts.graduation_facts(data, LIMITS)
    assert result["mandatory_courses"] == ["مشروع تخرج -1"]
    assert result["max_term_load_article"] == 24


# --- exam conflicts ---------------------------------------------------------------------


def test_undated_exams_are_counted_and_do_not_stop_the_scan():
    data = {"get_final_exams": {"exams": [
        {"name": "A", "date": None},
        {"name": "B", "date": "2026-12-20", "time": "08:00"},
        {"name": "C", "date": None},
        {"name": "D", "date": "2026-12-20", "time": "08:00"},
    ]}}
    result = facts.exam_conflicts_facts(data)
    assert result["undated_count"] == 2
    assert result["conflicts"] == [
        {"date": "2026-12-20", "time": "08:00", "courses": ["B", "D"]}
    ]


# --- config and numbers -----------------------------------------------------------------


def test_threshold_without_an_article_names_the_file(tmp_path):
    path = tmp_path / "reasoning.toml"
    path.write_text("[thresholds.warning_gpa]\nvalue = 2\n", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        facts.load_config(path)
    assert str(error.value) == f"{path}: threshold warning_gpa needs value and article"


def test_thresholds_cannot_be_changed_after_loading():
    with pytest.raises(dataclasses.FrozenInstanceError):
        LIMITS["warning_gpa"].value = 1.0


def test_a_comma_decimal_is_read_as_a_point():
    assert facts.parse_number("4,21") == 4.21
    assert facts.parse_number("٤٫٢١") == 4.21


# --- clock, dates and durations as the answer writes them -------------------------------


@pytest.mark.parametrize(
    "hhmm, arabic, english",
    [
        ("00:15", "12:15 ص", "12:15 AM"),
        ("11:59", "11:59 ص", "11:59 AM"),
        ("12:00", "12:00 م", "12:00 PM"),  # noon is afternoon
        ("10:30:45", "10:30 ص", "10:30 AM"),  # seconds are ignored
        (None, "—", "—"),
    ],
)
def test_clock_text(hhmm, arabic, english):
    assert facts._clock_text(hhmm) == arabic
    assert facts._clock_text(hhmm, "en") == english


def test_first_and_last_weekday_and_month_names():
    monday = datetime(2026, 1, 5).date()
    sunday = datetime(2026, 12, 27).date()
    assert facts._dated_text(monday) == "الاثنين 5 يناير"
    assert facts._dated_text(monday, "en") == "Mon 5 Jan"
    assert facts._dated_text(sunday) == "الأحد 27 ديسمبر"
    assert facts._dated_text(sunday, "en") == "Sun 27 Dec"


@pytest.mark.parametrize(
    "minutes, arabic, english",
    [
        (1, "دقيقة", "1 min"),
        (2, "دقيقتان", "2 min"),
        (45, "45 دقيقة", "45 min"),
        (61, "ساعة ودقيقة", "1 h 1 min"),
        (120, "ساعتان", "2 h"),
        (210, "3 ساعات و30 دقيقة", "3 h 30 min"),
        (11 * 60, "11 ساعة", "11 h"),
    ],
)
def test_duration_text(minutes, arabic, english):
    assert facts._duration_text(minutes) == arabic
    assert facts._duration_text(minutes, "en") == english


# --- week plan --------------------------------------------------------------------------


def _due(hhmm):
    hour, minute = map(int, hhmm.split(":"))
    return NOW.replace(hour=hour, minute=minute)


def test_free_block_of_exactly_thirty_minutes_is_kept():
    assert [block["minutes"] for block in facts._free_blocks([], _due("08:30"))] == [30]
    assert facts._free_blocks([], _due("08:29")) == []


def test_no_free_block_is_suggested_after_the_due_time():
    classes = [{"start": "10:00", "end": "11:30"}, {"start": "13:00", "end": "14:00"}]
    blocks = facts._free_blocks(classes, _due("09:00"))
    assert [(block["from_en"], block["to_en"]) for block in blocks] == [("8:00 AM", "9:00 AM")]
    assert facts._free_blocks(classes, _due("08:00")) == []


def test_a_class_without_times_is_skipped():
    classes = [{"start": None, "end": "09:00"}, {"start": "10:00", "end": None}]
    assert [block["minutes"] for block in facts._free_blocks(classes, _due("09:00"))] == [60]


WEEK = {
    "get_schedule": {"classes": [
        {"code": "MATH 151", "name": "Calculus", "activity": "lecture",
         "days": [1], "start": "12:00", "end": "13:00"},
        {"code": "CSC 111", "name": "Programming", "activity": "lab",
         "days": [1, 3], "start": "10:00", "end": "11:30"},
    ]},
    "get_assignments": {"items": [
        {"title": "Report", "course": "CSC 111", "due_at": "2026-11-22T16:30:00+03:00"},
        {"title": "Quiz", "course": "MATH 151", "due_at": "2026-11-22T08:00:00+03:00"},
        {"title": "Before now", "course": "X", "due_at": "2026-11-22T07:59:00+03:00"},
        {"title": "Next week", "course": "X", "due_at": "2026-11-29T09:00:00+03:00"},
        {"title": "No offset", "course": "Y", "due_at": "2026-11-24T21:05"},
    ]},
}


def test_week_plan_header_in_both_languages():
    result = facts.plan_week_facts(WEEK, NOW)
    assert {key: value for key, value in result.items() if key != "days"} == {
        "kind": "plan_week",
        "from": "الأحد 22 نوفمبر",
        "to": "السبت 28 نوفمبر",
        "from_en": "Sun 22 Nov",
        "to_en": "Sat 28 Nov",
    }


def test_week_plan_first_day_in_full():
    day = facts.plan_week_facts(WEEK, NOW)["days"][0]
    afternoon = {
        "from": "1:00 م", "from_en": "1:00 PM", "to": "4:30 م", "to_en": "4:30 PM",
        "minutes": 210, "duration": "3 ساعات و30 دقيقة", "duration_en": "3 h 30 min",
    }
    assert day == {
        "day": "الأحد",
        "day_en": "Sun",
        "date": "22 نوفمبر",
        "date_en": "22 Nov",
        "classes": [
            {"code": "CSC 111", "name": "Programming", "activity": "lab",
             "start": "10:00 ص", "start_en": "10:00 AM",
             "end": "11:30 ص", "end_en": "11:30 AM"},
            {"code": "MATH 151", "name": "Calculus", "activity": "lecture",
             "start": "12:00 م", "start_en": "12:00 PM",
             "end": "1:00 م", "end_en": "1:00 PM"},
        ],
        "due": [
            # Due the moment the plan is made: included, with no time left to suggest.
            {"title": "Quiz", "course": "MATH 151", "time": "8:00 ص", "time_en": "8:00 AM",
             "free_blocks": []},
            {"title": "Report", "course": "CSC 111", "time": "4:30 م", "time_en": "4:30 PM",
             "free_blocks": [
                 {"from": "8:00 ص", "from_en": "8:00 AM", "to": "10:00 ص", "to_en": "10:00 AM",
                  "minutes": 120, "duration": "ساعتان", "duration_en": "2 h"},
                 {"from": "11:30 ص", "from_en": "11:30 AM", "to": "12:00 م", "to_en": "12:00 PM",
                  "minutes": 30, "duration": "30 دقيقة", "duration_en": "30 min"},
                 afternoon,
             ]},
        ],
    }


def test_week_plan_reads_a_due_time_without_offset_as_riyadh():
    days = facts.plan_week_facts(WEEK, NOW)["days"]
    assert [len(day["due"]) for day in days] == [2, 0, 1, 0, 0, 0, 0]
    assert days[2]["due"][0]["title"] == "No offset"
    assert days[2]["due"][0]["time_en"] == "9:05 PM"


def test_week_plan_puts_a_class_without_a_start_first():
    data = {"get_schedule": {"classes": [
        {"code": "B", "days": [1], "start": "09:00", "end": "10:00"},
        {"code": "A", "days": [1], "start": None, "end": None},
    ]}}
    day = facts.plan_week_facts(data, NOW)["days"][0]
    assert [cls["code"] for cls in day["classes"]] == ["A", "B"]


# --- second round: survivors of the run with the tests above ----------------------------


@pytest.mark.parametrize(
    "value, text",
    [(None, "—"), (15.0, "15"), (11.86, "11.86"), (4.5, "4.5"), (100.0, "100"), (0.0, "0")],
)
def test_format_number(value, text):
    assert facts.format_number(value) == text


def test_every_month_and_weekday_name():
    months_ar = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
                 "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
    months_en = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                 "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for month in range(1, 13):
        date = datetime(2026, month, 1).date()
        assert facts._date_text(date) == f"1 {months_ar[month - 1]}"
        assert facts._date_text(date, "en") == f"1 {months_en[month - 1]}"

    week = facts.plan_week_facts({}, NOW)["days"]  # Sunday to Saturday
    assert [day["day"] for day in week] == [
        "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت",
    ]
    assert [day["day_en"] for day in week] == ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def test_week_plan_includes_the_seventh_day_and_reads_naive_times_as_riyadh():
    data = {"get_assignments": {"items": [
        {"title": "Last day", "due_at": "2026-11-28T23:00:00+03:00"},
        # 08:30 with no offset is Riyadh time, half an hour after NOW, so it is listed.
        {"title": "Naive soon", "due_at": "2026-11-22T08:30"},
    ]}}
    days = facts.plan_week_facts(data, NOW)["days"]
    assert [item["title"] for item in days[6]["due"]] == ["Last day"]
    assert [item["title"] for item in days[0]["due"]] == ["Naive soon"]


def test_sequence_pairs_skip_names_that_are_not_part_of_a_sequence():
    names = ["كيم 104", "مشروع تخرج -1", "مقرر عادي", "مشروع تخرج -2"]
    assert facts.sequence_pairs(names) == [{
        "first": "مشروع تخرج -1",
        "second": "مشروع تخرج -2",
        "note": "may require the first before the second",
    }]


def test_reasoning_config_cannot_be_changed_after_loading():
    config = facts.load_config()
    with pytest.raises(dataclasses.FrozenInstanceError):
        config.thresholds = {}


def test_gpa_target_and_graduation_keys():
    target = facts.gpa_target_facts({"get_gpa": {}}, LIMITS, "no number")
    assert set(target) == {
        "kind", "current_gpa", "earned_hours", "target", "scale",
        "required_average", "target_possible", "reason",
    }
    graduation = facts.graduation_facts({"get_plan_progress": {}}, {})
    assert set(graduation) == {
        "kind", "remaining_hours", "max_term_load", "max_term_load_article",
        "max_term_load_exception", "max_term_load_exception_article", "load_status",
        "mandatory_courses", "sequence_pairs", "reason",
    }


# --- third round ------------------------------------------------------------------------


def test_a_short_gap_between_classes_is_not_a_free_block():
    classes = [{"start": "09:00", "end": "11:30"}, {"start": "11:40", "end": "12:00"}]
    blocks = facts._free_blocks(classes, _due("13:00"))
    assert [(block["from_en"], block["to_en"]) for block in blocks] == [
        ("8:00 AM", "9:00 AM"), ("12:00 PM", "1:00 PM"),
    ]


def test_a_class_without_times_does_not_hide_the_classes_after_it():
    classes = [{"start": None, "end": None}, {"start": "09:00", "end": "12:00"}]
    blocks = facts._free_blocks(classes, _due("13:00"))
    assert [block["minutes"] for block in blocks] == [60, 60]


@pytest.mark.parametrize("minutes, arabic", [(5, "5 دقائق"), (10, "10 دقائق"), (3 * 60, "3 ساعات")])
def test_arabic_plural_counts(minutes, arabic):
    assert facts._duration_text(minutes) == arabic


@pytest.mark.parametrize("value", [None, "", 123, "not a date"])
def test_moment_rejects_what_is_not_a_timestamp(value):
    assert facts._moment(value) is None
