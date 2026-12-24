# escala-diseno-video — qué necesita tu computadora

Recomendado junto con `base-segura` (ver `plugins/base-segura/requisitos.md`). Esta tabla cubre solo lo que agrega este
paquete. Para saber qué te falta: corré el chequeo (`docs/CHEQUEO.md`).

## Lo que NO necesita nada extra
`estilo-de-marca` · `video-content-strategist` · `components-build` · `ui-design-system` · `algorithmic-art` (arte generativo
en un HTML que abrís en el navegador). Funcionan con Claude Code solo.

## Viene con otro plugin
`frontend-ui-engineering` (interfaces accesibles y responsive) ya no está dentro de este paquete: llega con el plugin `agent-skills`, que este paquete declara como dependencia y se instala solo. Si lo ves como `agent-skills:frontend-ui-engineering`, es la misma skill, mantenida por su autor.

## Lo que sí necesita algo

| Skill | Necesita | Si falta | Instalar (Mac) |
|---|---|---|---|
| `huashu-design` (presentaciones, prototipos, animaciones) | **Node.js 18+** (20.9+ para las miniaturas de láminas). Para exportar a PDF, PPTX o video: sus librerías (`playwright`, `pptxgenjs`, `pdf-lib`, `sharp`) y **ffmpeg** | Arma el HTML igual y lo abrís en el navegador. Lo que no hace es exportar a PDF/PPTX/MP4 | Node.js lo instala «Poner todo al día» · ffmpeg con Homebrew (`brew install ffmpeg`, lo hacemos juntos) · las librerías (`npm ci`) y el Chromium de Playwright los instala y mantiene «Poner todo al día» |
| `huashu-design` — tablero con tus capturas de referencia | **Python 3.11+** y `pillow` 13 o más (los anteriores tienen una falla grave al abrir JPEG) | No arma el tablero; Claude mira las capturas de a una | `python3 -m pip install --user --upgrade pillow` |
| `huashu-design` — revisión de video con IA / voz en la nube | **Clave propia** de BytePlus ModelArk o Volcano (servicio pago) | No revisa en la nube. Queda la revisión por capturas, que corre en tu computadora | La clave la configurás vos como variable de entorno; **nunca se pega en el chat**. Sube el video o el texto a un tercero: no la uses con material confidencial |
| Set de HyperFrames (`hyperframes`, `-core`, `-animation`, `-creative`, `-keyframes`, `-audio`, `-cli`, `-registry`, `general-video`) | **Node.js 22+** y **ffmpeg** | No renderiza video | Node.js 22 LTS desde nodejs.org · `brew install ffmpeg`. **Apagar la telemetría:** agregá `HYPERFRAMES_NO_TELEMETRY=1` al bloque `env` de tu `~/.claude/settings.json` (tu consultor te guía). **No agregues `DO_NOT_TRACK=1`:** Claude Code también la lee y deja de funcionar Remote Control (ver y manejar tus sesiones desde el celular). Si ya la tenés, sacala. |
| `media-use` (voz, música y efectos para los videos) | Lo mismo que HyperFrames. Para voz de HeyGen: **cuenta y clave de HeyGen** (pago). Para música con IA local: Python 3 | Sin clave de HeyGen usa las opciones locales. Si falta un paquete de Python, lo avisa y no lo instala solo | La clave de HeyGen va en el archivo de entorno de la carpeta del proyecto, nunca en el chat |
| `slack-gif-creator` (GIFs animados) | **Python 3** + `pillow`, `imageio`, `imageio-ffmpeg`, `numpy` | No genera GIFs. Con Python anterior a 3.11 no hay `pillow` corregido: usalo solo con imágenes tuyas | `python3 -m pip install --user --upgrade pillow imageio imageio-ffmpeg numpy` |
| `canvas-design` (afiches y gráfica en PDF/PNG) | **Python 3** (trae sus propias fuentes) | Claude te lo avisa y propone un HTML en su lugar | Viene con la Mac; si no, desde python.org |
| `ui-ux-pro-max` (inteligencia de diseño de UI) | **Python 3** para su buscador de estilos y paletas | Usa las guías de texto, sin el buscador | Viene con la Mac |

## En orden, para arrancar
1. Node.js LTS (nodejs.org) y `brew install ffmpeg`.
2. Si vas a hacer video con HyperFrames: la variable que apaga la telemetría (`HYPERFRAMES_NO_TELEMETRY`) en `~/.claude/settings.json`.
3. Lo demás, cuando Claude lo pida la primera vez.

## En Windows
Primero Git for Windows y Python (ver `plugins/metodo/requisitos.md`, «Windows»). `py -3` en lugar de `python3`. Claude te
propone cada comando y lo corre con tu «sí»; «Poner todo al día» todavía no instala programas en Windows.

| Para | Comando que corre Claude |
|---|---|
| Node.js y ffmpeg | `winget install --id OpenJS.NodeJS.LTS -e` · `winget install --id Gyan.FFmpeg -e` |
| `huashu-design`: exportar a PDF, PPTX o video | en la carpeta de la skill, `npm ci` y después `npx playwright install chromium` |
| `slack-gif-creator` | `py -3 -m pip install --user --upgrade pillow imageio imageio-ffmpeg numpy` |

El apagado de la telemetría (`HYPERFRAMES_NO_TELEMETRY`) lo agrega solo el paquete `metodo`, una vez por día. En el Windows de
GitHub se prueba que la ruta de cada imagen se lea bien; la exportación completa (PDF, PPTX, video) y los GIF todavía no se
probaron en Windows.
