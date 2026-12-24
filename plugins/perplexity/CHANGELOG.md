# Changelog — perplexity

## 0.4.1 (2026-12-23)
- Fuera de Mac, el aviso de que este paquete todavía no funciona ahí sale una sola vez, no en cada sesión.

## 0.4.0 (2026-12-04)
- **Verificar fuentes** (`--verificar-fuentes`): la puerta revisa cada frase de la investigación contra la fuente que cita, con la API Decisions de Perplexity (receta oficial «Judge Citation Accuracy»). Las frases flojas, sin cita o contradichas se buscan de nuevo y se reemplazan solo si la nueva fuente las respalda; lo que no se confirma queda marcado con ⚠ y al final hay un resumen. Cuesta centavos (tope propio US$0,05 por corrida, dentro de los topes de siempre). Probado en una consulta real: con la verificación incluida costó menos de 1 centavo de dólar.
- **Informe como archivo** (`--office xlsx|pdf|docx|pptx`): Perplexity arma el Excel, PDF, Word o PowerPoint con las fuentes adentro, en segundo plano. El archivo se baja a tu carpeta al traer el resultado, sin pisar nada. Mismos topes de gasto.
- **Arreglo:** lo que se mandaba en segundo plano no se podía traer después (Perplexity no guarda una respuesta pedida «sin guardar» y devolvía «no existe»). Ahora en segundo plano sí se guarda; lo demás sigue sin guardarse.
- Revisión de seguridad aplicada: si el tope del día no alcanza para verificar, la respuesta igual se entrega y su costo se anota; un error en la verificación nunca hace perder la respuesta ya pagada; solo se bajan archivos del tipo pedido y llegan con la marca de «bajado de internet» de la Mac; texto hostil muy largo no traba el programa.
- Pruebas: 46 (antes 33), con servidor falso para la verificación, la bajada de archivos y el segundo plano.

## 0.3.0 (2026-12-04)
- **Puerta a la Agent API** (`scripts/perplexity`): para investigaciones largas o en segundo plano, tablas o JSON con formato fijo, datos de empresas que cotizan y lectura de URLs puntuales. Usa **tu misma clave** del llavero: no hay que cargar nada nuevo. Niveles fijados por versión (Perplexity los cambia sin aviso).
- **Topes de gasto** de la puerta: US$0,50 por corrida (sube hasta US$3 a pedido), US$3 por día y US$15 por mes, entre todas tus sesiones. El nivel más caro (`ultra`) solo con tope explícito. Anota en el mismo registro que el contador del conector.
- **Privacidad:** frena tus carpetas sensibles mientras Perplexity no figure con «no entrenar» en tu lista, filtra claves en el pedido y nunca manda archivos privados junto con búsqueda web.
- La guía ahora dice qué herramienta usar según el tamaño del pedido y cuánto cuesta cada una.
- Necesita el plugin `metodo` (usa su núcleo de lectura y filtro de claves). Pruebas: 33 nuevas con servidor y llavero falsos (incluye los arreglos de la revisión de seguridad: la carpeta de configuración y la personal no se pueden mudar con una variable, lo que quedó en segundo plano sin traer cuenta igual, más pasos piden tope explícito y un error 502/503 no se reintenta), sumadas a los controles automáticos.

## 0.2.0 (2026-12-04)
- Servidor oficial `@perplexity-ai/mcp-server` **1.3.0 → 1.5.0** (2026-11-25), con sus 129 paquetes fijados por huella en `runtime/package-lock.json`. Mismas dependencias que 1.3.0; sin instaladores ni ejecución de comandos nuevos.
- Herramienta nueva **`perplexity_context`**: lee hasta 50 páginas públicas por pedido y devuelve el texto limpio (US$0,001 por página). La guía explica cuándo usarla.
- **Contador de gasto**: `scripts/perplexity-gasto-proxy.py`, un intermediario que escucha solo en tu computadora (127.0.0.1), reenvía todo a Perplexity sin cambiarlo y anota fecha, herramienta y costo de cada consulta (nunca la pregunta, la respuesta ni la clave; archivo 0600; el contador no recibe la clave en su entorno y su destino es fijo). Si no arranca, Perplexity anda igual, sin anotar. No se intenta con el `python3` de Apple sin herramientas de desarrollo (abriría una ventana de instalación).
- El contador reconoce los 6 niveles del agente (`effort` o `preset`, con o sin versión), `/v1/responses`, `/v1/context`, la búsqueda (estimada con la tarifa publicada si no trae costo) y los pedidos en segundo plano (anota una sola vez, cuando terminan).
- Pruebas: 44 (antes 41), incluidas 10 del contador contra un servidor falso, sin red ni clave real.

## 0.1.1 (2026-10-24)
- La guía de uso ya no te pide evitar nombres de clientes o montos en tus preguntas: solo claves y contraseñas (esas nunca van en un chat). Mismo criterio que usamos con otras IA de confianza.

## 0.1.0 (2026-10-24) — primera versión
- Plugin nuevo: registra el servidor MCP oficial `@perplexity-ai/mcp-server` **fijado en 1.3.0** con `.mcp.json`; sin `claude mcp add` a mano. El servidor y sus 129 paquetes se instalan UNA vez con `npm ci --ignore-scripts` desde `runtime/package-lock.json` (cada paquete con su huella `integrity`, registro oficial de npm, desde `/` para que ningún proyecto meta su `.npmrc`); después se lanza con `node`, sin `npx`.
- `scripts/perplexity-mcp`: lee la clave del llavero de macOS (servicio `local.perplexity`, cuenta `api`), nunca de un archivo; sin clave o sin Node avisa en castellano y sale (no falla mudo).
- `scripts/perplexity-clave`: un solo comando para poner la clave (la escribe la persona; entra por el llavero, no por la línea de comandos); `--estado` (una línea «Perplexity ✓» / «Falta: … ✗»), `--aviso`, `--borrar`.
- Hook `SessionStart`: avisa «Perplexity: falta la clave» (o falta Node) como mucho una vez por día; si está todo bien, silencio. Solo mira si la clave existe.
- Skill `/perplexity:perplexity`: cuándo y cómo usarla, cómo sacar y poner la clave.
- Cada cliente usa su propia cuenta y clave. Solo Mac; Windows no probado.
