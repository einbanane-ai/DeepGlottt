import React from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "en" } }),
}));
const getChatFocus = vi.hoisted(() => vi.fn());
vi.mock("@/features/languages/api", () => ({ getChatFocus }));

import LanguageTabs, { LessonStrip } from "@/features/languages/components/LanguageTabs";
import { ALPHABETS } from "@/features/languages/lib/alphabets";
import { tabFrom } from "@/features/languages/lib/tabs";
import { TOUR_STEPS } from "@/features/languages/tour";

afterEach(cleanup);
const from = (query: string) => tabFrom(new URLSearchParams(query));

it("keeps every old link working", () => {
  expect(from("")).toBe("review");
  expect(from("tab=nonsense")).toBe("review");
  for (const tab of ["review", "plan", "forms", "script", "talk", "journal", "material", "read", "listen", "course", "words", "progress", "mistakes", "settings"]) {
    expect(from(`tab=${tab}`)).toBe(tab);
  }
  expect(from("tab=course&lesson=b-1")).toBe("course");
  expect(from("tab=course&test=s1")).toBe("tests"); // tests moved out of the textbook tab
});

describe("the tab rows", () => {
  it("shows five sections and only the open one's parts", () => {
    const onSelect = vi.fn();
    render(<LanguageTabs tab="words" accent="#fff" onSelect={onSelect} />);
    const names = (index: number) => Array.from(screen.getAllByRole("tablist")[index].querySelectorAll("button")).map((b) => b.textContent);
    expect(names(0)).toEqual(["instructor.tab", "tabs.textbook", "tabs.learn", "tabs.practice", "progress.tab"]);
    expect(names(1)).toEqual(["course.vocabulary", "course.grammar", "tabs.alphabet"]);
    expect(screen.getByRole("tab", { name: "course.vocabulary" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: "tabs.practice" }));
    expect(onSelect).toHaveBeenCalledWith("tests");
  });

  it("has no second row where there is nothing to choose", () => {
    render(<LanguageTabs tab="course" accent="#fff" onSelect={vi.fn()} />);
    expect(screen.getAllByRole("tablist")).toHaveLength(1);
  });

  it("has every element the tour points at", () => {
    for (const step of TOUR_STEPS.filter((s) => /^tour-(tab|section)-/.test(s.target) && s.id !== "settings")) {
      const query = step.href("pl").split("?")[1] ?? "";
      const { container } = render(<LanguageTabs tab={from(query)} accent="#fff" onSelect={vi.fn()} />);
      expect(container.querySelector(`[data-tour="${step.target}"]`), step.id).toBeTruthy();
      cleanup();
    }
  });
});

it("points Learn and Practice at the current textbook lesson", async () => {
  getChatFocus.mockResolvedValue({ languages: [{ code: "de", lessons: [
    { id: "b-1", title: "Guten Tag", passed: true, current: false },
    { id: "b-2", title: "Meine Familie", passed: false, current: true },
  ] }] });
  render(<LessonStrip lang="de" accent="#fff" />);
  expect((await screen.findByText("Meine Familie")).closest("a")).toHaveAttribute("href", "/languages/de?tab=course&lesson=b-2");
});

it("has an alphabet for every language without its own script page", () => {
  for (const lang of ["de", "fr", "pl", "nl"] as const) {
    const sounds = ALPHABETS[lang]!.sounds;
    expect(new Set(sounds.map((s) => s[0])).size).toBe(sounds.length);
  }
});
