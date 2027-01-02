# Contrato HTTP propuesto · /api/v1

JSON UTF-8, fechas UTC ISO 8601, IDs opacos. Versión HTTP independiente de la versión de medición. Generar OpenAPI desde FastAPI cuando exista el código. Los ejemplos son sintéticos y parciales salvo indicación.

## Operaciones

| Método y ruta relativa | Éxito | Comportamiento |
|---|---|---|
| POST /audits | 202 | Valida entrada, reserva cuota y encola. Requiere Idempotency-Key aleatoria por intento lógico. |
| GET /audits/{id} | 200 | Estado, revisión, opciones si procede, contadores y último seq. |
| POST /audits/{id}/selection | 202 | Acepta group_id o group_ids con 1 a 3 opciones distintas ofrecidas y revision vigente. |
| GET /audits/{id}/events | 200 | Flujo text/event-stream desde Last-Event-ID. |
| GET /audits/{id}/report | 200 | Resultado, métricas, alertas, limitaciones y exclusiones. 409 si aún no está listo. |
| GET /audits/{id}/assets/{asset_id} | 200 | Miniatura derivada autorizada, jamás un proxy de URL libre. |
| POST /audits/{id}/cancel | 202 | Cancelación cooperativa. Repetir tras cancelación devuelve 200. |
| DELETE /audits/{id} | 204 | Revoca acceso y purga datos. Si sigue activo, cancelar antes de purgar. |

Creación devuelve un token de lectura y control de alta entropía sólo en la respuesta inicial. Usar `Authorization: Bearer <token>` en las demás rutas. Conservar en memoria de pestaña, sin incluirlo en enlaces ni registros. Si se recarga sin token se pierde el acceso. Respuestas privadas con `Cache-Control: no-store`.

Para evitar duplicados, misma clave y mismo cuerpo durante 10 minutos devuelven 202 con mismo ID y marca `replayed`, sin emitir otro token. Una petición repetida con cuerpo distinto devuelve 409. Si se perdió la primera respuesta y su token, explicar que hace falta una nueva solicitud. No revelar datos del trabajo por conocer su ID.

## Ejemplos

Solicitud de creación.

```json
{
  "url": "https://tienda.example/bolsos",
  "mode": "assisted",
  "allow_external_images": false
}
```

Respuesta de creación.

```json
{
  "id": "aud_demo",
  "state": "queued",
  "revision": 1,
  "token": "SYNTHETIC_EXAMPLE_ONLY",
  "replayed": false
}
```

Selección en respuesta a `awaiting_selection`.

```json
{"group_id":"grp_bags","revision":4}
```

Fragmento de informe. Las dimensiones se entregan sin redondear para que la web sólo aplique formato.

```json
{
  "id": "aud_demo",
  "method_version": "visual-v0.1",
  "state": "completed",
  "mode": "basic",
  "counts": {"discovered": 41, "selected": 24, "valid": 18, "excluded": 6},
  "coverage": 0.75,
  "score": 88.5,
  "dimensions": {"scale": 80, "alignment": 90, "uniformity": 90, "margin": 90, "color": 90, "ratio": 95, "resolution": 100},
  "excluded_by_reason": {"unavailable": 2, "person": 3, "duplicate": 1},
  "findings": [
    {"id":"f1","product_id":"p7","metric":"scale","observed":0.48,"reference":0.78,"delta":-0.30,"severity":"high","product_url":"https://tienda.example/p/7"}
  ]
}
```

## Máquina de estados

`queued → discovering → awaiting_selection → processing → reviewing → completed`. Omitir espera con una sola categoría. Omitir revisión si no hay evidencia. La espera de selección caduca tras cinco minutos y libera la plaza de trabajo.

- `partial` indica límites o fallos parciales con evidencia suficiente. `insufficient_evidence` tiene prioridad si la cohorte existe pero no alcanza los mínimos. Ambos permiten consultar informe.
- `failed` indica que no se pudo establecer una fuente o ejecutar la auditoría. `cancelled` indica cancelación aceptada. Ambos sin informe. Estados terminales inmutables hasta purga.
- Los errores de proceso posteriores al 202 se comunican mediante estado y evento. Usar 422 para entradas inválidas, 404 para ID inexistente o sin acceso, 409 para transición inválida, 429 con Retry-After por cuota y 503 por indisponibilidad.

```json
{"error":{"code":"unsupported_store","message":"Prueba con una categoría pública.","retryable":false,"request_id":"req_demo"}}
```

## Flujo de eventos

Usar fetch en streaming con cabecera de autorización. Leer bloques separados por línea vacía, ignorar comentarios de latido y deduplicar por secuencia creciente dentro de cada auditoría.

```text
id: 14
event: progress
data: {"stage":"processing","processed":12,"selected":24,"valid":10,"excluded":2}

```

Tipos previstos · stage, selection_required, progress, warning, terminal. Reanudar desde el último ID confirmado. Si el cursor no está disponible, pedir estado completo. Latido cada 15 s, tres reconexiones con espera creciente y después consulta cada 5 s hasta estado terminal. Desconectar la interfaz no autoriza a repetir la creación.

## Particularidades de la implementación local

La petición de selección incluye `revision` y `group_id` del último estado. El estado de espera ofrece `options` con `group_id`, `title` y `count`, además de `selection_expires_at` en UTC. El SSE envía instantáneas de estado con secuencia creciente. La web consume el flujo SSE con `Last-Event-ID` (hasta tres reconexiones con espera creciente), degradando a consulta de estado cada 5 s como respaldo, y permite borrar manualmente el informe privado (`DELETE /api/v1/audits/{id}`).

El informe incluye `measurements` con dimensiones orientadas, `box` normalizada, polígono exterior `contour`, `product_url` y `asset_id`. La imagen se solicita con el mismo token. En alineación y color, `observed`, `reference` y `delta` son vectores. La interfaz presenta el valor calculado por el backend.

El modo `assisted` permite usar OpenRouter si está configurado. El informe indica el modo efectivo y los avisos `basic_fallback` o `review_unavailable` si procede. Las listas vacías de orígenes producen 422 antes de la cola. Las respuestas de error incluyen `code`, `message`, `retryable` y `request_id` (también devuelto en `X-Request-ID`). La primera cancelación responde `202` y repetirla devuelve `200`.

El informe añade `diagnostics` con versión, total de fotos seleccionadas, perfiles y evaluaciones. Cada perfil incluye tipo, soporte, identificadores de calibración, reglas y prioridades opcionales. Cada foto incluye ficha, tipo, marca de inferencia, estado, motivo y comprobaciones con valor, diferencia y cumplimiento. `policy_status` resume sólo las reglas seleccionadas por el agente. `review` es una sugerencia separada. Los contadores `photos_selected` y `photos_processed` incluyen las secundarias. Los contadores originales de cobertura se refieren a fichas.

La creación permite los booleanos opcionales `extended`, `dynamic` y `allow_external_images`, desactivados por defecto. El segundo requiere el primero y el tercero requiere modo asistido. Las combinaciones inválidas devuelven 422. La primera categoría se conserva en la raíz y las siguientes en `additional_reports`. En views-v0.3, `diagnostics.photos[].partition` distingue `reference` y `evaluation`. La sugerencia `visual_hint` es opcional. `diagnostics.compliance` incluye reference_valid, selected, valid, coverage y score anulable. Los avisos `dynamic_unavailable` y `visual_review_unavailable` indican funciones omitidas.
