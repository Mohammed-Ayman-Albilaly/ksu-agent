#!/usr/bin/env python3
"""Greetings, thanks, and questions this assistant does not cover.

A student opens a conversation with «السلام عليكم», says «يعطيك العافية» after an answer, and
sometimes asks something the regulation, the plans and the calendar have nothing to say about («وش أفضل
مطعم في الرياض؟»). None of those is a regulation question, so retrieval had nothing to retrieve and the
answer could only be the fallback that says the regulation does not carry it — which is true and unhelpful.

This module answers them with fixed text and no model call at all: one greeting reply, one thanks reply,
and one out-of-scope reply that says briefly what the assistant does cover and offers to help with a
regulation, a plan or a calendar question. Nothing is retrieved, no article is cited, and no path that reads
the regulation, a plan or the calendar is called, so a reply here can never carry a claim about any of them.

The words are this module's own, and `app/intent.py`'s route (`detect_smalltalk_route`) is this module's
test, so the route and the reply cannot disagree about what a greeting is. A greeting is a greeting only as
the whole message: «هلا، كيف أقدم على اختبار بديل؟» is a regulation question with a greeting in front of
it, so it keeps the regulation's route and its answer, because answering it with a greeting would lose the
question the student actually asked.
"""

from __future__ import annotations

import re

import plans_answer

GREETING = "greeting"
THANKS = "thanks"
OUT_OF_SCOPE = "out_of_scope"

# The three replies, in the Saudi dialect a student speaks: short, one paragraph, and with no claim
# about any article — there is no source behind them and the website says so.
GREETING_REPLY = (
    "هلا والله، حياك الله! أنا معك، اسأل عن لائحة الدراسة والاختبارات أو عن خطتك الدراسية "
    "أو عن موعد في التقويم الجامعي وأفيدك."
)

THANKS_REPLY = "العفو، والله يعافيك! أي وقت تحتاجني فيه أنا موجود."

OUT_OF_SCOPE_REPLY = (
    "هذا خارج اللي أغطيه، أنا أساعدك في لائحة الدراسة والاختبارات والخطة الدراسية "
    "والتقويم الجامعي لطلاب كلية علوم الحاسب والمعلومات. تبي تسأل عن مادة في اللائحة أو عن "
    "خطتك أو عن موعد في التقويم؟"
)

# The words a greeting is made of. The whole message must be one of these: a greeting with a question
# after it is the question, so it keeps the regulation's route.
_GREETING = re.compile(
    r"(?:(?:ال)?سلام\s*عليكم(?:\s*(?:و)?\s*رحم(?:ه|ة)\s*(?:ال)?له)?(?:\s*(?:و)?\s*بركات(?:ه|ة))?"
    r"|(?:يا\s*)?هلا(?:\s*والله)?"
    r"|(?:يا\s*)?مرحبا"
    r"|(?:اهلا|أهلا)(?:\s*وسهلا)?"
    r"|صباح\s*(?:ال)?(?:خير|نور)"
    r"|مساء\s*(?:ال)?(?:خير|نور)"
    r"|حياك(?:\s*الله)?"
    r"|hi|hello|hey|good\s+(?:morning|evening))"
)

# The words a thanks is made of, and the whole message must be one of these too: «شكرا، وش معدلي؟» is
# a question the student asked after thanking, so it keeps the regulation's route.
_THANKS = re.compile(
    r"(?:(?:ال)?له\s*)?(?:"
    r"شكرا(?:\s*(?:جزيلا|لك|لكم|للمتابعه))?"
    r"|(?:ال)?شكر\s*(?:لك|لكم|لله)"
    r"|مشكور(?:ه|ة)?"
    r"|يعطيك\s*(?:ال)?عافي(?:ه|ة)"
    r"|يعافيك(?:\s*(?:ال)?عافي(?:ه|ة))?"
    r"|جزاك\s*(?:ال)?له\s*خير(?:ا)?"
    r"|تسلم(?:ين)?"
    r"|thanks|thank\s+you|thx|much\s+appreciated"
    r")"
)

