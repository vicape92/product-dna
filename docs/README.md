# ProductDNA · mapa de documentación

Especificación inicial del 30 de diciembre de 2026. Los documentos describen el sistema propuesto. El [README raíz](../README.md) indica el estado real de implementación.

## Rutas de lectura

| Documento | Pregunta que resuelve |
|---|---|
| [PRD](PRD.md) | ¿Quién utiliza el producto y qué incluye la demo? |
| [DESIGN](DESIGN.md) | ¿Qué ve el usuario desde la URL hasta la ficha desviada? |
| [ADR](ADR.md) | ¿Qué decisiones se han adoptado y cuáles requieren pruebas? |
| [ARCHITECTURE](ARCHITECTURE.md) | ¿Cómo se separan dominio, aplicación y adaptadores? |
| [DISCOVERY](DISCOVERY.md) | ¿Cómo se descubren y eligen fotos comparables? |
| [SCORING](SCORING.md) | ¿Qué mide la nota y cuándo se omite? |
| [LANGGRAPH](LANGGRAPH.md) | ¿Qué puede decidir el agente y cómo se controla? |
| [API](API.md) | ¿Cómo se crea, observa, cancela y consulta un trabajo? |
| [SECURITY](SECURITY.md) | ¿Qué límites protegen la red, los datos y el presupuesto? |
| [TESTING](TESTING.md) | ¿Cómo se demuestra que funciona? |
| [OPERATIONS](OPERATIONS.md) | ¿Cómo se publicará y revertirá la demo? |
| [ROADMAP](ROADMAP.md) | ¿Qué implementar primero y qué recortar? |
| [AGENTS](AGENTS.md) | ¿Cómo colaborar en el código? |

## Vocabulario común

- **Cohorte** · fotografías comparables por categoría, vista y estilo.
- **Manifiesto** · lista fija de productos elegidos antes de medir.
- **Cobertura** · fracción del manifiesto con mediciones válidas.
- **Alerta** · desviación medible que merece revisión, sin presuponer un error.
- **Modo básico** · flujo sin LLM que puede utilizar visión artificial local.
- **Modo asistido** · el agente propone acciones e interpreta evidencias limitadas.

Para el primer cambio leer la [guía del repositorio](../AGENTS.md) y empezar por los vectores sintéticos de SCORING. Si cambian las reglas, actualizar en el mismo commit el contrato afectado y sus pruebas.
