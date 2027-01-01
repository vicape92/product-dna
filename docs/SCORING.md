# Medición y puntuación · visual-v0.1

Especificación experimental y reproducible. Pesos y tolerancias iniciales pendientes de calibración humana. Una nota alta indica uniformidad en la muestra. Un catálogo uniformemente mal recortado también podría obtenerla. Separar siempre los avisos técnicos absolutos de la coherencia relativa.

## 1. Preparar la fotografía

Aplicar orientación EXIF, convertir a sRGB con gestión de perfil y conservar dimensiones orientadas W y H. Para inferencia reducir proporcionalmente a un máximo de 1 024 px de lado largo. Deshacer el padding antes de medir. Conservar la transformación a coordenadas originales. No centrar ni recortar antes de medir.

En objetos aislados estimar el fondo con muestras periféricas. Probar distancia de color al fondo y componentes conectados. Evaluar ONNX con un modelo ligero como U²-Net si hay bajo contraste. Antes de distribuir pesos comprobar procedencia, licencia, versión y checksum. Fijar método por cohorte para no mezclar sesgos.

Excluir archivos ilegibles, transparencias sin fondo definido, modelo humano, editorial, detalle, duplicados exactos y máscaras ambiguas. Como filtros iniciales someter a revisión máscaras con área menor del 1 % o mayor del 95 %, varias piezas inconexas relevantes o contacto con el límite. Registrar esos casos como avisos para no ocultar posibles recortes. No confundir sombras con producto. Una detección de persona no requiere identificación facial.

## 2. Geometría

Caja de primer plano en píxeles con esquina superior izquierda incluida y extremo inferior derecho excluido. Normalizar x por W e y por H.

- `w = x1 − x0`, `h = y1 − y0`. Escala `s = max(w,h)`. Para formas muy distintas separar subfamilias.
- Centro `cx = (x0+x1)/2` y `cy = (y0+y1)/2`. La referencia es el centro mediano de la cohorte.
- Márgenes izquierdo, superior, derecho e inferior iguales a `x0, y0, 1−x1, 1−y1`. Aire mínimo `m` = menor de los cuatro.
- Relación de aspecto del archivo `r = W/H`. Medir resolución de la variante descargada y advertir si el CDN limita el tamaño.
- Fondo en CIELAB con blanco D65. Muestrear exterior de máscara dilatada intersectado con banda periférica del 10 %. Exigir al menos 5 % del lienzo utilizable. Color `b` = mediana de cada componente. Variación interna `u` = percentil 90 de distancia CIE76 a b. Con `u > 15` tratar como fondo complejo y explicar la exclusión.

## 3. Distancias y pesos

Calcular medianas sobre todas las válidas, incluidos atípicos. Para vectores, mediana por componente. Para percentiles interpolar linealmente en el índice (n−1)p. La columna T indica la distancia que consume toda la puntuación individual de esa dimensión.

| Dimensión | Peso | Distancia d por imagen | T |
|---|---:|---|---:|
| Escala | 25 | valor absoluto de s menos su mediana | 0,15 |
| Alineación | 20 | distancia euclídea del centro al centro mediano | 0,10 |
| Uniformidad del fondo | 15 | u, variación interna absoluta | 12 ΔE76 |
| Márgenes | 15 | diferencia absoluta de m frente a su mediana | 0,08 |
| Color de fondo | 10 | distancia CIE76 entre b y el color mediano | 10 ΔE76 |
| Proporciones | 10 | valor absoluto de ln(r / mediana de r) | 0,15 |
| Resolución de entrega | 5 | máximo entre 0 y 1 − lado largo en px / 1200 | 1 |

La resolución es una señal técnica limitada. No afirmar nitidez ni resolución del original. Escala, posición y márgenes están correlacionados. Evaluar su doble efecto antes de estabilizar pesos.

## 4. Agregación y alertas

Para cada imagen y dimensión calcular `q = 100 × (1 − min(1,d/T))`. La dimensión es la media de q. La nota global es la suma de las siete medias por sus pesos dividida entre 100. Conservar precisión y redondear sólo para presentar, al entero más próximo con mitades hacia arriba. No imputar valores faltantes ni repartir pesos. Una foto sin medidas completas se descarta con motivo.

Emitir aviso por dimensión cuando `d/T ≥ 0,5` y prioridad alta cuando `d/T ≥ 1`. Como contexto estadístico mostrar también MAD de escala, mediana de las desviaciones absolutas respecto a la mediana. Con MAD cero no dividir ni inventar un valor z. Ordenar alertas por pérdida ponderada descendente y desempatar por ID.

