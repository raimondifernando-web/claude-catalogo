Fuente: https://aistudio.google.com/docs/whats-new-gemini-4-hydrogen.md (consultada 2026-12-25)
- Pensado para código diario, apps web, documentos multimodales (incluye video agéntico) y subagentes en paralelo; conviene combinarlo con Carbon o Neon para que ellos planifiquen y Hydrogen ejecute cambios y tests.
- Avisa mejor cuando falta contexto en vez de adivinar, agrupa lecturas y búsquedas en paralelo y se adapta si una herramienta falla. Ya razona solo, así que no hace falta pedirle detallar sus pasos.
- No le pidas por instrucciones de sistema emitir llamadas JSON crudas sin declarar herramientas: puede devolver MALFORMED_FUNCTION_CALL. Usá siempre herramientas nativas o salidas estructuradas.
- En max_output_tokens (default 65.536 dentro del contexto unificado de 1M) entran pensamiento y respuesta: quitá topes bajos como 8.192 y, para gastar menos tokens, bajá thinking_level en vez del tope.
- Esfuerzo (thinking_level): low para chat rápido y alto volumen; medium para código interactivo y prototipos UI; high (default) para código complejo y agentes; xhigh solo si high falla (en tareas simples sobrepiensa).
- Probá los cuatro niveles con max_output_tokens alto para que no recorte respuestas y quedate con el nivel mínimo que cumpla tu calidad.
- API: gemini-4-hydrogen rechaza minimal en thinking_level y no admite caché explícito (cachedContents, caches.create, cached_content; el implícito corre desde 4.096 tokens). Tiene plan gratis (Google usa esos datos).
- API: quitá temperature, top_p y top_k (dan 400 fuera de rango o top_k en Interactions API). Para salidas >64K poné background: true y max_output_tokens >65.536; usá previous_interaction_id y no dupliques firmas.
