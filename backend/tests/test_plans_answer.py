"""The plan answer: a level listing and a course question, from the table alone.

Every number in these answers comes from the plan table, so the tests build the CSV set
`plans.load_csv` reads in tmp_path and never touch a model or the network. What is checked
here is what a student must be able to trust: every course of a level, the level's row total,
a course's prerequisites, its co-requisite and its hours gate, the plan's authority, and that
an unknown course or level answers nothing at all.
"""

import inspect

import pytest

import plans_answer

META_HEADER = "program_id,title,authority,source_label,edition,total_credits,track"
PLAN_HEADER = "level,code,title,credits,prerequisites,kind"
POOL_HEADER = "program_id,pool,pool_credits,code,title,credits,prerequisites,kind"
DETAIL_HEADER = (
    "program_id,code,min_completed_hours,corequisites,"
    "lecture_hours,lab_hours,tutorial_hours"
)

# Three levels of one plan. Level 4 carries the course with a co-requisite, level 5 the
# course gated on completed hours.
PLAN_ROWS = [
    "3,عال 111,برمجة حاسبات (1),4,تقن 101,required",
    "3,ريض 151,الرياضيات المحددة,3,,required",
    "4,عال 113,برمجة حاسبات (2),4,عال 111,required",
    "4,هاب 380,هندسة أمن البرمجيات,3,عال 113,required",
    "5,عال 212,تراكيب البيانات,3,عال 113,required",
    "5,هاب 479,التدريب الميداني,2,,required",
]

DETAIL_ROWS = [
    "swe,هاب 380,,عال 113,3,0,1",
    "swe,هاب 479,95,,1,0,0",
]

SAD_LABEL = "مبادرة صاد — الخطة الشاملة 1445هـ"


def _write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def write_incoming(directory, *, authority="sad", source_label=SAD_LABEL):
    """The CSV set one plan is read from: the metadata, the rows, the pools, the details."""
    _write_csv(
        directory / "plans-meta.csv",
        META_HEADER,
        [f"swe,هندسة البرمجيات,{authority},{source_label},1445,46,"],
    )
    _write_csv(directory / "swe.csv", PLAN_HEADER, PLAN_ROWS)
    _write_csv(directory / "elective-pools.csv", POOL_HEADER, [])
    _write_csv(directory / "course-details.csv", DETAIL_HEADER, DETAIL_ROWS)
    return directory


@pytest.fixture
def incoming(tmp_path):
    return write_incoming(tmp_path / "incoming")


def answer(message, incoming, program="swe"):
    return plans_answer.answer_plan_question(
        message, program, plans_dir_or_incoming=incoming
    )


# --- a level listing -------------------------------------------------------


def test_a_level_listing_answers_with_every_course_and_the_row_total(incoming):
    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert result is not None
    for code in ("عال 113", "هاب 380"):
        assert code in result.text, f"level 4's {code} is missing"
    # One line per course, in the table's own shape: code, title, credit hours.
    assert "عال 113  برمجة حاسبات (2)  4 CH" in result.text
    # Level 4's rows carry 4 + 3 hours, and the total is the row total.
    assert "المجموع: 7 ساعة" in result.text
    assert result.citation_url == ""


def test_a_level_listing_answers_in_english_too(incoming):
    result = answer("what is in level 5", incoming, program="swe")

    assert result is not None
    assert "عال 212" in result.text


def test_a_level_the_plan_does_not_hold_answers_nothing(incoming):
    """Level 9 is not in this plan, so the caller falls through to the regulation."""
    assert answer("وش مستوى ٩ في هندسة البرمجيات", incoming) is None


# --- a course question -----------------------------------------------------


def test_a_course_answer_carries_its_prerequisites(incoming):
    result = answer("وش متطلب عال 212 في هندسة البرمجيات", incoming)

    assert result is not None
    assert "عال 212" in result.text
    assert "مستوى 5" in result.text
    assert "عال 113" in result.text


def test_a_course_answer_carries_its_co_requisite(incoming):
    """A co-requisite is taken in the same term, so it is not stated as a prerequisite."""
    result = answer("وش متطلب هاب 380 في هندسة البرمجيات", incoming)

    assert result is not None
    assert "عال 113" in result.text
    assert "المرافقة" in result.text


def test_a_course_answer_carries_the_hours_gate_and_says_the_level_is_a_suggestion(
    incoming,
):
    result = answer("prerequisites for هاب 479", incoming)

    assert result is not None
    assert "95" in result.text
    assert "اقتراح" in result.text


def test_a_course_the_plan_does_not_hold_answers_nothing(incoming):
    """A course the table does not carry is never invented."""
    assert answer("وش متطلب عال 999 في هندسة البرمجيات", incoming) is None


def test_a_question_neither_a_level_nor_a_course_answers_from_the_table(incoming):
    """A question about the plan itself lists the levels the table holds."""
    result = answer("وش الخطة الدراسية لهندسة البرمجيات", incoming)

    assert result is not None
    assert "مستوى 3" in result.text
    assert "مستوى 5" in result.text


# --- the authority is stated, always ---------------------------------------


def test_a_sad_plan_says_it_is_not_the_universitys_own(tmp_path):
    incoming = write_incoming(tmp_path / "incoming", authority="sad")

    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert result is not None
    assert "صاد" in result.text
    assert "ليست" in result.text


def test_an_official_plan_says_that_instead_and_never_names_sad(tmp_path):
    incoming = write_incoming(
        tmp_path / "incoming",
        authority="official",
        source_label="الخطة الدراسية الرسمية",
    )

    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert result is not None
    assert "صاد" not in result.text
    assert "الجامعة" in result.text


# --- the citation ---------------------------------------------------------


def test_the_citation_names_the_plans_own_source_and_no_page(incoming):
    """The table is hand-supplied, so there is no published page to link to."""
    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert result is not None
    assert result.citation_title.startswith(SAD_LABEL)
    assert "1445" in result.citation_title
    assert result.citation_url == ""


def test_the_citation_adds_an_edition_the_label_does_not_carry(tmp_path):
    incoming = write_incoming(
        tmp_path / "incoming", source_label="مبادرة صاد — الخطة الشاملة"
    )

    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert result is not None
    assert result.citation_title == "مبادرة صاد — الخطة الشاملة — 1445"


# --- no model call --------------------------------------------------------


def test_the_answer_takes_no_client_and_no_config():
    """The table holds every number, so the answer is assembled in code."""
    parameters = inspect.signature(plans_answer.answer_plan_question).parameters

    assert "client" not in parameters
    assert "config" not in parameters


def test_the_module_says_a_number_comes_from_the_plan_never_from_a_model():
    docstring = plans_answer.__doc__ or ""

    assert "no model call" in docstring.lower()
    assert "never from a model" in docstring.lower()


# --- the frozen result ----------------------------------------------------


def test_the_answer_is_a_frozen_dataclass(incoming):
    result = answer("وش مستوى ٤ في هندسة البرمجيات", incoming)

    assert isinstance(result, plans_answer.PlanAnswer)
    with pytest.raises(Exception):
        result.text = "something else"
