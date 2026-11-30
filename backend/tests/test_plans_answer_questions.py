"""The six questions a student asked that the plan answer got wrong, and the wording rules.

Each test here reproduces one of them: an ordinal level read as no level at all, a title the
source mangled, a training course whose gate is not in the table, a programme total, the elective
pools, and a course code named with no programme. Two more cover the wording: the Arabic number
agreement, and the source note being one line.

The shipped CSV set is git-ignored, so the tests that need it are skipped on a fresh clone; every
mechanism is also covered by a fixture written to tmp_path.
"""

import pytest

import plans
import plans_answer

META_HEADER = "program_id,title,authority,source_label,edition,total_credits,track"
PLAN_HEADER = "level,code,title,credits,prerequisites,kind"
POOL_HEADER = "program_id,pool,pool_credits,code,title,credits,prerequisites,kind"
DETAIL_HEADER = (
    "program_id,code,min_completed_hours,corequisites,"
    "lecture_hours,lab_hours,tutorial_hours"
)

SHIPPED = plans.DEFAULT_INCOMING_DIR / "plans-meta.csv"
shipped = pytest.mark.skipif(not SHIPPED.exists(), reason="the plan CSVs are not present")


def _write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def write_plans(directory, *, meta, plans_rows, pools=(), details=()):
    """A whole CSV set: several programmes, their rows, their pools and their details."""
    _write_csv(directory / "plans-meta.csv", META_HEADER, list(meta))
    for program, rows in plans_rows.items():
        _write_csv(directory / f"{program}.csv", PLAN_HEADER, list(rows))
    _write_csv(directory / "elective-pools.csv", POOL_HEADER, list(pools))
    _write_csv(directory / "course-details.csv", DETAIL_HEADER, list(details))
    return directory


SAD_LABEL = "مبادرة صاد — الخطة الشاملة 1445هـ"
SWE_META = f"swe,هندسة البرمجيات,sad,{SAD_LABEL},1445,46,"
IS_META = f"is,نظم المعلومات,sad,{SAD_LABEL},1445,46,"
# CE balances in the fixture: 60 = 32 common first year + 21 elective + 7 hours of rows.
CE_META = f"ce,هندسة الحاسب,sad,{SAD_LABEL},1445,60,"

# SWE: a project whose title the source mangled (no space, stray parentheses), a gated
# training course, and a level of four courses so the plural can be checked.
SWE_ROWS = [
    "3,عال 111,برمجة حاسبات (1),4,تقن 101,required",
    "4,هاب 496,مشروعتخرج)1(,3,هاب 321,required",
    "4,هاب 321,تصميم وعمارة البرمجيات,3,هاب 211,required",
    "4,عال 113,برمجة حاسبات (2),4,عال 111,required",
    "4,ريض 244,الجبر الخطي,3,ريض 106,required",
    "5,عال 212,تراكيب البيانات,3,عال 113,required",
]

# نظم المعلومات writes its field training «التدريب العملي», and its table carries no hours gate
# for it — exactly the case a wrong answer would claim a gate for.
IS_ROWS = [
    "6,نال 230,أسس قواعد البيانات,3,ريض 151,required",
    "6,نال 351,إدارة مشاريع نظم المعلومات,3,نال 240,required",
    "6,نال 479,التدريب العملي,1,نال 351;نال 230,required",
    "7,نال 498,مشروع تخرج (1),3,نال 340,required",
]

CE_ROWS = [
    "3,هال 111,مقدمة في هندسة الحاسب,4,,required",
    "4,هال 492,مشروع تخرج (1),3,,required",
]

SWE_POOLS = [
    "swe,متطلبات الجامعة,4,سلم 100,دراسات في السيرة النبوية,2,,university",
    "swe,متطلبات القسم,9,عال 215,البرمجة الإجرائية بلغة C,3,عال 111,department",
]

CE_POOLS = ["ce,متطلبات تقنية,21,هال 400,مقرر اختياري,3,,elective"]

SWE_DETAILS = ["swe,هاب 496,95,,3,0,0"]


@pytest.fixture
def incoming(tmp_path):
    return write_plans(
        tmp_path / "incoming",
        meta=[SWE_META, IS_META, CE_META],
        plans_rows={"swe": SWE_ROWS, "is": IS_ROWS, "ce": CE_ROWS},
        pools=[*SWE_POOLS, *CE_POOLS],
        details=SWE_DETAILS,
    )


