import { expect, test } from "@playwright/test";

test("Back restores the feed position after opening a public event", async ({ page }) => {
  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Events in Vilnius" })).toBeVisible();
  const links = page.locator("article h3 a[href^='/event/'], article [role='heading'] a[href^='/event/']");
  await expect(links.first()).toBeVisible();

  await page.evaluate(() => window.scrollTo(0, 1800));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(800);
  await expect
    .poll(() => links.evaluateAll((anchors) => anchors.some((anchor) => {
      const { top } = anchor.getBoundingClientRect();
      return top > 100 && top < window.innerHeight - 100;
    })))
    .toBe(true);

  const viewportLink = await links.evaluateAll((anchors) => {
    const anchor = anchors.find((candidate) => {
      const { top } = candidate.getBoundingClientRect();
      return top > 100 && top < window.innerHeight - 100;
    });
    if (!anchor) throw new Error("No event title in the viewport");
    const row = anchor.closest("[data-index]");
    return {
      path: anchor.getAttribute("href")!,
      rowIndex: row?.getAttribute("data-index"),
      top: anchor.getBoundingClientRect().top
    };
  });
  const feedUrl = page.url();
  const eventLink = page.locator(`[data-index="${viewportLink.rowIndex}"] a[href="${viewportLink.path}"]`);
  await eventLink.click();
  const eventUrl = new URL(viewportLink.path, feedUrl).href;
  await expect(page).toHaveURL(eventUrl);
  await expect(page.locator("head link[rel='canonical']")).toHaveAttribute("href", /\/event\//);

  async function expectFeedPosition() {
    await expect(page).toHaveURL(feedUrl);
    await expect.poll(async () => {
      const box = await eventLink.boundingBox({ timeout: 500 }).catch(() => null);
      return box ? Math.abs(box.y - viewportLink.top) : Infinity;
    }).toBeLessThan(12);
  }

  await page.goBack({ waitUntil: "domcontentloaded" });
  await expectFeedPosition();
  await page.goForward({ waitUntil: "domcontentloaded" });
  await expect(page).toHaveURL(eventUrl);
  await page.goBack({ waitUntil: "domcontentloaded" });
  await expectFeedPosition();
});
