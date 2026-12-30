# base-segura

## 0.15.0 — 2026-12-30
**`usar-firecrawl`: datos de hoy sacados de la web.** Precios, vuelos, locales cerca, alquileres, empleos, noticias, contactos publicados, el estilo de un sitio, qué dice un video. Llega sola con el paquete.
- **Para usarla** hace falta conectar Firecrawl una vez, con tu cuenta y sin claves (Claude te pasa el enlace). Hay plan gratis; avisa antes de una búsqueda grande porque gasta créditos.
- **`docs/CONECTORES.md`:** regla nueva, mirar si un conector ya está antes de sumarlo. El mismo servicio dos veces carga todo dos veces.

## 0.14.15 — 2026-12-22
**`planner` vuelve a indicar bien cómo seguir cuando aprobás un plan.** Llega solo con el paquete.
- **Antes** te mandaba a un comando que ya no existe. Ahora nombra el que sí ejecuta el plan (`/oh-my-claudecode:execute`, del paquete `oh-my-claudecode-fixed`).
- **`planner` y `critic` al día con su autor:** suman criterios de trabajo, como probar cada paso antes de seguir y revisar la suposición de fondo si algo falla dos veces. `critic` sigue sin poder editar archivos.

## 0.14.14 — 2026-12-22
- `copy-editing` al día con su autor: ya no completa cifras que no tiene, deja una marca para que las pongas vos.

## 0.14.13 — 2026-12-15
**`markitdown`, `excel-analysis` y el auditor saben qué hacer en Windows.** Si falta un programa, Claude propone el comando de Windows y lo corre con tu «sí», en vez de mandarte a las herramientas de Apple.
- **Corregido también para Mac:** los requisitos decían instalar `markitdown` con `pip`, que trae una versión vieja que no sirve. Lo instala «Poner todo al día».

## 0.14.12 — 2026-12-15
**`humanizalo` respeta tu estilo escrito.** Llega solo con el paquete; no hay nada que hacer.
- **Qué cambia:** si en tu ficha dejaste escrita una preferencia de estilo (por ejemplo, sin signos de apertura), gana sobre las listas de la skill. Si no escribiste ninguna, todo sigue igual. No la adivina por cómo escribís en el chat.
- **Por qué:** la skill agregaba signos que una persona había pedido no usar. Prueba: `test_preferencias_humanizalo.py`.

## 0.14.10 — 2026-12-15
**`session-handoff` muestra bien los nombres de archivo con acentos, eñes o espacios.** Llega solo con el paquete; no hay nada que hacer.

## 0.14.9 — 2026-12-15
**Windows: los traspasos de sesión con acentos y el auditor de skills funcionan igual que en Mac.** Llega solo con el paquete; no hay nada que hacer.
- **Qué cambia:** `session-handoff` leía y escribía con la codificación de Windows: las eñes y los acentos salían rotos y un emoji podía cortar el programa. Ahora usa UTF-8 siempre. Además, en cualquier sistema, la lista de traspasos no arrancaba con Python 3.9, el que trae la Mac: ahora sí. `skill-security-auditor` borra la copia temporal de los repositorios que audita: en Windows quedaba en el disco, porque git deja archivos de solo lectura.
- **Por qué:** un cliente lleva el método a un equipo con Windows. Pruebas: `test_windows_paquetes.py`, en la matriz Mac/Linux/Windows.

## 0.14.8 — 2026-12-07
**Los agentes `critic` y `planner` al día con su autor.** Llega solo con el paquete; no hay nada que hacer.
- **Qué cambia:** `critic` da su veredicto en tres palabras claras (REJECT, ITERATE o APPROVE, en vez de cuatro). Los dos agentes ya no pueden abrir el navegador de la app, publicar páginas ni lanzar sesiones nuevas: se quedan en leer, revisar y planificar. `planner`, cuando arma un plan por consenso, lo guarda con su propio nombre (`.omc/plans/ralplan-<tema>.md`) para no pisar otros planes.
- **Por qué:** es la versión nueva del autor original (oh-my-claudecode), revisada antes de pasarla.

## 0.14.7 — 2026-11-16
- Sincronizadas skills desde ~/.claude/skills.


## 0.14.6 — 2026-10-29
- Skill nueva `metodologias-agiles`: elegir y aplicar metodologías ágiles y de objetivos en castellano (OKR, Scrum, Kanban, Scrumban, teoría del cambio y marco lógico, retrospectivas, priorización, riesgos, roles y decisiones, plantillas de acta e informe, Shape Up, Lean Startup). Una guía corta elige el método y abre solo el archivo que hace falta. No inventa números: si falta un dato, lo marca «sin dato».


