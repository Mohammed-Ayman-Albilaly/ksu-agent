"""The elective answer by group, the course line's hours, and the track a programme needs.

Three of the four changes a student asked for live here: the electives answer lists pools and hours rather
than every course, a course line states its hours in Arabic («3 ساعات», never «3 CH»), and تقنية المعلومات with
no track asks which track instead of falling through. The fourth — a programme name written without ال — is in
`test_intent_plan.py`, because it is the router's.
"""

import pytest

import plans
import plans_answer

from test_plans_answer_questions import write_plans

SHIPPED = plans.DEFAULT_INCOMING_DIR / "plans-meta.csv"
shipped = pytest.mark.skipif(not SHIPPED.exists(), reason="the plan CSVs are not present")

SAD_LABEL = "مبادرة صاد — الخطة الشاملة 1445هـ"

SWE_ROWS = [
    "3,عال 111,برمجة حاسبات (1),4,تقن 101,required",
    "4,هاب 496,مشروعتخرج)1(,3,هاب 321,required",
    "4,هاب 321,تصميم وعمارة البرمجيات,3,هاب 211,required",
    "5,عال 212,تراكيب البيانات,2,عال 113,required",
]

SWE_POOLS = [
    "swe,متطلبات الجامعة,4,سلم 100,دراسات في السيرة النبوية,2,,university",
    "swe,متطلبات القسم,9,عال 215,البرمجة الإجرائية بلغة C,3,عال 111,department",
    "swe,متطلبات علمية,3,فيز 103,فيزياء عامة (1),3,,science",
]

DETAILS = ["swe,هاب 496,95,,3,0,0"]


@pytest.fixture
def incoming(tmp_path):
    return write_plans(
        tmp_path / "incoming",
        meta=[f"swe,هندسة البرمجيات,sad,{SAD_LABEL},1445,46,"],
        plans_rows={"swe": SWE_ROWS},
        pools=SWE_POOLS,
        details=DETAILS,
    )


def answer(message, program, directory):
    return plans_answer.answer_plan_question(
        message, program, plans_dir_or_incoming=directory
    )


# --- 1. the elective answer: groups and hours, one group only when asked ---


@shipped
def test_the_default_electives_answer_lists_pools_and_hours_only():
    """One line per pool: 47 courses in one message is a wall of text on a phone."""
    result = plans_answer.answer_plan_question(
        "وش المواد الاختيارية في علوم الحاسب", "cs"
    )

    assert result is not None
    for name, hours in (
        ("متطلبات الجامعة", "4 ساعات"),
        ("متطلبات من داخل القسم", "9 ساعات"),
        ("متطلبات علمية", "4 ساعات"),
        ("متطلبات من خارج القسم", "3 ساعات"),
    ):
        assert name in result.text, f"the pools never name {name}"
        assert hours in result.text, f"the pools never state {hours}"
    # No course is listed, and the answer offers to show one pool's.
    assert "عال 226" not in result.text
    assert "سلم 100" not in result.text
    assert "تبي أشوف مقررات مجموعة معينة؟" in result.text
    assert len(result.text.splitlines()) <= 8


@shipped
def test_a_pool_the_question_names_answers_with_that_pools_courses_only():
    result = plans_answer.answer_plan_question(
        "وش مقررات متطلبات القسم الاختيارية في علوم الحاسب", "cs"
    )

    assert result is not None
    # The department's own pool: its courses, and its hours, and nothing of another pool.
    assert "عال 226" in result.text
    assert "9 ساعات" in result.text
    assert "سلم 100" not in result.text
    assert "فيز 103" not in result.text
    assert "تبي أشوف مقررات مجموعة معينة؟" not in result.text


@shipped
def test_a_pool_named_after_the_question_phrase_is_answered_too():
    result = plans_answer.answer_plan_question(
        "وش المواد الاختيارية من متطلبات القسم", "cs"
    )

    assert result is not None
    assert "عال 226" in result.text
    assert "سلم 100" not in result.text


@shipped
def test_the_university_pool_is_answered_by_its_own_name():
    result = plans_answer.answer_plan_question(
        "وش مقررات متطلبات الجامعة الاختيارية في علوم الحاسب", "cs"
    )

    assert result is not None
    assert "سلم 100" in result.text
    assert "4 ساعات" in result.text
    assert "عال 226" not in result.text


@shipped
def test_a_pool_name_the_plan_does_not_hold_answers_nothing():
    """A group the table does not carry falls through; no pool is guessed at."""
    assert (
        plans_answer.answer_plan_question(
            "وش مقررات مجموعة الرياضيات الاختيارية في علوم الحاسب", "cs"
        )
        is None
    )


