import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ChatScreen } from "@/components/chat/ChatScreen";
import { dictionary } from "@/lib/i18n";
import type { SendMessageResult } from "@/lib/api/chat";
import { sendMessage, sendWithData } from "@/lib/api/chat";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/components/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "u-1", full_name: "نورة العتيبي", email: "444100001@student.ksu.edu.sa" },
    status: "authenticated",
    logout: vi.fn(),
  }),
}));

vi.mock("@/components/LanguageProvider", () => ({
  useLanguage: () => ({
    lang: "ar",
    setLang: vi.fn(),
    t: dictionary.ar,
  }),
}));

// The functions are mocked; the module's own constants stay real.
vi.mock("@/lib/api/chat", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/chat")>();

  return { ...actual, sendMessage: vi.fn(), sendWithData: vi.fn() };
});

vi.mock("@/lib/extension", async () => {
  const actual =
    await vi.importActual<typeof import("@/lib/extension")>("@/lib/extension");

  return { ...actual, runTool: vi.fn() };
});

const t = dictionary.ar;
const QUESTION = "كم المعدل المطلوب عشان أتخرج؟";
const FINAL_ANSWER = "الحد الأدنى 2,75 (المادة 62).";

type DeltaInput = {
  onDelta?: (text: string) => void;
  signal: AbortSignal;
};

async function ask() {
  await act(async () => {
    fireEvent.change(screen.getByRole("textbox"), { target: { value: QUESTION } });
    fireEvent.click(screen.getByRole("button", { name: t.chat.send }));
  });
}

beforeEach(() => {
  (sendWithData as Mock).mockResolvedValue({
    ok: true,
    kind: "answer",
    answer: FINAL_ANSWER,
    citations: [],
    basis: "regulation",
  });
});

describe("an answer that is still arriving", () => {
  it("grows with the answer field, then is replaced by the final body and its citations", async () => {
    let finish: (result: SendMessageResult) => void = () => {};
    const settled = new Promise<SendMessageResult>((resolve) => {
      finish = resolve;
    });

    (sendMessage as Mock).mockImplementation(
      async ({ onDelta }: DeltaInput) => {
        // The model's raw reply, piece by piece: the JSON is buffered, and the
        // answer inside it is what is rendered.
        onDelta?.('{"supported": true, "ans');
        onDelta?.('wer": "الحد الأدنى ');
        return settled;
      },
    );

    render(<ChatScreen />);
    await ask();

    expect(await screen.findByText("الحد الأدنى")).toBeTruthy();
    // The JSON the reply arrives in is never shown to the student.
    expect(screen.queryByText(/"supported"/)).toBeNull();

    finish?.({
      ok: true,
      kind: "answer",
      answer: FINAL_ANSWER,
      citations: [{ title: "لائحة", article: "62", url: "https://example" }],
      basis: "regulation",
    });

    expect(await screen.findByText(FINAL_ANSWER)).toBeTruthy();
    // The citations arrive with the final body, never with a delta: the sources
    // heading appears only for an answer that carries one.
    expect(screen.getByText(t.chat.sources)).toBeTruthy();
    expect(screen.getByRole("link").getAttribute("href")).toBe("https://example");
  });

  it("keeps the partial answer when the student stops it, with no error bubble", async () => {
    (sendMessage as Mock).mockImplementation(async ({ onDelta, signal }: DeltaInput) => {
      onDelta?.('{"supported": true, "answer": "الحد الأدنى ');
      // The rest of the reply never arrives: stopping aborts the request.
      await new Promise<void>((resolve) => {
        signal.addEventListener("abort", () => resolve(), { once: true });
      });
      return { ok: false, error: "aborted" };
    });

    render(<ChatScreen />);
    await ask();

    expect(await screen.findByText("الحد الأدنى")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: t.chat.stop }));

    await waitFor(() =>
      expect(screen.getByRole("button", { name: t.chat.send })).toBeTruthy(),
    );

    // What arrived stays, the question stays, and nothing failed.
    expect(screen.getByText("الحد الأدنى")).toBeTruthy();
    expect(screen.getByText(QUESTION)).toBeTruthy();
    expect(screen.queryByText(t.chat.errors.unavailable)).toBeNull();
    expect(screen.queryByRole("button", { name: t.chat.retry })).toBeNull();
  });
});