## 0.14.5 — 2026-10-22
**Nueva skill `council`:** ante una decisión dudosa con varias salidas, arma un consejo de 4 voces que discuten las opciones y marcan en qué no están de acuerdo antes de que elijas. Se aplica sola con la actualización.


## 0.14.4 — 2026-10-18
- Sincronizadas skills desde ~/.claude/skills.


## 0.14.3 — 2026-10-15
- La plantilla `CLAUDE-empresa.md` suma una sección «Dónde se guarda cada cosa»: qué es la carpeta → `docs/PRD.md`; decisiones con fecha y porqué → `docs/decisiones.md`; plan de cada etapa → `docs/planes/AAAA-MM-DD-tema.md`. Es solo una plantilla que copiás vos; no cambia nada en lo que ya tenés.

## 0.14.2 — 2026-10-11
- `markitdown`: la terminal ya no está aprobada de antemano para todo, solo `markitdown`. Convertir archivos de tu compu sigue sin preguntar; mandar imágenes a OpenRouter o instalar algo pregunta antes.
- `planning-with-files`: ya no tiene terminal ni internet aprobados de antemano (pregunta si los necesita). Conserva sus automatismos.
- `planning-with-files`: el control del final de cada turno buscaba su script en el lugar equivocado y siempre fallaba. Ruta corregida: ahora corre. Si el plan (`task_plan.md`) no existe o tiene fases pendientes, avisa al final del turno; eso es a propósito.

## 0.14.1 — 2026-10-09
- `decisiones-tecnicas`: las recomendaciones pesan alto (Claude se aparta solo con una razón concreta del cliente y la dice); entre n8n, Make y Zapier, la que el cliente ya usa.

## 0.14.0 — 2026-10-09
- **Skill nueva `decisiones-tecnicas`:** antes de contratar, instalar o poner en internet un servicio (o de mandar datos a una IA externa), Claude aplica criterios ya probados: primero lo que la empresa ya paga, tope de gasto desde el día 1, claves por referencia, y te muestra costo, riesgo y qué datos salen a terceros.

## 0.13.9 — 2026-10-07
- `i-have-adhd` al día con su autor: un ejemplo de instrucción más claro. Tu nota local sigue igual.

## 0.13.8 — 2026-10-06
- Sincronizadas skills desde ~/.claude/skills.


## 0.13.7 — 2026-10-05
- `skill-creator` ya no viene en este paquete: se instala la versión oficial de Anthropic (la trae «Poner todo al día»). Una sola copia por función, sin repetidas.

## 0.13.6 — 2026-10-03
- markitdown: se instala con uv (comando «Poner todo al día»); aviso de que pip con el Python 3.9 de la Mac baja una alfa vieja.

## 0.13.5 — 2026-10-03
- Sincronizadas skills desde ~/.claude/skills.


## 0.13.4 — 2026-09-28
- Cuando `markitdown` usa OpenRouter para describir imágenes o documentos, pide el modo sin retención si el modelo lo tiene, y avisa si no.

## 0.13.3 — 2026-09-28
- **`skill-security-auditor` más estricto.** La versión nueva del autor dejaba que una skill se eximiera sola del control poniendo una marca en su propio código. Acá esa marca ya no sirve: el auditor la muestra como hallazgo y revisa la línea igual. Probado con una skill trampa: la versión del autor la aprobaba, la de este paquete la frena.
- Además: arreglos del autor (acentos en Windows, archivos `.mcp.json` que no son riesgo) y la guía de amenazas `references/threat-model.md`.

## 0.13.2 — 2026-09-27
- Formato: `excel-analysis` y `planning-with-files` ahora cumplen las reglas de nombre y descripción de claude.ai (hacen lo mismo que antes). Así también se pueden usar en Cowork.

## 0.13.1 — 2026-09-27
- Los agentes `critic` y `planner` y la skill `skill-creator` pasan a la versión nueva de sus autores. En los agentes, la mejora que se nota: la respuesta final siempre trae el veredicto completo, en vez de terminar con un «listo» vacío. Se usan igual que antes.

## 0.13.0 — 2026-09-27
- **Nueva: `academy-guide`** (oficial de Anthropic). Cuando le preguntás a Claude cómo usar algo de Claude («¿cómo funcionan los proyectos?», «quiero aprender a usar skills»), te contesta y, si hay un curso o tutorial de Claude Academy que encaje bien, te sugiere uno o dos. Nunca inventa cursos: los toma del catálogo oficial y, si no encuentra uno bueno, no dice nada.
- **Qué sale de tu computadora:** para sugerirte un curso descarga la lista pública de cursos de `academy.claude.com`. No manda nada tuyo.
- **`copy-editing` actualizada** a la versión nueva del autor (marketingskills 2.11.1): mejores pasadas de revisión y actualización de textos viejos. Se usa igual que antes.

