export type Citation = {
  title: string;
  article: string;
  url: string;
};

export type ChatErrorKind =
  | "unauthenticated"
  | "invalid"
  | "server_unavailable"
  | "aborted";

/**
 * What an answer rests on: the regulation, the student's own numbers alone, a
 * programme's study plan table, the academic calendar's dated rows, or nothing at all
 * (a greeting, a thanks, or a question outside the assistant's scope).
 */
export type AnswerBasis =
  | "regulation"
  | "student_data"
  | "plan"
  | "calendar"
  | "smalltalk";

/** One earlier turn of the conversation, in the shape the backend accepts. */
export type ChatHistoryTurn = {
  role: "user" | "assistant";
  content: string;
};

/** How many earlier turns travel with a question: the last three exchanges. */
export const MAX_HISTORY_TURNS = 6;

export type SendMessageResult =
  | {
      ok: true;
      kind: "answer";
      answer: string;
      citations: Citation[];
      basis: AnswerBasis;
    }
  | { ok: true; kind: "tool"; tool: string }
  | {
      ok: true;
      kind: "reason";
      tools: string[];
      /** Binds this question to its route; sent back once with the approved values. */
      routeToken: string;
    }
  | { ok: false; error: ChatErrorKind };

export type SendMessageInput = {
  message: string;
  sessionId: string;
  /**
   * The conversation so far: the last few turns, held here and sent with every question.
   * The backend keeps none of it (ADR 0001), so this is the only copy.
   */
  history?: ChatHistoryTurn[];
  signal?: AbortSignal;
  /**
   * Where each piece of the answer is handed as it arrives. With it the reply is read as
   * a stream, and the result is still the whole body: a caller that does not want the text
   * as it arrives reads `/chat` exactly as before.
   */
  onDelta?: (text: string) => void;
};

export type StreamMessageInput = SendMessageInput & {
  /** Each piece of the answer as it arrives, in the order it was written. */
  onDelta: (text: string) => void;
};

export type SendWithDataInput = SendMessageInput & {
  /** One entry per tool the reply named, holding exactly the contract's fields. */
  data: Record<string, unknown>;
  /** The token the reasoning reply carried, unchanged and unread by the browser. */
  routeToken: string;
};

const MODE = process.env.NEXT_PUBLIC_CHAT_MODE === "api" ? "api" : "mock";
const BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/+$/, "");
const TIMEOUT_MS = 30_000;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseCitations(value: unknown): Citation[] | null {
  if (!Array.isArray(value)) {
    return null;
  }

  const citations: Citation[] = [];

  for (const entry of value) {
    if (!isRecord(entry)) {
      return null;
    }

    const { title, article, url } = entry;

    if (typeof title !== "string" || typeof url !== "string") {
      return null;
    }

    // The backend sends the article number as an integer, or null for chunks
    // without one (the annex). Keep it as text for display and storage.
    let articleText: string;

    if (typeof article === "string") {
      articleText = article;
    } else if (typeof article === "number" && Number.isFinite(article)) {
      articleText = String(article);
    } else if (article === null || article === undefined) {
      articleText = "";
    } else {
      return null;
    }

    citations.push({
      title,
      article: articleText,
      url,
    });
  }

  return citations;
}

/**
 * The basis the backend names, and the regulation for anything else: a body without it
 * (an older server) is a regulation answer.
 */
function parseBasis(value: unknown): AnswerBasis {
  return value === "student_data" ||
    value === "plan" ||
    value === "calendar" ||
    value === "smalltalk"
    ? value
    : "regulation";
}

function parseAnswer(body: unknown): SendMessageResult | null {
  if (!isRecord(body)) {
    return null;
  }

  const { answer, citations, basis } = body;

  if (typeof answer !== "string" || !answer.trim()) {
    return null;
  }

  const parsedCitations = parseCitations(citations);

  if (!parsedCitations) {
    return null;
  }

  return {
    ok: true,
    kind: "answer",
    answer,
    citations: parsedCitations,
    basis: parseBasis(basis),
  };
}

function parseTool(body: Record<string, unknown>): SendMessageResult | null {
  const { tool } = body;

  if (typeof tool !== "string" || !tool) {
    return null;
  }

  return { ok: true, kind: "tool", tool };
}

/** A `reason` reply names one to three tools, and the token that binds them to the question. */
const MAX_REASON_TOOLS = 3;

function parseReason(body: Record<string, unknown>): SendMessageResult | null {
  const { tools, route_token: routeToken } = body;

  if (
    !Array.isArray(tools) ||
    tools.length < 1 ||
    tools.length > MAX_REASON_TOOLS ||
    !tools.every((tool) => typeof tool === "string" && tool.length > 0)
  ) {
    return null;
  }

  // Without the token the approved values could not be sent back, so a reply that lacks it
  // is not a reasoning reply the website can act on.
  if (typeof routeToken !== "string" || !routeToken) {
    return null;
  }

  return { ok: true, kind: "reason", tools, routeToken };
}

