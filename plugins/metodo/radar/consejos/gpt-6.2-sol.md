Fuente: https://developers.openai.com/api/docs/models/gpt-6.2-sol.md (consultada 2026-12-25)
- Es el modelo recomendado de OpenAI para el trabajo diario, desde programar hasta correr agentes a escala.
- Acepta texto e imágenes y devuelve texto; si necesitás audio o video, no lo soporta.
- Usalo con la Responses API para llamar herramientas como web_search o computer_use, y para delegar trabajo a subagentes con Multi-agent beta.
- En la Responses API admite ventanas en segundo plano con descuento (beta pública), y en Batch cuesta la mitad de la tarifa estándar.
- La API rechaza cualquier pedido que configure el esfuerzo de razonamiento en none.
- No soporta Realtime, fine_tuning ni predicted_outputs.
