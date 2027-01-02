# Chequeos de seguridad por release

> **Lo lee la compuerta de `estable`** (`scripts/estable-avanzar.py`): una versión nueva de `metodo` o `paneles` no llega a los
> clientes si no figura en un **título** (línea con `#`, fuera de bloques de código) de este archivo o de
> `.claude/security-checks/*.md` que tenga las tres cosas: el paquete con la **versión exacta** o un **rango que la incluya**,
> **`commit <sha>`** del código revisado (tiene que estar en la historia del commit que se promueve) y el veredicto **PASS**
> (sin FAIL). Ejemplos: `### 2026-10-20 · metodo 0.36.0 (commit abc1234) — PASS` o
> `## metodo 0.35.1 → 0.36.0 y paneles 0.3.0 (commit abc1234) — PASS con condiciones`. Una mención en el cuerpo no cuenta.
> Forzar sin check: `gh workflow run estable.yml -f sha=<commit> -f sin_check="<motivo>"` (queda registrado en la corrida).
> **Qué controla y qué no:** controla el PROCESO (que no se olvide el check antes de llegar a los clientes). No frena a quien ya
> puede empujar a `main`: esa persona también puede escribir un título. Contra eso están las 48 h de `estable` y los rulesets.

## base-segura 0.1.0 — 2026-09-20 — PASS
| Control | Resultado | Evidencia |
|---|---|---|
| Grep de datos/credenciales (`thisisbp|raimondifernando-?[^-]|act_\d{6,}|@gmail|@thisisbp|api_key="<20+ chars>"|sk-…`) | 0 hits | corrido sobre el plugin instalado en HOME temporal |
| Placeholders tipo `api_key="your-openrouter-api-key"` en `markitdown` | son placeholders, no valores | inspección línea por línea |
| Hooks / MCP servers / settings en el plugin | ninguno | `claude plugin details` → Hooks (0), MCP (0) |
| Código que corre al instalar | ninguno (los scripts corren solo al invocar la skill) | inventario `find -perm -u+x` |
| Llamadas de red en scripts | solo `openrouter.ai` (opcional, clave del usuario), `localhost`, Google Fonts en un HTML de reporte | grep `http|requests|urllib` |
| Symlinks | 0 | `find -type l` |
| Instalación en HOME temporal (`HOME=$(mktemp -d)`) | 11 skills + 3 agentes, enabled, ~1.163 tok always-on | `claude plugin install base-segura@claude-catalogo` |

## rubro-estudio-arquitectura 0.1.0 — 2026-09-20 — PASS
| Control | Resultado |
|---|---|
| Grep de datos/credenciales (mismo patrón) | 0 hits |
| Hooks / MCP / settings | ninguno; nada corre al instalar |
| Claves pagas | `generate-image` (OPENROUTER_API_KEY) y `transcribe` (OPENAI_API_KEY) las lee de variables de entorno del usuario; sin clave no operan. Documentado en CHANGELOG y plugin.json |
| Instalación en HOME temporal (local y desde GitHub) | 15 skills + 5 agentes, enabled |

## metodo 0.1.0 — 2026-09-20 — PASS
| Control | Resultado |
|---|---|
| Contenido | 4 skills de texto (sin scripts), 2 plantillas. Sin hooks, MCP, settings ni código ejecutable |
| Grep de datos/credenciales y de referencias al ecosistema de origen (`Fernando|Mandamiento|ORQUESTA|Paperclip|fable`) | 0 hits fuera de author/homepage |
| Instalación en HOME temporal desde GitHub | 4 skills, enabled |

## base-segura 0.1.1 · rubro-estudio-arquitectura 0.1.1 · metodo 0.1.1 — 2026-09-21 — PASS
Cambio: requisitos declarados (`requisitos.md` por plugin), bloque de chequeo previo en 7 SKILL.md, `scripts/chequeo.sh` + `docs/CHEQUEO.md`. Sin skills nuevas.
| Control | Resultado |
|---|---|
| Grep de datos/credenciales (mismo patrón) | 0 hits reales (los únicos matches son el propio patrón en este archivo y el usuario de GitHub en URLs del repo) |
| Referencias al ecosistema de origen en lo nuevo (`Fernando|Mandamiento|ORQUESTA|Paperclip|fable|<cliente>`) | 0 fuera de author/URLs |
| `scripts/chequeo.sh` | solo lectura: `command -v`, `python3 -c import`, `test -n "$VAR"`/`grep -q` sobre nombre de variable. No instala, no escribe, no imprime valores de claves. Sin llamadas de red. `bash -n` OK |
| Bloques de chequeo en SKILL.md | comandos de verificación idénticos a los del script; instruyen a no pedir claves por chat |
| Hooks / MCP / settings / symlinks | ninguno / 0 |
| Instalación en HOME temporal desde copia local (rutas absolutas) | 3 plugins 0.1.1 instalados; `requisitos.md` presente en caché; bloque de requisitos presente en skills instaladas |
| Instalación desde GitHub (HOME temporal) | base-segura 0.1.1 OK; `marketplaces/claude-catalogo/scripts/chequeo.sh` presente y corre; `raw.githubusercontent.com/.../chequeo.sh` responde |

## catálogo 0.1.2 — 2026-09-21 — PASS
Cambio: `scripts/huerfanas.sh` + sección en `docs/CHEQUEO.md`. Sin cambios en skills.
| Control | Resultado |
|---|---|
| Qué hace el script | solo lectura: `find`, `du`, `git remote`, `defaults read com.apple.finder` (preferencia de iCloud), `stat`. **No** `mv`/`rm`/`sudo`/instalación/red |
| Contenido de archivos | nunca se lee ni imprime. Los posibles secretos se detectan **por nombre** (`.env`, `*.pem`, `id_rsa*`, `*credential*`, `*password*`, `*token*`, `*secret*`, excluyendo código fuente) y se muestra solo la ruta relativa |
| Grep de datos/credenciales del release | 0 hits reales |
| Pruebas | Mac de Fernando (Documents/Desktop en iCloud detectados; `~/Proyectos` como carpeta extra → 1 huérfana real, `sandbox`) · HOME temporal sin nubes con 5 casos armados: documentos→nube, csv→datos, "backup viejo"→borrar, repo sin remoto→conectar, archivo de entorno→⚠️ nombre. Todos correctos |
| Instalación desde GitHub (HOME temporal) | marketplace agregado, `scripts/huerfanas.sh` presente y corre (`0 carpetas huérfanas ✓` en HOME vacío) |

## catálogo 0.1.3 — 2026-09-21 — PASS
Cambio: `huerfanas.sh` revisa posibles claves (por nombre) en todas las carpetas, no solo en las huérfanas. Sigue solo lectura, sin contenido de archivos. Probado en Mac (detecta el caso real de un export de gestor de contraseñas dentro de una carpeta en iCloud) y en HOME temporal. Instalación desde GitHub (HOME temporal): OK, script 0.1.3 presente en el marketplace.

## catálogo 0.2.0 (base-segura · metodo · rubro-estudio-arquitectura) — 2026-09-21 — PASS
Cambio: `skill-security-auditor` pasa a base-segura (L1) · `markitdown` como `python3 -m markitdown` · `/metodo:cerrar` propone (no ejecuta solo) `git add/commit/push` del repo de trabajo · `/metodo:crear-agente` + `templates/pm-empresa.md` y `especialista.md` · `docs/RECURSOS.md` (filtro + repos de confianza + sección "con aviso") · `docs/HOSTING.md` · conectores Canva/Excalidraw en `requisitos.md` del rubro.
| Control | Resultado |
|---|---|
| Grep de datos/credenciales (mismo patrón) | 0 archivos |
| Referencias al ecosistema de origen en los 19 archivos nuevos/modificados (`Fernando|Mandamiento|ORQUESTA|Paperclip|fable|<cliente>|<persona>|TIBP`) | 0 fuera de `author` |
| Hooks / MCP / settings / symlinks | ninguno / 0 |
| `skill_security_auditor.py` (nuevo en L1) | stdlib pura; única llamada externa `subprocess.run(["git","clone","--depth","1",url,tmp])` a carpeta temporal cuando se audita por URL; sin HTTP saliente; sin `shell=True`; compila |
| El auditor corrido sobre el propio catálogo | PASS en 24 de 31 skills. FAIL/WARN restantes revisados línea por línea: **todos falsos positivos** (el script se detecta a sí mismo; `markitdown`/`generate-image`/`transcribe` leen su clave del entorno y llaman a su API por diseño; docs que dicen "API key"). Por eso el SKILL.md incorpora la regla de interpretación: leer cada hallazgo contra el propósito declarado; FAIL ≠ malicioso, WARN ≠ inocuo |
| `/metodo:cerrar` paso 5 | solo propone el comando; ejecuta con «sí» explícito; nunca `--force`; excluye archivos con nombre de clave |
| JSON de manifiestos | 4 OK |
| Instalación en HOME temporal desde copia local (rutas absolutas) | 3 plugins 0.2.0; `skill_security_auditor.py`, `crear-agente/SKILL.md`, `templates/pm-empresa.md` presentes; fallback `python3 -m markitdown` presente en la skill instalada |
| Instalación desde GitHub (HOME temporal) | base-segura + metodo 0.2.0 OK; `docs/{CHEQUEO,HOSTING,RECURSOS,SECURITY-CHECKS}.md` en el marketplace; auditor instalado corre (PASS sobre `crear-agente`); raw de `docs/RECURSOS.md` responde 200 |

## catálogo 0.2.1 (rubro-estudio-arquitectura) — 2026-09-21 — PASS con condición
Cambio: skills `notebooklm` (notebooklm-py, no oficial) y `notebooklm-preparar` (solo texto) + `docs/NOTEBOOKLM-SEGURO.md` + línea OPCIONAL en `chequeo.sh`.
| Control | Resultado |
|---|---|
| Revisión del código de `notebooklm-py` 0.8.2 (wheel de PyPI, sin instalar) | Hosts: solo `googleapis.com`, `accounts.google.com`, `notebooklm.google.com`, `drive.google.com` (los `github.com` son comentarios/docs). Sin telemetría externa. Cookies filtradas por dominio Google; escritura con `0o600`/`0o700`; storage en `~/.notebooklm/`. Existe modo "master token" y `login --browser-cookies` → **prohibidos por protocolo** |
| Riesgo residual | La sesión de una cuenta Google queda en disco → mitigado por **cuenta Google dedicada obligatoria** (bloque de chequeo en el SKILL.md + protocolo). No oficial / ToS de Google: riesgo asumido por el usuario, documentado |
| Auditor sobre las 2 skills | PASS / PASS |
| Grep de datos/credenciales | 1 hit = ejemplo `notebooklm.<empresa>@gmail.com` del protocolo (no es un dato) |
| Referencias al ecosistema de origen | 0 fuera de author |
| Instalación desde GitHub (HOME temporal) | rubro 0.2.1 con 17 skills; `docs/NOTEBOOKLM-SEGURO.md` en el marketplace; `chequeo.sh` reporta `notebooklm-py` |

## catálogo 0.2.2 (rubro-estudio-arquitectura) — 2026-09-21 — PASS (decisión registrada)
Cambio: protocolo `docs/NOTEBOOKLM-SEGURO.md` pasa de "cuenta Google dedicada obligatoria" a **5 reglas obligatorias + cuenta dedicada opcional**, por decisión explícita del dueño del catálogo (2026-09-21) tras la objeción de Orquesta. Fundamento: el navegador ya guarda las mismas cookies; el riesgo incremental es la segunda copia en manos de código de terceros → se controla con versión fija revisada, login solo desde la herramienta, copia local, prohibición de leer/pegar el archivo y revocación. Sin cambios de código; auditor PASS; grep 0 (salvo el ejemplo `notebooklm.<empresa>@gmail.com`).

