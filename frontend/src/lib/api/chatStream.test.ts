import { afterEach, describe, expect, it, vi } from "vitest";

import { readableAnswer } from "@/lib/api/chat";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

/** One server-sent event, as the backend writes it. */
function event(name: string, payload: unknown): string {
  return `event: ${name}\ndata: ${JSON.stringify(payload)}\n\n`;
}

/** A body the reader consumes frame by frame, then sees end. */
function bodyOf(frames: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();

  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const frame of frames) {
        controller.enqueue(encoder.encode(frame));
      }

      controller.close();
    },
  });
}

const FINAL = {
  type: "answer",
  answer: "الحد الأدنى 2,75 (المادة 62).",
  citations: [{ title: "لائحة", article: 62, url: "https://example" }],
  basis: "regulation",
};

function apiMode() {
  vi.stubEnv("NEXT_PUBLIC_CHAT_MODE", "api");
  vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example");
  vi.resetModules();
}

describe("reading the streamed answer", () => {
  it("hands each delta to the callback in order, then resolves with the final body", async () => {
    apiMode();

    const fetchMock = vi.fn(async () =>
      new Response(
        bodyOf([
          event("delta", { text: '{"supported": true, "ans' }),
          event("delta", { text: 'wer": "الحد الأدنى ' }),
          event("delta", { text: '2,75 (المادة 62)."}' }),
          event("final", FINAL),
        ]),
        { status: 200, headers: { "Content-Type": "text/event-stream" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const { streamMessage } = await import("@/lib/api/chat");
    const pieces: string[] = [];

    const result = await streamMessage({
      message: "كم المعدل المطلوب؟",
      sessionId: "s-1",
      onDelta: (text) => pieces.push(text),
    });

    // The model's raw text, in the order it arrived: the client renders from the
    // answer field of it, and the deltas themselves are never the answer.
    expect(pieces).toEqual([
      '{"supported": true, "ans',
      'wer": "الحد الأدنى ',
      '2,75 (المادة 62)."}',
    ]);

    expect(result).toEqual({
      ok: true,
      kind: "answer",
      answer: "الحد الأدنى 2,75 (المادة 62).",
      citations: [{ title: "لائحة", article: "62", url: "https://example" }],
      basis: "regulation",
    });

    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];

    expect(url).toBe("https://api.example/chat/stream");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(String(init.body))).toEqual({
      message: "كم المعدل المطلوب؟",
      session_id: "s-1",
      history: [],
    });
  });

  it("resolves with the final body of a reply that has no text to stream", async () => {
    apiMode();

    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          bodyOf([event("final", { type: "tool", tool: "get_gpa", args: {} })]),
          { status: 200 },
        ),
      ),
    );

    const { streamMessage } = await import("@/lib/api/chat");
    const pieces: string[] = [];

    const result = await streamMessage({
      message: "ما معدلي؟",
      sessionId: "s-1",
      onDelta: (text) => pieces.push(text),
    });

    expect(pieces).toEqual([]);
    expect(result).toEqual({ ok: true, kind: "tool", tool: "get_gpa" });
  });

  it("resolves with the error code of an error event", async () => {
    apiMode();

    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(bodyOf([event("error", { detail: "unavailable" })]), {
          status: 200,
        }),
      ),
    );

    const { streamMessage } = await import("@/lib/api/chat");

    expect(
      await streamMessage({
        message: "س",
        sessionId: "s-1",
        onDelta: () => {},
      }),
    ).toEqual({ ok: false, error: "server_unavailable" });
  });

  it("keeps the partial text of a request that is aborted", async () => {
    apiMode();

    const controller = new AbortController();
    let fail: (() => void) | null = null;

    const fetchMock = vi.fn(async (_url: string, init: RequestInit) => {
      const body = new ReadableStream<Uint8Array>({
        start(pushed) {
          pushed.enqueue(
            new TextEncoder().encode(event("delta", { text: "الحد الأدنى " })),
          );
          // The rest of the answer never arrives: the reader waits for it.
          fail = () => pushed.error(new DOMException("aborted", "AbortError"));
        },
      });

      init.signal?.addEventListener("abort", () => fail?.());

      // Only what the reader uses: the status and the body it reads.
      return { status: 200, body } as unknown as Response;
    });
    vi.stubGlobal("fetch", fetchMock);

    const { streamMessage } = await import("@/lib/api/chat");
    const pieces: string[] = [];

    const result = await streamMessage({
      message: "س",
      sessionId: "s-1",
      signal: controller.signal,
      onDelta: (text) => {
        pieces.push(text);
        controller.abort();
      },
    });

    expect(pieces).toEqual(["الحد الأدنى "]);
    expect(result).toEqual({ ok: false, error: "aborted" });
  });
});

describe("what to show of a reply that is still arriving", () => {
  it("shows nothing of the JSON reply until its answer field begins", () => {
    expect(readableAnswer("")).toBe("");
    expect(readableAnswer('{"supp')).toBe("");
    expect(readableAnswer('{"supported": true, "ans')).toBe("");
    expect(readableAnswer('{"supported": true, "answer": ')).toBe("");
  });

  it("shows the answer as it arrives, from the field it is in", () => {
    expect(readableAnswer('{"supported": true, "answer": "ال')).toBe("ال");
    expect(readableAnswer('{"supported": true, "answer": "الحد الأدنى 2,75')).toBe(
      "الحد الأدنى 2,75",
    );
    // The rest of the reply after the answer's closing quote is not the answer.
    expect(readableAnswer('{"supported": true, "answer": "نص"')).toBe("نص");
    expect(readableAnswer('{"supported": true, "answer": "نص", "x": 1}')).toBe(
      "نص",
    );
  });

  it("reads the answer field wherever it is, and whatever surrounds it", () => {
    expect(readableAnswer('{"answer": "نص", "supported": true}')).toBe("نص");
    expect(readableAnswer('{"answer":"نص"}')).toBe("نص");
  });

  it("decodes an escape it has wholly received, and waits for half of one", () => {
    expect(readableAnswer('{"answer": "سطر\\nسطر')).toBe("سطر\nسطر");
    expect(readableAnswer('{"answer": "قال \\"نص\\"')).toBe('قال "نص');
    expect(readableAnswer('{"answer": "\\u0627')).toBe("ا");
    // Half an escape is not shown as its own text: the next piece completes it.
    expect(readableAnswer('{"answer": "سطر\\')).toBe("سطر");
    expect(readableAnswer('{"answer": "\\u06')).toBe("");
  });

  it("shows a reply that is not JSON at all as it is", () => {
    // A plan, a calendar and a small-talk answer arrive whole, with no JSON around them.
    expect(readableAnswer("باقي لك 6 ساعات.")).toBe("باقي لك 6 ساعات.");
  });
});
