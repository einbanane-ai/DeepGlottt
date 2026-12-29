import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ path: "/languages/welcome", query: "", push: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: nav.push }),
  usePathname: () => nav.path,
  useSearchParams: () => new URLSearchParams(nav.query),
}));
vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, vars?: Record<string, unknown>) => (vars ? `${key} ${JSON.stringify(vars)}` : key),
    i18n: { language: "en" },
  }),
}));
vi.mock("@/features/languages/api", () => ({ getOverview: vi.fn() }));

import Tour from "@/features/languages/components/Tour";
import { TOUR_DONE_KEY, beginTour, nextStep, previousStep, resetTour, stepsFor, tourSeen } from "@/features/languages/tour";

function go(href: string) {
  const [path, query = ""] = href.split("?");
  nav.path = path;
  nav.query = query;
}

beforeEach(() => {
  nav.path = "/languages/welcome";
  nav.query = "";
  nav.push = vi.fn(go);
  window.localStorage.clear();
  document.body.innerHTML = "";
  Element.prototype.scrollIntoView = vi.fn();
  // jsdom lays nothing out; the tour skips elements without boxes (hidden ones).
  Element.prototype.getClientRects = function () {
    return this.isConnected ? ([{}] as unknown as DOMRectList) : ([] as unknown as DOMRectList);
  };
});
afterEach(() => act(() => resetTour()));

function Page() {
  // Stand-ins for the elements the steps point at.
  return (
    <div>
      <section data-tour="tour-today">today</section>
      <section data-tour="tour-pet">pet</section>
      <div data-tour="tour-tools" />
      <article data-tour="tour-language">pl</article>
      <div data-tour="tour-tabs" />
      <button data-tour="tour-section-plan" />
    </div>
  );
}

it("skips the language steps when there is no language", () => {
  expect(stepsFor(null).map((s) => s.id)).toEqual([
    "today", "pet", "ai", "tools", "install", "calendar", "guide",
  ]);
  const steps = stepsFor("pl");
  expect(steps).toHaveLength(19);
  expect(steps.find((s) => s.id === "plan")?.href("pl")).toBe("/languages/pl?tab=plan");
  // Every tab of a language page is covered.
  for (const tab of ["plan", "talk", "read", "listen", "course", "words", "progress", "mistakes", "settings"]) {
    expect(steps.some((s) => s.href("pl").endsWith(`tab=${tab}`))).toBe(true);
  }
});

it("opens each step's page, points at its element and remembers when it ends", async () => {
  const view = render(<><Page /><Tour /></>);
  act(() => beginTour("pl"));
  expect(nav.push).toHaveBeenCalledWith("/languages");
  view.rerender(<><Page /><Tour /></>);
  await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
  expect(screen.getByText("tour.today.title")).toBeTruthy();

  // Same page, next element: no navigation.
  fireEvent.click(screen.getByText("Next"));
  await waitFor(() => expect(screen.getByText("tour.pet.title")).toBeTruthy());
  expect(nav.push).toHaveBeenCalledTimes(1);

  // Straight to the first step inside a language: its page opens.
  const review = stepsFor("pl").findIndex((s) => s.id === "review");
  act(() => {
    for (let i = 1; i < review; i += 1) nextStep();
  });
  expect(nav.push).toHaveBeenLastCalledWith("/languages/pl");
  view.rerender(<><Page /><Tour /></>);
  await waitFor(() => expect(screen.getByText("tour.review.title")).toBeTruthy());

  fireEvent.click(screen.getByText("Back"));
  expect(nav.push).toHaveBeenLastCalledWith("/languages");

  expect(tourSeen()).toBe(false);
  fireEvent.keyDown(window, { key: "Escape" });
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(window.localStorage.getItem(TOUR_DONE_KEY)).toBe("1");
  expect(tourSeen()).toBe(true);
});

it("ignores the app's own URL parameters", async () => {
  nav.path = "/languages";
  nav.query = "dt_workspace=";
  render(<><Page /><Tour /></>);
  act(() => beginTour("pl"));
  expect(nav.push).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.getByText("tour.today.title")).toBeTruthy());
});

it("shows the card centered when the element never appears", async () => {
  vi.useFakeTimers();
  try {
    nav.path = "/languages"; // already on the dashboard, but its plan card is missing
    render(<Tour />);
    act(() => beginTour(null));
    expect(nav.push).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
    await act(async () => {
      vi.advanceTimersByTime(3500);
    });
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByText("tour.today.title")).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

// Let a missing element time out, then the next step resolve.
async function settle() {
  for (let i = 0; i < 2; i += 1) {
    await act(async () => {
      vi.advanceTimersByTime(3500);
    });
  }
}

it("skips a step whose element is not on screen, in either direction", async () => {
  vi.useFakeTimers();
  try {
    nav.path = "/languages";
    render(<><Page /><Tour /></>); // no AI chip and no install hint here
    act(() => beginTour("pl"));
    act(() => nextStep()); // pet
    act(() => nextStep()); // ai: missing
    await settle();
    expect(screen.getByText("tour.tools.title")).toBeTruthy();
    act(() => previousStep()); // back over the missing AI chip
    await settle();
    expect(screen.getByText("tour.pet.title")).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});
