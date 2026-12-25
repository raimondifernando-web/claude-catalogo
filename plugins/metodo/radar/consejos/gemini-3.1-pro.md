Fuente: https://aistudio.google.com/docs/models/gemini-3.1-pro.md (consultada 2026-12-25)
- Está optimizado para ingeniería de software y agentes de varios pasos que exigen uso preciso de herramientas; acepta texto, imagen, video, audio y PDF, y responde en texto.
- Si tu agente combina bash con herramientas propias (como view_file o search_code), usá el endpoint gemini-3.1-pro-preview-customtools, que prioriza mejor tus herramientas.
- Ojo con gemini-3.1-pro-preview-customtools: fuera de flujos con bash y herramientas propias puede tener variaciones de calidad; en esos casos usá gemini-3.1-pro-preview.
- En Gemini 3, da mejores resultados con pedidos directos y estructura consistente (etiquetas XML como <context> y <task>, o títulos Markdown); por defecto es breve, así que pedí detalle si lo querés.
- Con mucho contexto, poné todos los documentos primero, la consigna al final y un puente claro como "Based on the information above...".
- El pensamiento interno es automático y no hace falta pedirle que escriba sus pasos; para problemas pesados, agregar "Think very hard before answering" puede mejorar el resultado usando más tokens.
- No tiene nivel gratuito (Free Tier): requiere plan pago, y el código de modelo en API es gemini-3.1-pro-preview (o gemini-3.1-pro-preview-customtools).
- No soporta generación de audio, generación de imágenes ni Live API, y en Gemini 3 y posteriores candidate_count no está soportado.
- Mantené los valores por defecto de temperature, top_p y top_k (o quitalos), ya que Google los está retirando en los modelos posteriores de la serie.
