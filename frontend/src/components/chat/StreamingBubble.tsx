"use client";

import { useLanguage } from "@/components/LanguageProvider";
import { BrandMark } from "@/components/icons";

type StreamingBubbleProps = {
  /** The answer as it has arrived so far. */
  text: string;
};

/**
 * The answer while it arrives. It carries no citation and no control of its own: the
 * citations arrive with the final body, and stopping a reply is the composer's job.
 */
export function StreamingBubble({ text }: StreamingBubbleProps) {
  const { t } = useLanguage();

  return (
    <div className="flex items-start gap-2.5">
      <BrandMark className="mt-0.5 h-7 w-7 shrink-0" />

      <div className="min-w-0 max-w-[92%] flex-1">
        <div className="rounded-2xl rounded-es-md bg-surface px-4 py-3 ring-1 ring-slate-200">
          <span className="sr-only">{t.chat.assistant}: </span>
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink" dir="auto">
            {text}
          </p>
        </div>
      </div>
    </div>
  );
}
