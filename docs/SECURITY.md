# Seguridad, privacidad y límites de la demo

Modelo de amenazas de diseño. Verificar los controles antes de admitir URLs arbitrarias. Superficies principales · URL del usuario, enlaces y recursos extraídos, archivos comprimidos, metadatos, texto de páginas, modelos externos y acceso a informes.

## Control de salida de red

1. Un único cliente aplica política a cada URL inicial, redirect, sitemap, imagen, enlace de ficha y CDN. Aceptar HTTPS en puerto 443, sin usuario ni contraseña. Normalizar host y rechazar destinos ambiguos, IP literales, protocolos ajenos y URLs con credenciales o firmas privadas. No enviar cookies ni cabeceras internas.
2. Resolver A y AAAA. Rechazar si alguna respuesta apunta a espacio no público, loopback, link-local, servicios de metadatos o direcciones internas, incluidas representaciones IPv4 en IPv6. Conectar a la dirección validada conservando verificación TLS y nombre del servidor. Comprobar el destino efectivo y aplicar restricciones de egreso independientes.
3. Desactivar redirecciones automáticas. Revisar cada salto con máximo de tres. Navegación limitada al origen aprobado. Para imágenes admitir sólo origen y CDN explícitamente autorizados. No aceptar una lista de destinos elegida por el LLM.
4. Si el entorno no garantiza esos controles, desplegar sólo con lista cerrada de tiendas y CDN verificados o con datos sintéticos. No convertir la API en un proxy abierto.
5. Respetar robots.txt, condiciones de acceso, denegaciones y cuotas. Identificar el auditor. No iniciar sesión, resolver desafíos ni intentar rutas alternativas ante denegación. Detener o aplazar ante 429.

## Presupuesto inicial propuesto

| Recurso | Tope por auditoría salvo indicación |
|---|---|
| Solicitudes externas de catálogo y recursos | 80, incluyendo saltos y reintentos |
| Paralelismo de red | 2 por origen, 1 petición nueva por segundo por origen |
| Tiempo | 10 s por recurso, 180 s activos de trabajo y 5 min de espera de selección |
| HTML o XML | 2 MiB descomprimidos por documento |
| Fotografías | 30 seleccionadas, 8 MiB por recurso y 24 megapíxeles decodificados por imagen |
| Transferencia agregada | 80 MiB de contenido descomprimido |
| Capacidad inicial | 1 trabajo activo, 5 en cola, 3 creaciones por 10 minutos por cliente |
| Inferencia externa | Límites de [LANGGRAPH](LANGGRAPH.md) y techo monetario configurado |

Contabilizar bytes en streaming, incluso sin Content-Length. Detener descargas al superar límites. Permitir un reintento sólo para lecturas transitorias dentro del presupuesto. Aislar el decodificador y limitar CPU, memoria y tiempo. Admitir inicialmente JPEG, PNG y WebP estáticos comprobando firma, formato y tamaño. Rechazar SVG y animaciones. Desactivar DTD, entidades externas y acceso de red del parser XML.

## IA y presentación

Reducir el HTML a hechos estructurados. No pasar scripts, instrucciones, texto libre innecesario, claves ni URLs firmadas al modelo. Validar identificadores, longitud, acciones y costes en servidor. No ofrecer shell, escritura externa ni herramientas de navegación libre. Renderizar texto escapado, restringir enlaces a HTTPS validado y aislar pestañas externas. CORS sólo para orígenes configurados. CORS no sustituye autorización.

## Retención y terceros

- Modo basic sin LLM. En assisted explicar qué proveedor recibe resúmenes antes de iniciar. Sin consentimiento de envío de imágenes, impedir su salida incluso si el agente las solicita.
- Nunca enviar caras ni originales al VLM. Sólo miniaturas de objetos verificadas y sin EXIF tras habilitación explícita. Si hay duda, omitir la revisión visual.
- Destruir originales tras procesarlos. Purgar miniaturas, medidas, eventos y resultados a las 24 horas del fin o antes por borrado. Revisar temporales huérfanos al arrancar. Excluir esos directorios de copias persistentes.
- No registrar tokens, cuerpos, imágenes, consultas completas ni IP en claro en trazas de producto. Verificar también los logs del proveedor. Deshabilitar trazado externo hasta comprobar su redacción.
- Para una demo pública usar imágenes propias o con permiso. Revisar términos de terceros, información de privacidad y licencias de modelos antes de abrir el servicio.

## Pruebas que bloquean publicación

Redirección a destino no admitido, cambio DNS entre validación y conexión, mezcla de direcciones públicas y privadas, imagen sobredimensionada, catálogo que intenta cambiar el plan, lectura cruzada entre auditorías y envío externo sin autorización deben terminar sin acceso indebido. Usar dobles locales sin sondear redes reales.

Referencia defensiva · [OWASP SSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

El contenedor de renderizado se ejecuta sin red ni montajes del host, con sistema de archivos de sólo lectura y sin credenciales. El proceso padre valida hasta ocho solicitudes GET por documento, sólo scripts o datos del mismo origen. Las miniaturas externas se limitan a tres JPEG derivados de hasta 320 px y 128 KiB cada uno con hash autorizado por el operador. El hash comprueba identidad de bytes. La verificación humana previa sigue siendo imprescindible.
