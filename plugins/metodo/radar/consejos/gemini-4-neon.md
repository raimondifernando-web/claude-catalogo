Fuente: https://aistudio.google.com/docs/whats-new-gemini-4-neon.md (consultada 2026-12-25)
- Ideal para ingeniería de software compleja, ciencia y análisis denso (PDFs, planillas, legal, finanzas) con cierre rápido; queda entre Hydrogen (uso diario) y Carbon (máximo razonamiento) y puede orquestar subagentes con ellos.
- No le pidas por texto emitir llamadas JSON a herramientas sin declararlas: puede fallar con MALFORMED_FUNCTION_CALL. Declará siempre herramientas nativas o esquemas de salida estructurada.
- El contexto unificado de 1M comparte entrada, pensamiento y salida, y max_output_tokens (default 65.536) abarca pensamiento más respuesta: sacá topes bajos (como 8.192) y para gastar menos bajá thinking_level en vez del tope.
- En pedidos complejos puede demorar varios minutos: usá background: true o timeouts de al menos 15 minutos. Ya razona solo (no hace falta pedirle mostrar pasos); para razonamiento pesado ayuda «Think very hard before answering».
- Esfuerzo (thinking_level): low para chat rápido y volumen; medium para código interactivo y prototipos UI; high (default) para código complejo, agentes y documentos; xhigh solo si high no alcanza (más lento y caro).
- Probá los cuatro niveles con un max_output_tokens amplio para que no recorte respuestas y quedate con el nivel más bajo que cumpla la calidad que buscás.
- API: gemini-4-neon solo funciona en plan pago y rechaza thinking_level en minimal con error. No admite caché explícito (cachedContents, caches.create, cached_content): quitalo (el caché implícito se activa desde 4.096 tokens).
- API: quitá temperature, top_p y top_k (dan 400 fuera de rango o top_k en Interactions API). Para salidas >64K poné background: true y max_output_tokens >65.536; usá previous_interaction_id y no dupliques firmas.
