# Radar de modelos

> Generado desde `RADAR.yaml` (`radar.py md`). No se edita a mano. Última actualización: **2027-01-01**.
> `[a verificar]` = dato de la investigación que todavía no se leyó de primera mano.

Para elegir: `radar.py elegir <categoría>`; si falta el plan A te devuelve el B o el C.

## Modelos vigentes

Último modelo de cada familia (lo escribe el robot; el orden A/B/C de abajo es a mano).

| Familia | Modelo | Alta |
|---|---|---|
| Claude Haiku | claude-haiku-5-5 | 2026-10-07 |
| Claude Sonnet | claude-sonnet-5-6 | 2026-12-21 |
| Claude Opus | claude-opus-5-6 | 2026-12-21 |
| Claude Fable | claude-fable-5-2 | 2026-11-09 |
| GPT Sol | gpt-6.2-sol | 2026-11-17 |
| GPT Astra | gpt-6.3-astra | 2026-12-11 |
| GPT Luna | gpt-6-luna | 2026-09-22 |
| Gemini Flash | gemini-3.8-flash | 2026-09-02 |
| Gemini Flash-Lite | gemini-3.5-flash-lite | 2026-07-21 |
| Gemini Pro | gemini-3.1-pro | 2026-02-19 |
| Gemini Neon | gemini-4-neon | 2026-11-18 |
| Gemini Carbon | gemini-4-carbon | 2026-11-10 |
| Gemini Hydrogen | gemini-4-hydrogen | 2026-11-12 |
| GPT Terra | gpt-6.1-terra | 2026-10-26 |

## Ruteo de Claude por tipo de tarea

Punto de partida de nivel y esfuerzo de Claude por tipo de tarea. Cada fila cita la evidencia INDEPENDIENTE de este mismo radar que la respalda (spec §7). Donde no hay medición, la fila queda verificado: false y vale el valor por defecto de la política de modelos tal cual (0 «sí» a ¿hay que juzgar o decidir?, ¿equivocarse sale caro?, ¿hay mucho contexto? = haiku/low · 1 = sonnet/medium · 2 = opus/high · 3 = fable/xhigh): se baja un escalón solo cuando hay duda entre dos, no por falta de datos. Si la tarea tiene más «sí» de los que supone la fila, se sube un escalón por cada uno. Fable solo a pedido, max solo a pedido. Lo escribe una persona a mano: el robot no lo toca.

| Tarea | Nivel | Esfuerzo | ¿Otra IA? |
|---|---|---|---|
| Buscar, contar, listar, mover, renombrar o resumir algo ya decidido | haiku | low | tareas_baratas |
| Implementar algo acotado: un arreglo claro, un script, una función, tests | sonnet | low | desarrollo |
| Revisar un cambio o dar una segunda opinión | sonnet | medium | revision |
| Planillas, conciliaciones y análisis de datos | sonnet | low | datos_planillas |
| Investigar en la web y juntar fuentes | sonnet | low | investigacion_web |
| Arquitectura, seguridad, dinero o algo irreversible (planear en Claude; la revisión puede ir a otra IA) | opus | high | revision |

## Ruteo por etapa del desarrollo

Ruteo por ETAPA del desarrollo (2026-11-01): cada etapa arranca con su IA, modelo y esfuerzo por defecto; `radar.py ruteo <etapa>` lo resuelve con el cupo de hoy y devuelve la línea «Ruteo: …» para el pedido. `fila` = nivel y esfuerzo de Claude (sale de las tareas de arriba); `categoria` = qué IA conviene según el ranking. `delegable: true` = si otra IA tiene cupo y lo hace igual de bien, va ahí primero; con datos privados, de clientes o de la configuración propia (--sensible) se queda en Claude. Subir o bajar un escalón: las 3 preguntas de la nota de arriba. `chico` = el escalón de un pedido chico, simple y que se entiende solo (`--chico`); no vale con algún «sí», con datos de personas en el pedido ni con algo delicado (claves, un texto para otra persona). Lo escribe una persona a mano.

