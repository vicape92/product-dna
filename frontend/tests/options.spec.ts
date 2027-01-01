import { test, expect } from "@playwright/test";

test("consentimiento, límite de selección e informes por categoría", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 900 });
  let state = "awaiting_selection";
  const report = {
    state: "insufficient_evidence", method_version: "test", score: null,
    coverage: 1, findings: [], dimensions: {}, excluded_by_reason: {},
    counts: { discovered: 7, selected: 7, valid: 7, excluded: 0 },
  };
  await page.route("**/api/v1/audits**", async route => {
    const req = route.request();
    if (req.url().endsWith("/audits")) {
      expect(req.postDataJSON()).toMatchObject({
        extended: true, dynamic: true, mode: "assisted", allow_external_images: false,
      });
      return route.fulfill({ json: { id: "job", token: "example" } });
    }
    if (req.url().endsWith("/selection")) {
      expect(req.postDataJSON()).toEqual({ group_ids: ["a", "b"], revision: 1 });
      state = report.state;
    }
    if (req.url().endsWith("/report")) {
      return route.fulfill({ json: {
        ...report, category: "Bolsos", additional_reports: [{ ...report, category: "Carteras" }],
      }});
    }
    return route.fulfill({ json: { state, revision: 1,
      options: ["a", "b", "c", "d"].map(group_id => ({ group_id, title: group_id, count: 7 })),
    }});
  });
  await page.goto("/");
  await page.locator("#url").fill("https://shop.example/");
  await page.getByLabel("Incluir más páginas").check();
  await page.getByLabel("Permitir renderizado").check();
  const assisted = page.getByLabel("Activar revisión");
  await assisted.check();
  await page.getByLabel("Autorizo enviar").check();
  await assisted.uncheck();
  await assisted.check();
  await expect(page.getByLabel("Autorizo enviar")).not.toBeChecked();
  await page.getByText("Analizar tienda").click();
  await page.getByLabel("Analizar varias").check();
  for (const id of ["a", "b", "c"]) await page.getByLabel(id + " · 7 productos").check();
  await expect(page.getByLabel("d · 7 productos")).toBeDisabled();
  await page.getByLabel("c · 7 productos").uncheck();
  await page.getByText("Auditar selección").click();
  await expect(page.getByRole("heading", { name: "Bolsos" })).toBeVisible();
  await page.getByRole("button", { name: "Carteras" }).click();
  await expect(page.getByRole("heading", { name: "Carteras" })).toBeVisible();
});
