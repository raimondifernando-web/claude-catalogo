# metodo — qué necesita tu computadora

**Casi nada.** Las 11 skills (`/metodo:arrancar`, `/metodo:planear`, `/metodo:criticar`, `/metodo:cerrar`, `/metodo:crear-agente`, `/metodo:otra-sesion`, `/metodo:darwin-skill`, `/metodo:vigia`, `/metodo:cowork`, `/metodo:buzon`) funcionan con Claude Code, sin claves. Lo que corre solo al abrir la sesión es el **vigía de actualizaciones** (abajo), que necesita Python 3, y, solo si lo configuraste, el aviso del **buzón**.

`/metodo:darwin-skill` usa **git** para guardar o deshacer cada mejora, y trabaja **siempre en una copia aparte** (`git worktree`), nunca en la carpeta que usan tus otras sesiones. Tiene un script opcional que arma una imagen con el resultado: solo corre si tenés Playwright (`npm install -g playwright-core`). Sin eso, todo lo demás funciona igual.

Lo único que usan `/metodo:cerrar` (guardar y subir el avance) y `/metodo:otra-sesion` (segunda sesión en su propia copia) es **git**, que viene con las herramientas de desarrollo de Apple que ya instalaste para `base-segura`. El chequeo del catálogo lo verifica. Plantilla `templates/gitignore-estudio`: qué NO sube al repositorio por defecto (claves, documentos de clientes, archivos pesados).

Atajos: si no tenés otras skills con esos nombres, `/arrancar` y `/cerrar` a secas también funcionan. `/cerrar` deja `REANUDAR.md` en `.claude/prompts/` de tu carpeta de trabajo y `/arrancar` lo lee solo: no hace falta pegar el texto de arranque.

`/metodo:cowork` (publicar tus skills en Cowork) necesita **Python 3**, **git** y **`gh`** (la herramienta de GitHub, `brew install gh`) con tu sesión iniciada (`gh auth login`, lo hacés vos). Crea un repositorio **privado** en tu cuenta de GitHub, solo para esto: tus skills salen de tu computadora hacia ese repositorio y hacia Cowork, nada más. Sin `gh`, lo demás funciona igual.

`/metodo:buzon` (el buzón con quien te acompaña) es opcional y necesita **Python 3**, **git** y una **cuenta de GitHub**
con acceso al repositorio privado del buzón (te invita quien te acompaña). `gh` ayuda a clonarlo, pero no es
obligatorio. Sin configurarlo no hace nada: ni red ni git. Qué viaja y qué no: `docs/BUZON.md` del catálogo.

`/metodo:buscar-skill-externa` (buscar una skill ya hecha) necesita **Python 3** y, solo para *traer* una a la cuarentena, **Node.js** (`npm`) y **git**: la primera vez baja el instalador oficial `skills@1.7.2` (verifica su hash) a `<config de Claude>/metodo/cuarentena-cli`; si falta Node te lo dice y no toca nada. **Anda en Mac, Linux y Windows** (ahí con Git for Windows, Python de python.org y PyYAML: si falta, te da el comando); buscar no necesita Node. En los tres, git y el instalador que traen la skill arrancan sin tus variables ni tus claves, y con una «carpeta personal» vacía. Bajar ese instalador, la primera vez, sí usa tu `npm` de siempre, con la versión fijada y verificada. **No es una caja cerrada:** un programa que se ejecutara ahí podría averiguar dónde está tu carpeta y abrirla. La protección es que no se ejecuta nada de lo que se trae. El freno de `npx skills add|update` en Windows necesita Git for Windows y mira también la herramienta PowerShell.