| Etapa | Claude por defecto | ¿Otra IA primero? | Por qué |
|---|---|---|---|
| Explorar o buscar (código, archivos, inventario) | haiku/low | no | solo lee y cuenta; Haiku tiene las herramientas a mano y es el más barato |
| Investigar en la web | sonnet/low | sí, si tiene cupo (investigacion_web) | juntar y contrastar fuentes; una búsqueda con citas sale más barata afuera |
| Planear o diseñar (arquitectura, alcance, qué NO se hace) | opus/high | no | hay que juzgar y el error sale caro; un plan chico de 1-2 archivos baja a sonnet/medium |
| Implementar (código acotado, arreglos, scripts) | sonnet/low | sí, si tiene cupo (desarrollo) | tarea acotada con criterio claro; Codex o Gemini con cupo primero, Claude si toca datos o configuración propia |
| Probar (correr pruebas y leer el resultado) | haiku/low | no | correr y leer es mecánico; ESCRIBIR pruebas nuevas es la etapa implementar |
| Leer o revisar documentos | sonnet/medium | no | leer y resumir documentos largos |
| Calcular o armar planillas | sonnet/low | no | cuentas y planillas; plata y producción suman control, no modelo |
| Revisar (segunda opinión de un cambio) | sonnet/medium | sí, si tiene cupo (revision) | la revisión la hace alguien distinto del autor; otra IA con cupo, solo lectura |
| Seguridad, plata o algo irreversible | opus/high | no | toca claves, configuración o plata: se queda en Claude con el nivel más alto que no sea a pedido |
| Documentar (guías, fichas, avisos, changelog) | sonnet/low | no | escribir en castellano sobre lo ya decidido; si es texto para un tercero, después pasa por humanizalo |
| Cierre (controles, conteos, traspaso) | haiku/low | no | los controles y conteos son mecánicos; el texto del traspaso lo escribe la sesión que trabajó, sin abrir otra |

## Desarrollo (programar)

Orden respaldado por 3 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | 1.º en el índice de agentes de programación de Artificial Analysis (Claude Code con Opus 5.6: 60; Sonnet 5.6, 57: para lo rutinario). A VERIFICAR: Terminal-Bench y Arena WebDev todavía no miden Opus 5.6, y en las dos GPT-6.3 Astra (plan B) supera a Opus 5.5 (68,2% contra 65,8% y 1939 contra 1820). Las fuentes no coinciden: no se cambia el orden. | sí |  |
| B | Codex (OpenAI, GPT-6.3 Astra) | El modelo de Codex mejor medido: 1.º en Terminal-Bench 4.1 (68,2%) y en Arena WebDev (1939), 55 en el índice de Artificial Analysis. Si el cupo aprieta, GPT-6.2 Sol: 61,5% por menos de una quinta parte del costo en esa tabla, pero 50 en el índice. En ChatGPT Plus, Astra solo trae esfuerzo Light y Medium, menor que el de las mediciones. Otro modelo encuentra otros errores. | sí | Con cuenta gratis, revisá la privacidad de la cuenta antes de mandar código privado. |
| C | Antigravity (Google, Gemini 4 Neon) | 2.º en el índice de Artificial Analysis (59, sobre Codex), 61,2% en Terminal-Bench 4.1 y 1761 en Arena WebDev, detrás de GPT-6.3 Astra en esas dos. Gemini 4 Carbon (55, 64,5% y 1759) es la alternativa y cuesta más. Reemplaza a Gemini 4 Argon, que Google dio de baja el 2026-12-15. | no | Gemini 4 Neon en Antigravity pide Google AI Pro pago o Ultra. Con otra cuenta, Antigravity usa el mejor Gemini que tenga (delegar.py lo resuelve solo). En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Arena (dataset en Hugging Face), 2026-12-21): 1. GPT-6.3 Astra (Max); 2. Claude Opus 5.5 (Max); 3. Claude Fable 5.2 (xHigh); 4. GPT-6.2 Astra (Max); 5. Claude Sonnet 5.5 (xHigh)

## Revisión de código y seguridad

