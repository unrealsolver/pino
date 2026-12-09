import { MantineProvider } from "@mantine/core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { VirtualEventList } from "./VirtualEventList";
import type { VirtualListItem } from "./utils";

const virtualizer = vi.hoisted(() => ({
  getVirtualItemForOffset: vi.fn(() => ({ index: 0, start: 200 })),
  getOffsetForIndex: vi.fn(() => [600, "start"] as const),
  getVirtualItems: vi.fn(() => [{ key: "row", index: 0, start: 200 }]),
  getTotalSize: () => 1_000,
  measureElement: () => {},
  scrollToOffset: vi.fn(),
  options: { scrollMargin: 0 }
}));

vi.mock("@tanstack/react-virtual", () => ({
  useWindowVirtualizer: () => virtualizer
}));
vi.mock("./EventLine", () => ({
  EventLine: () => <a href="/event/concert" data-public-event-link>Concert</a>
}));
vi.mock("./PosterPreview", () => ({ PosterPreview: () => null }));

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "");
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

it("restores the saved row using its new position after returning to the feed", () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn()
  }));
  vi.stubGlobal("scrollY", 216);
  window.history.replaceState({ idx: 3, key: "feed" }, "");
  const day = new Date("2026-12-10");
  const concert: VirtualListItem = {
    type: "event",
    key: "event:concert",
    occurrence: {
      key: "concert",
      day,
      event: {
        event_id: "concert", refinement_id: "refinement", occurrence_id: "concert",
        title: "Concert", source: "fixture", url: null, location: null,
        starts_at: day.toISOString(), ends_at: null, relevant_from: null,
        relevant_to: null, category_scores: {}, matching_score: 1
      }
    }
  };
  const renderFeed = (items: VirtualListItem[]) => render(
    <MantineProvider>
      <VirtualEventList items={items} timeZone="Europe/Vilnius" hiddenEventIds={new Set()}
        onHideEvent={vi.fn()} onShowEvent={vi.fn()} />
    </MantineProvider>
  );
  const feed = renderFeed([concert]);
  // Keep the mock document open while exercising the capture handler.
  const link = screen.getByRole("link", { name: "Concert" });
  link.addEventListener("click", (event) => event.preventDefault());
  fireEvent.click(link);
  expect(window.history.state).toMatchObject({
    idx: 3,
    key: "feed",
    pinoFeedScroll: { rowKey: "event:concert", offset: 16, scrollY: 216 }
  });
  const savedEntry = window.history.state;
  feed.unmount();

  // A fresh history entry object simulates the browser rebuilding the document on Back.
  window.history.replaceState({ ...savedEntry }, "");
  vi.stubGlobal("scrollY", 0);
  renderFeed([{ type: "day", key: "day:2026-12-10", day: {
    key: "2026-12-10", label: "Thursday", events: []
  } }, concert]);
  expect(virtualizer.getOffsetForIndex).toHaveBeenCalledWith(1, "start");
  expect(virtualizer.scrollToOffset).toHaveBeenCalledWith(616);
});
