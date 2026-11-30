"""A follow-up question becomes one that stands on its own.

The website sends the conversation so far with every question (`app/main.py`'s `history`), and
that history reaches the answer's prompt — but routing and retrieval read the message alone. A
student's second turn («وإذا عندي عذر؟») therefore arrived at the router and the retriever with
nothing to resolve its subject: it was routed as a bare regulation question and retrieved as one, and
the answer could only be about whatever the retrieval happened to return.

This module closes that gap with one short model call, made only when there is history to read:
the follow-up is rewritten into a question that stands on its own («كم نسبة الحرمان وهل يقبل العذر
عن الغياب؟»), and that text is what routing and retrieval read. With no history there is nothing
to resolve, so no call is made and the question is returned unchanged.

The rewrite is a convenience and never a dependency. A call that fails, a reply that carries no
usable question, and a rewrite over the contract's limit all return the student's own message, so a
rewrite failure costs the resolution and never the answer: it is the behaviour the endpoint had
before this module existed, not a 503.

The rewrite never replaces the question a route token is issued for (`app/route_token.py`):
`/chat/with-data` sends the same text back, so the token is signed over the student's original
message and only routing and retrieval read the rewritten one.

The client, the model and the JSON mode come from the endpoint's own client and
`gateway.chat_request`, so the thinking mode and the JSON placement stay the ones every other call
makes. Only the two lengths and whether a rewrite happened are logged — never the question, the
history or the reply.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from typing import Any

import answer
import gateway

LOGGER = logging.getLogger(__name__)

# A rewrite is one short question: a model that cannot answer in six seconds is no better than the
# question the student already asked, and the student is waiting for the answer.
FOLLOWUP_TIMEOUT_SECONDS = 6.0

# The rewrite is a question and not an answer, so its output limit is a question's worth: this stops
# a model that decides to explain itself, or to answer the question it was asked to rewrite.
FOLLOWUP_MAX_TOKENS = 160

# How much of the conversation the rewrite reads. The endpoint caps the history at six turns; an old
# answer is the longest thing a conversation carries, and left whole it would crowd out the question.
MAX_TURNS = 6
TURN_CHARS = 400

# One JSON object, so the JSON mode the gateway sends is what the reply is read as: a reply cut off
# at the output limit is not JSON and the question stands as the student asked it.
SYSTEM_PROMPT = "\n".join(
    [
        "You rewrite one follow-up message from a King Saud University student into one question "
        "that stands on its own.",
        'Reply with one JSON object and nothing else: {"question": "<the standalone question>"}',
        "",
        "The earlier turns of the conversation are context: they say what the follow-up is about, "
        "and the follow-up's own words are the question to complete.",
        "Rewrite the last message so that it asks the same thing, with the subject the earlier turns "
        "name, in the student's own language.",
        "",
        "Rules:",
        "- Change only what the follow-up leaves out. Keep its own words and its own subject.",
        "- Never answer the question, and never add a question it does not ask.",
        "- One short question: no explanation, no answer, no greeting.",
        "- A message that already stands on its own is repeated unchanged.",
    ]
)


def resolve(message: str, history: Sequence[dict] | None, *, client, config) -> str:
    """`message` as one question that stands on its own, or `message` itself.

    `history` is the conversation so far, as the website sends it: the earlier turns are context for
    what the follow-up asks about, and the rewrite completes it. It is never a source of a fact, and it
    is never part of the question the rewrite returns.

    This never raises. No history, a failed call, a reply that names no question, and a rewrite over
    the contract's limit all return `message`, so a rewrite failure degrades to the question the student
    asked rather than to a 503.
    """
    if not history:
        return message

    try:
        rewritten = _asked_question(message, history, client=client, config=config)
    except Exception:  # network, timeout, a reply that is not the JSON asked for
        LOGGER.info("follow-up rewrite failed; the question stands as asked")
        return message

    # Only the two lengths and whether a rewrite happened: never the question or the reply.
    LOGGER.info(
        "follow-up rewrite: %d chars asked, %d chars resolved, rewritten=%s",
        len(message),
        len(rewritten),
        rewritten != message.strip(),
    )
    return rewritten


def _asked_question(
    message: str, history: Sequence[dict], *, client, config
) -> str:
    """Call the model once and read its question; anything unusable is a ValueError.

    The JSON mode and the thinking mode come from the gateway module: a rewrite cut off at the output
    limit is not a question, so this call takes the answer's ``extra_body`` form and the reply is read as
    text rather than as a schema.
    """
    response = client.invoke(
        _messages(message, history),
        model=config.model,
        # Not config.temperature: the same follow-up must resolve the same way every time.
        temperature=0.0,
        max_tokens=FOLLOWUP_MAX_TOKENS,
        timeout=FOLLOWUP_TIMEOUT_SECONDS,
        **gateway.chat_request(config, truncated_reply_ok=True),
    )
    return _usable(_reply_question(_content(response)))


def _messages(message: str, history: Sequence[dict]) -> list[dict]:
    """The system prompt, the earlier turns in their own order, and the follow-up."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *_turns(history),
        {"role": "user", "content": message},
    ]


def _turns(history: Sequence[Any]) -> list[dict]:
    """The earlier turns as ordinary prompt messages: role and content, nothing else.

    A turn without a usable role or content is dropped, and an old answer is cut to TURN_CHARS: a
    direct caller passing either gets a conversation that still resolves, rather than a broken prompt.
    """
    turns: list[dict] = []
    for turn in history[-MAX_TURNS:]:
        if isinstance(turn, Mapping):
            role, content = turn.get("role"), turn.get("content")
        else:
            role, content = getattr(turn, "role", None), getattr(turn, "content", None)
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        content = content.strip()
        if not content:
            continue
        turns.append({"role": role, "content": content[:TURN_CHARS]})
    return turns


def _content(response) -> str:
    """The reply's text, or a ValueError when there is none."""
    content = getattr(response, "content", None)

    if not isinstance(content, str):
        raise ValueError("the reply had no text")

    return content


def _reply_question(content: str) -> str:
    """The question in the reply, even when the model wrapped it in a sentence."""
    text = content.strip()
    if not text:
        raise ValueError("the reply was empty")

    try:
        value = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")

        if start < 0 or end <= start:
            raise ValueError("the reply was not JSON") from None

        value = json.loads(text[start : end + 1])

    question = value.get("question") if isinstance(value, dict) else None

    if not isinstance(question, str) or not question.strip():
        raise ValueError("the reply named no question")

    return question


def _usable(question: str) -> str:
    """The rewrite as the question a route is read for; one the contract refuses is a ValueError.

    The endpoint refuses a question over MAX_QUESTION_CHARS and answer_question refuses an empty one, so a
    rewrite that would be refused is not used: the student's own question is answered instead.
    """
    question = question.strip()

    if not question:
        raise ValueError("the reply named no question")

    if len(question) > answer.MAX_QUESTION_CHARS:
        raise ValueError("the reply was longer than a question")

    return question