## 0.12.0 — 2026-09-22
- Sin cambios; acompaña al catálogo 0.12.0 (paquete nuevo `escala-desarrollo`). Si lo instalás, `base-segura` le presta al revisor de código su auditor de skills.

## 0.11.5 — 2026-09-22
- `docs/GRAPHIFY.md`: la comprobación antes de instalar ahora mira de dónde sale la regla (`git check-ignore -v`) y exige que sea el `.gitignore` del proyecto. La anterior podía dar verde con una regla que solo existía en tu computadora. Acompaña a `metodo` 0.11.5.

## 0.11.4 — 2026-09-22
- `docs/GRAPHIFY.md`: los enganches de Graphify van a `.claude/settings.local.json`, no se ignora `settings.json` (que lleva lo compartido del proyecto). Acompaña a `metodo` 0.11.4.

## 0.11.3 — 2026-09-22
- `docs/GRAPHIFY.md`: la regla 1 ahora dice dónde va el bloque (en el `.gitignore` del proyecto, no en una configuración de tu computadora) y cómo comprobarlo. Acompaña a `metodo` 0.11.3.

## 0.11.2 — 2026-09-22
- Sin cambios; acompaña al catálogo 0.11.2 (`metodo`: el cierre sube solo lo de cada sesión).

## 0.11.1 — 2026-09-22
- **El paquete decía «12 skills» y trae 14.** Las dos que faltaba contar son `humanizalo` y `modo-directo`, que entraron en 0.8.0. Corregido el texto que ves en `/plugin` → Installed. No cambia nada de lo que tenés instalado: solo decía mal cuántas eran.
- **Para que no vuelva a pasar, ahora hay un chequeo automático antes de publicar** (`scripts/verificar-metadatos.sh`): compara lo que el paquete *dice* contra lo que *contiene* — la cuenta de skills, agentes y plantillas, que ningún agente tenga clavado un modelo viejo, que las versiones coincidan y que cada skill tenga su archivo. Si algo no cuadra, la publicación se frena. Es la tercera vez en el día que el catálogo publica un número que quedó viejo; ya no depende de que alguien se acuerde.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.11.0 — 2026-09-22
- **Nuevo `docs/GRAPHIFY.md`: el mapa de tu código, para que Claude no lo lea entero cada vez.** Cuando una herramienta que fuiste construyendo con Claude se hace grande, cada pregunta vuelve a leer medio proyecto y eso se paga en tiempo y en cuota. Graphify (externo, Apache-2.0, 120.000 estrellas) arma un mapa de qué llama a qué y Claude consulta el mapa en vez de abrir todo.
- **Lo medimos en vez de creerle al folleto.** La herramienta promete «71,5x menos tokens»; sobre un proyecto real de 352 archivos el ahorro fue de **38%** (USD 2,60 → 1,65 en la misma pregunta), a cambio de tardar más. Sirve, no es magia, y el documento lo dice con esos números.
- **La decisión que te puede salir cara, explicada:** tiene dos modos. El de código (`graphify update .`) tarda **8 segundos y no cuesta nada**. El que además entiende documentos y PDFs manda tus archivos a Claude en tandas: medido, **USD 12 y ni siquiera terminó**. El documento manda usar siempre el primero.
- **5 reglas obligatorias** salidas de la auditoría del código, entre ellas poner `graphify-out/` en el `.gitignore` **antes** de la primera corrida (el mapa incluye comentarios de tu código y la herramienta te recomienda subirlo al repositorio) y usar solo el modo de código sobre carpetas que no son tuyas. Incluye cómo se desinstala entero.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.10.1 — 2026-09-22
- **Los agentes `critic` y `planner` estaban atados a un modelo viejo. Ya no.** Traían anotado el número de versión del modelo (`claude-opus-4-6`) en lugar del nombre genérico (`opus`). Es justo el error que la guía de 0.9.0 te pide evitar: con el número puesto, el agente sigue pensando con el modelo de esa fecha aunque salga uno mejor, y nadie se entera. Ahora dicen `opus` y toman siempre el Opus vigente. **No tenés que hacer nada más que actualizar.**
- De paso, sus descripciones ya no dicen con qué modelo corren: ese dato vive en un solo lugar y así no queda desactualizado en dos.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.10.0 — 2026-09-22
- **Cambia la primera pregunta del filtro de seguridad** (`docs/RECURSOS.md`), la que decide si se puede instalar algo de afuera. Antes era una sola: «¿tiene 5.000 estrellas?». Ahora alcanza con **uno** de tres caminos: **(a)** lo usa mucha gente (≥5.000 estrellas), **(b)** es de una organización oficial (Anthropic, Microsoft, Google, Vercel, Cursor), **o (c)** alguien leyó el contenido entero — y este último vale **solo si son puros archivos de texto**, sin nada que se ejecute ni se instale. Con código adentro no hay atajo: hace falta (a) o (b), porque leer un programa no te dice qué hace cuando corre.
- **Por qué cambió, dicho sin vueltas:** la skill `humanizalo` que entró en 0.8.0 **no llega a las 5.000 estrellas ni es de una organización oficial**. La pusimos igual, después de leer sus 27 KB de texto completos y auditarla. La decisión fue correcta —en algo que es solo texto, leerlo entero prueba más que contar estrellas—, pero dejaba la regla diciendo una cosa y nuestra práctica haciendo otra. Si te pedimos un criterio, lo cumplimos nosotros primero: cuando la excepción está bien fundada, **se corrige la regla**, no se hace la excepción por lo bajo.
- Las otras cuatro preguntas (licencia, que esté vivo, que haga una sola cosa, qué accesos pide) no cambian.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.9.0 — 2026-09-22
- Sin cambios; acompaña al catálogo 0.9.0 (`metodo`: guía de ruteo de modelos + criterio en `/metodo:crear-agente`).

