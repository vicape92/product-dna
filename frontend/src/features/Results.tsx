import { useRef, useState } from "react";
import { ArrowLeft, ArrowUpRight, ChevronRight, Trash2, X } from "lucide-react";
import {
  safeLink,
  type Finding,
  type Report,
  type Session,
  type Metric,
} from "../api";
import { advice, format, formatValue, labels } from "./evidence";
import { Overlay, Photo } from "./Overlay";

import { DiagnosticsPanel } from "./DiagnosticsPanel";

const reasons: Record<string, string> = {
  unavailable: "No disponible",
  detail: "Detalle",
  model: "Con modelo",
  unknown_view: "Vista desconocida",
  person: "Persona",
  duplicate: "Duplicada",
  budget_exhausted: "Presupuesto agotado",
  complex_background: "Fondo complejo",
  robots_denied: "Consulta no permitida",
  access_denied: "Acceso denegado",
  resource_too_large: "Archivo demasiado grande",
  resource_timeout: "Tiempo de espera agotado",
  invalid_measurement: "Medición no válida",
  ambiguous_mask: "Máscara ambigua",
  low_contrast: "Contraste bajo",
  animated: "Imagen animada",
  decoder_failed: "Error de decodificación",
  decoder_timeout: "Tiempo de decodificación agotado",
  edge_contact: "Contacto con el borde",
  image_too_large: "Imagen demasiado grande",
  insufficient_background: "Fondo insuficiente",
  invalid_profile: "Perfil de color no válido",
  mask_area: "Área de máscara fuera de rango",
  multiple_components: "Varias piezas",
  transparent: "Fondo transparente",
  unreadable: "Imagen ilegible",
};
const value = (f: Finding) => formatValue(f.metric, f.observed);
const change = (f: Finding) => formatValue(f.metric, f.delta, true);
const reference = (f: Finding) => formatValue(f.metric, f.reference);
const priority = (f: Finding) => (f.severity === "high" ? "Alta" : "Revisar");
function Evidence({ finding, link }: { finding: Finding; link?: string }) {
  const f = finding;
  return (
    <div className="evidence">
      <strong>
        {f.product_id} · {labels[f.metric]}
      </strong>
      <p className={f.severity}>Prioridad · {priority(f)}</p>
      <dl>
        <dt>Observado</dt>
        <dd>{value(f)}</dd>
        <dt>Referencia</dt>
        <dd>{reference(f)}</dd>
        <dt>Diferencia</dt>
        <dd>{change(f)}</dd>
      </dl>
      <h3>Sugerencia</h3>
      <p>{advice[f.metric]}</p>
      {link && (
        <a href={link} target="_blank" rel="noopener noreferrer">
          Abrir ficha <ArrowUpRight size={16} />
        </a>
      )}
    </div>
  );
}

