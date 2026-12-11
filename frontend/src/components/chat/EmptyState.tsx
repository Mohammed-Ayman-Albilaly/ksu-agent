"use client";

import { useCallback, useEffect, useState } from "react";
import { useLanguage } from "@/components/LanguageProvider";
import { BrandMark } from "@/components/icons";
import { detectExtension, type ExtensionStatus } from "@/lib/extension";

// Built from the same commit by `npm run prebuild` (frontend/scripts/copy-extension.mjs).
export const EXTENSION_DOWNLOAD_URL = "/downloads/ksu-agent-extension.zip";

// Chrome blocks links to its own pages, so this address is shown to copy, never linked.
const EXTENSIONS_PAGE = "chrome://extensions";

type EmptyStateProps = {
  firstName: string;
  onSelect: (question: string) => void;
  disabled: boolean;
};

export function EmptyState({ firstName, onSelect, disabled }: EmptyStateProps) {
  const { t } = useLanguage();
  const greeting = t.chat.empty.greeting.replace("{name}", firstName);
  const [extension, setExtension] = useState<ExtensionStatus | null>(null);
  const [copied, setCopied] = useState(false);
  const [checkCount, setCheckCount] = useState(0);

  const recheck = useCallback(() => setCheckCount((count) => count + 1), []);

  const copyAddress = useCallback(() => {
    void navigator.clipboard
      ?.writeText(EXTENSIONS_PAGE)
      .then(() => setCopied(true))
      .catch(() => setCopied(false));
  }, []);

  useEffect(() => {
    let active = true;

    const refresh = () => {
      void detectExtension().then((status) => {
        if (active) {
          setExtension(status);
        }
      });
    };

    refresh();
    window.addEventListener("focus", refresh);

    return () => {
      active = false;
      window.removeEventListener("focus", refresh);
    };
  }, [checkCount]);

  return (
    <div className="mx-auto w-full max-w-xl text-center">
      <BrandMark className="mx-auto h-12 w-12" />

      <h2 className="mt-4 text-xl font-bold leading-snug text-navy sm:text-2xl">
        {greeting}
      </h2>

      <p className="mt-2 text-sm leading-relaxed text-muted">
        {t.chat.empty.note}
      </p>

      <div className="mt-6 flex flex-wrap justify-center gap-2">
        {t.chat.empty.suggestions.map((question) => (
          <button
            key={question}
            type="button"
            onClick={() => onSelect(question)}
            disabled={disabled}
            className="rounded-full border border-slate-200 bg-white px-3.5 py-2 text-start text-xs leading-relaxed text-ink transition-colors hover:border-teal/50 hover:bg-surface disabled:opacity-60"
          >
            {question}
          </button>
        ))}
      </div>

      {extension ? (
        <div
          aria-live="polite"
          className="mx-auto mt-5 max-w-md rounded-xl border border-slate-200 bg-surface px-4 py-3 text-start"
        >
          <p className="text-xs font-medium leading-relaxed text-ink">
            {extension.installed
              ? t.chat.extension.connected.replace(
                  "{version}",
                  extension.version,
                )
              : t.chat.extension.install}
          </p>

          {extension.installed ? (
            <p className="mt-1 text-[11px] leading-relaxed text-muted">
              {extension.categoriesAllowed.length > 0
                ? `${t.chat.extension.allowed} ${extension.categoriesAllowed
                    .map((category) => t.chat.categories[category])
                    .join(t.chat.extension.separator)}`
                : t.chat.extension.noneAllowed}
            </p>
          ) : (
            <>
              <p className="mt-1 text-[11px] leading-relaxed text-muted">
                {t.chat.extension.installNote}
              </p>

              <a
                href={EXTENSION_DOWNLOAD_URL}
                download
                className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg bg-navy px-4 text-xs font-semibold text-white transition-colors hover:bg-navy/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
              >
                <svg
                  aria-hidden="true"
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M12 3v12" />
                  <path d="m7 10 5 5 5-5" />
                  <path d="M5 21h14" />
                </svg>
                {t.chat.extension.download}
              </a>

              <p className="mt-3 text-[11px] font-semibold text-ink">
                {t.chat.extension.stepsTitle}
              </p>
              <ol className="mt-1 list-decimal space-y-1 ps-5 text-[11px] leading-relaxed text-muted">
                {t.chat.extension.steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>

              <div className="mt-2 flex flex-wrap items-center gap-2">
                <code
                  dir="ltr"
                  className="rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] text-ink"
                >
                  {EXTENSIONS_PAGE}
                </code>
                <button
                  type="button"
                  onClick={copyAddress}
                  className="min-h-9 rounded-md border border-slate-200 bg-white px-3 text-[11px] font-medium text-ink transition-colors hover:border-teal/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                >
                  {copied ? t.chat.extension.copied : t.chat.extension.copy}
                </button>
                <button
                  type="button"
                  onClick={recheck}
                  className="min-h-9 rounded-md px-2 text-[11px] font-semibold text-teal-deep underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal"
                >
                  {t.chat.extension.recheck}
                </button>
              </div>
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