Exigir al menos ocho válidas y cobertura de al menos 50 %. En otro caso `score = null` y estado `insufficient_evidence`. Mostrar n y cobertura, nunca un porcentaje de confianza inventado. Un informe parcial con suficientes datos conserva nota y advertencia visible.

## 5. Vectores de prueba

- Ocho fotos idénticas con fondo perfectamente liso y lado largo de 1 500 px dan 100. Si una imagen se desplaza horizontalmente 0,10 sin alterar el margen mínimo, alineación media 87,5 y global 97,5, visible 98.
- Caja en lienzo de 1 000 × 1 500 desde (100, 150) hasta (900, 1350) produce w y h de 0,8, centro (0,5, 0,5) y cuatro márgenes de 0,1.
- Escala 0,48 frente a 0,78 implica −30 puntos porcentuales y q de escala igual a cero. No equivale a un 30 % de reducción relativa.
- Siete válidas de siete y ocho de diecisiete quedan sin nota. Ocho de dieciséis permiten puntuar.

## 6. Calibración pendiente

Recopilar muestras autorizadas por categoría. Dos profesionales etiquetan por separado comparabilidad y alertas. Resolver discrepancias y dividir por tienda para que calibración y prueba no compartan catálogo. Medir precisión, exhaustividad, cobertura y error de caja. Registrar tolerancias y fixtures por versión. Nunca ajustar umbrales para favorecer una tienda concreta.

## Adaptador experimental de visual-v0.1

La primera implementación estima la mediana periférica y toma como primer plano los píxeles a más de 22 ΔE76. Conserva la mayor componente 8-conexa y excluye la imagen si otra alcanza el 5 % del área principal. La dilatación para medir fondo usa un núcleo de 5 × 5. Se rechazan polígonos degenerados. Estos umbrales requieren calibración.

En la [prueba de contraste](../backend/tests/test_vision.py), sobre blanco se conserva el asa de un objeto oscuro y se omite una sombra gris clara. Al cambiar el objeto a gris claro se descarta por contraste insuficiente. La clasificación semántica de personas, estilos y vistas sigue pendiente. Limitar los orígenes admitidos a colecciones comparables verificadas.

## Diagnóstico views-v0.3 junto al índice visual-v0.1

Antes las fotos contribuían a su propia comparación. Ahora se ordenan las fichas por identificador y se elige uniformemente la mitad redondeada hacia abajo, con mínimo de ocho y máximo de doce o todas si hay menos de ocho. Todas las vistas de una ficha permanecen juntas. Cada regla requiere ocho observaciones de su señal. Se congelan los perfiles antes de medir las demás fichas.

La nota descriptiva usa todas las principales admisibles. El cumplimiento usa sólo las principales reservadas frente a las referencias de aprendizaje y requiere ocho válidas en cada grupo y cobertura mínima del 50 %. Si faltan datos se devuelve null. En la [prueba de separación](../backend/tests/test_holdout.py), cambiar la escala de diez fichas de evaluación reduce el cumplimiento de 100 a 60 sin mover los perfiles.

- La frecuencia de contacto con el borde se compara con el indicador individual 0 o 1 y tolerancia de 0,25. Un detalle con borde resulta habitual si al menos el 75 % de sus referencias tiene contacto y cumple las demás reglas. En una vista completa se revisa el posible recorte incluso cuando sea frecuente. Si la intención es desconocida se conserva la duda.
- Para las demás señales se usa mediana y tolerancia de tres desviaciones absolutas medianas, con mínimos experimentales de 120 px en lado largo, 0,05 en proporción, 0,075 en escala, 0,05 en distancia al centro del lienzo y 0,04 en margen. Para resolución sólo cuentan déficits. Las tres últimas señales geométricas se reservan al producto completo.
- Antes, ocho primeros planos etiquetados con contacto en el borde acababan en ocho descartes técnicos. Ahora sirven para calibrar un perfil que permite aceptar nuevos detalles similares sin entrar en la nota de producto completo. Siete referencias no establecen una regla. Ver [pruebas de perfiles](../backend/tests/test_profiles.py).

Los pesos y distancias del índice visual-v0.1 se conservan. Se distingue la versión de selección y diagnóstico porque puede cambiar la muestra principal. Las reglas son experimentales y requieren calibración humana.
