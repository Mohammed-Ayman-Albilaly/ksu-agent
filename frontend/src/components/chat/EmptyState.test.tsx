import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { EmptyState, EXTENSION_DOWNLOAD_URL } from "@/components/chat/EmptyState";
import { dictionary } from "@/lib/i18n";

vi.mock("@/components/LanguageProvider", () => ({
  useLanguage: () => ({ lang: "ar", setLang: vi.fn(), t: dictionary.ar }),
}));

const detectExtension = vi.fn();

vi.mock("@/lib/extension", () => ({
  detectExtension: () => detectExtension(),
}));

const t = dictionary.ar;

function renderEmptyState() {
  render(<EmptyState firstName="أحمد" onSelect={vi.fn()} disabled={false} />);
}

describe("EmptyState extension card", () => {
  beforeEach(() => {
    detectExtension.mockReset();
  });

  it("offers the download and the install steps when the extension is missing", async () => {
    detectExtension.mockResolvedValue({ installed: false });
    renderEmptyState();

    const link = await screen.findByRole("link", { name: t.chat.extension.download });

    expect(link.getAttribute("href")).toBe(EXTENSION_DOWNLOAD_URL);
    expect(link.hasAttribute("download")).toBe(true);
    for (const step of t.chat.extension.steps) {
      expect(screen.getByText(step)).toBeDefined();
    }
    expect(screen.getByText("chrome://extensions")).toBeDefined();
  });

  it("does not offer the download once the extension is connected", async () => {
    detectExtension.mockResolvedValue({
      installed: true,
      version: "0.1.0",
      categoriesAllowed: [],
    });
    renderEmptyState();

    await screen.findByText(t.chat.extension.noneAllowed);
    expect(screen.queryByRole("link", { name: t.chat.extension.download })).toBeNull();
  });

  it("checks again when the student asks to", async () => {
    detectExtension.mockResolvedValue({ installed: false });
    renderEmptyState();

    const button = await screen.findByRole("button", { name: t.chat.extension.recheck });
    const before = detectExtension.mock.calls.length;

    fireEvent.click(button);

    await waitFor(() => expect(detectExtension.mock.calls.length).toBeGreaterThan(before));
  });

  it("copies the extensions page address instead of linking to it", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    detectExtension.mockResolvedValue({ installed: false });
    renderEmptyState();

    fireEvent.click(await screen.findByRole("button", { name: t.chat.extension.copy }));

    expect(writeText).toHaveBeenCalledWith("chrome://extensions");
    expect(await screen.findByRole("button", { name: t.chat.extension.copied })).toBeDefined();
    expect(screen.queryByRole("link", { name: "chrome://extensions" })).toBeNull();
  });
});