Orden respaldado por 3 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | Sucesor vigente de Opus 5.5, mismo precio; todavía sin medición de terceros en revisión. Las cifras son de Opus 5.5: mejor revisor en Qodo (F1 56,8%), en el grupo de arriba en ironbee (55,1) y, en cross-review, la mitad de falsas alarmas que Codex y la corrida más rápida. `/code-review` y `/security-review`. | sí |  |
| B | Codex (OpenAI, GPT-6.2 Sol) [a verificar] | Sucesor vigente de GPT-6.1 Sol, mismo precio; todavía sin medición de terceros en revisión. Lo medido de Codex: con GPT-6 Astra encuentra casi todo (92% en cross-review) pero marca de más (48% de falsas alarmas), y GPT-6.1 Sol queda en el grupo 4 de ironbee (F1 43,7). Usalo cuando importa no dejar pasar nada, siempre por `delegar.py revision <repo> <pedido> --revisar` (respeta tu aceptación y tus carpetas sensibles). | sí |  |
| C | Antigravity (Google, Gemini 4 Neon) [a verificar] | Sucesor de Gemini 4 Argon, que Google dio de baja el 2026-12-15; todavía sin medición de terceros en revisión. Argon era el más preciso en cross-review (87% de aciertos, 5% de falsas alarmas): ese puntaje no se le hereda. Como segunda opinión, sin ejecutar nada: `delegar.py revision <repo> <pedido> --revisar`. | no | Gemini 4 Neon en Antigravity pide Google AI Pro pago o Ultra. Con otra cuenta, Antigravity usa el mejor Gemini que tenga (delegar.py lo resuelve solo). En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (ironbee, F1 revisando 50 pull requests (mejor esfuerzo de cada modelo), 2026-10-20): 1. Claude Sonnet 5.5 (low); 2. Grok 4.7 (low); 3. Claude Opus 5.5 (low); 4. Gemini 4 Argon (high); 5. Muse Spark 1.3

## Diseño (UI web, presentaciones)

Orden respaldado por 2 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Codex (OpenAI, GPT-6.3 Astra) | 1.º en las dos fuentes: Arena WebDev (1939 contra 1820 de Claude Opus 5.5) y sitios web de Design Arena (1373 contra 1345 de Claude Fable 5.2). En ChatGPT Plus solo trae esfuerzo Light y Medium, menor que el medido. | sí |  |
| B | Claude Code (Anthropic, Opus 5.6) [a verificar] | Todavía sin medición de terceros; su antecesor Opus 5.5 es 2.º en Arena WebDev (1820). Con la skill de diseño del plugin que corresponda, dentro de Claude Code. | sí |  |
| C | Antigravity (Google, Gemini 4 Neon) | Arena WebDev 8.º (1761) y Design Arena 9.º (1329). Reemplaza a Gemini 4 Argon, dado de baja. Para bocetos; no para material de clientes. | no | Gemini 4 Neon en Antigravity pide Google AI Pro pago o Ultra. En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Arena (dataset en Hugging Face), 2026-12-21): 1. GPT-6.3 Astra (Max); 2. Claude Opus 5.5 (Max); 3. Claude Fable 5.2 (xHigh); 4. GPT-6.2 Astra (Max); 5. Claude Sonnet 5.5 (xHigh)

## Escritura en castellano

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | Sucesor vigente de Opus 5.5, mismo precio; todavía sin medición de terceros en escritura. Claude sigue arriba en las dos fuentes (Opus 5.5: 6.º en español de Arena y 9.º en EQ-Bench; Fable 5.1 y Opus 5, del 2.º al 4.º). Sonnet 5.5 queda bastante abajo en español (34.º): para castellano usá Opus. | sí |  |
| B | Codex (OpenAI, GPT-6.3 Astra) [a verificar] | A VERIFICAR. 1.º en Arena texto general (1547) y 2.º en creativa (1544), pero no figura en español y EQ-Bench todavía no lo mide (mide GPT-6 Astra, 1.º, en inglés). | sí |  |
| C | app web de Gemini (Google, Gemini 4 Carbon) [a verificar] | A VERIFICAR: las fuentes se contradicen. Arena (voto humano) lo pone 1.º en español (1556) y en escritura creativa (1561); EQ-Bench, en inglés y con un juez de Claude, fuera de los 30 primeros (1799). Según tu plan de Google AI puede no aparecer en la app. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Arena (dataset en Hugging Face), 2026-12-21): 1. GPT-6.3 Astra (Max); 2. Gemini 4 Carbon (High); 3. Gemini 4 Argon (High); 4. Gemini 4 Neon (xHigh); 5. Claude Opus 5.5 (High)

## Investigación web

