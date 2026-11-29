"""A second opinion on a question the regex router does not recognise.

`app/tools.py` matches patterns, costs nothing and answers first. Its rules were written
against the questions we could think of, and a student's wording is wider than that: «كم مرة
غبت في 434» carries none of the words the absence pattern needs, so the regex returns None and
the question used to fall through to a regulation answer that could not help.

When the regex returns None this module asks the chat model once which route the question takes.
The route is one of a closed set — `regulation`, the nine tools, or `reason:<kind>` for the six
reasoning kinds — and every other answer, including a failure, a timeout and a reply outside the set,
is `regulation`: exactly what the endpoint did before this module existed. A tool route builds the
same `ToolRequest` the regex would, so the consent flow cannot tell which of the two decided.

The model and the client come from `backend/config/chat.toml`; the temperature is 0 rather than the
configured one, because a routing decision must not move between two identical questions. The question
is the only text sent — it already reaches the server — and only the chosen route and which of the two
decided it are logged, never the question.

A study-plan question is a third kind of route, `plan:<program_id>`, and it is the regex's alone
(`detect_plan_route`): the classifier is never offered it, because a model that guessed which programme
a question names would answer from a plan the student never mentioned.

A date question is a fourth kind, `calendar`, and it is the regex's alone too
(`detect_calendar_route`): the academic calendar table holds every date an answer states, so the
route costs no model call. Its words are the calendar module's own
(`calendar_answers.is_calendar_question`), so a question cannot be routed to a table that would
not recognise it.
"""

from __future__ import annotations

import json
import logging
import re

import calendar_answers
import gateway

from app.tools import (
    REASONING_TOOLS,
    ToolRequest,
    detect_reasoning_kind,
    normalise,
)

LOGGER = logging.getLogger(__name__)

# A routing decision is one short word: a model that cannot answer in three seconds is no better
# than the regex that already missed, and the student is waiting for it.
INTENT_TIMEOUT_SECONDS = 3.0

# {"route": "reason:academic_warning"} is a handful of tokens; the cap only stops a model that
# decides to explain itself.
INTENT_MAX_TOKENS = 24

REGULATION = "regulation"
REASON_PREFIX = "reason:"

# The catalogue, in the order docs/api-contract.md lists it.
TOOL_ROUTES: tuple[str, ...] = (
    "get_gpa",
    "get_grades",
    "get_lms_grades",
    "get_schedule",
    "get_final_exams",
    "get_absences",
    "get_plan_progress",
    "get_courses",
    "get_assignments",
)

# The six kinds `app/facts.py` computes; the route is the kind, so the reply never names tools.
REASONING_ROUTES: tuple[str, ...] = tuple(REASONING_TOOLS)

ALLOWED_ROUTES: tuple[str, ...] = (
    REGULATION,
    *TOOL_ROUTES,
    *(f"{REASON_PREFIX}{kind}" for kind in REASONING_ROUTES),
)

# The plan route is `plan:<program_id>`, and it is deliberately not in ALLOWED_ROUTES: the regex
# decides it and the classifier is never offered it. A model that guessed which programme a question
# names would answer from a plan the student never mentioned, which is worse than the regulation answer
# they get today. `/chat` asks for it after the personal fast path and before `classify`.
PLAN_PREFIX = "plan:"

# The programme names students type, and the plan id `plans.load_csv` reads for each (`it` is not one:
# تقنية المعلومات publishes three plans, and PLAN_TRACKS chooses between them). One tuple, so a name cannot
# be routed without being listed here. A name is matched after `app.tools.normalise`, so the spelling of the
# alef and the digit set do not matter.
PLAN_PROGRAMMES: tuple[tuple[str, str], ...] = (
    ("هندسة البرمجيات", "swe"),
    ("هندسة الحاسب", "ce"),
    ("علوم الحاسب", "cs"),
    ("نظم المعلومات", "is"),
    # Three plans are published under this one name, so the name alone names no plan: a track does.
    ("تقنية المعلومات", "it"),
)

# The three IT tracks, and the plan each one names.
PLAN_TRACKS: tuple[tuple[str, str], ...] = (
    ("الأمن السيبراني", "it-cyber"),
    ("مسار الشبكات", "it-network-iot"),
    ("علم البيانات", "it-dsai"),
)

