"""The plan route: a question about a study plan, and the programme it names.

The route is a regex fast path beside `reason:<kind>`, and it answers from the plan table
(`backend/scripts/plans_answer.py`) instead of the regulation. Two rules are tested here: a
question that names a programme takes `plan:<program_id>`, and a question that names none
does not take the route at all — guessing which programme a student means would answer from
the wrong plan.
"""

import pytest

from app import intent

# One question per programme name a student actually types, and the plan id it names.
NAMED = (
    ("وش مستوى ٤ في هندسة البرمجيات", "swe"),
    ("ايش مواد مستوى ٣ في هندسة الحاسب", "ce"),
    ("وش مقررات مستوى ٥ في علوم الحاسب", "cs"),
    ("وش متطلبات نظم المعلومات", "is"),
    ("وش مواد مستوى ٦ في تقنية المعلومات مسار الأمن السيبراني", "it-cyber"),
    ("وش مواد مستوى ٦ في تقنية المعلومات مسار الشبكات", "it-network-iot"),
    ("وش مواد مستوى ٦ في تقنية المعلومات مسار علم البيانات", "it-dsai"),
    ("وش خطة علوم الحاسب", "cs"),
    ("كم ساعة في خطة نظم المعلومات", "is"),
    # The three questions a student asked that the markers missed: a registration
    # question, the programme total, and the elective pools.
    ("متى اقدر اسجل التدريب الميداني في نظم المعلومات", "is"),
    ("كم ساعة تخصص هندسة الحاسب", "ce"),
    ("وش المواد الاختيارية في علوم الحاسب", "cs"),
)

# The three IT tracks on their own: the track names its plan, because تقنية المعلومات
# publishes one plan per track.
BY_TRACK = (
    ("وش متطلبات مسار الأمن السيبراني", "it-cyber"),
    ("وش متطلبات مسار الشبكات", "it-network-iot"),
    ("وش مواد مسار علم البيانات", "it-dsai"),
)

# No programme is named, so the plan route is not taken: the question falls through to the
# behaviour it had before, which asks which programme when it needs one.
UNNAMED = (
    "وش مستوى ٥",
    "what is in level 5",
    "وش متطلب عال 212",
    "prerequisites for عال 212",
    "كم ساعة يحتاج التخرج",
    "كيف أسجل في المقررات",
)


@pytest.mark.parametrize(("question", "program"), NAMED)
def test_a_question_that_names_a_programme_takes_the_plan_route(question, program):
    assert intent.detect_plan_route(question) == f"plan:{program}"


@pytest.mark.parametrize(("question", "program"), BY_TRACK)
def test_a_question_that_names_an_it_track_takes_that_plans_route(question, program):
    assert intent.detect_plan_route(question) == f"plan:{program}"


@pytest.mark.parametrize("question", UNNAMED)
def test_a_question_that_names_no_programme_is_not_a_plan_route(question):
    """A guessed programme would answer from a plan the student never named."""
    assert intent.detect_plan_route(question) is None


def test_the_it_programme_alone_takes_the_route_that_asks_which_track():
    """تقنية المعلومات publishes one plan per track, so the question asks which track."""
    assert intent.detect_plan_route("وش مواد مستوى ٦ في تقنية المعلومات") == "plan:it"
    assert intent.TRACK_ROUTE == "plan:it"


def test_a_route_that_needs_a_track_is_named_apart_from_a_plan_route():
    assert intent.needs_a_track(intent.TRACK_ROUTE)
    assert not intent.needs_a_track("plan:cs")
    assert not intent.needs_a_track("regulation")


# The same five names written without the article ال: a student typing in a hurry drops it.
SHORT_NAMES = (
    ("وش مستوى ٤ في هندسة برمجيات", "swe"),
    ("وش مواد مستوى ٣ في هندسة حاسب", "ce"),
    ("وش مقررات مستوى ٥ في علوم حاسب", "cs"),
    ("وش متطلبات نظم معلومات", "is"),
    ("وش مواد مستوى ٦ في تقنية معلومات مسار الأمن السيبراني", "it-cyber"),
)


@pytest.mark.parametrize(("question", "program"), SHORT_NAMES)
def test_a_programme_name_without_the_article_routes_the_same(question, program):
    assert intent.detect_plan_route(question) == f"plan:{program}"


def test_a_track_name_without_the_article_routes_the_same_too():
    assert intent.detect_plan_route("وش مواد مسار الشبكات") == "plan:it-network-iot"


def test_the_vocabulary_is_one_tuple_of_names_and_plan_ids():
    """The programme names live in one place, so a name cannot be routed without being listed."""
    names = dict(intent.PLAN_PROGRAMMES)

    assert names["هندسة البرمجيات"] == "swe"
    assert names["هندسة الحاسب"] == "ce"
    assert names["علوم الحاسب"] == "cs"
    assert names["نظم المعلومات"] == "is"
    assert names["تقنية المعلومات"] == "it"
    assert dict(intent.PLAN_TRACKS) == {
        "الأمن السيبراني": "it-cyber",
        "مسار الشبكات": "it-network-iot",
        "علم البيانات": "it-dsai",
    }


def test_the_plan_routes_are_the_ids_the_plan_loader_reads():
    assert intent.PLAN_ROUTES == (
        "swe",
        "ce",
        "cs",
        "is",
        "it-cyber",
        "it-network-iot",
        "it-dsai",
    )


def test_a_route_names_its_plan_id_and_nothing_else():
    assert intent.plan_program("plan:cs") == "cs"

    for route in ("regulation", "get_gpa", "reason:graduation", "plan:", "plan:it"):
        with pytest.raises(ValueError):
            intent.plan_program(route)


def test_the_classifier_is_never_offered_a_plan_route():
    """A model that guessed a programme would answer from the wrong plan: only the regex routes it."""
    assert not [route for route in intent.ALLOWED_ROUTES if route.startswith("plan:")]
