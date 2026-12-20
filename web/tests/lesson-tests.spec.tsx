import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ checkTest: vi.fn() }));
vi.mock("@/features/languages/api", () => ({
  checkTest: api.checkTest,
  getTest: vi.fn(),
  listTests: vi.fn(),
  newTest: vi.fn(),
}));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, vars?: Record<string, unknown>) => (vars ? `${key} ${JSON.stringify(vars)}` : key),
    i18n: { language: "en" },
  }),
}));

import { TestRunner, testTitle } from "@/features/languages/components/LessonTests";
import type { LessonTest } from "@/features/languages/api";

const TEST: LessonTest = {
  id: "t1",
  lang: "de",
  scope: "so_far",
  lessons: [
    { id: "c-1", title: "Greetings" },
    { id: "c-2", title: "Food" },
  ],
  session_id: null,
  exercises: [
    { type: "choice", prompt: "Ich ___ Anna.", choices: ["bin", "bist"], answer: "bin", lesson: "c-1", point: "sein" },
    { type: "translate", prompt: "I eat the bread.", answer: "Ich esse das Brot.", lesson: "c-2", point: "Accusative" },
  ],
  source: "claude",
  best: null,
  attempts: 0,
  passed: false,
  last: null,
  created_at: "2026-11-23T10:00:00Z",
};

it("titles a test by its lessons", () => {
  const t = (key: string, vars?: Record<string, unknown>) => `${key}:${JSON.stringify(vars)}`;
  expect(testTitle(t, TEST)).toBe('test.titleSoFar:{"count":2,"title":"Food"}');
  expect(testTitle(t, { ...TEST, scope: "lesson", lessons: [TEST.lessons[1]] })).toBe('test.titleLesson:{"title":"Food"}');
});

it("hands in typed answers and shows marks, notes and weak points to drill", async () => {
  api.checkTest.mockResolvedValue({
    score: 0.5,
    passed: false,
    best: 0.5,
    results: [
      { index: 0, correct: true, answer: "bin", given: "bin", note: "", lesson: "c-1", point: "sein" },
      { index: 1, correct: false, answer: "Ich esse das Brot.", given: "Ich esse der Brot", note: "Brot is neuter.", lesson: "c-2", point: "Accusative" },
    ],
    points: [
      { point: "Accusative", right: 0, total: 1, score: 0 },
      { point: "sein", right: 1, total: 1, score: 1 },
    ],
  });
  render(<TestRunner lang="de" test={TEST} onBack={() => undefined} />);
  // Each question says which lesson it comes from when the test covers several.
  expect(screen.getByText('test.fromLesson {"title":"Food"}')).toBeTruthy();
  fireEvent.click(screen.getByText("bin"));
  fireEvent.change(screen.getByLabelText("test.typeTranslation"), { target: { value: "Ich esse der Brot" } });
  fireEvent.click(screen.getByText("test.handIn"));
  await waitFor(() => expect(screen.getByText("Brot is neuter.")).toBeTruthy());
  expect(api.checkTest).toHaveBeenCalledWith("de", "t1", [
    { index: 0, answer: "bin" },
    { index: 1, answer: "Ich esse der Brot" },
  ]);
  const drill = screen.getByText("test.drill").closest("a");
  expect(drill?.getAttribute("href")).toBe("/languages/de?tab=plan&drillTopic=Accusative");
  expect(screen.getAllByText("test.drill")).toHaveLength(1); // only the weak point

  fireEvent.click(screen.getByText("test.retry"));
  expect(screen.getByText("test.handIn")).toBeTruthy();
});

it("asks the learner to mark a translation when the Mac can't, then hands in their verdict", async () => {
  api.checkTest.mockReset();
  api.checkTest
    .mockResolvedValueOnce({ needs_self: [{ index: 1, answer: "Ich esse das Brot." }] })
    .mockResolvedValueOnce({
      score: 1,
      passed: true,
      best: 1,
      results: [
        { index: 0, correct: true, answer: "bin", given: "bin", note: "", lesson: "c-1", point: "sein" },
        { index: 1, correct: true, answer: "Ich esse das Brot.", given: "Ich esse Brot", note: "", lesson: "c-2", point: "Accusative" },
      ],
      points: [],
    });
  render(<TestRunner lang="de" test={TEST} onBack={() => undefined} />);
  fireEvent.click(screen.getByText("bin"));
  fireEvent.change(screen.getByLabelText("test.typeTranslation"), { target: { value: "Ich esse Brot" } });
  fireEvent.click(screen.getByText("test.handIn"));
  await waitFor(() => expect(screen.getByText("test.selfCheck")).toBeTruthy());
  const handIn = screen.getByText("test.handIn") as HTMLButtonElement;
  expect(handIn.disabled).toBe(true); // waits for the learner's verdict
  fireEvent.click(screen.getByText("Yes"));
  expect(handIn.disabled).toBe(false);
  fireEvent.click(handIn);
  await waitFor(() => expect(screen.getByText("test.retry")).toBeTruthy());
  expect(api.checkTest).toHaveBeenLastCalledWith("de", "t1", [
    { index: 0, answer: "bin" },
    { index: 1, answer: "Ich esse Brot", self: true },
  ]);
});
