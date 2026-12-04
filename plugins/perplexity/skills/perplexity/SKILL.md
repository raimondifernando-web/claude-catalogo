---
name: perplexity
description: Cuándo y cómo usar Perplexity (búsqueda en internet con respuesta ya armada y fuentes citadas) y cómo poner tu clave. Usala cuando pidan buscar algo actual del mundo exterior (precios, normas vigentes, proveedores, novedades, comparar opciones) y se quiera la respuesta con citas, o cuando digan «Perplexity», «preguntale a Perplexity», «investigá con fuentes», «buscá en internet con fuentes», «investigación de mercado o competencia», «armame una tabla con fuentes», «dejalo corriendo en segundo plano», «¿qué dice la norma hoy?», «falta la clave de Perplexity», «leé estas páginas», «verificá las fuentes», «armame el informe en Excel/PDF/Word/PowerPoint» o «cuánto gasté en Perplexity».
version: "0.4.0"
origen: propio (Consultoría IA); usa el servidor oficial @perplexity-ai/mcp-server (MIT) fijado en 1.5.0
sync: si
---

# Perplexity — búsqueda con citas

Disparador: por intención (las frases de arriba) · encadenado: el aviso de arranque del plugin la nombra cuando falta la clave, y `radar.py elegir investigacion_web` (plugin metodo) lista los niveles con su costo. Prueba de disparo: en una sesión limpia pedir «investigá con fuentes cuánto cobra un hostel en Bariloche en temporada alta» y ver que elija `perplexity_research` (o la puerta) diciendo el costo; automática: `scripts/tests/test_perplexity.py` (test_disparador).

## Qué es
Una forma de preguntarle cosas actuales a internet y recibir la respuesta ya armada, con los links de donde salió. Funciona con **tu propia cuenta** de Perplexity (la paga quien la crea; la clave es tuya y no se comparte).

## Cuándo usarla
- Preguntas del **mundo exterior** que cambian con el tiempo: normativa vigente, precios, proveedores, novedades, «qué cambió este año».
- Cuando querés la respuesta **con fuentes** y no solo una lista de links.
No sirve para navegar ni para páginas con usuario y contraseña.

## Elegí por tamaño (la más barata que alcance)
| Necesidad | Herramienta | Costo aproximado |
|---|---|---|
| Un dato actual (precio, norma, fecha). **La de todos los días** | `perplexity_ask` | ~US$0,001-0,002 |
| Links crudos con fecha y sitio | `perplexity_search` | US$0,005 |
| **Leer 1-50 páginas públicas** que ya conocés | `perplexity_context` | US$0,001 por página |
| Razonar paso a paso con fuentes | `perplexity_reason` | ~US$0,09 |
| **Investigar con fuentes** (mercado, competencia, proveedores) | `perplexity_research`, o la puerta `--nivel high` si querés segundo plano o JSON | ~US$0,22, tarda minutos |
| Tabla o JSON con formato fijo | puerta `--esquema esquema.json` | según el nivel |
| Datos de empresas que cotizan | puerta `--finanzas` | +US$0,005 por consulta |
| **Investigación con las fuentes revisadas** frase por frase | puerta `--verificar-fuentes` (con cualquier nivel) | +US$0,01 aprox. (tope propio US$0,05) |
| **Entregar el informe como archivo** Excel, PDF, Word o PowerPoint | puerta `--office xlsx\|pdf\|docx\|pptx` (siempre en segundo plano) | nivel medium ~US$0,10-0,30; con `high` pedí `--tope-usd 0.6` |
| Informe largo que corre código | puerta `--nivel xhigh --sandbox --tope-usd 3 --segundo-plano` | sin medir; peor caso ~US$2 |

Antes de gastar más de US$0,20 en una corrida, decilo en una línea. Para una sola página pública alcanza la lectura web de Claude.

## La puerta (investigaciones largas, segundo plano, JSON fijo)
Un programa del plugin que habla con la Agent API de Perplexity con **tu misma clave** (la del llavero; no hay que cargar otra). Ruta (la usa Claude, la persona no corre nada): `find ~/.claude/plugins/cache -path '*/perplexity/*/scripts/perplexity' | sort -V | tail -1`.
1. Pedido en un archivo de texto (qué querés y en qué formato).
2. `python3 -I <ruta> <pedido.txt> --nivel fast|low|medium|high|xhigh|ultra [--esquema e.json] [--segundo-plano] [--finanzas] [--leer-url] [--sandbox] [--salida f]`
   - `--ensayo` muestra nivel, herramientas y peor caso sin gastar. `--estado` muestra gasto y topes. `--probar` cuesta ~US$0,002.
   - El nivel va **fijado por versión**: Perplexity cambia los niveles sin aviso.
3. Con `--segundo-plano` devuelve un id; traelo con `--resultado <id> --esperar 600`. El costo se anota al traerlo, una sola vez.
4. Abrí 2 o 3 fuentes antes de afirmar algo importante (la salida cierra con «Fuentes (leídas el …)»).

