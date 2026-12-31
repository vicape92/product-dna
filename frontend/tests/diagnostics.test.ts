import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { Results } from "../src/features/Results";
import type { Report } from "../src/api";

const report: Report = {
  state: "insufficient_evidence",
  score: null,
  coverage: 0,
  dimensions: {},
  method_version: "visual-v0.1",
  mode: "assisted",
  counts: { discovered: 1, selected: 1, valid: 0, excluded: 1 },
  excluded_by_reason: { detail: 1 },
  findings: [],
  diagnostics: {
    version: "demo",
    sampled: 1,
    profiles: [{
      role: "detail", support: 1,
      rules: [{ id: "edge_frequency", reference: 0.8, tolerance: 0.1 }],
    }],
    photos: [{
      id: "p1-detail", product_id: "p1", role: "detail", status: "uncertain",
      reason: "possible_crop", review: "likely_detail",
      checks: [{ id: "edge_frequency", observed: 1, delta: 0.2, passed: false }],
    }],
  },
};
function render(input: Report) {
  return renderToStaticMarkup(createElement(Results, { report: input, onBack: () => {} }));
}
it("muestra la evidencia y distingue la sugerencia incluso sin nota", () => {
  const html = render(report);
  for (const text of ["Sin puntuación", "Reglas por tipo de foto", "80 %", "p1-detail",
    "Caso dudoso", "Posible recorte", "Sugerencia de OpenRouter", "Probable detalle"]) {
    expect(html).toContain(text);
  }
});
it("identifica el modo local tras un fallo", () => {
  const html = render({ ...report, mode: "basic", diagnostics: undefined, warnings: ["basic_fallback"] });
  expect(html).toContain("Seguimos con las mediciones automáticas");
  expect(html).not.toContain("Sugerencia de OpenRouter");
});
