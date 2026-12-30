# Arquitectura · límites y flujo de datos

Diseño objetivo. Las rutas siguientes son una propuesta de implementación. Las flechas muestran llamadas en ejecución. El dominio no importa adaptadores.

```mermaid
flowchart TD
    UI[React y Vite] --> API[FastAPI]
    API --> UC[Casos de uso]
    UC --> DB[(SQLite)]
    UC --> RUN[Ejecutor limitado]
    RUN --> G[LangGraph o plan básico]
    G --> C[Herramientas de aplicación]
    G --> M[Adaptador LLM y VLM]
    C --> F[Cliente HTTP restringido]
    C --> V[OpenCV y ONNX]
    C --> D[Dominio de medición y puntuación]
    C --> DB
    DB --> EVT[Lectura de eventos SSE]
    EVT --> UI
```

## Organización propuesta

| Ruta futura | Responsabilidad | Dependencias permitidas |
|---|---|---|
| `backend/src/productdna/domain` | Entidades, invariantes, geometría, agregación y severidad | Python, funciones numéricas puras |
| `application` dentro de productdna | Casos de uso, presupuestos, transiciones y puertos | Dominio |
| `infrastructure` | HTTPX, analizadores, modelos, LangGraph, almacenamiento | Puertos y dominio |
| `api` | Validación de solicitudes, autorización, SSE y errores | Casos de uso |
| `bootstrap.py` | Configuración e inyección de dependencias | Todas las capas |
| `frontend/src/features` | Entrada, selección, progreso, informe y detalle | Cliente API y componentes compartidos |
| `backend/tests` y `frontend/tests` | Pruebas por contrato y recorrido | Dobles y datos sintéticos |

## Puertos mínimos

| Puerto | Entrada → salida | Invariante |
|---|---|---|
| StoreReader | URL validada → colección de candidatos | Sólo accede a destinos admitidos |
| AssetReader | Identificador de recurso aprobado → imagen normalizada | Límites antes de decodificar |
| Segmenter | Imagen → máscara y señales de calidad | No cambia el encuadre |
| Planner | Resumen tipado → acción propuesta | El orquestador autoriza cada acción |
| Reviewer | Evidencias permitidas → observación tipada | No escribe en mediciones |
| AuditRepository | ID y revisión → estado y eventos | Escritura atómica con versión esperada |
| Clock | Consulta → instante UTC | Sustituible en pruebas |

## Ciclo de una auditoría

1. Crear trabajo e insertar el primer evento en la misma transacción. La API devuelve el identificador de inmediato.
2. Un solo consumidor reclama un trabajo pendiente con transición condicional. No mantener transacciones abiertas durante red o inferencia. Ejecutar CPU fuera del bucle asíncrono.
3. Resolver candidatos de categoría. Si faltan criterios, guardar opciones y liberar el consumidor mientras el usuario elige.
4. Congelar el manifiesto de la muestra. Procesar cada candidato con un resultado único. Guardar evidencia y evento juntos antes de notificar al navegador.
5. Congelar medidas, calcular la nota y pedir explicaciones opcionales. Confirmar informe y estado terminal juntos. Borrar originales temporales incluso tras cancelación.
6. Si el proceso cae, recuperar pendientes. Marcar los trabajos activos interrumpidos como fallidos al arrancar. La primera versión no promete reanudar inferencias ni repetir gastos externos.

## Persistencia lógica

| Tabla | Clave y contenido mínimo |
|---|---|
| audits | id, hash del token, estado, revisión, URL saneada, categoría, modalidad, fechas UTC, versión del método y presupuesto consumido |
| candidates | audit_id + product_id, ficha, categoría, fuente, orden de selección, resultado o motivo único de descarte |
| measurements | audit_id + product_id, dimensiones, caja normalizada, contorno simplificado, color de fondo, método y versión de segmentación |
| events | audit_id + seq creciente, tipo, datos saneados, instante |
| reports | audit_id único, resumen inmutable, evidencia, alertas, limitaciones y versión |
| requests | huella del cliente, clave de idempotencia, hash de solicitud, referencia temporal al trabajo |

Los binarios originales no van a SQLite. Un directorio privado por auditoría guarda temporales y miniaturas derivadas con nombres aleatorios. Los enlaces a evidencias pasan por autorización. No compartir caché de informes entre usuarios.

## Límites deliberados

Una sola instancia con disco persistente. El grafo trabaja con identificadores y medidas pequeñas. No serializar píxeles, HTML ni credenciales en el estado. Si crece la demanda, medir primero el tiempo en cola. Sólo entonces evaluar cola externa, PostgreSQL y trabajadores de inferencia separados.
