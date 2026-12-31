import { useEffect, useRef, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Link2,
  LockKeyhole,
  ScanLine,
  X,
} from "lucide-react";
import {
  cancelAudit,
  createAudit,
  getAudit,
  getReport,
  safeLink,
  selectGroup,
  type Session,
  type Status,
  type Report,
} from "./api";
import { Bag } from "./features/Bag";
import { example } from "./features/example";
import { Results } from "./features/Results";
import "./style.css";

const errors: Record<string, string> = {
  unsupported_store:
    "No encontramos fichas públicas. Prueba con la URL de una categoría.",
  access_denied: "La tienda no permite esta consulta.",
  robots_denied: "La tienda no permite esta consulta.",
  capacity: "Se ha alcanzado el límite de solicitudes. Inténtalo más tarde.",
  invalid_request: "Revisa la URL de la categoría.",
  budget_exhausted: "Se ha alcanzado el límite de la auditoría.",
  resource_timeout: "La tienda tardó demasiado en responder.",
  lost_token: "Se ha perdido el acceso. Inicia otra auditoría.",
  selection_expired: "El tiempo de selección ha terminado.",
  "429": "Se ha alcanzado el límite de solicitudes. Inténtalo más tarde.",
  "404": "Informe caducado o no disponible. Inicia otra auditoría.",
  "422": "Revisa la URL de la categoría.",
  "503": "No hay plazas disponibles. Inténtalo más tarde.",
};
function message(code?: string) {
  return (
    errors[code || ""] ||
    "No se pudo completar la auditoría. Comprueba el acceso a la tienda y a la API."
  );
}
function Intro({
  onStart,
  onExample,
}: {
  onStart: (session: Session, host: string) => void;
  onExample: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const url = safeLink(String(form.get("url")).trim());
    const mode = form.has("assisted") ? "assisted" : "basic";
    if (!url)
      return setError("Introduce una URL HTTPS pública sin credenciales.");
    setBusy(true);
    setError("");
    try {
      onStart(await createAudit(url, mode), new URL(url).hostname);
    } catch (e) {
      setError(message((e as Error).message));
      setBusy(false);
    }
  }
  return (
    <main className="intro">
      <section>
        <h1>
          ¿Qué fotos se salen <span>del patrón</span> de tu tienda?
        </h1>
        <form onSubmit={submit}>
          <label htmlFor="url">URL de tienda o categoría</label>
          <div className="entry">
            <div>
              <Link2 size={20} />
              <input
                id="url"
                name="url"
                type="url"
                required
                placeholder="https://tienda.example/bolsos"
                autoComplete="off"
                disabled={busy}
              />
            </div>
            <button className="primary" disabled={busy}>
              {busy ? "Conectando…" : "Analizar tienda"}
              <ArrowRight size={18} />
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <p>Hasta 30 productos de una categoría pública.</p>
          <p className="privacy">
            <LockKeyhole size={15} /> Informe privado durante 24 h. Sin envío de
            imágenes a terceros.
          </p>
          <label className="assisted">
            <input type="checkbox" name="assisted" disabled={busy} aria-describedby="provider" />
            Activar revisión asistida con OpenRouter
          </label>
          <p id="provider">
            Si lo activas, OpenRouter recibirá solo métricas, sin fotos. Sus
            sugerencias no cambian la nota. Si falla, seguimos en modo local.
          </p>
        </form>
        <button className="link" disabled={busy} onClick={onExample}>
          Explorar informe de ejemplo <ArrowUpRight size={19} />
        </button>
      </section>
      <figure className="contact">
        <div>
          {[3, 1, 2, 6].map((n, i) => (
            <div key={n}>
              <Bag index={n} />
              <span>0{i + 1}</span>
              {i === 3 && (
                <>
                  <i />
                  <b>48 %</b>
                </>
              )}
            </div>
          ))}
        </div>
        <figcaption>
          <ScanLine size={17} /> Ejemplo sintético{" "}
          <span>Escala habitual · 78 %</span>
        </figcaption>
      </figure>
    </main>
  );
}

