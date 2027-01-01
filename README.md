# ProductDNA

Auditoría de coherencia visual para tiendas online. A partir de una URL pública, ProductDNA busca fotografías comparables, mide sus diferencias y muestra qué fichas conviene revisar y por qué.

**MVP local con diagnóstico por tipo de foto y asistencia opcional de OpenRouter.** La web incluye un ejemplo sintético sin conexión. El backend procesa listados y galerías de orígenes permitidos, segmenta objetos aislados y guarda informes privados. La verificación usa catálogos simulados. Falta validar una colección real autorizada y el despliegue.

## Probar la aplicación

Con Node 24, desde la raíz, ejecuta en una terminal

```bash
cd frontend
npm ci
npm run dev
```

Abre la dirección de Vite y elige «Explorar informe de ejemplo». La colección de bolsos permite comparar contornos, ocupación y encuadre. La nota de 93 sobre 100 procede del dominio Python con 18 mediciones de 24 referencias sintéticas. [Instrucciones y pruebas de la web](frontend/README.md).

Para activar la API en otra terminal, usa Linux, Python 3.12 y uv 0.13.

```bash
cd backend
uv sync --locked
uv run uvicorn productdna.bootstrap:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

Vite reenvía las peticiones de la API. Las listas de tiendas y CDN están vacías inicialmente. Antes de configurar `STORE_HOSTS` e `IMAGE_HOSTS`, verifica permisos, controles de egreso y que las fotos principales muestren objetos aislados. Consulta [operaciones](docs/OPERATIONS.md) y [seguridad](docs/SECURITY.md). La prueba `tests/test_api.py::test_audit` recorre todas las etapas con una tienda simulada y ocho PNG locales.

## Diagnóstico por categoría

El análisis ampliado busca paginación y galerías de fichas. Se pueden elegir hasta tres categorías con 30 fotos en total. Para medir cumplimiento independiente, elige una sola categoría con al menos 16 productos válidos. En el informe, abre **Reglas por tipo de foto** para consultar referencias, tolerancias y comprobaciones. El ejemplo sintético incluye detalles con recorte habitual y una vista sin identificar. La nota sigue describiendo las fotos principales de producto completo. La clasificación combina etiquetas de la galería y señales geométricas. Las reglas se aprenden por categoría y por vista. Las fichas de aprendizaje quedan fuera de la evaluación independiente. Los detalles admiten recortes habituales.

El modo asistido se activa expresamente en el formulario. [Configura OpenRouter en el servidor](docs/OPERATIONS.md) para seleccionar controles por vista y revisar hasta tres casos dudosos. Por defecto se envían estadísticas y códigos acotados. La sugerencia visual requiere consentimiento adicional y miniaturas verificadas previamente. Sin configuración válida se conservan las comprobaciones locales.

## Por dónde empezar

- [Índice de documentación](docs/README.md)
- [Producto y alcance](docs/PRD.md)
- [Experiencia de usuario](docs/DESIGN.md)
- [Arquitectura y dependencias](docs/ARCHITECTURE.md)
- [Plan de implementación](docs/ROADMAP.md)
- [Instrucciones para colaboradores y agentes](AGENTS.md)

El informe describe una muestra de una categoría. No estima conversión ni califica la dirección artística de una marca.

## Comprobar el backend

Con Python 3.12 o posterior y uv 0.13, desde la raíz del repositorio:

```bash
cd backend
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

Tras instalar las herramientas, la suite funciona sin red. [El manifiesto](backend/tests/fixtures/manifest.json) describe las ocho imágenes que se generan en un directorio temporal. Las pruebas de puntuación usan medidas conocidas directamente.

[El dominio](backend/src/productdna/domain/scoring.py) recibe un resultado por producto seleccionado, sea una medición completa o una exclusión con motivo. Con ocho mediciones iguales se obtiene 100. Al desplazar una caja un 10 % del ancho sin cambiar el margen mínimo, la nota baja a 97,5 y se presenta como 98. Véanse los [vectores del método visual-v0.1](docs/SCORING.md) y las [pruebas ejecutables](backend/tests/test_scoring.py).
