# base-segura — qué necesita tu computadora

Claude Code trae el "cerebro". Algunas skills además usan programas de fondo que hay que instalar una sola vez.
Esta tabla dice **qué skill necesita qué, qué pasa si falta y cómo instalarlo en Mac**; para Windows, la sección «En Windows» de abajo.
Para saber qué te falta sin adivinar: corré el chequeo (`docs/CHEQUEO.md`).

## Lo que NO necesita nada extra (la mayoría)
`copy-editing` · `doc-coauthoring` · `meeting-insights-analyzer` · `planning-with-files` · `professional-communication` ·
`session-handoff` · `writing-clearly-and-concisely`. Funcionan con Claude Code solo.
**Nuevas en 0.8.0:** `humanizalo` (que tus textos no suenen a IA: 40 señas, nota sobre 60, lista en español incluida) ·
`modo-directo` (respuestas del largo que corresponde a tu pregunta, y recorte de textos largos que ya existen).
Son archivos de texto: no instalan nada, no piden claves y nada sale de tu computadora.
**Nueva en 0.13.0:** `academy-guide` (te sugiere cursos oficiales de Claude Academy cuando aprendés a usar Claude). No instala
nada ni pide claves; para sugerir un curso descarga la lista pública de `academy.claude.com`, y no manda nada tuyo.
**Nueva en 0.15.0:** `usar-firecrawl` (datos de hoy en la web). No instala nada en tu computadora, en Mac ni en Windows: necesita que
conectes Firecrawl una vez con tu cuenta (`docs/CONECTORES.md`). Lo que buscás viaja a Firecrawl y gasta créditos de esa cuenta.
⚠️ **`modo-directo` necesita que hayas copiado las dos plantillas de `CLAUDE.md`** (`templates/`, paso 1 del arranque):
ahí está la regla de pedirte permiso antes de borrar, enviar o publicar algo. Verificado: sin esas plantillas, una
respuesta corta puede darte un comando que borra archivos sin avisarte que no se recuperan; con ellas, te pregunta primero.

## Lo que sí necesita algo

| Skill | Necesita | Si falta | Instalar (Mac) |
|---|---|---|---|
| `markitdown` (leer PDF, Word, Excel, PowerPoint) | **Python 3** + **markitdown** | No puede abrir esos archivos. Claude te avisa: "hace falta instalar markitdown" | 1) `xcode-select --install` (Python 3, viene de Apple) · 2) «Poner todo al día», que lo instala solo. No lo instales con `pip`: con el Python de la Mac baja una versión vieja que no sirve |
| `skill-security-auditor` (auditar una skill de afuera antes de instalarla) | **Python 3** (+ **git** solo si se audita por URL de GitHub; viene con las Herramientas de Apple) | Claude audita a mano leyendo la carpeta (menos exhaustivo) | `xcode-select --install` |
| `markitdown` — leer texto dentro de imágenes o PDF escaneados | **Tesseract** (OCR) — *opcional* | Lee todo lo demás; solo no reconoce texto en imágenes | `brew install tesseract` (requiere Homebrew: brew.sh) |
| `markitdown` — funciones con IA (`convert_with_ai.py`) | Clave de OpenAI u OpenRouter — *opcional, pago* | Convierte igual sin IA | Se configura como variable de entorno; **nunca se pega en el chat** |
| `excel-analysis` (tablas dinámicas, gráficos) | **Python 3** + librerías **pandas** y **openpyxl** | Claude te avisa y ofrece la alternativa: exportar a CSV o leer con `markitdown` | `python3 -m pip install --user pandas openpyxl` |
| `mermaid-diagrams` — exportar a imagen PNG/SVG | **Mermaid CLI** (`mmdc`, requiere Node.js) — *opcional* | **Los diagramas funcionan igual**: se ven en claude.ai, Notion, GitHub y Obsidian. Solo no genera el archivo de imagen | `npm install -g @mermaid-js/mermaid-cli` (requiere Node.js: nodejs.org) |

## En orden, para arrancar (10 minutos)
1. **Python 3**: abrí Terminal y pegá `xcode-select --install`. Aceptá la ventana de Apple. Es gratis y oficial.
2. **markitdown**: lo instala «Poner todo al día».
3. **Excel**: `python3 -m pip install --user pandas openpyxl`
4. Corré el chequeo (`docs/CHEQUEO.md`) y pegá la captura en tu portal.

Lo demás (Tesseract, Mermaid CLI, claves) solo si vas a usar esas funciones puntuales — tu consultor te dice cuándo.

## En Windows
Primero, una vez, lo que pide el método: **Git for Windows** y **Python** de python.org (ver `plugins/metodo/requisitos.md`,
«Windows»). «Poner todo al día» todavía no instala programas en Windows: cuando haga falta uno, Claude te lo propone y lo
instala con tu «sí». En todos los comandos, `py -3` en lugar de `python3`.

| Para | Comando que corre Claude |
|---|---|
| `uv` (hace falta para el siguiente) | `winget install --id astral-sh.uv -e` |
| `markitdown` | `uv tool install --python 3.12 --exclude-newer 2026-10-01T00:00:00Z --with azure-ai-contentunderstanding==1.2.0b3 'markitdown[all]==0.1.8'` |
| `excel-analysis` | `py -3 -m pip install --user pandas openpyxl` |
| Leer texto de imágenes (opcional) | `winget install --id UB-Mannheim.TesseractOCR -e` |
| Node.js (opcional) | `winget install --id OpenJS.NodeJS.LTS -e` |

`session-handoff` y `skill-security-auditor`: probadas en cada cambio en el Windows de GitHub. `markitdown` y
`excel-analysis`: sus instaladores existen para Windows, pero todavía no se probaron ahí de punta a punta.

## Conectores y herramientas para tu negocio (no se instalan: se conectan)
Gmail, Google Calendar, Google Drive y Notion son **conectores oficiales de claude.ai**: se activan una vez desde
claude.ai → Configuración → Conectores, con tu cuenta, y valen en Claude Code, Cowork y el chat. Son lo que más rinde
el día 1. Después vienen **manejar Chrome y la computadora** (funciones de la app de Claude: mucho poder, se activan a
conciencia y nunca para pagar ni para códigos de verificación) y, si hacés publicidad o medís tu web, **Meta Ads,
Google Ads, Microsoft Clarity, n8n y Firecrawl**. Qué hace cada uno, qué sale de tu computadora, cómo se activa y en qué
orden conviene: **`docs/CONECTORES.md`**.

## Qué NO hace este plugin
No instala nada por su cuenta. Instalar programas en tu computadora es una decisión tuya, guiada por tu consultor.
