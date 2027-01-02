import { expect, it, vi, afterEach } from "vitest";
import { createAudit, getAudit, safeLink, selectGroup } from "../src/api";
import { medianBox, formatValue } from "../src/features/evidence";
import { example } from "../src/features/example";

afterEach(() => vi.unstubAllGlobals());

it("impide abrir fichas ajenas al dominio autorizado o con credenciales", () => {
  expect(safeLink("https://shop.example/p/1", "shop.example")).toBe(
    "https://shop.example/p/1",
  );
  for (const url of [
    "https://shop.example.fake/",
    "javascript:alert(1)",
    "http://shop.example/",
    "https://pass@shop.example/",
  ]) {
    expect(safeLink(url, "shop.example")).toBeUndefined();
  }
});

it("crea una sesión básica privada sin reenviar el token en la URL", async () => {
  const request = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ id: "job", token: "example" }))
    .mockResolvedValueOnce(Response.json({ state: "queued" }));
  vi.stubGlobal("fetch", request);
  const session = await createAudit("https://tienda.example/");
  await getAudit(session);
  const [, options] = request.mock.calls[0];
  expect(JSON.parse(options.body)).toEqual({
    url: "https://tienda.example/",
    mode: "basic",
    allow_external_images: false,
  });
  expect(new Headers(options.headers).get("Idempotency-Key")).toBeTruthy();
  const [url, status] = request.mock.calls[1];
  expect(url).toBe("/api/v1/audits/job");
  expect(new Headers(status.headers).get("Authorization")).toBe(
    "Bearer example",
  );
});

it("conserva la escala de la muestra sintética y expresa el cambio en puntos", () => {
  expect(example.counts).toMatchObject({
    selected: 24,
    valid: 18,
    excluded: 6,
  });
  expect(example.coverage).toBe(0.75);
  const box = medianBox(example.measurements!);
  expect(box[3] - box[1]).toBeCloseTo(0.78);
  expect(example.findings[0]).toMatchObject({
    product_id: "p7",
    metric: "scale",
    severity: "high",
  });
  expect(formatValue("scale", example.findings[0].delta, true)).toBe("−30 pp");
});

it("habilita las sugerencias sin autorizar imágenes", async () => {
  const request = vi.fn().mockResolvedValue(Response.json({id:"job",token:"example"}));
  vi.stubGlobal("fetch", request);
  await createAudit("https://tienda.example/", "assisted");
  expect(JSON.parse(request.mock.calls[0][1].body)).toEqual({
    url:"https://tienda.example/", mode:"assisted", allow_external_images:false
  });
});

it("condiciona el renderizado y el envío de miniaturas a sus permisos", async () => {
  const request = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () =>
    Response.json({ id: "job", token: "example" }));
  vi.stubGlobal("fetch", request);
  const url = "https://shop.example/";
  const options = { dynamic: true, allow_external_images: true };
  await createAudit(url, "basic", options);
  const session = await createAudit(url, "assisted", { ...options, extended: true });
  await selectGroup(session, ["a", "b"], 3);
  const bodies = request.mock.calls.map(([,init]) => JSON.parse(String(init.body)));
  expect(bodies).toEqual([
    { url, mode: "basic", allow_external_images: false },
    { url, mode: "assisted", ...options, extended: true },
    { group_ids: ["a", "b"], revision: 3 },
  ]);
});

it("borra el informe enviando DELETE con autorización Bearer", async () => {
  const { deleteAudit } = await import("../src/api");
  const request = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", request);
  await deleteAudit({ id: "job-1", token: "secret-tok" });
  const [url, init] = request.mock.calls[0];
  expect(url).toBe("/api/v1/audits/job-1");
  expect(init.method).toBe("DELETE");
  expect(new Headers(init.headers).get("Authorization")).toBe("Bearer secret-tok");
});

it("lee SSE en streaming, ignora latidos, deduplica por id y reenvía Last-Event-ID", async () => {
  const { streamEvents } = await import("../src/api");
  const chunks = [
    ": heartbeat\n\nid: 2\nevent: progress\ndata: {\"state\":\"processing\",\"revision\":2}\n\n",
    "id: 2\nevent: progress\ndata: {\"state\":\"processing\",\"revision\":2}\n\n",
    "id: 3\nevent: terminal\ndata: {\"state\":\"completed\",\"revision\":3}\n\n",
  ];
  const stream = new ReadableStream({
    start(controller) {
      for (const c of chunks) controller.enqueue(new TextEncoder().encode(c));
      controller.close();
    },
  });
  const request = vi.fn().mockResolvedValue(
    new Response(stream, {
      status: 200,
      headers: { "Content-Type": "text/event-stream" },
    }),
  );
  vi.stubGlobal("fetch", request);
  const received: number[] = [];
  const outcome = await streamEvents(
    { id: "job-1", token: "tok" },
    1,
    (ev) => received.push(ev.id),
    new AbortController().signal,
  );
  expect(outcome).toBe("ended");
  expect(received).toEqual([2, 3]);
  const [url, init] = request.mock.calls[0];
  expect(url).toBe("/api/v1/audits/job-1/events");
  expect(new Headers(init.headers).get("Last-Event-ID")).toBe("1");
  expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok");
});

it("indica fallback cuando la respuesta de /events no es text/event-stream", async () => {
  const { streamEvents } = await import("../src/api");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(Response.json({ state: "processing", revision: 1 })),
  );
  const outcome = await streamEvents(
    { id: "job-1", token: "tok" },
    0,
    () => {},
    new AbortController().signal,
  );
  expect(outcome).toBe("unsupported");
});