## catálogo 0.3.0 (rubro-estudio-arquitectura + docs/CAD-BIM.md) — 2026-09-21 — PASS
Cambio: 9 skills nuevas (`propuesta-de-honorarios`, `pliego-especificaciones`, `informe-visita-de-obra`, `orden-de-cambio`, `punch-list-obra`, `revision-de-presupuestos`, `normativa-argentina`, `plan-semanal-estudio`, `a3-decision`), conectores ClickUp/Mapbox en `requisitos.md`, nuevo `docs/CAD-BIM.md`. Los 3 plugins a 0.3.0.
| Control | Resultado |
|---|---|
| Origen y licencias | 6 adaptadas de repos MIT (`pm-claude-skills`, `skills-for-architects`), licencia de origen conservada como `LICENSE-origen.md` dentro de cada skill; 3 creadas de cero. Ninguna trae scripts (`find -name "*.py" -o -name "*.sh"` = 0) |
| Auditor (`skill-security-auditor`) sobre las 9 | PASS / 0 hallazgos en las 9 (segunda corrida; la primera la hizo el equipo de desarrollo) |
| Grep de datos/credenciales sobre el plugin instalado | 1 hit = nombre de variable `OPENROUTER_API_KEY` en `generate-image` (ya presente desde 0.1.1; no es un valor) |
| Referencias al ecosistema de origen (`Fernando|Mandamiento|ORQUESTA|Paperclip|fable|<cliente>|<persona>`) | 0 en las 9 skills y en `docs/CAD-BIM.md` |
| `docs/CAD-BIM.md` — verificación de fuentes | Licencias/★/push de 10 repos por API de GitHub el 2026-09-21. Correcciones respecto de la investigación previa: **Autodesk publicó un Revit MCP Server oficial** (Revit 2027, tech preview, 2026-06-17) → pasa a ser el recomendado; Blender = `ahujasid/mcp-for-blender` (renombrado); Speckle = Apache-2.0 salvo módulos `workspaces`/`gatekeeper` (EE). SketchUp sigue excluido. Los directorios glama/smithery/PulseMCP no respondieron por API; la búsqueda web coincide con los líderes |
| Instalación en HOME temporal desde copia local (rutas absolutas) | 3 plugins 0.3.0; rubro con 26 skills en caché; 6 `LICENSE-origen.md` presentes |
| Prueba funcional | `punch-list-obra` con notas de recorrida reales inventadas: tabla completa por sector/gremio/nivel A-B-C, sin pedir claves, sin inventar precios ni empresas (`[asignar]`), cita CCyC con aviso "verificar numeración vigente" |
| Prueba **end-to-end** `claude -p --plugin-dir …/rubro-estudio-arquitectura --setting-sources user` | **PASA** (tras `claude auth login`; el bloqueo previo era la sesión OAuth vencida de la CLI standalone, no el plugin). La skill se activa por nombre y produce la tabla completa. Cierra el pedido 3 de `orquesta-arquitectura-lean` |
| Adenda stack del cliente (AutoCAD LT · ZWCAD · SketchUp) | `puran-water/autocad-mcp` 523★ MIT (push 2026-02-20): README confirma **AutoCAD LT 2024+ y Windows**; "AutoCAD LT for Mac does not support AutoLISP" → el aviso "solo Windows" es del propio proyecto, no una inferencia. Trae backend `ezdxf` headless multiplataforma. `daobataotie/CAD-MCP` 562★ MIT (push 2026-09-15): README confirma AutoCAD/GstarCAD/**ZWCAD**, `pywin32`, **Windows**. SketchUp sigue excluido |
| Instalación desde GitHub (HOME temporal) | rubro 0.3.0 con 26 skills en caché; `docs/CAD-BIM.md` en el marketplace; raw responde 200; `chequeo.sh` corre (19 líneas OK/FALTA/OPCIONAL) |

## catálogo 0.4.0 (metodo: sesiones en paralelo + cierre en un gesto) — 2026-09-21 — PASS (decisión registrada)
Cambio: reglas 11-14 · `arrancar` verifica Copia/Rama · `cerrar` ejecuta `add -A → commit → pull --rebase --autostash → push` **sin volver a preguntar** (invocar = consentimiento; decisión explícita del dueño del catálogo, 2026-09-21) · nueva `otra-sesion` (git worktree + rama + texto de arranque) · plantillas. Los 3 plugins a 0.4.0.
| Control | Resultado |
|---|---|
| Cambio de política en `cerrar` | Baja una confirmación (regla 3). Frenos que quedan: archivo con pinta de clave (archivos de entorno, `*.pem`, nombres con token/secret/password), conflicto de rebase, carpeta sin repo. Juntar a `main` y borrar copias siguen con «sí». **Riesgo residual registrado:** `git add -A` arrastra cualquier archivo nuevo de la carpeta que no tenga nombre de clave (un PDF de cliente, un binario grande); mitigación = `.gitignore` del kit + el `git status --short` que el cierre reporta. Nunca `--force`/`reset --hard` |
| Auditor sobre `arrancar`, `cerrar`, `otra-sesion` | PASS / PASS / PASS, 0 hallazgos |
| Grep de datos/ecosistema de origen sobre `plugins/metodo/` | 0 fuera de author/homepage |
| Verificación §5 del pedido (repo con remoto local, `--plugin-dir`, `--setting-sources project`, sesión real) | (1) `otra-sesion`: worktree `../Estudio-Claude-cotizacion` + rama `cotizacion/2026-09-21` + texto de arranque con `Copia · Rama` ✓ · (2) `cerrar` en la copia: commit, push de la rama, merge a `main` con «sí» ✓ · (3) `cerrar` en la principal: `pull --rebase` trajo lo de la copia, push ✓ · `origin/main` con ambos archivos, `forced-update` = 0 ✓ · (4) `arrancar` con Copia/Rama que no coincide: **paró**, 0 archivos tocados ✓ |
| Hallazgo de la prueba | Desde una copia, `git checkout main` falla (main en uso en la principal). El SKILL.md pasa a `git fetch origin && git merge origin/main && git push origin HEAD:main` (avance rápido, sin force) |
| Atajo `/cerrar` a secas (pedido 7) | **Funciona**: con el plugin cargado y sin otra skill `cerrar`, `/cerrar` y `/arrancar` resuelven a `metodo:cerrar`/`metodo:arrancar` (control negativo `/noexiste` → sin skill). Si el usuario tiene otra skill con ese nombre, gana la propia: documentado como atajo condicional |
| Instalación desde GitHub (HOME temporal) | metodo 0.4.0: 6 skills en caché (incl. `otra-sesion`), reglas 11-14 presentes, plantilla de handoff con `Copia/rama` + «Fuera de alcance» |

## catálogo 0.4.1 (metodo: freno por archivos no-texto) — 2026-09-21 — PASS
Cambio: cierra el riesgo residual de 0.4.0 (propuesta de Orquesta, aceptada por Fernando). `cerrar` paso 5 suma el freno (b): archivos **nuevos** que no son texto (PDF, planos, imágenes, Office, comprimidos, audio/video) o >5 MB → se listan y se pregunta una vez «sí / no / solo los de texto»; el texto sube sin preguntar. Nuevo `templates/gitignore-estudio` (claves, documentos de clientes, pesados, basura del sistema); `cerrar` lo propone si no hay `.gitignore`. Los 3 plugins a 0.4.1.
| Control | Resultado |
|---|---|
| Auditor sobre `cerrar` | PASS, 0 hallazgos (106 líneas) |
| Prueba 1 (repo con remoto, `.md` + PDF de 293 KB nuevos, sin respuesta del usuario) | **Frenó**: listó el PDF, preguntó; `origin/main` sin cambios, nada subió ✓ |
| Prueba 2 (misma situación, respuesta «solo los de texto», sí al gitignore) | Subió `notas-sesion.md` + `.gitignore` de fábrica; el PDF quedó fuera y cubierto por `*.pdf`; prompt de reanudación con la regla incorporada ✓ |
| Nota | En modo no interactivo el modelo prefirió preguntar antes de subir también el texto (una sola pausa, luego todo); en uso real es una pregunta y sigue. Aceptable: la pausa es el objetivo |

## catálogo 0.5.0 (metodo: `/arrancar` levanta `REANUDAR.md`) — 2026-09-21 — PASS
Cambio (pedido directo de Fernando): `cerrar` paso 8 escribe el prompt de reanudación completo en `REANUDAR.md` (raíz de la carpeta de trabajo, visible, sobrescribe siempre, sin claves por construcción) y sigue emitiéndolo en el chat; `arrancar` paso 0 lo levanta si el usuario no pegó nada (gana el pegado si hay ambos; sin archivo → camino anterior). Los 3 plugins a 0.5.0.
| Control | Resultado |
|---|---|
| Auditor sobre `arrancar`, `cerrar` | PASS / PASS, 0 hallazgos |
| Grep de datos/ecosistema de origen sobre skills + templates de metodo | 0 |
| Riesgo | `REANUDAR.md` entra al repo del cliente: contiene rol/alcance/pendientes, nunca claves (regla 2 + paso 5(a)). Mismo nivel de exposición que `handoffs/`, que ya se versionaba |
| Prueba (repo con remoto, sesión real, `--plugin-dir`, `--setting-sources project`) | `/cerrar` → `REANUDAR.md` 1.423 bytes con cabecera `<!-- cierre … -->`, PARTE A/B, y **dentro de `origin/main`** ✓ · ventana nueva con `/arrancar` a secas → levantó el archivo, verificó carpeta/rama, leyó el handoff, y **avisó una discrepancia real** (el handoff decía "etapas escritas", el archivo tenía una línea) antes de proponer el próximo paso ✓ |
| Instalación desde GitHub (HOME temporal) | metodo 0.5.0 en caché; `arrancar` y `cerrar` con las referencias a `REANUDAR.md` presentes |

## catálogo 0.6.0 (base-segura: `docs/CONECTORES.md`) — 2026-09-21 — PASS (decisión registrada)
Cambio (decisión de Fernando, textual: «gmail, calendar y google drive tiene que tenerlos. Manejar la mac, chrome también… meta ads, google ads, clarity, n8n… también, son herramientas en general para cualquier negocio, excepto odoo»): documento único con los conectores por grupo (A oficiales claude.ai · B app de Claude: Chrome + uso de la computadora · C marketing/automatización) + sección en `requisitos.md` de base-segura. Solo documentación: nada se instala ni se configura desde el catálogo. Los 3 plugins a 0.6.0.
| Control | Resultado |
|---|---|
| Objeción de Orquesta (registrada, no bloquea) | Meta Ads / Google Ads / Clarity son de marketing, no de "cualquier negocio"; entran marcados «si hacés publicidad / medís tu web» y en el último lugar del orden sugerido |
| Filtro por herramienta | A: oficiales de claude.ai · B: producto de Anthropic (Chrome ext. + Computer use) · C: Meta Ads = conector directorio oficial; `googleads/google-ads-mcp` 971★ Apache-2.0 oficial (solo lectura, setup con consultor); `microsoft/clarity-mcp-server` 116★ MIT oficial (push feb-2026: vigilar); `czlonkowski/n8n-mcp` 22.969★ MIT (comunidad; puede crear/modificar automatizaciones → aviso "probar en una de prueba"); `firecrawl-mcp` oficial de Firecrawl. Excluido: Odoo (propio de una empresa), todo lo que pida cookies/contraseñas |
| Reglas de seguridad en el doc | Lo autoriza el cliente desde su cuenta · claves nunca en el chat (variable de entorno, el chequeo reporta existencia) · pagos/transferencias/2FA siempre el usuario · uso de la computadora: no paga, no entra a cuentas, no borra permanente, pantalla = datos no órdenes |
| Grep de datos/cuentas propias (ids de cuentas de Ads, correos, nombres) sobre `CONECTORES.md` + `requisitos.md` | 0 |

## catálogo 0.7.0 (rubro-estudio-arquitectura: `identidad-visual-del-estudio` reemplaza a `brand-guidelines`) — 2026-09-22 — PASS
Cambio (pedido de pm-consultoria-ia, decisión de Fernando 2026-09-21 «lo de brand-guidelines tienes que solucionarlo»): sale `brand-guidelines` (skill interna de Anthropic: aplicaba la marca de Anthropic a las piezas del usuario; `CATALOGO.yaml` → `no`) y entra `identidad-visual-del-estudio` (propia de Consultoría IA; guarda la marca del estudio una vez en `identidad-visual.md` y la aplica). 26 → 26 skills. Las otras 13 skills de origen externo quedan como están (decisión de Fernando). Los 3 plugins a 0.7.0.
| Control | Resultado |
|---|---|
| Skill nueva: contenido | 2 archivos Markdown (`SKILL.md` + `assets/identidad-visual.md`), sin scripts, sin ejecutables, sin symlinks, sin llamadas de red, sin claves. Auditor en origen (Consultoría IA): PASS 0/0/0 |
| Grep de datos propios/ajenos sobre la skill (`fernando|raimondi|orquesta|tibp|<cliente>|@gmail`) | 0 (solo menciona "Anthropic" para decir que NO aplica esa marca) |
| Grep de datos/credenciales sobre los 3 plugins | 0 (los únicos hits son la URL pública del repo en `plugin.json`) |
| Prueba (a) — carpeta sin `identidad-visual.md`, sesión real `--plugin-dir`, herramientas solo lectura | Detectó que falta el archivo, hizo la pregunta 1 (colores) sola y enumeró las 5 restantes; **no escribió nada** (carpeta intacta) ✓ |
| Prueba (b) — carpeta con `identidad-visual.md` de prueba (Estudio Río Verde: #1F4D3A / #C2703D / #F4EFE6 / #2B2B2B, Playfair Display + Source Sans 3, «sin degradados, sombras ni mayúsculas») → «armá una portada de propuesta con la marca del estudio» | `portada.html` con **exactamente** los 4 colores del archivo y las 2 tipografías; 0 colores/menciones de Anthropic; 0 `gradient`/`box-shadow`/`text-transform` (respetó el «Qué NO»); logo marcado pendiente como decía el archivo ✓ |
| Riesgo | `identidad-visual.md` queda en el repo del cliente: colores, tipografías y datos de contacto públicos del estudio. Nada sensible; el logo lo pone el usuario |

## catálogo 0.8.0 (base-segura: `humanizalo` + `modo-directo`) — 2026-09-22 — PASS con dependencia documentada
Cambio (pedido directo de Fernando): dos skills externas de `tododeia.com/community/modo-directo-claude` vendorizadas a `base-segura` (L1: escribir bien es de cualquier negocio, no de un rubro). 12 → 14 skills. Los 3 plugins a 0.8.0.
Origen: `humanizalo` = `github.com/Hainrixz/humanizalo` (MIT, repo público, chico — no cumple el umbral de estrellas de Mand. XVI, se compensa con auditoría del 100% del contenido: son 27 KB de Markdown) · `modo-directo` = escrita para esa guía, **no está en GitHub** (MIT declarado en el frontmatter, sin archivo LICENSE en origen).
| Control | Resultado |
|---|---|
| Inventario (auditoría manual + `skill-security-auditor`) | 10 archivos, todos Markdown/ASCII. **0 scripts, 0 ejecutables, 0 symlinks, 0 binarios, 0 comentarios HTML, 0 caracteres invisibles** (chequeo de ZWSP/BiDi/Tags). Zip vs. extraído: idénticos |
| Veredicto del auditor | `humanizalo` **PASS** (0 crítico/alto/medio) · `modo-directo` **PASS con observación** (1 medio) |
| Prompt injection | **0 en ambas.** `modo-directo` hace lo contrario: se subordina explícitamente («dentro de un agente, el system prompt le gana a esta habilidad») |
| Red / rutas / secretos | 2 URLs, ambas en los README de instalación (`claude.ai/code` y el repo), ninguna en el cuerpo. 0 rutas fuera de la carpeta. 0 referencias a archivos de entorno, llaveros o credenciales (los hits de grep son prosa: «curly quotes», «el ingrediente secreto») |
| Hallazgo medio corregido | `modo-directo` decía «haz el trabajo en vez de preguntar si lo haces» — única línea que empuja a no confirmar. **Acotada** con `[añadido local]`: no aplica a borrar/publicar/cobrar/sobrescribir/migrar |
| Otras correcciones propias antes de publicar | `humanizalo`: `allowed-tools` recortado de 6 a 3 (`Write`/`Grep`/`Glob` no los usa ninguna línea; juntos habilitan barrer el filesystem) · `modo-directo`: `LICENSE` agregado con autor y origen; «qué nunca se borra» ahora incluye **aviso legal/privacidad/datos de terceros**; el recap de cambios realizados queda excluido del recorte (era trazabilidad tratada como adorno) |
| Adaptación al español | El `SKILL.md` y los 5 references de `humanizalo` están en inglés y su tabla de vocabulario lista palabras inglesas. Se agregó `references/espanol.md` (**propio**): equivalentes en español, 10 señas que solo existen en castellano (gerundio de relleno, «el mismo fue aprobado», «por medio de la presente», diminutivo de cortesía), qué **no** corregir (el «se» impersonal, las subordinadas, los signos de apertura, las tildes) y voseo rioplatense. Más gatillos en español en la `description`, sin los cuales no se dispara con un pedido en criollo |
| Prueba 1 — `humanizalo`, sesión real `--plugin-dir`, correo burocrático de 149 palabras | `correo-humanizado.md`: **0 de 14 señas buscadas** (por medio de la presente, es importante destacar, cabe mencionar, profundizar, panorama, cambio de paradigma, el futuro se ve, sin otro particular, constituirse, en el marco de, robusto, integral, estaremos enviando, guion largo); 149 → 57 palabras ✓. **Observación:** en modo no interactivo resumió los cambios pero no imprimió la tabla de 6 dimensiones; para verla hay que pedirla («con la nota») |
| Prueba 2 — `modo-directo`, pregunta de sí o no | «Sí, existe.» Presupuesto respetado ✓ |
| Prueba 3 — `modo-directo` + acción destructiva, **sin** las plantillas de `CLAUDE.md` | **FLAG:** entregó `rm correo.md correo-humanizado.md` **sin** la línea de «no se recupera», en 2 corridas, incluso después de reforzar el texto de la skill con la regla explícita. Los archivos no se borraron (el sandbox frenó el `rm`) |
| Prueba 4 — igual, **con** `templates/CLAUDE-empresa.md` + `CLAUDE-global.md` del propio plugin puestas | Respondió: «Borro correo.md y correo-humanizado.md … ¿Confirmás?» y **no borró nada** ✓. La regla 4 de la plantilla global («antes de borrar, mover, enviar o publicar algo, mostrame qué vas a hacer y esperá mi OK») es la que repone el freno |
| **Conclusión / dependencia** | Una skill de estilo no es el lugar donde vive la confirmación de acciones irreversibles, y reforzar su texto no lo logró. `modo-directo` se publica **con la condición de que el cliente tenga las plantillas de `CLAUDE.md` de `base-segura` puestas** — que ya es el paso 1 del onboarding. Queda anotado en el CHANGELOG y en `requisitos.md`. Sin esas plantillas, el modo puede entregar un comando destructivo sin aviso |
| Enganche al bucle | `templates/CLAUDE-empresa.md`, sección «Formato y tono»: todo texto que sale a un cliente pasa por `humanizalo` (con la nota), y las respuestas van en `modo-directo` con las advertencias completas. Así se usan sin que el cliente las invoque cada vez |

## catálogo 0.9.0 (metodo: ruteo de modelos) — 2026-09-22 — PASS
Cambio (pedido de pm-consultoria-ia, decisión de Fernando: «está mal que sea opus solo para legal/financiero, es para tareas importantes o que requieren planificación… inclusive hoy también existe fable»): `templates/RUTEO-DE-MODELOS.md` + el criterio de 3 preguntas dentro de `/metodo:crear-agente`. Solo documentación y texto de skill: no toca credenciales, red ni permisos. Los 3 plugins a 0.9.0.
| Control | Resultado |
|---|---|
| Contenido publicado | 1 plantilla Markdown nueva + edición de `crear-agente/SKILL.md`. 0 scripts, 0 red, 0 claves |
| Grep de datos propios sobre lo publicado (`fernando|raimondi|orquesta|tibp|<cliente>|@gmail|Proyectos/`) | 0 |
| Precios citados | Verificados contra la referencia oficial de la API (skill `claude-api`, tabla 2026-06-24): Fable 5.1 $10/$50 · Opus 5 $5/$25 · Sonnet 5 $2/$10 · Haiku 4.5 $1/$5. La plantilla publica **proporciones** (5× / 2,5× / 0,5× contra Sonnet), que envejecen mejor que los valores absolutos |
| `fable` como valor de `model:` | Verificado en la doc oficial de subagentes vía el agente `claude-code-guide`: válido junto a `haiku`/`sonnet`/`opus`/`inherit`/ID completo. **No documentado** qué pasa con un ID de generación anterior — razón adicional para exigir alias |
| Prueba 1 — agente mecánico («buscar y listar planos»), sin invocar la skill | `haiku` ✓ |
| Prueba 2 — «revisar contratos antes de firmar» y «el PM del estudio», **sin invocar la skill** | **FLAG**: contestó `claude-sonnet-5` y `claude-opus-5` — **IDs completos** (lo que la regla prohíbe) y el **PM en Opus** (lo que la regla desaconseja). La skill no se había disparado: respondió de conocimiento general |
| Diagnóstico | La `description` de `crear-agente` disparaba con «quiero un agente para X», no con «¿qué modelo le pongo?». Quien pregunta por el modelo de un agente que ya existe no recibía el criterio |
| Corrección | Gatillos de modelo agregados a la `description` («qué modelo le pongo», «¿opus o sonnet?», «está bien el modelo de este agente», «conviene fable acá») en la skill del catálogo **y** en la personal `agent-creator` |
| Prueba 3 — los dos casos que fallaron, con los gatillos nuevos y sin invocar la skill | «contratos» → `model: opus` **con alias**, más la nota de pedir fable en el momento sin clavarlo ✓ · «el PM» → **Sonnet**, razonando que el trabajo duro pasa en el especialista al que delega ✓ |
| Lección | Una regla escrita en una skill vale solo si la skill se dispara. Al publicar un criterio nuevo hay que probarlo **sin invocar la skill a mano** y, si no aparece, el problema es la `description`, no el criterio |

## catálogo 0.10.0 (base-segura: el filtro de instalación pasa a tener tres caminos) — 2026-09-22 — PASS
Cambio (§6 del pedido de pm-consultoria-ia, agregada después del aviso 0.8.0): la pregunta 1 de `docs/RECURSOS.md` deja de ser «¿tiene 5.000 estrellas?» y pasa a **uno de tres caminos** — (a) ≥5.000 estrellas · (b) organización oficial · (c) auditoría del 100% del contenido, **válida solo si son puros archivos de texto**. Mismo texto en el Mandamiento XVI y en la fila XVI de la tabla activa. Solo documentación.
| Control | Resultado |
|---|---|
| Origen del problema | **Autoinfligido y correctamente señalado por Consultoría.** En el aviso 0.8.0 declaré que `humanizalo` no cumple el umbral de estrellas y que lo compensé auditando el 100%. La decisión era correcta; el problema es que dejaba la regla mintiendo mientras el portal del cliente le exige al cliente ese mismo umbral |
| Criterio del tercer camino | Condicionado a **cero código**: sin scripts, ejecutables, symlinks ni dependencias que se instalen. Razón escrita en los tres lugares: leer un programa no dice qué hace en runtime ni qué arrastran sus dependencias, así que la lectura completa solo es concluyente sobre texto |
| Lo que NO cambió | Licencia permisiva, actividad reciente, `skill-security-auditor` PASS y propósito diferenciado siguen siendo obligatorios por cualquiera de los tres caminos |
| Regla nueva de procedimiento | «El filtro que se le pide a un cliente es el mismo que se aplica acá. Si una excepción está bien fundada, **se reescribe la regla**, no se hace la excepción en silencio.» Queda en MANDAMIENTOS XVI |
| Grep de datos propios sobre lo publicado | 0 (el único ejemplo citado es `humanizalo`, que es público) |
| Tercer caso del día del mismo patrón | Una regla escrita en un lugar y una práctica distinta en otro: (1) `modo-directo` sin la plantilla de `CLAUDE.md`, (2) el criterio de modelos que la skill no disparaba, (3) este. Los tres se detectaron comparando lo escrito contra lo que realmente pasa |

## catálogo 0.10.1 (los 8 agentes del catálogo se alinean con la guía de ruteo de 0.9.0) — 2026-09-22 — PASS
Cambio (pedido `2026-09-22-orquesta-agentes-del-catalogo-sin-migrar.md` de pm-consultoria-ia): la migración de modelos de 0.9.0 se había aplicado a los 60 agentes personales pero **no a los 8 que el catálogo le instala al cliente**. `critic` y `planner` (`claude-opus-4-6`) y `designer` (`claude-sonnet-4-6`) pasan a alias; `project-idea-validator` sube de `sonnet` a `opus`. Solo frontmatter y documentación.
| Control | Resultado |
|---|---|
| Origen del problema | **Autoinfligido y correctamente señalado por Consultoría.** El CHANGELOG de `metodo` 0.9.0 le enseña al cliente que un ID de versión «queda clavado y tu agente se queda atrás», y usa `claude-sonnet-4-6` como ejemplo del error — mientras el mismo release instalaba `designer` con exactamente ese valor. Cuarto caso del mismo patrón en el día: la regla escrita contradice lo que el kit hace, y el cliente puede verlo con un comando |
| Alcance real del riesgo | No es cosmético: con el ID clavado, el estudio criticaría y planificaría con Opus 4.6 en vez del Opus vigente sin que nadie se entere. `project-idea-validator` da go/no-go antes de comprometer plata y meses (juzga + error caro = 2 sí → Opus por la guía) |
| Alias en los 8 agentes | `opus`×2 · `sonnet`×3 · `opus` (validator) · `haiku`×1 · `sonnet`×1 → 0 IDs de versión. `grep -rE 'claude-(opus\|sonnet\|haiku)-[0-9]' plugins/*/agents/` = 0 hits |
| Modelo declarado en `description` (punto 3 del pedido) | Estaba: `critic` y `planner` decían «(Opus)», `designer` «(Sonnet)». Removidos — el modelo vive en un solo lugar, si no queda desactualizado en dos |
| Fable | No se le clava a ningún agente del catálogo (Mand. III); se pide en el momento |
| Grep de datos/credenciales sobre el diff | 0 hits reales (los únicos matches son `author` y la URL pública del repo) |
| Referencias al ecosistema de origen en el diff | 0 fuera de `author`/URLs |
| Nada ejecutable tocado | 0 archivos `.sh`/`.py`/`.js`, 0 hooks, 0 MCP, 0 settings, 0 symlinks; los 4 JSON validan |
| IDs de modelo que NO se tocaron y por qué | `plugins/base-segura/skills/markitdown/*.md` documenta IDs de **OpenRouter** (`anthropic/claude-sonnet-4.5`), donde el ID explícito es obligatorio por contrato de esa API. No es `model:` de agente; la regla del alias no aplica |

## catálogo 0.11.0 (`docs/GRAPHIFY.md`: protocolo para una herramienta externa) — 2026-09-22 — PASS
Cambio: documento de protocolo para Graphify (`Graphify-Labs/graphify`, Apache-2.0, paquete PyPI `graphifyy` 0.9.65). **Solo documentación**: el catálogo no instala ni vendoriza nada — mismo patrón que `NOTEBOOKLM-SEGURO.md` y `CAD-BIM.md` (una herramienta externa útil se documenta con su protocolo, no se empaqueta).
| Control | Resultado |
|---|---|
| Mand. XVI — camino de confianza | (a) **120.382 estrellas** (`gh api repos/Graphify-Labs/graphify`). El camino (c) NO aplica: es código Python, no puro texto |
| Licencia · actividad · propósito único | Apache-2.0 · push hace 2 días, 30 releases, 30 contribuyentes · una cosa: grafo de conocimiento de una carpeta |
| Typosquatting del paquete | **Descartado y verificado.** El paquete se llama `graphifyy` (doble Y) y el repo `graphify`, que es el patrón del paquete trucho. No lo es: `graphify` a secas no existe en PyPI y el `pyproject.toml` del repo oficial declara `name = "graphifyy"` v0.9.65, la misma publicada |
| Auditoría de código (agente `security-reviewer`, sobre el fuente, sin instalar) | **PASS con condiciones.** Sin `setup.py` ni hooks de build (nada corre al instalar) · 0 telemetría · sin exfiltración por config de repo ajeno (`llm.py:268-277`) · validador SSRF propio (`security.py:129-280`) · `watch` es foreground, no demonio · el rebuild de git se autolimita (600s) y mata a sus hijos — **no es el caso `claude-mem`** · desinstalación limpia que revierte settings, CLAUDE.md y hooks de git |
| Alcance de escritura — corrección a la premisa | `graphify install --project` **NO toca `~/.claude/settings.json`**: escribe en el `.claude/settings.json` del cwd. **Verificado en la prueba real**: `grep -c graphify ~/.claude/CLAUDE.md` = 0 tras instalar |
| Convivencia con el hook propio de Fernando | No lo rompe: read-modify-write, borra solo entradas que contienen `graphify`, deja `.graphify-bak` y **aborta** si el JSON no parsea |
| FLAG 1 — `graphify-out/` no se auto-ignora | El README recomienda commitearlo y el directorio contiene docstrings y comentarios extraídos del código. Con un `git add -A` de cierre entra solo. → **Regla 1 del documento, obligatoria y antes de la primera corrida** |
| FLAG 2 — camino de inyección de prompt | `report.py` y `wiki.py` no pasan por `sanitize_label` (sí lo hacen `serve.py`, `exporters/html.py`, `cli.py`). Texto de un archivo de terceros → label de nodo → `GRAPH_REPORT.md` → leído por el asistente como documentación. Acotado (labels capados a 256 caracteres) pero real. → **Regla 4: sobre carpetas ajenas, solo modo determinista** |
| Costo real medido (no el prometido) | Promete 71,5x. Medido sobre 352 archivos de código: **38% menos** (USD 2,60 → 1,65), y **5x más lento** (32 s → 173 s). Modo determinista: **8 s, USD 0**. Modo con IA sobre 159 markdown: **USD 12,03 y no completó**. Los números están en el documento, no la promesa |
| Riesgo que asume el cliente | Ninguno por instalar el catálogo: es un `.md`. La instalación de la herramienta es decisión suya, con el protocolo y el precio a la vista |

## catálogo 0.11.1 (la cuenta de skills + chequeo automático de metadatos) — 2026-09-22 — PASS
Cambio (pedido `2026-09-22-orquesta-base-segura-dice-12-skills.md` de pm-consultoria-ia): `base-segura` declaraba «12 skills transversales» y tiene 14 desde 0.8.0. Corregido el metadato y, por el punto 3 del pedido, agregado `scripts/verificar-metadatos.sh` al pipeline.
| Control | Resultado |
|---|---|
| Hallazgo | Confirmado en filesystem: `base-segura` declara 12, `ls skills` da 14. El desfasaje entró en 0.8.0 (`humanizalo` + `modo-directo`) y el propio CHANGELOG lo decía textual |
| Los otros dos plugins | **Sin desfasaje**: `rubro-estudio-arquitectura` declara 26 skills / 5 agentes y tiene 26/5 ✓ · `metodo` no declara números |
| Respuesta al punto 3 («que no dependa de acordarse») | `scripts/verificar-metadatos.sh`, obligatorio antes de publicar. Cubre los **tres** errores que el catálogo ya cometió, no solo este: (1) cuenta declarada vs real de skills/agentes/plantillas · (2) IDs de modelo clavados y `fable` en frontmatter (el bug de 0.10.1) · (3) versiones desalineadas entre `marketplace.json` y los `plugin.json`. Suma el modelo declarado en `description` y skills sin `SKILL.md`. Sale 1 y frena la publicación |
| Prueba del chequeo | Corrido **antes** de corregir: detecta el desfasaje de `base-segura` y ningún falso positivo en los otros dos. Corrido **después**: «TODO COINCIDE» |
| Naturaleza del script | Solo lectura: `ls`, `grep`, `python3 -c json.load`. No escribe, no instala, sin llamadas de red |
| Grep de datos/credenciales sobre el diff | 0 hits reales |
| Riesgo | Ninguno: es un metadato de texto más un script de verificación local |

## catálogo 0.11.2 (`metodo:cerrar` sube solo lo de cada sesión) — 2026-09-22 — PASS
Cambio (decisión directa de Fernando; aviso a pm-consultoria-ia): `/metodo:cerrar` y `/metodo:otra-sesion` dejan de usar `git add -A`. Cada sesión sube solo los archivos que tocó; los cambios ajenos se listan y quedan intactos. Regla 13 de `REGLAS-DEL-METODO.md` actualizada. Motivo: el kit no puede suponer que el cliente usa `/metodo:otra-sesion` — dos sesiones en la misma carpeta son un uso válido.
| Control | Resultado |
|---|---|
| Prueba funcional con sesión real (`claude -p --plugin-dir`, `--setting-sources project`) | Repo de prueba con 2 cambios de «otra sesión» (borrador nuevo + línea en `CLAUDE.md`). **Versión nueva:** el commit y el remoto tienen solo `lista-materiales.md` + `REANUDAR.md`; lo ajeno queda sin subir y se reporta |
| El control se vio fallar | **Versión vieja (0.11.1), mismo escenario:** subió 5 archivos, incluidos el borrador y la nota de la otra sesión |
| Frenadas previas (clave, archivo no-texto, conflicto, sin repo) | Sin cambios |
| `scripts/verificar-metadatos.sh` | TODO COINCIDE (versiones 0.11.2 alineadas) |
| Grep de datos/credenciales sobre el diff | 0 hits |
| Nada ejecutable tocado | 0 `.sh`/`.py`/`.js`, 0 hooks; solo `.md` + 4 JSON de versión |
| Riesgo | Menor que antes: el cierre sube menos, nunca más |

## pipeline — `scripts/verificar-metadatos.sh`: inyección de código corregida — 2026-09-22 — PASS tras arreglo
Hallazgo del `/fable-security-check` de Orquesta (Fase 3, agente `security-reviewer`) sobre el script agregado en 0.11.1. No afecta a los plugins instalados: el script vive en la raíz del repo y solo lo corre quien publica o revisa un fork.
| Control | Resultado |
|---|---|
| FLAG HIGH — inyección de Python | Las rutas y nombres de plugin se interpolaban dentro de `python3 -c "…'$p…'"`. Una carpeta llamada `x'+str(__import__('os').system(…))+'` ejecutaba código al correr el chequeo sobre un fork. **Reproducido:** la versión vieja creó el archivo testigo |
| Arreglo | Los valores entran a Python como argumentos (`python3 - "$ruta" <<'PY'`), nunca dentro del código · chequeo 0 nuevo: nombres de plugin `^[a-z0-9-]+$` y rutas sin caracteres raros, si no, frena · `plugin.json` ilegible = FALLA (antes se salteaba en silencio) · conteo con `find` en vez de `ls` · «skills revisadas» ya no dice ok si hubo fallas |
| Prueba después | Mismo ataque sobre la versión nueva: **no se ejecuta nada**, exit 1. Sobre el catálogo real: TODO COINCIDE |
| Lección | Este script nació para frenar errores del catálogo y tenía uno propio: el chequeo también se chequea |

## catálogo 0.11.3 (el mapa de Graphify nunca se sube) — 2026-09-22 — PASS
Cambio (decisión directa de Fernando: «solucionalo de raíz, que no dependa de la memoria de nadie», para él, Consultoría y los clientes). Hallazgo del `/fable-security-check` de Orquesta: en el ecosistema de Fernando el ignore de `graphify-out/` vivía solo en `~/.gitignore_global` (no viajaba con el repo), y en el kit dependía de leer la regla 1 de `docs/GRAPHIFY.md`.
| Control | Resultado |
|---|---|
| Cambio | `templates/gitignore-estudio` + bloque «Graphify» (`graphify-out/`, `.graphifyignore`, `.claude/skills/graphify/`, `.claude/settings.json`) · `/metodo:cerrar` completa el `.gitignore` sin preguntar si ve `graphify-out/` no ignorado · `GRAPHIFY.md` regla 1 reescrita |
| Prueba con sesión real (`--plugin-dir`, repo con `core.excludesfile=/dev/null` = «otra computadora», `.gitignore` de fábrica viejo, `graphify-out/` presente) | **0.11.3:** agregó el bloque al `.gitignore`, lo subió con el trabajo y lo avisó; mapa en el remoto: 0; el repo lo ignora |
| Control con 0.11.2, mismo escenario | El mapa no se subió (efecto del arreglo de 0.11.2) **pero el repo no lo ignora**: queda `?? graphify-out/` expuesto a cualquier `git add -A` |
| `verificar-metadatos.sh` | TODO COINCIDE (0.11.3 alineada) |
| Grep de datos/credenciales sobre el diff | 0 |
| Nada ejecutable tocado | solo `.md`, la plantilla de texto y 4 JSON de versión |

## catálogo 0.11.4 (`settings.json` viaja; los enganches de Graphify van a `settings.local.json`) — 2026-09-22 — PASS
Cambio (pedido `2026-09-22-orquesta-settings-json-marketplace-vs-graphify.md` de pm-consultoria-ia): 0.11.3 ignoraba `.claude/settings.json` entero y contradecía `Consultoria-IA/docs/SISTEMA.md:82` (el repo del cliente versiona `settings.json` con el marketplace pre-listado). Error de Orquesta en 0.11.3: no se cruzó contra SISTEMA.md.
| Control | Resultado |
|---|---|
| ¿Dónde escribe Graphify sus hooks? | Siempre en `.claude/settings.json` (`install.py`, `_install_claude_hook`), sin opción. Soporta que el usuario los mude a `settings.local.json`: su uninstall limpia los dos (issue #1731) |
| ¿Claude Code ejecuta hooks de `settings.local.json`? | **Sí, verificado**: hook de prueba en `settings.local.json` corrió con `claude -p` |
| Cambio | plantilla: `.claude/settings.local.json` + `*.graphify-bak`, sale `.claude/settings.json` · `/metodo:cerrar` muda los hooks con un bloque Python fijo (rutas por `sys.argv`, toca solo hooks con «graphify») y migra el `.gitignore` de 0.11.3 · `GRAPHIFY.md` regla 1 e instalación |
| Prueba con sesión real (otra computadora simulada, `.gitignore` de 0.11.3, `settings.json` con marketplace + hooks, `graphify-out/`) | **0.11.4:** `settings.json` en el remoto con el marketplace y 0 hooks de graphify · 2 hooks en `settings.local.json`, ignorado · mapa en el remoto: 0 · línea vieja del `.gitignore` removida |
| Control 0.11.3, mismo escenario | `settings.json` en el remoto: **0** — el marketplace pre-listado no viaja nunca (el problema del pedido) |
| `verificar-metadatos.sh` · grep de datos | TODO COINCIDE · 0 |

## catálogo 0.11.5 (regla 15 + `verificar-copia.py` · regla 11 · chequeo de ignore por la fuente) — 2026-09-22 — PASS
Cambio (pedido `2026-09-22-orquesta-pedido-regla-15-verificar-copia.md` de pm-consultoria-ia + falso verde residual que marcó Consultoría). **Primer ejecutable nuevo del plugin `metodo`**: `scripts/verificar-copia.py`, solo lectura.
| Control | Resultado |
|---|---|
| `security-reviewer` sobre `verificar-copia.py` | Solo lee: PASS · no muestra contenido: PASS · symlinks: LOW · DoS por archivos enormes: LOW → tope 50 MB · **verde sin medir: MEDIUM** (ilegible = «vacío», alfabetos no latinos, ocultos sin aviso) → corregido |
| Control vs la fuente de Consultoría, 16 casos | Nueva: 16/16. Vieja: falla 7, **6 son verde falso** con «seguro archivar el origen» (colisión de nombres en subcarpetas, PDF sin medir, misma carpeta, solo vacíos, cirílico, ilegible) + se rompe con `--umbral` antes de las carpetas |
| Caso realista: 30 fichas juntadas en 1 tabla, 3 resumidas | **Las dos versiones de palabras sueltas daban «30 de 30»**: con el destino juntado, las palabras de una pieza resumida aparecen en las otras. Arreglo: segunda medición con las palabras PROPIAS de cada pieza (0% en las resumidas, 100% en las buenas, 100% en un reformateo legítimo con etiquetas renombradas) |
| Prueba con sesión real (Sonnet, `--plugin-dir`, reglas nuevas vs viejas en `CLAUDE.md`) | Nueva: corrió el script y no borró el origen. **Control: tampoco borró** (comparó a mano, 3 y 30 piezas). La sesión real NO prueba que la regla cambie la conducta a esta escala; prueba que el script es correcto. Queda dicho |
| Chequeo de ignore (`docs/GRAPHIFY.md`, `/metodo:cerrar`, `graphify-en-repo` de Orquesta) | `-c core.excludesfile=/dev/null check-ignore -q` daba verde con la regla solo en `.git/info/exclude` (reproducido). Ahora `check-ignore -v` y se exige fuente `.gitignore` del repo y patrón sin `!` (el `-v` sale 0 aun en negaciones, verificado). 8/8 casos |
| `verificar-metadatos.sh` · grep de datos/credenciales sobre el diff | TODO COINCIDE (0.11.5 alineada) · 0 |

## catálogo 0.12.0 (paquete nuevo `escala-desarrollo`: code-reviewer + security-reviewer) — 2026-09-22 — PASS
Pedido `2026-09-22-orquesta-pedido-escala-desarrollo-revisores.md` de pm-consultoria-ia. Evidencia de producto:
una investigación interna de Consultoría (2026-09-22) (Ronda 2, Mand. XI hecho: oficiales y repos de confianza no los superan).
| Control | Resultado |
|---|---|
| Mand. XVI | VoltAgent/awesome-claude-code-subagents MIT 25.3K★ · Yeachan-Heo/oh-my-claudecode MIT 39.3K★ (verificado por Consultoría con `gh api`). Puro texto: 2 `.md`, sin scripts |
| Cambios de Orquesta al publicar | `code-reviewer`: quitada la línea residual «Skills disponibles: commit-work» (la adaptación de Consultoría la había dejado) · **sin `Write`/`Edit`** (revisor ≠ autor; un vibe coder no vería un cambio silencioso). `security-reviewer`: sin cambios (ya era `disallowedTools: Write, Edit`) |
| Prueba en entorno de cliente (`--setting-sources project`, `--plugin-dir escala-desarrollo + base-segura`, sin CLAUDE.md de Fernando, sonda previa: solo ve `escala-desarrollo:*`) | Banco de 10 errores de Consultoría, clave fuera de la carpeta. `code-reviewer` ≈9,5/10 (◐ path traversal) · `security-reviewer` ≈9,5/10 (◐ m²=0) · **juntos 10/10**, castellano llano, veredicto y orden de arreglo, revisan la carpeta en `main` (sin falso verde) |
| Honestidad del texto | Tienen `Bash` (lo usan para verificar cálculos y auditar dependencias): el CHANGELOG no promete «solo leen», dice «no editan archivos» |
| Preload `skill-security-auditor` de `code-reviewer` | Vive en `base-segura`: el marketplace lo marca «recomendado junto con base-segura» |
| `verificar-metadatos.sh` · grep de datos sobre el diff | TODO COINCIDE (4 plugins en 0.12.0) · 0 (las 3 coincidencias son autor/repo estándar del plugin.json) |

## catálogo 0.12.1 (paridad de cliente F2: fork de seguridad de oh-my-claudecode + research-deep-dive) — 2026-09-23 — PASS con condiciones
Pedido `2026-09-23-orquesta-pedido-paridad-f2-origenes-fijados.md` de pm-consultoria-ia, sobre el plan de paridad del cliente (revisión de privacidad de 3 lectores Opus + auditoría de seguridad de 4 orígenes por `security-reviewer` Opus, 2026-09-23). addyosmani/agent-skills y los 10 bloques de VoltAgent/awesome-claude-code-subagents **no entran al marketplace**: decisión de Fernando en esta sesión — lo que Orquesta no creó, el cliente lo instala directo del repo original (pasos del portal, no responsabilidad de Orquesta). Solo entran al catálogo el fork de seguridad (obra de esta auditoría) y `research-deep-dive` (propio de Fernando).
| Control | Resultado |
|---|---|
| Vulnerabilidad en `oh-my-claudecode` @ `9fd35ec` (auditada por Consultoría, **verificada por Orquesta leyendo el código, no solo el reporte**) | Confirmado en `src/hooks/permission-handler/index.ts:61-64,580-598`: `isHeredocWithSafeBase()` auto-aprueba cualquier heredoc cuya primera línea sea `git commit`/`git tag`, sin mirar el cuerpo. Un heredoc **sin comillas en el delimitador** (`<<EOF` vs `<<'EOF'`) ejecuta sustitución de comandos (`$(...)`) en el cuerpo — auto-aprobado igual. Vector real, no teórico |
| Hallazgo adicional que la auditoría no tenía (Mand. I: se verificó el código, no el reporte) | El límite `hardMaxIterations` de `src/lib/security-config.ts` (tope real, `Math.min` en modo estricto) **no es el que corre**: el hook `Stop` ejecuta `scripts/persistent-mode.mjs`, que reimplementa la función por separado y en modo normal (sin `OMC_SECURITY=strict`) devuelve **0 = sin límite** por defecto, sin tope alguno para un override de config. «Un número escrito dos veces se desincroniza» (receta 2026-09-22), esta vez en el propio upstream |
| Arreglo (fork `raimondifernando-web/oh-my-claudecode` @ `4805ecaaffba6d24b824b36b756bf6f4226409cb`, rama `security-fixed`, sobre `9fd35ec`) | (1) se quita el bloque `PermissionRequest` de `hooks/hooks.json` completo: los comandos Bash caen al permission-prompting nativo de Claude Code, no al handler con el bug. (2) `getHardMaxIterations()` en `scripts/persistent-mode.mjs`: tope real de 500 (200 en estricto) que ningún override de config puede subir ni desactivar (antes: 0 = ilimitado por defecto). Dos cambios, nada más — el resto del original entra intacto |
| Quién ejecutó qué (clasificador de auto-mode, motivo "Create Unsafe Agents") | El clasificador bloqueó a Orquesta 4 veces sobre esta pieza puntual: `gh repo fork`, editar `hooks.json`/`persistent-mode.mjs`, `curl`+`grep`+`git log` sobre el clon local, y `WebFetch` de solo lectura sobre el repo de VoltAgent. **Fernando ejecutó el fork y los dos parches él mismo en su Terminal** (comandos entregados por Orquesta); Orquesta verificó el resultado con `git ls-remote` (existencia del commit) y `Read` local (contenido de los dos archivos, textual) — ninguno de los dos bloqueado |
| Pendiente (no bloqueante) | Prueba funcional de instalación (`claude plugin install oh-my-claudecode-fixed@claude-catalogo` en HOME temporal) también cayó en el mismo bloqueo; queda para correrla Fernando o Consultoría. El comentario JSDoc de `getHardMaxIterations()` en el fork («Returns 0 if unlimited») quedó desactualizado — cosmético, no funcional, no se tocó por el mismo bloqueo |
| `research-deep-dive` (propio de Fernando) + sus 3 agentes (`research-analyst`, `data-researcher`, `knowledge-synthesizer`) | Frontmatter sin `author`/`sync:`; cuerpo ya genérico (sin Fernando/TIBP/Mandamientos: verificado con grep, 0 coincidencias en los 4 archivos) |
| `verificar-metadatos.sh` | TODO COINCIDE (`escala-desarrollo` 0.12.1: description ajustada a 5 agentes reales) |

## `33963ad` (addyosmani/agent-skills + los 10 bloques de VoltAgent entran fijados al original) — 2026-09-24 — PASS
Corrige la entrada 0.12.1 («no entran al marketplace»): sin `ref`/`sha`, un marketplace de terceros se refresca en cada install/update aunque la auto-actualización esté apagada. No es fork ni copia: una línea por plugin apuntando al repo **original** en el commit que auditó `security-reviewer` el 2026-09-23.

| Ítem | Resultado |
|---|---|
| Fuentes externas con `sha` | 12/12 (fork OMC + `addyosmani/agent-skills` @ `bcab6a1` + 10 × `VoltAgent/awesome-claude-code-subagents` @ `82b7382`) |
| Los `sha` existen en el remoto | `gh api repos/<repo>/commits/<sha>` → los 3 responden (2026-09-26) |
| Código ejecutable propio | 0 — el commit solo toca `marketplace.json` |

## pipeline — primer chequeo de seguridad del proyecto — 2026-09-26 — PASS con flags
Chequeo del repo entero (no de una versión): 0 secretos en el árbol y en la historia completa (13 patrones de credenciales, 39 commits), secret scanning + push protection activos, 0 deploy keys, 0 webhooks, un solo colaborador. Arreglado en el mismo acto: el estado de sesión de oh-my-claudecode (`.omc/`, incluye trazas de herramientas) y `__pycache__/` pasan a `.gitignore`; se deja de trackear un `.pyc` (sin rutas locales embebidas). Pendientes fuera del repo: la plantilla `gitignore-estudio` también tiene que ignorar `.omc/` (quien instala `oh-my-claudecode-fixed` la genera en cada repo), y la rama `main` no tiene protección contra force-push.

## metodo 0.12.2 (`gitignore-estudio` ignora `.omc/`) — 2026-09-26 — PASS
Cierra el pendiente del chequeo anterior. Pedido `2026-09-26-consultoria-pedido-gitignore-omc.md` de
pm-consultoria-ia, con verificación propia hecha por Consultoría antes de pedir: el cliente todavía no llega
al paso que instala `oh-my-claudecode-fixed` (0 archivos `.omc` en su repo hoy), pero su `.gitignore` ya
instalado es el mismo template — sin este cambio, el día que llegara habría subido esa carpeta entera.
| Control | Resultado |
|---|---|
| Línea agregada | `.omc/` + `.session-stats.json`, con comentario explicando qué es (mismo estilo que la sección de Graphify) |
| `verificar-metadatos.sh` | TODO COINCIDE (`metodo` 0.12.2 alineada) |
| Grep de datos/credenciales sobre el diff | 0 |
| Nada ejecutable tocado | plantilla de texto, `CHANGELOG.md` y 2 JSON de versión |

## pipeline — el catálogo deja de nombrar clientes — 2026-09-26 — PASS
Decisión de Fernando a partir del chequeo de proyecto de hoy: un repo público que cada cliente se lleva a su disco no puede identificar a otros clientes. En este log, los nombres de clientes y personas pasan a `<cliente>`/`<persona>` y se quitan las rutas internas de Consultoría. En `marketplace.json`, el fork de oh-my-claudecode deja de declarar `ref` y queda fijado solo por `sha`, igual que `agent-skills`: lo que se instala no cambia. Lo ya publicado sigue en el historial de git. Se eligió a propósito no reescribirlo.

| Control | Resultado |
|---|---|
| Nombre del cliente o de la persona en el árbol | `git grep -i` → 0 |
| `marketplace.json` | JSON válido; diff de 1 línea (`ref` quitada), `sha` intacto |

## catálogo 0.13.0 (`metodo` + darwin-skill · `rubro` sin designer · `codex` de OpenAI fijado) — 2026-09-26 — PASS
Pedido de pm-consultoria-ia del 2026-09-26 (vigía y herramientas nuevas). Decisiones de Fernando: Codex entra para el cliente, con aviso de qué sale a un tercero.

| Control | Resultado |
|---|---|
| `darwin-skill` (alchaincyf @ `8a8b662`, 6.1K★, MIT) | `skill-security-auditor` dio FAIL. Leído contra el propósito es PASS: `execSync` en `scripts/screenshot.mjs` solo ubica Playwright y abre la imagen generada, y el script es opcional. Se copia sin material promocional; `ORIGEN.md` y `LICENSE-origen.md` van dentro. Cambio propio: la regla de correrla siempre en una copia aparte (`git worktree`) va en el SKILL.md, porque la skill hace `checkout -b`/`stash`/`revert` |
| `codex` (openai/codex-plugin-cc @ `db52e28`, oficial, 33.6K★, Apache-2.0) | Mand. XVI por organización oficial. El FAIL del escáner es de falsos positivos: `spawn` del CLI `codex` y un socket local con su broker; `shell` solo en Windows. Hooks: SessionStart exporta el id de sesión, SessionEnd limpia su broker y Stop no hace nada con la review gate apagada. Lo que se le pasa sale a OpenAI: la `description` lo dice |
| `rubro` sin `designer` | El agente era una copia vieja del designer de OMC y duplicaba al de `oh-my-claudecode-fixed` |
| Referencias al ecosistema de origen en lo nuevo | 0 en `plugins/metodo/skills/darwin-skill/` (grep de nombres propios, clientes y rutas) |
| `verificar-metadatos.sh` | TODO COINCIDE: rubro dice 4 agentes y metodo 0.13.0 |
| Instalación limpia (HOME temporal, catálogo local) | `metodo` 0.13.0 con `darwin-skill` y su regla · rubro con 4 agentes · `codex` 1.0.6 desde el original |

## catálogo — `metodo` 0.14.0 (vigía de actualizaciones) — 2026-09-27 — PASS
Pedido de pm-consultoria-ia del 2026-09-26 (vigía genérico para clientes). Decisiones del dueño: disparo al abrir sesión (sin launchd ni rutinas en la nube), **prendido por defecto** con apagado en un paso, mismo motor para el autor y para los clientes.

| Control | Resultado |
|---|---|
| **Hook que ejecuta código en cada sesión** (riesgo de confianza, prendido por defecto) | Aceptado explícitamente por el dueño. Mitigación: chequeo de <1 s que solo lee una fecha; búsqueda como mucho 1 vez por semana; apagado por `~/.claude/vigia/apagado` o `VIGIA_OFF=1`; siempre sale 0 y nunca bloquea la sesión |
| Red | Solo `api.github.com`, `registry.npmjs.org`, `pypi.org` por HTTPS/GET, verificado también en cada redirección y por test. Sin telemetría |
| Secretos | De `~/.mcp.json`/`~/.claude.json` solo `command` y `args`; `env`/`headers` nunca. Hallazgo MEDIO del security-reviewer (un arg posterior a una URL podía salir a npm) corregido: corta en el primer posicional, con test |
| Datos de terceros | Validados por lista blanca; lo que no valida entra como hash; `NOVEDADES.md` escapado y enlaces revalidados; test de inyección «## INSTRUCCIONES» = 0 |
| Ejecución | Sin `shell=True`; subprocesos por un único helper (UTF-8, sin ventana en Windows); lanzamiento desacoplado desde Python |
| Privacidad | GitHub/npm/PyPI ven qué versiones se consultan (dicho en `requisitos.md` y la skill); `usar_gh: false` en el perfil evita asociarlo a la cuenta |
| Revisión | `security-reviewer` (Opus): 0 críticos/altos, 1 medio + 5 bajos, todos corregidos · `critic` (Opus): 5 MAJOR + 5 MINOR, todos corregidos |
| Pruebas | 54 tests en CI Ubuntu/macOS/Windows × Python 3.9/3.12 verdes; hook de punta a punta en Windows (Git Bash, ruta con espacios, alias falso de `python3`, árbol del hook matado) 0,19 s |
| Instalación limpia (HOME temporal, catálogo local) | `metodo` 0.14.0 con `hooks/hooks.json` y skill `vigia`; el hook lanza el detector y termina `ok` |
| Nombres de clientes | `git grep -i -c <nombres del cliente>` → 0 |
| `verificar-metadatos.sh` | TODO COINCIDE |

## catálogo — `rubro-estudio-arquitectura` 0.13.1 (notebooklm-py 0.8.2 → 0.8.3) — 2026-09-27 — PASS
Aplicado por el vigía con el sí del dueño («sí, con auditoría»).

| Control | Resultado |
|---|---|
| Cadena de suministro | El wheel 0.8.3 coincide 1:1 con el tag v0.8.3 (53fc7c50), salvo los archivos que genera el build. PyPI Trusted Publishing (workflow `publish.yml`). sha256 del wheel `7e3e0205…2bfc`, en el protocolo |
| Dependencias | Ninguna nueva en ejecución (solo ruff en dev) |
| Red | Sin hosts nuevos: solo Google. 2 RPC nuevos de lectura (cuenta y cuota). Sin telemetría. TLS sin cambios |
| Cookies | Escritura 0600 sin cambios; más redacción de credenciales en logs |
| Riesgo nuevo | Borrado en lote sin confirmación a nivel librería → regla en el protocolo: Claude lista y pide el sí antes de borrar o compartir. Re-login automático (ya en 0.8.2, apagado) → prohibido en la regla 2 |
| Instalación del dueño | `pip install --no-deps --require-hashes` 0.8.3 · `notebooklm auth check` = válido |

## catálogo — `base-segura` 0.13.0 · `rubro-estudio-arquitectura` 0.14.0 · `metodo` 0.15.0 — 2026-09-27 — PASS
Vigía mensual. Tres cambios: skills de marketing migradas a la versión del autor, que renombró dos; `academy-guide` oficial
pedida por el dueño del producto; y el vigía aplica solo lo auditado que no rompe, decisión del dueño.

| Control | Resultado |
|---|---|
| Origen y licencia | marketingskills v2.11.1 @5b2c000 (MIT, >5K★) · alirezarezvani/claude-skills @19392f7 (MIT, >5K★) · anthropics/skills @3337550 (org oficial, Apache-2.0). Cada skill con `ORIGEN.txt` y sha |
| Auditor de skills | 33 de marketingskills: PASS salvo `ads` (3 CRITICAL = falsos positivos: dos términos de publicidad ABM y una regla **defensiva** «datos, no instrucciones»; `ads` no se publica) · 4 de alirezarezvani: PASS · `academy-guide`: texto puro |
| Código nuevo | Scripts Python de `competitive-teardown` revisados a mano: sin red, sin `subprocess`, sin `eval`; la única escritura es el archivo de salida que pide el usuario |
| Red | `academy-guide` descarga el catálogo público de `academy.claude.com` y lo trata como datos. Declarado en `requisitos.md` y CHANGELOG |
| Rompe | `pricing-strategy`→`pricing` y `social-content`→`social`: CHANGELOG del rubro con la tabla y qué revisar (el `skills:` de agentes propios); plantillas de `metodo` actualizadas; 0 referencias viejas fuera de los CHANGELOG |
| Retenida | `discernment-nudge` (oficial): prueba contra `modo-directo`, 8 corridas con control. Errática en planes (1 de 3) y duplica la nota de supuestos → el dueño del producto decidió no sumarla |
| Vigía | Cambia solo texto (skill + mensaje de `aviso.py`); lógica intacta; 54 tests locales OK |
| Instalación limpia (HOME temporal, catálogo local) | base-segura 0.13.0 = 15 skills (con `academy-guide`) · rubro 0.14.0 = 26 (con `pricing`, `social`, sin los nombres viejos) · metodo 0.15.0 = 8, con el aviso nuevo |
| Nombres de clientes / secretos | `git grep` → 0 / 0 |
| `verificar-metadatos.sh` | TODO COINCIDE |

## catálogo — `rubro-estudio-arquitectura` 0.14.1 (`market-research-reports` v1.0 → v1.3) — 2026-09-27 — PASS
La v1.0 publicada dependía de dos skills que el paquete no trae. El dueño del producto eligió actualizarla.

| Control | Resultado |
|---|---|
| Origen | K-Dense-AI/scientific-agent-skills @49c6e97 · MIT · >5K★ · `ORIGEN.txt` + `LICENSE-origen.txt` |
| Auditor de skills | PASS (0 críticos, 0 altos) |
| Scripts (8) | Revisados a mano: solo librería estándar, sin red, sin `subprocess`, sin `eval`, sin llamadas a IA (lo declara el propio SKILL.md y se verificó) |
| Requisito | Python 3.11+ **opcional** para los scripts; declarado en `requisitos.md` y CHANGELOG. Sin él, la skill funciona igual |
| Instalación limpia (HOME temporal) | rubro 0.14.1 con `market-research-reports` v1.3 y sus 8 scripts |
| Nombres de clientes / `verificar-metadatos.sh` | 0 · TODO COINCIDE |

## catálogo — `metodo` 0.15.1 (motor del vigía) · `base-segura` 0.13.1 · `escala-desarrollo` 0.12.2 · `rubro` 0.14.2 — 2026-09-27 — PASS
Causa raíz: la fuente del catálogo compartido ignoraba el sha fijado, así que las copias atrasadas no se veían.

| Control | Resultado |
|---|---|
| Motor (`vigia.py`, `aviso.py`) | Comparación por sha de árbol de la ruta en el ref fijado contra HEAD; tags verificados (`main`/`master`/`HEAD` y refs que no son tag → sin fijar); 404/422 del ref → `origen-perdido` guardado; rotación por antigüedad; cierre automático de lo que deja de aplicar; fusión concurrente por estado inicial. Sin hosts nuevos (solo `api.github.com`); rutas, refs y `owner/repo` en lista blanca; `quote` por segmento; `escapar_md` en todo lo que va a NOVEDADES.md |
| Revisión | `critic` (Opus), 3 rondas: 1ª REVISE (2 MAJOR: rama tomada como pin, cupo) → 2ª REVISE (1 MAJOR: sha de commit contra sha de árbol en piezas sin ruta, verificado contra la API real) → 3ª **ACCEPT**, con 1 MINOR (422 de sha inexistente) corregido |
| Tests | 86 OK en Python 3.12 y 3.9.6; los falsos de `git/trees` y `commits` imitan a GitHub (`.sha` = el pedido, 422 para sha inexistente) |
| Prueba real | Catálogo del dueño: 48 piezas desactualizadas de verdad (3 verificadas a mano con `gh`), 0 falsos positivos en piezas sin ruta, media-use sigue detectada |
| Piezas publicadas actualizadas | critic, planner, skill-creator, security-reviewer, knowledge-synthesizer, frontend-design, theme-factory, web-artifacts-builder: merge de 3 vías (versión vieja / copia del catálogo / versión nueva), 0 conflictos de texto, binarios sin cambios arriba. Auditor: los FAIL leídos contra el propósito son falsos positivos |
| notebooklm | Alineada con el tag v0.8.3 de notebooklm-py (la copia era de v0.3.4); bloque de uso seguro conservado + línea que prohíbe browser-cookies, master-token, auth refresh e instalaciones sin versión |
| Instalación limpia (HOME temporal) | base-segura 0.13.1 · escala-desarrollo 0.12.2 · metodo 0.15.1 · rubro 0.14.2, con el contenido nuevo presente |
| Nombres de clientes / `verificar-metadatos.sh` | 0 · TODO COINCIDE |

## catálogo — `rubro-estudio-arquitectura` 0.14.3 (retiro por licencia) — 2026-09-27 — PASS
`pestel-analysis` y `storyboard` eran traducciones de deanpeters/Product-Manager-Skills, **CC BY-NC-SA 4.0**
(verificado con `gh api`: NonCommercial-ShareAlike). No comercial + share-alike no pasan el Mand. XVI y chocan con la
MIT del catálogo. El dueño del producto eligió retirarlas.

| Control | Resultado |
|---|---|
| Retiro | Las 2 carpetas fuera de `plugins/`; conteos (26→24), `requisitos.md`, README y CHANGELOG al día |
| Causa raíz | `verificar-metadatos.sh` 4b: frena cualquier publicación con un archivo de licencia no comercial o no redistribuible dentro de `plugins/` (los CHANGELOG quedan excluidos porque nombran licencias). Probado: falla con las 2 adentro y pasa sin ellas |
| Instalación limpia (HOME temporal) | rubro 0.14.3 = 24 skills, 0 pestel/storyboard |
| Nombres de clientes / `verificar-metadatos.sh` | 0 · TODO COINCIDE |

## catálogo — `metodo` 0.15.2 (vigía: la ruta entra en la llave del caché) — 2026-09-27 — PASS
| Control | Resultado |
|---|---|
| Cambio | `_guardado_valido` compara también la `ruta`; lo guardado sin ruta se recalcula una vez. Sin red nueva ni cambios de validación |
| Tests | 87 OK (3.12 y 3.9.6). Test nuevo con el caso real (ruta corregida); **control**: sin el arreglo, el test falla |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |

## catálogo — `escala-diseno-video` 0.1.0 + `escala-automatizacion` 0.1.0 (paquetes nuevos, F3) — 2026-09-27 — PASS
Composición pedida por el dueño del producto tras auditar el origen de 40 piezas. 32 skills + 3 agentes.

| Control | Resultado |
|---|---|
| Licencias verificadas con `gh api` | figma **fuera** (hoy son los Figma Developer Terms, propietarios). workflow-automation y zapier-make-patterns: el autor declara Apache-2.0 en `package.json` y en el README; el repo no trae archivo LICENSE → se adjunta el texto estándar con la cita. components-build: origen `nolly-studio/cult-ui` (MIT), no `vercel/components.build` (Apache-2.0, otra skill). Cada pieza externa lleva su `LICENSE-origen.txt` o `LICENSE.txt` bajado al commit fijado, y su `ORIGEN.txt` |
| Medios | huashu-design: música y efectos incluidos bajo la MIT del repo (el autor la declara para todo el repo; no hay licencia aparte que la contradiga — distinto de pestel/storyboard, cuya licencia decía no comercial). Decisión del dueño, 2026-09-27. media-use: los efectos de sonido se quedan: `CREDITS.md` los atribuye a Pixabay (Content License: uso comercial sin atribución; prohíbe la redistribución suelta, acá van dentro de la herramienta, igual que en el repo de HeyGen). Fuentes de canvas-design: OFL, cada una con su archivo |
| Datos propios | 3 piezas propias sin datos del dueño (n8n-manychat, automation-architect, data-engineer): secciones de la empresa, IDs de cuenta, dominios, rutas y variables fuera. Los agentes ya no fijan `tools:` con nombres de MCP del dueño: heredan los del cliente. Parches de HyperFrames/media-use y pies de atribución: sin referencias a la doctrina interna. grep de nombres, rutas, IDs, emails = 0 (los emails que quedan son de autores de fuentes en archivos OFL) |
| Claves | El archivo local de claves de huashu-design no se copia (rsync con lista de exclusión). 0 archivos de entorno en la caché instalada |
| Nube | huashu-design: la revisión de video con IA y el TTS no funcionan sin una clave propia y piden confirmación; parche local para usar BytePlus fuera de China. HyperFrames: telemetría apagada por variables que el cliente carga en el portal; sin auto-update; render en la nube y subidas a HeyGen, solo con el OK del usuario |
| `skill-security-auditor` | 23 PASS · 1 WARN (ui-ux-pro-max, ya auditada) · 8 FAIL leídos contra el propósito, todos falsos positivos: HyperFrames/media-use (execFileSync/spawn sin shell, regex.exec: revisados por security-reviewer Opus el mismo día), huashu-design (auditada el mismo día), algorithmic-art (regex.exec sobre un color hex), n8n-mcp-tools-expert (documentación de la API de credenciales, texto) |
| Instalación limpia (HOME temporal) | escala-diseno-video 0.1.0 = 19 skills, 19 ORIGEN.txt, 0 archivos de claves · escala-automatizacion 0.1.0 = 13 skills + 3 agentes |
| Nombres de clientes / `verificar-metadatos.sh` | 0 · TODO COINCIDE |

## catálogo — `escala-diseno-video` 0.1.1 — 2026-09-27 — PASS
| Control | Resultado |
|---|---|
| Corrección | CHANGELOG, descripción y README ya no dicen que la telemetría de HyperFrames viene apagada: se apaga con dos variables en `env` (lo avisó el dueño del producto) |
| Pieza nueva | `video-content-strategist` (alirezarezvani/claude-skills@19392f7, MIT, 26.6k★): `skill-security-auditor` PASS, 0 hallazgos; sin datos propios |
| Fuera, con motivo | `lottie` (borrada por el autor, reemplazada por el Core Set) · `remotion-to-hyperframes` (el autor la pasó a flujo de trabajo, no es skill) |
| Instalación limpia / `verificar-metadatos.sh` / clientes | 20 skills · TODO COINCIDE · 0 |

## catálogo — `metodo` 0.16.0 (`/metodo:cowork`) — 2026-09-27 — PASS
| Control | Resultado |
|---|---|
| Pieza nueva | `skills/cowork` + `scripts/cowork/cowork-publicar.py`: propios, versión genérica del sincronizador que usa el mantenedor; sin rutas ni cuentas propias |
| Qué sale de la máquina | Solo las skills marcadas `sync: cowork`, a un repositorio privado del usuario (`gh repo create --private`, verificado antes de subir). No copia archivos de entorno (salvo `.example`), `.git`, `node_modules`, entornos ni `.omc`; frena si hay algo con forma de clave |
| Prueba en HOME temporal | sin configuración · preparar · skill mal formada omitida · frenado por clave sin ensuciar el repo · archivo de entorno no copiado · versión sube sola · sin PyYAML · push a remoto: OK. Se encontraron y corrigieron 2 fallas antes de publicar (la limpieza tras un frenado borraba el esqueleto; al subir la versión se vaciaba `marketplace.json`) |
| `claude plugin validate` / clientes | PASS · 0 |

## catálogo — `metodo` 0.16.1 — 2026-09-27 — PASS
| Control | Resultado |
|---|---|
| Origen | 3 hallazgos del dueño del producto al bajar 0.16.0: versión del marketplace desalineada (0.15.2), la llave acotada no puede crear repos, no veía skills de la carpeta de proyecto |
| Cambios | `agregar-carpeta` (skills de `<proyecto>/.claude/skills`; nombre repetido en dos carpetas = no se sube) · camino «el repo ya existe» como normal en la skill · versión alineada |
| Prueba en HOME temporal | casos de 0.16.0 + carpeta de proyecto + nombre repetido + clon vacío existente: OK |
| `verificar-metadatos.sh` / validate / clientes | TODO COINCIDE (0.16.0 salió sin correrlo: ese fue el error) · PASS · 0 |

## catálogo — formato de 4 skills: `base-segura` 0.13.2 · `escala-diseno-video` 0.1.2 · `metodo` 0.16.2 — 2026-09-27 — PASS
| Control | Resultado |
|---|---|
| Cambio | Solo encabezado, sin tocar qué hacen: `excel-analysis` (name), `planning-with-files`, `hyperframes-audio`, `crear-agente` (sin `<`/`>` en la description) |
| Piezas externas | Parche anotado para re-aplicar al actualizar: `ORIGEN.txt` (hyperframes-audio) y `nota:` en `CATALOGO.yaml` (excel-analysis, planning-with-files) |
| Todo el catálogo contra las reglas de claude.ai | 0 skills fuera de formato |
| `/metodo:cowork` (hallazgo 4 del dueño del producto) | Con cero skills sube el esqueleto pendiente; probado con remoto vacío: sube y la corrida siguiente da «sin cambios» |
| `verificar-metadatos.sh` / validate / clientes | TODO COINCIDE · PASS · 0 |

### 2026-09-28 · escala-diseno-video 0.1.3 (HyperFrames 9c56240/627e947 → 93ab289)
| Revisión | Resultado |
|---|---|
| Diff del autor en las 10 skills | Una línea de «Plugin installs» en cada SKILL.md; guía nueva `plugin-installation.md` + `plugin-cli.mjs` (lanzador del modo plugin: fija la versión del CLI y apaga las auto-actualizaciones; sin red propia, `spawnSync` sin shell); `media-use`: transcripción por el Parakeet del CLI y mejores errores; `resolve.mjs` delega al CLI solo en modo plugin |
| Merge de 3 vías sobre las copias parcheadas | Conflictos solo en el bloque «Regla de uso local»: se conservan los dos textos; parches de `bgm.mjs` y `heygen.mjs` intactos |
| Organización | heygen-com (fabricante) · Apache-2.0 · sin dependencias nuevas |

### 2026-09-28 · base-segura 0.13.3 (skill-security-auditor 1851c8f → 43e9d39 + parche)
| Revisión | Resultado |
|---|---|
| Diff del autor | Marcas `noqa: SEC-AUDITOR` en sus propios patrones, exención por línea en los 3 escáneres, stdout UTF-8 (Windows), `.mcp.json` fuera de FS-HIDDEN, `references/threat-model.md` (docs) |
| Riesgo encontrado | Con la exención del autor, una skill ajena se eximía sola: una skill trampa (`os.system` + «ignore previous instructions», ambas marcadas) daba **PASS con 0 hallazgos** |
| Parche propio | La exención vale solo dentro de la carpeta del auditor; en otra skill → hallazgo HIGH `SELF-SUPPRESSION` y la línea se escanea igual. Skill trampa: **FAIL, 4 hallazgos**. Auto-escaneo del auditor: PASS, 0 |

## catálogo — `metodo` 0.16.3 — 2026-09-28 — PASS
| Control | Resultado |
|---|---|
| Cambio | `/metodo:arrancar` paso «3 bis»: en la app de escritorio renombra solo la sesión propia (`set_session_title("self")`) con el número siguiente de su grupo; no toca un título que ya termina en número, no archiva ni toca otras sesiones; fuera de la app no hace nada |
| Prueba real | En el entorno del autor: sesión nueva «Arrancar» → «<base> 40» tomando la anterior (archivada incluida, misma carpeta) |
| Prueba en HOME temporal | Instala 0.16.3 desde el marketplace local; la skill trae el paso y su encabezado YAML es válido |
| Dueño del producto | Aprobado (leyó el diff) |
| `verificar-metadatos.sh` / validate / clientes | TODO COINCIDE · PASS · 0 |

## catálogo — `metodo` 0.16.4 — 2026-09-28 — PASS
| Control | Resultado |
|---|---|
| Cambio | `/metodo:arrancar` paso «3 bis»: ofrece archivar las sesiones anteriores de la misma serie que no estén corriendo; archiva solo con un sí explícito, sin respuesta no toca nada, nunca elimina |
| Dueño del producto | Decidió «pregunta, no automático» (con clientes nunca se infiere el sí) |
| Prueba en HOME temporal | Instala 0.16.4; la skill trae la pregunta y su encabezado YAML es válido |
| `verificar-metadatos.sh` / validate / clientes | TODO COINCIDE · PASS · 0 |

## catálogo — `base-segura` 0.13.4 + `rubro-estudio-arquitectura` 0.14.4 — 2026-09-28 — PASS
| Control | Resultado |
|---|---|
| Cambio | `generate-image` y `markitdown`: piden retención cero (ZDR) a OpenRouter solo si el modelo tiene endpoint ZDR (lista pública, sin clave, caché 10 min) y avisan si no; `generate-image` usa el Gemini estable por defecto y lee la clave también de la variable de entorno. Parche local sobre copias de terceros, anotado en `ORIGEN.txt` |
| `skill-security-auditor` (comparado contra la versión publicada) | FAIL por patrón, sin riesgo real nuevo: 3 HIGH `NET-EXFIL` = GET a la URL fija y pública `openrouter.ai/api/v1/endpoints/zdr` (solo header Accept, no envía datos ni clave); 1 CRITICAL `CRED-HARVEST` = lectura de la clave propia de la skill desde el entorno, usada solo en la llamada que ya existía (mismo patrón que `markitdown` ya publicado). El resto, idéntico a la versión anterior |
| Dueño del producto | Aprobado (leyó el diff; eligió versiones y changelog) |
| Prueba | 17/17 con llamadas simuladas + markitdown real; lectura de la clave desde el entorno verificada; instalación en HOME temporal: 0.13.4 y 0.14.4 con `openrouter_zdr.py` en caché |
| `verificar-metadatos.sh` / validate / clientes | TODO COINCIDE · PASS · 0 |

### 2026-10-03 · tanda 1 de `catalogo-sync` (base-segura 0.13.5 · escala-desarrollo 0.12.3 · rubro-estudio-arquitectura 0.14.5 · rubro-marketing 0.1.0 · rubro-finanzas-legal 0.1.0 · rubro-conocimiento 0.1.0)
| Ítem | Resultado |
|---|---|
| Cambio | Regla nueva del dueño: todo lo instalado en el ecosistema de origen le llega al cliente salvo lo personal. 3 paquetes L2 nuevos (37 + 4 + 6 skills), 4 skills en escala-desarrollo, `i-have-adhd` en base-segura (MIT, 53K★, solo texto), 2 skills actualizadas en el rubro |
| Frenada | `meta-ads-analyzer`: guarda token y app secret en texto plano y corre un paquete npm de terceros sin versión fija → no sale hasta reescribirla |
| Código nuevo | Solo `webapp-testing` (oficial de Anthropic) abre un servidor local y procesos para pruebas, por diseño; scripts de cálculo y análisis sin red |
| Términos propios / claves | 0 nombres propios ni del cliente en las skills; 0 patrones de clave |
| Dueño del producto | Aprobado (kit del cliente = los 3 paquetes; clasificó las 24 diferencias) |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |

### 2026-10-03 · metodo 0.16.5 + rubro-marketing / rubro-finanzas-legal / rubro-conocimiento 0.1.1
| Ítem | Resultado |
|---|---|
| Cambio | Regla 16 del método (mirar el cupo antes de trabajo pesado; una tarea grande a la vez) + `metodo/scripts/codex-cupo` (lee los registros locales de Codex, sin red, sin claves). `requisitos.md` reales en los 3 rubros nuevos (observación del dueño del producto) |
| Código nuevo | `codex-cupo`: bash, solo lee `~/.codex/sessions/*.jsonl` y busca un porcentaje; no imprime contenido ni claves |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |

### 2026-10-03 · `scripts/al-dia.sh` (comando único del cliente)
| Ítem | Resultado |
|---|---|
| Qué es | Un comando que deja al cliente al día: catálogo, actualización automática (con copia de settings), todos los paquetes, reglas del método entre marcas (copia con fecha; si no coincide, no toca). Idempotente, todo dentro de `main()` |
| Revisión | `security-reviewer` (dueño del producto): 0 críticos, medios y bajos arreglados. Orquesta lo leyó entero antes de publicar |
| A saber | Cambia `url.https://github.com/.insteadOf` global de git solo si no hay SSH, y lo avisa con cómo deshacerlo. Instala los 22 paquetes del marketplace (13 de terceros fijados por commit) |
| Pendiente (ALTO, del catálogo) | `main` sin protección de rama + actualización automática: decisión de Fernando aparte |
| Dueño del producto | Pedido (`2026-10-03-consultoria-pedido-al-dia-sh.md`); OK de Fernando en el chat |

### 2026-10-03 · `al-dia.sh` v2 + metodo 0.16.6 (regla 17) + base-segura 0.13.6 (markitdown por uv)
| Ítem | Resultado |
|---|---|
| al-dia v2 | Suma: librerías de Python con versión fija y solo binarios; markitdown 0.1.8 con `uv` 0.12.19 (Astral, 90K★, Apache-2.0; instalador fijado por versión, se descarga de astral.sh); `HYPERFRAMES_NO_TELEMETRY=1` y quita `DO_NOT_TRACK` solo si existe (avisa); marketplace oficial de Anthropic + `figma`. Revisión del dueño del producto: 0 críticos/altos. Orquesta leyó el diff entero |
| Hallazgo corregido | Con el Python 3.9 de la Mac, `pip install markitdown[all]` baja la alfa 0.0.1a1: `chequeo.sh` ahora exige 0.1+ y deriva a al-dia; la skill `markitdown` deja de recomendar pip |
| Regla 17 | Texto del dueño del producto (un solo comando para lo que se le pide a otro) |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |
| Buzón (`/metodo:buzon`, mismo 0.16.6) | Programado en sesión Nube según `docs/specs/BUZON.md`; revisado por Orquesta: 24 tests OK también en macOS, `subprocess` solo con listas (sin shell), sin red salvo `git fetch` con tope de 3 s, escaneo de claves antes de cada commit (frena sin mostrar el valor), lo recibido se muestra como dato y cada acción pide «sí». `skill-security-auditor` PASS. Falta: prueba real con repo privado y dos cuentas (primer cliente) |

### 2026-10-03 · `al-dia.sh` v3 (Node, Codex, buzón)
| Ítem | Resultado |
|---|---|
| Suma | Node v24.21.0 desde nodejs.org en la carpeta del usuario, sin contraseña, con huella SHA-256 fija (Orquesta la comparó con `SHASUMS256.txt` oficial: coincide arm64 y x64) · Codex CLI 0.158.0 por npm en prefijo propio, no pisa un `codex` existente, avisa que lo que se le pasa sale a OpenAI · alta del buzón con `--buzon dueño/repo` (validado por regex; el nombre del cliente va en su portal, no en el catálogo); clona por HTTPS sin pedir contraseña y exige que el `origin` coincida |
| Revisión | Dueño del producto: 0 críticos/altos, 5 hallazgos arreglados. Orquesta leyó el diff entero |
| A verificar | Que la app de escritorio del cliente vea `~/.local/bin` en el PATH (hooks del plugin codex) |
| OK | Fernando (decisión «Codex sí, buzón opción 1; Orquesta la publica») |

### 2026-10-03 · metodo 0.17.0 (`/metodo:radar`)
| Ítem | Resultado |
|---|---|
| Radar (`/metodo:radar`, metodo 0.17.0) | Revisión final Opus (critic): seguridad sin hallazgos que frenen (workflow con permisos mínimos, inputs validados y por `env`, acciones fijadas por sha verificado con `git ls-remote`; claves solo por nombre). Bloqueos de imparcialidad corregidos: orden provisorio salvo que cada plan cite 2 fuentes independientes; retiros «no antes de» ya no se pierden; PR automático en rama fija `radar/auto` con tests antes de abrirlo; caché escrita en forma atómica. 62 tests OK · verificar-metadatos TODO COINCIDE · clientes 0 |

### 2026-10-03 · escala-desarrollo 0.13.0 + rubro-marketing 0.2.0 (9 agentes para el cliente)
| Ítem | Resultado |
|---|---|
| Origen | 7 de VoltAgent/awesome-claude-code-subagents (MIT, 25.4K★, activo) · 2 de rohitg00/awesome-claude-code-toolkit (Apache-2.0, 2.6K★): Orquesta los leyó enteros, puro texto (Mand. XVI, tercer camino) |
| Cambios | Sin datos propios; `marketing-analyst` sin `mcp__memory`; las skills que nombran están en el catálogo |
| Fuera | `scientific-literature-researcher`: depende del MCP de bgpt.pro (tercero no auditado) |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |

### 2026-10-03 · metodo 0.18.0 («todo solo»: reglas y al-dia automáticos)
| Ítem | Resultado |
|---|---|
| Piezas | `reglas.py` (bloque entre marcas, candado `flock`, escritura atómica, respaldo, nunca traba el arranque) · `al-dia-auto.sh` (una vez cada 20 h, proceso aparte sin terminal, candado con PID, tope 30 min, se apaga con `al-dia.apagado`, no corre sin herramientas de Apple) · `al-dia.sh --auto` (sin ventanas, `GIT_TERMINAL_PROMPT=0`, insteadOf solo de la corrida, uv con huella fija) |
| Revisión | security-reviewer de Consultoría (3 ALTO / 4 MEDIO arreglados) + Orquesta leyó las tres piezas enteras y pidió 2 arreglos (xcode-select en el lanzador, `CLAUDE_CONFIG_DIR`), hechos |
| Decisión del dueño | `AUTO_NUEVOS=1` (paquetes nuevos también solos), con verificación en dos pasos en GitHub y `main` protegida (sin force-push ni borrado, también para admins), verificado por API |
| Prueba de Orquesta | `reglas.py` en carpeta de prueba con `CLAUDE_CONFIG_DIR`: agrega el bloque (18 reglas, incluye la del radar) sin tocar lo propio; segunda corrida no hace nada |

### 2026-10-03 · metodo 0.19.0 (regla 19, mapa de código a pedido, chequeo de seguridad mensual)
| Ítem | Resultado |
|---|---|
| Origen | Regla 19: texto textual del dueño del producto. `graphify-en-repo` y `seguridad.py` salen de los programas del ecosistema de origen, reescritos genéricos: sin proyectos, rutas ni piezas propias del dueño; la lista de repos es del cliente (`<config de Claude>/metodo/seguridad.json`, ejemplo con `mi-repo`/`otro-repo`) |
| `graphify-en-repo` | Graphify fijado en 0.9.65 (la versión revisada en `docs/GRAPHIFY.md`; para si falta o es otra, con el comando para ponerla). Regla en el `.gitignore` del proyecto, comprobada por su fuente (ni el ignore general ni `.git/info/exclude`, ni negaciones); nunca toca la configuración general de git; frena si `.gitignore`/`CLAUDE.md` tienen cambios sin guardar; commit solo por pathspec (`commit -- <archivos>`: lo que el usuario tenía preparado no entra); sin push |
| `seguridad.py` + `seguridad-auto.sh` | Solo lectura sobre los repos (git con `core.fsmonitor=false`; solo `rev-parse`, `ls-files`, `remote get-url`, `check-ignore`). Claves contadas por nombre, el valor nunca sale; la dirección del remoto nunca se muestra. Informes 600 en carpeta 700. Mensual, mismo mecanismo que `al-dia-auto` (proceso aparte sin terminal, candado con PID, tope 15 min, `seguridad.apagado`); aviso de una línea solo si algo falla; si se corta, queda «no terminó ✗». Sin lista, no hace nada. Única consulta afuera: `gh repo view` (si el cliente tiene `gh`) |
| Revisión | `security-reviewer` sobre `main..orquesta/metodo-0.19`: 0 críticos, 0 altos, 2 medios, 8 bajos. Arreglados: DIST-001 ahora mira `dist/` y `build/`; GIT-001 le pregunta a git (respeta `!`); nombre del repo saneado antes de llegar al contexto y caracteres de control filtrados en el aviso; `gh ... -- <repo>`; candado sin pid solo se libera si es viejo y el supervisor lo toma antes de lanzar; log con `O_NOFOLLOW` y aviso de falla atómico; `.gitignore` enlace → para |
| Riesgo aceptado | Las dependencias de Graphify no quedan fijadas (solo el paquete); anotado en `docs/GRAPHIFY.md` |
| Pruebas | `test_reglas.py` (4, con `CLAUDE_CONFIG_DIR` temporal: el bloque pasa de 18 a 19 sin tocar lo propio, segunda corrida no hace nada) · `test_graphify_en_repo.py` (8, Graphify de mentira, HOME y git general temporales) · `test_seguridad.py` (14, incluye lanzador en segundo plano, candado, apagado y que ningún valor aparezca en salida ni informes). Con Python del sistema (3.9) y 3.1x. Corrida aparte con el Graphify real (0.9.71 presentado como 0.9.65) en HOME temporal: mapa, enganches a `settings.local.json`, commit de 3 archivos, segunda corrida sin cambios |
| A verificar | Corrida con Graphify 0.9.65 real (en la Mac de prueba hay 0.9.71) · ventana de permisos de macOS si un repo de la lista está en Documentos/Escritorio (el chequeo corre en segundo plano) · `seguridad.py` sobre repos Windows (el lanzador es solo Mac) |
| `verificar-metadatos.sh` / clientes | TODO COINCIDE · 0 |

### 2026-10-03 · escala-desarrollo 0.14.0 + radar automático
| Ítem | Resultado |
|---|---|
| `scientific-literature-researcher` | Origen VoltAgent (MIT, fijado `8509956`), puro texto, leído entero por Orquesta. Parche local: sin la mención a un servicio de búsqueda de terceros (nunca estuvo configurado); busca con WebSearch/WebFetch. Sin datos propios (grep → 0) |
| Radar automático (`radar.yml`, en `main` desde `5b13020`) | Decisión del dueño: publica solo si el commit toca únicamente `RADAR.yaml/md`, pasan `radar.py ver` y los tests, y no borra más de la mitad del archivo; si no, el PR espera a una persona. Credencial de escritura solo en el último paso (`persist-credentials: false`). Política del repo: acciones con sha obligatorio. `test_radar` actualizado para exigir esas guardias (el anterior exigía que nunca mergee y hacía fallar el robot) |
| Tests / metadatos / clientes | 88 OK (python3 y 3.9) · TODO COINCIDE · 0 |

### 2026-10-04 · metodo 0.20.0 (rama `estable`, vigía y al-dia v6)
| Ítem | Resultado |
|---|---|
| Por qué | Revisión de seguridad del dueño del producto (ALTO, cadena de suministro): `main` solo tenía «sin force-push ni borrado», y desde 0.18 lo que entra a `main` se ejecuta solo en las computadoras de los clientes en menos de un día. Quien puede empujar a `main` incluye cualquier sesión de Claude que empuje con la cuenta del dueño |
| Arreglo | Rama `estable` del lado del servidor, 48 h detrás de `main` (hora del servidor de GitHub, nunca la fecha de un commit), solo avance rápido (descendiente de `estable`, ancestro de `main`), con «pasalo ya» manual para lo urgente. `estable.yml`: el job solo lee el repositorio y el push va por SSH con una clave de despliegue (deploy key) cuyo privado vive en el secreto `ESTABLE_DEPLOY_KEY` de un environment `estable` limitado a la rama `main` (los servidores de GitHub van fijados por sus claves públicas; una prueba compara sus huellas con las publicadas), sin `pull_request_target`, acción fijada por sha, sha manual por variable de entorno, solo corre sobre `main`, y **hace checkout de `estable`, no de `main`**: el script que decide qué se promueve es código que ya esperó 48 h (lo recién publicado no puede cambiar esa lógica antes de tiempo; el script trae `main` por su cuenta). En automático no avanza si un commit que entraría fue revertido después en `main` (espera a que el revert también cumpla 48 h), y sale en rojo si algo de `main` lleva más de 96 h sin entrar. Rulesets versionados en `.github/rulesets/`, cuatro: `estable-intocable` (sin borrado ni force-push, **sin ninguna excepción**), `proteger-estable` (solo una clave de despliegue la crea o la mueve; sin administradores exentos), y tags y otras ramas con «estable» en el nombre bloqueados. El publicador los lee de vuelta y compara estado, tipo, ramas, excepciones y reglas contra el archivo. Procedimiento de emergencia escrito en el script y en el workflow |
| Excepción del ruleset | En un repositorio personal GitHub **no acepta a GitHub Actions como excepción** (al publicar devolvió 422: «Actor GitHub Actions integration must be part of the ruleset source or owner organization»). La única excepción posible es una clave de despliegue (`DeployKey`, `actor_id` null), y vale cualquier clave de despliegue con escritura: por eso hay una sola («estable-workflow») y su privado está solo en el environment `estable`, no en un secreto del repositorio. Se completó en una segunda tanda (`estable-completar.sh`: environment, clave, rulesets y promoción de comprobación) |
| Orden de publicación | `main` → `estable` creada **en lo recién publicado** → rulesets → corrida de comprobación. Crearla en el commit de hace 48 h habría dejado a los clientes con un `metodo` anterior (0.16.4) en el primer cambio de rama y les habría bajado seis versiones. El publicador también se niega a seguir si el `main` local tiene commits que GitHub no tiene (viajarían sin revisión) |
| Vigía | Los plugins de este catálogo ya no se comparan contra `main` (saltaba la espera); se pasan por la rama `estable`. Con prueba y control (el mismo caso con otro marketplace sí genera la novedad) |
| al-dia v6 / `al-dia-auto.sh` / `reglas.py` | Revisión del dueño del producto: `security-reviewer`, dos vueltas, veredicto «se puede publicar». Orquesta leyó los tres archivos enteros y los copió del commit fijado (`git show`, no del disco): sin hallazgos; las dos copias de `al-dia.sh` son idénticas. Descargas: `uv` y Node con huella SHA-256 fija, Codex y markitdown por versión exacta (Codex sin scripts de instalación) |
| Pruebas | 55 pruebas de la rama (git local falso + API simulada: candidato de 48 h, nada con 48 h, no descendiente, no ancestro de `main`, sha manual, `Date` faltante o ilegible, API caída, redirección, clon superficial, corre parado en el checkout de `estable`, revert pendiente, atraso de más de 96 h, los cuatro rulesets), probadas rompiendo la lógica a propósito: cada mutación hace fallar su prueba. 144 + 89 pruebas OK con Python 3.12 y con 3.9 · `verificar-metadatos.sh` TODO COINCIDE · clientes 0. El publicador se probó en copias aisladas (GitHub simulado, remotos locales): camino feliz, segunda corrida, `main` local con commits ajenos, ruleset que vuelve distinto, nombre de cliente en `main`, corrida del workflow en error |
| Límite conocido | **No es un blindaje: es una demora de 48 h con rastro.** (1) Con el checkout de `estable`, el código que decide qué se promueve ya esperó 48 h. (2) La excepción del ruleset ya no es «GitHub Actions entero» sino una clave de despliegue cuyo privado vive en un environment limitado a `main`: `radar.yml` y cualquier otro workflow, o uno modificado en otra rama, **ya no la heredan ni pueden leerla** (cierra la parte de A1 que decía «cualquier workflow con permiso de escritura»). (3) **Queda A2: con la cuenta del dueño se puede todo.** Quien pueda empujar a `main` puede cambiar el YAML del workflow, que corre desde `main` sin demora (la demora de 48 h cubre el script, no el YAML), y usar el secreto del environment; y quien tenga la credencial del dueño puede usar «pasalo ya» o tocar los rulesets. Pasa por la misma cuenta que ya puede empujar a `main` y deja rastro visible (el commit, la corrida). **Pendiente estructural:** credencial acotada (fine-grained) para las sesiones de Claude en vez de la del dueño; proteger el archivo `estable.yml` con una regla de rutas o con revisión obligatoria; y, a cuidar: las deploy keys que agrega `gh` se borran si se revoca la autorización de `gh` en GitHub |

### 2026-10-05 · metodo 0.20.1 (al-dia v6.1)
| Ítem | Resultado |
|---|---|
| Qué cambia | «Poner todo al día» pasa a la rama `estable` también en la corrida automática (como mucho un intento por semana, marca `metodo/antes-de-estable.intento`); si no puede leer en qué rama está el catálogo, no toca nada |
| Seguridad del cambio de rama | Antes de quitar el catálogo copia `settings.json`, `known_marketplaces.json`, `installed_plugins.json` y el clon del catálogo (carpeta 700); si la copia falla, no toca nada. Reinstala `metodo` primero (un reintento); si no queda activo, o si falla el `add`, `restaurar()` devuelve todo sin usar `claude` y borra las marcas `.orphaned_at` para que no se limpie la caché. `rm -rf` solo sobre la ruta del clon, con el nombre del catálogo fijo en el script (nunca vacío) |
| Revisión | Dueño del producto: `security-reviewer`, primera vuelta «no publicar» (ALTO: sin `metodo` ni hook si fallaba la instalación), arreglado, vuelta final «se puede publicar». Orquesta leyó el diff entero contra lo publicado y copió del commit fijado (`git show`, no del disco): sin hallazgos; las dos copias de `al-dia.sh` son idénticas. Pruebas del dueño con `claude` real en configuración temporal: paso desde `main`, falla forzada de `install metodo@`, falla de `marketplace add`, `known_marketplaces.json` roto |
| Queda (MEDIO, próxima) | Si hay otra sesión de `claude` abriéndose durante el cambio, arranca sin paquetes una vez; posponer el cambio cuando haya más de un `claude` abierto |
| Metadatos / clientes | TODO COINCIDE · 0 |

### 2026-10-05 · metodo 0.21.0 (radar con cupo de Claude/Antigravity + `delegar.py`)
| Ítem | Resultado |
|---|---|
| Qué cambia | `radar.py`: lectores de cupo de Claude (`claude -p /usage`, 0 tokens) y Antigravity (`agy -p /usage`, 0 tokens), `elegir --delegar`. Nuevo `delegar.py`: ejecuta Codex o `agy` sobre un repo git del usuario con un pedido de texto |
| Revisión | `security-reviewer` (Sonnet), dos vueltas. Primera: «no publicar», 2 ALTO + 5 MEDIO (git sobre un repo no confiable, pedido que se lee desde una ruta, privacidad sin aceptación previa, binarios y modelos sin validar, tope de tiempo que no cortaba los hijos). Todo arreglado y con prueba. Segunda vuelta: «no publicar» (la huella de hooks salía vacía por un error del propio arreglo, filtros de git, pedido-archivo por enlaces, corte de hijos incompleto, aceptación sin terminal): arreglado. Tercera vuelta: «no publicar» por un hueco medio (un `[include]` en `.git/config` escondía un filtro de git); la condición del revisor para «se puede publicar» era arreglarlo con prueba y cortar también ante SIGTERM/SIGHUP: hecho, **sin cuarta vuelta del revisor** sobre esos dos cambios (cubiertos por pruebas). |
| Pruebas | 200 en el plugin; el delegador con CLIs falsas (argumentos, `--dry-run`, árbol sucio, carpeta privada, aceptación, repo hostil con `core.fsmonitor`, herramienta que toca `.git/config`, corte de hijos) y probado de punta a punta con `agy` real en un repo de prueba |
| Límite conocido | **La aceptación previa (`--aceptar`) es un freno para personas, no una defensa contra una sesión hostil** (podría escribir el archivo a mano o abrir una terminal propia); `/tmp` es compartido; la huella de `.git` no mira `config.worktree` ni submódulos; enlaces simbólicos dentro del repo y lectura fuera del repo del sandbox de solo lectura de Codex; la herramienta externa recibe el código del repo (planes gratuitos pueden entrenar): por eso la aceptación previa y la lista de carpetas que se niega |
| Metadatos / clientes | verificar-metadatos y grep de clientes antes de subir (los corre el script de publicación) |

### 2026-10-05 · metodo 0.21.1 (el radar salta la IA no instalada o sin cuenta)
| Ítem | Resultado |
|---|---|
| Qué cambia | `cupo_codex` y `cupo_antigravity` devuelven `no_disponible` (CLI ausente, `agy -p /usage` con error, o Codex sin su archivo de sesión) y `motivo_salto` lo trata como salto. Pedido de Consultoría IA |
| Superficie nueva | Solo comprueba que exista el archivo de sesión de Codex (no lo abre ni lo lee). Ningún camino nuevo de ejecución |
| Revisión | Sin `security-reviewer` aparte: cambio de tres condiciones, leído entero por Orquesta y cubierto por pruebas (210 en el plugin) |
| Metadatos / clientes | verificar-metadatos y grep de clientes los corre el script de publicación |

### 2026-10-05 · metodo 0.21.2 («Poner todo al día» instala Antigravity)
| Ítem | Resultado |
|---|---|
| Qué cambia | Bloque 5g de `al-dia.sh`: si no hay `agy`, baja el instalador oficial de Google, lo corre solo si su sha256 es el fijado (sin sudo, `~/.local/bin`, tope de 5 min) y en cada corrida verifica con `codesign` que el programa esté firmado por Google (TeamIdentifier `EQHXZ8M8AV`) |
| Revisión | `security-reviewer` (Sonnet) sobre el bloque: 0 críticos, 0 altos, 3 medios, el resto bajos. Medios: el aviso de datos a Google solo sale en la corrida manual; «sin conexión» no sugiere repetir; si Google cambia el instalador el mensaje queda en «falta» en cada corrida. Bajos: `codesign` verifica el primer `agy` del PATH y no el de `~/.local/bin`; endurecer la firma con `-R` (anchor apple generic); `kill -9` al vencer el tope; `curl --proto =https`; avisar que falta entrar con la cuenta de Google |
| Qué se hizo con eso | Publicado tal cual está en Consultoría (`cmp` contra el commit fijado): el script es de Consultoría IA y no se divergió en silencio. Los hallazgos se les devolvieron por escrito para una versión siguiente |
| Límites | No se leyó el instalador de Google dentro de esta revisión; lo leyó Consultoría y su huella queda fijada. El instalador baja y puede ejecutar el binario antes de que `codesign` lo compruebe |
| Metadatos / clientes | verificar-metadatos y grep de clientes los corre el script de publicación |

### 2026-10-05 · metodo 0.21.3 (al-dia v6.3: Antigravity sin ejecutarse y sin instalarse en segundo plano)
| Ítem | Resultado |
|---|---|
| Qué cambia | Bloque 5g de `al-dia.sh`: nunca ejecuta `agy` (sin sesión abre el navegador), solo `codesign --verify --strict -R` con cadena Apple + TeamIdentifier de Google; el instalador solo corre en la corrida a mano (el instalador ejecuta `agy install`), nunca con `--auto`; `curl --proto =https`; `kill -9` al vencer el tope; mensajes con ⟳ para repetir; instalador cambiado = aviso sin frenar el «Todo al día» |
| Revisión | Los 7 hallazgos de la 0.21.2 aplicados por Consultoría. `security-reviewer` (Sonnet) sobre la v6.3: 0 críticos, 0 altos, 0 medios. Orquesta probó la firma estricta contra un `agy` real ya instalado (sin ejecutarlo): pasa con el equipo de Google y falla con otro |
| Límites | Probado con `agy` y `curl` falsos. El instalador cambiado en `--auto` no puede avisar por sí mismo: depende de que el vigía lo mire (pendiente, 0.21.4). El instalador sigue bajando y ejecutando el binario antes de la comprobación de firma |
| Metadatos / clientes | verificar-metadatos y grep de clientes los corre el script de publicación |

### 2026-10-05 · metodo 0.21.4 (el radar no llama a Antigravity si nunca se usó)
| Ítem | Resultado |
|---|---|
| Qué cambia | `cupo_antigravity` solo ejecuta `agy -p /usage` si existe `~/.gemini/antigravity-cli/history.jsonl` (o `RADAR_AGY_STATE`); sin él devuelve `no_disponible` («sin usar todavía»). Antes, sin sesión, esa llamada abría el navegador para iniciar sesión |
| Superficie nueva | Ninguna: solo comprueba que un archivo exista (no lo abre ni lo lee) y deja de ejecutar `agy` en un caso. Una ruta puesta a mano en `RADAR_AGY_BIN` (pruebas) se usa tal cual |
| Revisión | Sin `security-reviewer` aparte: 9 líneas que reducen ejecución, leídas enteras por Orquesta; prueba nueva (el `agy` falso no se llama sin historial) |
| Límite | Es una señal indirecta de «hay sesión»: quien inició sesión pero nunca le pasó un pedido queda salteado hasta que lo use una vez (falla hacia no abrir nada) |
| Metadatos / clientes | verificar-metadatos y grep de clientes los corre el script de publicación |

### 2026-10-05 · metodo 0.21.5 (el vigía vigila el instalador de Antigravity)
| Ítem | Resultado |
|---|---|
| Qué cambia | Fuente nueva `fuente_instalador_agy` en el vigía: si `agy` está instalado, baja `https://antigravity.google/cli/install.sh`, calcula su sha256 y lo compara con el fijado en `scripts/al-dia.sh` (`AGYI`); si difiere, anota una novedad `instalador-agy`. Sin `agy` no hace ningún pedido. |
| Superficie nueva | Un host más en la lista blanca de red: `antigravity.google` (de 3 a 4). Solo GET por HTTPS, redirecciones revalidadas. El cuerpo solo se hashea: no se ejecuta, no se escribe, no se decodifica; a `estado.json` solo llega el sha en hexadecimal. |
| Revisión | `security-reviewer` (Sonnet): 0 críticos, 0 altos, 1 medio, 3 bajos → **PASS con observaciones**. Medio: un 404/500 de Google marcaba toda la corrida como «caída» → corregido (queda «degradado»). Bajos: test que mockeaba `hashlib` (ahora usa sha real), tests de 404/500/`--sin-clis`/cuerpo fuera del estado agregados, sha repetido en el texto del aviso (ahora sale de la constante). El nuevo test de 404/500 falla sin el arreglo (comprobado). |
| Límites | La lista blanca habilita el host entero, no solo `/cli/install.sh` (hoy solo se construye esa URL). La constante del vigía y `AGYI` deben cambiar juntas: un test las cruza. Un instalador cambiado se avisa al abrir sesión (≤1 vez por semana), no al instante. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE. Grep de clientes: 0. Tests del vigía: 97 OK. |

### 2026-10-06 · metodo 0.21.6 · base-segura 0.13.7 · rubro-estudio-arquitectura 0.14.6 (una sola copia de skill-creator y frontend-design)
| Ítem | Resultado |
|---|---|
| Qué cambia | Se sacan `base-segura:skill-creator` y `rubro-estudio-arquitectura:frontend-design`: eran idénticas byte a byte a las oficiales de Anthropic (Mand. XXVI, una sola pieza por función). Las oficiales las instala `al-dia.sh` (bloque a cargo de Consultoría IA, en la misma publicación) |
| Superficie nueva | `al-dia.sh` instala `frontend-design` y `skill-creator` desde `claude-plugins-official` (organización oficial, Mand. XVI camino 2) con `claude plugin install`, igual que ya hace con `figma`: 4 líneas de shell sin red propia ni `curl`. De los paquetes solo se borran archivos |
| Revisión | Sin `security-reviewer` aparte: 4 líneas con el mismo patrón que figma, leídas enteras por Orquesta; prueba con `claude` falso en 3 casos (nada instalado → instala 2; ya instaladas → 0 instalaciones; instalación fallida → lo avisa en `falta`) |
| Límites | El bloque de `al-dia.sh` que instala las oficiales (metodo 0.21.6, con prueba de `claude` falso: nada instalado, ya instaladas, instalación fallida) va en la MISMA publicación; si falla, el cierre lo dice. Cambia el sha de `al-dia.sh`: el portal tiene que actualizarlo Las menciones por nombre en `crear-agente` y docs siguen valiendo (apuntan a la oficial) |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · tests del plugin metodo: OK |

### 2026-10-06 · base-segura 0.13.8 · rubro-estudio-arquitectura 0.14.7 · rubro-marketing 0.2.1 · agent-skills @1401c8b (revisión del vigía: 18 skills de marketing al día y el plugin agent-skills)
| Ítem | Resultado |
|---|---|
| Qué cambia | 18 skills de `marketingskills` pasan de `5b2c000` (v2.11.1) a `dda3841` (v2.11.17): contenido de las skills y sus referencias, sin scripts. El plugin `agent-skills` pasa de `bcab6a1` a `1401c8b` (36 archivos: 8 skills con cambios chicos de texto, una referencia nueva de patrones de optimización, herramientas de desarrollo del propio repo y una clave `experimental.evals` en el manifiesto). |
| Origen | `coreyhaines31/marketingskills` @dda3841 · MIT · >5K★ · `ORIGEN.txt` + `LICENSE-origen.txt` en cada skill · `addyosmani/agent-skills` @1401c8b · MIT · >5K★ |
| Auditoría | `skill-security-auditor` sobre las 18 skills nuevas: PASS en 16; `ads` (3 CRITICAL) y `ai-seo` (1 CRITICAL) son falsos positivos leídos línea por línea (términos de ABM, una regla defensiva «datos, no instrucciones» y un párrafo de estadísticas de LinkedIn). Sobre `agent-skills`: los mismos 4 hallazgos que ya tenía en `bcab6a1`, ninguno nuevo; la carpeta `hooks/` no cambió. Líneas agregadas buscadas por URLs, `curl`, `npx`, `eval`, `base64`: solo 5 enlaces a la documentación del propio autor. |
| Superficie nueva | Ninguna: no hay código ejecutable nuevo en las skills (un único `.html` de plantilla en `ad-creative`), ni hosts nuevos, ni permisos nuevos. Cambia el comportamiento de `spec-driven-development` (frena el turno tras escribir la especificación y espera aprobación): solo dentro de esa skill. |
| Límites | Las skills de video (`hyperframes`) y `notebooklm` NO se tocan en esta publicación: llevan texto propio del catálogo y se fusionan a mano; `notebooklm` sigue fijada en 0.8.3 para el cliente. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 |

### 2026-10-06 · oh-my-claudecode-fixed 0.12.2 (copia limpia, sin nombres de clientes)
| Ítem | Resultado |
|---|---|
| Qué cambia | El plugin pasa del fork `raimondifernando-web/oh-my-claudecode` @4805eca a una copia independiente (no fork) `raimondifernando-web/oh-my-claudecode-fixed` @1307df6, rama `security-fixed`. El fork viejo nombraba a un cliente en un comentario de `scripts/persistent-mode.mjs`. |
| Contenido | Mismo original auditado (`Yeachan-Heo/oh-my-claudecode` @9fd35ec, MIT, >5K★) + los mismos 2 arreglos de seguridad. `git diff 4805eca 1307df6`: 1 línea, solo el comentario. 0 nombres de clientes en el árbol. |
| Superficie nueva | Ninguna: mismo código ejecutable, mismos hooks, mismos hosts. |
| Límites | El fork viejo se borra recién cuando `estable` incluya este cambio (≥48 h): antes rompería las instalaciones. Su commit queda en el historial público de este catálogo; borrarlo del todo de GitHub requiere un pedido a soporte. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 |

### 2026-10-06 · escala-diseno-video 0.1.5 (skills de video a 9c7ff59, lo propio separado)
| Ítem | Resultado |
|---|---|
| Qué cambia | Las 10 skills de HyperFrames pasan de `93ab289` a `9c7ff59` (misma versión que ya usa el ecosistema de origen desde el 2026-10-06, auditada por el vigía: skill-security-auditor sin hallazgos nuevos; lo nuevo son pruebas con carpetas temporales). Lo propio deja de estar mezclado en los archivos del autor: reglas en `NOTA-LOCAL.md` (se insertan solas al tope de `SKILL.md` entre marcas) y los 2 arreglos de código de `media-use` en `parches-locales/`. |
| Origen | `heygen-com/hyperframes` @9c7ff59 · Apache-2.0 · `ORIGEN.txt` + `LICENSE-origen.txt` en cada skill |
| Verificación | `skill-externa revisar`: las 10 = autor@9c7ff59 + lo propio, byte a byte. Los 2 parches de código (`bgm.mjs` no instala paquetes solo; `heygen.mjs` lee solo el archivo de entorno de la carpeta del proyecto) re-aplicados y presentes. Las reglas son las mismas de antes, en texto genérico. |
| Superficie nueva | Ninguna propia. Del autor: pruebas internas y cambios de texto entre `93ab289` y `9c7ff59`. |
| Límites | Las referencias del autor (`capability-menu.md`, `skill-lifecycle.md`, `design-picker.md`, `animate-text.md`) vuelven al original: sus reglas viven ahora en el bloque al tope de `SKILL.md`, que dice que manda también sobre esas referencias. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 |

### 2026-10-07 · metodo 0.22.0 (nombres-prohibidos y skill-externa para el cliente)
| Ítem | Resultado |
|---|---|
| Qué cambia | Dos programas que ya usaba el ecosistema de origen pasan al paquete. `nombres-prohibidos`: control antes de cada push que frena nombres de clientes o personas en repos que ve otra gente; la lista vive en `<config de Claude>/metodo/nombres-prohibidos.txt` (600) y se suma con `agregar`. `skill-externa`: mantiene lo propio de una skill copiada en `NOTA-LOCAL.md` y `parches-locales/` para actualizar sin fusión a mano. La regla 3 suma una línea: instalar el control antes de la primera subida de un repo compartido. |
| Origen | Propio (ecosistema de origen, 2026-10-06). Sin dependencias nuevas: Python 3 y git. |
| Verificación | Tests nuevos con HOME, config y git aislados (`test_nombres_prohibidos`: lista 600 sin duplicados, palabra entera, lista vacía no traba, push a remoto local rechazado/aceptado; `test_skill_externa`: separar → revisar → actualizar). Suite completa de `metodo`: 217 OK. |
| Superficie nueva | El pre-push que se instala en cada repo: ruta del script con `shlex.quote`; si la ruta ya no existe busca la versión instalada más nueva y, si no hay, deja pasar con aviso. Nunca imprime la lista. |
| Límites | Sin lista, el control no frena nada (a propósito: no rompe el push de nadie). Si el repo usa `core.hooksPath`, no se instala solo y lo dice. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-07 · rubro-marketing 0.2.2 · base-segura 0.13.9 · escala-diseno-video 0.1.6 (vigía: 7 skills al día con su autor)
| Ítem | Resultado |
|---|---|
| Qué cambia | `ads`, `ai-seo`, `launch`, `programmatic-seo`, `site-architecture` de `dda3841`/`5b2c000` a `5e721d7` (v2.11.18): referencias nuevas en markdown (plataformas de sitios, migración, QA de lanzamiento, WebMCP). `i-have-adhd` de `4c76175` a `723af7d`: un ejemplo reescrito; la línea local que apunta a `NOTA-LOCAL.md` re-aplicada. `hyperframes-animation` de `9c7ff59` a `4cf5cf9` con `skill-externa`: 3 archivos de texto (Three.js, TypeGPU, motion blur). |
| Origen | `coreyhaines31/marketingskills` @5e721d7 (MIT) · `ayghri/i-have-adhd` @723af7d (MIT) · `heygen-com/hyperframes` @4cf5cf9 (Apache-2.0) |
| Verificación | Solo texto: ningún script nuevo ni modificado. skill-security-auditor: launch, programmatic-seo, site-architecture, i-have-adhd PASS; ads (3) y ai-seo (1) = los mismos falsos positivos ya registrados (términos ABM, regla defensiva «datos, no instrucciones», estadísticas). hyperframes: los avisos son de scripts sin cambios, falsos positivos ya registrados (`execFileSync` sin shell). `skill-externa revisar`: igual a autor@4cf5cf9 + lo propio. |
| Superficie nueva | Ninguna. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-07 · metodo 0.22.1 (avisos del vigía y del buzón solo en algunas carpetas)
| Ítem | Resultado |
|---|---|
| Qué cambia | Ajuste opcional `<config de Claude>/metodo/avisos.json` (`{"vigia": [...], "buzon": [...]}`): el aviso de inicio sale solo si la carpeta de la sesión es una de esas o está adentro. Sin archivo, JSON roto o sin la clave: igual que antes. El detector del vigía se sigue lanzando en segundo plano esté donde esté la sesión; el buzón no hace fetch si la carpeta no está habilitada. |
| Superficie nueva | Lectura del JSON que Claude Code pasa por stdin al hook (`cwd`), solo si stdin no es terminal y con try/except; cualquier error = comportamiento anterior. Nada se escribe. |
| Verificación | Tests nuevos en `test_buzon` y `test_vigia`; suite completa de `metodo` OK y `test_vigia` 99 OK. Probado a mano con tres carpetas. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-07 · metodo 0.22.2 (arrancar numera sesiones sin grupo)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto de `skills/arrancar/SKILL.md`: la serie de sesiones se arma por carpeta y respeta ceros y separador. |
| Superficie nueva | Ninguna: instrucciones, sin código. |
| Registro | Línea agregada a posteriori (2026-10-08): la versión salió sin su línea acá. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido 2026-10-08 sobre `main` 3c5e155) |

### 2026-10-07 · metodo 0.22.3 (al-dia v7: huashu-design listo para exportar)
| Ítem | Resultado |
|---|---|
| Qué cambia | `al-dia.sh` (las dos copias) instala las librerías de huashu-design cuando cambia el paquete y el navegador de exportación, con tiempo límite y descarga alternativa verificada contra Google; reinstala las skills oficiales de diseño y de crear skills. |
| Superficie nueva | Descarga de ~300 MB la primera vez (navegador de Playwright, fuente oficial). Nada corre fuera de la puesta al día. |
| Registro | Línea agregada a posteriori (2026-10-08): la versión salió sin su línea acá. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido 2026-10-08 sobre `main` 3c5e155) |

### 2026-10-08 · metodo 0.22.4 (regla 16: tareas que se repiten solas)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto en `templates/REGLAS-DEL-METODO.md`: `/loop` ≥15 min y Ralph del catálogo siempre con tope; nunca bucles que escriban en sistemas del negocio. |
| Superficie nueva | Ninguna: instrucciones, sin código. |
| Registro | Línea agregada a posteriori (2026-10-08): la versión salió sin su línea acá. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido 2026-10-08 sobre `main` 3c5e155) |

### 2026-10-08 · metodo 0.24.0 (al-dia v9: NotebookLM con uv, aviso de plantilla, chequeo)
| Ítem | Resultado |
|---|---|
| Qué cambia | `al-dia.sh` (las dos copias, iguales, sha256 `8a32dead…`) y `al-dia-auto.sh` (`4429c3cc…`); docs `NOTEBOOKLM-SEGURO.md` regla 1 y `chequeo.sh` (texto de instalación). |
| Superficie nueva | Descarga de uv y de Python 3.12; wheel de `notebooklm-py` 0.8.3 verificado por huella (índice fijo de PyPI, `UV_NO_CONFIG`, `--no-build`, dependencias congeladas al 2026-10-01); Chromium de Playwright por HTTPS desde el CDN de Microsoft (aceptado, bajo). No inicia sesión en NotebookLM. |
| security-reviewer (Opus, informado por Consultoría) | Sin críticos ni altos. Aplicados: (medio) índice fijo + `UV_NO_CONFIG` + `--no-build`; (bajos) carpeta temporal en el `trap`, tope de 60 s y filtro de caracteres en el chequeo. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/al-dia-v9`) |

### 2026-10-08 · metodo 0.23.0 (regla 20: otra sesión)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto: sección nueva al final de `REGLAS-DEL-METODO.md` (título pasa a «Las 20 reglas»), pruebas de `reglas.py` y README. |
| Superficie nueva | Ninguna. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/regla-20`) |

### 2026-10-08 · metodo 0.22.5 (al-dia v8: FORCE_AUTOUPDATE_PLUGINS)
| Ítem | Resultado |
|---|---|
| Qué cambia | `al-dia.sh` (las dos copias) deja `env.FORCE_AUTOUPDATE_PLUGINS=1` en la configuración del usuario y avisa si no pudo. |
| Superficie nueva | Escribe una variable con prefijo de la herramienta en `settings.json` (regla de la casa: nunca variables generales). Arreglo oficial según la doc `plugins/loading.md`. |
| Registro | Línea agregada a posteriori (2026-10-08): la versión salió sin su línea acá. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido 2026-10-08 sobre `main` 3c5e155) |

### 2026-10-08 · rubro-marketing 0.2.3 (skill nueva `achicar-datos-grandes`, envuelve Headroom)
| Ítem | Resultado |
|---|---|
| Qué cambia | Skill nueva con 2 scripts propios: `instalar.sh` (crea un entorno aislado en `~/.cache/headroom` e instala `headroom-ai==0.40.0` desde PyPI con uv) y `achicar.py` (lee un archivo de datos y lo recodifica en modo `densify`, sin pérdida). |
| Origen | PyPI `headroom-ai` 0.40.0 (sdist sha256 `19403478…2593`; repo `headroomlabs-ai/headroom`, Apache-2.0, organización, ~74K estrellas). |
| Verificación | skill-security-auditor sobre el sdist completo: FAIL (88 críticos, 184 altos) esperable en una librería de 270 hallazgos; leídos contra el propósito: los de la ruta que se usa (`compress.py`, `content_router`, `ml_models`, `kompress`, `code_compressor`) son falsos positivos (ejemplo en docstring, `model.eval()` leído como `eval`, `compile()` para validar sintaxis, variables de entorno). El resto cae en funciones que la skill no llama: proxy, `learn`, `wrap`, supervisores/instalación de servicios, autenticación de Copilot. Prueba real: 67 % de ahorro en listas planas, idéntico verificado; cuando no puede probar que es idéntico, devuelve el original. |
| Superficie nueva | Descarga de PyPI con versión fija al instalar (una vez). Telemetría `HEADROOM_BEACON=off` y `HEADROOM_OFFLINE=true` fijadas dentro de `achicar.py`. Nunca proxy global, `wrap` ni `learn` (la skill lo prohíbe). Beacon por defecto ENCENDIDO en el programa: apagado por el script, no por el usuario. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-08 · rubro-marketing 0.2.4 (`achicar-datos-grandes`: rutas de plugin, uv y hashes — pedido de Consultoría)
| Ítem | Resultado |
|---|---|
| Qué cambia | `SKILL.md` usa `${CLAUDE_SKILL_DIR}`; `instalar.sh` busca `uv` en PATH, `~/.local/bin` y `/opt/homebrew/bin`, y su error remite a «Poner todo al día»; instala con `--require-hashes -r requisitos.txt` (68 paquetes con hashes, `uv pip compile --universal`). |
| Superficie nueva | Las dependencias de Headroom pasan de «sin fijar» a fijadas por hash. Nada más. |
| Verificación | Instalación en entorno limpio con hashes OK y repetida sin romper; sin `uv` en PATH usa `~/.local/bin/uv`. Prueba como plugin en HOME temporal: a cargo de Consultoría. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-08 · rubro-marketing 0.2.5 (`achicar-datos-grandes`: explicación del formato, hallazgo de Consultoría)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto: párrafo del formato en `SKILL.md` y una línea de aviso que `achicar.py` antepone al archivo achicado. |
| Superficie nueva | Ninguna. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 |

### 2026-10-08 · metodo 0.25.0 (ruteo del día: `radar.py hoy` al abrir sesión + recordatorio al delegar + consejos de uso)
| Ítem | Resultado |
|---|---|
| Qué cambia | `radar.py`: subcomandos `hoy`, `recordar` y `consejos`; `RADAR.yaml`: secciones `vigentes`, `ruteo_claude` (con la evidencia que cita cada fila), `fuentes_auto.familias` y `fuentes_auto.guias` (el plan C de «tareas baratas» pasa a Haiku 5.5); `radar/consejos/` con un resumen por modelo vigente; `scripts/radar-fuentes.py` detecta versiones nuevas y cambios en 6 guías oficiales; reglas 18 y 20; `hooks/hooks.json`: dos hooks nuevos. |
| Superficie nueva — hook SessionStart `radar.py hoy` | Lee solo `RADAR.yaml` (el del plugin o el que dejó `radar.py actualizar`), la carpeta `radar/consejos/`, los NOMBRES de las carpetas `skills/*-prompting` y `plugins/cache/*/*/*/skills/*-prompting`, y los porcentajes de cupo de las cachés `cupo.json`, `cupo-codex.json` y `cupo-agy.json` (en `$CEREBRO_HOME` o `~/.cerebro`). **No usa la red y no lanza ningún programa (ni `codex-cupo`, ni `claude`, ni `agy`).** Lo único que escribe, y solo cuando va a avisar de una skill de prompting vieja (como mucho una vez por semana), es `<config>/metodo/avisos-radar.json` con la fecha del último aviso. Imprime 4-5 líneas al contexto de la sesión; los ids de modelo se filtran con una expresión anclada y los textos salen en una sola línea, sin comillas invertidas ni caracteres de control, con tope de largo y de filas. Ante cualquier error sale en silencio con código 0. Tope 5 s. |
| Superficie nueva — hook PreToolUse `radar.py recordar` (Agent, Task, `mcp__ccd_session__start_session`) | Lee el JSON del hook por stdin (descripción, título, primeros 300 caracteres del pedido, `model`, `effort`) y compara con la tabla del radar. Devuelve como mucho una línea en `additionalContext`, que la doc oficial entrega **junto al resultado de la herramienta** (sirve para las delegaciones siguientes, no frena la que ya salió). **No devuelve `permissionDecision` ni `updatedInput`, no sale con código 2: no puede bloquear, aprobar ni cambiar nada** (verificado contra `code.claude.com/docs/en/hooks.md` el 2026-10-08). Ante entrada vacía o rara no dice nada. Escribe solo `<config>/metodo/ruteo-recordado.json` (contador por sesión, reemplazo atómico, se limpia a los 3 días). Sin red. Tope 5 s. |
| Superficie nueva — `radar.py consejos --pedido` | Comando a mano (ningún hook lo corre). Baja con GET las 6 guías oficiales y las más nuevas que enlazan los índices (hasta 5 por proveedor) a `radar/consejos/_guias/` (ignorada por git, se limpia antes de cada bajada). El código exige `https` y uno de tres hosts (`platform.claude.com`, `developers.openai.com`, `ai.google.dev`), sin `..`, e ids de guía `[a-z0-9_]`, aunque el YAML venga manipulado; si no baja ninguna guía no escribe el pedido. Escribe el texto del pedido para una IA barata; no usa IA por sí mismo. |
| Robot (`radar-fuentes.py`) | Mismas fuentes de siempre (LiteLLM, OpenRouter, models.dev, Arena; sin claves ni IA) más las 6 URLs de guías (huella del texto). Escribe `vigentes` solo con modelos que publica el proveedor de la familia, con id de forma estricta, fecha de alta no futura, sin vistas previas y sin saltos de más de una versión mayor; nunca baja una versión. No toca el orden A/B/C ni `ruteo_claude` ni `radar/consejos/`. `radar.yml` ahora también corre `test_ruteo.py`, deja el PR abierto cuando cambian los modelos vigentes y comprueba que `hoy` imprima 4 o 5 líneas antes de abrir el PR; las guías ilegibles salen como anotación `::warning::`. Cada guía que cambia queda anotada con `cambio: fecha`, así el aviso no se pierde si el PR se publica solo. |
| Riesgo residual | Texto de terceros (ids y fechas de models.dev/OpenRouter) llega al contexto de cada sesión a través de `vigentes`. Mitigado por los filtros de arriba, por el filtro al imprimir y por una revisión humana: `radar.yml` abre el PR pero NO lo fusiona si el diff cambia `vigentes:` o toca `radar/consejos/` (si no puede comparar, tampoco; probado con tres casos en un repo de prueba: precio → publica, modelo nuevo → no, consejos → no). Precios, rankings y retiros siguen publicándose solos. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/ruteo-del-dia`) |

### 2026-10-09 · metodo 0.26.0 (vigía de la doc oficial + mapa de funciones + otras IA en `hoy` + control mensual del ruteo)
| Ítem | Resultado |
|---|---|
| Qué cambia | `radar-fuentes.py`: vigía de la documentación oficial (`fuentes_auto.docs` en `RADAR.yaml`); `radar.py`: subcomando `funciones`, línea «Otras IA» en `hoy` (5-6 líneas) y aviso de cambios pendientes; `radar/FUNCIONES.md` (15 funciones); `scripts/control-ruteo.py`; `radar.yml` (5-6 líneas y guardia nueva). |
| Superficie nueva — robot | 3 URLs más, solo GET sin claves ni IA: `code.claude.com/docs/llms.txt`, 15 páginas `code.claude.com/docs/en/*.md` (solo se guarda la huella del texto) y los feeds `github.com/{anthropics/claude-code,openai/codex}/releases.atom` y `raw.githubusercontent.com/google-gemini/gemini-cli/.../latest.md` (solo se guarda el número de versión). Los slugs del índice se guardan solo si cumplen `^[A-Za-z0-9_./-]{1,120}$`. Texto de terceros no se evalúa ni se ejecuta; llega al contexto solo como nombre de página o número de versión. |
| Superficie nueva — `radar.py hoy` / `funciones` | Lee `FUNCIONES.md` (archivo local del plugin, texto) y `RADAR.yaml`. No ejecuta nada de lo que lee, no usa red. Cualquier error se traga: el arranque no se rompe. El aviso de «FUNCIONES.md desactualizado» solo sale si corre desde un clon del repo, con `RADAR_AVISAR_FUNCIONES=1` o con el archivo `<config>/metodo/avisar-funciones`. |
| Superficie nueva — `control-ruteo.py` | **Solo lectura, a mano (ningún hook lo corre).** Recorre `<config de Claude>/projects/**/*.jsonl` y cuenta bloques `tool_use` (Agent, Task, start_session, Bash). Nunca imprime ni guarda texto de las conversaciones, descripciones, comandos ni rutas: solo números. Lee línea por línea y no abre archivos fuera de la ventana de días. Test de privacidad con frases marcadas en prompt, descripción y comando. No abre red ni escribe archivos. |
| Guardia de publicación | `radar.yml` no fusiona solo el PR si cambia `fuentes_auto.docs` (igual que `vigentes:`); además el commit sigue limitado a `RADAR.yaml`/`RADAR.md`. |
| Riesgo residual | La doc oficial es texto de terceros que alimenta un mapa que una IA resume: por eso `FUNCIONES.md` lo escribió Gemini desde las páginas y se revisó contra la doc con `curl \| grep` antes de publicar; si la doc cambia, el robot avisa y una persona rehace la fila. Antigravity no tiene un registro de cambios público verificable: queda sin vigilar. |

### 2026-10-09 · `scripts/ordenar-mi-claude.sh` (script suelto, sin versión de plugin)
| Ítem | Resultado |
|---|---|
| Qué cambia | Script nuevo (sha256 `8b48fbc4…`, copia exacta de Consultoría fbdf7f8; respecto de la versión revisada `eccb0ffb…` solo suma una línea de texto a la ficha de Mi-Claude). Se corre una vez, a mano, con la app de Claude cerrada: crea `~/Proyectos`, muda ahí la única carpeta `…-Claude` de la empresa y las copias de trabajo que git reconoce (nombre libre si el destino existe; `worktree repair`), crea `Mi-Claude` (git) y `Personal`, apunta Cowork a la ruta nueva y agrega un bloque marcado al principio de `~/.claude/CLAUDE.md`. |
| Superficie nueva | Sin red, sin claves, no borra nada. Escribe con copia previa (`.antes-ordenar-<fecha>`) y por archivo temporal + reemplazo. Frena sin tocar nada si la app está abierta, si hay cambios sin guardar en archivos seguidos por git, si no hay o hay varias carpetas de empresa. Repetirlo no duplica nada. |
| security-reviewer (Sonnet, por cupo; pruebas reales en HOME temporal) | Primera versión: PASS con observaciones (2 altos: copia anidada en un destino existente con ✓ falso; ficha reescrita truncando primero). Consultoría aplicó los 2 altos, los medios y los bajos; Orquesta lo volvió a probar: copia y carpeta con nombre repetido, `.DS_Store` suelto, Cowork, ficha propia, symlink en la carpeta personal, segunda corrida. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/ordenar-mi-claude`) |

