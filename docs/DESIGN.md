# Diseño de producto · ProductDNA

## Dirección visual

Una mesa de revisión fotográfica. La imagen ocupa el espacio principal y los controles de inspección permanecen cerca de ella. La primera pantalla responde a una acción y el informe a dos preguntas, qué se desvía y dónde comprobarlo.

| Token | Valor inicial | Uso |
|---|---|---|
| canvas | #F6F6F3 | Fondo neutro |
| surface | #FFFFFF | Fotografías y paneles |
| ink | #17191C | Títulos y medidas |
| muted | #545B66 | Texto auxiliar |
| accent | #2449C9 | Acción, foco y referencia |
| warning | #92400E | Revisión pendiente |
| critical | #A32121 | Desviación alta |
| spacing | 4, 8, 12, 16, 24, 32, 48, 64 px | Ritmo de composición |

Tipografía de sistema sans serif, cifras tabulares y monoespaciada para IDs. Título de portada entre 36 y 64 px, cuerpo 16 px y etiquetas 14 px. Máximo de 1 280 px, doce columnas en escritorio y cuatro en móvil. Comprobar contraste real con el fondo de cada componente.

### Identidad visual

El [símbolo de ProductDNA](../frontend/public/productdna.svg) es una doble hélice. Cada letra de PRDCT representa un nucleótido individual con su propio círculo y enlace. La secuencia se lee de izquierda a derecha siguiendo la hebra azul oscuro. Los puntos claros representan los nucleótidos de la hebra complementaria.

## Pantalla 1 · Entrada

Cabecera con nombre y enlace «Cómo se calcula». Titular «¿Qué fotos se salen del patrón de tu tienda?». Campo con etiqueta visible «URL de tienda o categoría», ejemplo `https://tienda.example/bolsos` y acción «Analizar tienda». En móvil, botón debajo a todo el ancho. Texto auxiliar «Hasta 30 productos de una categoría pública». Enlace secundario «Explorar informe de ejemplo».

Indicar retención y uso de proveedores antes de iniciar. El análisis multimodal externo se habilita aparte y queda desactivado inicialmente. No mostrar resultados de marcas reales como reclamo sin autorización.

## Pantalla 2 · Descubrimiento y ejecución

- Tras enviar, bloquear el doble envío. Mostrar dominio saneado, etapa real, tiempo y «Cancelar». Antes de conocer el total usar progreso indeterminado.
- Si hay varias categorías, mostrar tarjetas con título, número observado y acción «Auditar esta categoría». Informar del tiempo de espera restante.
- Con manifiesto congelado mostrar «12 de 24 procesadas · 10 válidas · 2 descartadas». Una exclusión cuenta como procesada. Sin porcentajes simulados.
- Registro desplegable de acciones verificadas del agente. Si pasa a modo básico, indicar «Seguimos con las mediciones automáticas». En desconexión conservar el último estado y ofrecer reconexión.

## Pantalla 3 · Informe

1. **Contexto**. Dominio, categoría, fuente, hora, versión del método, modo de ejecución y distintivo de muestra parcial o ejemplo.
2. **Resumen**. Nota sobre 100, número de válidas y cobertura juntos. Siete barras horizontales con valor legible y enlace a la definición. Al elegir una, filtrar alertas.
3. **Comparador**. Ocho columnas para el lienzo y cuatro para evidencia. Alternar «Contornos», «Ocupación» y «Foto». En móvil colocar evidencia debajo del lienzo.
4. **Cola de revisión**. Miniatura, referencia, dimensión, valor observado, referencia estadística, diferencia y prioridad. Filtrar por motivo y alternar válidas o excluidas. Cada fila abre el detalle.
5. **Detalle**. Foto sin recorte, contorno, caja observada y guía mediana. Mostrar recomendación separada de medición. Acciones «Abrir ficha» y «Siguiente». Al cerrar devolver foco a la fila.

## Especificación del overlay

Normalizar cada contorno respecto al lienzo original. Representar sobre un lienzo de proporción mediana con aviso de coordenadas relativas. Nunca ajustar por separado el tamaño de cada objeto. En la vista individual usar la proporción real y `object-fit: contain`. Aplicar a caja y máscara la misma escala y desplazamiento de la imagen.

Trazos grises semitransparentes para la muestra, azul discontinuo para la caja de medianas y línea sólida para selección. El mapa de ocupación divide las máscaras que cubren cada celda de una cuadrícula de 128 × 128 por el número de válidas. Leyenda de 0 a 100 %. La caja mediana es una referencia estadística, no el contorno de un producto real.

## Estados críticos y accesibilidad

| Situación | Mensaje y acción |
|---|---|
| Fuente no compatible | «No encontramos fichas públicas. Prueba con la URL de una categoría». |
| Acceso denegado | «La tienda no permite esta consulta». Volver o probar el ejemplo. |
| Muestra insuficiente | Mostrar «Sin puntuación», recuento y motivos. Ofrecer otra categoría. |
| Resultado parcial | Identificar el límite y cuántas fotos quedaron sin revisar. |
| Informe caducado | Explicar que se borraron los datos y permitir iniciar otro análisis. |

Todo el recorrido funciona con teclado. Foco visible, etiquetas además de color, resumen textual equivalente al canvas, botones de al menos 44 px y anuncios de cambio de etapa mediante región viva moderada. Respetar reducción de movimiento. Verificar a 360, 768 y 1 440 px y con zoom del 200 %.
