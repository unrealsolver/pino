import { expect, test } from "@playwright/test";

test("mobile filters start collapsed and retain the shared search until reset", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/app?q=jazz&utm_source=share");

  const filters = page.getByRole("button", { name: /^Filters/ });
  const search = page.getByRole("textbox", { name: "Text", exact: true });
  await expect(filters).toHaveText("Filters (1)");
  await expect(filters).toHaveAttribute("aria-expanded", "false");
  await expect(search).toBeHidden();

  await filters.click();
  await expect(search).toHaveValue("jazz");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(filters).toBeFocused();
  await expect(search).toBeHidden();
  await expect(page).toHaveURL(/q=jazz/);

  await filters.click();
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(search).toHaveValue("");
  await expect(filters).toHaveText("Filters");
  await expect(page).toHaveURL(/\/app\?utm_source=share$/);
});

test("desktop shows the filters without a disclosure button", async ({ page }) => {
  await page.goto("/app");
  await expect(page.getByRole("textbox", { name: "Text", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Filters/ })).toBeHidden();
});
