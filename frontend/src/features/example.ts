import data from "./example.json";
import type { Report, Box, Diagnostics } from "../api";

export const example: Report = {
  ...data,
  diagnostics: data.diagnostics as Diagnostics,
  state: "completed",
  measurements: data.measurements.map((m) => ({ ...m, box: m.box as Box })),
  findings: data.findings as Report["findings"],
};
