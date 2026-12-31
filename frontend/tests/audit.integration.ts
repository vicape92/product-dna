import { test, expect } from "@playwright/test";

test("identifica el séptimo artículo desde móvil con la API local", async ({
  page,
}) => {
  test.setTimeout(150_000);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.route("**/*", (route) =>
    route.request().url().startsWith("http://127.0.0.1:4129/")
      ? route.continue()
      : route.abort(),
  );
  await page.goto("/");
  await page.locator("#url").fill("https://shop.example/");
  await page.getByText("Analizar tienda").click();
  await page.getByText("Auditar esta categoría").last().click({ timeout: 15_000 });
  await expect(page.getByText("8 válidas")).toBeVisible({ timeout: 110_000 });
  await expect(page.locator(".score")).toContainText("95");
  await page.locator(".review-row").first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Abrir ficha")).toHaveAttribute(
    "href",
    "https://shop.example/products/7",
  );
  await dialog.getByText("Foto", { exact: true }).click();
  await dialog.locator("img").evaluate((image: HTMLImageElement) => image.decode());
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});
