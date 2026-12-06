import { expect, test } from "@playwright/test";
import { signInWithStubbedApi } from "./fixtures";

const PERMS = ["stock.read", "production.read"];

test("barre latérale visible en 1280 px, filtrée par permissions", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await signInWithStubbedApi(page, PERMS);
  await page.goto("/stock");
  const sidebar = page.getByTestId("sidebar");
  await expect(sidebar).toBeVisible();
  await expect(sidebar.getByRole("link", { name: /Stocks/ })).toBeVisible();
  await expect(sidebar.getByRole("link", { name: /Production/ })).toBeVisible();
  await expect(sidebar.getByRole("link", { name: /Finance/ })).toHaveCount(0);
  await expect(page.getByTestId("menu-button")).toBeHidden();
});

test("en 360 px la barre latérale est masquée et s'ouvre en tiroir", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await signInWithStubbedApi(page, PERMS);
  await page.goto("/stock");
  await expect(page.getByTestId("sidebar")).toBeHidden();
  await page.getByTestId("menu-button").click();
  const drawer = page.getByTestId("mobile-drawer");
  await expect(drawer).toBeVisible();
  await drawer.getByRole("link", { name: /Production/ }).click();
  await expect(page).toHaveURL(/\/production$/);
  await expect(drawer).toBeHidden();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