## 0.8.0 — 2026-09-22
**Dos skills nuevas** (12 → 14), las dos sobre cómo suena Claude, y las dos gratis y de licencia MIT. Ninguna instala nada ni manda datos a ningún lado: son archivos de texto.
- **`humanizalo`** — que lo que escribe no se note escrito por una máquina. Revisa el texto contra **40 señas** concretas (el guion largo, «no es solo X, es Y», «en conclusión esto representa un cambio de paradigma», «espero que te sirva»), lo reescribe con voz propia, **se pone nota del 1 al 10 en 6 cosas** y no te lo entrega hasta pasar 42 de 60 o haber intentado 3 veces. Te muestra la nota y qué cambió. Para correos a clientes, propuestas, textos de la web y posteos. De `Hainrixz/humanizalo`; le agregamos la lista de señas **en español** (`references/espanol.md`: «profundizar», «panorama», «el mismo fue aprobado», «por medio de la presente», voseo) porque la original traía solo las inglesas.
- **`modo-directo`** — que te contesten lo que preguntaste. El largo lo fija **tu pregunta**: un sí o no se contesta en una línea; un «cómo hago» con el comando y listo; un «explicame» se extiende lo que haga falta. Sirve también al revés: le pegás un correo largo o un documento y te lo deja en lo esencial, diciéndote **qué quitó y de cuántas palabras a cuántas quedó**. Se apaga con «modo normal», y para una sola respuesta con «extendete».
- **Lo que nunca se recorta, aunque pidas respuestas cortas:** las advertencias de plata, de seguridad, de datos personales y de cosas que no se pueden deshacer; los supuestos; de dónde salió un número; y la lista de lo que se cambió cuando hubo cambios. Eso lo revisamos y lo reforzamos antes de publicarlas (ver `docs/SECURITY-CHECKS.md`).
- **Importante:** `modo-directo` cuenta con que tengas puestas las dos plantillas de `CLAUDE.md` de este paquete (el paso 1 del arranque). Lo probamos: **sin** ellas, a un «borrá estos archivos» te puede tirar el comando sin avisarte que no se recupera; **con** ellas, te pregunta antes y no borra nada. Si todavía no copiaste las plantillas, hacelo antes de usar el modo.
- **Quedan enganchadas en la plantilla `CLAUDE-empresa.md`**, en «Formato y tono»: si copiás la plantilla, Claude ya humaniza lo que va a un cliente y te contesta corto sin que se lo pidas cada vez.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.7.0 — 2026-09-22
- Sin cambios; acompaña al catálogo 0.7.0 (`rubro-estudio-arquitectura`: `identidad-visual-del-estudio` reemplaza a `brand-guidelines`).

