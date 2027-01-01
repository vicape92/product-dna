import { test, expect } from "@playwright/test";

for (const width of [360, 768, 1440]) {
  test(`recorrido del ejemplo sin conexión a ${width}px`, async ({
    page,
    context,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const helix = page.getByRole("img", { name: "Doble hélice PRDCT" });
    await expect(helix).toBeVisible({ timeout: 1500 });
    await expect(helix).toHaveCSS("position", "static");
    expect(await helix.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    await context.setOffline(true);
    const requests: string[] = [];
    page.on("request", (req) => requests.push(req.url()));
    const overflow = () =>
      page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    expect(await overflow()).toBe(false);
    await page.getByText("Explorar informe de ejemplo").click();
    await expect(page.getByText("18 válidas")).toBeVisible();
    expect(await overflow()).toBe(false);
    await page.getByRole("button", { name: "Ocupación" }).click();
    await expect(
      page.getByText("100 %", { exact: true }).first(),
    ).toBeVisible();
    await page.getByText("Ver las 28 vistas y sus comprobaciones").click();
    await page.getByText("p19 · Detalle").click();
    await expect(page.getByText("Recorte habitual en fotos de detalle").first()).toBeVisible();
    await page.getByText("Ver las 28 vistas y sus comprobaciones").click();
    const row = page.locator(".review-row").first();
    await row.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog")).toContainText("−30 pp");
    await page.getByText("Siguiente").click();
    await page.keyboard.press("Escape");
    await expect(row).toBeFocused();
    expect(requests).toEqual([]);
  });
}

test("selección, informe sin nota y nueva auditoría cancelada", async ({
  page,
}) => {
  let state = "awaiting_selection";
  await page.route("**/api/v1/audits**", async (route) => {
    const req = route.request();
    const url = req.url();
    const respond = (json: unknown) => route.fulfill({ json });
    if (url.endsWith("/audits"))
      return respond({ id: "job", token: "example" });
    expect(req.headers().authorization).toBe("Bearer example");
    if (url.endsWith("/selection")) {
      expect(req.postDataJSON()).toEqual({ group_id: "bags", revision: 4 });
      state = "insufficient_evidence";
    }
    if (url.endsWith("/cancel")) state = "cancelled";
    if (url.endsWith("/report"))
      return respond({
        state,
        method_version: "visual-v0.1",
        score: null,
        coverage: 1,
        findings: [],
        dimensions: {},
        counts: { discovered: 7, selected: 7, valid: 7, excluded: 0 },
        excluded_by_reason: {},
      });
    return respond({
      state,
      revision: 4,
      options: [{ group_id: "bags", title: "Bolsos", count: 7 }],
    });
  });
  const start = async () => {
    await page.goto("/");
    await page
      .getByLabel("URL de tienda o categoría")
      .fill("https://shop.example/bolsos");
    await page.getByText("Analizar tienda").click();
  };
  await start();
  await page.getByText("Auditar esta categoría").click();
  await expect(page.getByText("Sin puntuación")).toBeVisible({ timeout: 8000 });
  state = "processing";
  await start();
  await page.getByText("Cancelar", { exact: true }).click();
  await expect(page.getByText("Auditoría cancelada")).toBeVisible({
    timeout: 8000,
  });
});
