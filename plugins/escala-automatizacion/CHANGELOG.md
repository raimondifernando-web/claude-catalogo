# escala-automatizacion

## 0.2.7 — 2026-12-30
- **Leer una ejecución de n8n sin traer datos de clientes.** Las dos skills que miran ejecuciones ahora dicen cómo pedir solo el paso que hace falta. Va junto con el freno nuevo de `metodo` 0.99.6. Llega solo con el paquete.

## 0.2.6 — 2026-12-25
- **`mcp-builder` vuelve a poder probar conectores.** Su programa de prueba llamaba a un modelo de Claude que ya no existe y fallaba. Ahora usa el vigente. El autor todavía no lo corrigió; cuando lo haga, se toma su versión.

## 0.2.5 — 2026-12-23
- **El freno de esos dos agentes ahora actúa solo**, no depende de que se acuerden: antes de comprar, publicar, compartir, mandar, borrar, tocar servidores o cambiar anuncios con un conector, te aparece la pregunta. Leer, dejar un borrador y crear un flujo apagado no preguntan.
- Ya no abren ayudantes por su cuenta: uno de esos podía saltarse la pregunta.
- Límite: solo ve conectores. Lo hecho desde la terminal o el navegador sigue los permisos normales de Claude.

## 0.2.4 — 2026-12-23
- `data-engineer` y `automation-architect` proponen y esperan tu sí antes de gastar en publicidad, mandar mensajes, borrar o tocar servidores.

## 0.2.3 — 2026-12-22
- 4 skills de n8n al día con su autor: funciones, errores comunes, nodos y falsos positivos.

## 0.2.2 — 2026-11-27
- Sincronizadas skills desde ~/.claude/skills.


## 0.2.1 — 2026-11-16
- Sincronizadas skills desde ~/.claude/skills.


## 0.2.0 — 2026-10-29
**Agente nuevo `auditor-de-automatizaciones`:** revisa la seguridad y la confiabilidad de tus flujos de n8n, Make y Zapier (credenciales expuestas, webhooks, manejo de errores). Solo lee y reporta.

## 0.1.1 — 2026-10-12
- **`ci-cd-and-automation` se mueve al plugin `agent-skills`** (mismo contenido, lo mantiene su autor y se actualiza solo). Este paquete lo declara como dependencia: se instala solo, no tenés que hacer nada. Antes quedaba repetida si ya tenías `agent-skills`.

## 0.1.0 — 2026-09-27
- **Paquete nuevo, para automatizar procesos**: «cuando entra un mail con X, que se cargue en Y y me avise por WhatsApp».
- **n8n** (7 skills de czlonkowski/n8n-skills): código JavaScript y Python, expresiones, configurar nodos, validar flujos y patrones de workflows. Si tenés conectado el MCP de n8n, Claude lo usa mejor.
- **`n8n-manychat`**: ManyChat e Instagram/WhatsApp dentro de n8n. **`zapier-make-patterns`** y **`workflow-automation`**: cuándo conviene Zapier, Make o n8n, y cómo armar flujos que no se rompan.
- **`ci-cd-and-automation`**, **`entra-app-registration`** (registrar una app en Microsoft 365/Entra) y **`mcp-builder`** (construir tu propio conector MCP).
- **3 agentes**: `automation-architect` diseña el flujo desde el relevamiento hasta la prueba, `data-engineer` arma pipelines de datos y `deployment-engineer` ayuda a publicarlos.
- Cada pieza externa trae su `ORIGEN.txt` y la licencia de su autor.