## 0.6.0 — 2026-09-21
- **Nuevo `docs/CONECTORES.md`** + sección en `requisitos.md`: las herramientas que Claude puede usar en cualquier negocio y cómo se activan, en tres grupos. **A.** Conectores oficiales de claude.ai: Gmail, Google Calendar, Google Drive, Notion (más Canva, Excalidraw, ClickUp). **B.** Funciones de la app de Claude: **Claude in Chrome** (navega en tu Chrome) y **uso de la computadora** (maneja programas de la Mac) — mucho poder, se activan a conciencia, y nunca para pagar ni para códigos de verificación. **C.** Si hacés publicidad, medís tu web o automatizás: Meta Ads (conector oficial), Google Ads (oficial de Google, solo lectura), Microsoft Clarity (oficial), n8n, Firecrawl. Para cada uno: qué pide, qué sale de tu computadora, cuidados. Con orden sugerido para arrancar (A el día 1 → B → C solo si aplica). Por qué: el kit tenía las skills pero no decía cómo conectar Claude a las herramientas que ya usás.

## 0.5.0 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.5.0 (`metodo`: `/arrancar` levanta `REANUDAR.md` sin pegar).

## 0.4.1 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.4.1 (`metodo`: freno por archivos no-texto + `.gitignore` de fábrica).

## 0.4.0 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.4.0 (`metodo`: sesiones en paralelo + cierre en un gesto).

## 0.3.0 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.3.0 (9 skills nuevas en `rubro-estudio-arquitectura` + `docs/CAD-BIM.md`).

## 0.2.2 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.2.2.

## 0.2.1 — 2026-09-21
- Sin cambios; acompaña al catálogo 0.2.1.

## 0.2.0 — 2026-09-21
- **Nueva skill `skill-security-auditor`**: antes de instalar una skill de afuera, Claude la audita (qué hace, qué archivos toca, qué comandos corre, qué claves pide) y da un veredicto PASS / WARN / FAIL. Con esto podés sumar recursos de los repositorios de confianza sin tu consultor al lado (`docs/RECURSOS.md` del catálogo). Necesita Python 3 (ya lo tenés si hiciste el paso 1 de `requisitos.md`).
- **`markitdown` sin "command not found"**: si el comando no quedó en el PATH (pasa con `pip install --user`), Claude lo usa como `python3 -m markitdown`. No tenés que arreglar nada.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.1.3 — 2026-09-21
- Chequeo de carpetas huérfanas: el aviso ⚠️ de posibles claves ahora se revisa en **todas** las carpetas, también las que ya están en nube o en un repo (una contraseña en la nube sigue estando mal). Sin cambios en las skills.

## 0.1.2 — 2026-09-21
- **Chequeo de carpetas huérfanas** (`scripts/huerfanas.sh`, ver `docs/CHEQUEO.md`): qué carpetas tuyas están solo en esta computadora, con el cajón sugerido. No mueve ni borra. Sin cambios en las skills.

## 0.1.1 — 2026-09-21
Nada nuevo para aprender; esta versión te dice **qué necesita tu computadora** antes de que algo falle.
- **`requisitos.md`** (nuevo, en la carpeta del plugin): qué skill necesita qué programa de fondo, qué pasa si falta y el comando exacto para Mac. 8 de las 11 skills no necesitan nada.
- **Aviso amable en vez de error**: `markitdown`, `excel-analysis` y `mermaid-diagrams` ahora chequean primero si tienen lo que necesitan. Si falta, Claude te dice "hace falta instalar X, está en tu portal" y te ofrece una alternativa, en vez de mostrarte un error de terminal.
- **Chequeo con un comando**: `docs/CHEQUEO.md` del catálogo → pegás una línea en Terminal y te dice OK / FALTA / OPCIONAL de todo.
Para actualizar: `claude plugin update base-segura@claude-catalogo`.

## 0.1.0 — 2026-09-20
Primera versión. Es la "base segura" (capa L1): lo que cualquier empresa necesita el día 1, sin importar el rubro.
- **11 skills** para escribir, leer documentos, analizar y ordenar el trabajo (redacción clara, corrección, comunicación profesional, coautoría de documentos, diagramas, lectura de PDF/Word/Excel con markitdown, análisis de Excel, minutas de reuniones, planificación en archivos, handoff entre sesiones, creador de skills propias).
- **3 agentes**: investigador (`research-analyst`), abogado del diablo (`critic`), planificador (`planner`).
- **2 plantillas** en `templates/`: `CLAUDE-global.md` (10 reglas, va en `~/.claude/CLAUDE.md`) y `CLAUDE-empresa.md` (va en tu carpeta de trabajo). Un plugin no puede instalarlas solo: se copian una vez, guiado.
Lo del rubro (propuestas, precios, marketing, diseño) llega en un plugin aparte (`rubro-<tu rubro>`). El método completo (`/cerrar`, `/arrancar`, `/criticar`, `/planear`) llega cuando lo necesites (`metodo`).
