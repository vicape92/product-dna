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

test("flujo SSE con registro de actividad y borrado privado del informe", async ({
  page,
}) => {
  let selected = false;
  let deleted = false;
  await page.route("**/api/v1/audits**", async (route) => {
    const req = route.request();
    const url = req.url();
    if (url.endsWith("/audits") && req.method() === "POST") {
      return route.fulfill({ json: { id: "job-sse", token: "tok-sse" } });
    }
    expect(req.headers().authorization).toBe("Bearer tok-sse");
    if (url.endsWith("/selection")) {
      selected = true;
      return route.fulfill({ status: 202, json: { state: "queued", revision: 3 } });
    }
    if (url.endsWith("/events")) {
      const body = selected
        ? [
            "id: 4",
            "event: terminal",
            'data: {"state":"insufficient_evidence","revision":4}',
            "",
            "",
          ].join("\n")
        : [
            ": heartbeat",
            "",
            "id: 1",
            "event: stage",
            'data: {"state":"discovering","revision":1}',
            "",
            "id: 2",
            "event: selection_required",
            'data: {"state":"awaiting_selection","revision":2,"warnings":["basic_fallback"],"options":[{"group_id":"bags","title":"Bolsos","count":7}]}',
            "",
            "id: 2",
            "event: selection_required",
            'data: {"state":"awaiting_selection","revision":2,"options":[{"group_id":"bags","title":"Bolsos","count":7}]}',
            "",
            "",
          ].join("\n");
      return route.fulfill({
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
        body,
      });
    }
    if (url.endsWith("/report")) {
      return route.fulfill({
        json: {
          state: "insufficient_evidence",
          method_version: "visual-v0.1",
          category: "Bolsos",
          score: null,
          coverage: 1,
          findings: [],
          dimensions: {},
          counts: { discovered: 7, selected: 7, valid: 7, excluded: 0 },
          excluded_by_reason: {},
        },
      });
    }
    if (url.endsWith("/job-sse") && req.method() === "DELETE") {
      deleted = true;
      return route.fulfill({ status: 204, body: "" });
    }
    return route.fulfill({
      json: selected
        ? { state: "insufficient_evidence", revision: 4 }
        : {
            state: "awaiting_selection",
            revision: 2,
            warnings: ["basic_fallback"],
            options: [{ group_id: "bags", title: "Bolsos", count: 7 }],
          },
    });
  });

  await page.goto("/");
  await page.getByLabel("URL de tienda o categoría").fill("https://shop.example/bolsos");
  await page.getByText("Analizar tienda").click();
  await expect(page.getByText("Seguimos con las mediciones automáticas.")).toBeVisible();
  await page.getByText("Registro de actividad (2)").click();
  await expect(page.locator(".activity li")).toHaveCount(2);
  await page.getByText("Auditar esta categoría").click();
  await expect(page.getByRole("heading", { name: "Bolsos" })).toBeVisible({ timeout: 8000 });
  await page.getByRole("button", { name: "Borrar informe" }).click();
  const confirm = page.getByRole("dialog", { name: "¿Borrar este informe?" });
  await expect(confirm).toBeVisible();
  await expect(confirm.getByRole("button", { name: "Cancelar" })).toBeFocused();
  await confirm.getByRole("button", { name: "Borrar definitivamente" }).click();
  await expect(page.getByText("Informe borrado del servidor.")).toBeVisible();
  expect(deleted).toBe(true);
});

