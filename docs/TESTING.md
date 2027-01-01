# Estrategia de pruebas y evaluación

El backend incluye pruebas de red simulada, descubrimiento, visión, puntuación, persistencia, autorización, eventos y planificación. La web incluye Vitest y Playwright en tres anchos. Quedan pendientes las pruebas de campo y validación humana. Cada incremento empieza por una prueba que reproduce la condición observable. Las pruebas ordinarias deben funcionar sin red, sin credenciales y con reloj y semillas controlados.

## Colección de referencia

Crear imágenes sintéticas con rectángulos y siluetas de coordenadas conocidas sobre fondo uniforme. Guardar semilla, licencia, orientación, caja esperada y motivo de clasificación en un manifiesto. Añadir HTML y XML locales que apunten a dominios .example resueltos por un transporte simulado. No hacer peticiones reales en CI.

| Caso | Entrada | Resultado esperado |
|---|---|---|
| T01 · P01 | Portada con dos colecciones | Solicita selección y conserva el conjunto elegido |
| T02 · P01 | Sitemap anidado y tarjeta repetida | Ficha única y orden estable |
| T03 · P01 | Tienda sólo JS o acceso denegado | Error comprensible, sin evasión ni nota |
| T04 · P02 | Eventos repetidos y desconexión | Sin duplicados, misma auditoría y resultado |
| T05 · P03 | 24 seleccionadas y seis exclusiones | 18 válidas y 75 % de cobertura |
| T06 · P04 | Vectores de [SCORING](SCORING.md) | Cajas, dimensiones, agregación y redondeo exactos |
| T07 · P04 | Producto con asa, sombra y bajo contraste | Evidencia verificable o exclusión explícita |
| T08 · P05 | Alerta enlazada a una ficha | Datos observados y ficha correcta accesibles con teclado |
| T09 · P06 | Siete válidas, o cobertura inferior a la mitad | score nulo, sin sustituir por cero |
| T10 · P06 | Modelo agotado, inválido o sin clave | Informe básico, mismo cálculo y advertencia |
| T11 · P07 | Ejemplo en navegador desconectado tras cargar | Sin tráfico a tiendas ni modelos |
| T12 · Seguridad | Respuesta del agente con una URL arbitraria | Acción rechazada antes de cualquier descarga |
| T13 · Privacidad | Token ajeno, borrado y expiración | Sin acceso a informe, eventos ni miniaturas |
| T14 · Operación | Cancelar durante inferencia y reiniciar | Sin nuevas llamadas, temporales limpios y estado consistente |

## Propiedades y contratos

- Permutar mediciones válidas no altera la puntuación. Toda nota está entre 0 y 100. Un dato no finito invalida la medición. La caja se conserva tras reducción y restauración con tolerancia de un píxel.
- Conservar sumas de contadores y monotonicidad de seq. Simular dos consumidores reclamando el mismo trabajo y dos selecciones con revisión antigua.
- Validar ejemplos contra los esquemas Pydantic y cliente TypeScript generado. Una versión que rompa consumidores exige migración explícita.
- Probar ventanas de 360, 768 y 1 440 px, alto contraste, reducción de movimiento, vuelta de foco y navegación sin ratón. Comparar capturas del overlay con geometría esperada.
- Ejecutar todos los casos de [SECURITY](SECURITY.md) antes de habilitar destinos abiertos.

## Evaluación previa a la demo

Comparar en al menos dos colecciones autorizadas el modo básico y el asistido. Registrar URL saneada o alias, fecha, revisión, modelo, versión de pesos, número de fichas, duración, memoria máxima, coste y errores. Separar precisión de extracción, error de caja y relevancia de recomendaciones. No presentar dos colecciones como validación general.

Objetivos experimentales · ninguna cifra inventada, ninguna alerta sin evidencia, igualdad de nota para medidas iguales y finalización dentro de 180 s activos o degradación explícita. Si el agente no mejora la selección o interpretación, mantener la ruta básica como predeterminada.

## Automatización prevista

El backend usa pytest, Ruff y mypy. La web usa TypeScript estricto, ESLint, Vitest, build y Playwright con servidor simulado. Separar pruebas externas optativas. Hasta entonces comprobar enlaces internos, JSON, consistencia numérica y estado documental sin simular una CI inexistente.

Las pruebas de descubrimiento, separación de fichas y transporte de OpenRouter usan datos sintéticos. La integración con el navegador aislado se activa con TEST_RENDER_IMAGE siguiendo [operaciones](OPERATIONS.md). La suite ordinaria comprueba el protocolo y la política sin exigir Docker. La prueba web con PRODUCTDNA_INTEGRATION=1 usa la API local y un catálogo simulado.
