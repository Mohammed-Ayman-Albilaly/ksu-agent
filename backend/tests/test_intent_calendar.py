"""The calendar route: a date question, and the bare «متى» that is too broad for it.

The route is a regex fast path beside the plan route, and it answers from the calendar table
(`backend/scripts/calendar_answers.py`) instead of the regulation. Two rules are tested here: a question
that names a date the calendar carries takes the route, and a question that carries only «متى» does
not — it would steal the plan and regulation questions, which use the same word.
"""

import pytest

from app import intent

CALENDAR_QUESTIONS = (
    "متى التقويم الجامعي؟",
    "وش التقويم الأكاديمي للعام الحالي",
    "متى إجازة الخريف؟",
    "كم باقي على إجازة منتصف العام؟",
    "كم باقي على الاختبارات النهائية؟",
    "متى الاختبارات النهائية؟",
    "متى بداية الدراسة؟",
    "متى بداية الفصل الدراسي الثاني؟",
    "متى آخر موعد للحذف والإضافة؟",
    "متى إجازة عيد الفطر؟",
    "when is the final exam period?",
    "when does the holiday start?",
    # A term is a فصل and a ترم, so the second term's start is a date question.
    "متى يبدا الترم الثاني",
    # A term is a فصل plus الأول or الثاني or الصيفي: the table's «الفصل الدراسي»
    # is not the only way a student names one.
    "متى يبدأ الفصل الثاني؟",
    "متى ينتهي الفصل الأول",
    # The next academic year is a date question of its own.
    "متى تبدأ الدراسة السنة الجاية",
    "متى تبدأ الدراسة السنة القادمة",
    "متى بداية الدراسة العام الجاي",
    # A bare «كم باقي» asks how many days are left, and names no event.
    "كم باقي",
    # The summer term is «الصيفي» in the table and «الصيف» to a student.
    "متى بداية الصيفي",
    "متى بداية الصيف",
    # The colloquial name for the exam is a topic, not a date word: beside «متى» it
    # asks for a date the table carries.
    "متى الفاينل؟",
    # «بكرة» and «غدا» ask about tomorrow, which is a date too.
    "هل بكرة دوام",
    "هل غدا دوام",
    "هل الدوام بكرة",
)

# Every one of these is a question about something else, and the calendar must not
# answer it: a bare «متى» is the plan and regulation questions' own word.
NOT_CALENDAR = (
    "متى",
    "متى؟",
    "وش مستوى ٤ في هندسة البرمجيات",
    "متى اقدر اسجل التدريب الميداني في نظم المعلومات",
    "كم ساعة تخصص هندسة الحاسب",
    "كم المعدل المطلوب عشان أتخرج؟",
    "متى يُحرم الطالب من الاختبار النهائي؟",
    "كم مدة الفصل الصيفي؟",
    "كيف يتم حساب المعدل؟",
    "ما نسبة الحضور المطلوبة؟",
    "متى معدلي التراكمي؟",
    # A فصل with no term word after it names no term, so it takes no date route.
    "متى يتم فصل الطالب من الجامعة؟",
    # «الدراسة» alone is a rule's word, not a date: this is a deferral question.
    "متى أقدر أؤجل الدراسة؟",
    # The exam is a topic, not a date word: these ask for the rule behind the exam
    # — an alternative exam, an absence, deprivation — and the table holds no rule.
    "اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟",
    "وش يصير لو غبت عن الفاينل بدون عذر؟",
    "هل ينحرم الطالب من الفاينل اذا زاد غيابه؟",
)


@pytest.mark.parametrize("question", CALENDAR_QUESTIONS)
def test_a_date_question_takes_the_calendar_route(question):
    assert intent.detect_calendar_route(question) == intent.CALENDAR


@pytest.mark.parametrize("question", NOT_CALENDAR)
def test_a_question_that_names_no_date_is_not_a_calendar_route(question):
    assert intent.detect_calendar_route(question) is None


def test_the_bare_word_when_is_not_a_calendar_question():
    """«متى» alone would take every plan and regulation question with it."""
    assert intent.detect_calendar_route("متى") is None
    assert intent.detect_calendar_route("when") is None


def test_the_calendar_route_is_named_apart_from_the_plan_routes():
    assert intent.CALENDAR == "calendar"
    assert not intent.CALENDAR.startswith(intent.PLAN_PREFIX)
    assert intent.detect_calendar_route("متى التقويم الجامعي؟") != intent.PLAN_PREFIX


def test_the_classifier_is_never_offered_the_calendar_route():
    """The route is the regex's alone: no model decides it."""
    assert intent.CALENDAR not in intent.ALLOWED_ROUTES
