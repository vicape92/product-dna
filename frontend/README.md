# ProductDNA · web

Usa Node 24 y ejecuta estos comandos desde `frontend/`.

```bash
npm ci
npm run dev
```

Vite reenvía `/api` al backend en `http://127.0.0.1:8000`. Para usar un servidor distinto define `VITE_API_BASE_URL` con su origen HTTPS antes de construir el sitio y configura `WEB_ORIGIN` en la API. Sin variable, la compilación de producción usa el mismo origen. El cliente consume eventos SSE con reconexión automática (`Last-Event-ID`), cae a consulta de estado cada cinco segundos como respaldo, permite borrar el informe privado desde la vista de resultados y mantiene el token sólo en memoria. Si recargas la página perderás el acceso al informe.

## Verificación

```bash
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

Si tienes Chromium instalado, puedes omitir la instalación y ejecutar `CHROMIUM_PATH=/usr/bin/chromium npm run test:e2e`. Las pruebas de navegador sirven el build local y simulan la API.

## Informe de ejemplo

El ejemplo va incluido en el paquete web y funciona sin red tras cargar la página. Las ilustraciones SVG originales usan cajas conocidas sobre lienzos cuadrados. El ejemplo simula seis exclusiones y representa 18 artículos válidos. No prueba la segmentación. Tras instalar el backend, regenera los datos con `../backend/.venv/bin/python tests/generate_example.py`. El script llama al dominio Python para obtener dimensiones, nota y alertas. El navegador calcula exclusivamente las guías visuales y el mapa de ocupación.

## Integración de extremo a extremo

Con las dependencias de desarrollo del backend instaladas en su entorno virtual y la web compilada, ejecuta desde frontend

```bash
PRODUCTDNA_INTEGRATION=1 npm run test:e2e
```

El servidor temporal de FastAPI usa SQLite, LangGraph y el decodificador aislado. Sustituye la tienda por ocho imágenes locales y reduce el objeto de la séptima. Playwright comprueba la selección de categoría, nota, ficha y miniatura a 360 px. El navegador sólo puede hacer peticiones a la instancia local. Ejecuta esta prueba separada de las compilaciones para evitar que la saturación de CPU agote los diez segundos por imagen.
