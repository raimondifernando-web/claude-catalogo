# Requisitos — rubro-conocimiento

| Skill | Necesita | Sin eso |
|---|---|---|
| `obsidian-cli` | La app **Obsidian** instalada (1.12 o más nueva) con la CLI activada en Ajustes → General | No corre; usá `obsidian-markdown` y `obsidian-bases`, que trabajan sobre los archivos |
| `obsidian-markdown`, `obsidian-bases` | Una bóveda de Obsidian (carpeta con notas) | Funcionan sobre cualquier carpeta de `.md` |
| `json-canvas` | Nada (escribe archivos `.canvas`) | — |
| `defuddle` | **Node.js** y la herramienta `defuddle` (`npm install -g defuddle`) | Te avisa que falta y ofrece instalarla; no inventa el resultado |
| `knap` | **Node.js 20** o más nuevo y `knap` (`npm install -g knap` o `npx knap`) | Te avisa que falta y ofrece instalarla |
| `obsidian-headless` | **Node.js 22** o más nuevo, `obsidian-headless` (`npm install -g obsidian-headless`) y suscripción a Obsidian Sync o Publish | No corre; el inicio de sesión (`ob login`) lo hacés vos en tu terminal, nunca se pasa la contraseña por el chat |
| `notion-knowledge-capture`, `notion-meeting-intelligence`, `notion-research-documentation` | El **conector oficial de Notion** en claude.ai (Ajustes → Conectores) | Te arma el contenido en markdown para pegarlo a mano |

Ninguna pide claves en archivos ni en el chat.

**En Windows** nada de esto depende de la Mac: las notas son archivos y las herramientas corren con Node.js (`winget install --id OpenJS.NodeJS.LTS -e`). Sin probar todavía en una computadora con Windows.
