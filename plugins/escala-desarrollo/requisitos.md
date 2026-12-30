# escala-desarrollo — qué necesita tu computadora

| Skill o agente | Necesita | Si falta | En Mac | En Windows |
|---|---|---|---|---|
| `revision-seguridad` | **git** y **Python 3.9** o más nuevo | No puede buscar claves viejas en el historial | Vienen con las herramientas de Apple | Git for Windows y python.org (ver `plugins/metodo/requisitos.md`, «Windows») |
| `revision-seguridad`, librerías | **npm** si tu app usa Node; **pip-audit** si usa Python | Lo informa como escáner que no corrió | `python3 -m pip install --user pip-audit` | `py -3 -m pip install --user pip-audit` |
| `webapp-testing` | **Playwright** para Python y su navegador | No puede abrir tu app para probarla | `python3 -m pip install --user playwright` y `python3 -m playwright install chromium` | `py -3 -m pip install --user playwright` y `py -3 -m playwright install chromium` |
| `usar-openrouter` y `usar-scrapingdog` | **Mac**, Python 3.9 o más nuevo y tu propia llave del servicio (OpenRouter o Scrapingdog), guardada en el Llavero | Sin llave, lo dicen y muestran el comando para guardarla | La llave la guardás vos, una vez, en la Terminal | Todavía no funcionan (tampoco en Linux): avisan y no hacen nada |
| Los demás | Nada extra, o la cuenta del servicio que uses | — | — | — |

Claude te propone cada comando y lo corre con tu «sí». Ninguna clave va en el chat.

**Qué está probado en Windows** (en cada cambio, en el Windows de GitHub): que la búsqueda de claves lea nombres con acentos
y que el servidor de prueba se apague al terminar. Una prueba completa con navegador todavía no se hizo ahí.
Los ejemplos de `webapp-testing` guardan en `/tmp` o `/mnt/user-data`: son ejemplos del autor; Claude guarda en una carpeta tuya.
