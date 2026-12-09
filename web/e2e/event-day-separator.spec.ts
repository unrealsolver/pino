import { expect, test } from "@playwright/test";

import type { EventItem } from "../src/api";

function eventsOn(day: string): EventItem[] {
  return Array.from({ length: 36 }, (_, index) => {
    const id = `${day}-${index}`;
    const start = `${day}T16:00:00Z`;
    return {
      event_id: id,
      refinement_id: id,
      occurrence_id: id,
      title: `Event ${index + 1} on ${day}`,
      source: "Test listings",
      url: null,
      location: null,
      starts_at: start,
      ends_at: null,
      relevant_from: start,
      relevant_to: null,
      category_scores: {},
      matching_score: 1
    };
  });
}

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-09T10:00:00Z"));
  await page.route("**/api/cities", (route) => route.fulfill({
    json: { cities: [{ id: "lt/vilnius", country_code: "lt", slug: "vilnius", name: "Vilnius", timezone: "Europe/Vilnius" }] }
  }));
  await page.route(/\/api\/events\?/, (route) => route.fulfill({
    json: { timezone: "Europe/Vilnius", categories: [], events: [
      ...eventsOn("2026-12-09"), ...eventsOn("2026-12-10")
    ] }
  }));
});

for (const width of [1280, 390]) {
  test(`the current day stays below the feed header and gives way to the next day at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/app");

    const first = page.getByRole("heading", { name: /Wednesday, 9 December/i });
    const next = page.getByRole("heading", { name: /Thursday, 10 December/i });
    const header = page.locator("main header");
    const gapBelowHeader = async (heading: typeof first) =>
      (await heading.evaluate((element) => element.parentElement!.getBoundingClientRect().top)) -
      (await header.evaluate((element) => element.getBoundingClientRect().bottom));

    await expect(first).toBeVisible();
    expect(await gapBelowHeader(first)).toBeGreaterThan(20);

    // Scroll beyond the first day's initially rendered rows.
    await page.evaluate(() => window.scrollTo(0, 2200));
    await expect.poll(() => gapBelowHeader(first)).toBeCloseTo(0);

    await expect.poll(async () => {
      if (await next.count()) return true;
      await page.evaluate(() => window.scrollBy(0, window.innerHeight));
      return false;
    }).toBe(true);
    const distance = await gapBelowHeader(next);
    await page.evaluate((gap) => window.scrollBy(0, gap + 70), distance);
    await expect.poll(() => gapBelowHeader(next)).toBeCloseTo(0);
    expect(await gapBelowHeader(first)).toBeLessThan(0);
  });
}

test("expanding mobile filters updates the virtual rows at the same scroll position", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/app");
  const filters = page.getByRole("button", { name: "Filters", exact: true });
  const rows = page.locator("[data-index]");
  await expect(rows.first()).toBeAttached();
  const lastRowIndex = async () => Number(await rows.last().getAttribute("data-index"));
  const initialIndex = await lastRowIndex();

  // Hold the window offset steady so only the list's position in the document changes.
  await page.evaluate(() => {
    document.documentElement.style.overflowAnchor = "none";
    window.scrollTo(0, 1300);
  });
  await expect.poll(lastRowIndex).toBeGreaterThan(initialIndex + 5);
  const collapsedIndex = await lastRowIndex();

  // Use DOM click to change the offscreen filter panel without Playwright scrolling to it.
  await filters.evaluate((button: HTMLButtonElement) => button.click());
  await expect(filters).toHaveAttribute("aria-expanded", "true");
  await expect.poll(lastRowIndex).toBeLessThan(collapsedIndex);
  expect(await page.evaluate(() => window.scrollY)).toBe(1300);

  await filters.evaluate((button: HTMLButtonElement) => button.click());
  await expect.poll(lastRowIndex).toBe(collapsedIndex);
});
