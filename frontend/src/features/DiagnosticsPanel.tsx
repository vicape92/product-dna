import type { Diagnostics } from "../api";
import { format } from "./evidence";

const roles: Record<string, string> = {
  full: "Producto completo", detail: "Detalle",
  model: "Con modelo", unknown: "Vista desconocida",
};
const rules: Record<string, string> = {
  edge_frequency: "Contacto con el borde", resolution: "Resolución",
  scale: "Escala", alignment: "Distancia al centro",
  margin: "Margen mínimo", ratio: "Proporción",
};
const statuses = {
  reference: "Muestra de aprendizaje",
  consistent: "Coherente", deviation: "Desviación", uncertain: "Caso dudoso",
  insufficient_evidence: "Sin evidencia suficiente", unavailable: "No disponible",
};
const reasons: Record<string, string> = {
  reference: "Vista utilizada para definir las reglas",
  expected_detail_crop: "Recorte habitual en fotos de detalle",
  possible_crop: "Posible recorte", unknown_view: "Vista sin identificar",
  ambiguous_mask: "Contorno ambiguo", insufficient_sample: "Muestra insuficiente",
  within_rules: "Dentro de las tolerancias", outside_rules: "Fuera de las tolerancias",
  unavailable: "Sin datos para evaluar",
};
const suggestions: Record<string, string> = {
  likely_detail: "Probable detalle. Comprueba la vista antes de reencuadrar.",
  possible_crop: "Posible recorte. Verifica los bordes de la foto original.",
  uncertain: "Comprueba la intención del encuadre con el equipo de fotografía.",
};

function quantity(id: string, value: number, difference = false) {
  if (id === "resolution") return format(value) + " px";
  if (id === "ratio") return format(value, 3);
  return format(value * 100) + (difference ? " pp" : " %");
}

export function DiagnosticsPanel({ data }: { data: Diagnostics }) {
  const { compliance } = data;
  const hasReference = data.photos.some(photo => photo.partition === "reference");
  const hasEvaluation = data.photos.some(photo => photo.partition === "evaluation");
  const checked = data.photos.filter(p => p.checks.length > 0).length;
  return (
    <section className="diagnostics" aria-labelledby="rules-title">
      <h2 id="rules-title">Reglas por tipo de foto</h2>
      <p>
        Solo las fotos medibles de producto completo cuentan para la nota.
        El diagnóstico incluye también las vistas secundarias. Cada tipo necesita al menos ocho productos de referencia. El contacto con el borde por sí solo no identifica un detalle.
      </p>
      <p>
        {checked} de {data.sampled} fotos con comprobaciones · {data.version}
      </p>
      {(hasReference || compliance) && (
        <div className="compliance">
          <h3>Cumplimiento independiente</h3>
          <p>
            La nota principal describe la muestra. Aquí se comprueban otras fotos
            con las reglas fijadas durante el aprendizaje.
          </p>
          {compliance && (
            <p>
              <strong>{compliance.score == null ? "Sin nota independiente" : format(compliance.score, 0) + " / 100"}</strong>
              {" · "}{compliance.valid} de {compliance.selected} fotos de evaluación válidas
              {compliance.coverage != null && " · " + format(compliance.coverage * 100) + " % de cobertura"}
            </p>
          )}
          {hasReference && !hasEvaluation && !compliance?.selected && (
            <p className="warning">Sin evaluación independiente. Solo hay fotos de aprendizaje.</p>
          )}
          {compliance?.score == null && (
            <p>Se necesitan al menos ocho referencias y ocho fotos válidas de evaluación. Puedes consultar las comprobaciones individuales disponibles.</p>
          )}
        </div>
      )}
      {data.profiles.map(profile => (
        <details key={profile.role}>
          <summary>{roles[profile.role] || profile.role} · {profile.support} de referencia</summary>
          {!!profile.sample_ids?.length && <p>Vistas de referencia · {profile.sample_ids.join(", ")}</p>}
          {profile.priorities?.length ? (
            <p>Controles seleccionados por OpenRouter · {profile.priorities.map(id => rules[id]).join(", ")}.</p>
          ) : null}
          {profile.rules.length === 0 && <p>Sin reglas para esta muestra.</p>}
          {profile.rules.map(rule => (
            <p key={rule.id}>
              <strong>{rules[rule.id] || rule.id}</strong> · Referencia {quantity(rule.id, rule.reference)}
              {" · "}Tolerancia {quantity(rule.id, rule.tolerance, true)}
            </p>
          ))}
        </details>
      ))}
      <h3>Evaluación por foto</h3>
      <details>
      <summary>Ver las {data.photos.length} vistas y sus comprobaciones</summary>
      {data.photos.map(photo => (
        <details key={photo.id}>
          <summary>
            {photo.product_id} · {photo.id} · {roles[photo.role] || photo.role}
            {photo.partition === "evaluation" && " · Evaluación"}
            {photo.inferred && " (estimado por el contorno)"}
            <span className={photo.status === "deviation" ? "high" : photo.status === "uncertain" ? "warning" : ""}>
              {statuses[photo.status]}
            </span>
          </summary>
          {(photo.partition === "reference" || data.profiles.some(p => p.sample_ids?.includes(photo.id))) &&
            <p>Incluida en la muestra de referencia.</p>}
          <strong>{reasons[photo.reason] || photo.reason}</strong>
          {photo.checks.map(check => (
            <p key={check.id}>
              {rules[check.id] || check.id} · Observado {quantity(check.id, check.observed)}
              {" · "}Diferencia {quantity(check.id, check.delta, true)}
              {" · "}{check.passed ? "Cumple" : "Fuera de tolerancia"}
            </p>
          ))}
          {photo.policy_status && <p>Resultado de los controles seleccionados por OpenRouter · {statuses[photo.policy_status]}</p>}
          {photo.visual_hint && (
            <aside>
              <strong>Sugerencia visual de OpenRouter</strong>
              <p>{photo.visual_hint === "uncertain" ? "Vista dudosa" : roles[photo.visual_hint]} · Sin efecto sobre la nota.</p>
            </aside>
          )}
          {photo.review && suggestions[photo.review] && (
            <aside>
              <strong>Sugerencia de OpenRouter</strong>
              <p>{suggestions[photo.review]}</p>
            </aside>
          )}
        </details>
      ))}
      </details>
    </section>
  );
}
