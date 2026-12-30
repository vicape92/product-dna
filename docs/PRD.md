# Producto · auditoría visual desde una URL

**Fase** · propuesta v0.1 para una primera demo en una jornada. Los límites son hipótesis operativas. Validarlos con tiendas autorizadas antes de prometer cobertura o latencia.

## Problema y usuario

Una responsable de estudio necesita localizar fotografías que rompen la uniformidad de un listado sin descargar el catálogo ni inspeccionar cada ficha. Un responsable de e-commerce quiere saber si una desviación afecta a una referencia aislada o a buena parte de una colección. Ambos necesitan volver al producto original y verificar la evidencia.

**Resultado esperado** · pegar una URL pública, identificar una categoría comparable, ver la referencia visual del grupo y abrir la ficha que merece revisión. Sin cuenta, credenciales de tienda, extensión ni carga manual.

## Recorrido y aceptación

| ID | Historia | Resultado comprobable |
|---|---|---|
| P01 | Introducir portada o categoría HTTPS | Reconoce una fuente compatible o explica el límite. Si hay categorías distintas, permite elegir una. |
| P02 | Seguir el trabajo | Cada etapa indica acción real, recuento y motivo de espera. Cerrar el flujo de eventos no duplica el trabajo. |
| P03 | Entender el alcance | Muestra categoría, fecha, fuente, productos encontrados, seleccionados, válidos y motivos de descarte. |
| P04 | Detectar desviaciones | El usuario puede comparar contornos, mediana, valor observado y diferencia para cada alerta. |
| P05 | Actuar | Desde una alerta abre la ficha validada y lee una sugerencia concreta. Nunca se modifica la tienda. |
| P06 | Conocer la incertidumbre | Con menos de ocho válidas se oculta la nota. Si falla el agente queda disponible el informe básico cuando hay evidencia. |
| P07 | Probar sin tienda | Una colección sintética precalculada, rotulada como ejemplo, permite explorar todas las vistas sin llamadas externas. |

## Límites de la primera versión

- Una categoría y una vista principal por producto. Hasta 30 productos elegidos. Primero fotografías de objeto aislado, fondo uniforme y encuadre comparable.
- Fuente prioritaria Shopify con sitemap público y colecciones HTML. Segunda ruta genérica mediante HTML y datos estructurados. La compatibilidad se determina por página.
- Excluir modelos, composiciones editoriales, detalles y grupos ambiguos. Si faltan señales para distinguirlos, explicar la incertidumbre. No extrapolar a todo el catálogo.
- Agente acotado para descubrimiento y revisión. Base determinista ejecutable sin credenciales de IA. Mostrar qué modalidad se utilizó.
- Fuera de v0.1 quedan autenticación, pagos, edición de fotos, comparaciones entre marcas, navegador remoto, informes públicos, PDF y vigilancia periódica.

## Cómo validar el producto

En una prueba moderada, pedir a cinco profesionales que identifiquen la ficha desviada y expliquen el motivo sin ayuda. Objetivo inicial de cuatro aciertos en cinco. Medir por separado tiempo hasta la primera evidencia, tasa de auditorías evaluables por fuente y falsos avisos revisados por una persona. Incluir los intentos incompatibles en el denominador de cobertura. Evitar optimizar el porcentaje de notas altas.

**Ejemplo sintético** · 24 fichas seleccionadas, 2 inaccesibles, 3 con modelo, 1 duplicada y 18 evaluables. Cobertura del 75 %. Una bolsa ocupa el 48 % del eje dominante frente al 78 % habitual. La acción es comprobar vista y escala antes de solicitar un reencuadre.