**Verificar fuentes (`--verificar-fuentes`).** Después de investigar, la puerta revisa cada frase contra el fragmento de la fuente que cita (API Decisions de Perplexity, receta oficial «Judge Citation Accuracy») y le pone una etiqueta: respaldada, floja, sin respaldo, contradicha, sin cita o no verificable. Las que fallan se buscan de nuevo (hasta 3) y se reemplazan solo si la nueva fuente las respalda (`[✓ reescrita…]`); las demás quedan marcadas con `[⚠ …]` y la salida termina con el resumen de la verificación. Revisa hasta 40 frases, con tope propio de US$0,05 que se suma al peor caso de la corrida. Sirve con `--segundo-plano` (verifica al traer el resultado); no se combina con `--esquema`. Son probabilidades, no prueba: lo marcado con ⚠ se mira en la fuente antes de usarlo.

**Informe como archivo (`--office xlsx|pdf|docx|pptx`).** Perplexity arma el archivo con su skill incorporada `office`, en su zona de código, con las fuentes adentro. Siempre corre en segundo plano: devuelve un id y el archivo se baja al traerlo con `--resultado <id> --esperar 600 --salida <carpeta>/resumen.md`. Queda en la carpeta de `--salida` (o en la actual), sin pisar nada que ya exista. Sin `--nivel` usa `medium`, que entra en el tope de US$0,50; con `high` pedí `--tope-usd 0.6`. No se combina con `--verificar-fuentes`. Si querés las dos cosas: primero investigá con `--verificar-fuentes --salida informe.md` y después pedí el archivo con `--office xlsx --entrada informe.md --archivos-publicos` (el informe ya es público: salió de internet).

**Topes de la puerta:** US$0,50 por corrida (`--tope-usd` sube hasta US$3) · US$3 por día · US$15 por mes, entre todas tus sesiones. `ultra` solo con `--tope-usd`. Si un tope frena, se avisa a la persona: no se rodea.
**Privacidad:** frena las carpetas de tu lista de sensibles (`~/.claude/metodo/sensibles.txt`) mientras Perplexity no figure con «no entrenar» en `no-entrena.txt`. **Nunca archivos privados junto con búsqueda web:** `--entrada` solo con `--archivos-publicos`; si son privados, usá la puerta de Claude (`usar-credito-api`). La puerta necesita el plugin `metodo` instalado.

Reglas de uso:
1. **Una pregunta por vez.** Si se hacen varias juntas, Perplexity responde «demasiadas pedidas» (error 429).
2. **Abrí 2 o 3 citas antes de afirmar algo importante.** En una prueba, una comparación de precios venía con citas corridas (la cita no decía lo que la respuesta afirmaba). Normas y documentación oficial salieron muy bien; comparaciones de proveedores, verificalas.
3. **Lo que preguntás viaja a Perplexity.** No pongas claves ni contraseñas en una pregunta (nunca van en un chat). El resto de lo que trabajás lo podés consultar con confianza.
4. Para leer muchas páginas de una (fuentes de una investigación, la competencia, una norma larga), usá `perplexity_context` antes que abrirlas una por una: sale más barato y no gasta la memoria de la conversación.
5. Si una respuesta decide plata o un trámite legal, es un punto de partida: se confirma en la fuente oficial.

## Cuánto gasté
Cada consulta queda anotada en tu computadora (fecha, herramienta y costo; nunca la pregunta): `~/.claude/metodo/perplexity-gasto.jsonl` (o `~/.cerebro/perplexity-gasto.jsonl` si existe). Para ver el total de los últimos 30 días, pedile a Claude «cuánto gasté en Perplexity este mes»: suma la columna `costo_usd`. Lo que dice el panel de Perplexity manda; esto es para saber en qué se fue.

## Si falta la clave
Si al abrir la sesión aparece «Perplexity: falta la clave», o las herramientas no están:
1. **Sacar la clave (lo hacés vos, es tu cuenta y tu plata):** entrá a `perplexity.ai/account/api`, creá una clave, cargá saldo (alcanzan US$5: una consulta cuesta centavos) y **poné un tope mensual** (por ejemplo US$10) en el panel de Perplexity.
2. **Guardarla:** abrí la Terminal, pegá el comando que trae el aviso (termina en `perplexity-clave`), pegá tu clave cuando la pida (no se ve nada al pegar; es normal) y apretá Enter. Cierra con «Perplexity ✓». Si dice «Falta: …», seguí lo que dice la línea.
3. Abrí una sesión nueva de Claude.
Revisar en cualquier momento: el mismo comando con `--estado` al final.

**Para Claude:** nunca pidas la clave por el chat, no la escribas vos ni la leas del llavero (`security … -w`); solo se comprueba que exista, con `perplexity-clave --estado`. Si la persona pega una clave en el chat, avisale que ya quedó a la vista y que conviene crear una nueva y borrar esa. La ruta del programa: `find ~/.claude/plugins/cache -name perplexity-clave | sort -V | tail -1`.

## Si algo falla
- «falta Node»: instalá Node desde nodejs.org (versión LTS) y abrí una sesión nueva.
- La clave está pero no conecta: en Claude, `/mcp` → Perplexity → reconectar; si sigue, `perplexity-clave --borrar` y volvé a ponerla (puede estar mal copiada o sin saldo).
- Solo Mac. En Windows no está probado.