Orden PROVISORIO: hay 3 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | app web (ChatGPT deep research) (OpenAI, GPT-6.3 Astra) [a verificar] | Modelo tope vigente de OpenAI; todavía sin medición de búsqueda, y no está confirmado qué modelo usa hoy el deep research de ChatGPT. Lo medido: GPT-5.6 Sol 3.º y GPT-6 Astra 8.º en Arena búsqueda. En BrowseComp, GPT-5.6 Sol con 4 agentes 92,2% (cifra de OpenAI), Gemini 3.1 Pro 85,9% (cifra de Google) y Perplexity (alto) 86% en la prueba de Parallel: elegir por el cupo que quede. | sí |  |
| B | Codex (OpenAI, GPT-6.2 Sol) [a verificar] | Por consola: `codex --search exec --sandbox read-only`. Es lo que se puede automatizar desde una sesión. Sucesor vigente de GPT-6.1 Sol (10.º en Arena búsqueda); GPT-6.2 Sol mide menos por ahora (28.º, con pocos votos). | sí |  |
| C | app web (Gemini Deep Research) (Google, Deep Research) [a verificar] | A VERIFICAR. Es el peor ubicado de los medidos: en la prueba de Parallel, Gemini 3.1 Pro saca 72% en BrowseComp (contra 85-86% de GPT y Perplexity), aunque en DeepSearchQA le gana a Perplexity (77 contra 68%). Nadie midió el Deep Research de Google en BrowseComp. Gratis en la app con los planes de Google AI. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |
| D | Perplexity (MCP oficial, desde una sesión de Claude) (Perplexity, Agent API) [a verificar] | A VERIFICAR el lugar. Su buscador es el mejor medido por Artificial Analysis (BrowseComp 87 contra 74 del de OpenAI, mismo modelo; índice 80, empatado 1.º con Exa) y su Agent API saca 86% en BrowseComp en la prueba de Parallel (GPT-5.6 Sol: 85%); pero en DeepSearchQA queda en 68% (Gemini 77, GPT 85) y no figura en Arena búsqueda. Tiene un nivel por tamaño de pregunta (ver «niveles»): para un dato, `perplexity_ask`; para leer muchas páginas públicas, `perplexity_context`; para investigar con fuentes, `perplexity_research`. El conector oficial 1.5.0 corre sobre la Agent API. | sí | La API no entrena con lo que mandás por defecto; sin retención cero salvo acuerdo escrito. Claves y secretos nunca en la consulta. |

Ranking (Arena (dataset en Hugging Face), 2026-12-21): 1. Amazon-Web-Search-Agent; 2. Qwen3.8-Max; 3. GPT-5.6 Sol (xHigh); 4. Claude Opus 4.6 (Search); 5. GPT-5.5 (Search)

## Documentos largos

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | Opus 5.6 es el sucesor vigente de Opus 5.5 (mismo precio), todavía sin medición de terceros acá; las cifras son de Opus 5.5. 85% en AA-LCR (el más alto de nuestros planes) y Claude llena el top de Arena documentos; Opus 5.5 lee hasta 1M de tokens. | sí |  |
| B | API / app web de Gemini (Google, Gemini 3.8 Flash) [a verificar] | A VERIFICAR. 1M de contexto y barato (US$0,75/3,75 por millón; precio de lanzamiento hasta el 31/12/2026, después se duplica, según reseñas): sirve para cargar el material. En AA-LCR saca 81% (Gemini 4 Argon, 80%: empate técnico) y GPT-6.1 Sol 83%: B por precio. Google mide a Argon mucho mejor en su propia prueba, que no cuenta para el orden. | no | Plan gratis: Google usa los datos. Con la API paga, mirá los términos (a verificar). |
| C | Codex (OpenAI, GPT-6.1 Sol) [a verificar] | 1M de contexto. 83% en AA-LCR, dos puntos sobre Gemini 3.8 Flash, pero a US$2/10 por millón. | sí |  |

Ranking (MRCR v2 a 1M (llm-stats), 2026-09-30): 1. Gemini 3.7 Flash

## Imágenes (generar y editar)

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | app web (ChatGPT Images) (OpenAI, gpt-image-2.5) | Primero en Arena (texto a imagen 1427, edición 1517) y en Artificial Analysis, en las dos tablas. Claude no genera imágenes. | sí | No subas fotos de personas ni de clientes sin permiso. |
| B | app web de Gemini (Google, Nano Banana 2.1) [a verificar] | El mejor modelo de imágenes de Google: 5.º en Arena texto a imagen (1325) y 7.º en edición; cuesta una sexta parte por imagen que GPT Image 2.5 (Artificial Analysis). Nano Banana 2, el que figuraba acá, es 11.º (1257). Falta confirmar que la app de Gemini ya use el 2.1. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |
| C | Adobe Firefly / Express (conector) (Adobe) [a verificar] | No figura en Arena ni en Artificial Analysis: sin medición independiente. Su ventaja es la licencia comercial clara. MAI-Image-2.6 y 2.7 de Microsoft rinden más que Nano Banana 2.1 en Arena (4.º en texto a imagen, 3.º en edición), pero no están integrados. | sí | Sin medición independiente: se usa por la licencia comercial, no por calidad. |

