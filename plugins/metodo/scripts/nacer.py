#!/usr/bin/env python3
"""nacer.py — una carpeta de proyecto nueva nace completa: los archivos del molde, su git y la orden de armarle el equipo.

Disparador: automático (hooks de metodo: SessionStart, al abrir una sesión en una carpeta recién creada; PostToolUse de
Bash|PowerShell|Write, cuando Claude acaba de crear una) · por intención («esta carpeta no es un proyecto» → `descartar`).

El molde no está acá (es plugins/metodo/estructura/ESTRUCTURA.md): los archivos salen de estructura.py (`plan_seguro` + `crear_nuevo`), y nunca pisa un archivo.

Qué se completa solo: una carpeta VACÍA que no está adentro de otro repositorio de git. Cualquier otra que parezca nueva (ya tiene cosas, o
está adentro de un repositorio) no se toca: se le dice a Claude, una vez al crearla y una vez al abrir una sesión en ella, qué se vio y cómo
completarla si es un proyecto nuevo. Además, en los dos casos:
- está directo en ~/Proyectos, o directo adentro de un proyecto o de una carpeta que ya tiene proyectos. El primer proyecto adentro de otro
  solo cuenta si se abre una sesión en la carpeta: un `mkdir` ahí casi siempre es una carpeta común;
- no empieza con «.» ni «_», no tiene nombre técnico o de paso (docs, src, «Nueva carpeta»…), no es un enlace ni una copia de trabajo;
- si tiene cosas, nació hace menos de 48 h (menos de 1 h al trabajar); donde el sistema no dice cuándo nació (Python en Linux), solo vacía;
- no tiene commits ni remoto (un repositorio clonado o mudado nunca se toca).
Al trabajar (PostToolUse) la acción tiene que ser de las que crean carpetas (mkdir, New-Item, git init, install -d, escribir un archivo) y
nombrar ESA carpeta, por su ruta y no por parecido: la de otra sesión no se toca.

Uso:
  nacer.py hook                            lee el JSON del hook por la entrada estándar; nunca falla ni frena
  nacer.py completar <carpeta>             la completa a pedido, sin mirar nombre ni edad
  nacer.py descartar <carpeta> [--vaciar]  no es un proyecto: no se la vuelve a mirar. Con --vaciar además saca lo creado (por ejemplo, para
                                           clonar ahí), solo si nadie lo tocó; no lo borra: lo aparta en la carpeta de estado
  nacer.py sin-github <carpeta>            la persona no quiere la copia en GitHub: no se ofrece más al abrir la carpeta

Al abrir se mira primero la carpeta de la sesión y después las de arriba, hasta el primer proyecto: nunca se habla de uno estando en otro.

La raíz es ~/Proyectos; otra, con METODO_RAIZ_PROYECTOS=<ruta> (sirve para probar sin tocar lo de verdad; solo la mira este programa).
Estado: <config de Claude>/state/nacer/, un archivo por carpeta, fuera de todo repositorio. Se apaga con NACER_OFF=1 o
<config de Claude>/metodo/nacer.apagado. Python 3.9+, sin dependencias."""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
# `estructura` se importa recién cuando hay algo que mirar: este programa corre después de cada comando.

HORA = 3600
RECIEN_AL_ABRIR = 48 * HORA
RECIEN_AL_TRABAJAR = HORA
TOPE_GIT = 9          # segundos para todas las llamadas a git de una pasada (el hook corta a los 15)
TRABA_VIEJA = 60      # una traba de más de un minuto quedó de un proceso cortado
IGNORABLES = {".DS_Store", "Thumbs.db", "desktop.ini", ".localized"}
CLAVES_HEREDADAS = ("enabledPlugins", "extraKnownMarketplaces")
NOMBRES_COMUNES = set("""
docs doc src app lib libs bin build dist out output test tests prueba pruebas tmp temp node_modules vendor venv env assets img imgs images
imagenes fotos media static public scripts tools herramientas config data datos logs log cache backup backups respaldo respaldos archive
archivo archivos plugins skills agents agentes templates plantillas examples ejemplos fixtures coverage graphify-out target
""".split())
_DE_PASO = re.compile(r"(nueva carpeta|carpeta sin t[ií]tulo|sin t[ií]tulo|untitled( folder)?|new folder)( con elementos| with items)?[ (]*\d*\)?", re.I)


# ───────────────────────── estado ─────────────────────────
def dir_config() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def dir_estado() -> Path:
    return dir_config() / "state" / "nacer"


def apagado() -> bool:
    return bool(os.environ.get("NACER_OFF")) or (dir_config() / "metodo" / "nacer.apagado").exists()


def raiz_proyectos() -> Path:
    return Path(os.path.realpath(os.path.expanduser(os.environ.get("METODO_RAIZ_PROYECTOS") or str(Path.home() / "Proyectos"))))


