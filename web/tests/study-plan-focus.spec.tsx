import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "en" } }),
}));
const api = vi.hoisted(() => ({ getStudyPlan: vi.fn(), getPlanSetup: vi.fn(), createStudyPlan: vi.fn() }));
vi.mock("@/features/languages/api", async (original) => ({ ...(await original<object>()), ...api }));

import StudyPlan from "@/features/languages/components/StudyPlan";

const setupFor = (code: string) => ({
  code, level: "A1", daily_new: 5, due_per_day: 1, card_seconds: 10, review_minutes: 5, courses: [], exams: [],
});

it("keeps a focus per language and sends each its own", async () => {
  const view = {
    plan: {
      settings: {
        weeks: 4, weekdays: [0], minutes: 45, time: "19:00", tz: "UTC",
        languages: [
          { code: "ja", priority: "steady", pace: null, target: null, focus: "trip to Japan" },
          { code: "pl", priority: "steady", pace: null, target: null, focus: "" },
        ],
      },
      languages: [], warnings: [], changes: [], source: "claude", done: 0, total: 0,
    },
    sessions: [], today: [], courses: {},
  };
  api.getStudyPlan.mockResolvedValue(view);
  api.getPlanSetup.mockResolvedValue({ languages: [setupFor("ja"), setupFor("pl")], close_pairs: [], limits: { review_share: 0.5 } });
  api.createStudyPlan.mockResolvedValue(view);
  render(<StudyPlan />);
  fireEvent.click(await screen.findByText("studyPlan.edit"));
  const [ja, pl] = await screen.findAllByLabelText("instructor.focus");
  expect(ja).toHaveValue("trip to Japan");
  expect(pl).toHaveValue("");
  fireEvent.change(pl, { target: { value: "everyday talk" } });
  fireEvent.click(screen.getByText("instructor.create"));
  await waitFor(() => expect(api.createStudyPlan).toHaveBeenCalled());
  const sent = api.createStudyPlan.mock.calls[0][0];
  expect(sent.languages.map((l: { focus: string }) => l.focus)).toEqual(["trip to Japan", "everyday talk"]);
  expect(sent).not.toHaveProperty("focus");
});