**Segundo escáner de la cuarentena (opcional):** si tenés **`uv`** (de Astral), la primera vez que traés una skill se instala solo **SkillSpector 2.13.9** de NVIDIA (licencia Apache-2.0; versión, commit y lista de dependencias fijados y verificados) en `<config de Claude>/metodo/cuarentena-skillspector/` (unos 220 MB con su propio Python 3.12; nunca en tu carpeta de skills). Revisa cada skill traída **sin IA** (`--no-llm`: no manda el texto de la skill a nadie) y con entorno vacío; si la skill trae un archivo de dependencias, consulta nombres y versiones de paquetes en OSV.dev (Google). Lo que marca como HIGH o CRITICAL va a «leer» en el informe y lo MEDIUM se lista como dato; nunca quita nada de lo que marca el auditor. Marca bastante: sobre las 165 skills del catálogo, 50 tuvieron algún HIGH (el auditor marcó 22). **Sin `uv` no pasa nada**: la cuarentena sigue igual y el informe dice «SkillSpector: no instalado». Se apaga creando el archivo vacío `<config de Claude>/metodo/cuarentena-skillspector.apagado`.

**Portero (elegir la skill de cada pedido)**: necesita **Python 3** y tu sesión de Claude iniciada; no hay nada que instalar ni
configurar. Consulta a un modelo barato de Claude con tu misma cuenta: suma unos 2 segundos por pedido de trabajo (como mucho 8) y
algo de cupo; con una clave de pago por uso, alrededor de US$0,01 por consulta (a veces son dos) y hasta US$0,30 la primera del rato. Cada
skill nueva se prueba sola, con hasta 250 consultas por día aparte. Se apaga creando el
archivo vacío `~/.claude/state/portero/elegidor-apagado` (pedíselo a Claude). Las piezas propias de una carpeta se nombran, pero solo se
exigen si esa carpeta está en `~/.claude/metodo/reglas-al-actuar-proyectos.txt`. A la vez elige **qué ayudante, IA, modelo y
esfuerzo** convienen: una consulta más por pedido de trabajo, de más o menos un tercio del tamaño (estimado). La otra IA solo se propone
si la tenés instalada, y en Windows siempre es Claude. Eso solo se apaga con el archivo vacío `~/.claude/state/portero/reparto-apagado`.

**Mapa de código a pedido** («mapeá este repo»): `scripts/graphify-en-repo` necesita **git** y **Graphify 0.9.121**
(`uv tool install graphifyy==0.9.121`, una vez). Si falta, te lo dice en una línea y no toca nada. Cómo funciona y
qué cuesta: `docs/GRAPHIFY.md` del catálogo.

**Chequeo de seguridad mensual**: `scripts/seguridad.py` necesita **Python 3** y **git**; `gh` (con tu sesión iniciada)
es opcional, solo para saber si cada repositorio es privado. Sin la lista de repos no hace nada (abajo, cómo se arma).

**Nombres que no salen**: para repositorios que ve otra gente. Claude instala el control (`scripts/nombres-prohibidos`) al crear o publicar un repo público o compartido; revisa cada subida y la frena si aparece un nombre de tu lista. Se suman nombres pidiéndole a Claude «sumá <nombre> a los nombres prohibidos». Necesita **Python 3** y **git**. Sin lista, deja pasar la subida y no frena a nadie.

**Skills copiadas con cambios tuyos**: `scripts/skill-externa` permite usar una skill copiada de otro repo guardando tus reglas y cambios de código en archivos aparte (`NOTA-LOCAL.md` y parches), para poder actualizarla a una versión nueva del autor sin perder lo tuyo ni fusionar a mano. Necesita **Python 3** y **git**.

Si igual querés ver el estado de tu equipo, corré el chequeo del catálogo (`docs/CHEQUEO.md`).

## Windows

**El método funciona en Mac, Linux y Windows.** Antes de abrir Claude Code en una Windows, instalá una vez:

