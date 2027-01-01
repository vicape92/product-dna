# Descubrimiento y selección del catálogo

Objetivo inicial · obtener una muestra defendible de una única categoría sin credenciales. Cada petición, incluida una de imagen o XML, satisface [SECURITY](SECURITY.md).

## Estrategia

1. Validar URL y política de acceso. Distinguir portada, colección y ficha mediante señales observables. Una ficha aislada permite sugerir su colección si está enlazada. En otro caso solicitar una categoría.
2. Para una colección, priorizar fichas enlazadas en el listado, datos ItemList y tarjetas repetidas. Mantener el filtro de la categoría. Nunca ampliar silenciosamente al dominio entero.
3. Para portada, detectar enlaces a colecciones. En Shopify, probar el índice público de sitemaps y los mapas de productos dentro del presupuesto. Un sitemap de productos facilita localizar fichas e imágenes, pero por sí solo no demuestra pertenencia a una colección.
4. Resolver datos Product y ProductGroup, arrays, objetos con @graph y variantes. Elegir como imagen principal la imagen de tarjeta asociada a la ficha cuando se audita el listado. Si se usa la imagen de ficha, mantener una cohorte independiente y señalar la fuente.
5. En HTML genérico asociar cada imagen a un enlace de ficha verificable. Resolver rutas relativas y srcset según tamaño. Ignorar logotipos, banners, placeholders, sprites y vistas al pasar el ratón. Documentar la resolución descargada.
6. Sin candidatos fiables, devolver `unsupported_store`. Ante denegación, detener esa fuente. El modo predeterminado usa HTML estático. Nunca se eluden controles.

## Cohorte y muestreo reproducible

- Agrupar por colección, subfamilia observable, vista y tipo de fotografía. No inferir que compartir URL de categoría implica forma comparable. Ante varias opciones, ofrecer hasta cinco con nombre y recuento observado.
- Deduplicar por ficha canónica antes de seleccionar. Conservar parámetros necesarios para identificar variantes. Eliminar sólo rastreadores conocidos. Una vista por producto, sin ponderar productos con más imágenes.
- Ordenar por identificador estable y repartir hasta 30 posiciones uniformemente entre el primer y último índice. Para N candidatos y k mayor que uno, elegir `floor(i × (N−1)/(k−1))` para i desde 0 hasta k−1. Con uno, elegir el primero. Con cero, detener.
- La primera tanda procesa hasta 20. Si hay más, el plan básico completa el resto dentro de los límites. El agente puede anticipar la segunda tanda ante poca evidencia. Nunca sustituir una anomalía por otra fotografía más típica.
- Congelar el listado seleccionado antes de medir. Marcar como pendientes las entradas sin procesar. Al terminar asignar a cada una una medida válida o un único motivo de descarte, incluido `budget_exhausted` cuando proceda.
- Una coincidencia exacta de imagen entre fichas conserva la primera por orden y marca las demás como `duplicate`. Parecido visual por sí solo no demuestra duplicidad.

## Contabilidad

`discovered` cuenta fichas únicas observadas en la cohorte, no el tamaño total de la tienda. `selected` es el tamaño del manifiesto. `valid + excluded = selected` al finalizar. Cobertura = válidas / seleccionadas. Con cero seleccionadas la cobertura queda sin valor. Informar de paginación incompleta y sesgo de selección.

## Referencias de implementación

[Mapa del sitio de Shopify](https://help.shopify.com/es/manual/promoting-marketing/seo/find-site-map) · [Product en Schema.org](https://schema.org/Product) · [Variantes de producto](https://developers.google.com/search/docs/appearance/structured-data/product-variants). Validar el comportamiento de cada adaptador con fixtures y pruebas autorizadas antes de declarar soporte.

## Comprobación de compatibilidad de visual-v0.1

En el listado español de bolsos de mujer de Mango, antes de admitir los parámetros de dimensiones del CDN se rechazaban todas las URLs de imagen. Después se identificaron ocho fichas con foto de tarjeta. La política de selección se mantiene. Se conserva la primera vista admitida por ficha, incluso si después se descarta al medir. No se han incorporado fotografías ni HTML de terceros a las pruebas.

## views-v0.3 · Muestra de galería por categoría

Se procesan hasta tres categorías por separado, con 30, 15 o 10 fotos por categoría según la selección. Se conserva la tarjeta principal y se recogen hasta cinco alternativas distintas de la misma variante. Las etiquetas explícitas de vista, texto alternativo y metadatos estructurados aportan señales de producto completo, detalle o modelo. Un nombre de archivo, el orden y el contacto con el borde no demuestran la intención. Ante etiquetas ausentes o contradictorias la vista queda desconocida. Un contorno aislado medible permite estimar producto completo y se marca como inferencia en el informe. Esta heurística puede confundirse con un detalle aislado.

Antes se tomaba una sola foto por ficha. Ahora se reparten hasta 30 fotos entre principales y vistas de diagnóstico, con una alternativa por tipo distinto y como máximo una alternativa sin etiquetar por ficha. Se muestrean uniformemente las fichas del conjunto ordenado y se reserva espacio para las vistas manteniendo al menos diez fichas si existen. Con 60 productos que ofrecen vista completa y detalle en una sola categoría, se pasa de 15 fichas y 15 detalles a 16 fichas y 14 detalles para reservar ocho productos de evaluación. Las alternativas nunca sustituyen la foto principal ni aportan peso extra a la nota. La representatividad se limita a las fichas observadas en el listado accesible.

En portadas Shopify o regionales como /es/es sin colecciones enlazadas, se consulta el sitemap y se prueban hasta cinco categorías compatibles. El análisis ampliado sigue como máximo dos enlaces rel=next con origen, ruta y filtros iguales y página consecutiva. Tras seleccionar, visita hasta doce fichas espaciadas por categoría para completar galerías estáticas. El navegador opcional sólo interviene en el descubrimiento, con hasta tres documentos HTML y cuatro desplazamientos por documento. Una denegación de acceso interrumpe la fuente. El muestreo sistemático no garantiza representatividad estadística.