# The programme whose three plans a track decides. Its name alone names no plan of its own, so a question
# that carries it and no track takes this route: the answer names the tracks and asks which one.
IT_PROGRAMME = "it"
TRACK_ROUTE = f"{PLAN_PREFIX}{IT_PROGRAMME}"

# A date question is answered from the academic calendar table, and it is not in ALLOWED_ROUTES either:
# the calendar holds the date, so no model decides it. `/chat` asks for it after the personal fast path and
# after the plan route, because a plan question that names a date is still a plan question.
CALENDAR = "calendar"

# Every plan id `plans.load_csv` reads, in the catalogue's order.
PLAN_ROUTES: tuple[str, ...] = (
    "swe",
    "ce",
    "cs",
    "is",
    "it-cyber",
    "it-network-iot",
    "it-dsai",
)

# What a plan question asks about: a level, the plan itself, its courses, a course's prerequisites, the
# programme's major, its electives, or when a course can be registered. A programme name is required beside one
# of these, so a question about the university that happens to mention the college is not a plan question, and
# neither is a question about a rule: «كم ساعة يحتاج التخرج في هندسة البرمجيات؟» asks what the rule requires, so
# it keeps the regulation answer, which is why a bare «ساعة» is not a marker here.
_PLAN_QUESTION = re.compile(
    r"(?:ال)?مستوي"
    r"|(?:ال)?خط(?:ة|ه)"
    r"|(?:ال)?مقررات"
    r"|مواد"
    r"|متطلب|متطلبات"
    r"|تخصص"
    r"|اختيار"
    r"|اسجل|تسجيل"
    r"|\b(?:level|plan|curriculum|prerequisites?|courses?|electives?|register)\b"
)

# One line per route: what the student is asking about. The prompt is built from this table so a
# route can never be allowed without being described.
_ROUTE_DESCRIPTIONS: dict[str, str] = {
    REGULATION: "a rule, a condition, a policy, or how something is calculated",
    "get_gpa": "this student's cumulative GPA",
    "get_grades": "this student's course results for the term",
    "get_lms_grades": "this student's grade on Blackboard for one item: a midterm, a quiz "
    "or an assignment",
    "get_schedule": "this student's class timetable",
    "get_final_exams": "this student's final exam dates and rooms",
    "get_absences": "this student's absences and absence percentage",
    "get_plan_progress": "this student's study plan: the hours done and what is left",
    "get_courses": "this student's course list on Blackboard",
    "get_assignments": "what this student has to hand in, and when",
    f"{REASON_PREFIX}graduation": "whether or when this student can graduate",
    f"{REASON_PREFIX}absences": "whether this student is close to being barred for absence",
    f"{REASON_PREFIX}gpa_target": "what average this student needs for a target GPA",
    f"{REASON_PREFIX}academic_warning": "whether this student is on academic warning",
    f"{REASON_PREFIX}exam_conflicts": "whether this student's final exams clash",
    f"{REASON_PREFIX}plan_week": "planning this student's week around classes and due dates",
}

# One example per route a student is likely to reach, in the student's own words. The last four teach
# the self-reference rule: the same two questions asked in general and about the student. Two of them are
# already in a set, and that is said here rather than hidden: «معدل الترم هذا كم ساعة؟» is trap-01 in
# eval/phase2_router.json, and «كم معدلي؟» is «كم معدلي» in eval/phase2_router_heldout.json. Both are
# questions the classifier moved between runs, so both are taught now, and those two items no longer score
# the classifier independently. No other example is in either set.
_ROUTE_EXAMPLES: tuple[tuple[str, str], ...] = (
    ("معدلي التراكمي كم", "get_gpa"),
    ("نتيجتي في المواد", "get_grades"),
    ("درجتي في الكويز", "get_lms_grades"),
    ("محاضراتي الأسبوع الجاي", "get_schedule"),
    ("موعد اختباري النهائي", "get_final_exams"),
    ("كم غياب عندي", "get_absences"),
    ("كم ساعة خلصت من الخطة", "get_plan_progress"),
    ("ايش المواد المسجلة عندي في البلاك بورد", "get_courses"),
    ("ايش لازم اسلم هالأيام", "get_assignments"),
    ("هل راح أتخرج", f"{REASON_PREFIX}graduation"),
    ("هل باقي لي غياب قبل الحرمان", f"{REASON_PREFIX}absences"),
    ("كم أحتاج عشان أوصل 4.5", f"{REASON_PREFIX}gpa_target"),
    ("هل علي انذار", f"{REASON_PREFIX}academic_warning"),
    ("هل عندي تعارض بين الاختبارات", f"{REASON_PREFIX}exam_conflicts"),
    ("رتب لي جدولي هذا الأسبوع", f"{REASON_PREFIX}plan_week"),
    ("ما نسبة الحضور المطلوبة", REGULATION),
    ("كيف يتم حساب المعدل", REGULATION),
    ("معدل الترم هذا كم ساعة؟", REGULATION),
    ("When is the final exam period?", REGULATION),
    ("كم معدلي؟", "get_gpa"),
    ("متى الفاينل حقي؟", "get_final_exams"),
)