def answer(message, program, directory):
    return plans_answer.answer_plan_question(
        message, program, plans_dir_or_incoming=directory
    )


# --- 1. an ordinal level ---------------------------------------------------


@shipped
def test_the_ordinal_level_question_answers_that_level():
    """«المستوى الخامس» is level 5, and a question naming a level never gets the overview."""
    result = plans_answer.answer_plan_question(
        "وش مواد المستوى الخامس في علوم الحاسب", "cs"
    )

    assert result is not None
    assert "مستوى 5" in result.text
    for code in ("عال 212", "عال 215", "عال 281", "عال 304", "عال 380"):
        assert code in result.text, f"level 5's {code} is missing"
    # The overview lists every level, so a level 6 line would mean the wrong answer.
    assert "مستوى 6" not in result.text


def test_an_ordinal_level_is_the_same_request_as_a_digit_and_as_english(incoming):
    ordinal = answer("وش مواد المستوى الرابع في هندسة البرمجيات", "swe", incoming)
    digit = answer("وش مواد مستوى 4 في هندسة البرمجيات", "swe", incoming)
    english = answer("what is in level 4", "swe", incoming)

    assert ordinal is not None and digit is not None and english is not None
    assert ordinal.text == digit.text == english.text
    assert "هاب 496" in ordinal.text


def test_the_ordinal_map_covers_the_first_through_the_tenth():
    assert plans_answer.ORDINALS == {
        "اول": 1,
        "ثاني": 2,
        "ثالث": 3,
        "رابع": 4,
        "خامس": 5,
        "سادس": 6,
        "سابع": 7,
        "ثامن": 8,
        "تاسع": 9,
        "عاشر": 10,
    }


@pytest.mark.parametrize("ordinal", ["الخامس", "خامس"])
def test_an_ordinal_level_with_or_without_the_article_is_read(incoming, ordinal):
    assert plans_answer.level_number(f"وش مواد المستوى {ordinal}") == 5
    assert plans_answer.level_number(f"وش مواد مستوى {ordinal}") == 5


def test_an_ordinal_level_the_plan_does_not_hold_answers_nothing(incoming):
    """A level the table does not carry falls through; it never becomes the overview."""
    assert answer("وش مواد المستوى العاشر في هندسة البرمجيات", "swe", incoming) is None


# --- 2. a title the source mangled ----------------------------------------


@shipped
def test_the_mangled_title_question_answers_the_course():
    """«مشروع التخرج 1» finds «مشروعتخرج)1(», and answers with that course's own row."""
    result = plans_answer.answer_plan_question(
        "وش متطلب مشروع التخرج 1 في هندسة البرمجيات", "swe"
    )

    assert result is not None
    assert "هاب 496" in result.text
    assert "هاب 321" in result.text


