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
  deleteAudit,
  getAudit,
  getReport,
  safeLink,
  selectGroup,
  streamEvents,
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
  notice,
  onStart,
  onExample,
}: {
  notice?: string;
  onStart: (session: Session, host: string) => void;
  onExample: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [extended, setExtended] = useState(false);
  const [assisted, setAssisted] = useState(false);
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
      const session = await createAudit(url, mode, {
        extended,
        dynamic: form.has("dynamic"),
        allow_external_images: form.has("thumbnails"),
      });
      onStart(session, new URL(url).hostname);
    } catch (e) {
      setError(message((e as Error).message));
      setBusy(false);
    }
  }
  return (
    <main className="intro">
      <section>
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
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
          <p className="privacy">
            <LockKeyhole size={15} /> Informe privado durante 24 h. Hasta 30 fotos por auditoría.
          </p>
          <label className="assisted">
            <input type="checkbox" checked={extended} disabled={busy}
              onChange={event => setExtended(event.target.checked)} />
            Incluir más páginas, fichas y galerías
          </label>
          {extended && (
            <label className="assisted nested">
              <input type="checkbox" name="dynamic" disabled={busy} />
              Permitir renderizado aislado para páginas dinámicas
            </label>
          )}
          <label className="assisted">
            <input type="checkbox" name="assisted" checked={assisted}
              onChange={event => setAssisted(event.target.checked)}
              disabled={busy} aria-describedby="provider" />
            Activar revisión asistida con OpenRouter
          </label>
          <p id="provider">
            Por defecto, la revisión comparte solo métricas con OpenRouter.
            Sus sugerencias no cambian la nota. Si falla, seguimos en modo local.
          </p>
          {assisted && (
            <label className="assisted nested">
              <input type="checkbox" name="thumbnails" disabled={busy} />
              Autorizo enviar a OpenRouter miniaturas de objetos verificados, sin originales ni personas
            </label>
          )}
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
const phases: Record<string, string> = {
  discovering_views: "Buscando vistas de producto",
  learning: "Aprendiendo las reglas de referencia",
  calibrating: "Calibrando las reglas",
  evaluating: "Evaluando las fotos restantes",
};

const REPORT_STATES = new Set(["completed", "partial", "insufficient_evidence"]);
const TERMINAL_STATES = new Set([
  "completed",
  "partial",
  "insufficient_evidence",
  "failed",
  "cancelled",
]);

function describeEvent(s: Status): string {
  const headline =
    s.phase && ["processing", "discovering"].includes(s.state)
      ? phases[s.phase] || stages[s.state]
      : stages[s.state];
  const parts = [headline];
  if (s.category) parts.push(s.category);
  if (s.counts?.selected) {
    parts.push(`${s.counts.processed}/${s.counts.selected} fichas`);
  }
  return parts.join(" · ");
}

function waitMs(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const id = window.setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(id);
        reject(signal.reason);
      },
      { once: true },
    );
  });
}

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
  const [log, setLog] = useState<{ seq: number; label: string }[]>([]);
  const seenSeq = useRef(0);
  const [multiple, setMultiple] = useState(false);
  const [groups, setGroups] = useState<string[]>([]);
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
    const { signal } = controller;

    async function applyStatus(s: Status, seq?: number): Promise<boolean> {
      if (signal.aborted) return true;
      setStatus(s);
      const eventSeq = seq ?? s.last_seq ?? s.revision;
      if (eventSeq > 0) {
        if (eventSeq > seenSeq.current) seenSeq.current = eventSeq;
        const label = describeEvent(s);
        setLog((prev) =>
          prev.some((entry) => entry.seq === eventSeq)
            ? prev
            : [...prev, { seq: eventSeq, label }],
        );
      }
      if (REPORT_STATES.has(s.state)) {
        const report = await getReport(session, signal);
        if (!signal.aborted) onReport(report);
        return true;
      }
      return TERMINAL_STATES.has(s.state);
    }

    async function runPolling() {
      while (!signal.aborted) {
        try {
          const s = await getAudit(session, signal);
          if (await applyStatus(s)) return;
        } catch (e) {
          if (signal.aborted) return;
          if (["404", "not_found", "expired"].includes((e as Error).message))
            setExpired(true);
          else setOffline(true);
          return;
        }
        try {
          await waitMs(5000, signal);
        } catch {
          return;
        }
      }
    }

    async function run() {
      let retries = 0;
      let done = false;
      while (!signal.aborted && !done && retries <= 3) {
        try {
          const outcome = await streamEvents(
            session,
            seenSeq.current,
            (ev) => {
              retries = 0;
              if (ev.id > seenSeq.current) seenSeq.current = ev.id;
              if (TERMINAL_STATES.has(ev.data.state)) done = true;
              void applyStatus(ev.data, ev.id).catch((err: unknown) => {
                if (!signal.aborted) {
                  if (
                    ["404", "not_found", "expired"].includes(
                      (err as Error).message,
                    )
                  )
                    setExpired(true);
                  else setOffline(true);
                }
              });
            },
            signal,
          );
          if (outcome === "unsupported") {
            await runPolling();
            return;
          }
          if (done || signal.aborted) return;
          const latest = await getAudit(session, signal);
          if (await applyStatus(latest)) return;
          retries += 1;
        } catch (e) {
          if (signal.aborted) return;
          if (["404", "not_found", "expired"].includes((e as Error).message)) {
            setExpired(true);
            return;
          }
          retries += 1;
          if (retries > 3) break;
          try {
            await waitMs(1000 * 2 ** (retries - 1), signal);
          } catch {
            return;
          }
        }
      }
      if (!signal.aborted && !done) await runPolling();
    }

    void run();
    return () => {
      controller.abort();
    };
  }, [session, offline, busy, onReport, refresh]);
  async function action(group?: string | string[]) {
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
      <h1 aria-live="polite">{expired ? "Informe caducado" : status.phase && ["processing", "discovering"].includes(state)
        ? phases[status.phase] || stages[state] : stages[state]}</h1>
      {status.category && <p>Categoría · {status.category}</p>}
      {status.warnings?.includes("basic_fallback") && (
        <p role="status">Seguimos con las mediciones automáticas.</p>
      )}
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
            {(status.options?.length || 0) > 1 && (
              <label className="assisted">
                <input type="checkbox" checked={multiple} disabled={busy}
                  onChange={event => setMultiple(event.target.checked)} />
                Analizar varias
              </label>
            )}
            {multiple && (
              <p>Elige dos o tres categorías. Se reparten hasta 30 fotos en total y cada categoría tiene su propio informe. Para obtener una nota de cumplimiento independiente, audita una sola categoría con al menos 16 productos válidos.</p>
            )}
            {status.options?.map(o => {
              const selected = groups.includes(o.group_id);
              const label = o.title + " · " + o.count + " productos";
              return (
                <div className="category" key={o.group_id}>
                  {multiple ? (
                    <label className="assisted">
                      <input type="checkbox" checked={selected}
                        disabled={busy || (!selected && groups.length >= 3)}
                        onChange={() => setGroups(selected
                          ? groups.filter(id => id !== o.group_id)
                          : [...groups, o.group_id])} />
                      {label}
                    </label>
                  ) : (
                    <>
                      <strong>{label}</strong>
                      <button className="primary" disabled={busy} onClick={() => action(o.group_id)}>
                        Auditar esta categoría
                      </button>
                    </>
                  )}
                </div>
              );
            })}
            {multiple && (
              <button className="primary" disabled={busy || groups.length < 2}
                onClick={() => action(groups)}>
                Auditar selección ({groups.length})
              </button>
            )}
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
      {log.length > 0 && (
        <details className="activity">
          <summary>Registro de actividad ({log.length})</summary>
          <ol>
            {log.map((entry) => (
              <li key={entry.seq}>
                <code>#{entry.seq}</code> {entry.label}
              </li>
            ))}
          </ol>
        </details>
      )}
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
  const [notice, setNotice] = useState("");
  const [active, setActive] = useState(0);
  const reports = report ? [report, ...(report.additional_reports || [])] : [];
  function home(nextNotice = "") {
    setActive(0);
    setJob(undefined);
    setReport(undefined);
    setNotice(nextNotice);
  }
  async function removeReport() {
    if (!job) return;
    await deleteAudit(job.session);
    home("Informe borrado del servidor.");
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
          <img
            src="/productdna.svg"
            alt="Doble hélice PRDCT"
            width="112"
            height="49"
          />
          ProductDNA
        </div>
        <button onClick={() => help.current?.showModal()}>
          <BookOpen size={18} />
          Cómo se calcula
        </button>
      </header>
      {reports.length > 1 && (
        <nav className="tabs reports" aria-label="Informes por categoría">
          {reports.map((r, i) => (
            <button key={i} aria-pressed={i === active} onClick={() => setActive(i)}>
              {r.category || "Categoría " + (i + 1)}
            </button>
          ))}
        </nav>
      )}
      {report ? (
        <Results
          key={active}
          report={reports[active]}
          session={job?.session}
          host={job?.host}
          onBack={() => home()}
          onDelete={job ? removeReport : undefined}
        />
      ) : job ? (
        <Progress {...job} onBack={() => home()} onReport={setReport} />
      ) : (
        <Intro
          notice={notice}
          onStart={(session, host) => {
            setNotice("");
            setJob({ session, host });
          }}
          onExample={() => {
            setNotice("");
            setReport(example);
          }}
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
