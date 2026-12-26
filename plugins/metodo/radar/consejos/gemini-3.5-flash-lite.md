Fuente: https://aistudio.google.com/docs/whats-new-gemini-3.6.md (consultada 2026-12-25)
- Modelo más rápido y barato de la serie 3.5: ideal para alto volumen, ruteo, clasificación, extracción de documentos, JSON estructurado, subagentes y chatbots con buena consistencia de persona.
- En subagentes autónomos con herramientas o ejecución de código, dejarlo en minimal puede hacer que corte las herramientas antes de tiempo: subí el esfuerzo a medium o high. En documentos complejos, compará minimal contra high.
- Si llama herramientas de más, bajá primero el thinking_level y, si sigue, agregá en instrucciones de sistema un tope como «You have a limited action budget of <n> tool calls. Use them efficiently.».
- Como modelo Gemini 3, preferí instrucciones cortas y directas con un solo tipo de delimitador (XML o Markdown), poniendo contextos largos antes de la pregunta; responde breve salvo que pidas más detalle.
- Esfuerzo (thinking_level): minimal (default) para máxima velocidad en ruteo, clasificación y extracción masiva; low para baja latencia con algo de razonamiento; medium o high para subagentes con herramientas y varios pasos.
- API: usá gemini-3.5-flash-lite, quitá temperature, top_p, top_k (top_k da error 400 en Interactions API), candidate_count y turnos de modelo prellenados (dan 400; reemplazalos por system_instruction o salidas estructuradas).
- API: no combines thinking_level con thinking_budget (error 400). En herramientas, incluí multimedia dentro del resultado, agregá instrucciones extra tras \n\n, respetá id/name exactos y preservá firmas de pensamiento.
