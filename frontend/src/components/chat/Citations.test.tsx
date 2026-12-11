import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Citations } from "@/components/chat/Citations";
import { dictionary } from "@/lib/i18n";

// The note reads its words from the language provider; the test fixes them to Arabic.
vi.mock("@/components/LanguageProvider", async () => {
  const actual =
    await vi.importActual<typeof import("@/lib/i18n")>("@/lib/i18n");

  return {
    useLanguage: () => ({ lang: "ar", setLang: () => {}, t: actual.dictionary.ar }),
  };
});

const t = dictionary.ar;

const CITATION = {
  title: "لائحة الدراسة والاختبارات",
  article: "25",
  url: "https://dar.ksu.edu.sa/regulations.pdf",
};

describe("the note under an answer with no citations", () => {
  it("says the answer rests on the student's data when that is its basis", () => {
    render(<Citations citations={[]} basis="student_data" />);

    expect(screen.getByText(t.chat.notFromRegulation)).toBeTruthy();
    expect(screen.queryByText(t.chat.noSource)).toBeNull();
  });

  it("keeps today's no-source note for an answer that rests on the regulation", () => {
    render(<Citations citations={[]} basis="regulation" />);

    expect(screen.getByText(t.chat.noSource)).toBeTruthy();
    expect(screen.queryByText(t.chat.notFromRegulation)).toBeNull();
  });

  it("lists the articles it has, whatever the basis", () => {
    render(<Citations citations={[CITATION]} basis="student_data" />);

    expect(screen.getByText(CITATION.title)).toBeTruthy();
    expect(screen.queryByText(t.chat.notFromRegulation)).toBeNull();
    expect(screen.queryByText(t.chat.noSource)).toBeNull();
  });

  it("has the note in both languages", () => {
    expect(dictionary.ar.chat.notFromRegulation).toContain("بياناتك");
    expect(dictionary.en.chat.notFromRegulation).toContain("your own data");
  });
});

describe("the note under an answer that rests on a study plan", () => {
  const PLAN_CITATION = {
    title: "مبادرة صاد — الخطة الشاملة 1445هـ",
    article: "",
    url: "",
  };

  it("says the answer comes from the programme's plan", () => {
    render(<Citations citations={[]} basis="plan" />);

    expect(screen.getByText(t.chat.fromStudyPlan)).toBeTruthy();
    expect(screen.queryByText(t.chat.noSource)).toBeNull();
    expect(screen.queryByText(t.chat.notFromRegulation)).toBeNull();
  });

  it("keeps the note beside the plan it cites, which has no page to open", () => {
    render(<Citations citations={[PLAN_CITATION]} basis="plan" />);

    expect(screen.getByText(PLAN_CITATION.title)).toBeTruthy();
    expect(screen.getByText(t.chat.fromStudyPlan)).toBeTruthy();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("has the plan note in both languages, naming the plan table as its source", () => {
    expect(dictionary.ar.chat.fromStudyPlan).toContain("الخطة الدراسية");
    expect(dictionary.en.chat.fromStudyPlan).toContain("study plan");
  });
});

describe("the note under an answer that rests on the academic calendar", () => {
  const CALENDAR_CITATION = {
    title: "التقويم الجامعي 2026-2027م",
    article: "",
    url: "https://dar.ksu.edu.sa/ar/current",
  };

  it("says the answer comes from the calendar", () => {
    render(<Citations citations={[]} basis="calendar" />);

    expect(screen.getByText(t.chat.fromCalendar)).toBeTruthy();
    expect(screen.queryByText(t.chat.noSource)).toBeNull();
    expect(screen.queryByText(t.chat.fromStudyPlan)).toBeNull();
    expect(screen.queryByText(t.chat.notFromRegulation)).toBeNull();
  });

  it("keeps the note beside the page it cites, which opens", () => {
    render(<Citations citations={[CALENDAR_CITATION]} basis="calendar" />);

    expect(screen.getByText(CALENDAR_CITATION.title)).toBeTruthy();
    expect(screen.getByText(t.chat.fromCalendar)).toBeTruthy();
    expect(screen.getByRole("link").getAttribute("href")).toBe(
      CALENDAR_CITATION.url,
    );
  });

  it("has the calendar note in both languages, naming the calendar table", () => {
    expect(dictionary.ar.chat.fromCalendar).toContain("التقويم");
    expect(dictionary.en.chat.fromCalendar).toContain("academic calendar");
  });
});

describe("the note under a smalltalk reply", () => {
  it("says it is a general reply and not a cited answer", () => {
    render(<Citations citations={[]} basis="smalltalk" />);

    expect(screen.getByText(t.chat.generalReply)).toBeTruthy();
    expect(screen.queryByText(t.chat.noSource)).toBeNull();
    expect(screen.queryByText(t.chat.notFromRegulation)).toBeNull();
    expect(screen.queryByText(t.chat.fromStudyPlan)).toBeNull();
    expect(screen.queryByText(t.chat.fromCalendar)).toBeNull();
  });

  it("has the note in both languages, saying no article stands behind it", () => {
    expect(dictionary.ar.chat.generalReply).toContain("عامة");
    expect(dictionary.ar.chat.generalReply).toContain("موثّقة");
    expect(dictionary.en.chat.generalReply).toContain("general reply");
    expect(dictionary.en.chat.generalReply).toContain("cited answer");
  });
});
