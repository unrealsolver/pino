import { expect, test } from "@playwright/test";

// The feed title and header controls stay within reach as people browse events.
for (const width of [1280, 390]) {
  test(`event feed header stays at the top at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/app");
    const header = page.locator("main header");
    await expect(header.getByRole("heading", { name: "Events in Vilnius" })).toBeVisible();
    await expect(page.locator("main article").first()).toBeVisible();

    await page.evaluate(() => window.scrollTo(0, 900));
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(800);
    await expect.poll(() => header.evaluate((element) => element.getBoundingClientRect().top))
      .toBeCloseTo(0);
    await expect(header.getByRole("button", { name: "Refresh events" })).toBeInViewport();
  });
}
