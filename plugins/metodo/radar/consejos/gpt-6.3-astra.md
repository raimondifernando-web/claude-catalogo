Fuente: https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra.md (consultada 2026-12-25)
- Partí de tu prompt actual y quitá de a una las reglas genéricas de formato, estilo o diseño frontend; dejá solo las convenciones y formatos que tu flujo necesita.
- Para que no te dé la razón sin pensar cuando objetás su trabajo, pedile evaluar tu feedback por sus méritos: defender su criterio si se sostiene, investigar si duda y corregir si se equivocó.
- En tareas sin supervisión, definí cómo verificar el resultado y pedile cambiar de enfoque ante obstáculos en vez de frenar; que consulte antes de sustituir lo pedido y, si algo se bloquea, termine el resto y explique por qué.
- Si querés ver avances, definí qué contar y cada cuánto (por ejemplo, plan inicial y una nota breve cada ~60 segundos al cerrar un paso, o explicar el motivo solo antes de herramientas importantes).
- Al redactar para terceros desde notas internas, indicá destinatario y objetivo, y pedile dejar afuera deliberaciones internas o contexto que no corresponda compartir con esa audiencia.
- En código, especificá qué tests correr y que valide los parches (herramientas como apply_patch pueden decir «Done» aunque fallen). En animaciones por código, describí el movimiento y pedile revisar cuadro a cuadro.
- Entiende audio nativo sin transcribir (capta tono y ruido de fondo) y analiza video de forma agéntica; para tareas de agentes largas conviene usar lista de tareas o rúbrica para no saltear pasos.
- Esfuerzo: conserva el ajuste de esfuerzo de gpt-6.2-astra. Para problemas muy duros donde ni max alcanza (código, ciencia), ofrece razonamiento persistente capaz de trabajar hasta 24 h revisando sus propios supuestos.
- API: no admite modo Pro ni Ultrafast; quitá mode "pro" en reasoning y pasá service_tier de "ultrafast" a "fast" (u omitilo). En Agents API cambiá service_tier ("fast", "auto" o null) en el mismo pedido que model o falla.