Ranking (Arena (dataset en Hugging Face), 2026-10-26): 1. GPT-Image-2.5 Sunburst; 2. GPT-Image-2.5 Flare; 3. GPT-Image-2 (Medium); 4. MAI-Image-2.6; 5. Gemini Nano Banana 2.1

## Imágenes (entender)

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | Opus 5.6 es el sucesor vigente de Opus 5.5 (mismo precio), todavía sin medición de terceros acá; las cifras son de Opus 5.5. Primero en MMMU-Pro (87,7%) y 2.º en Arena visión (1321; el 1.º es Fable 5 con 1325, de pago aparte): entiende imágenes dentro de Claude Code. | sí |  |
| B | Codex (OpenAI, GPT-6.1 Sol) [a verificar] | A VERIFICAR. GPT-6.1 Sol saca 86,0% en MMMU-Pro, casi igual que Gemini 3.8 Flash (85,6%), pero es 29.º en Arena visión (1288). | sí |  |
| C | Antigravity (Google, Gemini 3.8 Flash) [a verificar] | A VERIFICAR. Arena visión lo pone 7.º (1315), 22 puestos sobre Codex, mientras MMMU-Pro los muestra empatados. Si una segunda fuente lo confirma, pasa a plan B. Gratis, como alternativa. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Arena (dataset en Hugging Face), 2026-12-24): 1. GPT-6.3 Astra (Max); 2. Claude Fable 5 (High); 3. Claude Fable 5.1 (Max); 4. Claude Opus 5.5 (High); 5. Muse Wonder (Max)

## Video

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | app web de Gemini (Google, Gemini Omni 1.2 Flash) [a verificar] | A VERIFICAR el lugar. 2.º en Arena texto a video (1539) e imagen a video (1511), detrás de Muse Video 2 (Meta); Artificial Analysis todavía no lo mide (la 1.1 quedaba entre las diez primeras). Confirmar en la app que tu plan ofrece la 1.2. | no | Necesita un plan de Google AI para generar video en la app de Gemini. |
| B | API de Wan 3.0 (Alibaba) (Alibaba, Wan 3.0) [a verificar] | 1.º en texto a video de Artificial Analysis (1174, lectura del 2026-10-29) y 9.º en Arena (1476). Reemplaza a Sora, que OpenAI discontinuó (API el 2026-09-24). Para imagen a video, MiniMax H3 es 3.º en Arena y 1.º en Artificial Analysis. | no | Sin cuenta propia todavía: hay que contratarla. Proveedor chino: sin material de clientes. |
| C | Adobe Express (conector) (Adobe) [a verificar] | Cortes rápidos y redimensionado con el conector de Adobe (sin medición independiente). | sí | Sin medición independiente. |

Ranking (Arena (dataset en Hugging Face), 2026-12-21): 1. Muse Video 2; 2. Gemini Omni 1.2 Flash; 3. Gemini Omni 1.1 Flash; 4. Gemini Omni Flash; 5. kling-4.0-20261103

## Transcripción de audio

Orden respaldado por 2 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | API de ElevenLabs (ElevenLabs, Scribe v2) | 2,2% de error en Artificial Analysis (4.º entre todos) y 6.º en Open ASR; el mejor de nuestros tres. Ya no es el mejor del mercado: Fun-ASR de Alibaba (1,7%), MAI-Transcribe-2 de Microsoft (2,0%, en preview) y Voxtral Small de Mistral (2,1%) lo superan, pero ninguno está integrado. | sí |  |
| B | API de Gemini (Google, Gemini 3.5 Transcribe) [a verificar] | Segundo de nuestros tres (2,6% de error en Artificial Analysis), cerca de Scribe, pero cuesta más: US$5,00 por 1000 minutos contra US$3,67. | no | Plan gratis: Google usa los datos; con audios de clientes usá la API paga. |
| C | API de OpenAI (OpenAI, GPT Transcribe) [a verificar] | 3,3% de error y US$4,50 por 1000 minutos en Artificial Analysis. Ojo: los gpt-4o-*transcribe se apagan el 2027-02-26. | sí |  |
| D | API de Mistral (Mistral, Voxtral Small Transcribe 3) [a verificar] | 2,1% de error en Artificial Analysis (3.º entre todos); Voxtral Mini Transcribe 3 saca 2,2% a unos US$3,5 por 1000 minutos. Sin integración todavía y sin dato propio para castellano. | no | Sin revisar privacidad ni cuenta: hay que contratarla antes de usarlo. |

