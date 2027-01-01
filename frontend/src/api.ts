export type Metric =
  | "scale"
  | "alignment"
  | "uniformity"
  | "margin"
  | "color"
  | "ratio"
  | "resolution";
type Value = number | number[];
export interface Finding {
  id: string;
  product_id: string;
  product_url?: string;
  metric: Metric;
  observed: Value;
  reference: Value;
  delta: Value;
  severity: "warning" | "high";
}
export type Box = [number, number, number, number];
export interface Measurement {
  product_id: string;
  product_url?: string;
  width_px: number;
  height_px: number;
  box: Box;
  contour?: number[][];
  asset_id?: string;
}
type Mode = "basic" | "assisted";
export interface Diagnostics {
  version: string;
  sampled: number;
  compliance?: {
    score: number | null;
    valid: number;
    selected: number;
    coverage: number | null;
  };
  profiles: {
    role: string;
    support: number;
    priorities?: string[];
    sample_ids?: string[];
    rules: { id: string; reference: number; tolerance: number }[];
  }[];
  photos: {
    id: string;
    product_id: string;
    role: string;
    inferred?: boolean;
    partition?: "reference" | "evaluation";
    visual_hint?: "full" | "detail" | "uncertain" | null;
    policy_status?: "consistent" | "uncertain" | "deviation" | "insufficient_evidence";
    status: "reference" | "consistent" | "deviation" | "uncertain" | "insufficient_evidence" | "unavailable";
    reason: string;
    review?: string | null;
    checks: { id: string; observed: number; delta: number; passed: boolean }[];
  }[];
}
export interface Report {
  mode?: Mode;
  warnings?: string[];
  diagnostics?: Diagnostics;
  additional_reports?: Report[];
  method_version: string;
  category?: string;
  source?: string;
  created_at?: string;
  state: "completed" | "partial" | "insufficient_evidence";
  counts: {
    discovered: number;
    selected: number;
    valid: number;
    excluded: number;
  };
  coverage: number | null;
  score: number | null;
  dimensions: Partial<Record<Metric, number>>;
  excluded_by_reason: Record<string, number>;
  findings: Finding[];
  measurements?: Measurement[];
  exclusions?: { product_id: string; reason: string }[];
  limitations?: string[];
  scale_mad?: number | null;
}
export interface Session {
  id: string;
  token: string;
}
export interface Status {
  state:
    | "queued"
    | "discovering"
    | "awaiting_selection"
    | "processing"
    | "reviewing"
    | "failed"
    | "cancelled"
    | Report["state"];
  revision: number;
  options?: { group_id: string; title: string; count: number }[];
  selection_expires_at?: string;
  phase?: string;
  category?: string;
  counts?: {
    photos_processed?: number;
    photos_selected?: number;
    processed: number;
    selected: number;
    valid: number;
    excluded: number;
  };
  error?: { code: string };
}

const base =
  (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "") +
  "/api/v1/audits";
export function safeLink(value: string | undefined, host?: string) {
  if (!value) return;
  try {
    const url = new URL(value);
    if (
      url.protocol === "https:" &&
      !url.port &&
      !url.username &&
      !url.password &&
      (!host || url.hostname === host)
    )
      return url.href;
  } catch {
    return;
  }
}

async function request(
  path: string,
  session?: Session,
  body?: object,
  signal?: AbortSignal,
) {
  const headers = new Headers();
  if (session) headers.set("Authorization", "Bearer " + session.token);
  else headers.set("Idempotency-Key", crypto.randomUUID());
  if (body) headers.set("Content-Type", "application/json");
  const url =
    base + (session ? "/" + encodeURIComponent(session.id) : "") + path;
  const response = await fetch(url, {
    headers,
    method: body ? "POST" : "GET",
    body: JSON.stringify(body),
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    signal: signal
      ? AbortSignal.any([signal, AbortSignal.timeout(15000)])
      : AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const details = await response.json().catch(() => ({}));
    throw new Error(details?.error?.code || String(response.status));
  }
  return response;
}

interface AuditOptions {
  extended?: boolean;
  dynamic?: boolean;
  allow_external_images?: boolean;
}
export async function createAudit(
  url: string,
  mode: Mode = "basic",
  options: AuditOptions = {},
): Promise<Session> {
  const session = await (
    await request("", undefined, {
      url,
      mode,
      ...(options.extended && { extended: true }),
      ...(options.extended && options.dynamic && { dynamic: true }),
      allow_external_images: mode === "assisted" && options.allow_external_images === true,
    })
  ).json();
  if (!session.token || !session.id) throw new Error("lost_token");
  return session;
}
export async function getAudit(
  s: Session,
  signal?: AbortSignal,
): Promise<Status> {
  return (await request("", s, undefined, signal)).json();
}
export async function getReport(
  s: Session,
  signal?: AbortSignal,
): Promise<Report> {
  return (await request("/report", s, undefined, signal)).json();
}
export async function getAsset(s: Session, id: string, signal: AbortSignal) {
  return (
    await request("/assets/" + encodeURIComponent(id), s, undefined, signal)
  ).blob();
}
export const selectGroup = (s: Session, group: string | string[], revision: number) =>
  request("/selection", s, Array.isArray(group)
    ? { group_ids: group, revision }
    : { group_id: group, revision });
export const cancelAudit = (s: Session) => request("/cancel", s, {});
