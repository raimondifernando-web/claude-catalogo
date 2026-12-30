---
name: automatizacion
triggers: automatizacion automatizar workflow n8n make zapier whatsapp manychat integracion webhook flujo robot
---
Receta para armar automatizaciones.

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran al arrancar un trabajo de automatización.

1. **Quién construye:** el agente `automation-architect` (n8n principal, Make secundario, ManyChat y WhatsApp). Viene, como las skills del punto 2, en el paquete `escala-automatizacion`. Si no lo tenés, hacelo en la sesión y decilo.
2. **Skills, según lo que toque:** `n8n-workflow-patterns`, `n8n-mcp-tools-expert`, `n8n-node-configuration`, `n8n-validation-expert`, `n8n-expression-syntax`, `n8n-code-javascript`, `n8n-code-python`, `n8n-manychat`, `zapier-make-patterns`, `workflow-automation`. Un subagente no las hereda: nombralas en su pedido.
3. **Antes de crear un flujo:** buscá una plantilla y, antes de darlo por bueno, validalo. Si el conector de n8n está, trae las dos cosas (`search_templates`, `n8n_validate_workflow`).
4. **Si es n8n y ya hay flujos andando:** solo lectura por defecto y copia antes de cambiar. Un flujo que manda mensajes, cobra o paga no se cambia ni se activa sin decir qué cambia y esperar el sí; nunca se borra. Para revisar lo que ya corre, el agente `auditor-de-automatizaciones`.
5. **Nunca** bucles que escriban solos en tu sistema de gestión ni en plataformas de anuncios.
6. **Antes de decir «hecho»:** probalo con datos inventados y decí qué no se probó.