const stages = {
  queued: "En cola",
  discovering: "Buscando productos",
  awaiting_selection: "Elige una categoría",
  processing: "Midiendo las fotografías",
  reviewing: "Revisando resultados",
  completed: "Cargando informe",
  partial: "Cargando informe",
  insufficient_evidence: "Cargando informe",
  failed: "No se pudo analizar la tienda",
  cancelled: "Auditoría cancelada",
};
function Progress({
  session,
  host,
  onReport,
  onBack,
}: {
  session: Session;
  host: string;
  onReport: (r: Report) => void;
  onBack: () => void;
}) {
  const [status, setStatus] = useState<Status>({
    state: "queued",
    revision: 0,
  });
  const [offline, setOffline] = useState(false);
  const [started] = useState(Date.now);
  const [now, setNow] = useState(Date.now);
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (offline || busy) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const s = await getAudit(session, controller.signal);
        if (controller.signal.aborted) return;
        setStatus(s);
        if (
          ["completed", "partial", "insufficient_evidence"].includes(s.state)
        ) {
          const report = await getReport(session, controller.signal);
          if (!controller.signal.aborted) onReport(report);
        } else if (!["failed", "cancelled"].includes(s.state))
          timer = window.setTimeout(poll, 5000);
      } catch (e) {
        if (!controller.signal.aborted) {
          if (["404", "not_found", "expired"].includes((e as Error).message))
            setExpired(true);
          else setOffline(true);
        }
      }
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [session, offline, busy, onReport, refresh]);
  async function action(group?: string) {
    if (busy) return;
    setBusy(true);
    try {
      if (group) await selectGroup(session, group, status.revision);
      else await cancelAudit(session);
      setOffline(false);
      setRefresh((n) => n + 1);
    } catch {
      setOffline(true);
    } finally {
      setBusy(false);
    }
  }
  const { state, counts } = status;
  const ended = state === "failed" || state === "cancelled" || expired;
  return (
    <main className="progress">
      <p>
        {host} · {Math.floor((now - started) / 1000)} s
      </p>
      <h1 aria-live="polite">{expired ? "Informe caducado" : status.phase === "calibrating" && state === "processing" ? "Comparando las vistas" : stages[state]}</h1>
      {expired && <p>{errors["404"]}</p>}
      {state === "failed" && <p role="alert">{message(status.error?.code)}</p>}
      {!ended &&
        (state === "awaiting_selection" ? (
          <>
            {status.selection_expires_at && (
              <p>
                Quedan{" "}
                {Math.max(
                  0,
                  Math.ceil(
                    (Date.parse(status.selection_expires_at) - now) / 1000,
                  ),
                )}{" "}
                s para elegir.
              </p>
            )}
            {status.options?.map((o) => (
              <div className="category" key={o.group_id}>
                <strong>
                  {o.title} · {o.count} productos
                </strong>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => action(o.group_id)}
                >
                  Auditar esta categoría
                </button>
              </div>
            ))}
          </>
        ) : (
          <>
            <progress
              aria-label="Procesamiento"
              max={counts?.photos_selected || counts?.selected || 1}
              value={counts?.selected ? counts.photos_processed ?? counts.processed : undefined}
            />
            {counts?.photos_selected && counts.photos_selected > counts.selected && (<p>{counts.photos_processed} de {counts.photos_selected} fotos de galería procesadas</p>)}
            {!!counts?.selected && (
              <p>
                {counts.processed} de {counts.selected} procesadas ·{" "}
                {counts.valid} válidas · {counts.excluded} descartadas
              </p>
            )}
          </>
        ))}
      {offline && (
        <p role="alert">
          Conexión interrumpida.{" "}
          <button className="link" onClick={() => setOffline(false)}>
            Reconectar
          </button>
        </p>
      )}
      <button
        className="plain"
        disabled={busy}
        onClick={() => (ended ? onBack() : action())}
      >
        {ended ? "Volver" : "Cancelar"}
      </button>
    </main>
  );
}

function App() {
  const help = useRef<HTMLDialogElement>(null);
  const [job, setJob] = useState<{ session: Session; host: string }>();
  const [report, setReport] = useState<Report>();
  function home() {
    setJob(undefined);
    setReport(undefined);
  }
  useEffect(() => {
    window.scrollTo(0, 0);
    document.querySelector("main")?.setAttribute("tabindex", "-1");
    document.querySelector("main")?.focus();
  }, [report, job]);
  return (
    <>
      <header>
        <div className="logo">
          <svg
            width="32"
            height="32"
            viewBox="0 0 32 32"
            fill="#2449c9"
            aria-hidden="true"
          >
            <path d="M1 7 15 1 29 7 15 13zM1 11 15 17 29 11V17L15 23 1 17ZM1 21 15 27 29 21V26L15 32 1 26Z" />
          </svg>
          ProductDNA
        </div>
        <button onClick={() => help.current?.showModal()}>
          <BookOpen size={18} />
          Cómo se calcula
        </button>
      </header>
      {report ? (
        <Results
          report={report}
          session={job?.session}
          host={job?.host}
          onBack={home}
        />
      ) : job ? (
        <Progress {...job} onBack={home} onReport={setReport} />
      ) : (
        <Intro
          onStart={(session, host) => setJob({ session, host })}
          onExample={() => setReport(example)}
        />
      )}
      <dialog ref={help} aria-label="Método de cálculo">
        <button
          className="close"
          aria-label="Cerrar"
          onClick={() => help.current?.close()}
        >
          <X />
        </button>
        <h2>Cómo se calcula</h2>
        <p>
          Comparamos fotografías de una misma categoría. Cada dimensión parte de
          100 y pierde puntos según la distancia a su referencia.
        </p>
        <ul>
          <li>Escala (25 %) · lado dominante del producto.</li>
          <li>Alineación (20 %) · posición del centro.</li>
          <li>Uniformidad (15 %) · variación dentro del fondo.</li>
          <li>Márgenes (15 %) · distancia al borde más cercano.</li>
          <li>Color (10 %) · tono del fondo.</li>
          <li>Proporciones (10 %) · relación de ancho y alto.</li>
          <li>Resolución (5 %) · lado largo frente a 1.200 px.</li>
        </ul>
        <p>
          La referencia es la mediana de la muestra salvo en uniformidad y
          resolución. Se necesitan ocho fotos válidas y al menos el 50 % de
          cobertura. La nota describe la coherencia de la muestra.
        </p>
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
