#!/usr/bin/env python3
"""Answer a study-plan question from the plan table, with no model call.

A plan is a table, so a number in a plan answer comes from the plan and never from a model: the
level's rows, each course's credit hours, its prerequisites, its co-requisite and its hours gate are
all read from the table, and this module assembles the answer in code. No model is called for a listing,
and none is called for anything else it answers.

Three shapes are recognised, in this order:

* a level listing — «وش مستوى ٥», «what is in level 5» — the level's courses, one line each as
  `code  title  N CH`, and the level's row total;
* a course question — «وش متطلب X», «prerequisites for X» — the course, its level, its
  prerequisites, its co-requisites and, when it has one, its hours gate. A gated course is taken once
  its hours are met, so its level is a suggestion, and the answer says so;
* a question about the plan itself, which lists the levels the table holds.

The authority is stated every time: a plan from مبادرة صاد is never presented as the university's own
(docs/superpowers/specs/2026-11-24-study-plans-design.md, section 6b).

A level or a course the table does not hold — and a question this module does not recognise — answers
None, so the caller falls through to the regulation path instead of inventing an answer.

The wording follows backend/scripts/answer.py's SYSTEM_PROMPT: the explanation is in the Saudi dialect,
and a quoted course title stays in formal Arabic.

Usage:
    python backend/scripts/plans_answer.py --program swe --question "وش مستوى ٥"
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

# What a course question asks for: the course's prerequisites, which the table holds for a course of its
# own. A question carrying one of these and naming no course in the plan answers nothing, so the caller falls
# through rather than reading a level listing as if it were the course.
_PREREQUISITE_QUESTION = re.compile(r"متطلب|متطلبات|prerequisites?")

# «مستوى ٥» / «المستوى 5» / «level 5». `normalise` rewrites ى as ي and maps the digits, so one pattern
# covers both spellings of the word and both digit sets.
_LEVEL = re.compile(
    r"(?:ال)?مستوي\s*(?:ال)?\s*([0-9]{1,2})(?![0-9])"
    r"|\blevel\s*([0-9]{1,2})(?![0-9])"
)

# The normalisation app/tools.py applies to a question, repeated here because backend/scripts must not
# import the app package: harakat and tatweel carry no meaning, the alef forms are one letter, and the
# Arabic-Indic digits are the same digits.
_MARKS = re.compile(r"[\u0640\u064b-\u0655\u0670]")
_ALEF_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
_ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"
)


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


def load_plan(
    program_id: str, directory: Path = DEFAULT_PLANS_DIR
) -> plans.Plan:
    """The plan for `program_id`, from whichever directory holds it.

    The hand-supplied CSV set is what the project ships (plans-meta.csv, <program>.csv and the two
    lookup files), and a directory of parsed JSON tables (parse_plan.py's output) is read too, so the
    caller does not have to know which one it has.
    """
    directory = Path(directory)

    if (directory / "plans-meta.csv").exists():
        return plans.load_csv(program_id, directory)

    return plans.load(program_id, directory)


def citation_title(plan: plans.Plan) -> str:
    """The plan's own label, with its edition when the label does not already carry it."""
    label = (plan.source_label or plan.title or plan.program).strip()
    edition = plan.edition.strip()

    if edition and edition not in label:
        return f"{label} — {edition}"

    return label


def authority_sentence(plan: plans.Plan) -> str:
    """Where the plan comes from, in the student's words. It is never left out.

    A plan from مبادرة صاد is not the university's own published plan, and presenting it as one would
    tell a student to register against a plan KSU never issued.
    """
    if plan.authority == SAD:
        edition = f" {plan.edition}هـ" if plan.edition else ""
        return (
            f"هذه الخطة من مبادرة صاد{edition}، وليست الخطة المنشورة من الجامعة نفسها؛ "
            "تأكد منها من قسمك قبل ما تبني عليها."
        )

    if plan.authority == OFFICIAL:
        return "هذه الخطة هي الخطة المنشورة من الجامعة نفسها."

    return "مصدر هذه الخطة غير مسجل في الجدول، فتأكد منه من قسمك."


def answer_plan_question(
    message: str,
    program_id: str,
    *,
    plans_dir_or_incoming: Path = DEFAULT_PLANS_DIR,
) -> PlanAnswer | None:
    """The answer for one question from one plan, or None when the table does not hold it.

    No model is called: the table holds every number the answer states, so the text is built here. A
    level or a course the plan does not carry answers None, and so does a question this module does not
    recognise, so the caller falls through to the regulation path rather than reading the wrong rows.
    """
    plan = load_plan(program_id, plans_dir_or_incoming)
    text = normalise(message)

    asked_level = _LEVEL.search(text)

    if asked_level is not None:
        number = int(asked_level.group(1) or asked_level.group(2))

        try:
            found_level = plans.level(plan, number)
        except plans.PlanError:
            return None

        return _answer(plan, _level_text(plan, found_level))

    found_course = _course_in(plan, text)

    if found_course is not None:
        found_level = _level_holding(plan, found_course)

        if found_level is None:
            return None

        return _answer(plan, _course_text(plan, found_course, found_level))

    if _PREREQUISITE_QUESTION.search(text):
        # A course question whose course the plan does not hold: answering the plan's levels instead
        # would answer a different question.
        return None

    return _answer(plan, _overview_text(plan))


def _answer(plan: plans.Plan, text: str) -> PlanAnswer:
    """One answer from the table, cited against the plan's own label."""
    return PlanAnswer(
        text=text,
        citation_title=citation_title(plan),
        citation_url=CITATION_URL,
    )


def _level_text(plan: plans.Plan, found_level: plans.Level) -> str:
    """One level's courses, a line each, and the level's row total."""
    total = (
        found_level.total_credits
        if found_level.total_credits is not None
        else found_level.credits
    )
    lines = [
        f"مستوى {found_level.level} في خطة {plan.title} — "
        f"{len(found_level.courses)} مقرر:",
        *(row.describe() for row in found_level.courses),
        f"المجموع: {total} ساعة.",
        authority_sentence(plan),
    ]

    return "\n".join(lines)


def _course_text(
    plan: plans.Plan, found: plans.Course, found_level: plans.Level
) -> str:
    """One course: its level, its prerequisites, its co-requisite and its hours gate."""
    label = f"{found.code} — " if found.code else ""
    lines = [
        f"{label}{found.title} ({found.credits} ساعة) في مستوى "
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
            f"يحتاج {found.min_completed_hours} ساعة مكتملة، فمستوى {found_level.level} "
            "اقتراح وليس قيدًا: تأخذه متى ما كملت الساعات، وغالبًا في آخر فصل أو في الصيف."
        )

    lines.append(authority_sentence(plan))

    return "\n".join(lines)


def _overview_text(plan: plans.Plan) -> str:
    """The levels the plan holds, with each level's course count and hours."""
    lines = [f"خطة {plan.title} فيها {len(plan.levels)} مستوى:"]

    for one_level in plan.levels:
        total = (
            one_level.total_credits
            if one_level.total_credits is not None
            else one_level.credits
        )
        lines.append(
            f"- مستوى {one_level.level}: {len(one_level.courses)} مقرر، {total} ساعة."
        )

    lines.append(f"مجموع ساعات صفوف الخطة {plan.row_credits} ساعة.")
    lines.append(authority_sentence(plan))

    return "\n".join(lines)


def _course_in(plan: plans.Plan, text: str) -> plans.Course | None:
    """The course a question names, by code first and then by title, or None.

    The longest code, then the longest title, is taken first, so a course is never matched on a part
    of another course's name.
    """
    for row in sorted(
        plan.courses, key=lambda course: len(course.code or ""), reverse=True
    ):
        if row.code and _code_pattern(row.code).search(text):
            return row

    for row in sorted(
        plan.courses, key=lambda course: len(course.title), reverse=True
    ):
        title = normalise(row.title)

        if len(title) >= MIN_TITLE_CHARS and title in text:
            return row

    return None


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
    parser.add_argument("--program", required=True, help="program id, e.g. swe")
    parser.add_argument("--question", required=True, help="the student's question")
    parser.add_argument(
        "--incoming-dir",
        type=Path,
        default=DEFAULT_PLANS_DIR,
        help=f"the CSV set or the parsed plans (default: {DEFAULT_PLANS_DIR})",
    )
    args = parser.parse_args(argv)

    # A course title and a citation can be Arabic: do not let a redirected stdout on Windows
    # turn that into a UnicodeEncodeError.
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
    print(f"\nالمصدر: {result.citation_title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
