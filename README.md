# ProductDNA

Auditoría de coherencia visual para tiendas online. A partir de una URL pública, ProductDNA busca fotografías comparables, mide sus diferencias y muestra qué fichas conviene revisar y por qué.

**Estado · pasos 1 y 2 del plan.** El paquete Python calcula la coherencia visual de una muestra ya medida. Incluye un informe de dominio y ocho imágenes sintéticas reproducibles. Todavía no hay extracción de tiendas, segmentación, API, interfaz ni despliegue.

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
