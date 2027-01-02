# Despliegue y operación de la primera demo

Propuesta sin infraestructura provisionada. Objetivo de una única réplica del backend, un consumidor y una interfaz estática. Validar disponibilidad y coste del alojamiento antes de elegir tamaño.

## Configuración prevista

| Variable propuesta | Uso y valor seguro inicial |
|---|---|
| VITE_API_BASE_URL | URL pública HTTPS de la API. Único dato público necesario para la web. |
| WEB_ORIGIN | Origen exacto admitido por CORS |
| STORE_HOSTS / IMAGE_HOSTS | Listas cerradas. Vacías desactivan tráfico de catálogo. |
| DATA_DIR | Volumen privado persistente para SQLite y miniaturas |
| MODEL_PATH / MODEL_SHA256 | Pesos locales verificados. Deshabilitar el adaptador si no coinciden. |
| LLM_PROVIDER / LLM_MODEL / LLM_API_KEY | Sólo servidor. Sin clave, modo básico. |
| MAX_AI_COST_PER_AUDIT | Límite monetario en USD. Cero desactiva llamadas de pago. |
| ENABLE_EXTERNAL_IMAGES | Falso por defecto. Requiere además autorización en cada solicitud. |
| TRACE_EXPORT_ENABLED | Falso hasta verificar saneamiento |
| REPORT_TTL_HOURS | 24 para la demo |

## Secuencia de publicación

1. Fijar dependencias y pesos. Construir contenedor con usuario sin privilegios, sin secretos en capas y con escritura limitada a datos y temporales. Ejecutar pruebas de decodificación y presupuesto de memoria.
2. En un entorno de prueba, configurar volumen, migraciones y política de salida. Aplicar migraciones una vez antes de aceptar solicitudes. Verificar permisos y limpieza de huérfanos.
3. Publicar FastAPI en Railway o equivalente con una réplica y un proceso. `GET /health/live` informa de vida y `GET /health/ready` comprueba base, esquema, almacenamiento y consumidor. Sin llamadas de pago en sondas.
4. Construir React/Vite para Cloudflare Pages con el origen de API correcto. Configurar redirección de rutas de la SPA, CORS y streaming sin buffering. Confirmar que no hay claves privadas en el paquete.
5. Ejecutar ejemplo, tienda permitida, rechazo de origen, cancelación, SSE reconectado y borrado. Repetir con IA apagada. Publicar sólo las capacidades verificadas.

## Observabilidad

Correlacionar por audit_id y request_id. Medir espera, duración por etapa, bytes, motivos de exclusión, tasa de modo básico, inferencias, coste y memoria. No incluir contenido de catálogo en telemetría. Separar caídas del sistema de fuentes no compatibles. LangSmith opcional con datos sintéticos al principio.

## Incidencias y reversión

| Síntoma | Respuesta |
|---|---|
| Aumentan 403 o 429 | Detener la fuente, reducir concurrencia y revisar permisos. |
| Memoria elevada | Parar admisiones, reducir lote y comprobar liberación de imágenes. |
| Proveedor de IA fuera de servicio | Desactivar llamadas, conservar cálculo y marcar modalidad. |
| SSE no progresa | Consultar estado, revisar proxy y secuencias antes de reencolar. |
| Riesgo de acceso indebido | Suspender nuevas auditorías, cerrar salida y revocar accesos afectados. |
| Regresión de nota | Volver a la versión previa del método. No mezclar informes entre versiones. |

Conservar identificador de imagen de contenedor y build web anteriores. Ante regresión detener admisiones, finalizar o cancelar trabajos, comprobar compatibilidad de esquema y restaurar el par previo. Repetir prueba de humo. No restaurar informes borrados ni tokens caducados.

## Ejecución verificada localmente

Desde la raíz se puede construir y arrancar la API con un volumen dedicado.

```bash
docker build -t productdna-api:local backend
docker run --rm --name productdna -p 127.0.0.1:8000:8000 -v productdna-data:/data productdna-api:local
```

El contenedor ejecuta un consumidor, UID 10001, con directorio privado en /data. En desarrollo sin Docker se usa backend/.productdna. Las listas de hosts se indican separadas por comas, sin esquema, puerto ni rutas. La aplicación no tiene dominios preautorizados. Mantener el acceso local hasta aprobar los controles de salida y revisar el registro del proxy. El origen web debe ser exacto cuando la web y API se sirven por separado.

El cliente consume el flujo SSE con hasta tres reconexiones y respaldo mediante consulta de estado cada cinco segundos. `REPORT_TTL_HOURS` configura la caducidad de informes y miniaturas (24 horas por defecto, entre >0 y 168). La API añade `X-Request-ID` a cada respuesta y registra eventos JSON saneados (`http_request` y `audit_stage` bajo el logger `productdna`) correlacionados por `request_id` y `audit_id`, sin tokens ni URLs de catálogo. El grafo local programa las mediciones en tandas de 20 y hasta 10 adicionales. Con el proveedor desactivado, una solicitud assisted vuelve al modo básico con el aviso basic_fallback. El límite de 180 segundos se comprueba entre operaciones. Una operación en curso puede tardar hasta su propio límite en devolver el control.

## OpenRouter opcional

En el servidor configurar `LLM_PROVIDER=openrouter`, `LLM_MODEL` con el identificador de un modelo de texto compatible con salida JSON en formato proveedor/modelo y `MAX_AI_COST_PER_AUDIT` en USD. El valor cero desactiva las llamadas. Inyectar `OPENROUTER_API_KEY` mediante el gestor de secretos. Si se especifica `LLM_API_KEY`, tiene prioridad. Nunca usar variables VITE para estas credenciales.

El adaptador admite una llamada de síntesis y otra de revisión, cada una de hasta 450 tokens de salida y diez segundos. Usa el endpoint fijo de OpenRouter, desactiva rutas de respaldo, rechaza recogida de datos por proveedores y limita el precio por millón de tokens, sin tarifa por petición. Verificar precios y topes de la cuenta antes de habilitar tráfico de pago. La suite usa un transporte simulado. No acredita disponibilidad ni coste real de un modelo concreto.

La tercera llamada opcional usa un modelo multimodal con JSON y hasta 300 tokens de salida. Requiere consentimiento por auditoría, `ENABLE_EXTERNAL_IMAGES=true` y `VERIFIED_THUMBNAIL_SHA256` con hashes hexadecimales separados por comas. Verifica manualmente cada JPEG derivado sin personas ni metadatos antes de incluir su hash. No habilites la función con tarifas adicionales por solicitud o imagen. La reserva de precio por millón divide el presupuesto limitado a un dólar entre 20 000 tokens y multiplica por un millón. Verifica la tokenización de imágenes y configura un límite de gasto en el proveedor.

## Navegador opcional

En un host aislado con Docker y soporte de sandbox Chromium, desde backend ejecuta

```bash
docker build -f Dockerfile.render -t productdna-render:local .
export RENDER_IMAGE=$(docker image inspect --format '{{.Id}}' productdna-render:local)
TEST_RENDER_IMAGE="$RENDER_IMAGE" .venv/bin/pytest -q tests/test_render.py -k synthetic_browser
```

Habilita `RENDER_HOSTS` sólo para orígenes autorizados tras validar esta prueba. El socket Docker concede privilegios elevados al proceso servidor. Usa un entorno dedicado. Si el navegador no arranca, se conserva el listado estático y se avisa. No desactives el sandbox.