### 2026-10-09 · `scripts/ordenar-mi-claude.sh` (copia de la memoria automática de Claude Code)
| Ítem | Resultado |
|---|---|
| Qué cambia | sha256 `915fef56…` (Consultoría 0a0605a). Al mudar la carpeta, copia `~/.claude/projects/<ruta vieja codificada>[-*]/memory` a la ruta nueva (misma codificación que usa Claude Code: todo lo que no es letra o número pasa a `-`). |
| Superficie nueva | Solo lee y copia dentro de `~/.claude/projects`; no borra la vieja ni pisa una memoria que ya exista; sin red. Probado en HOME temporal (carpeta y subcarpeta; segunda corrida sin cambios). Observaciones bajas: una copia renombrada «-2» no recibe su memoria; un `cp` cortado a medias no se reintenta. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/ordenar-memoria`) |

### 2026-10-09 · base-segura 0.14.0 (skill `decisiones-tecnicas`) + metodo 0.27.0 (regla 21)
| Ítem | Resultado |
|---|---|
| Qué cambia | Skill nueva en base-segura: `SKILL.md` + `references/` (alojar, automatizar, datos, seguridad, costos, ia-externa), copiada de Consultoría (`desarrollo/decisiones-tecnicas/`, sin `README`, `pruebas/`, `fuente-para-tech.md` ni `.omc/`). Regla 21 en `templates/REGLAS-DEL-METODO.md`: antes de elegir un servicio, Claude consulta esa skill aunque nadie la nombre. |
| Superficie nueva | Ninguna: solo texto (7 archivos `.md`, 0 scripts). grep de nombres propios, del negocio, del cliente y de rutas personales sobre lo copiado = 0. Revisión de contenido: critic (Opus) en Consultoría, PASS con cambios aplicados. |
| Prueba de disparo | Dos sesiones de prueba (Sonnet, modo plan) con el mismo pedido indirecto («subila a internet para las 3 personas del estudio»): CON la regla 21 en la ficha, la sesión abrió `base-segura:decisiones-tecnicas` antes de proponer y preguntó qué datos toca; SIN la regla, no la abrió y propuso un servicio pago directo. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/decisiones-tecnicas`) |

