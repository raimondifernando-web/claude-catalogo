# Changelog — perplexity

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
