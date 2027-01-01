# Registro de decisiones de arquitectura

Fecha de referencia 2026-12-30. «Adoptada» fija una regla de diseño inicial. «Propuesta» requiere validación durante la implementación. Ninguna entrada acredita funcionalidad desplegada. Al cambiar una decisión conserva la entrada y enlaza su sucesora.

| ID y estado | Contexto y alternativa | Decisión y consecuencia | Cuándo revisarla |
|---|---|---|---|
| 001 · Adoptada | Un equipo pequeño necesita iterar en un día. Microservicios añadirían coordinación. | Monolito modular hexagonal con web independiente. Un despliegue de API y ejecución local del trabajo. | Cuando la inferencia necesite escalar aparte. |
| 002 · Adoptada | Hay que empezar desde una URL. La extracción en cliente depende de las políticas de cada origen. | FastAPI concentra acceso saliente y validación. Requiere límites estrictos de red. | Si la tienda proporciona un feed autorizado. |
| 003 · Adoptada | Portadas y listados difieren. Automatizar un navegador añade coste y superficie de ataque. | XML, JSON-LD y HTML estáticos primero. Comunicar incompatibilidad con sitios sólo JS. | Tras medir cobertura y disponer de aislamiento de navegador. |
| 004 · Adoptada | Un LLM puede interpretar contexto pero sus decisiones varían. | LangGraph con un agente, rutas finitas y herramientas tipadas. El dominio controla elegibilidad, medidas y nota. | Si la evaluación no demuestra mejora respecto al modo básico. |
| 005 · Adoptada | La composición depende de la categoría y de la marca. | Mediana de una muestra homogénea, límites explícitos y versión. No habrá ranking entre marcas. | Al disponer de etiquetas humanas por categoría. |
| 006 · Propuesta | Una GPU complica el primer despliegue. | OpenCV en fondo uniforme y ONNX Runtime CPU para segmentación si supera pruebas. Si falla, descartar máscaras dudosas. | Al medir calidad, memoria y duración con 30 fotos. |
| 007 · Propuesta | El cliente observa progreso unidireccional. | SSE con cursor y consulta de estado como respaldo. SQLite en volumen, un proceso. Sin Redis inicial. | Antes de añadir una segunda réplica o si aumenta la espera. |
| 008 · Propuesta | El catálogo es público pero el informe puede ser sensible. | Acceso privado por token efímero, sin enlace público por defecto. Guardar evidencia mínima durante 24 h. | Si se solicita compartir o conservar históricos. |
| 009 · Propuesta | Separar interfaz y cómputo facilita publicar la demo. | React/Vite en Cloudflare Pages y contenedor Python en Railway. CORS explícito. | Si los límites de CPU, disco o red impiden cumplir el presupuesto. |

## Formato de una nueva entrada

Identificador estable, fecha, estado, problema observado, alternativas consideradas, decisión, coste asumido, prueba que respalda el cambio y condición de revisión. Para cambios de contrato, enlazar la migración y el caso de regresión.

## 010 · 2026-12-31 · Implementación local de la demo

Se adoptan las propuestas 006 y 007 para el modo básico con los siguientes límites. Pillow gestiona orientación y perfiles. NumPy y OpenCV headless miden objetos contrastados en un subproceso Linux por imagen. Se evita distribuir pesos hasta evaluar la calibración. El arranque del intérprete consume parte del presupuesto. Revisar si aparecen descartes por tiempo bajo carga. Véanse [pruebas de visión](../backend/tests/test_vision.py).

El adaptador síncrono usa sockets TLS de Python para fijar la IP y comprobar el destino efectivo. Se admite una descarga a la vez. Se rechazan respuestas comprimidas. El lector XML usa defusedxml sin DTD. Las [pruebas de red](../backend/tests/test_network.py) emplean dobles locales. Revisar antes de ampliar destinos o concurrencia.

SQLite almacena el informe agregado, los eventos y los JPEG derivados en tablas transaccionales. Los originales sólo pasan por memoria. La espera de categoría mantiene el presupuesto y las opciones completas en el proceso. Al reiniciar sólo se recuperan trabajos en cola que aún no han usado la red. Una interrupción posterior produce un fallo explícito. Revisar antes de introducir réplicas o reanudación. Véanse [pruebas de persistencia](../backend/tests/test_store.py).

## 011 · 2026-12-31 · Dimensiones de recursos de imagen

La prueba de un listado estático devolvía cero fichas utilizables por emplear parámetros de dimensiones desconocidos. Se admiten `wid` y `hei` sólo en imágenes, con enteros decimales de 1 a 8192. Se conservan las listas cerradas de destinos y los límites de transferencia y píxeles decodificados. Revisar si otro CDN exige una sintaxis diferente. Véase la [regresión de parámetros de imagen](../backend/tests/test_network.py).

## 012 · 2026-12-31 · Diagnóstico por vistas y agente acotado

Una misma señal de borde admite interpretaciones distintas según la toma. Se añade views-v0.2 con perfiles por categoría, reglas reproducibles y revisión opcional de OpenRouter. Se prefiere un vocabulario de comprobaciones validado a ejecutar reglas arbitrarias generadas por el modelo. El coste es reducir el número de fichas cuando se reservan fotos secundarias y dejar casos sin clasificar si faltan etiquetas. Revisar con categorías etiquetadas por profesionales. Véanse [muestreo](DISCOVERY.md), [puntuación](SCORING.md) y [pruebas del proveedor](../backend/tests/test_openrouter.py).

## 013 · 2027-01-01 · Evaluación independiente y descubrimiento ampliado

Se separan aprendizaje y evaluación por ficha para evitar que las desviaciones modifiquen su referencia. Se conserva el máximo de 30 fotos por trabajo. Elegir varias categorías permite comparar perfiles pero deja menos de 16 fichas por categoría y por tanto impide puntuar cumplimiento independiente. El renderizado opcional añade Docker y Playwright en un contenedor sin red. La clasificación visual de OpenRouter exige consentimiento y verificación previa. Véanse [operaciones](OPERATIONS.md) y [puntuación](SCORING.md).
