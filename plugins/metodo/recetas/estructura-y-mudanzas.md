---
name: estructura-y-mudanzas
triggers: estructura carpetas carpeta repositorio repo grupo grupos sesion sesiones rama ramas worktree mudanza mover reorganizar ordenar proyectos caja cajas excepcion estructura.py molde
---
Receta de estructura y mudanzas: cómo moverse con carpetas, repositorios, ramas, grupos y sesiones, y cómo repetir una mudanza sin empezar de cero. El molde es `estructura/ESTRUCTURA.md` del paquete `metodo`; el control, su programa `scripts/estructura.py`.

Disparador: automático — `herramientas-para.py <tema>` y el freno «antes de construir» la muestran al arrancar un trabajo de orden o mudanza.

**Las reglas (todo lo demás sale de acá)**
1. **Una caja = una carpeta = un repositorio privado en GitHub**, en la cuenta de quien es dueño (la empresa). La carpeta `Proyectos` de tu usuario agrupa y NO es un repositorio; la carpeta de ajustes de Claude es de cada persona.
2. **Todas las cajas llevan el mismo molde:** `CLAUDE.md`, `.claude/settings.json`, `.gitignore` y `docs/`. `estructura.py arreglar <caja>` muestra lo que falta; con `--si` crea lo seguro sin pisar nada.
3. **Cada sesión se abre en la carpeta de su caja** y va en su grupo de la barra lateral. Los grupos los nombra la persona: no los deduzcas.
4. **Una rama por tarea (`<área>/<tema>`), nunca trabajar en `main` si otra sesión usa la misma carpeta.** Si necesitan ramas distintas, cada una en su propia copia (`copias-de-trabajo nueva <tema>`). Unir a `main` es un evento al cerrar, de a uno (`unir-a-main`, o PR + `gh pr merge --squash --auto` donde haya controles en GitHub).
5. **Lo que se deja distinto se escribe:** excepción con motivo y fecha en `.estructura-excepciones.json`.
6. **«Terminado» se mide sobre TODO**, no sobre una parte: `estructura.py revisar --todas`.
7. **Mover una carpeta exige que no haya ninguna sesión adentro.** A la persona se le pregunta solo lo que depende de su dato (nunca deduzcas qué es cada carpeta).

**Una mudanza, en este orden**
1. Foto: `revisar --todas` (solo lee), `git worktree list` y qué sesiones hay abiertas en cada carpeta.
2. Plan en palabras simples y el sí de la persona ANTES de mover. El paso 1 del plan es la lista de sesiones abiertas ahí que hay que cerrar.
3. Una caja por vez: repositorio privado (si la sesión no puede crearlo, lo crea la persona con UN comando), archivos base, el `.gitignore` de la caja madre ignora la de adentro, y commit solo de los archivos propios.
4. Probá en una copia antes de mover o cambiar de rama: **cambiar de rama en un repositorio con cajas anidadas puede BORRAR archivos del disco**.
5. Antes de sacar una caja de un repositorio grande, revisá qué programas y robots usan la ruta vieja: si no, se rompen en silencio.
6. Verificá con `revisar --todas` y avisá por escrito a cada carpeta afectada (`<destino>/.claude/prompts/`).
7. Un `CLAUDE.md` de más de 200 líneas se parte en `.claude/rules/` con `paths:`. Las copias de trabajo temporales van adentro del proyecto, no sueltas.

**Tres documentos vivos en toda caja, con código o sin él.** Así la sesión sabe dónde guardar cada cosa. Arrancan como esqueleto y se llenan cuando hace falta:
- `docs/PRD.md`: qué es la caja, para quién, cuándo está terminada y qué NO se hace. Si hay código, la sección técnica y el diagrama de flujo.
- `docs/decisiones.md`: cada decisión con fecha y porqué, para no volver a discutirla.
- `docs/planes/`: un plan por etapa; al terminar la etapa se archiva.
- Las pantallas se deciden con maquetas, no con texto; el esquema de datos se genera desde el código, nunca a mano.