export function Results({
  report: r,
  session,
  host,
  onBack,
  onDelete,
}: {
  report: Report;
  session?: Session;
  host?: string;
  onBack: () => void;
  onDelete?: () => Promise<void>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const confirmDelete = useRef<HTMLDialogElement>(null);
  const [metric, setMetric] = useState<Metric>();
  const [index, setIndex] = useState(0);
  const [excluded, setExcluded] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const items = r.measurements || [];
  const findings = r.findings.filter((f) => !metric || f.metric === metric);
  const f = findings[index];
  const item = items.find((m) => m.product_id === f?.product_id);
  const { counts } = r;
  const source = r.source === "collection_html"
    ? "Tarjetas de colección"
    : r.source === "item_list" ? "Listado estructurado" : r.source;
  const comparison = f && (
    <>
      {item && <Overlay items={items} item={item} session={session} />}
      <Evidence
        finding={f}
        link={
          session && host
            ? safeLink(f.product_url || item?.product_url, host)
            : undefined
        }
      />
    </>
  );
  async function handleDelete() {
    if (!onDelete || deleting) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await onDelete();
      confirmDelete.current?.close();
    } catch {
      setDeleteError("No se pudo borrar el informe. Inténtalo de nuevo.");
      setDeleting(false);
    }
  }
  return (
    <main className="results">
      <div className="results-actions">
        <button className="link" onClick={onBack}>
          <ArrowLeft size={17} /> Otra auditoría
        </button>
        {session && onDelete && (
          <button
            type="button"
            className="plain danger"
            onClick={() => {
              setDeleteError("");
              confirmDelete.current?.showModal();
            }}
          >
            <Trash2 size={16} /> Borrar informe
          </button>
        )}
      </div>
      <h1>{r.category || host || "Informe visual"}</h1>
      <p>
        {host || <b>Ejemplo sintético</b>} · {source || "Catálogo"} ·{" "}
        {r.created_at && new Date(r.created_at).toLocaleString("es-ES") + " · "}
        {r.mode === "assisted" ? "Modo asistido" : "Modo básico"} · {r.method_version}
      </p>
      {r.warnings?.some(w => ["basic_fallback", "review_unavailable"].includes(w)) && (
        <p role="status">
          La revisión asistida no está disponible. Seguimos con las mediciones automáticas.
        </p>
      )}
      {r.warnings?.includes("dynamic_unavailable") && <p role="status">Renderizado dinámico no disponible. Solo se incluyen datos accesibles sin ejecutar scripts.</p>}
      {r.warnings?.includes("visual_review_unavailable") && <p role="status">Revisión visual externa no disponible.</p>}
      {r.warnings?.includes("limited_sample") && <p role="status">Muestra limitada. Los resultados solo describen las fotos analizadas.</p>}
      {r.state === "partial" && (
        <p role="alert">
          Muestra parcial · {r.limitations?.map(v => reasons[v] || v).join(", ")} ·{" "}
          {r.excluded_by_reason.budget_exhausted || 0} sin revisar por límite.
        </p>
      )}
      <section className="summary">
        <div>
          {r.score == null ? (
            <>
              <h2>Sin puntuación</h2>
              <p>
                Se necesitan al menos ocho fotos válidas y el 50 % de cobertura.
              </p>
            </>
          ) : (
            <>
              <h2>Coherencia visual de la muestra</h2>
              <p className="score">
                {format(r.score, 0)}
                <small> / 100</small>
              </p>
            </>
          )}
          <strong>{counts.valid} válidas</strong> ·{" "}
          {r.coverage == null
            ? "Sin cobertura"
            : format(r.coverage * 100) + " % de cobertura"}
          <p>
            {counts.discovered} detectadas · {counts.selected} seleccionadas ·{" "}
            {counts.excluded} descartadas
          </p>
          {r.scale_mad != null && (
            <small>
              Desviación absoluta mediana de escala ·{" "}
              {format(r.scale_mad * 100)} pp
            </small>
          )}
        </div>
        <div>
          {(Object.keys(r.dimensions) as Metric[]).map((key) => (
            <button
              className="bar"
              key={key}
              aria-pressed={metric === key}
              onClick={() => {
                setMetric(metric === key ? undefined : key);
                setIndex(0);
                setExcluded(false);
              }}
            >
              {labels[key]}
              <span>
                <i style={{ width: r.dimensions[key] + "%" }} />
              </span>
              {format(r.dimensions[key]!, 0)}
            </button>
          ))}
        </div>
      </section>
      {r.diagnostics && <DiagnosticsPanel data={r.diagnostics} />}
      {!excluded && f && <section className="comparison">{comparison}</section>}
      <h2>Cola de revisión</h2>
      <div className="tabs">
        <button
          aria-pressed={!excluded}
          onClick={() => {
            setExcluded(false);
            setMetric(undefined);
            setIndex(0);
          }}
        >
          Alertas ({r.findings.length})
        </button>
        <button aria-pressed={excluded} onClick={() => setExcluded(true)}>
          Excluidas ({counts.excluded})
        </button>
      </div>
      {excluded ? (
        <div>
          {Object.entries(r.excluded_by_reason).map(([reason, n]) => (
            <p key={reason}>
              <b>
                {reasons[reason] || reason} · {n}
              </b>{" "}
              {r.exclusions
                ?.filter((e) => e.reason === reason)
                .map((e) => e.product_id)
                .join(", ")}
            </p>
          ))}
        </div>
      ) : (
        <>
          {metric && (
            <p>
              Filtrado por {labels[metric]} ·{" "}
              <button
                className="link"
                onClick={() => {
                  setMetric(undefined);
                  setIndex(0);
                }}
              >
                Ver todas
              </button>
            </p>
          )}
          {!findings.length && <p>Sin alertas para esta selección.</p>}
          {findings.map((row, i) => {
            const m = items.find((p) => p.product_id === row.product_id);
            return (
              <button
                className="review-row"
                key={row.id}
                onClick={() => {
                  setIndex(i);
                  dialog.current?.showModal();
                }}
              >
                <span className="thumb">
                  {m ? <Photo item={m} session={session} /> : null}
                </span>
                <strong>
                  {row.product_id} · {labels[row.metric]}
                </strong>
                <span>
                  {value(row)} frente a {reference(row)} · {change(row)}
                </span>
                <b className={row.severity}>{priority(row)}</b>
                <ChevronRight size={18} />
              </button>
            );
          })}
        </>
      )}
      <dialog aria-label="Detalle de la alerta" ref={dialog}>
        <button
          className="close"
          aria-label="Cerrar"
          onClick={() => dialog.current?.close()}
        >
          <X />
        </button>
        <h2>Detalle de la alerta</h2>
        <div className="comparison">{comparison}</div>
        <button
          className="primary"
          onClick={() => setIndex((index + 1) % findings.length)}
        >
          Siguiente <ChevronRight size={17} />
        </button>
      </dialog>
      {session && onDelete && (
        <dialog
          ref={confirmDelete}
          aria-labelledby="delete-title"
          className="confirm-dialog"
        >
          <h2 id="delete-title">¿Borrar este informe?</h2>
          <p>
            Se eliminarán de inmediato los resultados, eventos y miniaturas del
            servidor. Esta acción no se puede deshacer.
          </p>
          {deleteError && <p role="alert">{deleteError}</p>}
          <div className="dialog-actions">
            <button
              type="button"
              className="plain"
              autoFocus
              disabled={deleting}
              onClick={() => confirmDelete.current?.close()}
            >
              Cancelar
            </button>
            <button
              type="button"
              className="primary danger-solid"
              disabled={deleting}
              onClick={() => void handleDelete()}
            >
              {deleting ? "Borrando…" : "Borrar definitivamente"}
            </button>
          </div>
        </dialog>
      )}
    </main>
  );
}
