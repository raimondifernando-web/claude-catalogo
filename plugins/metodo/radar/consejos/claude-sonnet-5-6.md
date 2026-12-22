Fuente: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md (consultada 2026-12-22)
- Probá primero tus prompts como están; agregá texto de la guía solo donde veas la conducta que describe.
- El effort por defecto ahora es medium (en 5.5 era high): para seguir en high, fijalo. Si importa el costo, probá low.
- El pensamiento no se puede apagar (between_tools da error 400): para pensar menos usá low y pedilo en el system prompt.
- max_tokens incluye el pensamiento: en max (y a veces high o xhigh en código largo) puede quedarse sin respuesta.
- Si pregunta de más, pedile que termine la tarea, elija lo sensato y lo diga, y frene solo antes de algo riesgoso.
- A veces hace cambios o manda mensajes que no pediste: pedí el cambio más chico que cumpla y que lo demás lo sugiera.
- Puede buscar de más en la web: pedile pocas búsquedas a la vez y responder cuando cada parte tenga una buena fuente.