- **[Git for Windows](https://git-scm.com/download/win)**: obligatorio. Trae Git Bash, que es donde corren los avisos y frenos automáticos del método. Sin Git Bash, Claude Code los corre con PowerShell, fallan, y Claude Code frena las acciones con un mensaje en inglés («Git Bash wasn't found»): es la señal de que falta instalarlo.
- **Python 3.9 o más nuevo**, desde [python.org](https://www.python.org/downloads/windows/), con la opción «Add python.exe to PATH». El método lo busca como `python3`, `python` o `py -3`; el «python» de la Microsoft Store no sirve (si no hay otro, el método lo saltea y sigue).
- **`gh`** (opcional): para `/metodo:cowork`, para clonar el buzón y para que el chequeo de seguridad sepa si un repo es privado. **`uv`** (opcional): mapa de código (el segundo revisor de la cuarentena no corre en Windows). **Node.js** (opcional): solo para *traer* una skill de afuera.

Qué está probado en Windows (versión 0.89.1). «Probado» = corre en cada cambio en la matriz de pruebas automáticas Mac/Linux/Windows del catálogo (Windows de GitHub, con Git Bash y Python 3.9 y 3.12); todavía no en una computadora del piloto.

| Pieza | En Windows | Nota |
|---|---|---|
| Freno de claves (Bash, **PowerShell**, Read, Grep, Write) | probado · arreglado en 0.86.1 | El envoltorio de bash se prueba con el bash de Git for Windows: antes, con algunos bash, el pedido llegaba vacío y no frenaba. En PowerShell frena `Get-Content`/`gc`/`type`/`findstr` sobre `.env`, la unidad `Env:` y `$env:CLAVE`, `cmd /c set` y `%CLAVE%`, credenciales de Windows pasadas a texto plano, copiar las carpetas de llaves y los programas de afuera (`git show HEAD:.env`, `python -c`, `bash -c`, `wsl`). |
| Bloque de las 26 reglas en tu `CLAUDE.md` personal | probado · arreglado en 0.85.0 | Se escribe solo al abrir la sesión, en `%USERPROFILE%\.claude\CLAUDE.md`. |
| Vigía de actualizaciones y buzón | probado | |
| Radar (`radar.py hoy`, `ruteo`, `elegir`) | probado | El cupo de Codex (`codex-cupo`) necesita Git Bash y se prueba en Windows desde 0.86.1; sin Git Bash o sin Python dice «sin dato». |
| Mapa de código a pedido (`graphify-en-repo`) | probado · arreglado en 0.86.1 | Antes pedía `python3`. En Windows no hay Papelera de `~/.Trash`: el archivo vacío que deja Graphify queda donde está (no se borra nada). |
| Frenos de hijas, de envíos al cerrar, de skills de afuera, de reglas repetidas, reglas al actuar, portero | probado · arreglado en 0.85.0 | Leen acentos en UTF-8 aunque la consola de Windows no lo sea; el de reglas repetidas ahora encuentra `py -3`. |
| Portero: elegidor, frenos y control semanal (0.98.2) | probado con un Claude de mentira | Las pruebas automáticas de Windows cubren elegir, frenar, cortar a los 8 segundos y dos sesiones a la vez. Con el Claude verdadero se probó solo en Mac. Necesita la sesión de Claude iniciada; sin ella queda el aviso por palabras. |
| `/metodo:cerrar` con mudanza y `/metodo:arrancar` | probado | `arrancar-check` no siempre reconoce cuál es tu sesión: si duda, toma la más reciente. |
| Puesta al día automática | parcial | En Windows aplica una vez por día las reglas que protegen las carpetas de llaves; los paquetes los actualiza Claude Code solo. |
| Copias de trabajo, `ramas-que-pisan`, `nombres-prohibidos`, `skill-externa` | probado · arreglado en 0.87.1 | Para saber si otra sesión está usando una copia, en Windows se le pregunta al sistema si alguien la tiene abierta (no hay `lsof`), sin tocarla; ante la duda, no se saca. |
| `unir-a-main` | no une directo, a propósito | En Windows no hay con qué encerrar las pruebas ni una ventana de contraseña que una sesión no pueda imitar. Lo dice en una línea: ahí se une por PR, con los controles de GitHub. (La 0.86.0 decía que arrancaba; no era cierto: se caía al empezar.) |
| `unir-pr` | arranca | Se prueba que arranque; lo que hace adentro usa `gh` y no tiene prueba automática en ningún sistema. |
| Ayudantes que traen la herramienta `Skill` (control de la regla 22) | probado | |
| Mandar trabajo a Codex o Antigravity (`delegar.py`) | todavía no | Lo dice en una línea, no manda nada y lo hace Claude. Falta probar ahí el corte de los procesos y el filtro de claves. |
| `/metodo:otra-sesion`, `/metodo:darwin-skill` | sin probar en Windows | Son instrucciones; los programas que usan (git, copias de trabajo) sí están probados. La imagen opcional de `darwin-skill` armaba mal las rutas en Windows: corregido en 0.87.1. |
| Traer una skill de afuera a la cuarentena | probado | Antes de bajar la skill comprueba que git y el instalador arranquen sin tus variables ni tus claves y con carpetas vacías; si falta una protección, no trae nada. No es una caja cerrada (ver arriba). Se prueba con una skill trampa en el Windows de GitHub. El segundo escáner (SkillSpector) no corre en Windows. |
| Chequeo de seguridad mensual automático | probado · desde 0.87.0 | Corre en segundo plano, sin abrir ventanas. Los permisos de los `.env` se miran con `icacls` de Windows: avisa si «Todos», «Usuarios» u otro grupo general puede entrar al archivo (pasa con proyectos en `C:\` fuera de tu carpeta de usuario). |
| WhatsApp de solo lectura (`/metodo:whatsapp`) | no anda | Lee la copia de WhatsApp de Mac con un copiador auditado que solo existe para Mac con chip Apple. En Windows no hace nada y no molesta. |

## El vigía de actualizaciones

**Qué hace.** Te avisa cuando sale una versión nueva de algo que tenés instalado (plugins, skills, MCPs y, si lo
pedís, algunas herramientas de línea de comandos). No instala ni actualiza nada: solo mira y anota. Cuando aparece
«Vigía: N novedades» al abrir Claude, pedile «revisá las novedades del vigía» y `/metodo:vigia` te propone qué conviene
y pregunta antes de tocar nada. Si una novedad es de una pieza que tu catálogo fija a una versión revisada, no la
movés vos: se la pasás a tu consultor.

**Cuándo corre.** Al abrir cada sesión, un chequeo de menos de un segundo lee su estado y, si hace falta, te avisa.
La búsqueda de versiones nuevas corre **como mucho una vez por semana**, en segundo plano: la sesión no la espera y no
gasta tokens (no usa IA).

**Qué consulta, y qué se ve desde afuera.** Solo tres sitios públicos: GitHub (`api.github.com`), npm
(`registry.npmjs.org`) y PyPI (`pypi.org`). Para saber si hay versión nueva de algo tiene que preguntar por ese algo:
**esos tres sitios ven qué plugins, skills, MCPs y herramientas tenés instalados** (el nombre de cada uno va en la
consulta), igual que pasa con cualquier chequeo de actualizaciones. No manda nada más: ni tus archivos, ni tus
proyectos, ni datos a tu consultor, a quien mantiene el catálogo ni a nadie. No usa claves propias, no tiene
telemetría y no instala nada. De tu configuración de MCPs lee solo el comando y sus argumentos, nunca las claves
(`env`, `headers`). Si tenés `gh` (la herramienta de GitHub) con la sesión iniciada, la usa, y entonces GitHub además
sabe que las consultas son de tu cuenta; si no querés eso, poné `"usar_gh": false` en `~/.claude/vigia/perfil.json`
(ejemplo en `scripts/vigia/perfil.ejemplo.json`). Sin `gh`, consulta la API pública de GitHub sin cuenta, con un tope
de 40 consultas por búsqueda.

**Dónde deja lo que encuentra.** En `~/.claude/vigia/` (en Windows, `%USERPROFILE%\.claude\vigia\`; si usás
`CLAUDE_CONFIG_DIR`, adentro de esa carpeta): `NOVEDADES.md` para leer, `estado.json` para la skill y `vigia.log` si
algo falla. Sin conexión no pasa nada: reintenta al día siguiente y, si pasan más de 9 días sin poder consultar, te
avisa.

**Cómo apagarlo.** Viene prendido. Se apaga en un paso, sin desinstalar nada: creá el archivo vacío
`~/.claude/vigia/apagado`, o definí la variable de entorno `VIGIA_OFF=1`. Para prenderlo de nuevo, borrá el archivo.

**Qué necesita.**
- **Python 3.9 o más nuevo**, en cualquier sistema (`python3 --version`). En Mac viene con las herramientas de
  desarrollo de Apple que ya instalaste para `base-segura`. Si el Python que encuentra es más viejo, al abrir la
  sesión aparece «Vigía necesita Python 3.9+» y la búsqueda no corre.
- **Windows:** además, [Git for Windows](https://git-scm.com/download/win) (el método ya lo usa para `git`). Es
  obligatorio: sin él, Claude Code corre los hooks con PowerShell y la línea que lanza al vigía no funciona (no rompe
  la sesión, pero el vigía no corre nunca). Python, instalado desde
  [python.org](https://www.python.org/downloads/windows/) con la opción «Add python.exe to PATH»: el alias de la
  Microsoft Store no sirve.
- Sin Python, el vigía simplemente no hace nada: no rompe la sesión.

## Avisos solo en algunas carpetas

Si tenés muchos proyectos y no querés ver los avisos del vigía o del buzón en todos lados, podés limitarlos a las carpetas que te interesen con el archivo opcional `~/.claude/metodo/avisos.json` (en Windows, `%USERPROFILE%\.claude\metodo\avisos.json`; si usás `CLAUDE_CONFIG_DIR`, adentro de esa carpeta):

```json
{
  "vigia": ["~/Proyectos/Tech"],
  "buzon": ["~/Proyectos/Consultoria-IA"]
}
```

Cada lista indica en qué carpetas (o adentro de cuáles) querés que avise. Si ponés una lista vacía `[]`, no avisa nunca; y si no existe el archivo o falta una clave, sigue avisando en todas como siempre. En el vigía, la búsqueda en segundo plano sigue corriendo igual para mantener las novedades al día aunque el aviso no se muestre en esa carpeta.

## El chequeo de seguridad mensual

**Qué hace.** Una vez por mes, en segundo plano y sin que hagas nada, revisa los repositorios que anotaste: que los
archivos de claves (`.env`) tengan permisos solo para vos y no estén guardados en el repositorio, que el `.gitignore`
los deje afuera, que el repositorio de GitHub sea privado, que las claves que anotaste existan (las cuenta **por
nombre**: el valor nunca se muestra ni se guarda) y que los flujos de GitHub estén fijados y con permisos. **Solo
lee**: no cambia nada en tus repositorios.

**Qué ves.** Nada, si está todo bien. Si algo falla, al abrir Claude aparece **una línea**:
«Chequeo de seguridad: N ✗ (…). Avisale a quien te acompaña.» El informe completo queda en
`~/.claude/metodo/seguridad/<fecha>/`, solo para vos.

**Cómo se arma la lista.** Pedile a Claude «sumá este repo al chequeo de seguridad», o en la Terminal:
`python3 "$(find ~/.claude/plugins/cache/claude-catalogo/metodo -name seguridad.py | sort -V | tail -1)" agregar ~/mi-repo`
(con `--claves NOMBRE1,NOMBRE2` para que cuente esas claves: solo nombres, nunca valores; con `--publico` si el
repositorio es público a propósito). Queda en `~/.claude/metodo/seguridad.json` (ejemplo en
`scripts/seguridad.ejemplo.json`). Sin ese archivo, el chequeo no hace nada.

**Qué consulta afuera.** Solo GitHub, y solo si tenés `gh` con tu sesión iniciada: le pregunta si cada repositorio es
privado. Nada más sale de tu computadora.

**Cómo apagarlo.** Creá el archivo vacío `~/.claude/metodo/seguridad.apagado`. Para correrlo ya, sin esperar el mes:
`python3 "$(find ~/.claude/plugins/cache/claude-catalogo/metodo -name seguridad.py | sort -V | tail -1)" correr`.