# What a question names when this assistant has nothing to say about it: a restaurant, a poem, a joke,
# a film, a song, a match, a team, the weather, a recipe, a hotel, a trip. The word is matched whole, so
# «شعري» and «مطاعمنا» are not the words here, and a regulation question never carries one of them.
#
# A leading preposition is part of how a student writes the word — «بالهلال» is «الهلال» with a «ب» in
# front — so it is allowed here rather than made a separate word. A club is named the way a student names
# it: «الهلال» and «النصر» are teams, so a question about them is a question about football.
_OFF_TOPIC = re.compile(
    r"(?<![\u0621-\u064a])(?:ب|ل|ك|ف)?(?:ال)?(?:"
    r"مطعم|مطاعم|قصيد(?:ه|ة)|شعر|نكت(?:ه|ة)|فيلم|افلام"
    r"|اغني(?:ه|ة)|اغاني|مبارا(?:ه|ة)|مباريات"
    r"|كور(?:ه|ة)|سياح(?:ه|ة)|فندق|مطار|طبخ|وصف(?:ه|ة)|قهو(?:ه|ة)|طقس"
    r"|هلال|نصر|اتحاد|شباب|اهلي|دوري|منتخب|لاعب|ملعب"
    r"|movie|film|restaurant|poem|joke|song|weather|recipe|football|match"
    r")(?![\u0621-\u064a])"
)


# What makes a message a question rather than a thanks with words after it: a question mark, or a
# question word. «شكرا لك» carries neither and is a thanks; «شكرا، وش معدلي؟» carries both.
_ASKS = re.compile(r"[?\u061f]|وش|ايش|كيف|متى|كم|ليش|هل|اين|أي|ماذا")


def route_for(message: str) -> str | None:
    """Which of the three replies a message takes, or None when it is a question of ours.

    A greeting or a thanks must be the whole message, because a student who says «شكرا» and then asks
    something is asking the question: a greeting with a question after it is the question, which keeps its own
    route. A question outside the scope is one that names what this assistant has nothing to say about.
    """
    text = _plain(message)

    if not text:
        return None

    if _GREETING.fullmatch(text):
        return GREETING

    if _THANKS.fullmatch(text):
        return THANKS

    # «شكرا لك على المساعدة» is a thanks with a few words after it and no question, so it is
    # still a thanks; «شكرا، وش معدلي؟» carries a question and keeps the regulation's route.
    if _THANKS.match(text) and not _ASKS.search(text):
        return THANKS

    if _OFF_TOPIC.search(text):
        return OUT_OF_SCOPE

    return None


def reply(message: str) -> str:
    """The fixed reply for one message: a greeting, a thanks, or the out-of-scope reply.

    No model is called and nothing is retrieved, so the reply is the same text every time and carries no
    claim about any article. A message that names none of the three gets the out-of-scope reply, which says
    what this assistant does cover: the caller asks this module only for a message it routed here.
    """
    return {
        GREETING: GREETING_REPLY,
        THANKS: THANKS_REPLY,
        OUT_OF_SCOPE: OUT_OF_SCOPE_REPLY,
    }.get(route_for(message) or OUT_OF_SCOPE, OUT_OF_SCOPE_REPLY)


def _plain(message: str) -> str:
    """The message with no marks and no punctuation, in the form the words are matched in.

    `plans_answer.normalise` is the project's one normaliser — the marks, the alef forms, the Arabic
    digits and the case — so «أهلاً» and «اهلا» are the same greeting and «مرحبًا» is one too. The
    punctuation is replaced by a space rather than dropped, so «شكرا!» reads as the word «شكرا».
    """
    text = plans_answer.normalise(message)

    return " ".join(re.sub(r"[^\w\s]+", " ", text).split())
