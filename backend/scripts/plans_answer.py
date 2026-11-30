#!/usr/bin/env python3
"""Answer a study-plan question from the plan table, with no model call.

A plan is a table, so a number in a plan answer comes from the plan and never from a model: the
level's rows, each course's credit hours, its prerequisites, its co-requisite and its hours gate are
all read from the table, and this module assembles the answer in code. No model is called for a listing,
and none is called for anything else it answers.

These shapes are recognised, in this order:

* a level listing — «وش مستوى ٥», «المستوى الخامس», «what is in level 5» — the level's courses, one line
  each as `code  title  N ساعات`, and the level's row total;
* a course question — «وش متطلب X», «prerequisites for X», «متى أقدر أسجل X» — the course, its level, its
  prerequisites, its co-requisites and, when it has one, its hours gate. A gated course is taken once its
  hours are met, so its level is a suggestion, and the answer says so; a course the table records no gate
  for says that instead;
* the elective pools — «وش المواد الاختيارية» — each pool's name and hours, one line each, and an offer to
  show one pool's courses; a question that names one pool gets that pool's courses and hours, and nothing else;
* the programme total — «كم ساعة تخصص X» — the total, and the split into the common first year, the
  elective pools and the rows of the plan;
* a question about the plan itself, which lists the levels the table holds.

A question that names a course but no programme is answered when exactly one plan holds that course, and asks
which programme when several do. A programme is never guessed.

A programme whose three plans a track decides — تقنية المعلومات — answers with its tracks and asks which one, and
cites no plan, because none has been chosen yet.

The authority is stated every time, in one line: a plan from مبادرة صاد is never presented as the university's
own (docs/superpowers/specs/2026-11-24-study-plans-design.md, section 6b).

A level or a course the table does not hold — and a question this module does not recognise — answers None, so
the caller falls through to the regulation path instead of inventing an answer.

The wording follows backend/scripts/answer.py's SYSTEM_PROMPT: the explanation is in the Saudi dialect, and a
quoted course title stays in formal Arabic. A count follows the Arabic agreement rules (`arabic_count`).

Usage:
    python backend/scripts/plans_answer.py --program swe --question "وش مستوى ٥"
    python backend/scripts/plans_answer.py --question "وش متطلب هاب 496"
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import plans

# A plan answer cites the plan's own label and never a URL: the CSV set is hand-supplied and has no
# published page, so there is nothing to link to and no URL is ever invented.
CITATION_URL = ""

# What a plan answer reads when the caller names no directory: the hand-supplied CSV set the project
# ships. A caller that holds the parsed tables instead passes that directory.
DEFAULT_PLANS_DIR = plans.DEFAULT_INCOMING_DIR

# The authorities a plan can be published under. `sad` is مبادرة صاد, which is not the university's own
# plan, and `official` is a plan KSU published itself.
SAD = "sad"
OFFICIAL = "official"

# A course title shorter than this is too common to match a question on: «مشروع» alone appears in half the
# plans, so a title match needs enough of it to be the title the student meant.
MIN_TITLE_CHARS = 6

# A word of a course title shorter than this is too common to identify a course: «نظم» alone names half of
# نظم المعلومات's titles.
MIN_WORD_CHARS = 4

# The ordinal words a student writes instead of a digit, so «المستوى الخامس» and «مستوى ٥» are one request.
# The keys are written after `normalise`, which maps the alef forms, and without the article, so «الخامس» and
# «خامس» are the same word.
ORDINALS: dict[str, int] = {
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

# The three forms a counted noun takes, and the singular it returns to at eleven and above: «مقرر واحد»,
# «مقرران», «4 مقررات», «11 مقررًا».
COURSES = ("مقرر واحد", "مقرران", "مقررات", "مقررًا")
HOURS = ("ساعة واحدة", "ساعتان", "ساعات", "ساعة")
LEVELS = ("مستوى واحد", "مستويان", "مستويات", "مستوى")
POOLS = ("مجموعة واحدة", "مجموعتان", "مجموعات", "مجموعة")
TRACKS = ("مسار واحد", "مساران", "مسارات", "مسارًا")

# The programme whose three plans a track decides. Its name alone names no plan of its own.
IT_PROGRAMME = "it"

# What a course question asks for: the course's prerequisites, which the table holds for a course of its
# own. A question carrying one of these and naming no course in the plan answers nothing, so the caller falls
# through rather than reading a level listing as if it were the course.
_PREREQUISITE_QUESTION = re.compile(r"متطلب|متطلبات|prerequisites?")

# What a question about the elective pools asks.
_ELECTIVES_QUESTION = re.compile(r"اختيار|elective")

# What a question that asks for one group of electives says, whether or not the table holds that group:
# «مجموعة» names a group, and «متطلبات» names a requirement group.
_NAMES_A_POOL = re.compile(r"مجموعة|مجموعات|متطلب|متطلبات|group")

# «مقررات مجموعة X» asks for one group's courses, whatever else its words match: a course title the
# question happens to carry is not the answer to it.
_NAMES_A_GROUP = re.compile(r"مجموعة|مجموعات|group")

# Offered after the pools, so the student can ask for one group's courses instead of reading them all.
OFFER_A_POOL = "تبي أشوف مقررات مجموعة معينة؟"

# The words every pool's name carries, or that every electives question carries: they say nothing about which
# pool a question means.
_POOL_GENERIC = frozenset(
    {
        "متطلب",
        "متطلبات",
        "مجموعه",
        "مجموعات",
        "اختيار",
        "اختياري",
        "اختياريه",
        "مواد",
        "مقرر",
        "مقررات",
    }
)

# A word of a pool's name is three letters or more: «قسم» is the word that says which pool «متطلبات من داخل
# القسم» is, and it is shorter than a course title's word.
MIN_POOL_WORD_CHARS = 3

# The words that tell a pool inside the department from one outside it.
INSIDE = "داخل"
OUTSIDE = "خارج"

# What a question about the programme's total asks. A question with «باقي» in it asks what the student has left,
# which is the student's own record and not the plan's total.
_TOTAL_QUESTION = re.compile(
    r"(?:كم|كم عدد)\s*(?:ال)?ساع"
    r"|مجموع\s*(?:ال)?ساعات"
    r"|عدد\s*(?:ال)?ساعات"
    r"|\b(?:total|how\s+many)\s+hours\b"
)
_REMAINING_QUESTION = re.compile(r"باقي|باقية|متبقي|left")

# «مستوى ٥» / «المستوى 5» / «level 5». `normalise` rewrites ى as ي and maps the digits, so one pattern
# covers both spellings of the word and both digit sets.
_LEVEL = re.compile(
    r"(?:ال)?مستوي\s*(?:ال)?\s*([0-9]{1,2})(?![0-9])"
    r"|\blevel\s*([0-9]{1,2})(?![0-9])"
)

# «المستوى الخامس»: the level written as an ordinal word.
_ORDINAL_LEVEL = re.compile(
    r"(?:ال)?مستوي\s+(?:ال)?("
    + "|".join(sorted(ORDINALS, key=len, reverse=True))
    + r")(?![\u0621-\u064a])"
)

# A course code as a question carries it: letters and digits, with no digit beside it («هاب 496»). It is the
# only thing the no-programme path looks for, so a question without one costs no plan load.
_CODE_IN_QUESTION = re.compile(
    r"(?<![0-9])[\u0621-\u064aa-z]{2,6}\s*[0-9]{2,3}(?![0-9])"
)

# The words of a question that can never name a course, in the form `normalise` and the article-stripping
# leave them in.
_STOPWORDS = frozenset(
    {
        "مستوي",
        "خطة",
        "ساعة",
        "ساعات",
        "مقرر",
        "مقررات",
        "مواد",
        "متطلب",
        "متطلبات",
        "تخصص",
        "قسم",
        "برنامج",
        "دراسي",
        "وش",
        "ايش",
        "متي",
        "كيف",
        "اقدر",
        "اسجل",
        "ادرس",
        "ابي",
        "ابغي",
        "اريد",
        "هل",
        "about",
        "course",
        "courses",
        "elective",
        "electives",
        "level",
        "many",
        "plan",
        "prerequisites",
        "study",
        "what",
        "when",
        "which",
    }
)

# The normalisation app/tools.py applies to a question, repeated here because backend/scripts must not
# import the app package: harakat and tatweel carry no meaning, the alef forms are one letter, and the
# Arabic-Indic digits are the same digits.
_MARKS = re.compile(r"[\u0640\u064b-\u0655\u0670]")
_ALEF_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
_ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"
)

# Everything that is not a letter or a digit: a title's parentheses and commas carry no meaning, and the
# source writes some titles with them in the wrong place («مشروعتخرج)1(»).
_NOT_A_LETTER = re.compile(r"[^0-9\u0621-\u064aa-z]+")


@dataclass(frozen=True)
class PlanAnswer:
    """One answer from a plan table: its text and the plan it cites."""

    text: str
    citation_title: str
    citation_url: str


def normalise(message: str) -> str:
    """Lower-case, digit-normalised text with the Arabic marks removed."""
    text = unicodedata.normalize("NFKC", message)
    text = _MARKS.sub("", text)
    text = text.translate(_ALEF_FORMS).translate(_ARABIC_DIGITS)
    return " ".join(text.split()).lower()


def arabic_count(count: int, one: str, two: str, few: str, many: str) -> str:
    """The count with the Arabic form its noun takes.

    One and two take their own form and no digit («مقرر واحد», «مقرران»), three to ten the plural
    («4 مقررات»), and eleven and above the singular again («11 مقررًا»). Zero counts as a plural
    («0 مقررات»), which is how Arabic uses it.
    """
    if count == 1:
        return one

    if count == 2:
        return two

    if 3 <= count <= 10 or count == 0:
        return f"{count} {few}"

    return f"{count} {many}"


def strip_article(word: str) -> str:
    """A word without its definite article, so «التخرج» and «تخرج» are one word."""
    if word.startswith("ال") and len(word) > 3:
        return word[2:]

    return word


def title_key(text: str) -> str:
    """The comparison key for a course title: no punctuation, no article, no spaces.

    The CSVs come from a source that mangles some titles («مشروعتخرج)1(» for «مشروع تخرج (1)»), so the
    key drops every parenthesis and every space and the article of each word, and «مشروع التخرج 1» finds it.
    """
    return "".join(strip_article(word) for word in _words(text))


def _words(text: str) -> list[str]:
    """The letter-and-digit words of a text, in order, without its punctuation."""
    return [
        word
        for word in (_NOT_A_LETTER.sub("", part) for part in normalise(text).split())
        if word
    ]


def title_words(text: str) -> set[str]:
    """The words of a text that can identify a course: no article, four letters or more."""
    return {
        strip_article(word)
        for word in _words(text)
        if len(strip_article(word)) >= MIN_WORD_CHARS and not word.isdigit()
    }


def level_number(message: str) -> int | None:
    """The level a question names, as a digit or as an ordinal word, or None."""
    text = normalise(message)

    found = _LEVEL.search(text)

    if found is not None:
        return int(found.group(1) or found.group(2))

    found = _ORDINAL_LEVEL.search(text)

    if found is not None:
        return ORDINALS[found.group(1)]

    return None


def load_plan(
    program_id: str, directory: Path = DEFAULT_PLANS_DIR
) -> plans.Plan:
    """The plan for `program_id`, from whichever directory holds it.

    The hand-supplied CSV set is what the project ships (plans-meta.csv, <program>.csv and the two
    lookup files), and a directory of parsed JSON tables (parse_plan.py's output) is read too, so the caller
    does not have to know which one it has.
    """
    directory = Path(directory)

    if (directory / "plans-meta.csv").exists():
        return plans.load_csv(program_id, directory)

    return plans.load(program_id, directory)


def plan_ids(directory: Path = DEFAULT_PLANS_DIR) -> tuple[str, ...]:
    """Every programme the directory holds a plan for."""
    directory = Path(directory)

    if (directory / "plans-meta.csv").exists():
        return plans.program_ids(directory)

    return tuple(sorted(path.stem for path in directory.glob("*.json")))


def citation_title(plan: plans.Plan) -> str:
    """The plan's own label, with its edition when the label does not already carry it."""
    label = (plan.source_label or plan.title or plan.program).strip()
    edition = plan.edition.strip()

    if edition and edition not in label:
        return f"{label} — {edition}"

    return label


def authority_sentence(plan: plans.Plan) -> str:
    """Where the plan comes from, in one line. It is never left out.

    A plan from مبادرة صاد is not the university's own published plan, and presenting it as one would tell a
    student to register against a plan KSU never issued.
    """
    if plan.authority == SAD:
        edition = f" {plan.edition}هـ" if plan.edition else ""
        return f"الخطة من مبادرة صاد{edition} — ليست المنشورة من الجامعة."

    if plan.authority == OFFICIAL:
        return "الخطة هي المنشورة من الجامعة نفسها."

    return "مصدر الخطة غير مسجل في الجدول — تأكد منه من قسمك."


def answer_plan_question(
    message: str,
    program_id: str | None = None,
    *,
    plans_dir_or_incoming: Path = DEFAULT_PLANS_DIR,
) -> PlanAnswer | None:
    """The answer for one question, or None when the table does not hold it.

    With `program_id`, one plan answers. With none, a question that names a course is looked for in every
    plan the directory holds: the one plan that carries it answers, several plans ask which one, and a course
    no plan carries answers None.

    No model is called: the table holds every number the answer states, so the text is built here. A level or
    a course the plan does not carry answers None, and so does a question this module does not recognise, so
    the caller falls through to the regulation path rather than reading the wrong rows.
    """
    text = normalise(message)

    if program_id is None:
        return _answer_without_a_program(text, Path(plans_dir_or_incoming))

    plan = load_plan(program_id, plans_dir_or_incoming)
    number = level_number(message)

    if number is not None:
        try:
            found_level = plans.level(plan, number)
        except plans.PlanError:
            return None

        return _answer(plan, _level_text(plan, found_level))

    if _ELECTIVES_QUESTION.search(text) and _NAMES_A_GROUP.search(text):
        return _electives(plan, text)

    named = _courses_named(plan, text)

    if len(named) > 1:
        # Two courses answer the same words: picking one would answer the wrong course.
        return None

    if named:
        found_level = _level_holding(plan, named[0])

        if found_level is None:
            return None

        return _answer(plan, _course_text(plan, named[0], found_level))

    if _ELECTIVES_QUESTION.search(text):
        return _electives(plan, text)

    if _TOTAL_QUESTION.search(text) and _REMAINING_QUESTION.search(text) is None:
        return _answer(plan, _total_text(plan))

    if _PREREQUISITE_QUESTION.search(text):
        # A course question whose course the plan does not hold: answering the plan's levels instead would
        # answer a different question.
        return None

    return _answer(plan, _overview_text(plan))


def _answer_without_a_program(text: str, directory: Path) -> PlanAnswer | None:
    """The answer for a question that names a course but no programme.

    The one plan that holds the course answers it, naming that plan; several plans ask which one, and name
    themselves, because choosing one would answer from a plan the student never mentioned. A question that names
    no course code costs no plan load at all.
    """
    if _CODE_IN_QUESTION.search(text) is None:
        return None

    holders: list[tuple[plans.Plan, plans.Course]] = []

    for program_id in plan_ids(directory):
        try:
            plan = load_plan(program_id, directory)
        except (OSError, ValueError):
            continue

        named = _courses_named(plan, text)

        if len(named) == 1:
            holders.append((plan, named[0]))

    if not holders:
        return None

    if len(holders) == 1:
        plan, found = holders[0]
        found_level = _level_holding(plan, found)

        if found_level is None:
            return None

        return _answer(plan, _course_text(plan, found, found_level))

    codes = "، ".join(sorted({row.code or row.title for _, row in holders}))
    titles = "، ".join(plan.title for plan, _ in holders)

    return _uncited(f"{codes} موجود في أكثر من خطة: {titles}. أي تخصص تبي؟")


def answer_track_question(
    program_id: str = IT_PROGRAMME,
    *,
    plans_dir_or_incoming: Path = DEFAULT_PLANS_DIR,
) -> PlanAnswer | None:
    """The answer that names a programme's tracks and asks which one, or None when it has none.

    تقنية المعلومات publishes one plan per track, so a question that names the programme alone names no plan of
    its own: the answer names the tracks the tables hold and asks which one. It cites no plan, because none has been
    chosen yet. A programme with no track of its own answers None, so the caller falls back.
    """
    directory = Path(plans_dir_or_incoming)
    titles: list[str] = []

    for plan_id in plan_ids(directory):
        if not plan_id.startswith(f"{program_id}-"):
            continue

        try:
            titles.append(load_plan(plan_id, directory).title)
        except (OSError, ValueError):
            continue

    if not titles:
        return None

    programme = titles[0].partition(" - ")[0].strip() or titles[0]
    tracks = [title.partition(" - ")[2].strip() or title for title in titles]

    return _uncited(
        f"{programme} فيها {arabic_count(len(tracks), *TRACKS)}: "
        + "، ".join(tracks)
        + ". أي مسار تبي؟"
    )


def _answer(plan: plans.Plan, text: str) -> PlanAnswer:
    """One answer from the table, cited against the plan's own label."""
    return PlanAnswer(
        text=text,
        citation_title=citation_title(plan),
        citation_url=CITATION_URL,
    )


def _uncited(text: str) -> PlanAnswer:
    """An answer that names several plans, so it cites none of them."""
    return PlanAnswer(text=text, citation_title="", citation_url=CITATION_URL)


def _level_total(found_level: plans.Level) -> int:
    """The level's stated total, or the hours its rows carry when it states none."""
    if found_level.total_credits is not None:
        return found_level.total_credits

    return found_level.credits


def _course_line(row: plans.Course) -> str:
    """One course as the table writes it: its code, its title and its hours as a count.

    The hours are spoken the way Arabic speaks them («3 ساعات», «ساعة واحدة», «ساعتان»), and the digits stay
    Latin, so a row reads `عال 212  تراكيب البيانات  3 ساعات`.
    """
    label = row.code if row.code else "elective"

    return f"{label}  {row.title}  {arabic_count(row.credits, *HOURS)}"


def _level_text(plan: plans.Plan, found_level: plans.Level) -> str:
    """One level's courses, a line each, and the level's row total."""
    lines = [
        f"مستوى {found_level.level} في خطة {plan.title} — "
        f"{arabic_count(len(found_level.courses), *COURSES)}:",
        *(_course_line(row) for row in found_level.courses),
        f"المجموع: {arabic_count(_level_total(found_level), *HOURS)}.",
        authority_sentence(plan),
    ]

    return "\n".join(lines)


def _course_text(
    plan: plans.Plan, found: plans.Course, found_level: plans.Level
) -> str:
    """One course: its level, its prerequisites, its co-requisite and when it is taken."""
    label = f"{found.code} — " if found.code else ""
    lines = [
        f"{label}{found.title}، {arabic_count(found.credits, *HOURS)}، في مستوى "
        f"{found_level.level} من خطة {plan.title}."
    ]

    if found.prerequisites:
        lines.append("المتطلبات السابقة: " + "، ".join(found.prerequisites) + ".")
    else:
        lines.append("ما له متطلبات سابقة.")

    if found.co_requisites:
        lines.append(
            "المتطلبات المرافقة (تُدرس معه في نفس الفصل، وهي ليست متطلبًا سابقًا): "
            + "، ".join(found.co_requisites)
            + "."
        )

    if found.min_completed_hours is not None:
        lines.append(
            f"يحتاج {arabic_count(found.min_completed_hours, *HOURS)} مكتملة، فمستوى "
            f"{found_level.level} اقتراح وليس قيدًا: تأخذه متى ما كملت الساعات، وغالبًا في آخر "
            "فصل أو في الصيف."
        )
    elif _is_field_training(found):
        # The table records no hours gate for it, and the answer must not claim one: what gates it
        # is its prerequisites, and where it usually falls is the end of the plan.
        lines.append(
            "الجدول ما يحدد له ساعات مكتملة، فمتطلباته السابقة هي اللي تحكم التسجيل، وعادةً "
            "يؤخذ في آخر فصل أو في الصيف."
        )

    lines.append(authority_sentence(plan))

    return "\n".join(lines)


def _electives(plan: plans.Plan, text: str) -> PlanAnswer | None:
    """The elective answer: one pool's courses when the question names it, else the pools' hours.

    A question that names a group the plan does not hold answers nothing, so the caller falls through rather than
    reading the pools as if they were the group the student asked about.
    """
    named = _pools_named(plan, text)

    if len(named) > 1:
        # Two groups answer the same words: picking one would answer the wrong group.
        return None

    if named:
        return _answer(plan, _pool_text(plan, named[0]))

    if _NAMES_A_POOL.search(text):
        return None

    return _answer(plan, _electives_text(plan))


def _electives_text(plan: plans.Plan) -> str:
    """The elective pools and their hours, one line each, and an offer to show one pool's courses.

    Every course of every pool in one message is a wall of text on a phone: a plan can offer 47 of them. The
    courses are answered when the question names the pool (`_pool_text`).
    """
    if not plan.pools:
        return "\n".join(
            [
                f"خطة {plan.title}: ما فيه مواد اختيارية في الجدول.",
                authority_sentence(plan),
            ]
        )

    lines = [
        f"المواد الاختيارية في خطة {plan.title} — "
        f"{arabic_count(plan.pool_credits, *HOURS)} موزعة على "
        f"{arabic_count(len(plan.pools), *POOLS)}:",
        *(f"- {pool.name} — {arabic_count(pool.credits, *HOURS)}" for pool in plan.pools),
        OFFER_A_POOL,
        authority_sentence(plan),
    ]

    return "\n".join(lines)


def _pool_text(plan: plans.Plan, pool: plans.Pool) -> str:
    """One pool's courses, one line each, and the hours the pool fills."""
    lines = [
        f"مقررات مجموعة {pool.name} — {arabic_count(pool.credits, *HOURS)}:",
        *(_course_line(row) for row in pool.courses),
        authority_sentence(plan),
    ]

    return "\n".join(lines)


def _pool_words(text: str) -> set[str]:
    """The words that can name a pool: no article, three letters or more."""
    return {
        strip_article(word)
        for word in _words(text)
        if len(strip_article(word)) >= MIN_POOL_WORD_CHARS and not word.isdigit()
    }


def _pools_named(plan: plans.Plan, text: str) -> list[plans.Pool]:
    """The pools a question names, by the words only that pool's name carries.

    «متطلبات القسم» names the plan's own pool even when the table calls it «متطلبات من داخل القسم»: the
    words a pool shares with every other pool («متطلبات») are no evidence, so what is left is «قسم». When that
    leaves one pool inside the department and one outside it, the inside one answers: a question that meant the
    outside pool would say «خارج».
    """
    words = _pool_words(text) - _pool_words(plan.title) - _POOL_GENERIC
    scored: list[tuple[int, plans.Pool]] = []

    for pool in plan.pools:
        name_words = _pool_words(pool.name) - _POOL_GENERIC - _pool_words(plan.title)
        shared = name_words & words

        if shared:
            scored.append((len(shared), pool))

    if not scored:
        return []

    best = max(score for score, _ in scored)
    top = [pool for score, pool in scored if score == best]

    if len(top) == 1:
        return top

    inside = [pool for pool in top if INSIDE in _pool_words(pool.name)]
    outside = [pool for pool in top if OUTSIDE in _pool_words(pool.name)]

    if len(inside) == 1 and len(outside) == 1:
        return inside

    return top


def _total_text(plan: plans.Plan) -> str:
    """The programme's total, and the three parts it is made of."""
    parts = [
        f"{arabic_count(plans.COMMON_FIRST_YEAR_CREDITS, *HOURS)} السنة الأولى المشتركة"
    ]

    if plan.pool_credits:
        parts.append(f"{arabic_count(plan.pool_credits, *HOURS)} مواد اختيارية")

    parts.append(f"{arabic_count(plan.row_credits, *HOURS)} في صفوف الخطة")

    return "\n".join(
        [
            f"تخصص {plan.title} {arabic_count(plan.total_credits, *HOURS)}: "
            + " + ".join(parts)
            + ".",
            authority_sentence(plan),
        ]
    )


def _overview_text(plan: plans.Plan) -> str:
    """The levels the plan holds, with each level's course count and hours."""
    lines = [
        f"خطة {plan.title} فيها {arabic_count(len(plan.levels), *LEVELS)}:"
    ]

    for one_level in plan.levels:
        lines.append(
            f"- مستوى {one_level.level}: "
            f"{arabic_count(len(one_level.courses), *COURSES)}، "
            f"{arabic_count(_level_total(one_level), *HOURS)}."
        )

    lines.append(
        f"مجموع ساعات صفوف الخطة {arabic_count(plan.row_credits, *HOURS)}."
    )
    lines.append(authority_sentence(plan))

    return "\n".join(lines)


def _is_field_training(found: plans.Course) -> bool:
    """Whether a course is field training, which the plan puts at its end."""
    return "تدريب" in title_key(found.title)


def _courses_named(plan: plans.Plan, text: str) -> list[plans.Course]:
    """Every course in the plan the question names, by code first and then by title.

    The code is exact: its letters and digits, with no digit beside them. The title is compared on
    `title_key`, so a title the source mangled still matches. When no title matches whole, the plan's own
    words are tried: a word of a title that only one course carries («تدريب») names that course, and the
    plan's own name never does.
    """
    by_code = [
        row
        for row in plan.courses
        if row.code and _code_pattern(row.code).search(text)
    ]

    if by_code:
        return by_code

    key = title_key(text)
    by_title = [
        row
        for row in plan.courses
        if len(title_key(row.title)) >= MIN_TITLE_CHARS
        and title_key(row.title) in key
    ]

    if by_title:
        return by_title

    return _courses_by_word(plan, text)


def _courses_by_word(plan: plans.Plan, text: str) -> list[plans.Course]:
    """The courses a distinctive word of the question names.

    A word counts only when one course of the plan carries it, so «تدريب» names the one training course
    and «معلومات» names none of the four that share it. The plan's own name is never a course name.
    """
    words = title_words(text) - title_words(plan.title) - _STOPWORDS
    carriers: dict[str, list[plans.Course]] = {}

    for row in plan.courses:
        for word in title_words(row.title) & words:
            carriers.setdefault(word, []).append(row)

    found: list[plans.Course] = []

    for rows in carriers.values():
        if len(rows) == 1 and rows[0] not in found:
            found.append(rows[0])

    return found


def _code_pattern(code: str) -> re.Pattern[str]:
    """One course code as a question carries it: its spaces, and no digit beside it."""
    parts = [re.escape(part) for part in normalise(code).split()]

    return re.compile(r"(?<![0-9])" + r"\s+".join(parts) + r"(?![0-9])")


def _level_holding(
    plan: plans.Plan, found: plans.Course
) -> plans.Level | None:
    """The level whose rows hold this course, or None."""
    for one_level in plan.levels:
        if found in one_level.courses:
            return one_level

    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Answer one study-plan question from the plan table, with no model call."
    )
    parser.add_argument(
        "--program",
        default=None,
        help="program id, e.g. swe; leave it out when the question names a course only",
    )
    parser.add_argument("--question", required=True, help="the student's question")
    parser.add_argument(
        "--incoming-dir",
        type=Path,
        default=DEFAULT_PLANS_DIR,
        help=f"the CSV set or the parsed plans (default: {DEFAULT_PLANS_DIR})",
    )
    args = parser.parse_args(argv)

    # A course title and a citation can be Arabic: do not let a redirected stdout on Windows turn that
    # into a UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        result = answer_plan_question(
            args.question, args.program, plans_dir_or_incoming=args.incoming_dir
        )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if result is None:
        print("no answer from the plan table", file=sys.stderr)
        return 2

    print(result.text)
    if result.citation_title:
        print(f"\nالمصدر: {result.citation_title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