def test_the_default_answer_lists_each_pools_hours_and_offers_to_show_one(incoming):
    result = answer("وش المواد الاختيارية في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "متطلبات الجامعة" in result.text
    assert "متطلبات القسم" in result.text
    assert "4 ساعات" in result.text
    assert "9 ساعات" in result.text
    assert "عال 215" not in result.text
    assert "تبي أشوف مقررات مجموعة معينة؟" in result.text


def test_a_pool_the_fixture_names_answers_with_its_courses(incoming):
    result = answer("وش مقررات متطلبات القسم الاختيارية في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "عال 215" in result.text
    assert "9 ساعات" in result.text
    assert "سلم 100" not in result.text


def test_a_group_the_fixture_does_not_hold_answers_nothing(incoming):
    assert (
        answer("وش مقررات مجموعة الإحصاء الاختيارية في هندسة البرمجيات", "swe", incoming)
        is None
    )


# --- 2. Latin digits, and hours written as a count -------------------------


def test_a_level_line_states_its_hours_as_a_count(incoming):
    result = answer("وش مواد مستوى 3 في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "عال 111  برمجة حاسبات (1)  4 ساعات" in result.text
    assert "CH" not in result.text


def test_a_one_hour_course_line_says_ساعة_واحدة(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=[f"swe,هندسة البرمجيات,sad,{SAD_LABEL},1445,35,"],
        plans_rows={
            "swe": [
                "3,عال 111,برمجة حاسبات (1),1,,required",
                "3,عال 112,مقدمة في الحوسبة,2,,required",
            ]
        },
    )

    result = answer("وش مواد مستوى 3 في هندسة البرمجيات", "swe", directory)

    assert result is not None
    assert "عال 111  برمجة حاسبات (1)  ساعة واحدة" in result.text
    assert "عال 112  مقدمة في الحوسبة  ساعتان" in result.text
    assert "CH" not in result.text


def test_the_level_total_is_a_count_too(incoming):
    """A bare number and a unit label are not a count: two hours are «ساعتان», seven «7 ساعات»."""
    result = answer("وش مواد مستوى 5 في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "المجموع: ساعتان" in result.text


def test_no_answer_shape_writes_ch(incoming):
    """Every shape states its hours as a count, and none of them says «CH»."""
    shapes = (
        answer("وش مواد مستوى 4 في هندسة البرمجيات", "swe", incoming),
        answer("وش متطلب هاب 496 في هندسة البرمجيات", "swe", incoming),
        answer("وش الخطة الدراسية لهندسة البرمجيات", "swe", incoming),
        answer("كم ساعة تخصص هندسة البرمجيات", "swe", incoming),
        answer("وش المواد الاختيارية في هندسة البرمجيات", "swe", incoming),
        answer("وش مقررات متطلبات القسم الاختيارية في هندسة البرمجيات", "swe", incoming),
    )

    for result in shapes:
        assert result is not None
        assert "CH" not in result.text, result.text


# --- 4. تقنية المعلومات with no track asks which track ---------------------


@shipped
def test_the_it_programme_with_no_track_names_its_three_tracks():
    result = plans_answer.answer_track_question("it")

    assert result is not None
    for track in ("الأمن السيبراني", "الشبكات", "علم البيانات"):
        assert track in result.text, f"the answer never names {track}"
    assert "أي مسار" in result.text
    # No plan is chosen yet, so no single plan is cited.
    assert result.citation_title == ""


def test_the_track_answer_reads_the_tracks_from_the_plans(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=[
            "it-cyber,تقنية المعلومات - مسار الأمن السيبراني,sad,مبادرة صاد,1445,127,cyber",
            "it-dsai,تقنية المعلومات - مسار علم البيانات والذكاء الاصطناعي,sad,مبادرة صاد,1445,127,dsai",
        ],
        plans_rows={
            "it-cyber": ["3,تم 210,المبادئ الأساسية لتقنية المعلومات,3,,required"],
            "it-dsai": ["3,تم 210,المبادئ الأساسية لتقنية المعلومات,3,,required"],
        },
    )

    result = plans_answer.answer_track_question("it", plans_dir_or_incoming=directory)

    assert result is not None
    assert "مسار الأمن السيبراني" in result.text
    assert "مسار علم البيانات والذكاء الاصطناعي" in result.text
    assert "مساران" in result.text
    assert result.citation_title == ""


def test_a_programme_with_no_tracks_answers_nothing(incoming):
    assert plans_answer.answer_track_question("swe", plans_dir_or_incoming=incoming) is None
