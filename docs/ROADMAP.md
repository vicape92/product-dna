# Plan de entrega · una jornada

Estimaciones de trabajo concentrado, sin garantías de rendimiento ni de compatibilidad. Ordenar por riesgo. La primera meta es una auditoría real verificable de una colección permitida. El alcance completo puede necesitar más de una jornada.

| Orden | Tiempo estimado | Entrega | Criterio de salida |
|---|---:|---|---|
| 1 | 1 h | Paquetes, fixture de ocho imágenes y contrato de informe | Primera prueba falla por ausencia del cálculo |
| 2 | 2 h | Dominio y puntuación pura | Vectores de SCORING y límites de muestra en verde |
| 3 | 3 h | Entrada HTTPS, política de red y extractor de colección | Obtiene fichas de una colección admitida sin salir de la política |
| 4 | 2 h | Segmentación sobre fondo uniforme | Cajas verificadas sobre originales y descartes explicados |
| 5 | 2 h | Trabajo persistido, API, eventos y cancelación | Desde una URL hasta un informe consultable |
| 6 | 3 h | Interfaz, overlay y fichas | Un usuario llega a la foto desviada desde móvil |
| 7 | 2 h | LangGraph, plan básico y revisión acotada | El plan inválido degrada sin cambiar medidas |
| 8 | 2 h | Despliegue de prueba y verificación | Auditoría real más controles de red y privacidad |
| 9 | 1 h | Demo grabada y documentación actualizada | Se distingue con claridad qué es real y qué es ejemplo |

**Total estimado de 18 horas efectivas.** Es un escenario ajustado. Integrar pronto una ruta desplegada con datos sintéticos para descubrir problemas de alojamiento. Reservar margen para descanso y cierre de convocatoria.

## Decisiones de recorte

- Si el descubrimiento de portada no es fiable al terminar el paso 3, aceptar sólo enlaces de categoría de tiendas admitidas. Cambiar el texto de entrada.
- Si las máscaras fallan, limitar el ejemplo a objetos aislados y fondos contrastados. No ocultar exclusiones ni rebajar el mínimo para conseguir nota.
- Si el agente no está listo, publicar la ruta determinista identificada como tal. No simular trazas ni anunciar revisión multimodal.
- Si la salida de red no se puede aislar, restringir a destinos verificados o lanzar sólo un ejemplo rotulado. Nunca sacrificar controles por el plazo.

## Guion de demostración · 25 segundos

| Tiempo | Imagen |
|---|---|
| 0–4 s | Mosaico de una colección propia. «¿Qué foto rompe el patrón?» |
| 4–8 s | Pegar una URL de categoría e iniciar. |
| 8–13 s | Mostrar progreso y contornos. Rotular si se acelera el vídeo. |
| 13–19 s | Superponer cajas, destacar la referencia y su desviación. |
| 19–25 s | Abrir la ficha, mostrar cobertura y cerrar con la URL desplegada. |

## Después de la demo

1. Validar con estudios y clasificar falsos positivos por subfamilia. Priorizar la calibración sobre añadir métricas.
2. Añadir adaptadores para más tiendas, clasificador de vista y ejecución aislada de sitios dinámicos cuando haya evidencia de demanda.
3. Explorar informes privados compartibles, comparaciones entre cohortes equivalentes y seguimiento histórico versionado.
4. Evaluar edición automática, integración con DAM/PIM y facturación sólo tras validar utilidad y coste.

## Preguntas de producto abiertas

¿Qué tolerancia acepta cada categoría? ¿Es más útil la imagen de tarjeta o la principal de ficha? ¿Qué evidencia necesita un retocador para actuar? ¿Cuánto cuesta una auditoría válida según fuente? Resolver mediante observación y pilotos, sin cambiar silenciosamente el método.
