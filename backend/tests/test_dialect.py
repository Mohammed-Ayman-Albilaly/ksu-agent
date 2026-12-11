"""The fixed texts are written in the Saudi dialect the answers use.

Three rules are tested here: the fixed fallback and the verdict templates are dialect for their
explanatory sentences, a template that quotes a regulation article keeps that article's own formal Arabic
and its `(المادة N)` citation, and the numbers a template states do not change.
"""

import pytest

import answer

from test_answer import (
    ARTICLE_24,
    ARTICLE_25,
    absence_facts,
    exam_facts,
    graduation_facts,
    make_result,
    target_facts,
    thresholds,
    warning_facts,
    week_facts,
)

# What the Saudi dialect of these answers is made of: the short, everyday words a student uses.
DIALECT_MARKERS = (
    "باقي",
    "ما فيه",
    "ما لقيت",
    "ما عرفت",
    "ما نقدر",
    "ما أقدر",
    "تقدر",
    "اللي",
    "تبي",
    "عندك",
    "يعني",
    "تحتاج",
    "لسا",
)


def assert_dialect(text: str) -> None:
    found = [marker for marker in DIALECT_MARKERS if marker in text]

    assert found, f"no dialect marker in: {text}"


# --- the fallback ----------------------------------------------------------


def test_the_fallback_is_one_short_paragraph_in_the_dialect():
    text = answer.FALLBACK_ANSWER

    assert_dialect(text)
    assert "\n" not in text
    assert len(text) < 200


def test_the_fallback_says_the_regulation_does_not_carry_the_answer():
    text = answer.FALLBACK_ANSWER

    assert "اللائحة" in text
    assert "جواب" in text
    assert "ما فيها" in text


def test_the_fallback_points_at_the_deanship():
    assert "عمادة القبول والتسجيل" in answer.FALLBACK_ANSWER


@pytest.mark.parametrize(
    "formal",
    [
        "لا تتوفر هذه المعلومة",
        "يرجى التواصل",
        "لائحة الدراسة والاختبارات",
    ],
)
def test_the_fallback_no_longer_carries_the_formal_phrasing(formal):
    assert formal not in answer.FALLBACK_ANSWER


# --- the verdict templates -------------------------------------------------


def test_the_absences_template_is_dialect_and_names_each_course():
    text = answer.template_answer(
        absence_facts(21, 11.86), "هل أنا قريب من الحرمان؟", [ARTICLE_25]
    )

    assert_dialect(text)
    assert "تفاضل وتكامل (430): 21% — باقي لك 4% قبل الحد" in text
    assert "قواعد البيانات (431): 11.86% — باقي لك 13.14% قبل الحد" in text
    assert "ما فيه مقرر تعدى الحد" in text
    assert "قريب من الحد" in text


def test_the_absences_template_no_longer_carries_the_formal_phrasing():
    text = answer.template_answer(
        absence_facts(21, 11.86), "هل أنا قريب من الحرمان؟", [ARTICLE_25]
    )

    assert "المتبقي قبل الحد" not in text
    assert "لا يوجد مقرر تجاوز الحد" not in text
    assert "لا يمكن الحكم عليه دون حد" not in text


def test_the_warning_template_is_dialect_and_no_longer_formal():
    text = answer.template_answer(warning_facts("4.21"), "هل أنا تحت الإنذار؟")

    assert_dialect(text)
    assert "لم أجد في اللائحة المتاحة" not in text
    assert "لذلك لا أستطيع الحكم" not in text


def test_the_target_template_is_dialect_and_no_longer_formal():
    text = answer.template_answer(
        target_facts(), "كم أحتاج عشان يصير معدلي 4.5؟"
    )

    assert_dialect(text)
    assert "لم أحدد المعدل المستهدف" not in text
    assert "فاذكره لأحسب المتوسط المطلوب" not in text


def test_the_graduation_template_is_dialect_and_no_longer_formal():
    text = answer.template_answer(
        graduation_facts(23, thresholds()), "كم يتبقى لي؟", [ARTICLE_24]
    )

    assert_dialect(text)
    assert "فيمكن تسجيل الساعات المتبقية في فصل واحد" not in text
    assert "بشرط ألا تمنع المتطلبات السابقة ذلك" not in text


def test_the_conflicts_template_is_dialect_and_no_longer_formal():
    text = answer.template_answer(
        exam_facts([{"name": "قواعد البيانات", "date": "6-07-1448", "time": "08:00"}]),
        "هل عندي تعارض في الاختبارات النهائية؟",
    )

    assert_dialect(text)
    assert "لا يوجد تعارض" not in text


def test_the_week_template_is_dialect_and_no_longer_formal():
    text = answer.template_answer(week_facts(), "كيف أوزع وقتي هالأسبوع؟")

    assert_dialect(text)
    assert "لا محاضرات ولا واجبات" not in text


# --- a quoted article stays formal -----------------------------------------


def test_the_absences_template_quotes_article_25_formally():
    """The rule is the article's own wording, so it keeps its formal Arabic and its citation."""
    text = answer.template_answer(
        absence_facts(21, 11.86), "هل أنا قريب من الحرمان؟", [ARTICLE_25]
    )

    assert (
        "يُحرم الطالب من دخول الاختبار النهائي إذا قلت نسبة حضوره عن "
        "75% من مجموع ساعات الاتصال لجميع أنشطة المقرر، أي إذا زاد غيابه عن 25% (المادة 25)."
        in text
    )


def test_the_graduation_template_quotes_article_24_formally_and_keeps_its_numbers():
    text = answer.template_answer(
        graduation_facts(23, thresholds()), "كم يتبقى لي؟", [ARTICLE_24]
    )

    # The article's numbers and its citation do not change, and the rule it states is formal.
    assert "الحد الأعلى للعبء الدراسي 20 ساعة (المادة 24)" in text
    assert "24 وحدة دراسية (المادة 24)" in text
    assert "عمادة شؤون القبول والتسجيل" in text
    assert "(المادة 24)" in text


def test_the_warning_template_quotes_article_58_formally():
    from app import facts

    text = answer.template_answer(
        warning_facts("1.75", {"warning_gpa": facts.Threshold(value=2, article=58)}),
        "هل أنا تحت الإنذار؟",
        [make_result(58, "يُنذر الطالب إذا كان معدله التراكمي أقل من 2,00.")],
    )

    assert "الحد الأدنى للإنذار 2 (المادة 58)" in text
    assert "أنت تحت الحد" in text


def test_a_reachable_target_still_states_its_numbers():
    text = answer.template_answer(target_facts(), "كم أحتاج عشان يصير معدلي 4.5؟")

    assert "12 ساعة" in text and "6.82" in text
    assert "15 ساعة" in text and "6.36" in text
    assert "18 ساعة" in text and "6.05" in text