/** A body without `type` is an answer, as the contract says. */
export function parseChatResponse(body: unknown): SendMessageResult | null {
  if (!isRecord(body)) {
    return null;
  }

  if (body.type === "tool") {
    return parseTool(body);
  }

  if (body.type === "reason") {
    return parseReason(body);
  }

  if (body.type === undefined || body.type === "answer") {
    return parseAnswer(body);
  }

  return null;
}

/** One POST to the API, with the same timeout and error codes for both endpoints. */
async function post(
  path: string,
  payload: unknown,
  signal?: AbortSignal,
): Promise<SendMessageResult> {
  if (signal?.aborted) {
    return { ok: false, error: "aborted" };
  }

  const controller = new AbortController();
  let timedOut = false;

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TIMEOUT_MS);

  const forwardAbort = () => controller.abort();
  signal?.addEventListener("abort", forwardAbort, { once: true });

  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (response.status === 200) {
      let body: unknown = null;

      try {
        body = await response.json();
      } catch {
        return { ok: false, error: "server_unavailable" };
      }

      return parseChatResponse(body) ?? { ok: false, error: "server_unavailable" };
    }

    if (response.status === 401) {
      return { ok: false, error: "unauthenticated" };
    }

    if (response.status === 422) {
      return { ok: false, error: "invalid" };
    }

    return { ok: false, error: "server_unavailable" };
  } catch {
    if (signal?.aborted) {
      return { ok: false, error: "aborted" };
    }

    if (timedOut) {
      return { ok: false, error: "server_unavailable" };
    }

    return { ok: false, error: "server_unavailable" };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", forwardAbort);
  }
}

/** One frame of the event stream: its event name and its JSON body. */
type StreamFrame = { event: string; data: string };

/** The complete frames `buffer` holds, and the part of a frame that has not ended. */
function takeFrames(buffer: string): { frames: StreamFrame[]; rest: string } {
  const frames: StreamFrame[] = [];
  let rest = buffer;

  for (;;) {
    const end = rest.indexOf("\n\n");

    if (end < 0) {
      return { frames, rest };
    }

    const frame = parseFrame(rest.slice(0, end));

    rest = rest.slice(end + 2);

    if (frame) {
      frames.push(frame);
    }
  }
}

function parseFrame(block: string): StreamFrame | null {
  let event = "message";
  const data: string[] = [];

  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      data.push(line.slice("data:".length).replace(/^ /, ""));
    }
  }

  return data.length === 0 ? null : { event, data: data.join("\n") };
}

/** The error code the backend streams, as the kind this module reports. */
function errorKindOf(detail: unknown): ChatErrorKind {
  if (detail === "invalid") {
    return "invalid";
  }

  if (detail === "unauthenticated") {
    return "unauthenticated";
  }

  return "server_unavailable";
}

/**
 * What one frame means: a delta is handed to the callback, a final or an error ends the
 * call, and an event this client does not know changes nothing.
 */
function frameResult(
  frame: StreamFrame,
  onDelta: (text: string) => void,
): SendMessageResult | null {
  let payload: unknown;

  try {
    payload = JSON.parse(frame.data);
  } catch {
    return { ok: false, error: "server_unavailable" };
  }

  if (frame.event === "delta") {
    if (isRecord(payload) && typeof payload.text === "string") {
      onDelta(payload.text);
    }

    return null;
  }

  if (frame.event === "final") {
    return parseChatResponse(payload) ?? { ok: false, error: "server_unavailable" };
  }

  if (frame.event === "error") {
    return {
      ok: false,
      error: errorKindOf(isRecord(payload) ? payload.detail : undefined),
    };
  }

  return null;
}

/** One POST whose reply is read as it arrives, one event frame at a time. */
async function postStream(
  path: string,
  payload: unknown,
  onDelta: (text: string) => void,
  signal?: AbortSignal,
): Promise<SendMessageResult> {
  if (signal?.aborted) {
    return { ok: false, error: "aborted" };
  }

  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;

  // The limit is the wait between two pieces, not the whole answer: an answer that is
  // still arriving is not a stalled one, and a stream that goes quiet is.
  const restartTimer = () => {
    clearTimeout(timer);
    timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  };

  restartTimer();

  const forwardAbort = () => controller.abort();
  signal?.addEventListener("abort", forwardAbort, { once: true });

  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (response.status === 401) {
      return { ok: false, error: "unauthenticated" };
    }

    if (response.status === 422) {
      return { ok: false, error: "invalid" };
    }

    if (response.status !== 200 || !response.body) {
      return { ok: false, error: "server_unavailable" };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    for (;;) {
      const { done, value } = await reader.read();

      if (done) {
        // The connection closed with no final body: the answer never landed.
        return { ok: false, error: "server_unavailable" };
      }

      restartTimer();
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

      const taken = takeFrames(buffer);
      buffer = taken.rest;

      for (const frame of taken.frames) {
        const result = frameResult(frame, onDelta);

        if (result) {
          // The final body, or the code the answer failed with: nothing more is read.
          void reader.cancel().catch(() => {});
          return result;
        }
      }
    }
  } catch {
    if (signal?.aborted) {
      return { ok: false, error: "aborted" };
    }

    return { ok: false, error: "server_unavailable" };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", forwardAbort);
  }
}