def test_a_title_matches_without_spaces_articles_or_parentheses(incoming):
    result = answer("وش متطلب مشروع التخرج 1 في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "هاب 496" in result.text


def test_the_title_key_drops_spaces_articles_and_punctuation():
    assert plans_answer.title_key("مشروع تخرج (1)") == "مشروعتخرج1"
    assert plans_answer.title_key("مشروعتخرج)1(") == "مشروعتخرج1"
    assert plans_answer.title_key("مشروع التخرج 1") == "مشروعتخرج1"


def test_two_courses_with_one_key_answer_nothing(tmp_path):
    """A key that names two courses is no match: picking one would answer the wrong course."""
    directory = write_plans(
        tmp_path / "incoming",
        meta=[SWE_META],
        plans_rows={
            "swe": [
                "3,عال 111,مقدمة في الحوسبة,3,,required",
                "3,عال 112,مقدمة في الحوسبة,3,,required",
            ]
        },
    )

    assert answer("وش متطلب مقدمة في الحوسبة في هندسة البرمجيات", "swe", directory) is None
    assert answer("وش مقدمة في الحوسبة في هندسة البرمجيات", "swe", directory) is None


# --- 3. a training course with no hours gate in the table ------------------


@shipped
def test_the_registration_question_answers_the_training_course():
    """«التدريب الميداني» finds نظم المعلومات's «التدريب العملي», and no gate is claimed."""
    result = plans_answer.answer_plan_question(
        "متى اقدر اسجل التدريب الميداني في نظم المعلومات", "is"
    )

    assert result is not None
    assert "نال 479" in result.text
    assert "مستوى 6" in result.text
    assert "آخر فصل أو في الصيف" in result.text
    # The table records no hours gate for this course, so the answer must not claim one.
    assert "يحتاج" not in result.text


def test_a_training_course_with_no_gate_says_so(incoming):
    result = answer("متى اقدر اسجل التدريب الميداني في نظم المعلومات", "is", incoming)

    assert result is not None
    assert "نال 479" in result.text
    assert "يحتاج" not in result.text
    assert "ساعات مكتملة" in result.text


def test_a_gated_course_answers_with_its_hours_gate(incoming):
    result = answer("وش متطلب هاب 496 في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "95" in result.text
    assert "اقتراح" in result.text
    assert "آخر فصل أو في الصيف" in result.text


# --- 4. the programme total ----------------------------------------------


@shipped
def test_the_programme_total_question_shows_the_split():
    """CE is 160 = 32 common first year + 21 elective hours + 107 hours of rows."""
    result = plans_answer.answer_plan_question("كم ساعة تخصص هندسة الحاسب", "ce")

    assert result is not None
    for number in ("160", "32", "21", "107"):
        assert number in result.text, f"the split never states {number}"


def test_the_split_comes_from_the_metadata_the_first_year_and_the_pools(incoming):
    plan = plans.load_csv("ce", incoming)

    result = answer("كم ساعة تخصص هندسة الحاسب", "ce", incoming)

    assert result is not None
    assert plan.total_credits == 60
    assert plan.pool_credits == 21
    assert plan.row_credits == 7
    for number in ("60", "32", "21", "7"):
        assert number in result.text


# --- 5. the elective pools -------------------------------------------------


@shipped
def test_the_electives_question_answers_the_pools():
    """CS: 9 hours inside the department, 3 outside, and the university requirements."""
    result = plans_answer.answer_plan_question("وش المواد الاختيارية في علوم الحاسب", "cs")

    assert result is not None
    assert "متطلبات من داخل القسم" in result.text
    assert "متطلبات من خارج القسم" in result.text
    assert "متطلبات الجامعة" in result.text
    assert "9" in result.text
    assert "3" in result.text
    assert "20" in result.text


def test_the_pools_are_kept_on_the_plan_with_their_courses(incoming):
    plan = plans.load_csv("swe", incoming)

    assert [(pool.name, pool.credits) for pool in plan.pools] == [
        ("متطلبات الجامعة", 4),
        ("متطلبات القسم", 9),
    ]
    department = plan.pools[1]
    assert [course.code for course in department.courses] == ["عال 215"]
    assert department.courses[0].title == "البرمجة الإجرائية بلغة C"
    assert plan.pool_credits == 13


def test_the_electives_answer_lists_each_pools_hours_and_offers_one(incoming):
    """One line per pool: every course of every pool in one message is a wall of text."""
    result = answer("وش المواد الاختيارية في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "13 ساعة" in result.text
    assert "متطلبات الجامعة" in result.text
    assert "متطلبات القسم" in result.text
    # No course is listed until one pool is named.
    assert "سلم 100" not in result.text
    assert "عال 215" not in result.text
    assert "تبي أشوف مقررات مجموعة معينة؟" in result.text


def test_a_plan_with_no_pools_says_so(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=["swe,هندسة البرمجيات,sad,مبادرة صاد,1445,35,"],
        plans_rows={"swe": ["3,عال 111,برمجة حاسبات (1),3,,required"]},
    )

    result = answer("وش المواد الاختيارية في هندسة البرمجيات", "swe", directory)

    assert result is not None
    assert "ما فيه مواد اختيارية" in result.text


# --- 6. a course code with no programme -----------------------------------


@shipped
def test_a_code_one_plan_holds_is_answered_without_a_programme():
    result = plans_answer.answer_plan_question("وش متطلب هاب 496", None)

    assert result is not None
    assert "هاب 496" in result.text
    # The one plan that holds it answers, and the answer names that plan.
    assert "هندسة البرمجيات" in result.text
    assert result.citation_title.startswith("مبادرة صاد")


@shipped
def test_a_code_several_plans_hold_asks_which_programme():
    result = plans_answer.answer_plan_question("وش متطلب عال 111", None)

    assert result is not None
    assert "عال 111" in result.text
    assert "أي تخصص" in result.text
    for title in ("هندسة البرمجيات", "علوم الحاسب", "نظم المعلومات"):
        assert title in result.text, f"the programmes never name {title}"
    # Several plans hold it, so no single plan is cited.
    assert result.citation_title == ""


def test_a_code_one_plan_holds_is_answered(incoming):
    result = answer("وش متطلب هاب 496", None, incoming)

    assert result is not None
    assert "هاب 496" in result.text
    assert result.citation_title.startswith("مبادرة صاد")


def test_a_code_two_plans_hold_asks_which_programme(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=[SWE_META, IS_META],
        plans_rows={
            "swe": ["3,عال 111,برمجة حاسبات (1),4,,required"],
            "is": ["3,عال 111,برمجة حاسبات (1),4,,required"],
        },
    )

    result = answer("وش متطلب عال 111", None, directory)

    assert result is not None
    assert "أي تخصص" in result.text
    assert "هندسة البرمجيات" in result.text
    assert "نظم المعلومات" in result.text
    assert result.citation_title == ""


def test_a_code_no_plan_holds_answers_nothing(incoming):
    """Nothing is invented for a code the tables do not carry."""
    assert answer("وش متطلب عال 999", None, incoming) is None


def test_no_code_and_no_programme_answers_nothing(incoming):
    """No code and no programme is no plan answer: the regulation answer has it."""
    assert answer("كم ساعة يحتاج التخرج", None, incoming) is None


# --- the wording: Arabic number agreement --------------------------------


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (0, "0 مقررات"),
        (1, "مقرر واحد"),
        (2, "مقرران"),
        (3, "3 مقررات"),
        (10, "10 مقررات"),
        (11, "11 مقررًا"),
        (100, "100 مقررًا"),
    ],
)
def test_arabic_count_picks_the_form_at_the_boundaries(count, expected):
    assert (
        plans_answer.arabic_count(count, "مقرر واحد", "مقرران", "مقررات", "مقررًا")
        == expected
    )


def test_a_level_of_four_courses_says_اربع_مقررات(incoming):
    result = answer("وش مواد مستوى 4 في هندسة البرمجيات", "swe", incoming)

    assert result is not None
    assert "4 مقررات" in result.text
    assert "4 مقرر:" not in result.text


def test_a_level_of_two_courses_says_مقرران(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=[CE_META],
        plans_rows={
            "ce": [
                "3,هال 111,مقدمة في هندسة الحاسب,4,,required",
                "3,هال 112,برمجة الحاسب,3,,required",
            ]
        },
        pools=CE_POOLS,
    )

    result = answer("وش مواد مستوى 3 في هندسة الحاسب", "ce", directory)

    assert result is not None
    assert "مقرران" in result.text


def test_one_credit_hour_says_ساعة_واحدة(incoming):
    result = answer("وش متطلب التدريب الميداني في نظم المعلومات", "is", incoming)

    assert result is not None
    assert "ساعة واحدة" in result.text


def test_a_level_of_a_dozen_hours_says_ساعة(tmp_path):
    """Eleven and above take the singular again: «12 ساعة», never «12 ساعات»."""
    directory = write_plans(
        tmp_path / "incoming",
        meta=["swe,هندسة البرمجيات,sad,مبادرة صاد,1445,56,"],
        plans_rows={
            "swe": [
                "3,عال 111,برمجة حاسبات (1),4,,required",
                "3,عال 112,برمجة حاسبات (2),4,,required",
                "3,عال 113,برمجة حاسبات (3),4,,required",
            ]
        },
    )

    result = answer("وش الخطة الدراسية لهندسة البرمجيات", "swe", directory)

    assert result is not None
    assert "12 ساعة" in result.text
    assert "12 ساعات" not in result.text


# --- the wording: the source note is one line ------------------------------


def test_the_sad_note_is_one_line_that_names_the_source(incoming):
    plan = plans.load_csv("swe", incoming)

    note = plans_answer.authority_sentence(plan)

    assert "\n" not in note
    assert "؛" not in note
    assert len(note) <= 70
    assert "صاد" in note
    assert "ليست" in note
    assert "الجامعة" in note


def test_the_official_note_is_one_line_too(tmp_path):
    directory = write_plans(
        tmp_path / "incoming",
        meta=["swe,هندسة البرمجيات,official,الخطة الرسمية,1445,35,"],
        plans_rows={"swe": ["3,عال 111,برمجة حاسبات (1),3,,required"]},
    )

    note = plans_answer.authority_sentence(plans.load_csv("swe", directory))

    assert "\n" not in note
    assert len(note) <= 70
    assert "الجامعة" in note
    assert "صاد" not in note
