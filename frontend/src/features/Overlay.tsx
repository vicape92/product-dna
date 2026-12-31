import { useEffect, useRef, useState } from "react";
import { getAsset, type Measurement, type Session } from "../api";
import { Bag, silhouette } from "./Bag";
import { median, medianBox } from "./evidence";

export function Photo({
  item,
  session,
}: {
  item: Measurement;
  session?: Session;
}) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    if (!session || !item.asset_id) return;
    const controller = new AbortController();
    let url = "";
    getAsset(session, item.asset_id, controller.signal)
      .then((blob) => {
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(blob);
          setSrc(url);
        }
      })
      .catch(() => setSrc(""));
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [session, item]);
  const [x, y, r, b] = item.box;
  if (session)
    return src ? (
      <img src={src} alt={item.product_id} />
    ) : (
      <small>Sin foto</small>
    );
  return (
    <div
      style={{
        position: "absolute",
        top: y * 100 + "%",
        left: x * 100 + "%",
        width: (r - x) * 100 + "%",
        height: (b - y) * 100 + "%",
      }}
    >
      <Bag index={(Number(item.product_id.slice(1)) - 1) % 8} />
    </div>
  );
}

function shape(item: Measurement, demo: boolean) {
  if (item.contour?.length)
    return new Path2D(
      "M" + item.contour.map((p) => p.join(" ")).join("L") + "Z",
    );
  const [x, y, r, b] = item.box;
  const path = new Path2D();
  if (demo)
    path.addPath(
      new Path2D(silhouette),
      new DOMMatrix([(r - x) / 100, 0, 0, (b - y) / 100, x, y]),
    );
  else path.rect(x, y, r - x, b - y);
  return path;
}

function Drawing({
  items,
  item,
  demo,
  mode,
}: {
  items: Measurement[];
  item: Measurement;
  demo: boolean;
  mode: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    function draw() {
      const ctx = canvas.getContext("2d")!;
      const w = (canvas.width = canvas.clientWidth * 2);
      const h = (canvas.height = canvas.clientHeight * 2);
      if (!w || !h) return;
      const paths = items.map((p) => shape(p, demo));
      if (mode === "Ocupación") {
        const pixels = document.createElement("canvas");
        pixels.width = pixels.height = 128;
        const grid = pixels.getContext("2d")!;
        for (let y = 0; y < 128; y++)
          for (let x = 0; x < 128; x++) {
            const count = paths.filter((path) =>
              grid.isPointInPath(
                path,
                (x + 0.5) / 128,
                (y + 0.5) / 128,
                "evenodd",
              ),
            ).length;
            grid.fillStyle = "rgba(36,73,201," + count / items.length + ")";
            grid.fillRect(x, y, 1, 1);
          }
        ctx.drawImage(pixels, 0, 0, w, h);
      }
      const matrix = new DOMMatrix([w, 0, 0, h, 0, 0]);
      function stroke(path: Path2D, color: string, width: number) {
        const adjusted = new Path2D();
        adjusted.addPath(path, matrix);
        ctx.lineWidth = width;
        ctx.strokeStyle = color;
        ctx.stroke(adjusted);
      }
      if (mode === "Contornos")
        paths.forEach((path) => stroke(path, "#51566142", 2));
      stroke(shape(item, demo), "#a32121", 4);
      function box([x, y, r, b]: number[], color: string) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 3;
        ctx.strokeRect(x * w, y * h, (r - x) * w, (b - y) * h);
      }
      if (mode === "Foto") box(item.box, "#a32121");
      ctx.setLineDash([12, 8]);
      box(medianBox(items), "#2449c9");
    }
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [mode, item, items, demo]);
  return <canvas ref={ref} aria-hidden="true" />;
}

export function Overlay({
  items,
  item,
  session,
}: {
  items: Measurement[];
  item: Measurement;
  session?: Session;
}) {
  const boxesOnly = !!session && !items.every((p) => p.contour?.length);
  const views = boxesOnly ? ["Cajas"] : ["Contornos", "Ocupación"];
  if (!session || item.asset_id) views.push("Foto");
  const [chosen, setChosen] = useState("");
  const mode = views.includes(chosen) ? chosen : views[0];
  const ratio =
    mode === "Foto"
      ? item.width_px / item.height_px
      : median(items.map((p) => p.width_px / p.height_px));
  return (
    <div>
      <div className="tabs">
        {views.map((v) => (
          <button
            key={v}
            aria-pressed={mode === v}
            onClick={() => setChosen(v)}
          >
            {v}
          </button>
        ))}
      </div>
      <div className="viewer">
        <div
          style={{
            aspectRatio: ratio,
            width: "min(100%," + ratio * 320 + "px)",
          }}
        >
          {mode === "Foto" && (
            <Photo key={item.product_id} item={item} session={session} />
          )}
          <Drawing items={items} item={item} demo={!session} mode={mode} />
        </div>
      </div>
      <div className="legend">
        <span>━━ {item.product_id}</span>
        <span>┄┄ Mediana</span>
        {mode === "Ocupación" && (
          <>
            0 % <i />
            <span>100 %</span>
          </>
        )}
      </div>
      <small>
        Coordenadas relativas · {items.length} referencias ·{" "}
        {boxesOnly ? "Solo cajas disponibles" : "Guía estadística"}
      </small>
    </div>
  );
}