Ranking (Artificial Analysis, speech to text (a verificar), 2026-09-30): 1. ElevenLabs Scribe v2; 2. Gemini 3.5 Transcribe; 3. GPT Transcribe

## Voz (texto a voz)

Orden PROVISORIO: 1 de 2 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | API de ElevenLabs (ElevenLabs, Eleven v4 / v4 Turbo) [a verificar] | 1.º y 2.º en la arena de voces de Artificial Analysis (Turbo 1334, v4 1321-1332); Gemini 3.8 Flash TTS queda unos 50 puntos abajo. Cuesta US$80 por millón de caracteres (Turbo, US$40). | sí | Orden a verificar: la tabla de Artificial Analysis no se pudo abrir directamente. |
| B | API de OpenAI (OpenAI, gpt-realtime-2.1-mini) [a verificar] | A VERIFICAR el lugar. Los modelos de voz de OpenAI (tts-1, tts-1-hd, gpt-4o-mini-tts) se apagan el 2027-01-06 y su reemplazo todavía no aparece medido en la arena. El mejor OpenAI que mide Artificial Analysis (TTS-1 HD, 1105) queda 170 puntos debajo de Gemini 3.8 Flash TTS. Si el reemplazo no mide mejor, Gemini pasa a plan B. | sí |  |
| C | API de Gemini (Google, Gemini 3.8 Flash TTS) [a verificar] | 4.º-5.º en la arena de Artificial Analysis (1275-1280) a US$16,50 por millón de caracteres, cinco veces menos que Eleven v4. Ojo: con las mismas voces para todos cae al 13.º; parte del puntaje son las voces que trae. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Artificial Analysis, arena de voces (Elo; leído en una reseña que cita la tabla), 2026-10-07): 1. Eleven v4 Turbo; 2. Eleven v4; 3. Qwen-Audio-3.1-TTS-Plus; 4. Cartesia Sonic 3.6; 5. Gemini 3.8 Flash TTS

## Datos y planillas

Orden PROVISORIO: hay 2 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Sonnet 5.6) [a verificar] | Sonnet 5.6 es el sucesor vigente de Sonnet 5.5 (mismo precio), todavía sin medición de terceros acá; las cifras son de Sonnet 5.5. Lidera el Vals Index v2.2 (70,85%) y es 3.º en modelado de Excel (75,9%, a 0,8 del 1.º); 2.º en AnalystAgent de Artificial Analysis. Opus 5.5 si el cálculo es del negocio. | sí |  |
| B | Codex (OpenAI, GPT-6.1 Sol) [a verificar] | A VERIFICAR. Lee mejor documentos con números (GDP.pdf 31% contra 26% de Claude), pero en Vals queda 22.º en finanzas (55,8%), debajo de Gemini 3.8 Flash (60,5%); AutomationBench lo pone en 65%, sobre Flash (60%). GPT-6.1 Terra, de la misma familia, saca 73,3% en Excel a US$0,56 por prueba. | sí |  |
| C | API / app web de Gemini (Google, Gemini 3.8 Flash) [a verificar] | A VERIFICAR. 72,9% en modelado de Excel (8.º) y 60,5% en el índice de finanzas de Vals. Barato para volumen; Gemini 4 Argon rendía más (74,8% en Excel), pero Google lo dio de baja el 2026-12-15. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |

Ranking (Vals AI, Excel Modeling Benchmark v1.1 (% de aciertos), 2026-10-27): 1. Claude Fable 5.1; 2. Gemini 4 Carbon; 3. Claude Sonnet 5.5; 4. Claude Opus 5.5; 5. Wonder Full

## Tareas mecánicas baratas

