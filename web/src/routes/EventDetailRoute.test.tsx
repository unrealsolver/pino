import { QueryClient } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { AppProviders, AppRoutes } from "../App";
import type { EventDetail } from "../api";
import { EventLine } from "./EventRoute/EventLine";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const event: EventDetail = {
  event_id: "event-1",
  event_path: "/event/monday-synth-jam-k7m4q9",
  short_id: "k7m4q9",
  refinement_id: "refinement-1",
  record_id: "record-1",
  source_event_id: null,
  source_kind: "event",
  title: "Synth jam",
  short_title: "Monday Synth Jam",
  source_title: null,
  summary: "Synth jam",
  text: "A Monday session.",
  source: "fixture",
  url: null,
  images: [],
  location: null,
  city_id: "lt/vilnius",
  timezone: "Europe/Vilnius",
  published_at: null,
  captured_at: "2020-01-01T00:00:00Z",
  refined_at: "2020-01-01T00:00:00Z",
  relevant_from: null,
  relevant_to: null,
  schedule: { kind: "recurrence" },
  weekly_multirange: "{[1140,1261)}",
  category_scores: {}
};

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(event)));
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn()
  }));
});

it("opens the SPA detail directly and links to the public HTML page", async () => {
  render(
    <AppProviders queryClient={new QueryClient()}>
      <MemoryRouter initialEntries={["/app/event/monday-synth-jam-k7m4q9"]}>
        <AppRoutes />
      </MemoryRouter>
    </AppProviders>
  );

  expect(await screen.findByRole("heading", { name: "Synth jam" })).toBeInTheDocument();
  expect(screen.getByText("A Monday session.")).toBeInTheDocument();
  expect(screen.getByText(/Monday Synth Jam/)).toBeInTheDocument();
  expect(screen.getByText(/k7m4q9/)).toBeInTheDocument();
  expect(screen.getByText("{[1140,1261)}")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Public event page" })).toHaveAttribute("href", event.event_path);
  expect(screen.getByRole("link", { name: "Browse events" })).toHaveAttribute("href", "/app");
  expect(fetch).toHaveBeenCalledExactlyOnceWith(
    "/api/events/monday-synth-jam-k7m4q9", expect.anything()
  );
});

it.each([
  [event.event_path, "/app/event/monday-synth-jam-k7m4q9"],
  [undefined, "/app/event/event-1"]
])("links the feed title to the SPA event page", (eventPath, expectedHref) => {
  const startsAt = "2026-12-10T18:00:00Z";
  const occurrence = {
    key: "session",
    day: new Date(startsAt),
    event: {
      ...event, event_path: eventPath, occurrence_id: "session",
      starts_at: startsAt, ends_at: null, matching_score: 1
    }
  };
  render(
    <AppProviders queryClient={new QueryClient()}>
      <MemoryRouter>
        <EventLine
          occurrence={occurrence}
          timeZone={event.timezone}
          isHidden={false}
          onOpenPoster={vi.fn()}
          onToggleHidden={vi.fn()}
        />
      </MemoryRouter>
    </AppProviders>
  );
  expect(screen.getByRole("link", { name: event.title })).toHaveAttribute("href", expectedHref);
});
