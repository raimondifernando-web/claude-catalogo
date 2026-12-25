Fuente: https://developers.openai.com/api/docs/models/gpt-6-luna.md (consultada 2026-12-25)
- Es el modelo más eficiente de OpenAI para tareas acotadas y de alto volumen; acepta texto e imágenes y responde en texto.
- Para herramientas integradas como web_search, computer_use o mcp, usá la Responses API, que también admite ventanas en segundo plano con descuento (beta pública).
- Admite residencia de datos en la UE con procesamiento Standard, Fast, Flex y Batch.
- Acepta reasoning.effort en none, low, medium (por defecto), high, xhigh y max; si usabas minimal, empezá con low y compará.
- Podés cambiar el esfuerzo a mitad de conversación sin perder caché usando un ítem configuration_update en pedidos estándar de un solo agente.
- En Chat Completions, el llamado a funciones solo anda con reasoning_effort en none; para razonar con herramientas usá la Responses API.
- Si el esfuerzo no es none, quitá temperature, top_p y top_logprobs (en Chat Completions también logprobs, y en Responses message.output_text.logprobs de include).
- Al migrar desde GPT-5.5 o anterior, reemplazá prompt_cache_retention por prompt_cache_options.ttl con el valor "30m".