/** The name of the field the answer is in, with the quote that opens it. */
const ANSWER_FIELD = /"answer"\s*:\s*"/;

/** The escapes a JSON string carries, and what each one stands for. */
const ESCAPES: Record<string, string> = {
  '"': '"',
  "\\": "\\",
  "/": "/",
  b: "\b",
  f: "\f",
  n: "\n",
  r: "\r",
  t: "\t",
};

/** What to show of a reply that is still arriving. */
export function readableAnswer(buffer: string): string {
  const text = buffer.replace(/^\uFEFF/, "");
  const field = ANSWER_FIELD.exec(text);

  if (!field) {
    // A reply with no answer field yet: nothing is shown of the JSON object it will
    // become, and a reply that is not JSON at all (a plan, a calendar or a small-talk
    // answer, which arrives whole) is shown as it is.
    return text.trimStart().startsWith("{") ? "" : text;
  }

  return decodeJsonString(text, field.index + field[0].length);
}

/** The JSON string from `start` on, decoded as far as it is complete. */
function decodeJsonString(text: string, start: number): string {
  let shown = "";
  let index = start;

  while (index < text.length) {
    const char = text[index];

    if (char === '"') {
      // The answer's closing quote: the rest of the reply is not the answer.
      return shown;
    }

    if (char !== "\\") {
      shown += char;
      index += 1;
      continue;
    }

    const next = text[index + 1];

    if (next === undefined) {
      // Half an escape: showing it now would show the backslash the student never wrote.
      return shown;
    }

    if (next === '"' && index + 2 === text.length) {
      // A quote escape at the very end is ambiguous: it may be an escaped quote inside the
      // answer, or half of a `\\"`, a literal backslash and the closing quote. The next
      // piece settles it, so nothing is decoded past it yet.
      return shown;
    }

    if (next === "u") {
      const hex = text.slice(index + 2, index + 6);

      if (hex.length < 4) {
        return shown;
      }

      shown += /^[0-9a-fA-F]{4}$/.test(hex)
        ? String.fromCharCode(parseInt(hex, 16))
        : hex;
      index += 6;
      continue;
    }

    shown += ESCAPES[next] ?? next;
    index += 2;
  }

  return shown;
}

export async function sendMessage({
  message,
  sessionId,
  history = [],
  signal,
  onDelta,
}: SendMessageInput): Promise<SendMessageResult> {
  // A caller that wants the text as it arrives reads the stream, and gets the same body:
  // the route answers with it, so the reply means exactly what it meant before.
  if (onDelta) {
    return streamMessage({ message, sessionId, history, signal, onDelta });
  }

  if (MODE === "mock") {
    const { mockSendMessage } = await import("./chatMock");
    return mockSendMessage({ message, sessionId, history, signal });
  }

  return post("/chat", { message, session_id: sessionId, history }, signal);
}

/**
 * Sends a question and reads the answer as it arrives.
 *
 * The reply is the model's raw text, streamed as server-sent events: each `delta` event is
 * handed to `onDelta` in order, and the promise resolves with the `final` body — the body
 * `/chat` returns — once it lands, which is where the citations are. An `error` event
 * resolves with its code instead, and an aborted request resolves with `aborted`, after the
 * pieces already handed over: a stopped answer keeps what arrived.
 *
 * `fetch` and a ReadableStream reader are used rather than `EventSource`, because the
 * request is a POST with a body.
 */
export async function streamMessage({
  message,
  sessionId,
  history = [],
  signal,
  onDelta,
}: StreamMessageInput): Promise<SendMessageResult> {
  if (MODE === "mock") {
    const { mockSendMessage } = await import("./chatMock");
    const result = await mockSendMessage({ message, sessionId, history, signal });

    // The mock answers in one piece, as a reply with no text of its own streams none.
    if (result.ok && result.kind === "answer" && !signal?.aborted) {
      onDelta(result.answer);
    }

    return result;
  }

  return postStream(
    "/chat/stream",
    { message, session_id: sessionId, history },
    onDelta,
    signal,
  );
}

/**
 * Sends the values the student approved, once, for one question. Called only from the
 * consent card's approve button; nothing else reaches `/chat/with-data`.
 */
export async function sendWithData({
  message,
  sessionId,
  data,
  routeToken,
  signal,
}: SendWithDataInput): Promise<SendMessageResult> {
  if (MODE === "mock") {
    const { mockSendWithData } = await import("./chatMock");
    return mockSendWithData({ message, sessionId, data, routeToken, signal });
  }

  return post(
    "/chat/with-data",
    { message, session_id: sessionId, data, route_token: routeToken },
    signal,
  );
}