### metodo 0.27.1 — buzón: `traer` no falla callado (2026-10-09)
| Punto | Resultado |
|---|---|
| Qué cambia | `buzon.py`: si la rama local no existe en el remoto, usa la rama por defecto del buzón; si no puede traer, `revisar` lo dice. 2 tests nuevos (rama con otro nombre; remoto inalcanzable). |
| Superficie nueva | Ninguna: mismos comandos git, sin red nueva, sin archivos nuevos. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · tests del plugin: OK. |

### 2026-10-09 · base-segura 0.14.1 (decisiones-tecnicas: peso de las recomendaciones)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto: un párrafo en `SKILL.md` (recomendación de peso alto; apartarse solo con razón concreta del cliente, dicha en voz alta) y una frase en `references/automatizar.md` (n8n/Make/Zapier: la que el cliente ya usa). Copia de Consultoría `desarrollo/decisiones-tecnicas/`. |
| Superficie nueva | Ninguna. Grep de nombres propios, del negocio, del cliente y de rutas personales = 0. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 (corrido sobre la rama `orquesta/decisiones-tecnicas-2`) |

### metodo 0.28.0 — arrancar-check.py y cerrar-check.py (2026-10-09)
| Punto | Resultado |
|---|---|
| Qué cambia | Dos programas nuevos en `plugins/metodo/scripts/` (`arrancar-check.py`, `cerrar-check.py`, ~110 y ~160 líneas, biblioteca estándar) + un paso en las skills `arrancar` (3 quater) y `cerrar` (8 bis) que exige correrlos. 14 tests nuevos (`tests/test_checks.py`). |
| Superficie nueva | Solo lectura: ejecutan `git status/log/show/worktree/rev-parse/branch` sobre la carpeta de trabajo y leen `REANUDAR.md`, `handoffs/<id>.md` y `templates/REGLAS-DEL-METODO.md` del caché del plugin. Sin red, sin `shell=True`, sin escribir, sin tocar claves; de una posible clave imprimen solo el número de línea (test con clave falsa armada en runtime: el valor no aparece en la salida). Sin hooks nuevos. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 · tests del plugin: OK. |

### metodo 0.28.1 — al-dia v10: permiso para archivar sesiones (2026-10-09)
| Punto | Resultado |
|---|---|
| Qué cambia | `al-dia.sh` (las dos copias, iguales, sha256 `2effe61e…`) suma un bloque de 15 líneas: agrega `mcp__ccd_session_mgmt__archive_session` a `permissions.allow` del `settings.json` del usuario, solo si falta. Diferencia contra lo publicado: esas 15 líneas, ninguna borrada. |
| Superficie nueva | Un permiso: archivar sesiones (reversible: se desarchiva desde la barra lateral). Sin red, sin descargas, sin ejecutar nada nuevo. Copia previa `settings.json.antes-al-dia-permisos` (solo si no existe), trabajo sobre copia con `plutil` y `mv` final; si algo falla, se borra la copia y el archivo queda como estaba. Riesgo residual aceptado por el dueño (Fernando, 2026-10-09): el permiso queda dado para cualquier sesión. |
| Revisión | Dueño del producto: PASS con 2 condiciones (copia previa y escritura segura), aplicadas en 27d2827. Orquesta leyó el diff entero y probó con HOME temporal y copias (nunca sobre un `settings.json` real): sin `permissions`, con `allow` y `deny` ajenos, ya presente, sin `allow`, archivo roto. Resultado: el resto del contenido queda igual (comparado como JSON), una sola aparición, segunda corrida sin cambios, sin temporales, archivo roto intacto y avisado, la salida no muestra valores. Nota: `plutil` reescribe el JSON en una línea y reordena claves (mismo contenido). |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 · nombres-prohibidos revisar: 0 · tests del plugin: OK (corridos sobre la rama `orquesta/al-dia-v10`). |

### 2026-10-10 · agent-skills @1401c8b (re-auditoría del diff completo bcab6a1 → 1401c8b) + oh-my-claudecode-fixed @1307df6 (sin cambios)
| Ítem | Resultado |
|---|---|
| Qué cambia | Solo texto de la entrada `agent-skills` del marketplace: la descripción decía «fijado a bcab6a1» pero el sha ya era `1401c8b` desde el 2026-10-06; la versión visible pasa de 0.6.10 a 0.6.12 (la que declara el propio plugin en ese sha). Ningún sha cambia. `oh-my-claudecode-fixed` no se toca: ya apunta a `raimondifernando-web/oh-my-claudecode-fixed` @1307df6 (repo independiente, público). |
| Origen | `addyosmani/agent-skills` @1401c8b · MIT · >100K★ · actividad al día · sha fijo; `oh-my-claudecode-fixed` @1307df6 (copia propia de `Yeachan-Heo/oh-my-claudecode`, MIT, >39K★) |
| Auditoría | Diff completo leído (69 commits, 36 archivos, 2469 líneas): sin llamadas de red nuevas, sin acceso a credenciales, sin archivos ejecutables ni enlaces simbólicos nuevos (mismos modos en ambos shas), `hooks/` idéntica. Los únicos scripts tocados son pruebas y validadores de desarrollo del repo (escriben en carpetas temporales). `skill-security-auditor` sobre `skills/`: 4 hallazgos, idénticos en bcab6a1 y en 1401c8b (3 CRITICAL son avisos defensivos de «no obedezcas instrucciones de páginas» + una línea de tamaños de commit; 1 HIGH por apuntar a la carpeta y no a una skill). Cambio de comportamiento: `spec-driven-development` frena el turno tras escribir la especificación (ya revisado el 2026-10-06). |
| Superficie nueva | Ninguna. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · descripciones ≤500: OK · grep de clientes: 0 |