def _ficha(c: Path) -> Path:
    return dir_estado() / (hashlib.sha1(os.path.normcase(str(c)).encode("utf-8", "surrogatepass")).hexdigest() + ".json")


def _identidad(c: Path) -> str:
    """Cuál carpeta es, no cómo se llama: si la borran y hacen otra con el mismo nombre, lo anotado de la anterior no vale."""
    try:
        s = os.stat(c)
    except OSError:
        return ""
    nac = _nacimiento(s)
    return f"{s.st_ino}:{'' if nac is None else int(nac)}"


def leer(c: Path) -> dict:
    try:
        d = json.loads(_ficha(c).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("id") == _identidad(c) else {}
    except (OSError, ValueError):
        return {}


def anotar(c: Path, **cambios) -> dict:
    d = {**leer(c), "carpeta": str(c), "id": _identidad(c), **cambios}
    f = _ficha(c)
    f.parent.mkdir(parents=True, exist_ok=True)
    nuevo = f.with_suffix(f".{os.getpid()}.tmp")
    nuevo.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(nuevo, f)
    return d


class Traba:
    """Dos hooks a la vez (dos acciones en paralelo) no completan la misma carpeta: el segundo no hace nada."""
    def __init__(self, c):
        self.f = _ficha(c).with_suffix(".traba")
        self.mia = False

    def __enter__(self):
        self.f.parent.mkdir(parents=True, exist_ok=True)
        try:
            if time.time() - self.f.stat().st_mtime > TRABA_VIEJA:
                self.f.unlink()
        except OSError:
            pass
        try:
            os.close(os.open(self.f, os.O_CREAT | os.O_EXCL))
            self.mia = True
        except OSError:
            pass
        return self.mia

    def __exit__(self, *_):
        if self.mia:
            try:
                self.f.unlink()
            except OSError:
                pass


# ───────────────────────── ¿recién creada? ─────────────────────────
def nombre_comun(nombre: str) -> bool:
    n = unicodedata.normalize("NFC", nombre).strip()
    return n.startswith((".", "_")) or n.lower() in NOMBRES_COMUNES or bool(_DE_PASO.fullmatch(n))


def _nacimiento(s):
    nac = getattr(s, "st_birthtime", None)
    return s.st_ctime if nac is None and os.name == "nt" else nac


def nacida_hace(c: Path):
    """Segundos desde que se creó la carpeta, o None si el sistema no lo dice."""
    nac = _nacimiento(os.stat(c))
    return None if nac is None else max(0.0, time.time() - nac)


def _contenido(c: Path) -> list:
    """Lo que hay adentro sin contar lo que ponen solos el sistema, Claude o `git init`."""
    res = []
    for e in os.scandir(c):
        if e.name in IGNORABLES or e.name == ".git":
            continue
        if e.name == ".claude" and e.is_dir(follow_symlinks=False) and {x.name for x in os.scandir(e.path)} <= IGNORABLES | {"settings.local.json"}:
            continue
        res.append(e)
    return res


def vacia(c: Path) -> bool:
    return not _contenido(c)


def _git(c, *args, config=()):
    import estructura as E
    # sin ningún hook de git, tampoco los de la persona: acá no se está guardando un trabajo suyo
    return E.ejecutar_git(*args, cwd=c, config=(f"core.hooksPath={os.devnull}", *config))


def git_sin_estrenar(c: Path) -> bool:
    """No hay `.git`, o es uno recién hecho: sin commits, sin remoto y sin nada que le haga correr un programa a git."""
    import estructura as E
    g = c / ".git"
    if not os.path.lexists(g):
        return True
    if g.is_symlink() or not g.is_dir() or E.programas_propios(c):   # un `.git` que es archivo = copia de trabajo o submódulo
        return False
    return _git(c, "for-each-ref", "--count=1") == (0, "") and _git(c, "remote") == (0, "")


def _hermanas(madre: Path, menos: Path) -> tuple:
    """(proyectos, carpetas comunes, paquetes) que ya hay en `madre`. Si `madre` está adentro de un repositorio, solo cuenta como proyecto la que
    tiene el suyo: en un repositorio con muchos paquetes cada uno puede tener su CLAUDE.md sin ser un proyecto aparte."""
    import estructura as E
    repo, _ = E.raiz_del_repo(madre)
    cajas = comunes = paquetes = 0
    for h in madre.iterdir():
        if h == menos or not h.is_dir() or h.is_symlink() or nombre_comun(h.name):
            continue
        if E.es_caja(h) and (repo is None or (h / ".git").is_dir()):
            cajas += 1
        else:
            comunes += 1
            paquetes += E.es_caja(h)   # con CLAUDE.md pero sin repositorio propio, adentro de otro: un paquete de un repositorio grande
    return cajas, comunes, paquetes


def lugar(c: Path, raiz: Path) -> str:
    """'proyecto' (acá va un proyecto), 'dudoso' (la de arriba mezcla proyectos y carpetas comunes),
    'primera' (sería el primer proyecto adentro de otro) o '' (no es lugar de proyecto)."""
    try:
        partes = c.relative_to(raiz).parts
    except ValueError:
        return ""
    if not partes or len(partes) > 4 or nombre_comun(c.name) or any(p.startswith((".", "_")) for p in partes) or c.is_symlink() or not c.is_dir():
        return ""
    if c.parent == raiz:
        return "proyecto"
    madre = c.parent
    while madre != raiz:
        if (madre / ".git").is_file():   # adentro de una copia de trabajo
            return ""
        madre = madre.parent
    import estructura as E
    cajas, comunes, paquetes = _hermanas(c.parent, c)
    if not cajas:
        return "primera" if E.es_caja(c.parent) and not paquetes else ""
    return "proyecto" if cajas >= 3 * comunes else "dudoso"


def _repo_de_arriba(c: Path):
    import estructura as E
    return E.raiz_del_repo(c.parent)[0]


def que_hacer(c: Path, raiz: Path, abriendo: bool) -> str:
    """'nace' (se completa sola), 'pregunta' (parece nueva pero lo decide Claude) o '' (no se toca ni se dice nada)."""
    donde = lugar(c, raiz)
    if not donde or (donde == "primera" and not abriendo):
        return ""
    con_cosas, repo = not vacia(c), _repo_de_arriba(c)
    if con_cosas or repo or donde == "primera":   # una vacía y suelta en su lugar puede esperar meses a que la abran
        edad = nacida_hace(c)
        if (edad is None and con_cosas) or (edad or 0) > (RECIEN_AL_ABRIR if abriendo else RECIEN_AL_TRABAJAR):
            return ""
    if not git_sin_estrenar(c):
        return ""
    return "pregunta" if con_cosas or repo or (donde == "dudoso" and not abriendo) else "nace"


# ───────────────────────── completar ─────────────────────────
# usuario en la dirección, algo después de «?» o «#», o encabezados: ahí es donde viaja una clave
_CON_CLAVE = re.compile(r'://[^"]*[@?#]|"[^"@/\s]+:[^"@/\s]+@|"headers"')


def _heredado(madre: Path) -> dict:
    """Los paquetes que activa la caja de arriba y de dónde se bajan. Nada más: ni permisos ni hooks, ni una dirección con clave adentro."""
    try:
        d = json.loads((madre / ".claude" / "settings.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    res = {k: d[k] for k in CLAVES_HEREDADAS if isinstance(d, dict) and isinstance(d.get(k), dict) and d[k]}
    if "extraKnownMarketplaces" in res:
        sanas = {k: v for k, v in res["extraKnownMarketplaces"].items() if not _CON_CLAVE.search(json.dumps(v))}
        res["extraKnownMarketplaces"] = sanas
        if not sanas:
            del res["extraKnownMarketplaces"]
    return res


def _huella(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def completar(c: Path, raiz: Path) -> dict:
    """Crea lo que falta del molde, su git y un primer commit SOLO con eso. Devuelve la ficha con lo hecho."""
    import estructura as E
    antes = {} if vacia(c) else leer(c)   # vacía: aunque haya una ficha de otra con el mismo nombre, esta empieza de cero
    anotar(c, nacida=antes.get("nacida") or time.strftime("%Y-%m-%d %H:%M"), completa=False, descartada=False, lista=False)
    problemas = []
    git_nuevo = bool(antes.get("git_nuevo"))
    if not (c / ".git").exists():
        git_nuevo = _git(c, "init", "-q", "-b", "main", "--template=")[0] == 0
        if not git_nuevo:
            problemas.append("no se pudo iniciar git en la carpeta")
    creados = dict(antes.get("creados") or {})
    for rel, contenido, _regla in E.plan_seguro(c, E.detectar_nivel_carpeta(c, raiz)):
        if rel == ".claude/settings.json" and c.parent != raiz:
            heredado = _heredado(c.parent)
            if heredado:
                contenido = json.dumps(heredado, ensure_ascii=False, indent=2) + "\n"
        motivo = E.crear_nuevo(c, rel, contenido)
        if motivo is None:
            creados[rel] = _huella(c / rel)
        else:
            problemas.append(f"no se creó {rel}: {motivo}")
    anotar(c, creados=creados, git_nuevo=git_nuevo)
    commit = antes.get("commit") or ""
    if creados and not commit and git_sin_estrenar(c) and (c / ".git").is_dir():
        listos = [rel for rel in creados if _git(c, "add", "--", rel)[0] == 0]   # de a uno: uno ignorado no frena a los demás
        # «--only -- archivos»: si alguien ya había preparado otra cosa para guardar, no entra en este commit
        code = _git(c, "commit", "-q", "-m", "Carpeta nueva con la estructura completa", "--only", "--", *listos,
                    config=("commit.gpgsign=false", "user.useConfigOnly=true"))[0] if listos else 1
        if code == 0:
            commit = _git(c, "rev-parse", "HEAD")[1]
        elif _git(c, "config", "user.email")[0] != 0:
            problemas.append("el primer commit NO se hizo, porque git no sabe quién es la persona (sigue abajo)")
        else:
            problemas.append("el primer commit NO se pudo hacer (sigue abajo)")
    return anotar(c, commit=commit, problemas=problemas, completa=True)


# ───────────────────────── lo que se le dice a Claude ─────────────────────────
def _ruta_sana(p) -> bool:
    return bool(re.fullmatch(r"[\w .:/()+,-]{1,200}", str(p).replace("\\", "/")))


def _para_comando(c: Path) -> str:
    """La carpeta entre comillas. Con algo raro en la ruta no se la escribe: el comando se corre parado en ella."""
    return '"' + (str(c).replace("\\", "/") if _ruta_sana(c) else ".") + '"'


def _comando(programa: str, *args) -> str:
    ruta = str(Path(__file__).resolve().parent / programa).replace("\\", "/")
    return " ".join(["py -3" if os.name == "nt" else "python3", f'"{ruta}"' if _ruta_sana(ruta) else programa, *args])


def _duenia_github(c: Path, raiz: Path) -> str:
    """La cuenta de la caja de arriba, si tiene su repositorio en GitHub: el de adentro va en la misma."""
    if c.parent == raiz or not (c.parent / ".git").exists():
        return ""
    code, url = _git(c.parent, "remote", "get-url", "origin")
    m = re.search(r"github\.com[:/]([A-Za-z0-9-]+)/", url) if code == 0 else None
    return m.group(1) if m else ""


def _comando_github(c: Path, raiz: Path, duenia: str) -> str:
    nombre = unicodedata.normalize("NFKD", c.name).encode("ascii", "ignore").decode()
    nombre = re.sub(r"[^A-Za-z0-9._-]+", "-", nombre).strip("-.")[:80] or "proyecto"
    return f'gh repo create "{duenia + "/" if duenia else ""}{nombre}" --private --source {_para_comando(c)} --remote origin --push'


def hay_gh() -> bool:
    # una app abierta desde el Dock no siempre trae en el PATH la carpeta de Homebrew
    return bool(shutil.which("gh")) or any(os.path.exists(x) for x in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"))


def falta(c: Path) -> set:
    res = set()
    if _git(c, "for-each-ref", "--count=1") == (0, ""):
        res.add("commit")
    agentes = c / ".claude" / "agents"
    if not (agentes.is_dir() and any(agentes.glob("pm-*.md"))):
        res.add("equipo")
    if not leer(c).get("sin_github") and _git(c, "remote", "get-url", "origin")[0] != 0:
        res.add("github")
    return res


def _sin_llenar(c: Path) -> bool:
    import estructura as E
    try:
        return (c / "CLAUDE.md").read_text(encoding="utf-8") == E.CLAUDE_BASE.format(nombre=E.nombre_limpio(c))
    except (OSError, ValueError):
        return False


def mensaje(c: Path, raiz: Path, ficha: dict, pendiente: set, nueva: bool) -> str:
    import estructura as E
    nombre = E.nombre_seguro(c.name)
    if nueva:
        creados = ", ".join(E.texto_seguro(x, 80) for x in ficha.get("creados") or {}) or "nada, ya estaba todo"
        L = [f"[metodo · carpeta nueva] La carpeta {nombre} es un proyecto nuevo y le creé lo que le faltaba: {creados}"
             + ("; con su git y un primer commit." if ficha.get("commit") else ".")]
        L += [f"Atención: {E.texto_seguro(p)}." for p in ficha.get("problemas") or []]
        L.append("Antes de trabajar en el proyecto, terminá de armarla vos en esta misma pasada, sin preguntarle a la persona nada técnico:")
    else:
        L = [f"[metodo · carpeta nueva] La carpeta {nombre}, creada hace poco, no está terminada de armar. Hacelo vos antes de seguir, sin preguntarle a la persona nada técnico:"]
    pasos = []
    if "commit" in pendiente:
        pasos.append("Guardá el primer commit, que falta. Si git no sabe quién es la persona, poné su nombre y su correo SOLO en esa carpeta (git config user.name y "
                     "user.email, sin --global): su nombre sale de su ficha personal y el correo de su cuenta de GitHub (gh api user: "
                     "<id>+<login>@users.noreply.github.com); preguntale únicamente lo que no encuentres. Después corré "
                     + _comando("nacer.py", "completar", _para_comando(c)) + " , que hace el commit.")
    if _sin_llenar(c):
        pasos.append("Completá CLAUDE.md y docs/PRD.md con lo que de verdad se sabe. Nada inventado: lo que falte queda «Por confirmar».")
    if "equipo" in pendiente:
        pasos.append("Creá el equipo con la skill metodo:crear-agente: el jefe de proyecto (pm-<proyecto>) y los especialistas que hagan falta, en "
                     ".claude/agents/ de ESA carpeta. Después corré " + _comando("agente-principal.py", "--carpeta", _para_comando(c))
                     + " (deja al jefe de proyecto al frente de las próximas sesiones de la carpeta).")
    if pasos or "github" in pendiente:
        pasos.append("Guardá eso en un commit agregando SOLO los archivos que escribiste vos, uno por uno por su nombre (git add -- CLAUDE.md docs/PRD.md …). "
                     "Nunca git add -A ni git add . : puede haber claves o archivos personales. Lo que ya estaba en la carpeta no se sube sin decírselo a la persona.")
    if "github" in pendiente:
        duenia = _duenia_github(c, raiz)
        cuenta = duenia or "<cuenta>"
        pasos.append(f"Recién entonces hacele a la persona UNA sola pregunta, de sí o no: ¿Guardo una copia privada de la carpeta {nombre} en la cuenta "
                     f"de GitHub {cuenta}?" +("" if duenia else " (la cuenta sale de: gh api user --jq .login)") + ". Sin su sí no se crea nada. Con su sí, hacelo vos: "
                     + ("" if hay_gh() else "primero instalá el programa de GitHub (gh), que no lo encuentro en esta computadora (Mac: brew install gh; Windows: "
                        "winget install GitHub.cli), y después ")
                     + _comando_github(c, raiz, duenia) + " . Contáselo en una línea. Si falla o un permiso lo frena (no lo rodees), dejale UN comando: ese "
                     "mismo, con gh auth login --web antes si gh no tiene su cuenta. Si dice que no: "
                     + _comando("nacer.py", "sin-github", _para_comando(c)) + " , y no se le ofrece más.")
    L += [f"{i}. {p}" for i, p in enumerate(pasos, 1)]
    L.append(f"Si no es un proyecto: {_comando('nacer.py', 'descartar', _para_comando(c))} y no se avisa más."
             + (" Si era para clonar ahí un repositorio, o para que lo arme una herramienta que pide la carpeta vacía (npm create, create-next-app, "
                "django-admin…), agregale --vaciar: aparta lo creado y queda vacía." if nueva else ""))
    if not _ruta_sana(c):
        L.append('Los comandos con "." van parado en la carpeta.')
    L.append(E.SON_DATOS)
    return "\n".join(L)


def preguntar(c: Path, abriendo: bool) -> str:
    """La que parece nueva pero no está vacía y suelta: no se escribe nada, se le cuenta a Claude una vez por camino."""
    import estructura as E
    anotar(c, **{"avisada_al_abrir" if abriendo else "avisada_al_trabajar": time.time()})
    visto = []
    if not vacia(c):
        visto.append("ya tiene cosas adentro")
    repo = _repo_de_arriba(c)
    if repo:
        visto.append(f"está adentro del repositorio {E.nombre_seguro(repo.name)}")
    if not visto:
        visto.append(f"está en {E.nombre_seguro(c.parent.name)}, que mezcla proyectos y carpetas comunes")
    if repo:
        visto[-1] += f" (si la completás va a tener su propio git y {E.nombre_seguro(repo.name)} no va a guardar lo que haya adentro)"
    return (f"[metodo · carpeta nueva] La carpeta {E.nombre_seguro(c.name)} parece nueva, pero {' y '.join(visto)}: no escribí nada. Si es un proyecto NUEVO, "
            f"corré {_comando('nacer.py', 'completar', _para_comando(c))} y seguí lo que diga. Si es una carpeta común, o una copiada, sincronizada, bajada o que ya "
            f"existía, no lo corras y seguí con lo tuyo. {E.SON_DATOS}")


def nacer(c: Path, raiz: Path) -> str:
    with Traba(c) as mia:
        if not mia:
            return ""
        ficha = completar(c, raiz)
    return mensaje(c, raiz, ficha, falta(c), True)


# ───────────────────────── los dos disparadores ─────────────────────────
def _tope_git():
    import estructura as E
    E.LIMITE_GIT = time.monotonic() + TOPE_GIT


def al_abrir(cwd: str) -> str:
    raiz = raiz_proyectos()
    c = Path(os.path.realpath(cwd))
    if raiz not in c.parents or any(x.startswith(".") for x in c.relative_to(raiz).parts):   # afuera, o una copia de trabajo (es una hija)
        return ""
    import estructura as E
    _tope_git()
    for p in (c, *c.parents):   # primero la de la sesión; después la que la contiene, sin pasar de un proyecto a otro
        if p == raiz:
            return ""
        ficha = leer(p)
        if ficha.get("descartada") or ficha.get("lista"):
            return ""
        if ficha.get("nacida") and not vacia(p):
            if ficha.get("completa") is False and git_sin_estrenar(p):   # quedó a medias (proceso cortado): se retoma
                return nacer(p, raiz)
            pendiente = falta(p)
            if not pendiente:
                anotar(p, lista=True)
                return ""
            return mensaje(p, raiz, ficha, pendiente, False)
        if ficha.get("avisada_al_abrir"):
            return ""
        que = que_hacer(p, raiz, True)
        if que == "nace":
            return nacer(p, raiz)
        if que:
            # puede ser otro proyecto o una subcarpeta del de arriba: se pregunta y, si el de arriba está a medio armar, se avisa SIN sus órdenes
            texto = preguntar(p, True)
            arriba = next((m for m in p.parents if raiz in m.parents and leer(m).get("nacida") and not leer(m).get("lista")), None)
            if arriba and falta(arriba):
                texto += (f"\nAdemás, {E.nombre_seguro(arriba.name)}, la carpeta de arriba, quedó sin terminar de armar: sus pasos salen al abrir una sesión en ella.")
            return texto
        if E.es_caja(p) or os.path.lexists(p / ".git"):
            return ""
    return ""


def se_encarga(c: Path) -> bool:
    """¿De esta carpeta se ocupa este programa? (recién creada, sin terminar de armar, o dicho que no es un proyecto). Lo pregunta el
    aviso de estructura.py para no decir lo mismo dos veces. Ante cualquier problema, no: el otro aviso sale."""
    try:
        if apagado():
            return False
        raiz, c = raiz_proyectos(), Path(os.path.realpath(c))
        ficha = leer(c)
        if ficha.get("descartada") or ficha.get("nacida"):
            return not ficha.get("lista")
        if ficha.get("avisada_al_abrir"):   # los dos avisos corren a la vez: solo en esa apertura habla este
            return time.time() - ficha["avisada_al_abrir"] < 60
        return bool(que_hacer(c, raiz, True))
    except Exception:
        return False


def sin_github(c: Path) -> bool:
    """La persona dijo que no quiere la copia en GitHub (lo pregunta el aviso de estructura.py)."""
    try:
        return bool(leer(Path(os.path.realpath(c))).get("sin_github"))
    except Exception:
        return False


def _nuevas(raiz: Path):
    """Carpetas nacidas hace menos de una hora, hasta cuatro niveles. Solo lista; baja por carpetas visibles que no son técnicas y, más
    allá del primer nivel, solo si son un proyecto (un área): ahí adentro puede nacer otro."""
    pila = [(raiz, 1)]
    while pila:
        d, nivel = pila.pop()
        try:
            hijas = [Path(e.path) for e in os.scandir(d) if e.is_dir(follow_symlinks=False) and not nombre_comun(e.name)]
        except OSError:
            continue
        for p in hijas:
            try:
                edad = nacida_hace(p)
                if edad is None:   # sin fecha de nacimiento: en una carpeta vacía, su último cambio es cuando se creó
                    edad = time.time() - os.stat(p).st_ctime if vacia(p) else None
            except OSError:
                continue
            if edad is not None and edad < RECIEN_AL_TRABAJAR:
                yield p
            if nivel < 4 and (nivel == 1 or (p / ".git").exists() or (p / "CLAUDE.md").is_file()):
                pila.append((p, nivel + 1))


_ANTES_DE_LA_ORDEN = {"sudo", "command", "time", "then", "do", "else", "if", "while", "until", "!", "{", "env"}


def _ordenes(texto: str, powershell: bool) -> list:
    """El comando partido en órdenes y cada una en palabras, con las comillas resueltas. Simple a propósito: lo que no entiende (llaves,
    variables armadas antes, texto de un «<<») no coincide con ninguna carpeta, y esa se ve al abrir una sesión en ella."""
    escape = "`" if powershell else "\\"
    ordenes, palabras, palabra, comilla, salto = [], [], None, "", False
    i, n = 0, len(texto)

    def cerrar():
        nonlocal palabra, salto
        if palabra is not None:
            if not salto:
                palabras.append(palabra)
            palabra, salto = None, False

    while i < n:
        x = texto[i]
        if comilla:
            if x == comilla:
                comilla = ""
            elif x == escape and comilla == '"' and i + 1 < n and (powershell or texto[i + 1] in '"\\$`\n'):
                i += 1
                palabra += texto[i]
            else:
                palabra += x
        elif x in "'\"":
            comilla, palabra = x, palabra or ""
        elif x == escape and i + 1 < n:
            i += 1
            if texto[i] != "\n":
                palabra = (palabra or "") + texto[i]
        elif x in "<>":
            if texto.startswith("<<", i):   # lo que sigue es texto, no órdenes
                break
            if palabra is not None and palabra.isdigit():
                palabra = None
            cerrar()
            while i + 1 < n and texto[i + 1] in ">&|":
                i += 1
            salto = True   # la palabra que sigue es a dónde se escribe
        elif x in ";|&()\n":
            cerrar()
            salto = False
            ordenes.append(palabras)
            palabras = []
        elif x.isspace():
            cerrar()
        elif x == "#" and palabra is None:
            while i + 1 < n and texto[i + 1] != "\n":
                i += 1
        else:
            palabra = (palabra or "") + x
        i += 1
    cerrar()
    return [o for o in [*ordenes, palabras] if o]


def _carpetas_que_crea(texto: str, powershell: bool) -> list:
    """[(carpeta tal como está escrita, desde dónde)] de las órdenes que crean carpetas."""
    res, base = [], ""   # `base`: adónde fue llevando el propio comando con `cd`
    for o in _ordenes(texto, powershell):
        while o and (o[0].lower() in _ANTES_DE_LA_ORDEN or re.match(r"\w+=", o[0])):
            o = o[1:]
        if not o:
            continue
        programa, resto, desde = re.split(r"[\\/]", o[0])[-1].lower(), o[1:], base
        if programa.endswith(".exe"):
            programa = programa[:-4]
        if programa in ("cd", "chdir", "pushd", "set-location", "sl"):
            adonde = [a for a in resto if not a.startswith("-")]
            if adonde:
                base = os.path.join(base, _ampliar(adonde[0]))
        elif programa == "git":
            while resto and resto[0].startswith("-"):
                if resto[0] == "-C" and len(resto) > 1:
                    desde = os.path.join(desde, resto[1])
                resto = resto[2 if resto[0] in ("-C", "-c") else 1:]
            if resto[:1] != ["init"]:
                continue
            donde, salta = [], False
            for a in resto[1:]:
                if not a.startswith("-") and not salta:
                    donde.append(a)
                salta = a in ("-b", "--initial-branch", "--template", "--separate-git-dir", "--object-format")
            res += [(a, desde) for a in donde or ["."]]
        elif programa in ("mkdir", "md", "new-item", "ni") or (programa == "install" and any(re.match(r"-[A-Za-z]*d|--directory$", a) for a in resto)):
            resto = [a.split(":", 1)[1] if a.lower().startswith(("-path:", "-literalpath:")) else a for a in resto]   # PowerShell: -Path:C:\…
            res += [(a, desde) for a in resto if a and not a.startswith("-")]
    return res


def _igual(a: str) -> str:
    return unicodedata.normalize("NFC", a).casefold()


def _ampliar(ruta: str) -> str:
    ruta = re.sub(r"^(~|\$HOME|\$\{HOME\}|\$env:USERPROFILE|%USERPROFILE%)(?=[\\/]|$)", lambda _: str(Path.home()), ruta, flags=re.I)
    return re.sub(r"^/([A-Za-z])(?=/)", r"\1:", ruta) if os.name == "nt" else ruta   # /c/Users en Git Bash


def _es_esta(escrita: str, c: Path, desde: str) -> bool:
    """¿Lo escrito nombra la carpeta `c` (o algo que está adentro)? Por la ruta entera. Una relativa puede venir después de un `cd` que acá no
    se ve: ahí tiene que coincidir completa con el final de la ruta de `c`."""
    ruta = _ampliar(escrita.strip())
    if not ruta:
        return False
    entera = os.path.normpath(os.path.join(desde, ruta))
    if os.path.isabs(ruta) or os.path.isdir(entera):
        for p in (Path(entera), *Path(entera).parents):
            try:
                if os.path.samefile(p, c):
                    return True
            except OSError:
                continue
        return False
    partes = [x for x in re.split(r"[\\/]", ruta) if x not in ("", ".", "..")]
    if partes and "$" in partes[0]:
        partes = partes[1:]
    for k in range(1, min(len(partes), len(c.parts)) + 1):
        if [_igual(x) for x in partes[:k]] == [_igual(x) for x in c.parts[-k:]] and c.joinpath(*partes[k:]).is_dir():
            return True
    return False


def tras_herramienta(datos: dict) -> str:
    entrada = datos.get("tool_input")
    if not isinstance(entrada, dict):
        return ""
    cwd = str(datos.get("cwd") or os.getcwd())
    if entrada.get("command"):
        escritas = [(a, os.path.join(cwd, _ampliar(d))) for a, d in _carpetas_que_crea(str(entrada["command"]), datos.get("tool_name") == "PowerShell")]
    else:
        escritas = [(os.path.dirname(str(entrada.get("file_path") or "")), cwd)]
    escritas = [x for x in escritas if x[0]]
    if not escritas:   # casi siempre: no se crea ninguna carpeta y no se mira nada
        return ""
    raiz = raiz_proyectos()
    textos = []
    _tope_git()
    corte = time.monotonic() + TOPE_GIT
    for c in sorted(_nuevas(raiz)):
        if time.monotonic() > corte:   # muchas juntas: las que queden se completan al abrirlas
            break
        if not any(_es_esta(a, c, d) for a, d in escritas):
            continue
        ficha = leer(c)
        # ya atendida; salvo que nació y ahora está vacía otra vez
        if ficha and (ficha.get("descartada") or not ficha.get("nacida") or not vacia(c)):
            continue
        que = que_hacer(c, raiz, False)
        if que:
            textos.append(nacer(c, raiz) if que == "nace" else preguntar(c, False))
    return "\n\n".join(t for t in textos if t)


def modo_hook():
    """Nunca falla ni frena: cualquier problema = silencio."""
    try:
        if apagado():
            return
        datos = json.loads(sys.stdin.read() or "{}")
        evento = datos.get("hook_event_name")
        if evento == "SessionStart":
            texto = al_abrir(datos.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        elif evento == "PostToolUse":
            texto = tras_herramienta(datos)
        else:
            return
        if texto:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": evento, "additionalContext": texto}}, ensure_ascii=False))
    except Exception:
        return


# ───────────────────────── a pedido ─────────────────────────
def _vaciar(c: Path, ficha: dict) -> str:
    """Aparta lo que creó este programa. Devuelve '' o el motivo para no hacerlo: ante cualquier cosa de más, no toca nada."""
    creados = ficha.get("creados") or {}
    if not creados or not ficha.get("git_nuevo"):
        return "lo que hay no lo creó todo este programa"
    hay = set()
    for base, dirs, archivos in os.walk(c):
        if Path(base) == c and ".git" in dirs:
            dirs.remove(".git")
        if any((Path(base) / d).is_symlink() for d in dirs):
            return "hay enlaces"
        hay |= {(Path(base) / a).relative_to(c).as_posix() for a in archivos if a not in IGNORABLES}
    hay.discard(".claude/settings.local.json")
    if hay != set(creados) or any(_huella(c / r) != h for r, h in creados.items()):
        return "hay archivos agregados o cambiados"
    code, refs = _git(c, "for-each-ref", "--format=%(objectname)")
    if code != 0 or refs != (ficha.get("commit") or "") or _git(c, "remote") != (0, ""):
        return "su git ya tiene otras cosas"
    destino = dir_estado() / "apartado" / f"{time.strftime('%Y%m%d-%H%M%S')}-{_ficha(c).stem[:8]}"
    for rel in [*creados, ".git"]:
        (destino / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(c / rel), str(destino / rel))
    for d in ("docs/planes", "docs", ".claude"):
        try:
            (c / d).rmdir()   # solo si quedó vacía
        except OSError:
            pass
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Una carpeta de proyecto nueva nace completa.")
    sub = ap.add_subparsers(dest="que", required=True)
    sub.add_parser("hook", help="modo de los hooks (silencioso)")
    p = sub.add_parser("completar", help="completa la carpeta a pedido")
    p.add_argument("carpeta")
    p = sub.add_parser("descartar", help="la carpeta no es un proyecto: no se avisa más")
    p.add_argument("carpeta")
    p.add_argument("--vaciar", action="store_true", help="además aparta lo creado, si nadie lo tocó")
    p = sub.add_parser("sin-github", help="la persona no quiere la copia en GitHub: no se ofrece más")
    p.add_argument("carpeta")
    a = ap.parse_args(argv)
    if a.que == "hook":
        modo_hook()
        return 0
    import estructura as E
    c, raiz = Path(os.path.realpath(a.carpeta)), raiz_proyectos()
    if not c.is_dir() or raiz not in c.parents:
        print("Falta: esa carpeta no existe o no está adentro de Proyectos ✗")
        return 1
    if a.que == "descartar":
        motivo = _vaciar(c, leer(c)) if a.vaciar else ""
        if motivo:
            print(f"Falta: no la vacié, {motivo}; no toqué nada ✗")
            return 1
        anotar(c, descartada=True)
        print(f"Listo ✓ {E.nombre_seguro(c.name)} no se vuelve a mirar" + (f"; lo creado quedó apartado en {dir_estado() / 'apartado'}" if a.vaciar else ""))
        return 0
    if a.que == "sin-github":
        anotar(c, sin_github=True)
        print(f"Listo ✓ {E.nombre_seguro(c.name)} queda solo en esta computadora; la copia en GitHub no se ofrece más al abrirla")
        return 0
    if not git_sin_estrenar(c):
        print("Falta: ya tiene commits o remoto, es una copia de trabajo o su git trae programas propios; para esa usá `estructura.py arreglar` ✗")
        return 1
    print(nacer(c, raiz) or "Falta: otra sesión la está completando ✗")
    return 0


if __name__ == "__main__":
    sys.exit(main())
