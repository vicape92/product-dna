import type { Metric, Measurement, Box } from "../api";

export const labels: Record<Metric, string> = {
  scale: "Escala",
  alignment: "Alineación",
  uniformity: "Uniformidad del fondo",
  margin: "Márgenes",
  color: "Color de fondo",
  ratio: "Proporciones",
  resolution: "Resolución",
};
export const advice: Record<Metric, string> = {
  scale:
    "Comprueba que la vista sea comparable. Si lo es, ajusta la escala del producto al encuadre habitual.",
  alignment:
    "Compara el centro del producto con la guía y revisa la posición de la toma.",
  margin:
    "Revisa el espacio libre junto al borde más cercano antes de recortar.",
  uniformity:
    "Comprueba si hay sombras o cambios de iluminación sobre el fondo.",
  color: "Revisa la temperatura de color y el fondo de la sesión.",
  ratio: "Comprueba las proporciones del lienzo de exportación.",
  resolution: "Busca una variante de mayor tamaño en el servidor de imágenes.",
};
export function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  return (
    (sorted[Math.floor(sorted.length / 2)] +
      sorted[Math.floor((sorted.length - 1) / 2)]) /
    2
  );
}
export function medianBox(rows: Measurement[]): Box {
  return [0, 1, 2, 3].map((i) => median(rows.map((row) => row.box[i]))) as Box;
}
export const format = (value: number, digits = 1) =>
  value.toLocaleString("es-ES", { maximumFractionDigits: digits });
export function formatValue(
  metric: Metric,
  v: number | number[],
  delta = false,
): string {
  if (Array.isArray(v))
    return v.map((n) => formatValue(metric, n, delta)).join(" · ");
  const sign = v < 0 ? "−" : delta && v > 0 ? "+" : "";
  const value = Math.abs(v);
  if (["scale", "margin", "alignment"].includes(metric))
    return sign + format(value * 100) + (delta ? " pp" : " %");
  return (
    sign +
    format(value, 2) +
    (metric === "resolution" ? " px" : metric === "uniformity" ? " ΔE" : "")
  );
}
