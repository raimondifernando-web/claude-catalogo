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

### Dejar la sincronización de Obsidian prendida en Windows
Solo si usás `obsidian-headless` **sin** la app de Obsidian: las dos sincronizando la misma bóveda en la misma computadora chocan.
1. Hacé una copia de la bóveda. Después, en tu terminal: `ob login` (pide tu cuenta; la contraseña la escribís vos), `ob sync-setup --vault "<tu bóveda>" --path "C:\Users\<vos>\Notas"` y una prueba a mano: `ob sync --path "C:\Users\<vos>\Notas"`.
2. Tecla Windows + R, escribí `shell:startup` y Enter: se abre la carpeta de lo que arranca con tu sesión.
3. Creá ahí un archivo `obsidian-sync.cmd` con esta línea (cambiá la ruta):
   ```
   start "Obsidian Sync" /min cmd /c ob sync --path "C:\Users\<vos>\Notas" --continuous
   ```
4. Doble clic para prenderlo ahora. Queda una ventana minimizada: cerrarla lo apaga. Para que no arranque más, borrá el archivo.

Claude te lo puede armar, siempre con tu «sí»: es algo que arranca solo en tu computadora. No necesita permisos de administrador.
