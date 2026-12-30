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