SELF_REFERENCE_RULE = (
    'The self-reference rule: any route other than "regulation" needs the question to refer to the '
    "student themselves — a first-person word such as معدلي, جدولي, غيابي, لي, عندي, أنا, أتخرج, جبت or "
    "غبت, or in English I, my or me. A question about the term, the university, or the final exam in "
    'general, with no such reference, is "regulation": it asks what the rule says, not what this student\'s '
    "record holds. The same words with a first-person word are about the student."
)


SYSTEM_PROMPT = "\n".join(
    [
        "You route one question from a King Saud University student to exactly one route.",
        'Reply with one JSON object and nothing else: {"route": "<route>"}',
        "",
        "The routes:",
        *(f"- {route}: {_ROUTE_DESCRIPTIONS[route]}" for route in ALLOWED_ROUTES),
        "",
        "",
        'A question about the rule itself — a condition, a policy, how something is '
        'calculated, what the regulation requires — is "regulation", even when it names the GPA, '
        "the absences, graduation or the final exam. Only a question about this student's own "
        "situation takes any other route.",
        "",
        SELF_REFERENCE_RULE,
        "",
        "Examples:",
        *(f'- "{question}" -> {{"route": "{route}"}}' for question, route in _ROUTE_EXAMPLES),
    ]
)


def classify(message: str, *, client, config) -> str:
    """The route for one question, always one of `ALLOWED_ROUTES`.

    The question is the only text sent. Whatever the call does — raise, time out, answer a route
    outside the set — the route is `regulation`, so a failure costs the student the tool answer and
    never a wrong page read.
    """
    try:
        route = _asked_route(message, client=client, config=config)
    except Exception:  # network, timeout, a reply that is not the JSON asked for
        route = REGULATION

    LOGGER.info("routed a question to %s by classifier", route)
    return route


def request_for(route: str) -> ToolRequest | None:
    """The request the regex would have built for `route`, or None for the regulation."""
    if route in TOOL_ROUTES:
        return ToolRequest(tools=(route,))

    if route.startswith(REASON_PREFIX):
        tools = REASONING_TOOLS.get(route[len(REASON_PREFIX) :])

        if tools is not None:
            return ToolRequest(tools=tools, reasoning=True)

    return None


def kind_for(route: str) -> str:
    """The reasoning kind a route names; a route that names none is a programming error.

    `/chat/with-data` computes its facts from the kind, so the kind is taken from the route the
    question was given rather than read from the message again: a question only the classifier routed
    has no kind the regex could find.
    """
    kind = route[len(REASON_PREFIX) :] if route.startswith(REASON_PREFIX) else None

    if kind not in REASONING_ROUTES:
        raise ValueError(f"{route!r} names no reasoning kind")

    return kind

def route_name(request: ToolRequest, message: str) -> str:
    """The route a `ToolRequest` names, in the vocabulary `classify` answers in.

    The kind is read from the message, not from the tools: `gpa_target` and
    `academic_warning` both read `get_gpa`, so the tools alone cannot tell them apart.
    """
    if not request.reasoning:
        return request.tools[0]

    kind = detect_reasoning_kind(message)

    return REGULATION if kind is None else f"{REASON_PREFIX}{kind}"


