import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "en" } }),
}));
const api = vi.hoisted(() => ({ setShowNsfw: vi.fn() }));
vi.mock("@/features/languages/api", async (original) => ({ ...(await original<object>()), ...api }));

import NsfwSetting from "@/features/languages/components/NsfwSetting";

beforeEach(() => {
  api.setShowNsfw.mockReset();
});

it("turns NSFW words on and refreshes the page", async () => {
  api.setShowNsfw.mockResolvedValue({ show_nsfw: true });
  const onChanged = vi.fn();
  render(<NsfwSetting show={false} onChanged={onChanged} />);
  const box = screen.getByRole("checkbox");
  expect(box).not.toBeChecked();
  fireEvent.click(box);
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(api.setShowNsfw).toHaveBeenCalledWith(true);
  expect(box).toBeChecked();
});

it("goes back when saving fails", async () => {
  api.setShowNsfw.mockRejectedValue(new Error("offline"));
  render(<NsfwSetting show={false} />);
  fireEvent.click(screen.getByRole("checkbox"));
  expect(await screen.findByRole("alert")).toHaveTextContent("offline");
  expect(screen.getByRole("checkbox")).not.toBeChecked();
});