Orden PROVISORIO: hay 3 fuentes independientes, pero no todos los planes se apoyan en ellas.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | API de OpenAI (OpenAI, GPT-6 Luna) | US$0,10/0,50 por millón y lo más barato por tarea (US$0,07 en Artificial Analysis, tres veces menos que Haiku 5.5); rinde igual o mejor en Excel (70,0% contra 65,5%) y en revisión de código (43,7 contra 38,8). Haiku saca más en el índice (43 contra 38) y en terminal. | sí |  |
| B | API de Gemini (Google, Gemini Flash-Lite) [a verificar] | Con plan gratis (pero ver la condición). No figura en las fuentes consultadas hoy: a verificar contra Luna y Haiku. | no | En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |
| C | Claude Code (Anthropic, Haiku 5.5) [a verificar] | Si tiene que quedar dentro de Claude Code: Haiku 5.5 (US$0,10/0,50 por millón hasta 100.000 tokens de prompt; después cuesta cinco veces más). El de mejor nota entre los baratos (43 en el índice), pero escribe unas tres veces más y cuesta US$0,21 por tarea. | sí |  |

Ranking (Artificial Analysis, índice v4.3.2 de los modelos baratos (esfuerzo máximo; entre paréntesis el costo por tarea), 2026-10-29): 1. Claude Haiku 5.5; 2. GLM 5.3 Flash; 3. Gemini 3.8 Flash; 4. GPT-6 Luna

## Agentes de tarea larga

Orden respaldado por 2 fuentes independientes.

| Plan | Herramienta | Por qué | Datos privados | Condiciones |
|---|---|---|---|---|
| A | Claude Code (Anthropic, Opus 5.6) [a verificar] | Opus 5.6 es el sucesor vigente de Opus 5.5 (mismo precio), todavía sin medición de terceros acá; las cifras son de Opus 5.5. Opus 5.5 era 1.º en Arena Agent (20,9, lectura del 2026-10-29) y en Terminal-Bench 4.1 marca 65,8%, detrás de GPT-6.3 Astra (68,2%). | sí |  |
| B | Antigravity (Google, Gemini 4 Carbon) | 2.º en Arena Agent (16,0, lectura del 2026-10-29) y 64,5% en Terminal-Bench 4.1, sobre GPT-6.1 Sol en las dos. Ya se puede usar. Reemplaza a Gemini 4 Argon, dado de baja. | no | Gemini 4 Carbon en Antigravity pide Google AI Pro pago o Ultra. En el plan gratis Google usa lo que mandás para mejorar sus productos: sin código privado ni datos de clientes. |
| C | Codex (OpenAI, GPT-6.1 Sol) | 6.º en Arena Agent (12,5; GPT-6 Astra, 5.º con 13,0) y 60,9% en Terminal-Bench 4.1 (GPT-6 Astra, 60,3%) a una fracción del costo en esa tabla. | sí |  |

Ranking (Arena Agent (dataset en Hugging Face; puntaje ×100), 2026-10-28): 1. Claude Opus 5.5 (Max); 2. Gemini 4 Carbon (High); 3. Claude Sonnet 5.5 (Max); 4. Claude Fable 5.1 (Max); 5. GPT-6 Astra (Max)

## Retiros

| Modelo | Proveedor | Fecha | Tipo | Nota |
|---|---|---|---|---|
| gemini-4-argon | Google | 2026-12-15 | apagado | Los pedidos de proyectos existentes van solos a gemini-4-carbon; los proyectos nuevos no lo pueden llamar. Reemplazo: Gemini 4 Carbon o Neon. |
| claude-sonnet-4-5-20250929 | Anthropic | 2026-11-30 | apagado | Reemplazo: Sonnet 5.5. |
| claude-opus-4-5-20251101 | Anthropic | 2026-11-24 | no_antes | No se retira antes de esta fecha. |
| claude-haiku-4-5-20251001 | Anthropic | 2026-10-15 | no_antes | No se retira antes de esta fecha; no figura como deprecado. |
| gpt-5-2025-08-07 | OpenAI | 2026-12-11 | apagado | También gpt-5-mini, gpt-5-nano, gpt-5-pro, o3 y o3-pro. El reemplazo figura distinto según la fuente. |
| gpt-4o-transcribe | OpenAI | 2027-02-26 | apagado | También whisper-1 y los demás gpt-4o-*transcribe. |
| gemini-2.5-pro | Google | 2026-10-20 | restringido | Vertex: se apaga el 2026-10-20. En la Developer API ya no está disponible para cuentas nuevas (error 404) sin estar deprecado: solo lo detecta `radar.py probar`. |
| gemini-3.5-flash-lite | Google | 2027-07-21 | apagado | Detectado por litellm. |