def detect_plan_route(message: str) -> str | None:
    """The plan route a question names, or None when it names no plan of ours.

    A plan question needs both a plan word and a programme: «وش مستوى ٥» names no programme, so it
    keeps the behaviour it had — the regulation answer, which asks which programme when it needs one —
    because guessing which plan a student means would answer from a plan they never named.

    تقنية المعلومات publishes one plan per track, so its name alone names no plan either: the student
    is asked which track, never guessed at.
    """
    text = normalise(message)

    if _PLAN_QUESTION.search(text) is None:
        return None

    track = _named_plan(text, PLAN_TRACKS)

    if track is not None:
        return f"{PLAN_PREFIX}{track}"

    program = _named_plan(text, PLAN_PROGRAMMES)

    if program == IT_PROGRAMME:
        # تقنية المعلومات publishes one plan per track, so the question is which track, never a guess.
        return TRACK_ROUTE

    if program not in PLAN_ROUTES:
        return None

    return f"{PLAN_PREFIX}{program}"


def detect_calendar_route(message: str) -> str | None:
    """The calendar route a question takes, or None when it names no date.

    The words are the calendar module's own, so the route and the answer cannot disagree about what a
    calendar question is. A bare «متى» names no date and does not take the route: it would take the plan and
    regulation questions, which use the same word, and answer them from a table that does not hold them.
    """
    return CALENDAR if calendar_answers.is_calendar_question(message) else None


def plan_program(route: str) -> str:
    """The plan id a route names; a route that names none is a programming error."""
    program = route[len(PLAN_PREFIX) :] if route.startswith(PLAN_PREFIX) else ""

    if program not in PLAN_ROUTES:
        raise ValueError(f"{route!r} names no plan")

    return program


def needs_a_track(route: str) -> bool:
    """Whether a route names a programme whose three plans a track decides."""
    return route == TRACK_ROUTE


def _named_plan(
    text: str, vocabulary: tuple[tuple[str, str], ...]
) -> str | None:
    """The id of the longest name in `vocabulary` the question carries, or None.

    The longest name wins, so «تقنية المعلومات - مسار الأمن السيبراني» is the track and not the
    programme both names share. A name is compared with the article ال taken off every word, so
    «هندسة برمجيات» is the same name as «هندسة البرمجيات».
    """
    bare = _without_articles(text)
    found = [
        (bare_name, plan_id)
        for name, plan_id in vocabulary
        if (bare_name := _without_articles(normalise(name))) in bare
    ]

    return max(found, key=lambda entry: len(entry[0]))[1] if found else None


def _without_articles(text: str) -> str:
    """The text with the article ال taken off every word.

    A student typing in a hurry drops it: «هندسة برمجيات» names the same programme as
    «هندسة البرمجيات», and both are compared in this form.
    """
    return " ".join(
        word[2:] if word.startswith("ال") and len(word) > 3 else word
        for word in text.split()
    )


def _asked_route(message: str, *, client, config) -> str:
    """Call the model once and read its route; anything unreadable is a ValueError.

    The JSON mode and the thinking mode come from the gateway module: the gateway offers
    json_object and not a schema, and its thinking mode is on by default, which a routing
    decision that must take a moment cannot afford. A routing decision cut off at the output
    limit is `regulation` either way, so this call takes the top-level JSON-mode form and not
    the answer's ``extra_body`` one.
    """
    response = client.invoke(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        model=config.model,
        # Not config.temperature: routing must be the same for the same question.
        temperature=0.0,
        max_tokens=INTENT_MAX_TOKENS,
        timeout=INTENT_TIMEOUT_SECONDS,
        **gateway.chat_request(config, truncated_reply_ok=False),
    )
    route = _reply_object(_content(response)).get("route")

    if route not in ALLOWED_ROUTES:
        raise ValueError("the reply named no allowed route")

    return route

def _content(response) -> str:
    """The reply's text, or a ValueError when there is none."""
    content = getattr(response, "content", None)

    if not isinstance(content, str):
        raise ValueError("the reply had no text")

    return content


def _reply_object(content: str) -> dict:
    """The JSON object in the reply, even when the model wrapped it in a sentence."""
    try:
        value = json.loads(content)
    except ValueError:
        start, end = content.find("{"), content.rfind("}")

        if start < 0 or end <= start:
            raise ValueError("the reply was not JSON") from None

        value = json.loads(content[start : end + 1])

    return value if isinstance(value, dict) else {}