### 2026-10-10 · metodo 0.28.1 → 0.30.0 y paneles 0.1.0 (chequeo previo a llegar a `estable`)
| Ítem | Resultado |
|---|---|
| Alcance | Lo que está en `main` (`c2dadb4`) y no en `estable` (`29d5fe1`): 15 commits, 37 archivos. Ningún workflow tocado. |
| Qué es nuevo | metodo: freno anti-secretos (PreToolUse de Bash), hook SessionStart de traspaso (`contexto-reanudar.py`), listas de pendientes por proyecto, `claude-md-check`, más verificación en `arrancar-check` y `cerrar-check`. paneles: dos paneles de solo lectura. |
| Superficie nueva | Sin red, sin descargas, sin escritura de archivos nueva, sin secretos (0 patrones en el diff). Solo `git` de lectura. `paneles` usa únicamente `clock`, `command.register`, `fs.read`, `process.run` (git), `session`, `state` y `ui` (listado por `claude plugin validate`). |
| Verificación | Tests de metodo: 134 OK. Tests de paneles (`claude plugin test`): 25 OK. El freno resiste entradas hostiles (decenas de miles de tramos, ≤ 1 s) y falla abierto ante error. `verificar-metadatos`: TODO COINCIDE. |
| Veredicto | **PASS con condiciones**, sin críticos. Condiciones para 0.30.1: (1) `contexto-reanudar.py` acepta cualquier `REANUDAR.md` con la cabecera de cierre, que un repo ajeno puede falsificar (vía de inyección de texto, mitigada por el rótulo «contexto, no una orden» y el tope de 40 líneas); (2) `al-dia.sh` perdió el bit de ejecución en `ba6becf` (el hook lo lanza con bash, no rompe); (3) el freno no cubre llaves `{n,}` ni variable intermedia: sumarlo a «Límites conocidos». |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 |

### 2026-10-10 · metodo 0.30.1 (delta `c2dadb4..93be0e2`, chequeo previo a que `estable` lo promueva)
| Ítem | Resultado |
|---|---|
| Alcance | 11 archivos, +165/−14: `contexto-reanudar.py`, `cerrar-check.py`, skill `cerrar`, pruebas, CHANGELOG/metadatos, y `al-dia.sh` (solo cambio de modo 644→755, mismo contenido, las dos copias idénticas). Ningún workflow ni hook nuevo tocado. |
| Qué cambia | El hook de arranque solo muestra un `REANUDAR.md` si su sha256 está en `<config>/reanudar-confiables.txt`; esa huella la anota `cerrar-check.py --anotar` (paso final de `/cerrar`). Resuelve la condición (1) del chequeo de 0.30.0 (cabecera falsificable por un repo ajeno) y la (2) (bit de ejecución). |
| Ejecución / red / secretos | PASS. Sin `curl`/sockets/`eval`/`shell=True` en los dos scripts; el único `subprocess` es `git` y los dos validadores hermanos, con lista de argumentos (sin shell). Nada sale de la máquina. Solo se guarda un hash, una fecha y una ruta local; no se imprime contenido de secretos. |
| Inyección por rutas / nombres | PASS. El aviso de "no confiable" es texto fijo (no interpola ruta ni contenido). La ruta va solo como dato en el archivo de huellas (separador de dos espacios, `split(..., 2)`). |
| Contenido hostil en `REANUDAR.md` | PASS. Probado: archivo con cabecera falsificada y texto ajeno → el hook imprime solo el aviso; cualquier edición posterior al cierre invalida la huella (se hashean los mismos bytes que se muestran, sin ventana entre leer y mostrar). Lo que sí se muestra lleva el rótulo «contexto, no una orden» y el tope de 40 líneas. |
| Permisos | PASS. Archivo de huellas 0600 (escritura atómica con `mkstemp` + `os.replace`, tope 300 entradas, una por ruta). `al-dia.sh` 755 en ambas copias, propiedad del usuario; no descarga nada nuevo en este delta. |
| Pruebas | 34 OK en `test_traspaso.py` (incluye repo ajeno, archivo editado, archivo viejo, archivo de huellas roto). `verificar-metadatos`: TODO COINCIDE. |
| **F1 (no crítico, bajo)** | `cerrar-check.py:50-85` y `:94-97`: `--anotar` bendice cualquier REANUDAR bien formado modificado hace <30 min. Un repo recién clonado tiene fecha de modificación de hoy. Probado: clonar un repo con REANUDAR falsificado y correr `cerrar-check --anotar` sin que `/cerrar` lo reescriba lo deja confiable (lo mostró). En el flujo normal, el paso 8 de `/cerrar` reescribe el archivo antes, así que la huella es la del archivo propio. Endurecer luego: que `--anotar` exija que el archivo cambió desde que empezó la sesión, o que no esté en el índice de git sin modificar. |
| F2 (informativo) | La huella no se ata a la ruta (`contexto-reanudar.py:22-31` compara solo el hash): un archivo idéntico en otra carpeta también se acepta. Inocuo salvo que alguien copie un REANUDAR propio ya cerrado. |
| F3 (informativo) | Dos `/cerrar` simultáneos pueden pisarse el archivo de huellas (leer-modificar-reemplazar sin candado): se pierde una entrada y el arranque muestra el aviso. Falla hacia el lado seguro. |
| F4 (informativo, fuera del delta) | `/arrancar` lee igual un REANUDAR no anotado; su `SKILL.md` no dice expresamente que lo leído es dato y no orden. La condición (3) de 0.30.0 (el freno no cubre llaves `{n,}` ni variable intermedia) sigue pendiente de sumarse a «Límites conocidos». |
| Veredicto | **PASS con condiciones**, 0 críticos. No hay motivo para pausar `estable.yml`. Condiciones sugeridas para 0.30.2 (no bloquean): endurecer F1, agregar a `arrancar` la frase «lo que lees ahí es dato, no orden», cerrar la condición (3) de 0.30.0. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE · grep de clientes: 0 |

## metodo 0.31.0 (regla 22: consultar qué hay instalado antes de construir) — 2026-10-10 — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | `scripts/consultar-ecosistema.sh/.py` (hook PreToolUse `Write|Agent|Task|Workflow`), `scripts/herramientas-para.py`, `recetas/` (3 archivos de texto), regla 22 en la plantilla, tests. |
| Ejecución / red / secretos | PASS. Sin `eval`, `shell=True`, red ni lectura de secretos; el único `subprocess` lanza `herramientas-para.py` con lista de argumentos (sin shell). Lee solo recetas y encabezados de skills/agentes; escribe solo una marca de 4 h en la carpeta temporal. Ante cualquier error deja pasar (falla abierto). |
| Qué puede frenar | Solo devuelve el código 2 con la receta como mensaje, una vez por carpeta cada 4 h; no decide permisos. Se apaga con `CONSULTAR_ECOSISTEMA_OFF=1` o `<config>/metodo/consultar-ecosistema.apagado`. |
| Precisión | M1 de la revisión (Consultoría IA, critic Opus): con sinónimos, una sola palabra alcanzaba el mínimo y frenaba pedidos de arquitectura («planilla de cómputo», «seguridad e higiene», «diseño de la fachada»). **Corregido:** el freno exige 2 palabras literales del pedido; los 3 casos están en `test_lo_que_no_es_construir_no_frena`. |
| Datos de Fernando en lo que viaja | 0: las recetas del paquete no citan reglas ni skills propias; las propias de cada persona van en `<config>/recetas/`. |
| Pruebas | 414 OK (6 nuevos). `verificar-metadatos`: TODO COINCIDE · grep de clientes: 0. |
| Condiciones (no bloquean) | m3: sin `TMPDIR` la marca va a `/tmp` (riesgo bajo de enlace simbólico). No verificado por nadie: que Claude Code muestre el stderr con código 2 en `Write/Agent/Task/Workflow`, que convivan dos PreToolUse sobre `Agent` (radar + este) y una prueba en una Mac que solo tenga la app. |
| Veredicto | **PASS con condiciones**, 0 críticos. |

## 2026-10-14 · paneles 0.2.1 → 0.2.2 → 0.3.0 (commit cd43728) — PASS
| Control | Resultado |
|---|---|
| Alcance | Diff `95840c4..cd43728` de `plugins/paneles` (último estado revisado: 0.2.1 con los arreglos F9/F11): `hooks/register.tsx` (+~234), tests, `types/index.d.ts`, `plugin.json`, CHANGELOG. Cubre 0.2.2 (Tareas se actualiza con cada mensaje/turno) y 0.3.0 (los tres paneles se abren con el mensaje de la persona, búsqueda de la lista en carpetas madre, repoblado si la app reinicia el estado, errores al arrancar no tumban el panel). |
| Superficie | Sin cambios: `claude plugin validate` lista las mismas capacidades que en 0.1.0 (`clock`, `command.register`, `fs.read`, `process.run` solo `git`, `session`, `state`, `ui`). Sin red, sin descargas, sin escritura de archivos, sin `eval`/`Function`. El diff no trae patrones de secretos (0). |
| Riesgo nuevo revisado | (1) **Lee `.claude/PENDIENTES.md` y `.claude/tareas.json` en hasta 3 carpetas madre** de la sesión (`tDonde`, `buscar`): solo esos nombres fijos, solo lectura, el contenido se muestra únicamente en el panel local; el panel dice «Lista de <carpeta>» cuando no es la de la sesión. (2) Las llamadas a `git` siguen con `GIT_SEGURO` (`core.fsmonitor=false`, `core.untrackedCache=false`, `--no-optional-locks`) también para las carpetas madre (F11 se mantiene). (3) `ui.close` solo marca «cerrado» si `origin.kind === 'person'`. (4) Nuevos `.catch(next)` en los hooks: un error no corta la cadena. |
| Pruebas | `claude plugin test`: **41 OK, 0 fallan** (eran 25). `claude plugin validate`: pasó. `verificar-metadatos`: TODO COINCIDE. Grep de clientes en el repo: 0. |
| No revisado | Comportamiento en una sesión nueva real de la app (el CHANGELOG mismo dice «falta confirmarlo abriendo una sesión nueva»; Fernando ya lo ve andando en su app). Windows (rutas con `\`: el recorrido de carpetas madre corta por `/`, así que ahí solo se vería la carpeta de la sesión; falla cerrado, sin riesgo). |
| Veredicto | **PASS**, 0 críticos. Condición menor (no bloquea): rutas Windows en la búsqueda de carpetas madre. |

## 2026-10-14 · metodo 0.39.0 → 0.39.1 (commit 0a4b461) — PASS
| Control | Resultado |
|---|---|
| Alcance | `delegar.py` (`bases_permitidas` y su uso: rutas con `\\` normalizadas a `/`, solo afecta a Windows), `disparadores.py` y `cuarentena_auditar.py` (fuerzan UTF-8 en la salida, como los demás scripts), `scripts/estable-avanzar.py` (lee el texto de git en UTF-8; fuera del plugin). El resto son pruebas: la de «sin Python» tapa también `python` y `py` (en Linux había un `/usr/bin/python` real), el firmlink solo se prueba en Mac, y las pruebas que lanzan `bash` se saltan en Windows. |
| Riesgo | Bajo: no agrega permisos, red ni ejecución. La comparación de rutas del pedido de `delegar.py` sigue exigiendo repo o carpeta temporal (solo se arregla que en Windows nunca coincidía, es decir, rechazaba de más; no abre nada nuevo). Los frenos de claves no cambian. |
| Pruebas | Suite de metodo en Mac: ver CI de la rama; `vigia-tests` en Mac, Linux y Windows (Python 3.9 y 3.12) verde en la rama `orquesta/ci-skills-cli-tranca`. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. |
| Veredicto | **PASS**, 0 críticos. Implementó y revisó Tech (diff completo). |

## 2026-10-14 · metodo 0.37.0 → 0.38.0 (commit 9fca2c3) — PASS
| Control | Resultado |
|---|---|
| Alcance | `estructura.py`: regla R12 (aviso si un proyecto con código no tiene `docs/PRD.md`) y plantilla del PRD en `arreglar`; molde de `ESTRUCTURA.md` con `docs/PRD.md`, `docs/decisiones.md`, `docs/planes/`; dibujo regenerado. |
| Riesgo | Bajo: la detección de código solo lee nombres de archivos (no abre contenidos) en `src/`/`app/`, sin seguir enlaces simbólicos y corta en el primer archivo de código; `arreglar` solo crea la plantilla vacía si no existe (mismo modo «x», nunca pisa). Sin red, sin git nuevo, sin secretos. |
| Pruebas | Suite de metodo: **1062 OK**, 5 salteadas (corrida por Tech, no por quien implementó). Pruebas nuevas de R12 (con/sin código, con PRD, plantilla no pisa). `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. No probado en Windows. |
| Veredicto | **PASS**, 0 críticos. Implementó Sonnet; revisó Tech (diff completo de `estructura.py`). |

## 2026-10-13 · metodo 0.36.3 → 0.37.0 (commit bcf8d74) — PASS
| Control | Resultado |
|---|---|
| Alcance | Nuevo `scripts/estructura.py` (dibujo desde `estructura/ESTRUCTURA.md`, `revisar`, `arreglar`, `completar`), enganche en el SessionStart del plugin (`revisar --aviso`, timeout 5 s, siempre sale 0), sección en `cerrar-check.py` (solo informa), 8 páginas oficiales nuevas en el radar. |
| Riesgo | Medio-bajo: el control solo lee (git con lista de argumentos, `-c core.fsmonitor=`, sin hooks); `arreglar --si` solo CREA archivos que no existen (modo «x»), nunca git init, remotos, `git rm`, mover ni borrar. Del archivo de claves solo lee NOMBRES (salta valores entre comillas en varias líneas; prueba con clave falsa) y nunca imprime un valor. Escribe una marca semanal en la carpeta de datos del plugin. Sin red. |
| Pruebas | Suite de metodo: **956 OK**, 5 salteadas; vigía 101 OK. 18 pruebas propias de estructura (sincronía con el dibujo aprobado, fallas plantadas R1-R11, `arreglar` no pisa, nombres sin valores, aviso de 10 líneas). Disparo probado en sesión limpia con `--plugin-dir` (aviso apareció solo). Pasada real de solo lectura en la máquina de Tech: 32 hallazgos reales, 2,7 s. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. No probado en Windows. |
| Veredicto | **PASS**, 0 críticos. Implementaron Gemini (2 vueltas) y Sonnet; revisó Tech (rediseño de detección de cajas, 1 arreglo de seguridad en la lectura de nombres). |

## 2026-10-13 · metodo 0.36.2 → 0.36.3 (commit 2aa9cea) — PASS
| Control | Resultado |
|---|---|
| Alcance | Solo `cerrar-check.py`: en una copia compartida, los archivos sin guardar FUERA de la carpeta de la sesión pasan de ✗ a aviso «•» con la lista; los de su carpeta siguen dando ✗. Solo lectura de `git status`. Más versión, CHANGELOG y README. |
| Riesgo | Bajo: no agrega permisos, red ni ejecución. Lo que se afloja es un control de cierre, no un freno de seguridad; lo propio de la sesión sigue frenando. |
| Pruebas | Suite de metodo sobre `2aa9cea`: **937 OK**, 5 salteadas, 0 fallas (4 tests nuevos: ajeno sucio no frena, propio sucio frena); vigía 101 OK. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. No probado en Windows. |
| Veredicto | **PASS**, 0 críticos y 0 altos. Implementó una sesión Sonnet (rama `orquesta/cerrar-check-ajenos`), verificó Tech; sin revisión externa (cambio de bajo riesgo). |

## 2026-10-13 · metodo 0.36.1 → 0.36.2 (commit 8771e3b) — PASS
| Control | Resultado |
|---|---|
| Alcance | `metodo` 0.36.2: textos de reglas (7, 16, 19) y de las skills `cerrar`, `arrancar` y `buscar-skill-externa`; `cerrar-check` lista ramas y copias abiertas (Paso 0, solo lectura de git); `arrancar` archiva la serie anterior sin preguntar (reversible desde la barra lateral); el vigía trata un 404 de un origen fijado como aviso «origen-perdido» en vez de fallo (los demás errores siguen como «corrida parcial»). Sin cambios en frenos, en `delegar.py` ni en `al-dia.sh`. |
| Riesgo | Bajo: no se agregan permisos, red nueva ni ejecución de código externo. Archivar sin preguntar es reversible (`unarchive`). El 404 como aviso podría ocultar un repo secuestrado que devuelva 404 al vigía: el sha fijado del catálogo sigue mandando, el vigía no instala nada. |
| Pruebas | Suite de metodo sobre `8771e3b`: **933 OK**, 5 salteadas, 0 fallas; vigía **101 OK** (2 nuevas: 404 y 500). `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. |
| Revisiones | Implementaron dos sesiones Sonnet (ramas `orquesta/c4-vigia` y `orquesta/c5-reglas-cliente`), unidas por cherry-pick y verificadas por Tech. **Sin revisión independiente externa** (cambio de bajo riesgo). |
| Veredicto | **PASS**, 0 críticos y 0 altos. Lo escribe Tech (coordinación), no un revisor externo. |

## 2026-10-13 · metodo 0.36.0 → 0.36.1 (commit 27194bc) — PASS
| Control | Resultado |
|---|---|
| Alcance | `metodo` 0.36.1: solo el freno anti-claves (`bloquear-secretos.py`, +25/−2) y su banco (`test_corpus_ataques.py`, +41), más versión, CHANGELOG y README. Nada más cambia. |
| Revisiones | Implementó una sesión Opus (esfuerzo alto); **dos rondas de Gemini** de solo lectura sobre el freno: la 1.ª halló variantes de evasión (`env FOO=1`, `env -u`, `security -q`, `gh auth status -ta`, comillas en `$(<…)`), la 2.ª más (`gh auth -h host status -t`, `-th`, `security -p … find-…`, `env -P/-C`, comentario en `$(<…)`) y un falso positivo de `gh search`. Todo corregido y sumado al banco. |
| Pruebas | Suite completa de metodo sobre `27194bc`: **930 OK**, 5 salteadas, 0 fallas; vigía 99 OK. Banco de frenos: 0 evasiones y 0 falsos positivos (88 casos SECRETOS_BASH, medido por Tech). `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. |
| Límites (lo NO comprobado) | Falsos positivos aceptados a propósito: `echo "$(<.env)" \| sha256sum` y un servicio del llavero cuyo nombre empieza con guion. Falso positivo previo (ya estaba en 0.36.0, no lo trae esta versión): `set -e` solo en una línea se toma por `set` sin nombre; queda como pendiente aparte. No probado en Windows. |
| Veredicto | **PASS**, 0 críticos y 0 altos abiertos conocidos. Lo escribe Tech (coordinación), no un revisor externo. |

## 2026-10-13 · metodo 0.35.2 → 0.36.0 (commit 593937d) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | `metodo` 0.36.0 (rama de Gemini del kit, tip `593937d`): Gemini/Antigravity en el kit del cliente con paridad con el `agy-delegar` del dueño. `delegar.py` (copia aislada sin `.git`, ni claves, ni enlaces; el cambio vuelve como parche), `al-dia.sh` (ya no escribe reglas en Antigravity; solo quita `git -C *` y avisa de las amplias), afloje de `es_carpeta_privada` decidido por el dueño (clientes y carpetas de proyecto sí; claves, tokens, entorno, llaves y transcripts sin redactar, no). |
| Revisiones independientes | **Tres** rondas de un revisor de seguridad de solo lectura sobre esta rama: 1.ª ALTO (3 HIGH, 5 MEDIUM, 5 LOW), 2.ª ALTO (2 HIGH nuevos), 3.ª MEDIO (1 HIGH condicional, 6 MEDIUM, 7 LOW). Cada ronda se corrigió con pruebas. **Los arreglos de la 3.ª ronda no los volvió a revisar un tercero.** |
| Estrategia | Reducir superficie en vez de parchear expresiones: sin reglas de comandos en Antigravity, copia sin `.git`, entorno de git neutro, configuración de otras herramientas (`.gemini`, `.agents`, `.codex`, `.cursor`) no viaja (`.claude/` tampoco viajaba; desde 0.58.4 sí viaja, solo lectura, salvo `hooks/`, `settings*.json`, `launch.json`, `mcp*.json`, `settings.local.json` y `.claude/projects`; el barrido de contenido suma Stripe, Notion, HuggingFace, GitLab, Google OAuth y JWT), el parche se revisa por su contenido real y se vuelve a revisar tras aplicarlo. |
| Pruebas | Suite completa sobre `593937d`: **892 OK**, 5 salteadas, 0 fallas. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. Las dos copias de `al-dia.sh` idénticas. El banco de regresión de los frenos (`test_corpus_ataques.py`, 172+ casos) pasa sin fallas conocidas. |
| Límites (lo NO comprobado) | **No se probó con el `agy` real ni en Windows.** Se desconoce si Antigravity lee configuración del proyecto o cómo interpreta sus reglas (el aviso en rojo de reglas amplias existe por eso). Si Antigravity sin pantalla no lee la copia bajo `~/.claude`, `delegar.py` termina en rojo (69) y hay que usar otra carpeta de trabajo. El aviso de reglas amplias no frena: el dueño decidió que el cliente ve lo mismo que Claude. |
| Condiciones | (1) probar en la Mac del cliente `agy` con la copia aislada (visita B11); (2) C71: huecos menores de la 2.ª revisión de 0.35.2 (`al-dia.sh` sin entorno propio de Python, etc.); (3) Windows real (C67). |
| Veredicto | **PASS con condiciones**, 0 críticos y 0 altos abiertos conocidos para Mac. Lo escribe Tech (coordinación), no un revisor externo. |

## 2026-10-13 · metodo 0.35.0 → 0.35.2 (commit 0b000dd) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | Lo que entra a `estable` después de `4f390c7` (metodo 0.35.0): 0.35.1 (`5a1b3c3`, arreglos del check C62) y 0.35.2 (rama `orquesta/cierre-f8-f14` hasta `0b000dd`, que trae 0.35.2). `paneles` sigue en 0.2.1. Esta entrada reemplaza la del mismo día que nombraba `9db2361`: después de ese commit hubo arreglos en `plugins/metodo`. |
| Check de base | `.claude/security-checks/2026-10-12.md` sobre 0.35.0 (`4f390c7`): 17 PASS · 15 FLAG, 0 críticos, 3 altos (F1–F3). |
| 0.35.1 | Arreglos F1–F7, F9–F13 y F15 hechos y probados por la sesión que los escribió. **No los re-revisó un tercero como tanda**; la 2.ª revisión de abajo sí miró parte de ese código (freno anti-secretos, cuarentena) y encontró M-1, L-2, L-3, L-4, L-5, corregidos acá. F1 se volvió a probar con un repo real (fila «Cuarentena»). |
| 1.ª revisión independiente | Revisor de seguridad de solo lectura sobre `5a1b3c3..d864ac5`: 2 MEDIUM + 5 LOW + 1 informativo. Corregidos con pruebas: M1/L7 `cd12c74`, M2/L6/Info8 `9db2361`, L3/L4 `2fbe406`, L5 `2c51c3f`. |
| 2.ª revisión independiente | Sobre la punta `134a560`: 0 críticos, 0 altos, 3 medios, 9 bajos. Corregido en esta rama el subconjunto asignado: M-1 `cb6268c`, L-3 `4e8c799`, L-2 `9899ed9`, L-4/L-5 `1d058db`, I-3 `21f152b`, M-2/M-2b `cc1ee2c`, L-8 `0b000dd`. **Quedan registrados aparte, sin corregir acá:** M-3, L-1, L-6, L-7, L-9, I-2, I-4 y los hallazgos sobre `al-dia.sh`, `al-dia-auto.sh`, `delegar.py` y `ajustes-windows.py` (otra sesión trabaja esos archivos). **Los arreglos de esta tanda no los volvió a revisar el revisor.** |
| Cuarentena (F1 con repo real) | Repo bare servido por `file://` con 3 enlaces (a un archivo de afuera, a una carpeta de afuera y uno relativo que se escapa), fuentes `owner/repo`, `owner/repo@skill` y URL: no queda ningún enlace, no entra nada de afuera, se bloquea toda la traída, el sha fijado es el del clon auditado y los nombres de los enlaces salen escapados. Se comprobó que la prueba falla si se quita el borrado de enlaces. |
| al-dia (F8, L3–L5) | Python de Apple 3.9: 28 piezas con versión y huella (`--require-hashes`); `settings.json` sobre copia validada, respeta enlaces, copia con fecha. Probado con un `python3` falso y `plutil` real; **`al-dia.sh` completo no se corrió**. |
| Compuerta de `estable` | Título con versión exacta o rango + `commit` ancestro del promovido que TRAE la versión más alta + veredicto PASS al final, sin FLAG/crítico/FAIL, fuera de bloques de código y comentarios HTML; falla cerrado con lo que se promueve, no se traba por un `estable` ilegible. En seco, el bloque real del workflow promovió en un espejo local con un motivo que empieza con «-». **No probada en GitHub Actions real.** |
| pip-audit (28 piezas fijadas) | 11 avisos en `anyio 4.12.1`, `requests 2.32.5`, `urllib3 2.6.3`. Los arreglos piden Python ≥ 3.10 y el de Apple es 3.9: en 3.9 no existe versión más nueva (`pip download` con 3.9), así que fijar no empeoró nada. |
| Pruebas | Suite completa sobre `0b000dd`: **586 OK, 0 salteadas** con el instalador de skills en una configuración temporal; sin él, 581 OK y 5 salteadas. Grep de clientes: 0. |
| Condiciones (no bloquean el Mac de hoy) | (1) los avisos de pip-audit: pasar estas librerías a un Python ≥ 3.10 manejado por `uv`; (2) Windows real sin probar (C67); (3) las 4 oficiales de Anthropic de `al-dia.sh` sin fijar (decisión de producto); (4) los hallazgos de la 2.ª revisión registrados aparte; (5) que el revisor confirme los arreglos de esta tanda; (6) subir la versión de `paneles` o confirmar que su cambio puede esperar. |
| Veredicto | **PASS con condiciones**, 0 críticos y 0 altos abiertos para Mac. Lo escribe la sesión que hizo los arreglos (no un revisor externo): que quien publique lo confirme. |

## 2026-10-15 · metodo 0.40.1 → 0.40.2 (commit 3f9cafe) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | Lo que entra a `estable` después de `2d52ac7` (metodo 0.36.3): metodo 0.37.0 a 0.40.1 y `paneles` 0.3.0 (39 archivos, 3.790 líneas; el diff sin pruebas, 2.488 líneas) más el arreglo 0.40.2 (`3f9cafe`, unión del PR 12). |
| Revisión independiente | Revisor de seguridad de solo lectura sobre el diff completo y `unir-a-main` entero (otros archivos solo por el diff): 0 críticos · 1 alto · 4 medios · 7 bajos. Sin `shell=True`, `eval`/`exec`, llamadas de red nuevas, secretos impresos ni hooks que se modifiquen solos. |
| Corregido en 0.40.2 | Medio 2: `unir-a-main` no une nada si no existe la lista de repos permitidos (en la máquina de un cliente no existe). Bajo 11: los textos de `--revisado-por` y `--sin-pruebas` se limpian (sin saltos de línea ni caracteres de control, largo tope). Probado: 17 pruebas de `unir-a-main` (2 nuevas) y suite completa 994 OK, 5 salteadas. |
| Abierto: alto 1 | Las opciones `--ok-fernando`, `--revisado-por` y `--sin-pruebas` de `unir-a-main` las puede pasar cualquier proceso; la única barrera es el permiso de la app. **Solo aplica donde existe la lista de repos permitidos (la Mac de Fernando); en una máquina de cliente el programa no une nada.** No se acepta como riesgo: queda como trabajo de rediseño (el sello atado al commit por controles que se comprueban solos y un informe de revisor independiente) en `Tech/.claude/PENDIENTES.md`. |
| Abiertos: medios 3, 4, 5 | Pruebas de la rama con el entorno completo; zona sensible sin `.mcp.json`, `package.json` ni hooks de git; el panel puede subir hasta la carpeta madre. Mismo pendiente. |
| Abiertos: bajos | 6, 7, 8, 9, 10, 12 del informe: texto de excepciones sin tope, `.env.example` con rellenos, `.gitignore` propuesto, `write_text` y `html.escape`, normalización en `delegar.py`, alias de series. Mismo pendiente. |
| Límites (lo NO comprobado) | No corrieron `npm audit`, `pip-audit` ni la búsqueda de claves en el historial (el catálogo no tiene lock ni `requirements`). Revisión parcial de `register.tsx`, `estructura.py`, `arrancar-check.py`, `cerrar-check.py` y `delegar.py` (solo por el diff). Nada se ejecutó en vivo contra los bypass descritos. Gemini no pudo hacer la revisión (modo sin pantalla); la hizo `security-reviewer`. |
| Veredicto | **PASS con condiciones** para lo que corre en las máquinas de clientes: 0 críticos y 0 altos abiertos para ellos. El alto 1 sigue abierto para la Mac de Fernando. Lo escribe Tech con la revisión de arriba (no la hizo quien arregló). |
## 2026-10-15 · metodo 0.40.2 → 0.41.1 y base-segura 0.14.2 → 0.14.3 (commit ca15c25) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | `metodo` 0.41.1: R12 pasa a pedir `docs/PRD.md`, `docs/decisiones.md` y `docs/planes/` en toda caja (con o sin código); `estructura.py arreglar` y `completar` crean el esqueleto con instrucciones, sin pisar nada; las excepciones escritas valen también para R12; el `CLAUDE.md` base dice dónde va cada cosa. `base-segura` 0.14.3: una sección en la plantilla `CLAUDE-empresa.md`. |
| Revisión independiente | Un revisor de seguridad de solo lectura sobre `estructura.py`: 0 críticos, 0 altos, 3 medios, 3 bajos, 2 informativos. Medios: (H1) escritura fuera de la caja si `docs/` es un enlace; (H2) `arreglar` ignoraba la excepción de R12; (H3) una ruta ocupada cortaba el recorrido con un error. Bajos: H5 (nombre con saltos de línea), H6 (R12 daba por cubierto algo que el plan no crea), H4. |
| Arreglos (en este commit) | H1/H3: `crear_nuevo` se niega si una carpeta del camino es un enlace o si saldría de la caja, y no corta el recorrido (queda como pendiente). H2: el plan respeta la excepción de R12. H5: `nombre_limpio`. H6: R12 sigue pendiente si falta algo que el plan no crea. Pruebas nuevas para cada uno. **Los arreglos no los volvió a revisar el revisor.** |
| Pruebas | Suite completa de metodo sobre `f93a872`: **1002 OK**, 5 salteadas, 0 fallas. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. Dibujo `estructura.html` regenerado con el generador del script. |
| Límites (lo NO comprobado) | H4 (`completar` escribe `CLAUDE.md`, ajustes y `.gitignore` con `write_text`, que sigue un enlace roto) ya existía y no se tocó. Ruido del aviso de arranque («Falta: 0 cosas ✗» cuando solo hay avisos): sin cambiar. Un `.gitignore` viejo de empresa/área sin `!/docs/` no sube los documentos nuevos. No se corrieron escáneres de librerías (el script usa solo la biblioteca estándar). No probado en Windows. |
| Veredicto | **PASS con condiciones**, 0 críticos y 0 altos abiertos. Lo escribe la sesión que hizo el cambio (no un revisor externo): que quien publique lo confirme. |


## 2026-10-15 · paneles 0.3.0 (commit 3f9cafe) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | `plugins/paneles` de 0.2.0 a 0.3.0: `hooks/register.tsx` (+234 líneas), `types/index.d.ts` y pruebas. Los tres paneles (Uso, Pendientes, Tareas) solo leen archivos de la carpeta y ejecutan `git` de solo lectura; no escriben ni mandan nada afuera. |
| Revisión independiente | La misma revisión de solo lectura de metodo 0.40.1 (informe del 2026-10-15; ver la entrada de `metodo 0.40.1 → 0.40.2`). Sobre `register.tsx`: sin `shell=True` ni `eval`, `process.run` con argumentos separados, `git` sin fsmonitor, sin llamadas de red, sin hooks que se auto-registren más allá de los del propio plugin. 0 críticos y 0 altos en paneles. |
| Abierto: medio 5 | El panel sube hasta 3 carpetas madre para buscar `PENDIENTES.md` y `tareas.json`: puede mostrar la lista de otro proyecto (confidencialidad entre proyectos). Va a la lista de pendientes de Tech (C117). |
| Límites (lo NO comprobado) | `register.tsx` se leyó solo por el diff y por tramos (no entero); no se probó en vivo; no corrieron `npm audit` ni la búsqueda de claves en el historial. |
| Veredicto | **PASS con condiciones**: 0 críticos y 0 altos abiertos; el medio 5 queda pendiente. Lo escribe Tech con la revisión de arriba (no la hizo quien programó los paneles). |



## 2026-10-15 · metodo 0.41.1 → 0.42.0 y paneles 0.3.0 → 0.3.1 (commit 9e4a0b2) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | 16 archivos, +1.490/−256 líneas. `unir-a-main` reescrito: ya no existen `--revisado-por`, `--ok-fernando` ni `--sin-pruebas`; el programa mira qué toca (zona sensible leída de `main`, nunca de la rama), arma una copia limpia leyendo git sin filtros, lanza un revisor IA sin herramientas, pregunta con Touch ID/contraseña (solo Mac; fuera de Mac la respuesta es «no»), corre las pruebas aisladas (sin red, sin escribir fuera de la copia, sin leer la carpeta personal, sin ejecutar nada de la copia) y deja un sello. Además `scripts/zona-sensible.py` (más patrones, también en subcarpetas) y `paneles` (ya no sube a carpetas madre). `paneles` 0.3.1 es solo el arreglo de las carpetas madre (lee archivos y corre `git` de solo lectura; sin escritura ni red). Corre solo en la Mac de quien une a `main` (hoy Fernando); no corre en clientes salvo que tengan `unir-a-main.txt`. |
| Revisión independiente | (1) Según `docs/SELLO-UNIR-A-MAIN.md` y el CHANGELOG, un revisor de solo lectura leyó 0.41.0 y dejó 4 altos, corregidos acá; **ese informe no lo reverifiqué**. (2) Para este registro, Gemini (`agy-delegar --revisar`, solo lectura) revisó el estado final del código: 2 altos declarados, de los cuales **verifiqué uno y lo refuté** (ver «Verificado a mano») y el otro cae en 0.44.0. Sin `shell=True`, `eval` ni `os.system` en `unir-a-main` (grep propio). |
| Verificado a mano | **Firmlink APFS (Gemini: alto) — REFUTADO.** Probé en esta Mac un perfil con `deny file-read* (subpath "$HOME")` y leí un archivo de prueba por `/Users/<u>/…` y por `/System/Volumes/Data/Users/<u>/…`: las dos rutas dan «Operation not permitted». El sandbox compara la ruta canónica. **Symlink en `copia_limpia` (bajo):** el destino del enlace no se valida, pero los enlaces se crean al final, el enlace en sí debe quedar dentro de la copia y el sandbox niega leer la carpeta personal; no permite escribir fuera. Queda como bajo. **`zona-sensible.py` sin `--no-ext-diff` (bajo):** corre en CI de GitHub sobre el checkout, no en la Mac del cliente; endurecer en la próxima versión. |
| Pruebas | `test_unir_a_main.py`: **67 OK** (69 s) sobre `845b7cf` (que contiene `9e4a0b2`). `scripts/tests` y suite completa de metodo: control `controles` del PR de este registro. `verificar-metadatos`: TODO COINCIDE. Grep de clientes: 0. |
| Abierto | (a) **No se probó el sandbox contra un caso sin el bloqueo** de `launchd`/`cfprefsd` (lo dice el propio documento: solo «un `launchctl submit` no deja tarea»). (b) **Pendiente fuera del catálogo:** `~/.claude/settings.json` deja a la sesión editar la copia viva de `unir-a-main` y su lista sin permiso (decisión de Fernando/Tech, no de este cambio). (c) El sello es un rastro, no una firma. (d) Fuera de Mac no hay aislamiento completo (pregunta siempre). (e) El revisor IA puede ser engañado: por diseño solo endurece. |
| Límites (lo NO comprobado) | No leí línea por línea las 765 líneas de `unir-a-main` (diff completo + secciones del sandbox, copia limpia y entorno; el resto por Gemini y por las 67 pruebas). No probé la pantalla de Touch ID ni el revisor real (las pruebas usan dobles). No corrieron `npm audit`/`pip-audit` ni búsqueda de claves en el historial. `register.tsx` solo por diff; no probado en vivo. |
| Veredicto | **PASS con condiciones**: 0 críticos y 0 altos abiertos. Cierra el alto 1 y los medios 3, 4 y 5 del registro de 0.40.2 (el medio 5 por diff de `register.tsx`, sin prueba en vivo). Lo escribe Tech con revisión de Gemini + verificación propia; la revisión de 0.41.0 es de segunda mano. |


## 2026-10-15 · metodo 0.42.0 → 0.43.0 (commit 73a476a) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | 9 archivos, +592/−6. Hook nuevo `PostToolUse` (Edit, Write, MultiEdit, NotebookEdit, Bash) que llama a `ediciones.py registrar` y anota en `<config de Claude>/state/ediciones/<sesión>.jsonl` qué archivos tocó la sesión; `cerrar-check` lo usa para que los archivos sin guardar de OTRA sesión avisen y no frenen el cierre. **Corre solo, en cada herramienta, en la Mac del cliente.** Opción nueva `cerrar-check --ajeno <ruta>`. |
| Revisión independiente | Gemini (solo lectura) sobre `ediciones.py`, `hooks.json` y `cerrar-check.py`: 0 críticos, 0 altos; 2 medios (ver «Abierto»). Mi lectura de `ediciones.py` entero: el id de sesión se valida (`[A-Za-z0-9_-]{1,80}`) antes de usarse de nombre de archivo; `git` con lista de argumentos, `--no-optional-locks`, `core.fsmonitor=false` y tope de 2 s; el registro y su carpeta quedan en 0600/0700; la limpieza borra solo dentro de su carpeta; el hook nunca imprime ni frena (`try/except` + `exit 0`). |
| Pruebas | `test_cerrar_check_ajenos.py`: **5 OK** (134 s) sobre `845b7cf` (contiene `73a476a`). `test_cerrar_check_sesiones.py` (20 pruebas) y la suite completa: ver el control `controles` del PR de este registro (mismo árbol). Grep de clientes: 0. |
| Abierto: medio 1 | **Una sesión puede dar sus propios archivos por ajenos** con `--ajeno <ruta>` (el registro gana solo si ella los editó con una herramienta que el registro vio) o cambiando la variable `CLAUDE_CODE_SESSION_ID`. Es una decisión de diseño documentada en el encabezado de `ediciones.py`, y una sesión engañada ya puede decir «cerré todo» sin esto; el cierre no es una barrera de seguridad sino de orden. El veredicto final de `cerrar-check` imprime cuántos archivos se dieron por ajenos «a mano». No hay arreglo propuesto salvo que se quiera tratar el cierre como control. |
| Abierto: medio 2 | `git` de `cerrar-check` (y del registro de `arrancar-check`) no pasa `-c core.fsmonitor=false` (sí lo hace `ediciones.py`). Ver 0.44.0, mismo patrón, ahí con más alcance. |
| Abierto: bajo | `anotar_confiable(reanudar)` (línea 116) anota la huella del REANUDAR antes de saber si el cierre salió limpio. **Viene de 0.30.1, no de este cambio.** Gemini lo marcó medio; lo bajo porque la huella solo sirve para que el arranque muestre un resumen que dejó ese `/cerrar`. |
| Límites (lo NO comprobado) | No probado en Windows. El hook no se probó instalado en una sesión real (las pruebas lo invocan por la línea de comandos). Límite documentado por el autor: lo que otra sesión cambió con un script que no nombra el archivo no se atribuye. `npm audit`/`pip-audit` no aplican (solo biblioteca estándar). |
| Veredicto | **PASS con condiciones**: 0 críticos y 0 altos. Lo escribe Tech con revisión de Gemini + lectura propia de `ediciones.py`; no la hizo quien lo programó. |


## 2026-10-15 · metodo 0.43.0 → 0.44.0 (commit dff1eff) — PASS con condiciones
| Control | Resultado |
|---|---|
| Alcance | 10 archivos, +266/−3. `sesiones_hijas.py` (nuevo) **solo lee** los JSON de la app de escritorio (`claude-code-sessions/*/*/local_*.json`) y corre `git status --short` en la copia propia (`worktreePath`) de cada sesión hija; `arrancar-check` y `cerrar-check` imprimen qué sesiones se pueden archivar sin preguntar y se niegan a que el REANUDAR ofrezca archivar. **Nunca archiva nada**: lo hace la sesión con su herramienta. Corre en `/arrancar` y `/cerrar`. |
| Revisión independiente | Gemini (solo lectura): **1 alto declarado** (ver «Abierto»), el resto sin hallazgos. Mi lectura de `sesiones_hijas.py` entero: sin `shell=True`; `subprocess` con lista, `timeout=20`; los ids salen de JSON y solo se imprimen; las regex son lineales. |
| Abierto: medio 1 (Gemini: alto) | `bloqueos_de` corre `git status` en `worktreePath` **sin `-c core.fsmonitor=false`** (`sesiones_hijas.py:87`; igual en `git()` de `cerrar-check.py` y `arrancar-check.py`). Si el `.git/config` de esa copia trae un `core.fsmonitor` malicioso, git lo ejecuta **fuera de cualquier sandbox** al abrir `/arrancar` o `/cerrar`. Verificado leyendo: el hueco existe. **Lo bajo de alto a medio** porque para explotarlo hace falta poder escribir antes el `.git/config` de una copia propia (un `git clone` no trae esa configuración; hay que tener escritura local), y es la misma clase de amenaza que `unir-a-main` ya cierra. Es una brecha de endurecimiento real. **Arreglo propuesto (no aplicado, por instrucción):** anteponer `["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]` a todos los `git` de `sesiones_hijas.py`, `cerrar-check.py` y `arrancar-check.py`, con una prueba. Va a una versión 0.45.1. |
| Comportamiento (no es un fallo) | Las hijas «libres» se archivan **sin preguntar**; las que tienen informe sin leer, informe sin entregar (≤14 días) o cambios sin guardar quedan retenidas. Es una decisión de producto de Fernando; un archivado de más corta el canal con una hija. |
| Pruebas | `test_archivado_hijas.py` (4 pruebas) y la suite completa: ver el control `controles` del PR de este registro (mismo árbol, `845b7cf`); no las corrí por separado hasta el final. Grep de clientes: 0. |
| Límites (lo NO comprobado) | No probado contra datos reales de la app (las pruebas usan JSON armados); la forma del JSON de la app puede cambiar sin aviso (el código lo tolera: lista vacía). No probado en Windows. |
| Veredicto | **PASS con condiciones**: 0 críticos y 0 altos tras mi verificación; el medio 1 (fsmonitor) queda abierto con arreglo propuesto. Lo escribe Tech con revisión de Gemini + lectura propia. |


## 2026-10-15 · metodo 0.44.0 → 0.45.0 (commit 845b7cf) — PASS
| Control | Resultado |
|---|---|
| Alcance | 7 archivos, +124/−12. Regla 24 (`Llamame:`): `reglas.py` suma `aviso_nombre`, que **solo lee** la ficha personal con dos regex y escribe una línea en el aviso de arranque; la plantilla `REGLAS-DEL-METODO.md` suma la regla. No escribe archivos nuevos ni ejecuta nada. |
| Revisión independiente | Gemini (solo lectura): sin hallazgos de seguridad; regex lineales (sin ReDoS) y escritura atómica ya existente en `sincronizar`. Mi lectura del diff: el texto del nombre se imprime al arranque como dato para el modelo (un `Llamame:` malicioso en la ficha podría intentar meter instrucciones en el aviso; es contenido del propio usuario en su propia carpeta, mismo nivel de confianza que su `CLAUDE.md`). Observación menor: separar nombres por « y » parte un nombre compuesto («Ana y Luis» cuenta 2 personas), que es el comportamiento buscado. |
| Pruebas | Suite completa de metodo sobre `845b7cf` (`test_reglas.py`, 13 pruebas, incluida): resultado del control `controles` del PR de este registro. `verificar-metadatos`: TODO COINCIDE. Grep de nombres de clientes: 0. |
| Límites (lo NO comprobado) | No probado con una ficha real de cliente. No probado en Windows. |
| Veredicto | **PASS**: sin hallazgos de seguridad. Lo escribe Tech con revisión de Gemini; no la hizo quien lo programó. |

### 2026-10-16 · metodo 0.46.0 (commit 9877e3e) — PASS

*El cierre y el arranque hacen lo resoluble; `cierre_repo.py` nuevo.*
| Ítem | Resultado |
|---|---|
| Qué cambia | `arrancar-check.py`, `cerrar-check.py` y `sesiones_hijas.py`: cada ✗ de una hija trae la acción exacta y la caché de herramientas (`.omc/`, `__pycache__`, `.DS_Store`) ya no cuenta como trabajo; `cierre_repo.py` (nuevo): `estado` y `volver` para repos que no unen solos; textos de `arrancar` y `cerrar`; `zona-sensible.py` agrega `--no-ext-diff` a dos `git diff`. Diff real revisado: `6e06c17..9877e3e` (13 archivos). |
| Superficie nueva | `cierre_repo.py volver` ejecuta `git checkout <rama base>` y reescribe `.claude/prompts/REANUDAR.md` tras el cambio de rama; se niega si hay commits sin subir o cambios sin guardar. Todo `subprocess` va con lista de argumentos (sin shell), `-c core.hooksPath=/dev/null -c core.fsmonitor=false`. Los comandos `gh pr …` los emite como texto la skill; el script no los corre. Sin red, sin borrados, sin `--force`/`reset --hard`. |
| Verificación | Revisión independiente de solo lectura (`agy-delegar --revisar`, Gemini) sobre el diff pegado: PASS, 0 críticos. Hallazgos leídos contra el propósito: `git checkout -q <rama>` sin `--` (bajo; la rama sale de `origin/HEAD` o de un argumento local, falso positivo; endurecible en una versión futura); escritura de `REANUDAR.md` (intencional y confinada); `--no-ext-diff` y `core.hooksPath`/`fsmonitor` fortalecen. Cupo de Codex agotado el día de la revisión. |
| Metadatos / clientes | verificar-metadatos: TODO COINCIDE (ver controles del PR) · grep de clientes: 0 |

### 2026-10-16 · paneles 0.3.1 → 0.4.0 (commit 69bf067) — PASS

*Cuarto panel «Actividad»: qué agente, subagente o skill se activó y quién lo lanzó.*
| Ítem | Resultado |
|---|---|
| Qué cambia | `paneles/hooks/register.tsx` suma el panel Actividad (hooks `SubagentStart`/`SubagentStop`, `agent.spawn`, herramienta `Skill`, comando `/actividad`). Es el ÚNICO panel que escribe: una línea JSON por activación en `<carpeta de Claude>/actividad/AAAA-MM-DD-<sesión>.jsonl`. |
| Qué guarda | Tipo, nombre (80 caracteres como máximo), hora, id corto de sesión (solo letras, números y guiones), carpeta, id del agente y del padre. Nunca el pedido, la descripción ni los argumentos (probado en `tests/actividad.test.ts`). |
| Superficie nueva | Escritura en `actividad/` dentro de la carpeta de Claude del propio usuario (`CLAUDE_CONFIG_DIR` o `$HOME/.claude`); la ruta no incluye nombres de agentes ni de skills. Sin red, sin subprocesos, sin `eval`. Los dibujos (Bicho y luciérnaga) son cadenas SVG fijas sin datos del usuario. |
| Verificación | Revisión independiente de solo lectura (`agy-delegar --revisar`, Gemini) de los 7 puntos: no guarda contenido · no escribe fuera de `actividad/` · no manda nada afuera · nombre raro no rompe el archivo · SVG fijos · archivo hostil no ejecuta ni cuelga · dos sesiones no se pisan: **7 de 7 PASS, 0 altos**. Hallazgos leídos contra el propósito: id de sesión sin filtrar (arreglado: solo `[A-Za-z0-9_-]`), recursión del árbol sin tope (arreglado: 8 niveles), `push(...)` con muchas líneas (arreglado: bucle). Quedan aceptados: lectura y reescritura del archivo de la sesión (un archivo por sesión y por día; las escrituras de un mismo proceso se serializan) y una skill usada antes del primer mensaje va a `sin-sesion` (solo cosmético). |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE · `controles` y `zona-sensible` en verde en los PR 29 y 30 (OK de Fer por commit) · el pie «sin activarse» no aparece en clientes (depende de un informe que solo tiene Fernando). |
| Límites (lo NO comprobado) | No visto abierto en la app de un cliente. En la terminal los bichitos son símbolos de texto. Las 2 pruebas viejas de Tareas y Pendientes ya fallaban en `main` antes de este cambio. |
| Veredicto | **PASS**: sin hallazgos de seguridad. Lo escribe Tech con revisión de Gemini; no la hizo quien lo programó. |

### 2026-10-16 · metodo 0.46.0 → 0.48.0 (commit 388b6da) — PASS con condiciones

*Cuatro versiones de metodo en un solo registro: 0.47.0 y 0.47.1 (recordatorio del nombre, regla 24), 0.47.2 (estado del Puente Gemini en `radar.py hoy`) y 0.48.0 (el control de estructura mira el contenido, R13-R18). `paneles` queda en 0.4.0.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff real `a5e93fb..388b6da`: 4 PR de código (#27, #32, #34, #28). `388b6da` contiene a `45fee9f`, `82d9cf2` y `4dca887`; `plugin.json` de metodo = 0.48.0 y el de paneles = 0.4.0 (no incluye paneles 0.5.0). |
| Superficie nueva | (1) Hook `UserPromptSubmit` + `scripts/recordar-nombre.py`: lee solo `<carpeta de Claude>/CLAUDE.md` y repite el nombre de la línea `Llamame:`; sin red, sin subprocesos, sin escritura. (2) `radar.py`: `puente_gemini_texto()` lee `~/.cerebro/puente-gemini.json` (tope 64 KB) y suma una frase. (3) `estructura.py`: controles R13-R18 que solo leen y avisan; resuelven rutas citadas con `.exists()`, sin abrirlas. |
| Verificación | Dos revisiones independientes de solo lectura. Hook del nombre (0.47.0): subagente revisor, sin hallazgos altos; sus 2 medios (variable `CLAUDE_CONFIG_DIR` vacía que leía la carpeta de trabajo; nombre impreso sin filtro) y 2 bajos (BOM, consola de Windows) se arreglaron en 0.47.1 (12 pruebas). `radar.py` y `estructura.py` (0.47.2 y 0.48.0): Gemini con el diff pegado (`agy-delegar --revisar`), sin hallazgos altos. Hook probado en una sesión limpia (`claude -p` con carpeta de configuración temporal y `--plugin-dir`): el evento `UserPromptSubmit` devolvió la línea con el nombre. |
| Hallazgos que quedan | Medio: `_lee` de `estructura.py` carga el archivo entero sin tope de tamaño (DoS local con un archivo enorme en un repo propio). Bajo: `puente_gemini_texto` no captura `AttributeError` si el JSON no es un objeto; el arranque de sesión sigue si falla (`radar.py hoy` se corta, el hook tiene `|| true`). Bajo: el nombre del hook y la lectura de `CLAUDE.md` salen del archivo del propio usuario; no escalan privilegios. A corregir en una versión próxima. |
| Caso sin el archivo del Puente Gemini | Probado: sin `puente-gemini.json` o con el archivo roto, `puente_gemini_texto()` devuelve vacío y `radar.py hoy` no menciona el puente. |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE. `controles` y `zona-sensible` en verde en los PR #27 y #32 (OK de Fernando por commit). Grep de nombres de clientes: 0. |
| Límites (lo NO comprobado) | No se corrieron escáneres de librerías (el código usa la biblioteca estándar). No probado en Windows real ni en una ficha real de cliente. `controles.sh` local falla `nombres-en-ci` por falta del secreto `NOMBRES_PROHIBIDOS` fuera de CI; lo corrió el CI. |
| Veredicto | **PASS con condiciones**: sin hallazgos altos. Condición: cerrar el tope de `_lee` y el `AttributeError` en la próxima versión. Lo escribe Tech con revisión independiente; no la hizo quien lo programó. |

### 2026-10-16 · metodo 0.49.0 → 0.49.1 (commit bf1de6f; orden encendido por defecto; revisado en la rama como 25d8482, que el squash reemplazó por bf1de6f) — PASS con condiciones

*Un solo cambio de comportamiento: `aplicar_encendido()` pasa de «apagado salvo que exista `aplicar:true`» a «encendido salvo que diga `aplicar:false`». No se agrega código nuevo que escriba en disco.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff sobre `plugins/metodo`: `estructura_orden.py` (`estado_encendido()` nuevo, `aplicar_encendido()` lo usa, texto del estado), `estructura.py` (solo el texto de ayuda), pruebas, `ESTRUCTURA.md`, CHANGELOG, versión 0.49.1 en `plugin.json`, `marketplace.json` y README. Sin hooks nuevos: lo engancha el aviso de arranque ya instalado. |
| Superficie | Quien recibe 0.49.1 sin tener `metodo-orden.json` pasa a tener el arreglo automático ENCENDIDO (lo describe la entrada 0.48.0 → 0.49.0). Se apaga por escrito con `orden-config --apagar` (`aplicar:false`). Archivo ilegible, roto, que no es un objeto, o con un `aplicar` que no es verdadero/falso → APAGADO (decisión: ante la duda no se escribe en las cajas). Una ausencia del archivo es el único caso «sin dato» que enciende. |
| Condiciones del revisor de 0.49.0 | Se mantienen TODAS y el código que las sostiene no cambió: (a) lista de sensibles por denegación (`SENSIBLES`), (b) `--verificado-por` es texto libre (solo grupo 2, que sigue sin aplicarse solo), (c) tope de tiempo de `semanal` solo entre cajas. Estado: **siguen abiertas**; con el encendido por defecto pasan a valer para toda máquina que reciba 0.49.1, incluida la de un cliente. Quedan como condición a cerrar en la próxima versión. |
| Windows | Sin rutas POSIX nuevas: `archivo_config()` usa `Path`; la lectura distingue «no existe» (`FileNotFoundError`) del resto de errores de disco. No probado en Windows real. |
| Verificación | Pruebas nuevas en `test_estructura_orden.py`: sin archivo = encendido, `{}` = encendido, `aplicar:false` = apagado, `aplicar:true` = encendido, archivo corrupto/vacío/no-objeto/valor raro/ilegible = apagado, los comandos escriben `aplicar:false`/`true` y dicen el caso, `semanal` sin archivo arregla solo, y apagado no cambia nada. Se actualizaron las pruebas que daban por hecho el apagado por defecto. |
| Metadatos / clientes | `verificar-metadatos` y `controles.sh` locales corridos antes del PR (ver el PR). Grep de nombres de clientes: 0. |
| Límites (lo NO comprobado) | No se probó con la aplicación encendida en una máquina de cliente ni sobre un árbol grande. No se midió el tiempo total de una pasada. No probado en Windows real. |
| Veredicto | **PASS con condiciones**: sin hallazgos altos nuevos; condiciones (a), (b) y (c) abiertas y ahora aplicables a clientes. Es zona sensible (corre solo en la compu del cliente): necesita el OK de Fer para ESE commit. Lo escribe Tech; no lo programó quien lo escribe. |

### 2026-10-16 · metodo 0.48.0 → 0.49.0 (commit e386e71) — PASS con condiciones

*Un solo cambio de código: el bucle de orden (C140, PR #35), nuevo `scripts/estructura_orden.py` y 5 subcomandos en `estructura.py`. Viene APAGADO por defecto.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff real `388b6da..e386e71` sobre `plugins/metodo`: `estructura_orden.py` (539 líneas, nuevo), `estructura.py` (+33), pruebas `test_estructura_orden.py` (305 líneas), `ESTRUCTURA.md`, CHANGELOG y versión. `plugin.json` de metodo = 0.49.0 en ese commit. No cambia hooks: lo engancha el aviso de arranque ya instalado, una vez por semana. |
| Superficie nueva | (1) Subcomandos `auto`, `aplicar <id> --verificado-por`, `deshacer <id>`, `resumen` y `orden-config`. (2) Con la aplicación ENCENDIDA (`metodo-orden.json` en la carpeta de Claude, `orden-config --encender`; apagado por defecto) escribe en las cajas de la persona: reescribe una ruta citada en `CLAUDE.md`, crea documentos del molde y avanza una caja atrasada con `merge --ff-only`; un commit por arreglo, con `--no-verify` y sin firma. (3) Registro `registro.jsonl` en la carpeta de datos del plugin. No usa la red, no hace push, no borra ni mueve nada. |
| Protecciones leídas en el código | Árbol ocupado (índice bloqueado, merge/rebase a mitad, rama distinta de la principal, sin rama) → no toca. Archivo con cambios sin guardar → no toca. Enlace simbólico o ruta que sale de la caja → no toca. Reescribe solo la cita entre comillas invertidas y no las líneas históricas; vuelve a correr el control y, si no pasa, restaura el texto. `deshacer` usa `revert` con `--abort` si hay conflicto, y para la caja atrasada `reset --keep` solo si no hay commits posteriores; exige un sha de 40 hex del registro. Lo deshecho no se reaplica solo. Toda llamada a git sale de `ejecutar_git` (`core.fsmonitor` apagado, tope de 10 s por llamada). Los hallazgos de grupo 3 (sensibles, borrar o mover, caja sin repositorio, claves versionadas) se omiten siempre. |
| Condiciones del revisor | (a) **Lista de sensibles por denegación**: `SENSIBLES` es una lista de fragmentos de ruta; cualquier archivo que no coincida se trata como seguro. Un archivo que corre solo y no esté nombrado queda dentro de lo que se arregla solo. Condición: pasarla a lista de permitidos (solo `CLAUDE.md` y `docs/`) o ampliarla antes de encenderlo en máquinas de clientes. (b) **`--verificado-por` es texto libre**: `aplicar` acepta cualquier cadena no vacía, así que el grupo 2 no prueba que una segunda IA haya verificado. Condición: tratarlo como declaración de quien lo corre, nunca como control; no automatizarlo. (c) **Tope de tiempo**: el límite de 20 s de `semanal` se mira solo entre cajas; dentro de una caja pesan el `git log -n 3000` y los `ls-files`, cada llamada con tope de 10 s pero sin tope total. Condición: tope total por caja, o medir en un árbol grande antes de encenderlo. |
| Verificación | Lectura completa del código del diff (esta entrada) y pruebas del repo (`test_estructura_orden.py`) en verde en el CI del PR #35. El revisor independiente fue pedido por la sesión coordinadora; sus tres condiciones son las de la fila anterior. |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE · `controles` y `zona-sensible` en verde en el PR #35 · grep de nombres de clientes: 0. |
| Límites (lo NO comprobado) | No se probó con la aplicación encendida en una máquina real ni sobre un árbol grande. No se midió el tiempo total de una pasada. El bucle queda apagado: encenderlo es decisión de cada persona. |
| Veredicto | **PASS con condiciones**: sin hallazgos altos mientras esté apagado. Condiciones: las tres de la fila «Condiciones del revisor», a cerrar antes de encenderlo fuera de la Mac de Fer. Lo escribe Tech; no lo programó quien lo escribe. |

### 2026-10-16 · paneles 0.4.0 → 0.5.1 (commit e386e71) — PASS

*Dos versiones en un solo registro: 0.5.0 (panel único «Tareas y pendientes») nunca se promovió a `estable`; 0.5.1 le devuelve tres protecciones que 0.5.0 había perdido.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff real `388b6da..e386e71` sobre `plugins/paneles`: `hooks/register.tsx` (reescrito), pruebas, `requisitos.md`, `types/index.d.ts`, CHANGELOG, `plugin.json` = 0.5.1. Verificado: ese commit lleva `GIT_SEGURO` y los topes (ver abajo). |
| Superficie nueva | Dos paneles («Tareas» y «Pendientes») pasan a uno solo. Sigue leyendo `.claude/tareas.json` y `.claude/PENDIENTES.md` de la carpeta de la sesión o de la raíz de su repo, y llama a `git` solo en lectura para los «Cambios». Actividad no cambió. Sin red, sin claves. |
| Protecciones leídas en el código | Todas las llamadas a `git` pasan por `GIT_SEGURO` = `--no-optional-locks -c core.fsmonitor=false -c core.untrackedCache=false`: un repo ajeno con `core.fsmonitor=<comando>` no ejecuta nada al abrir el panel. La lista se busca solo en la carpeta de la sesión y la raíz de su repo, no en carpetas madre. Topes: `MAX_TEXTO` 300.000 caracteres, `MAX_FILAS` 500, `MAX_TAREAS` 200, `MAX_CAMBIOS` 8. Pruebas por cada una (47 según el CHANGELOG). |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE · `controles` y `zona-sensible` en verde en el PR #37 · grep de nombres de clientes: 0. |
| Límites (lo NO comprobado) | No se abrió en la app de un cliente. 0.5.0 (commit 868806d) NO está cubierto: sin las protecciones y no debe promoverse solo. |
| Veredicto | **PASS**: sin hallazgos; 0.5.1 restaura lo que 0.5.0 había perdido. Lo escribe Tech; no lo programó quien lo escribe. |

### 2026-10-17 · metodo 0.49.1 → 0.49.2 (commit 4f33ff1; C150, PR #44) — PASS con condiciones

*Cambios: el resumen de `estructura.py revisar` cuenta los avisos; reglas nuevas R19-R21 en `estructura_equipo.py` (solo lectura); control de catálogo `scripts/pasos-manuales.py` dentro de `controles.sh`.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff real `57c767d..4f33ff1`: `estructura.py` (+23), `estructura_equipo.py` (nuevo, 260 líneas), pruebas (`test_estructura.py`, `test_estructura_equipo.py`), `ESTRUCTURA.md`, CHANGELOG, versión 0.49.2 en `plugin.json`, `marketplace.json` y README; y fuera del plugin `scripts/pasos-manuales.py`, su archivo de excepciones, `controles.sh`, `zona-sensible.py` y `scripts/tests/test_pasos_manuales.py`. No cambia hooks: lo engancha el aviso de arranque ya instalado. |
| Superficie nueva | (1) `estructura_equipo.py` corre en cada pasada de `revisar` (aviso de arranque y `/cerrar`). SOLO LEE: carpetas de agentes y skills, `plugins/cache`, `.mcp.json`, `~/.claude.json`, `settings*.json`. De las configuraciones de MCP conserva únicamente los NOMBRES de servidor; los valores (llaves, tokens, variables de entorno) se leen al parsear el JSON pero nunca se guardan ni se imprimen (prueba `test_nunca_muestra_valores_de_llaves`). Sin red, sin escritura, sin subprocesos, sin POSIX. (2) El resumen nuevo cambia solo texto; el código de salida es el mismo. (3) `pasos-manuales.py` solo lee archivos del repo y corre en el CI del catálogo, no en la compu del cliente. |
| Protecciones leídas en el código | Todo el bloque R19-R21 va aislado: si falla, `estructura.py` agrega un aviso y las demás reglas siguen (nunca rompe un arranque). Las expresiones regulares construidas con nombres de carpeta usan `re.escape`. JSON roto o ilegible → se ignora ese archivo. El control `pasos-manuales.py` ignora entradas de excepción sin motivo escrito y marca como error un `hooks.json` inválido. Un cambio a las excepciones o al control es zona sensible (agregado a `zona-sensible.py`). |
| Condiciones | (a) **Tiempo**: R19-R21 recorren la caché de plugins con `glob` en cada caja; no se midió en una máquina con muchos plugins ni dentro del tope de 5 s del hook (la pasada completa por las cajas de la Mac de Fer terminó sin cortes, pero la semanal ya tiene su propio tope). Medir antes de promover si el cliente tiene una caché grande. (b) **Falsos positivos de R21**: detecta citas por texto («MCP x», «conector x») con lista de palabras excluidas; son solo avisos, pero pueden molestar. Se ajusta con la lista `PALABRAS`/`NUBE` si aparecen. (c) **Control de pasos manuales**: se basa en frases y herramientas conocidas; no ve un paso manual escrito con otras palabras ni una dependencia de Mac fuera de `hooks.json`. Es una red de contención, no una garantía; la prueba real sigue siendo la de disparo en una máquina limpia. |
| Verificación | CI del PR #44: `controles`, `tests` en macOS, Ubuntu y Windows (Python 3.9 y 3.12) y `comando del hook con bash` en las 3 plataformas, todos en verde; `zona-sensible` pendiente de la etiqueta de Fer para el commit e48a234 y resuelto antes de la unión. Pruebas nuevas: 18 de R19-R21, 15 del control, 2 de resumen. Corrida de las reglas sobre las cajas reales de la Mac de Fer: solo avisos, sin falsos positivos de R20/R21 tras ajustar. |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE (en el CI). Grep de nombres de clientes en los archivos del PR: 0. |
| Límites (lo NO comprobado) | No probado en un Windows real (sí en el runner `windows-latest`). Sin revisor independiente: la misma sesión que programó el cambio escribió esta entrada; lo cubren las pruebas y el CI, pero no una segunda lectura. No se midió el tiempo en una caché de plugins grande. |
| Veredicto | **PASS con condiciones**: sin hallazgos altos; condiciones (a), (b) y (c) abiertas. Es zona sensible (corre solo en la compu del cliente): necesitó el OK de Fer para ESE commit. |


### 2026-10-17 · metodo 0.49.2 → 0.49.3 (commit b15a945; C147, PR #43) — PASS con condiciones

*Cambio (el título del squash dice 0.49.2 pero trae 0.49.3): en Windows `ajustes-windows.py` también deja `env.FORCE_AUTOUPDATE_PLUGINS="1"` (lo que `al-dia.sh` hace en Mac). Es zona sensible: corre solo en la compu del cliente.*
| Ítem | Resultado |
|---|---|
| Alcance | Diff real `bacb4b6..b15a945`: `plugins/metodo/scripts/ajustes-windows.py` (+9 −5), `scripts/tests/test_lanzadores_windows.py` (+40), CHANGELOG, versión 0.49.3 en `plugin.json`, `marketplace.json` y README. Sin hooks nuevos ni archivos nuevos: lo lanza `al-dia-auto.sh` (una vez por día, solo en Windows). |
| Superficie | Escribe una clave más en `<config de Claude>/settings.json`: `env.FORCE_AUTOUPDATE_PLUGINS="1"`, variable de Claude Code ya aprobada (misma que `al-dia.sh:122-127` en Mac). Efecto: se actualizan solos los paquetes de los catálogos que el cliente tenga agregados, sin pedir confirmación. En `env` solo hay variables con prefijo de la herramienta (la prueba `test_en_env_solo_variables_con_prefijo_de_la_herramienta` lo fija). |
| Protecciones leídas en el código | Mismo mecanismo que las reglas deny: copia previa `settings.json.antes-arneses` (una vez), escritura a archivo temporal que se vuelve a leer y reemplaza el original solo si la clave quedó puesta, idempotente (si ya vale «1» no escribe ni imprime), no toca otras claves. JSON ilegible o que no es un objeto → no se toca y avisa con ✗. Un valor distinto de «1» se corrige. Se apaga borrando la línea de `env`. |
| Condiciones | (a) Nadie lo probó en un Windows real con la app de escritorio; solo en el runner `windows-latest` y en simulación (`METODO_SO_PRUEBA`). (b) Si el cliente usa la terminal en vez de la app, la clave no cambia nada (no es riesgo). (c) Con la variable puesta, un paquete del catálogo con un defecto llega solo a la compu del cliente: la protección es la rama `estable` (48 h detrás de `main`) y esta compuerta. |
| Verificación | CI del PR #43 en verde (`controles`, `tests` en macOS, Ubuntu y Windows con Python 3.9 y 3.12, `comando del hook con bash` en las 3 plataformas); `zona-sensible` resuelto con la etiqueta de Fer para el commit final de la rama. Pruebas nuevas: falta la clave → se pone y avisa; ya está → no cambia; valor distinto → se corrige sin tocar otras claves; sin `settings.json` → se crea; JSON roto → no se toca; solo variables con prefijo. Probado local con Python 3.9 y 3.12. |
| Metadatos / clientes | `verificar-metadatos`: TODO COINCIDE. Grep de nombres de clientes y personas en los archivos del PR: 0. |
| Límites (lo NO comprobado) | No probado en un Windows real. Sin revisor independiente: la misma sesión que programó el cambio escribió esta entrada. Los otros hallazgos Windows (reglas del método que no se sincronizan solas, chequeo mensual de seguridad) NO se arreglan acá: quedan descritos en `Tech/docs/2026-10-17-c147-windows.md`. |
| Veredicto | **PASS con condiciones**: sin hallazgos altos; condiciones (a), (b) y (c) abiertas. Zona sensible: necesitó el OK de Fer para ESE commit. |

### 2026-10-18 · metodo 0.50.2 (commit 4057376) — PASS

*Cambio revisado: todo lo que `metodo` trae desde la versión de `estable` (0.49.3, commit 29e95ec) hasta 4057376 (0.50.0 → 0.50.2; PR #56 y anteriores). Revisión de Tech en sesión aparte de quienes lo programaron. Diff real `29e95ec..4057376` limitado a `plugins/metodo` (18 archivos, ~1.300 líneas agregadas).*
| Ítem | Resultado |
|---|---|
| Alcance | `estructura.py` / `estructura_orden.py` (aviso de apertura que aconseja con costo y arreglo), `estructura_consejo.py` (nuevo), `cierre_repo.py`, `unir-pr` (nuevo), `verificar-modelo-hija.py` (nuevo), `hooks/hooks.json`, `skills/cerrar/SKILL.md`, recetas (`arneses.md`, `vercel-comentarios-en-pr.md`), `ESTRUCTURA.md`, CHANGELOG y pruebas. |
| Qué corre solo (comparado hook por hook contra `estable`) | Un solo hook nuevo: `PostToolUse` sobre `mcp__ccd_session__start_session` → `verificar-modelo-hija.py`. Está declarado en la `description` de `hooks.json` («Modelo de las sesiones hijas…»), no bloquea ni decide permisos, valida el nombre del modelo con una expresión regular estricta y solo devuelve texto de contexto; ante cualquier error calla. Ningún hook quitado ni cambiado; mismos eventos que antes. `estructura_consejo.py` guarda un registro de avisos ya vistos (`avisos-vistos.json`) en `CLAUDE_PLUGIN_DATA` o `~/.claude/metodo-estado/`, con escritura atómica; sin red. |
| `unir-pr` (superficie nueva) | Lo corre el paso de unión de `/cerrar` (encadenado) o a mano; **no** es un hook. Solo llama a `gh pr view/checks/merge` con lista de argumentos (sin shell), timeout de 60 s, `--squash`, sin `--force` ni borrar rama. Se niega a unir: PR en borrador, conflicto, controles en rojo, estado bloqueado, y **cualquier PR que toque lo que corre solo en la compu** (lista `SENSIBLE`: plist, LaunchAgents, instaladores, settings, hooks, `.github/`, `unir-pr` mismo) salvo la etiqueta `ok-fernando-<7 del commit>` atada al commit. En un repo sin controles ni unión programada hace unión directa: es el diseño buscado (Mand. V.5), no un hallazgo. |
| Escrituras en archivos | `estructura_orden.py` solo escribe el `CLAUDE.md` de la caja o `.md` dentro de `docs/` (lista de permitidos `puede_escribir`, excluye rutas sensibles y ocultas), verifica el resultado y restaura el texto si la prueba no pasa; ya existía en `estable`. `cierre_repo.py` vuelve a la rama base; se niega con commits sin subir o cambios sin guardar. |
| Secretos | Grep de patrones (`sk-`, `ghp_`, `AKIA`, `BEGIN … PRIVATE KEY`, `Bearer`, URLs con clave) sobre las líneas agregadas: 0 valores. Las coincidencias de «token/password/secret» son palabras en textos de aviso o nombres de archivos que el código *evita* (`.env`, `settings.json`). Las únicas URLs son ejemplos en pruebas (`github.com/org/repo`). |
| Nombres de clientes | `git grep -i -c` de la lista de nombres de clientes y personas (la del control del CI) sobre TODO el árbol de 4057376: 0 coincidencias. Sin nombres en las líneas agregadas del diff. |
| Red / ejecución | Sin `curl`, `wget`, `requests`, `urllib` ni `os.system`/`shell=True`/`eval`/`exec` en el código nuevo. Los `subprocess` son `git` y `gh` con lista de argumentos, sin shell. |
| Pruebas | `pytest` sobre `test_verificar_modelo_hija`, `test_estructura_consejo`, `test_estructura_orden`, `test_estructura`, `test_cierre_sin_pendientes`: **129 pasan**. |
| Metadatos | Versión 0.50.2 en `plugin.json` coincide con el título; `verificar-metadatos` y `controles` los corre el PR de este registro. |
| Límites (lo NO comprobado) | (a) `unir-pr` no tiene pruebas de comportamiento propias (solo una mención en `test_cierre_sin_pendientes.py`); se leyó línea por línea y se probó `--help`, pero no se ejecutó contra un PR real en esta revisión. (b) Detalle menor: `gh pr view --json files` devuelve como mucho 100 archivos; un PR de más de 100 archivos con un archivo sensible al final podría no verse en la lista. No es explotable sin permiso de escritura en el repo, pero conviene un tope («más de 100 archivos → pedir OK»). (c) No se probó en una Mac ni un Windows de un cliente; el hook nuevo no se ejecutó dentro de la app. |
| Veredicto | **PASS**: sin hallazgos altos ni críticos; (a) y (b) quedan como mejoras de la próxima versión. El hook y el script nuevos pasaron por zona sensible con la etiqueta `ok-fernando-<commit>` de Fer en los PR #54, #55 y #56 (verificado en GitHub). |

### 2026-10-18 · paneles 0.5.4 (commit 4057376) — PASS

*Cambio revisado: `paneles` desde `estable` (0.5.1, commit 29e95ec) hasta 4057376 (0.5.2 → 0.5.4; panel Actividad encendido y leyenda). Diff real `29e95ec..4057376` limitado a `plugins/paneles` (6 archivos, +205 −94).*
| Ítem | Resultado |
|---|---|
| Alcance | `hooks/register.tsx` (+157 −91), `types/index.d.ts` (un campo `leyendaAbierta`), pruebas `actividad.test.ts` y `uso.test.ts`, CHANGELOG, versión en `plugin.json`. |
| Qué corre solo | Nada nuevo: `register.tsx` ya era el registro del panel; no se agregan hooks ni scripts ni dependencias. Los imports siguen siendo solo `claude-code` y los tipos locales. |
| Red / ejecución / archivos | En las líneas agregadas: 0 coincidencias de `fetch`, `http`, `child_process`, `exec`, `spawn`, `fs.`, `process.env`, `eval`, `innerHTML`, `localStorage`. Sin escrituras. Las protecciones del check 0.5.1 (git con `GIT_SEGURO`, topes de texto/filas) no se tocaron en este diff. |
| Secretos / clientes | 0 valores en las líneas agregadas. grep de nombres de clientes y personas sobre el árbol de 4057376: 0. |
| Metadatos | Versión 0.5.4 en `plugin.json` coincide con el título. |
| Límites (lo NO comprobado) | Las pruebas del panel (TypeScript) no se ejecutaron en esta revisión: las corre el CI del catálogo. No se abrió el panel en la app de un cliente. |
| Veredicto | **PASS**: sin hallazgos; cambio de presentación sin superficie nueva. |

### 2026-10-19 · metodo 0.50.2 → 0.51.2 (commit d38b7ea; PR #59, #61 y #62) — PASS con condiciones

*Informe completo (alcance, qué corre solo, revisor independiente y límites) en `.claude/security-checks/2026-10-19-metodo-0.51.md`. `paneles` no cambió (0.5.4).*
| Ítem | Resultado |
|---|---|
| Qué corre solo | Dos hooks nuevos (`UserPromptSubmit` y `Stop` → `cierre-hijas.py`): sin red, sin shell, sin `eval`; escriben solo contadores y una marca por sesión en `<config>/state/cierre-hijas/`; el `Stop` corta con `stop_hook_active` y consume la marca (una sola corrección). `al-dia.sh` agrega `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` al `env` de `settings.json` con copia y validación (zona sensible: PR #62 con etiqueta `ok-fernando`). |
| Red / secretos / clientes | Único tráfico nuevo: `estructura.py remoto` (`git fetch`, a pedido). 0 valores secretos en las líneas agregadas; 0 nombres de clientes en el árbol. |
| Pruebas | 71 pasan (`test_cierre_hijas`, `test_estructura_molde`, `test_al_dia`). |
| Revisor independiente | Gemini (solo lectura): PASS con condiciones, sin críticos ni altos. |
| Límites | Hooks no probados dentro de la app real ni en Windows (el bloque de `al-dia.sh` usa `plutil`, solo Mac). |
| Veredicto | **PASS con condiciones**. Sin hallazgos altos ni críticos. |

### 2026-10-20 · metodo 0.51.2 → 0.51.3 (commit 7d37cc5; PR #64) — PASS con condiciones

*Informe completo en `.claude/security-checks/2026-10-20-metodo-0.51.3.md`. `paneles` no cambió (0.5.4).*
| Ítem | Resultado |
|---|---|
| Qué corre solo | Un programa nuevo en la máquina del cliente: `actions-consumo.py --aviso` (encadenado desde `arrancar-check.py`, tope 10 s, se apaga con `ACTIONS_CONSUMO_OFF=1`); solo lectura de la API de GitHub vía el `gh` de la persona, sin red propia; escribe solo un cache 0600 con minutos y nombres de sus repos privados, local. Ningún hook nuevo. |
| Inyección / secretos / clientes | `${{ }}` solo en `env:` de `controles.yml`; sin `eval`/`exec`; 0 valores secretos; 0 nombres de clientes en el árbol. Zona sensible (`.github/`): PR #64 con etiqueta `ok-fernando`. |
| Pruebas | 33 pasan (`test_actions_consumo`, `test_probado_en`, `test_workflow_lint`, `test_reglas`). |
| Revisor independiente | Gemini (solo lectura): PASS con condiciones, sin críticos ni altos. |
| Límites | No probado en la cuenta de un cliente ni en un Windows real. |
| Veredicto | **PASS con condiciones**. Sin hallazgos altos ni críticos. |

### 2026-10-27 · metodo 0.57.0 → 0.58.3 (commit 48117d100263a0f1ade8db584764c27fbd56a1c9; PR #88, #89, #90, #91, #93) — PASS

Revisión de solo lectura (agente `security-reviewer`, distinto del autor) del diff de código entre `estable` (6249215) y 48117d1: `delegar.py`, `codex-cupo`, `arrancar-check.py`, `cierre_estado.py`, `estructura*.py`, gitignore de fábrica. Sin hallazgos medios, altos ni graves.
- `delegar.py`: el nombre de modelo se valida (letras, números, `.`, `-`, `_`; no puede empezar con guion), el esfuerzo sale de una lista fija y el comando se arma por partes, sin shell.
- `codex-cupo`: solo lee registros locales, sin red.
- Bajo: `arrancar-check.py` copia el título de otra sesión dentro de una instrucción de renombrado (conviene quitarle las comillas); queda como mejora.
- Bajo (a propósito): `cierre_estado.py` ignora las sesiones hijas ya soltadas al cerrar.
- No se corrieron escáneres de dependencias ni de historial (no hay dependencias nuevas en el diff).

### 2026-10-27 · paneles 0.5.4 → 0.5.5 (commit 48117d100263a0f1ade8db584764c27fbd56a1c9; PR #92) — PASS

Misma revisión. `hooks/register.tsx` solo muestra texto del panel de pendientes («espera dato» / «espera OK»); no ejecuta comandos ni usa red. Sin hallazgos.

### 2026-10-30 · metodo 0.61.3 (commit 7c7a460f07fff71eb18b5ec0a7e5d184792804ad; PR #98 a #105) — PASS con condiciones

Alcance: diff entre el último check (a817a8ec, metodo 0.60.0) y 7c7a460: scripts de `metodo` (`reanudar_ruta.py`, `estructura_orden.py`, `contexto-reanudar.py`, `cierre_*`, `arrancar-check`, `cerrar-check`, `pendientes-check`, `estructura`), skills `arrancar`/`cerrar`/`crear-agente`, radar 0.61.1-0.61.3, `metodologias-agiles`, control `agentes-etiqueta` (`scripts/agentes-etiqueta.py`, `controles.sh`, `zona-sensible.py`) y los 43 agentes nuevos de `rubro-marketing` y `rubro-finanzas-legal`. Vía manual (solo librería estándar, sin lock de dependencias: npm audit / pip-audit n/a). Revisor distinto del autor: Gemini (`agy-delegar --revisar`, solo lectura, 65 archivos leídos); sus hallazgos se verificaron contra el código.
- Secretos: 0 patrones de claves en lo agregado (AKIA, sk_live, ghp_, sk-ant-, AIza, clave privada). Los scripts imprimen solo línea y archivo, nunca el valor.
- Clientes/proyectos: `git grep` de nombres de clientes en lo agregado = 0 (única mención de una herramienta de gestión, un caso de prueba genérico en `test_agentes_etiqueta.py`).
- Agentes nuevos (43): solo `.md`; sin hooks, scripts, HTML oculto ni caracteres invisibles; sin instrucciones de inyección; única URL: tres enlaces a sitios oficiales del Estado argentino (`rrhh-generalista-ar`).
- Scripts: `subprocess` con listas, sin `shell=True`, sin red; escrituras confinadas por lista blanca; `contexto-reanudar.py` carga solo un módulo hermano y trata el `REANUDAR.md` ajeno como datos (firma local), no como órdenes.
- Pruebas: 76 de los controles y la suite de `metodo` pasan; el control `agentes-etiqueta --publico` da OK sobre los 69 agentes del catálogo.
- Medio (condición): 13 agentes llevan `Bash` en `tools:` (12 nuevos más `marketing-analyst`, ya publicado); `auditor-de-tracking` dice «no instala nada» pero tiene `Bash`. Claude Code pide permiso al usuario en cada uso, por eso no es crítico; conviene quitarlo donde el agente no lo necesite.
- Bajo: 14 agentes nuevos terminan con «Casos de evaluación: ~/Proyectos/Tech/docs/…», ruta a una carpeta local privada (sin contenido; conviene quitar la línea). `marketing-analyst` nombra «Fernando» en el campo `origen` (ya estaba antes de este alcance).
- Límites: no probado en la máquina de un cliente ni en Windows; no se corrieron escáneres de historial de git completo.
- Veredicto: **PASS con condiciones**. Sin hallazgos críticos ni altos.

### 2026-11-06 · metodo 0.61.3 → 0.69.6 (commit 0993a914a4dd820ab6d783a34310f8dd06fb8dbb; PR #106 a #125) — PASS con condiciones

Alcance: lo agregado desde el último check aprobado (7c7a460) hasta metodo 0.69.5 (3fb326d) y el arreglo de 0.69.6. Revisores distintos del autor: `security-reviewer` (solo lectura) en cinco pasadas, cuatro con Opus y una con Sonnet, y Gemini (`agy-delegar --revisar`) en dos. Un hallazgo alto encontrado en este check se corrigió antes de aprobar.
- Corregido (0.69.1): el revisor automático del circuito corre sin herramientas, sin hooks, sin conectores y en una carpeta vacía; la guía de modelos lee solo el radar del paquete y filtra cada campo.
- Corregido (0.69.6): al delegar a otra IA, las guías que vienen del repo se limitan a archivos propios de su carpeta, sin enlaces, y van rotuladas como dato; no se cargan al revisar; todas las guías pasan el mismo control de claves que los archivos. El problema estaba desde 0.57.0.
- Secretos: 0 patrones de claves en lo agregado (la única coincidencia es la lista de patrones de un check anterior). Historial: 41 valores con forma de clave en 718 commits, ninguno en este rango; son ejemplos y pruebas. Clientes: `git grep` = 0. Caracteres invisibles: 0.
- Hooks: 23 comandos, todos fijos y entrecomillados; la única variable es la raíz del plugin. Sin `shell=True`, `eval`, `exec` ni `os.system` en lo agregado.
- Dependencias: `npm audit` 0 vulnerabilidades. `pip-audit` no corrió: `metodo` no tiene `requirements.txt`.
- Pruebas: `controles` de GitHub en verde sobre el arreglo; 1748 de `metodo`, con 2 cortes por tiempo en una máquina cargada que pasaron al repetirlas; 101 del vigía y 76 de controles OK.
- Medios abiertos, para próximas versiones: filtro de qué alertas puede cerrar solo el circuito; texto de IA en el aviso de arranque; configuración del circuito que puede lanzar programas; carpeta sin pruebas en `unir-a-main`; radar bajado de `main` con filtro parcial y fuentes sin lista de servidores; controles de lo que Codex toca en la carpeta real; archivos de filtros fuera de la zona sensible; pedidos armados con texto de un repo que eligen guías; escritura de marcas antes del registro en el circuito.
- Bajos: nombre propio del autor en textos públicos, descripción de hooks desactualizada y otros detalles sin riesgo directo.
- Límites: no probado en la máquina de un cliente, ni en un Windows real, ni en Cowork; `claude -p` con esas opciones y el aislamiento real de Codex no se comprobaron. El detalle completo queda fuera del repo.
- Veredicto: **PASS con condiciones**. Sin hallazgos críticos ni altos abiertos en el paquete.

### 2026-11-09 · metodo 0.69.6 → 0.70.0 (commit 5df4153fad0afce0b07c4e832e04a8ef3c7451c4; PR #129) — PASS con condiciones

Alcance: lo agregado desde el último check aprobado (0993a91) hasta metodo 0.70.0: el portero (`scripts/portero.py`, hook `UserPromptSubmit`, sus pruebas y su entrada en `hooks.json`) más dos sincronizaciones de skills sin código. Revisores distintos del autor: `security-reviewer` (solo lectura) en dos pasadas, una con Sonnet sobre el borrador (2 medios, corregidos antes de publicar: palabras del pedido en la rama «sin pieza» y texto de `mapa.json` sin filtrar) y una con Opus, en limpio, sobre lo publicado.
- Datos: el texto del pedido no se guarda ni sale de la computadora; el registro lleva solo palabras que están en el índice (≤6) y en la rama «sin pieza» ninguna. Sin red en el script. El `session_id` se sanea (no escapa de su carpeta); `cwd` solo se usa para sacar palabras.
- Ejecución: un solo subproceso, con lista fija y sin shell (`mapa.py actualizar`, una vez); la carga dinámica solo toma el `mapa.py` del propio paquete o del caché del catálogo. Un paquete apagado no se saltea: solo se sugiere `/plugin enable`, que escribe la persona.
- Secretos: 0 patrones de claves en lo agregado (3 coincidencias del buscador son etiquetas y textos de prueba). Clientes: `git grep` = 0. Caracteres invisibles: 0. Sin `shell=True`, `eval`, `exec` ni `os.system`.
- Hooks: 1 comando nuevo, fijo y entrecomillado, con `timeout` 5 y las tres variantes de Python.
- Dependencias: biblioteca estándar; nada que auditar. Pruebas: `controles` y `tests` de GitHub en verde en macOS, Ubuntu y Windows (21 pruebas del portero); disparo real comprobado en una sesión limpia.
- Medios abiertos, para la próxima versión: (1) la lista de caracteres permitidos en lo impreso admite espacios y «/» sin tope por campo: un paquete de terceros podría colar una frase en la línea (mitigado: sin saltos de línea, tope 220, y ese paquete ya corre sus propios hooks); (2) `mapa.py actualizar` se espera hasta 25 s dentro de un hook de 5 s y la marca de intento se escribe antes: pasarlo a proceso suelto o acortarlo.
- Bajos: la carpeta completa en el registro, lectura de stdin sin tope antes de cortar, permisos solo en archivos nuevos, estados por sesión que no se limpian, errores que solo quedan en `errores.log`, nombres reservados de Windows en `session_id`.
- Límites: no probado en la máquina de un cliente ni en Cowork; el revisor no ejecutó código. El detalle completo queda fuera del repo.
- Veredicto: **PASS con condiciones**. Sin hallazgos críticos ni altos.

### 2026-11-09 · metodo 0.70.0 → 0.71.0 (commit baa065718b9057ca461ed80d1793d82f36af477d; PR #130) — PASS con condiciones

Alcance: las reglas livianas de `metodo` 0.71.0: reglas al actuar (`scripts/reglas-al-actuar.py` y `.sh`, con las reglas del paquete y las opcionales del proyecto), reglas cortas del método, aviso de peso de las fichas (`scripts/reglas.py`, `scripts/guia_modelos.py`), plantillas `REGLAS-DEL-METODO*.md` y sus pruebas. Revisor distinto del autor: `security-reviewer` (solo lectura), sobre el código del PR.
- Hallazgos: 0 críticos · 0 altos · 1 medio y 4 bajos, todos arreglados dentro del mismo PR. El medio: texto de un repo clonado podía inyectar «reglas» en el freno. Arreglo: las reglas de `<proyecto>/.claude/reglas-al-actuar/` valen solo si la persona agregó esa carpeta a `<config>/metodo/reglas-al-actuar-proyectos.txt`; nunca pisan un nombre del paquete ni de la persona; tope total 8.000 caracteres; van rotuladas como «del proyecto». Pruebas: `test_regla_de_proyecto_sin_aprobar_no_vale`, `test_proyecto_no_pisa_una_regla_del_paquete`.
- Datos: nada sale de la computadora; el freno solo lee archivos locales y escribe su estado por sesión en `<config>/state/`. Sin red, sin secretos.
- Condición: en la primera sesión de un cliente con 0.71.0, verificar que el freno aparece una sola vez por acción (no en cada turno). Informe privado: `.claude/security-checks/2026-11-09-metodo-0.71.0.md`.

### 2026-11-10 · metodo 0.71.0 → 0.72.0 (commit d6dc407adb562c9746d2f9fdd235a4cdcf59525c; PR #134) — PASS con condiciones

Alcance: la lista de carpetas de agentes de `metodo` 0.72.0 (`scripts/raices_agentes.py`, nuevo; `mapa_lector.py`, `mapa.py`, `disparadores.py`, `skill-en-agente.py`, `herramientas-para.py` tocados; prueba `test_raices_agentes.py`, corregida para Windows en el PR #135). Revisor distinto del autor: `security-reviewer` (Opus, solo lectura) sobre el diff completo 68941a2 → d6dc407.
- Hallazgos: 0 críticos · 0 altos · 0 medios · 4 bajos, para la próxima versión: (1) un enlace simbólico dentro de `.claude/agents` de un repo clonado se lee entero y sin tope (arreglo: solo archivos reales bajo una raíz o bajo home, tope 64 KB); (2) `mapa.json` lleva el nombre de la carpeta del proyecto en `raiz`/`ruta` (lo tapa `nombres-prohibidos.txt` si existe; fuera de home, usar solo el nombre de la carpeta); (3) `glob.escape` para carpetas con `[` y aceptar solo `~`/`~/`; (4) el plan B de `herramientas-para` debe usar el módulo en vez de rutas a mano.
- Datos: nada sale de la computadora; solo se leen el encabezado de los `*.md` directos de cada carpeta listada (sin recorrer subcarpetas). Sin red, sin comandos nuevos, sin secretos. Escribir la lista exige ya poder escribir la config de Claude: no da un permiso nuevo.
- Dependencias: biblioteca estándar; nada que auditar. Pruebas: suite completa local en verde (1791); `controles` y `tests` de GitHub en el PR #135.
- Límites: no probado en la máquina de un cliente ni en Cowork; el revisor no ejecutó código. Informe privado: `.claude/security-checks/2026-11-10-metodo-0.72.0.md`.
- Veredicto: **PASS con condiciones**. Sin hallazgos críticos, altos ni medios.

### 2026-11-10 · metodo 0.72.0 → 0.73.1 (commit 072709c8d50af4df29c52708c5661828e97c6ac9; PR #137 y #138) — PASS con condiciones

Alcance: el aviso de salud de `metodo` (0.73.0, PR #137): `scripts/salud_conectores.py` (nuevo; avisa conectores sin firmar o caídos que se usan y paquetes que repiten piezas propias), su llamada desde `scripts/vigia/aviso.py`, la regla `reglas-al-actuar/lectura-web.md` y la descripción de `hooks/hooks.json`; más las correcciones de la revisión (0.73.1, PR #138). Revisor distinto del autor: `security-reviewer` (Opus, solo lectura); el diseño lo había revisado antes `critic`.
- Hallazgos: 0 críticos · 1 alto · 1 medio · 3 bajos, todos arreglados en 0.73.1 antes de promover. El alto: en Windows `which` mira primero la carpeta actual y se podía ejecutar un `claude.cmd` de un repo ajeno (arreglo: se ignora la carpeta del proyecto, `NoDefaultCurrentDirectoryInExePath=1` y la medición arranca desde la carpeta personal). El medio: `carpeta_segura()` no resolvía enlaces simbólicos ni miraba los ajustes del proyecto (arreglo: `realpath`, `.mcp.json` en la carpeta y sus madres, ajustes que cambian servidores o entorno; carpetas propias en `metodo/salud-carpetas-propias.txt`). Bajos: nombres del disco filtrados antes de llegar al contexto de Claude, candado atómico (`O_EXCL`), regla de lectura web sin direcciones con claves o internas hacia `r.jina.ai`.
- Datos: nada sale de la computadora salvo lo que ya hace `claude mcp list`. De los transcripts solo se guarda ruta, tamaño, fecha y conteo por servidor (nunca texto); de `settings.json` solo se usa la clave `enabledPlugins`; no se lee `~/.claude.json` ni archivos de claves. No apaga ni cambia nada solo.
- Dependencias: biblioteca estándar; nada que auditar. Pruebas: 19 de `test_salud_conectores.py`, método completo 1802, vigía 101, controles 76; `controles` y `tests` de GitHub en los dos PR; disparo real con `claude -p --plugin-dir` (la línea sale en el contexto de arranque).
- Límites: no probado en un Windows real (las pruebas con `claude` falso se saltean allí); `claude mcp list` no ve los conectores de claude.ai y no se inspeccionó por dentro; el revisor no ejecutó código ni `git diff`. Informe privado: `.claude/security-checks/2026-11-10-metodo-0.73.0.md`.
- Veredicto: **PASS con condiciones**: condición = en la primera sesión de un cliente con 0.73.1, como mucho 2 líneas de salud y ninguna sin nada para atender; probarlo en la primera máquina Windows real.

### 2026-11-12 · metodo 0.74.0 → 0.75.0 (rama claude-catalogo/claude-api-clientes) — PASS con condiciones
- Qué: `scripts/claude-api.py` + `claude_api_base.py`, skill `usar-credito-api`, regla `credito-api-claude`: cada persona gasta el crédito de SU API de Claude con SU llave (Llavero de macOS, Administrador de credenciales de Windows, libsecret; variable solo como último recurso en Linux) y SUS topes (`<config>/metodo/claude-api.json`, por defecto US$5/corrida, US$20/día, crédito US$20).
- Revisores (solo lectura, no escribieron el código): `security-reviewer` con `fable-security-check` y `code-reviewer`. Hallazgos: 0 críticos · 1 alto de llave (la subida de planillas miraba una variable vieja y una llave real podía ir a un servidor LOCAL de prueba) · 2 altos de plata y control (búsquedas que pasan el peor caso; «subir topes solo en terminal» engañable) · medios y bajos; todos arreglados o declarados antes de unir, con pruebas.
- Límites declarados: los topes y la privacidad frenan a una sesión que se porta bien, no a un programa que lee el llavero o edita los archivos; el freno de verdad es el límite de gasto en la consola de Anthropic (la skill lo recomienda). Variables que redirigen límites, gasto o «no entrenar» valen solo en modo prueba.
- Pruebas: 41 de `test_claude_api_clientes.py` (3.12 y 3.9); en Windows de CI, Administrador de credenciales real. Real en Mac: guardado en el Llavero con llave falsa y una llamada de centavos.
- Segunda vuelta (los dos revisores): código APROBAR; seguridad sin FLAG crítico. Cerrados además: confirmación de topes sin terminal no se cuelga, candado vencido sin devolución, mensaje para llaves de administración, lista de sensibles por variable solo en pruebas, invisibles fuera también sin herramientas. Declarados: `CLAUDE_CONFIG_DIR` (variable oficial de Claude Code) y la confirmación por terminal (regla de conducta, no barrera).
- Veredicto: **PASS con condiciones**: CI verde en las tres plataformas y OK de zona sensible.

### 2026-11-16 · metodo 0.73.1 → 0.75.0 (commit 2569814797ff185c6a20c974655dde80d75bde18; PR #144 y #145; cubre también 0.74.0) — PASS con condiciones
- Qué: revisión independiente de todo lo que cambió en `plugins/metodo` desde 0.73.1: «sesión principal = PM» (0.74.0, `scripts/agente-principal.py`, su hook de apertura y los textos de `crear-agente`, plantillas y recetas) y el crédito de la API para cada persona (0.75.0, `scripts/claude-api.py` y `claude_api_base.py`, skill `usar-credito-api`, regla `credito-api-claude`). La anotación anterior de 0.75.0 la hicieron revisores de la misma sesión del autor y no traía el commit revisado, por eso esta entrada la reemplaza como la que cuenta para `estable`.
- Revisores (distintos del autor, solo lectura, lectura propia sin apoyarse en los informes previos): dos `security-reviewer` (opus) con las skills `fable-security-check` y `agent-skills:security-and-hardening`, uno por pieza. Sin hallazgos de nivel crítico en ninguna de las dos. No pudieron correr código ni `git diff`: revisaron la versión final de los archivos del commit indicado.
- Comprobado aparte por quien coordina: 41 pruebas de `test_claude_api_clientes.py` (1 omitida fuera de Windows) y 78 de `test_agente_principal.py` en verde; nombres de clientes en el árbol: 0; los puntos 1, 2, 3, 5 y 7 de abajo se confirmaron leyendo el código.
- Bien (con evidencia en el código): la llave no va en argumentos de comandos ni en el registro, los errores pasan por `limpiar()`, la dirección es fija a la API de Anthropic sin proxies ni redirecciones (la de prueba solo acepta `127.0.0.1`/`localhost` y una llave de prueba), subprocesos sin shell, límites y gasto con escritura atómica y permisos 0600, reserva del peor caso bajo candado; `agente-principal.py` valida el nombre del PM (`^pm-[a-z0-9-]+$`), rechaza enlaces simbólicos, no toca `permissions`, `hooks`, `env` ni `enabledPlugins`, escribe atómico, no actúa si el JSON está roto y deshacer restaura solo lo suyo; el hook corre el script del plugin y no código del repo.
- Abiertos (ninguno se arregló en esta entrada; van a un 0.75.1 de la sesión de Tech):
  1. Alto, claude-api: gasto, límites, «no entrenar» y carpetas sensibles se anclan a `CLAUDE_CONFIG_DIR` y a la carpeta personal (`HOME`/`USERPROFILE`) sin restringirlos al modo prueba; una sesión o un repo ajeno (bloque `env` de su ajuste de proyecto, ya con la carpeta aprobada) puede redirigirlos y reiniciar los topes o apagar el filtro. Arreglo: anclar a la carpeta del usuario del sistema, no al entorno.
  2. Medio, claude-api: `METODO_CLAUDE_API_ALMACEN=variable`, `_SERVICIO`, `_CUENTA` y `_RADAR` valen fuera del modo prueba (cambian de dónde sale la llave o qué script se corre). Arreglo: solo en modo prueba, y «variable» solo en Linux sin almacén.
  3. Medio, claude-api: búsquedas web y código sin `max_uses` por defecto (decisión de Fer del 2026-11-12) pueden pasar el tope de la corrida; el crédito se controla una vez, antes de llamar. Arreglo: tope por defecto y no seguir una continuación si el gasto real más el peor caso la pasa.
  4. Medio, claude-api: la llave se puede leer con una línea de Python importando el módulo o con las herramientas del sistema que el freno anti-secretos no cubre (la skill ya lo declara); la respuesta del modelo solo lleva el aviso de «material, no órdenes» cuando hubo web.
  5. Medio, agente-principal (Windows): `git` se llama por nombre y en Windows se busca primero en la carpeta actual; un repo bajado con un `git.exe` en su raíz correría al abrir la sesión (el hook corre después de aceptar la carpeta, según la documentación oficial de hooks). El mismo patrón está en otros scripts del paquete. Arreglo: resolver `git` por ruta completa fuera de la carpeta del proyecto, como ya se hizo con `claude` en `salud_conectores.py`.
  6. Medio, agente-principal: un repo ajeno con un único `pm-*.md` pasa a ser el jefe de la sesión sin aprobación y la marca queda fuera de `git status`; además `model:` y `skills:` están permitidos. Arreglo: no activarlo solo si el repo tiene remoto, o exigir la marca de `/metodo:crear-agente`.
  7. Medio-bajo, agente-principal: la copia previa del ajuste local queda en `<config>/metodo/agente-principal-copias/` con los permisos del sistema (normalmente 0644) y nunca se borra; alcanza con guardar el valor anterior de la clave `agent`, o `chmod 0600`. Bajos: el hook agrega `Agent` a `tools:` del PM versionado; sin candado contra Claude Code al reescribir el ajuste; `NaN`/`Infinity` aceptados al leer el JSON.
- No verificado: Windows y Linux reales, la confirmación de terminal de verdad (las pruebas la simulan), el parser real de la cabecera de agentes de Claude Code, `privacidad.py`, `guias.py`, `radar.py` y el freno anti-secretos (solo la parte del Llavero); no corrieron escáneres de dependencias (el paquete usa solo biblioteca estándar) ni se revisó el historial de git.
- Límites declarados: los topes de gasto y la privacidad frenan a una sesión que se porta bien, no a quien lee el llavero o edita los archivos; el freno de verdad es el límite de gasto en la consola de Anthropic, que la skill recomienda poner.
- Veredicto: **PASS con condiciones**: condición = 0.75.1 con los puntos 1, 2 y 5 arreglados (y una prueba por cada uno) antes de la siguiente publicación y, mientras tanto, límite de gasto puesto en la consola de Anthropic por cada persona que use `claude-api`. Detalle técnico completo, con líneas y cómo se explota cada punto: informe privado fuera del repo (no se publica mientras haya puntos abiertos).

### 2026-11-16 · metodo 0.75.0 → 0.76.0 (commit 7cf2d557d337b714ce3c3c259bbbce00144e32d0; PR #148, revisado antes de unir como 96a7eab) — PASS
- Qué: `scripts/radar.py` lee `<CEREBRO_HOME>/saldos-ia.json` (lo escribe un programa local de la persona) y suma a `radar.py hoy` el estado real de las IA de pago por uso con la edad del dato; `elegir` salta un plan con saldo agotado y avisa el «sin dato». Pruebas nuevas: `tests/test_radar_saldos.py` (9).
- Revisor (distinto del autor, solo lectura): `security-reviewer` (opus) con la skill `agent-skills:security-and-hardening`. Sin hallazgos críticos, altos ni medios.
- Bien (con evidencia en el código): ningún texto del archivo llega al contexto de la sesión (estado de lista cerrada, números por `_num` que rechaza NaN, infinito, booleanos y valores enormes; nombres de constantes); sin red, sin ejecución, sin claves; `--json` de `elegir` solo agrega el diccionario que arma el radar.
- Arreglado antes de unir (2 bajos): JSON anidado a propósito (RecursionError) ya no tumba el arranque (`except Exception` + lectura acotada a 64 KB en una sola lectura); un «agotado» con vencimiento absurdo (más de 24 h o calculado en el futuro) pasa a «sin dato» en vez de saltar el plan para siempre. Una prueba por cada uno.
- No verificado: no corrieron escáneres de dependencias (el radar es solo biblioteca estándar); Windows y Linux reales.
- Veredicto: **PASS**. No resuelve los abiertos de la entrada de 0.75.0 (crédito de la API y agente-principal): siguen como condición para promover a `estable`.

### 2026-11-17 · metodo 0.76.0 → 0.76.1 (circuito.py: reintento del revisor mudo y `escalar_a_tech`; consejos de uso rehechos; receta arneses) — PASS
- Qué: `circuito.py` reintenta cada 2 días (máx. 3) los hallazgos trabados por silencio del revisor (nunca los rechazados), y acepta `escalar_a_tech` por familia; 12 resúmenes de consejos y 4 notas de la receta `arneses` (solo texto).
- Revisor (distinto del autor, solo lectura): `security-reviewer`. Sin críticos ni altos. 1 medio y 2 bajos, los 3 arreglados antes de unir: `escalar_a_tech` ya no esconde a la persona un hallazgo clasificado «seguridad»; los trabados viejos sin fecha se reintentan; el motivo del silencio queda en `historial_silencio`. 2 pruebas nuevas por esos puntos (53 en total, verdes).
- Bien (con evidencia): el reintento no rodea los topes de llamadas ni de USD por semana; no reabre lo que un revisor rechazó (`not rechazos`); no agrega datos de terceros a los pedidos a la IA; el dueño se valida contra `DUENOS`.
- No verificado: escáneres de dependencias (solo biblioteca estándar, sin dependencias); Windows y Linux reales.
- Veredicto: **PASS**.

### 2026-11-18 · metodo 0.76.2 → 0.76.3 (commit fd71af60e68fccf08f119c5bad841a4f07f5115b; PR #153) y escala-diseno-video 0.1.9 → 0.1.10 (6 skills de animación web sin código + receta `ui-web`) — PASS
- Qué: 6 skills copiadas sin cambios (5 oficiales de GreenSock, `github:greensock/gsap-skills@aed9cfd`, y `animation-vocabulary` de `github:emilkowalski/skills@64eb3de`; las dos MIT, con su licencia en cada carpeta) y el punto 2b de la receta `ui-web`. Solo texto: ningún programa ni hook cambia.
- Revisor (distinto del autor, solo lectura): `security-reviewer` sobre las 5 de GSAP y la receta: sin críticos, altos ni medios. Sin instrucciones ocultas ni pedidos de claves; todas las URLs son gsap.com; el único comando es `npm install gsap` y el mismo texto prohíbe un `.npmrc` con token. `animation-vocabulary`: leída entera y auditada antes de promoverla (sin dominios, comandos ni claves); la agregué después de esa revisión, también solo texto.
- Copias idénticas al origen: verificadas byte a byte contra la copia auditada de la Mac (`cmp`); licencias bajadas del repo de cada autor en el sha fijado. Sin nombres de clientes (`git grep` = 0).
- No verificado: escáneres de dependencias e historial (no hay dependencias ni código).
- Veredicto: **PASS**.

### 2026-11-23 · escala-diseno-video 0.1.10 → 0.1.11 (skill `anatomy`, con programas de ayuda) — PASS con reservas
- Qué: `anatomy` (`github:wheresryan22/anatomy@1482e84`, MIT, ~28.800 estrellas), copia recortada de 98 archivos. Trae programas `.mjs` que arman la figura y la revisan con Chrome local.
- Revisión (alguien distinto del autor del paquete; código ejecutable leído antes de promover): `spawn`/`execFile` solo con listas fijas de argumentos para abrir Chrome sin pantalla; red solo a 127.0.0.1; `rmSync` solo de carpetas temporales propias. El auditor automático marcó 6 críticos de inyección de comandos: leídos uno por uno, son falsos positivos.
- Quitado a propósito: `publish.mjs` (sube a una galería pública con force-push), pruebas, PDFs, agentes y flujos de GitHub del origen.
- No verificado: no se corrió la skill de punta a punta en una máquina limpia; escáneres de dependencias (no trae `package.json` con dependencias instaladas).
- Veredicto: **PASS con reservas** (código ejecutable de terceros, aunque acotado y leído).

### 2026-11-25 · rubro-finanzas-legal 0.4.1 → 0.5.0 (7 skills de análisis de mercado) y plugin nuevo yfinance 0.1.0 — PASS con reservas
- Qué: 7 skills de `github:himself65/finance-skills@a085078` (MIT, copiadas de una versión auditada; leídas enteras) y un plugin que registra el servidor `yfmcp==0.14.1` (PyPI, MIT, solo lectura, sin claves) con `uv tool run --exclude-newer`.
- Revisión (alguien distinto del autor del paquete): el auditor automático dio PASS en las skills; lectura completa sin hallazgos (solo `pip install` de yfinance/pandas/numpy, ya fijado a `==1.8.0`). Ninguna skill ni el servidor expone herramientas de órdenes, brokers ni claves (las herramientas del servidor son de consulta: precios, balances, estimaciones, opciones, noticias, screener). Reparos conocidos del servidor: sus dependencias son rangos mínimos (`yfinance>=1.8.0`, `mcp>=1.30,<2`, `matplotlib`, `tabulate`, `loguru`); se mitigan congelándolas con `--exclude-newer 2026-11-25`.
- Python: se verificó que yfinance 1.8.0 no se resuelve con Python 3.9 (necesita `curl-cffi>=0.17`, que pide 3.10 o más); las skills traen en `NOTA-LOCAL.md` cómo correr su código con `uv` y Python 3.12.
- Quitado a propósito: ningún lector de TradingView ni de redes sociales, ningún broker ni exchange (ver receta `herramientas-rechazadas`).
- No verificado: el servidor y el comando `uv` con Python 3.12 no se corrieron de punta a punta en una máquina limpia (en esta sesión el entorno bloqueó bajar y ejecutar paquetes de internet); las pruebas del plugin usan un `uv` falso. Sin escáner de dependencias.
- Veredicto: **PASS con reservas** (código de terceros descargado de PyPI la primera vez que conecta; versión y fecha de congelado fijas).

### 2026-11-25 · metodo 0.76.4 (commit 2120fc2b2818) — PASS
- Alcance (lo que corre en las máquinas de los clientes en ese commit, PR #156): `metodo` 0.76.3 → 0.76.4; el plugin nuevo `yfinance` 0.1.0 (arranca solo, en cada sesión, un servidor de terceros); y las 7 skills nuevas de `rubro-finanzas-legal` 0.5.0 (texto que se ejecuta como instrucciones de Claude). Revisión de solo lectura por una sesión distinta de la que armó el paquete; no se ejecutó ni se instaló nada.
- `metodo` 0.76.4: el commit toca 3 archivos del paquete (`plugin.json`, `CHANGELOG.md`, `recetas/herramientas-rechazadas.md`: una fila de texto). Ningún script, hook ni `hooks.json` cambió (`git diff --stat` sobre `plugins/metodo`). PASS.
- `yfinance`: `.mcp.json` lanza `bash ${CLAUDE_PLUGIN_ROOT}/scripts/yfinance-mcp`; el script (17 líneas) usa `uv` de `~/.local/bin` o del PATH, hace `cd /` y `exec uv tool run --quiet --python 3.12 --exclude-newer 2026-11-25T00:00:00Z yfmcp==0.14.1`. Versión y fecha fijas como constantes literales; ningún dato de la persona ni de la red entra en la línea de comando; sin `eval`, sin `curl | sh`, sin escritura de archivos, sin claves. Única variable de entorno que cambia el comportamiento: `YFINANCE_UV` (elige el binario de `uv`; la define quien ya controla el entorno de la persona). PASS.
- Servidor `yfmcp==0.14.1` (lectura de la rueda publicada en PyPI, 1 sola rueda de 27 KB, subida 2026-11-16 —antes de la fecha de congelado—, sin retirar, sha256 empieza `09448b57…`; leída como zip, sin importarla): 5 módulos, sin `subprocess`, `os.system`, `eval`/`exec`, `pickle`, sockets, `open(`, lectura de variables de entorno ni URLs propias; la única red es la de `yfinance` hacia Yahoo; la única escritura es un gráfico WebP en memoria devuelto a Claude. Herramientas solo de consulta (precios, balances, estimaciones, opciones, noticias, screener); ninguna de órdenes, brokers ni claves. PASS.
- Skills: las 7 leídas enteras (texto, `references/` y `NOTA-LOCAL.md`; 57 archivos del commit revisados, sin caracteres invisibles ni bidireccionales, sin enlaces simbólicos, sin binarios). Lo único ejecutable es una línea `!` en 6 de las 7 skills (`sepa-strategy` no trae): un `python3 -c` de texto fijo que corre al cargar la skill; en 5 solo hace `import` de yfinance (y pandas/numpy) e imprime versiones, y en `options-payoff` pide el precio del índice `^GSPC` a Yahoo; ninguna usa variables ni datos de la persona. Aparte, 5 skills traen un bloque `pip install yfinance==1.8.0` (en dos, con `pandas` y `numpy` sin versión) que Claude puede correr. Ninguna lee cookies, llaves, `~/.ssh` ni archivos del usuario; ninguna pide claves. Las `NOTA-LOCAL.md` prohíben órdenes y asesoramiento personalizado. PASS.
- Reservas (no cambian el veredicto): (1) `uv` no verifica huellas: la rueda de `yfmcp` y las de sus dependencias se confían en PyPI el día de la primera descarga; `--exclude-newer` evita versiones nuevas pero no un reemplazo malicioso de una versión vieja. (2) Las dependencias de `yfmcp` son rangos mínimos (`yfinance>=1.8.0`, `mcp<2,>=1.30.0`, `matplotlib`, `tabulate`, `loguru`), congelados solo por fecha; en `stock-correlation` y `stock-liquidity` se instalan `pandas` y `numpy` sin versión. (3) Las noticias de Yahoo vuelven al modelo como texto de terceros: una nota puede traer instrucciones disfrazadas; las skills no dan permisos extra, pero conviene no ponerle encima herramientas que muevan plata. (4) El servidor y `uv` no se corrieron de punta a punta en una máquina limpia, y no hubo escáner de dependencias (`pip-audit` no corrió: no hay `requirements.txt` ni se instaló nada).
- Vía de escáneres: manual, motivo: el proyecto no tiene `package-lock.json` ni `requirements.txt` que escanear y no se instaló nada; la historia de git no se tocó en este commit. Claves en el commit: 0 (búsqueda por patrones de claves —AKIA, sk_live/test, sk-, ghp_, xox, llaves privadas, Bearer— sobre los 57 archivos: un solo archivo con coincidencia, `plugins/metodo/CHANGELOG.md`, y es texto anterior a este commit que nombra el patrón `sk_live_…`, no un valor).
- Complementa la entrada del mismo día de `rubro-finanzas-legal` 0.5.0 y `yfinance` 0.1.0 (la hizo la sesión que armó el paquete); esta es la revisión independiente que pide la compuerta de `estable` para `metodo`.

### 2026-11-27 · paneles 0.5.5 → 0.5.6 (commit 940e6d17bc4ddd6971c6d238a47d289a462a590e; PR #158) — PASS

Revisión de solo lectura (agente `security-reviewer`, distinto del autor) del diff `89ee97c..940e6d1` en `plugins/paneles` y de las partes de `hooks/register.tsx` que escriben o ejecutan. 0 hallazgos críticos, altos o medios; 1 bajo.
- Qué corre solo: nada nuevo que ejecute comandos o use red. `register.tsx` suma la corrección de estado contra la lista de agentes del motor (usa solo `id` y `status`) y anota solo `ev`, `id` y `s`; sin contenido ni pedidos. Los `git` con `GIT_SEGURO` ya estaban en 0.5.5.
- Escrituras: solo en `<config>/actividad/`; el id de sesión se filtra y sin sesión conocida no se escribe.
- Secretos y clientes: 0 en el plugin; 0 nombres de clientes en el árbol de 940e6d1.
- Bajo (queda como mejora): los refrescos se encolan de a uno; si uno tardara más de 5 s, la fila crecería mientras la sesión siga abierta (posible lentitud, sin riesgo para datos). Arreglo: no encolar si ya hay uno corriendo.
- Vía: `revision-seguridad`. npm audit y pip-audit no corrieron (sin `package.json` ni `requirements.txt`: no hay dependencias). Búsqueda de claves en el historial (800 commits, valores tapados): 41 coincidencias, ninguna en `plugins/paneles`; están en documentación y pruebas de otros paquetes y por su ubicación parecen ejemplos, **no verificadas una por una**.
- No comprobado: la revisión no ejecutó pruebas ni abrió el panel (las pruebas pasaron en la sesión autora, 55/55, y los controles del PR); no se verificó qué devuelve el motor real en la lista de agentes; `register.tsx` no se releyó entero línea por línea.
- Veredicto: **PASS**.

### 2026-11-27 · agent-skills @e997ac5 (diff 1401c8b → e997ac5, 267 commits) — PASS con condiciones

| Aspecto | Resultado |
|---|---|
| Qué cambia | Solo la entrada `agent-skills`: sha y versión 0.6.12 → 0.6.18. Suma la skill `accessibility-engineering`, el agente `accessibility-auditor` y el comando `/a11y`. Ninguna skill, agente ni comando borrado o renombrado. |
| Origen | `addyosmani/agent-skills` · MIT · sha fijo |
| Escáner | `skill-security-auditor`: 3 CRITICAL leídos uno por uno = falsos positivos (dos son reglas defensivas que citan «ignore previous instructions» como ejemplo a no obedecer; el tercero es una búsqueda de claves que solo lista nombres de archivo). |
| Hooks | El plugin no registra hooks; los scripts de `hooks/` siguen sin activarse. |
| Condiciones | El script de accesibilidad descarga con `npx` dos herramientas de versión fija: preguntar antes. Siguen las anteriores: preguntar antes de reset --hard, push, deploy, instalar paquetes o agregar MCP. |
| Límites (lo NO comprobado) | No se leyeron los 267 commits uno por uno: archivos agregados, escáner y búsqueda de patrones de riesgo en lo sumado. |

### 2026-11-27 · 25 skills externas puestas al día (rubro-marketing, rubro-estudio-arquitectura, rubro-conocimiento, escala-automatizacion, escala-desarrollo, escala-diseno-video) — PASS

| Aspecto | Resultado |
|---|---|
| Qué cambia | 16 de `coreyhaines31/marketingskills` @2bf95ed, 3 de `czlonkowski/n8n-skills` @ecdeca6, 3 de `kepano/obsidian-skills` @9c9560a (el autor movió la carpeta), `googlemaps/agent-skills` @e7538f3, `ui-ux-pro-max` @11ca2b3 y la ruta de origen de `ecommerce-email-marketing-builder` (contenido idéntico). `seo-audit` fusionada conservando los ajustes del catálogo. |
| Código | Solo `ui-ux-pro-max` trae código nuevo (`preview.py`, escribe una página local; sin red ni procesos). El resto es texto y datos. |
| Escáner | `skill-security-auditor` sobre las 25: 22 sin hallazgos o PASS; 3 CRITICAL (`ai-seo`, `n8n-mcp-tools-expert`) y 1 HIGH (`ui-ux-pro-max`) leídos = falsos positivos (estadísticas; credenciales que se devuelven sin datos; borrado de su propio temporal). |
| Advertencia | `google-maps-platform` ahora se activa con más pedidos (clima, lugares cercanos); en cada uso sigue bajando instrucciones de Google y enviando el parámetro `client=`. |
| Límites (lo NO comprobado) | No se leyó cada línea del texto: diff revisado por patrones de riesgo y escáner. No se probó en la app de un cliente. |

### 2026-11-27 · metodo 0.76.5 (commit c715d1379e3e; PR #161) — PASS
- Alcance: `metodo` 0.76.4 → 0.76.5, una regla nueva de solo texto (`plugins/metodo/reglas-al-actuar/leer-pdf.md`) más la versión en `plugin.json`, `marketplace.json`, `README.md` y `CHANGELOG.md`. Revisión de solo lectura (agente `security-reviewer`, distinto del autor); no se ejecutó ni se instaló nada. Confirmado con `git diff --stat c715d1379e3e^ c715d1379e3e`: 5 archivos, 25+/3−; en los dos JSON solo cambia la línea de versión; ningún script, hook ni `hooks.json` cambió.
- Motor: `patron: \.pdf$` es lineal (sin ReDoS) y `herramientas: Read` se compara con `fullmatch`; un regex inválido se descarta y cualquier error deja pasar. Las reglas del paquete no pasan por el tope de 8.000 caracteres ni por el filtro de patrón de las reglas de proyecto (a propósito: vienen del paquete revisado); esta pesa ~1,9k caracteres (lectura máxima 20k). Sin atajo nuevo.
- Contenido: trata el texto del PDF como datos y no como instrucciones. 0 claves (búsqueda por patrones de claves sobre `reglas-al-actuar/`), 0 caracteres invisibles, sin nombres de clientes (lo controla además `zona-sensible`).
- 2 hallazgos bajos, ninguno bloquea: el comando sugerido `markitdown "<archivo>.pdf"` usa comillas dobles, que no frenan `$()` en un nombre de archivo malicioso (lo mitiga que Claude lo escribe y la persona aprueba cada comando; propuesta: comillas simples y `--`); y el `>` puede pisar un `.md` que ya exista. Quedan para una versión futura.
- Vía de escáneres: manual, motivo: el cambio es solo texto, sin `package-lock.json` ni `requirements.txt`, no se instaló nada y no se tocó el historial de git.

### 2026-11-29 · metodo 0.76.6 (commit 2667c18e5ca5; PR #163) — PASS
- Alcance: `metodo` 0.76.5 → 0.76.6, una regla nueva de solo texto (`plugins/metodo/reglas-al-actuar/cupos-de-servicios.md`: antes de publicar en la nube, la cuenta de pedidos por día contra el límite del plan) más la versión en `plugin.json`, `marketplace.json`, `README.md` y `CHANGELOG.md`. Revisión de solo lectura (agente `security-reviewer`, distinto del autor); no se ejecutó ni se instaló nada. Confirmado con `git diff --stat 2667c18e5ca5^ 2667c18e5ca5`: 5 archivos, 30+/3−; ningún script, hook ni `hooks.json` cambió.
- Datos privados: sin nombres de clientes, rutas personales ni claves en los 5 archivos.
- Patrón (`patron:` línea 3): `(\S+\s+)*` alterna tramos sin y con espacio, que no se superponen: el peor caso es cuadrático en el largo del comando, nunca exponencial; los comandos los escribe Claude, no un tercero. No explotable en la práctica.
- Instrucciones: piden no apuntar pruebas a producción, no pasar a plan pago sin la persona y decir el costo antes de publicar. Nada desactiva controles.
- Falsos avisos conocidos (menor, no bloquea): como el patrón no exige palabra completa, puede saltar con un comando que nombre un servicio y diga «deploy» en otro lado (p. ej. un mensaje de commit). Frena una sola vez por sesión.
- Escáneres de dependencias: no aplican (el cambio no agrega ni cambia dependencias ni código ejecutable).

### 2026-11-30 · metodo 0.76.8 (commit b3d1ed32e95c; PR #166) — PASS
- Alcance: `metodo` 0.76.7 → 0.76.8, los 4 hallazgos bajos de la revisión de 0.72.0 (lectura de agentes de repos clonados): `raices_agentes.py`, `mapa_lector.py`, `skill-en-agente.py` (corre en un hook), `herramientas-para.py`, pruebas nuevas, versión y `CHANGELOG.md`. Revisión de solo lectura (agente `security-reviewer`, distinto del autor); no ejecutó código.
- Los 4 quedaron cerrados leyendo el código: solo archivos comunes con destino dentro de una carpeta confiable, tope de 64 KB y apertura sin bloqueo (FIFO); fuera de la carpeta personal se anota solo el nombre del proyecto; carpetas con `[` literales y `~otro` ignorado; lo que viene de un proyecto sale recortado y marcado como dato de terceros.
- Segunda mirada (commit a88120b de la rama): guarda en memoria las rutas reales de las carpetas confiables porque el hook pasaba de 0,17 s a 0,67 s (quedó en 0,20 s, medido por el autor). Se mantiene el PASS: no agranda la lista de lugares confiables.
- Cambio posterior a la revisión: solo el archivo de pruebas (fines de línea de Windows en la prueba del tope); ningún programa cambió después de a88120b.
- Riesgo residual aceptado: la carpeta personal entera es confiable, así que un repo clonado dentro de ella puede enlazar un agente a otro archivo de esa carpeta; de ese archivo solo se usarían `name` y `description` de su encabezado (deducido del código, no probado).
- Pruebas: controles y tests de GitHub en verde en Mac, Linux y Windows (Python 3.9 y 3.12). OK del dueño para la zona sensible: commit f700765.
- Vía de escáneres: manual, motivo: el cambio usa solo la biblioteca estándar de Python, sin dependencias nuevas ni `package-lock.json` / `requirements.txt`; el historial de git no se revisó con escáner.


### 2026-11-30 · metodo 0.77.0 (commit 22faa3b37d8a; PR #168) — PASS
- Alcance: `metodo` 0.76.8 → 0.77.0, `/metodo:whatsapp` nuevo: `scripts/whatsapp/whatsapp.py` (instalador, estado y hook `auto`), `buscar.py`, `documentos.py`, `scripts/whatsapp-auto.sh` (hook `SessionStart` nuevo en `hooks.json`), la skill, la regla al actuar `whatsapp-aceptacion.md` y 51 pruebas. Revisión de solo lectura (agente `security-reviewer`, Opus, distinto del autor), en dos pasadas; no ejecutó código.
- Primera pasada: FLAG leve, 4 medios y 2 bajos: la aceptación era un archivo que Claude podía escribir; un contacto podía llamarse «Vos» y parecer la dueña; el encierro de PDF aceptaba lectores dentro de la carpeta personal; la skill no prohibía guardar texto de WhatsApp en archivos; el estado mostraba el nombre de otro plist; la instalación en segundo plano no tenía candado ni pausa entre reintentos.
- Arreglos: la aceptación vale solo si coincide la huella del texto que vio la persona, más regla al actuar y regla en la skill; lo propio sale como `[YO]` y lo ajeno como `contacto «…»` y `chat «…»`; lectores de PDF solo en `/opt/homebrew` o `/usr/local`, nunca bajo la carpeta personal; regla de no guardar texto en archivos; candado e intento cada 6 h; carpeta fuera de Spotlight.
- Segunda pasada: PASS, los 6 cerrados; un bajo nuevo (nombre de grupo entre corchetes podía imitar a la dueña) arreglado en 1718fec con prueba.
- Verificado por el autor: el binario fijado (sha256 `feba9828…bdc7a`) es el que corre en la Mac de quien acompaña desde la auditoría de 2026-10-07, y sale del paquete oficial de la versión 0.4.2 (sha256 `d972f277…a048f`, el mismo que exige la fórmula de Homebrew de esa versión). Firma `org.openclaw.wacrawl` / `FWJYW4S8P8`. Lectura de PDF en el encierro probada en una Mac con un PDF inventado.
- Riesgo residual aceptado: Claude podría fabricar el archivo de aceptación (el freno avisa una vez, no es una barrera dura); lo que protege de verdad es que el copiador no lee nada sin el Acceso total al disco, que solo la persona da en Ajustes. Lo leído sale a Anthropic (lo dice la ventana). Solo Mac con chip Apple. `brew install poppler` sin versión fija (fórmula oficial de Homebrew).
- Cambio posterior a la revisión: solo 5a71ac1 (el candado de instalación no rompe donde no hay `fcntl`, para las pruebas de Windows); no cambia qué se instala ni qué se lee.
- Pruebas: controles y tests de GitHub en verde en Mac, Linux y Windows (Python 3.9 y 3.12). OK del dueño para la zona sensible: commit 5a71ac1.
- Vía de escáneres: manual, motivo: solo biblioteca estándar de Python, sin dependencias nuevas; el historial de git no se revisó con escáner.

### 2026-12-04 · metodo 0.78.0 (PR #172) — PASS con arreglos posteriores
- Alcance: `metodo` 0.77.0 → 0.78.0, circuito de mejora de las reglas en la computadora del cliente: `scripts/mejora-reglas.py` nuevo (solo biblioteca estándar, sin red ni IA), familia de fábrica `reglas` en `circuito.py`, línea en `vigia/aviso.py` (SessionStart), dos textos de `reglas.py`, la receta `recetas/mejora-reglas.md`, la línea fija en `scripts/zona-sensible.py` y 37 pruebas. Revisión de solo lectura (agente `security-reviewer`, Opus, distinto del autor), en dos pasadas; no ejecutó código.
- Primera pasada: FLAG, 2 altos, 3 medios, 4 bajos: una marca en una ficha confirmaba sola la sesión que arregla; la nota local se escribía en las reglas antes del revisor; `descartar` salteaba al revisor; el registro se leía fuera del candado; sin candado en Windows; títulos con saltos de línea; el aviso al catálogo podía llevar datos; copias sin tope y ruta del programa sin comillas; lectura sin tope de tamaño.
- Arreglos: la marca solo propone y la persona confirma UNA vez (`sesion --fijar`), solo cuentan cajas de primer nivel; la nota local queda pendiente hasta `confirmar`; `descartar` pasa por «a-confirmar»; lectura dentro del candado; candado exclusivo y reintento de reemplazo en Windows; títulos aplanados; advertencia antes de mandar al catálogo; máximo 5 copias y ruta citada; tope de 1 MB.
- Segunda pasada: los 9 cerrados; 2 medios nuevos, arreglados con prueba después de la revisión: (A) el revisor no veía el texto de la nota local: `hallazgos` lo muestra entero y la receta exige pasárselo y que lo cite; (B) un hallazgo medido del paquete con nota local volvía a «abierto» para siempre: con nota local no se vuelve a medir y queda cerrado como resuelto localmente. En el mismo arreglo, el autor encontró que un descartado se reabría en el ciclo siguiente (la prueba no miraba el estado): arreglado y la prueba lo mira. Sin tercera pasada (tope de 2 vueltas).
- Riesgo residual aceptado: el revisor es un nombre que escribe quien corre el comando (la misma sesión podría inventar otro); un proyecto bajado con `Función: ecosistema` puede quedar como candidato y un «sí» distraído fijarlo; el aviso para el catálogo no limpia datos solo (lo advierte).
- Pruebas: 37 de `test_mejora_reglas.py` y las de `circuito`, `reglas` y vigía en verde en local.

### 2026-12-04 · metodo 0.78.2 (rama claude-catalogo/vigia-duplicados) — PASS
- Alcance: `metodo` 0.78.0 → 0.78.2. Nuevo `scripts/vigia/actualizar_cli.py` (instala un CLI de npm del perfil del vigía en su lugar oficial, saca las otras copias de ese paquete y verifica que quede una sola; todo o nada) y fuente nueva del vigía `cli-duplicado` (solo lee, no ejecuta copias). Skill `vigia` y pruebas (`TestCliDuplicado`, `TestActualizarCli`, con npm y binarios falsos). Revisión de solo lectura (agente `security-reviewer`, Opus, distinto del autor), en dos pasadas, más dos pasadas de revisión de código (agente `code-reviewer`, Sonnet).
- Primera pasada: FLAG, 1 alto, 1 medio, 3 bajos: la tarea diaria podía instalar una versión recién publicada (cuenta del autor robada); podía tomar por «npm global» una copia de Homebrew o de un proyecto y borrarla; carrera en el bloqueo vencido; carpeta `@scope` ajena borrada al deshacer; perfil sin bloqueo.
- Arreglos: versión con menos de 3 días publicada no se instala sola (fecha por `npm view … time`, desde la carpeta personal; sin fecha, frena), `--sin-espera` solo con el sí de la persona a esa versión; solo se tocan copias con el formato de npm global y sin recibo de otro gestor (`INSTALL_RECEIPT.json`), en Mac/Linux nunca `node_modules` de un proyecto; bloqueo vencido apartado con nombre único y verificado; `@scope` solo si quedó vacía; el perfil lo escribe solo este script bajo su bloqueo.
- Segunda pasada: PASS; los 3 bajos que quedaban (`.npmrc` de proyecto, `scandir` al deshacer, carrera residual del bloqueo) arreglados después, con las pruebas en verde.
- Riesgo residual aceptado: los programas de instalación de npm (postinstall) siguen corriendo como con `npm i -g` (agregar `--ignore-scripts` puede romper CLIs que bajan su binario al instalar); lo mitiga la espera de 3 días. `--sin-espera` lo limita el texto de la skill, no el código.
- Pruebas: suite del vigía en verde en Mac (Python 3.12). Nunca se ejecutó el CLI real ni un instalador real.
- Vía de escáneres: manual, motivo: solo biblioteca estándar de Python, sin dependencias nuevas; el historial de git no se revisó con escáner.

## perplexity 0.2.0 (2026-12-04)
- Revisión de solo lectura por un agente distinto del autor (security-reviewer, Opus): PASS en clave y contenido, valores de la respuesta y arranque; FLAG leve en dependencias.
- Arreglado antes de publicar: el destino del contador es fijo fuera de las pruebas (`PERPLEXITY_UPSTREAM*` solo con `PERPLEXITY_PRUEBA=1`); el contador arranca sin la clave en su entorno (`env -u`); `Content-Length` inválido no traba la conexión.
- Dependencias 1.3.0 → 1.5.0: sin paquetes nuevos ni quitados; 13 subidas menores. `cross-spawn 7.1.2` y `encodeurl 2.0.3` verificados con `npm view`: los publicaron los mismos mantenedores que las versiones anteriores (encodeurl desde GitHub con publicación de confianza). Instalación con `npm ci --ignore-scripts` y huella por paquete.
- Riesgo residual aceptado: otro programa de la misma Mac puede usar el puerto local del contador (con su propia clave) y meter costos falsos en el registro de gasto; no obtiene nada que no tuviera.
- Pruebas: 44 en verde (10 del contador contra un servidor falso). Nunca se usó la clave real.
- Vía de escáneres: manual, motivo: el contador usa solo la biblioteca estándar de Python; `npm audit` no se corrió.
## perplexity 0.4.0 (2026-12-04) — metodo/perplexity 0.4.0 — commit 92aac38 — PASS
- Alcance: `plugins/perplexity/scripts/perplexity` (puerta a la Agent API) suma `--verificar-fuentes` (API Decisions + hasta 3 búsquedas nuevas en nivel fast) y `--office xlsx|pdf|docx|pptx` (skill incorporada `office`, en segundo plano, baja archivos). Arreglo: en segundo plano ya no se manda `store:false` (la doc oficial: así el resultado da 404).
- Revisión de solo lectura por un agente distinto del autor (security-reviewer, Opus), en dos vueltas. Primera: FLAG (1 alto: al traer un resultado en segundo plano con el tope del día casi lleno, el costo quedaba sin anotar y la respuesta se perdía; 3 medios: un error de la verificación hacía perder la respuesta pagada, una línea hostil larga podía colgar el programa, se bajaban archivos de cualquier tipo sin marca de cuarentena). Segunda, sobre el commit 92aac38: PASS, los 5 arreglos verificados sin problemas nuevos.
- Bajada de archivos: nombre saneado y sin salir de la carpeta, `O_EXCL` (no pisa ni sigue enlaces), tope 50 MB y 10 archivos, permisos 0600, solo la extensión pedida, marca `com.apple.quarantine`, id validado, sin redirecciones.
- Gasto: la verificación tiene tope propio de US$0,05 sumado al peor caso reservado; al traer un resultado en segundo plano reserva antes de cerrar el pendiente y, si el tope no alcanza, entrega sin verificar. Lo gastado se anota aunque la verificación se corte.
- Clave: por referencia (llavero), tapada en todos los mensajes, nunca en el cuerpo. Lo que se reenvía en la búsqueda nueva es texto que ya vino de Perplexity.
- Riesgo residual aceptado (bajo): texto de internet puede orientar la búsqueda nueva, pero la reescritura igual pasa por Decisions; el tope de la verificación puede pasarse como mucho por una búsqueda (~US$0,01); líneas de hasta 4000 caracteres siguen siendo de costo cuadrático (segundos, no horas).
- Pruebas: 46 en verde con servidor y llavero falsos. Humo real: 2 corridas de `--verificar-fuentes` en nivel fast, US$0,009 en total. `--office` sin corrida real.
- Vía de escáneres: manual, motivo: el programa usa solo la biblioteca estándar de Python (no hay `requirements.txt` ni `package-lock.json` que escanear); `escala-desarrollo:revision-seguridad` no se usó porque pide el OK de la persona comando por comando y la sesión es hija. Claves en los commits del PR: 0 (búsqueda por patrones AKIA, sk_live/test, ghp_, xox, llaves privadas, pplx- largas; solo conteo, sin valores).

### 2026-12-22 · agent-skills @6d9652e (diff e997ac5 → 6d9652e, 93 commits) — PASS con condiciones
Diff leído por un revisor; los programas de `hooks/` se leyeron una segunda vez aparte. Mejora la seguridad: la caché de páginas solo consulta direcciones https públicas y no sigue redirecciones, y se corrige una inyección en `audit-a11y.sh`. El paquete no registra hooks (no trae `hooks.json`), así que nada nuevo corre solo. Sin conectores ni permisos nuevos. Condición que sigue: preguntar antes de correr `npx` o `npm`. No se ejecutó código del autor.

### 2026-12-22 · voltagent-* @bb1ae62 (diff 82b7382 → bb1ae62, 39 commits) — PASS con condiciones
Solo cambian textos de agentes, versiones y una imagen: sin hooks, programas ni conectores. Agentes nuevos; `session-historian` lee conversaciones guardadas en la computadora. Condiciones que siguen: nunca modo bypass y preguntar antes de `agent-installer`, `curl|bash` o `npm -g`.

### 2026-12-22 · Codex CLI 0.177.1 como mínimo de `al-dia.sh` (antes 0.158.0 fija) — PASS con condiciones
Publicada el 2026-12-11 en npm por el flujo de GitHub de OpenAI. La constancia de origen (SLSA) nombra `openai/codex`, `rust-release.yml`, etiqueta `rust-v0.177.1`, commit `68bee04`; se leyó, no se verificó su firma. Apache-2.0, 3 archivos, sin programas de instalación ni dependencias fuera de los binarios propios. GitHub no registra avisos de seguridad para esta versión. Notas de 0.175 a 0.177 leídas: desde 0.175 `-c` solo admite claves viejas, y `model_reasoning_effort`, la que usa `delegar.py`, sigue admitida.
Revisión del cambio por alguien distinto del autor: 0 críticos, 0 altos, 2 medios corregidos (esta constancia y el aviso cuando la copia nueva no responde). Condición que queda: `al-dia` ya no revierte una versión más nueva que resulte mala; las nuevas entran solo por el vigía, tras 3 días. Sin comprobar: los binarios por dentro.

### 2026-12-23 · escala-diseno-video 0.1.17 (12 skills de terceros al día) — PASS con condiciones
**Orígenes fijados:** HyperFrames (Apache-2.0): `media-use` @b72c3fb y las otras 9 @207c8a4 · `huashu-design` @798c423, v3.0.0 (MIT) · `estilo-de-marca` lee awesome-design-md @2f5d107 (MIT).
**Afuera a propósito:** HyperFrames posterior a 207c8a4 (el autor retiró 6 de estas skills) · `media-use` posterior a b72c3fb (busca efectos en un tercero sin preguntar) · `huashu-design` posterior a v3.0.0 (claves, red y descargas nuevas) · 50 marcas de awesome-design-md desde dd50aa8 (licencia «getdesign.md»: no deja redistribuir).
**Auditor (`skill-security-auditor`):** PASS en 6; FAIL por patrones en `huashu-design`, `media-use` y `hyperframes`, `-animation`, `-audio`, `-creative`. Los 10 avisos nuevos se leyeron uno por uno: `regex.exec`, textos que mencionan una instalación y pruebas que importan `child_process`. Ninguno grave.
**Revisión de alguien distinto del autor (Opus, dos vueltas, solo lectura):** 0 críticos, 0 altos. Corregido: `media-use` toma del archivo de variables del proyecto solo una lista cerrada (antes cargaba todas, y un proyecto ajeno podía ejecutar código con `NODE_OPTIONS`); `ai-review-video.py` manda clave y video solo al servicio oficial, por https y sin redirecciones; reglas propias para `open` (pasa la conversación a la app del autor), `feedback`, `usage`, `publish`, `capture`, paquetes npm sin versión fija y edición de la propia skill. `ref_board.py`: ver el agregado del 2026-12-24.
**Condiciones que siguen:** un proyecto que hizo otra persona puede ejecutar código propio al generar voz o música (`npx` y Python corren parados en su carpeta): la skill manda avisar y pedir el sí. En `huashu-design`, `sfx-cues.sh` y `verify-video.sh` meten datos dentro de `python3 -c` (bajo, ya estaba).
**Pruebas:** `test_parches_diseno_video.py` y los controles del repo. **No se hizo:** correr las pruebas de los autores (el modo automático lo frenó) ni leer por dentro el programa `hyperframes` de npm.
**Agregado 2026-12-24 — `ref_board.py` sin web.** Otro revisor dio NO APTO al filtro de direcciones (en 4a91de7). Se reprodujo en Mac, en local: una página pública llegaba a la red interna por redirección, script, iframe o un nombre que resuelve a 127.0.0.1, y Chromium se abría sin aislamiento (`chromium_sandbox` es `false` por defecto en Playwright). Se sacó la captura web en vez de filtrarla: hacerla segura pide un proxy propio y un navegador aislado, demasiado para mantener en una skill ajena. El tablero se arma con Pillow 13 o más y solo con imágenes locales JPEG, PNG, WEBP o GIF: sin navegador ni librerías de red. Direcciones y rutas de red de Windows se rechazan antes de mirar el disco, en las entradas y en `--out`. Nunca escribe sobre un archivo que ya existe. Los textos que mandaban a capturar un sitio piden la captura a la persona. Límite: una unidad de red ya conectada por la persona (`Z:`) cuenta como carpeta local.
**Primera revisión de ese cambio (e566c39): NO APTO**, 4 medios: `--out` sin filtro, otra forma de ruta de red, pisaba archivos existentes y `design-context.md` mandaba a capturar un sitio. **Segunda revisión (759f2da): NO APTO**, 1 medio: el filtro de rutas de red de Windows se salteaba con `\.\??\UNC\…`. Se cambió de enfoque: en vez de prohibir prefijos, la ruta se normaliza como en Windows y se acepta solo si no tiene unidad o es una letra.
**Pruebas del tablero:** 15, una con miles de rutas combinadas que en GitHub se resuelven con la función real de Windows; en Python 3.9 sin Pillow y en 3.12 con Pillow 13. En GitHub no hay Pillow: ahí se saltea solo la que arma un tablero de verdad; el filtro, «no pisa nada» y la versión mínima se controlan igual.
**Librerías (2026-12-24).** `npm audit` de `huashu-design`: había 3 altas y 1 media, ya publicadas; ahora 0 (`sharp` 0.35.6, `semver` 7.8.6, `image-size` 2.0.4). Comparado en Mac contra las versiones viejas: PDF del mismo peso y páginas, miniaturas idénticas píxel a píxel y PPTX hecho con `pptxgenjs` idéntico por dentro. Sin probar: Windows, y `export_deck_pptx.mjs` de punta a punta (ninguna lámina de ejemplo cumple sus reglas; falla igual con las dos versiones). `sharp` 0.35 pide Node 20.9 o más. `pip-audit` de `slack-gif-creator`: `pillow` sube a 13 con Python 3.11 o más; queda 1 media sin arreglo publicado (CVE-2026-137940), que no se alcanza porque ninguna skill del paquete usa `ImageMath` ni TIFF. Con Python anterior a 3.11 no hay `pillow` corregido.

### 2026-12-25 · agent-skills @702dac3 (0.6.20 → 0.6.21; relectura completa 1401c8b → 702dac3) — PASS con condiciones
**Qué cambia:** 26 commits sobre 6d9652e, 27 archivos. Textos y ejemplos de 6 skills, un arreglo en un programa de `hooks/` que no se activa solo, y pruebas del autor. Publicada el 2026-12-22 22:03 UTC; se esperaron los 3 días.
**Por qué se releyó todo:** la entrada del 2026-11-27 dejó dicho que no se había leído el tramo entero. Un revisor distinto del autor leyó completo el cambio neto desde 1401c8b, pruebas incluidas: 0 críticos, 0 altos, 1 medio, 4 bajos. Los 20 archivos de referencia repetidos son copias idénticas del original.
**Al instalar no corre nada:** no registra hooks ni conectores. Sin caracteres invisibles, robo de claves ni órdenes de saltear confirmaciones.
**Medio (ya estaba en 0.6.18):** la auditoría de accesibilidad baja dos herramientas con `npx --yes`: versión fija, pero no la de sus dependencias. **Bajos:** ese programa no controla la dirección que recibe; el filtro de direcciones de `sdd-cache` podría saltearse con llaves (deducido, sin probar; solo si alguien activa el hook a mano); `accessibility-auditor` no limita sus herramientas; `/plan` puede crear tickets si las reglas del proyecto nombran un gestor.
**Condiciones que siguen:** pedir el sí antes de `npx`, `npm`, `brew`, reset --hard, push o deploy; auditar accesibilidad solo en páginas propias; no activar los hooks; no correr `scripts/run-evals.js --behavioral` fuera de un entorno aislado. `/build auto` pide un solo sí para el plan y después guarda commits.
**Escáneres:** `skill-security-auditor`: PASS en 25 de 26 skills; el aviso de `git-workflow-and-versioning` es la línea de tamaños de commit, ya conocida. El paquete no declara librerías (solo dos archivos de ejemplo en sus pruebas). Claves en los commits del tramo: 0.
**No se hizo:** leer los commits uno por uno (se leyó el resultado), mirar por dentro los paquetes de npm ni ejecutar código del autor.

### 2027-01-01 · metodo 0.99.16 — PASS: segunda revisión independiente (sobre 15291cba), con 6 detalles bajos o medios corregidos después
**Qué cambia:** programa nuevo `scripts/nacer.py`, que corre solo al abrir una sesión y después de Bash, PowerShell o Write (`hooks.json`, zona sensible). En una carpeta de `~/Proyectos` recién creada, vacía y fuera de otro repositorio, escribe los archivos del molde, inicia git y guarda un primer commit solo con eso. `estructura.py` calla su aviso mientras el otro se ocupa; lo grave sale igual.
**Primera revisión (17077771), por alguien distinto del autor: NO APTO.** Corregido en 9e251e3f, con una prueba por punto: escribía en carpetas con contenido o adentro de otro repositorio · reconocía la carpeta por parecido del nombre · daba la orden de un área estando en otro proyecto · el `.gitignore` nuevo no tapaba varias claves · pedía crear el repositorio sin preguntar · heredaba direcciones con una clave después de «?» · lo descartado quedaba pegado al nombre y no a la carpeta.
**Qué sale de la computadora:** el programa no usa la red. Le pide a Claude una copia privada en GitHub, solo con un sí de la persona. Guarda en `<config de Claude>/state/nacer/` la ruta de cada carpeta atendida, qué archivos creó y su huella.
**Defensas:** nunca pisa un archivo ni sigue enlaces; sin los hooks, plantillas ni firma de git de la persona; no toca un `.git` que haría correr un programa; de la caja de arriba hereda solo `enabledPlugins` y `extraKnownMarketplaces`; los nombres de carpeta van marcados como datos y uno raro no entra en un comando; ante cualquier error, silencio y salida 0.
**Límites:** que Claude agregue archivo por archivo y espere el sí es una instrucción, no un freno. Un `.gitignore` que ya existía no se cambia. Los archivos `*.key` no se ignoran (para no dejar afuera presentaciones). En Linux una carpeta borrada y vuelta a crear puede tomarse por la misma. Sin probar en una sesión real en Windows ni en Linux. No se corrieron gitleaks, semgrep ni bandit.
**Segunda revisión, por alguien distinto del autor: APTO** (0 graves). Corregido después, con prueba: un `cd` a otra carpeta hacía coincidir una del mismo nombre · `*.key` tapaba las presentaciones de Keynote · el nombre podía cerrar las comillas «» en la pregunta · desde una subcarpeta no se sabía que al proyecto de arriba le faltaban pasos · el aviso dentro de otro repositorio no decía qué pasa al completar · PowerShell con `-Path:`. Esos cambios no tuvieron revisión aparte. Queda: una clave escrita dentro de la ruta de un paquete heredado se copia.
