#!/usr/bin/env python3
"""estructura_orden — el bucle de orden que se arregla solo (C140). Lo usa estructura.py (subcomandos auto, aplicar, deshacer, resumen, orden-config).

Disparador: automático — hook de apertura propio (`estructura.py orden-semanal`, hooks.json), la primera vez de cada semana;
a mano: estructura.py auto | aplicar | deshacer | resumen | orden-config.

Tres grupos (decisión del dueño, 2026-10-16):
  1. SEGURO Y REVERSIBLE: se aplica solo (encendido por defecto; se apaga con `orden-config --apagar`).
     Un commit por arreglo, prueba que lo verifica, registro y comando de deshacer. Nunca hace push.
       · ruta movida: el CLAUDE.md cita una ruta que git muestra renombrada → se reescribe con la ruta nueva
       · documentos vivos que faltan (esqueleto de docs/PRD.md, decisiones.md, planes/)
       · caja atrasada respecto de GitHub que solo necesita avanzar (fast-forward, árbol limpio)
       · REANUDAR.md en la raíz (lugar viejo) → se mueve a .claude/prompts/REANUDAR.md: copia, comprobación byte a byte y un
         solo commit; si algo falla se restaura. Es la única escritura bajo `.claude/` del bucle (texto inerte, ruta fija en reanudar_ruta.py)
  2. DE JUICIO: lo decide Claude con evidencia del disco y la verifica una segunda IA; se aplica con
     `estructura.py aplicar <id> --verificado-por <IA>` (IA de una lista cerrada; es una declaración, no un control).
       · ruta citada que no existe, sin renombrado en git, pero hay UN solo archivo con ese nombre en la caja
  3. DE LA PERSONA: nunca se aplica solo; llega como UNA pregunta de sí/no (qué se encontró, qué se propone, por qué).
       · cualquier cosa sensible (hooks, settings, .mcp.json, .github/, lo que corre solo), borrar o mover carpetas,
         caja sin repositorio, claves versionadas, decisiones de negocio
Nunca borra ni mueve nada. Solo escribe el CLAUDE.md y .md de docs/ (lista de permitidos), nunca ejecuta hooks de git,
y la pasada del arranque tiene tope total de tiempo (C152).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import estructura as E
import reanudar_ruta as RR
from estructura_consejo import CARPETAS_AJENAS

# (a) Condición del revisor de 0.49.0 (C152): lo que el bucle ESCRIBE va por lista de PERMITIDOS, no de prohibidos.
# Solo el CLAUDE.md de la caja y documentos .md dentro de docs/. Cualquier otra ruta no se toca, aunque no figure abajo.
ESCRIBIBLES_RAIZ = ("CLAUDE.md",)
ESCRIBIBLES_CARPETA = "docs/"
ESCRIBIBLES_EXT = ".md"
# Lo que trae GitHub al avanzar una caja atrasada no se puede reducir a docs/ (sería frenar todo repo con código):
# ahí vale «sensible = lo que puede correr solo», con una regla amplia (fragmentos + toda carpeta o archivo con punto
# + extensiones que el sistema ejecuta solo) y además el modo del archivo (ejecutable, enlace, submódulo).
SENSIBLES = (".claude/settings", ".claude/hooks", "hooks/", ".mcp.json", ".github/", "launchd", ".plist",
             "settings.json", "settings.local", "instalar", "install", "crontab", ".env", "CLAUDE.local",
             "githooks", "husky", "autostart", "startup", "launchagents", "launchdaemons", "systemd", "cron")
EXT_QUE_CORREN = (".plist", ".service", ".timer", ".desktop", ".sh", ".command", ".ps1", ".psm1", ".bat", ".cmd",
                  ".vbs", ".lnk", ".reg", ".exe", ".msi", ".scpt", ".applescript", ".workflow",
                  ".url", ".hta", ".wsf", ".com", ".scr", ".cpl")
PUNTO_INERTES = (".gitignore", ".gitkeep")   # archivos con punto que no ejecutan nada
MODOS_QUE_CORREN = ("100755", "120000", "160000")   # ejecutable, enlace simbólico, submódulo
# (b) Quién verificó un hallazgo de juicio: lista cerrada. Es una DECLARACIÓN de quien corre el comando, no un control:
# el programa no puede comprobar que otra IA lo haya visto (por eso nada automático aplica el grupo 2).
VERIFICADORES = ("gemini", "codex", "gpt", "claude", "opus", "sonnet", "haiku", "pal", "persona")
# (c) Tope de tiempo TOTAL de la pasada del arranque (no solo entre cajas): revisar + aplicar.
TOPE_REVISAR = 7    # la app corta el hook a los 15 s: lo que no entra sigue en la próxima sesión
TOPE_TOTAL = 9
SEMANA = 7
MAX_DECIDIR = 3      # más que esto, el resumen de apertura sale en una línea


class TiempoAgotado(Exception):
    """Se terminó el tiempo de la pasada: lo que falta queda para la próxima."""


# ---------------------------------------------------------------- estado y config
def dir_config() -> Path:
    c = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(c) if c else Path.home() / ".claude"


def dir_estado() -> Path:
    d = os.environ.get("CLAUDE_PLUGIN_DATA")
    base = Path(d) if d else dir_config() / "metodo-estado"
    return base / "orden"


def archivo_config() -> Path:
    return dir_config() / "metodo-orden.json"


def estado_encendido() -> tuple:
    """(encendido, motivo). Encendido por defecto: sin archivo, o sin la clave, corre.
    Solo se apaga si metodo-orden.json dice explícitamente aplicar:false (orden-config --apagar).
    Archivo ilegible, roto o que no es un objeto → APAGADO: ante la duda no se escribe en las cajas."""
    try:
        txt = archivo_config().read_text(encoding="utf-8")
    except FileNotFoundError:
        return True, "encendida por defecto"
    except OSError:
        return False, "apagada: no se pudo leer metodo-orden.json"
    try:
        cfg = json.loads(txt)
    except ValueError:
        return False, "apagada: metodo-orden.json está roto (se corrige con orden-config --encender)"
    if not isinstance(cfg, dict):
        return False, "apagada: metodo-orden.json está roto (se corrige con orden-config --encender)"
    if "aplicar" not in cfg:
        return True, "encendida por defecto"
    if cfg["aplicar"] is False:
        return False, "apagada por vos"
    if cfg["aplicar"] is True:
        return True, "encendida por vos"
    return False, "apagada: el valor de «aplicar» en metodo-orden.json no es verdadero/falso"


def aplicar_encendido() -> bool:
    return estado_encendido()[0]


def _norm(rel: str) -> str:
    return rel.replace("\\", "/")


def puede_escribir(rel: str) -> bool:
    """Lista de PERMITIDOS de lo que el bucle escribe: el CLAUDE.md de la caja o un .md dentro de docs/."""
    r = _norm(rel)
    if not r or r.startswith("/") or re.match(r"^[A-Za-z]:", r):
        return False
    if any(p in ("", ".", "..") or p.startswith(".") for p in r.split("/")):
        return False
    if r in ESCRIBIBLES_RAIZ:
        return True
    return r.startswith(ESCRIBIBLES_CARPETA) and r.lower().endswith(ESCRIBIBLES_EXT) and not es_sensible(r)


def es_sensible(rel: str) -> bool:
    """¿Puede correr solo en la compu (hooks, permisos, servicios, instaladores, scripts)? Ante la duda, sí."""
    r = _norm(rel)
    bajo = r.lower()
    if any(s.lower() in bajo for s in SENSIBLES):
        return True
    if any(p.startswith(".") and p not in PUNTO_INERTES for p in r.split("/") if p):
        return True
    return bajo.endswith(EXT_QUE_CORREN)


def registrar(entrada: dict):
    d = dir_estado()
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "registro.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def leer_registro() -> list:
    try:
        out = []
        for l in (dir_estado() / "registro.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
        return out
    except OSError:
        return []


def _sha_valido(sha) -> bool:
    return isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) is not None


def _id(*partes) -> str:
    return hashlib.sha1("|".join(partes).encode("utf-8")).hexdigest()[:8]


# ---------------------------------------------------------------- git
def _sin_hooks() -> str:
    """Carpeta vacía para core.hooksPath: el bucle nunca ejecuta hooks de git (ni los de la caja ni los que traiga GitHub)."""
    d = dir_estado() / "sin-hooks"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d.as_posix()   # en Windows, con / (git las entiende y no hay escapes con \)


def git(caja, *args, entorno=None):
    """Toda llamada a git del bucle: sin hooks y dentro del tope total de la pasada (E.LIMITE_GIT recorta el tiempo)."""
    _queda_tiempo()
    return E.ejecutar_git(*args, cwd=caja, config=("core.hooksPath=" + _sin_hooks(),), entorno=entorno)


def _queda_tiempo():
    if E.LIMITE_GIT is not None and time.monotonic() >= E.LIMITE_GIT:
        raise TiempoAgotado()


def rama_principal(caja: Path) -> str:
    c2, ppal = git(caja, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return ppal.replace("origin/", "") if c2 == 0 and ppal else "main"


def arbol_ocupado(caja: Path) -> str:
    """Motivo por el que NO se toca la caja ahora (otra sesión o git a mitad de algo), o ''."""
    g = caja / ".git"
    if not g.is_dir():
        return "no es un repositorio"
    for marca in ("index.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if (g / marca).exists():
            return f"git está a mitad de algo ({marca})"
    code, rama = git(caja, "branch", "--show-current")
    if code != 0 or not rama:
        return "la carpeta está en un estado suelto (sin rama)"
    if rama != rama_principal(caja):
        return f"está trabajando en la rama «{rama}» (los arreglos automáticos van solo en la rama principal)"
    return ""


def archivo_limpio(caja: Path, rel: str) -> bool:
    code, out = git(caja, "status", "--porcelain", "--", rel)
    return code == 0 and not out.strip()


def renombrados(caja: Path) -> dict:
    """{ruta_vieja: ruta_nueva} según la historia de git (relativas a la raíz del repo), la más reciente gana."""
    code, out = git(caja, "log", "-M", "--diff-filter=R", "--name-status", "--format=", "-n", "3000")
    mapa = {}
    if code != 0:
        return mapa
    for l in out.splitlines():
        p = l.split("\t")
        if len(p) == 3 and p[0].startswith("R"):
            mapa.setdefault(p[1], p[2])   # el log va del más nuevo al más viejo
    return mapa


def raiz_repo(caja: Path) -> Path:
    code, top = git(caja, "rev-parse", "--show-toplevel")
    return Path(top) if code == 0 and top else caja


# ---------------------------------------------------------------- hallazgos
def _rel(destino: Path, base: Path) -> str:
    """Ruta de `destino` relativa a `base`, resolviendo los dos (en macOS /var es /private/var)."""
    return os.path.relpath(str(destino.resolve()), str(base.resolve())).replace("\\", "/")


def _nueva_ruta(tok: str, caja: Path, top: Path, mapa: dict):
    """La ruta nueva de `tok` si git la muestra renombrada y existe, o None."""
    for base in dict.fromkeys([caja, top]):
        viejo = os.path.relpath(str((base / tok).resolve()), str(top.resolve())).replace("\\", "/")
        actual, visto = viejo, set()
        while actual in mapa and actual not in visto:
            visto.add(actual)
            actual = mapa[actual]
        if actual == viejo or tok.endswith("/"):   # solo archivos con renombrado exacto; las carpetas se deciden aparte
            continue
        if (top / actual).exists():
            nuevo = _rel(top / actual, base)
            return nuevo
    return None


def _unico_con_el_mismo_nombre(caja: Path, tok: str):
    tok = _norm(tok)   # una cita escrita con \ (Windows) se busca igual que con /
    nombre = tok.rstrip("/").rsplit("/", 1)[-1]
    if not nombre or tok.endswith("/"):
        return None
    code, out = git(caja, "ls-files")
    if code != 0:
        return None
    iguales = [l for l in out.splitlines() if l.rsplit("/", 1)[-1] == nombre]   # ls-files lista relativo a la caja
    return iguales[0] if len(iguales) == 1 and not iguales[0].startswith("..") else None


def hallazgos_caja(caja: Path, nivel: str) -> list:
    """[dict] con id, grupo, tipo, caja, y lo necesario para aplicar o preguntar."""
    h = []
    nombre = caja.name
    claude = caja / "CLAUDE.md"
    top = raiz_repo(caja)
    _queda_tiempo()
    if claude.is_file() and (caja / ".git").is_dir():
        faltan = E.rutas_citadas_que_faltan(E._lee(claude), caja)
        if faltan:
            mapa = renombrados(caja)
            for tok in faltan:
                if tok.startswith("~/"):
                    continue
                nueva = _nueva_ruta(tok, caja, top, mapa)
                if nueva and nueva != tok and not nueva.startswith(".."):
                    h.append(dict(id=_id(str(caja), "ruta", tok, nueva), grupo=1, tipo="ruta_movida", caja=str(caja), nombre=nombre,
                                  archivo="CLAUDE.md", antes=tok, despues=nueva,
                                  evidencia=f"git muestra que «{tok}» se renombró a «{nueva}» y esa ruta existe"))
                    continue
                cand = _unico_con_el_mismo_nombre(caja, tok)
                if cand:
                    rel = cand
                    h.append(dict(id=_id(str(caja), "cand", tok, rel), grupo=2, tipo="ruta_candidata", caja=str(caja), nombre=nombre,
                                  archivo="CLAUDE.md", antes=tok, despues=rel,
                                  evidencia=f"«{tok}» no existe y no hay renombrado en git, pero hay UN solo archivo llamado igual: «{rel}»"))
    # documentos vivos y demás esqueletos aditivos
    _queda_tiempo()
    try:
        plan = E.plan_seguro(caja, nivel)
    except Exception:
        plan = []
    for rel, contenido, regla in plan:
        if regla == "R23":
            continue   # las piezas de desarrollo (README, arquitectura, flujo…) las pide la persona con `arreglar --si`: un esqueleto vacío creado solo es un archivo más que nadie lee
        if es_sensible(rel):
            h.append(dict(id=_id(str(caja), "sens", rel), grupo=3, tipo="archivo_sensible", caja=str(caja), nombre=nombre, archivo=rel,
                          evidencia=f"falta {rel}, que es de los que cambian lo que corre solo o los permisos"))
        elif regla == "R12" and puede_escribir(rel) and (caja / ".git").is_dir() and E.necesita_documentos(caja) and not _esta_en_el_remoto(caja, rel):
            h.append(dict(id=_id(str(caja), "doc", rel), grupo=1, tipo="doc_vivo", caja=str(caja), nombre=nombre, archivo=rel,
                          contenido=contenido, evidencia=f"falta {rel} (documento vivo del molde)"))
    # el REANUDAR.md que dejó una versión vieja de /cerrar en la raíz
    _queda_tiempo()
    rea = _hallazgo_reanudar(caja)
    if rea:
        h.append(rea)
    # estructura que solo la persona decide
    _queda_tiempo()
    for tipo, r_id, msg in E.revisar_caja(caja, nivel):   # con las excepciones escritas ya descontadas
        if tipo == "error" and r_id in ("R1", "R6", "R8"):
            h.append(dict(id=_id(str(caja), "est", r_id, msg), grupo=3, tipo="estructura_" + r_id, caja=str(caja), nombre=nombre,
                          evidencia=msg))
    # caja atrasada que solo necesita avanzar
    _queda_tiempo()
    if (caja / ".git").is_dir():
        al_dia = _plan_al_dia(caja)
        if al_dia:
            h.append(al_dia)
    return h


def _hallazgo_reanudar(caja: Path):
    """REANUDAR.md en la raíz (lugar viejo), guardado en git, sin cambios y sin un REANUDAR.md ya en el lugar nuevo. Si no, nada:
    un archivo sin guardar en git no se puede deshacer, y con los dos lugares ocupados no se adivina cuál vale."""
    viejo, nuevo = Path(RR.ruta_vieja(caja)), Path(RR.ruta(caja))
    if not (caja / ".git").is_dir() or viejo.is_symlink() or not viejo.is_file() or nuevo.exists() or nuevo.is_symlink():
        return None
    code, _ = git(caja, "ls-files", "--error-unmatch", "--", RR.NOMBRE)
    if code != 0 or not archivo_limpio(caja, RR.NOMBRE):
        return None
    if git(caja, "check-ignore", "-q", "--", RR.RELATIVA)[0] == 0:   # el lugar nuevo está ignorado: git no lo guardaría, no se mueve
        return None
    return dict(id=_id(str(caja), "reanudar"), grupo=1, tipo="reanudar_en_raiz", caja=str(caja), nombre=caja.name,
                antes=RR.NOMBRE, despues=RR.RELATIVA,
                evidencia=f"el REANUDAR.md está en la raíz (lugar viejo); el único lugar es {RR.RELATIVA}")


def _esta_en_el_remoto(caja: Path, rel: str) -> bool:
    """Si el archivo ya está en la rama principal de GitHub, lo que falta es traerlo (caja atrasada), no crearlo."""
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        code, _ = git(caja, "cat-file", "-e", f"{ref}:{rel}")
        if code == 0:
            return True
    return False


def _trae_sensibles(caja: Path, rama: str) -> list:
    """Lo que el avance traería y puede correr solo: por ruta (es_sensible) o por modo (ejecutable, enlace, submódulo)."""
    code, out = git(caja, "diff", "--raw", "--no-renames", "-z", f"HEAD..origin/{rama}")
    if code != 0:
        return ["(no se pudo mirar)"]
    sens = []
    campos = out.split("\0")
    i = 0
    while i + 1 < len(campos):
        meta, ruta = campos[i], campos[i + 1]
        i += 2
        modos = meta.lstrip(":").split(" ")[:2]
        if es_sensible(ruta) or any(m in MODOS_QUE_CORREN for m in modos):
            sens.append(ruta)
    return sens


def pisaria(caja, desde, hasta):
    """Rutas que pasar de `desde` a `hasta` escribiría sobre algo que está en el disco y no en git. Lo ignorado git lo pisa sin
    avisar (una unión, una reversión o un retroceso no tienen opción para evitarlo), así que se mira antes. Lo que git reemplaza
    sabiendo (un enlace o archivo suyo que pasa a carpeta, o al revés) no cuenta, ni un puntero: con él git no escribe archivos."""
    c1, crudo = git(caja, "diff", "--raw", "--no-renames", "--diff-filter=d", "-z", desde, hasta, "--")
    c2, indice = git(caja, "ls-files", "-s", "-z")
    if c1 != 0 or c2 != 0:
        return ["(no se pudo mirar)"]
    indice = [x.split("\t", 1) for x in indice.split("\0") if "\t" in x]
    guardadas = {ruta.casefold() for meta, ruta in indice if not meta.startswith("160000 ")}   # en Mac y Windows «CRM/x» y «crm/x» son lo mismo
    pisa, crudo = [], crudo.split("\0")
    for meta, ruta in zip(crudo[0::2], crudo[1::2]):   # «:modo_viejo modo_nuevo sha sha estado»
        partes = ruta.split("/")
        tramos = ["/".join(partes[:n]) for n in range(1, len(partes) + 1)]
        if any(t.casefold() in guardadas for t in tramos):
            continue
        for t in tramos:
            en_disco = os.path.join(str(caja), *t.split("/"))
            if not os.path.lexists(en_disco):
                break
            if os.path.islink(en_disco) or not os.path.isdir(en_disco):
                pisa.append(ruta)
                break
            if t == ruta and meta.split(" ")[1] != "160000" and git(caja, "ls-files", "--others", "-z", "--", ":(top,literal)" + ruta)[1]:
                pisa.append(ruta)   # llega un archivo donde hay una carpeta con algo sin guardar en git
    return pisa


def _plan_al_dia(caja: Path):
    code, rama = git(caja, "branch", "--show-current")
    c2, ppal = git(caja, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    ppal = ppal.replace("origin/", "") if c2 == 0 and ppal else "main"
    if code != 0 or rama != ppal:
        return None
    c3, atras = git(caja, "rev-list", "--count", f"HEAD..origin/{ppal}")
    c4, delante = git(caja, "rev-list", "--count", f"origin/{ppal}..HEAD")
    c5, sucio = git(caja, "status", "--porcelain", "--untracked-files=no")
    if (c3, c4, c5) != (0, 0, 0) or not atras.isdigit() or atras == "0" or delante != "0" or sucio.strip():
        return None
    sens = _trae_sensibles(caja, ppal)
    if sens:
        return dict(id=_id(str(caja), "aldia-sens", atras), grupo=3, tipo="caja_atrasada_sensible", caja=str(caja), nombre=caja.name, archivo=sens[0],
                    evidencia=f"la copia está {atras} cambio(s) atrás de GitHub y lo que falta traer incluye {sens[0]}, que es de los que corren solo en tu compu")
    return dict(id=_id(str(caja), "aldia", atras), grupo=1, tipo="caja_atrasada", caja=str(caja), nombre=caja.name,
                rama=ppal, atras=int(atras), evidencia=f"la copia está {atras} cambio(s) atrás de GitHub y no tiene nada propio sin subir")


def todos(raiz: Path, tope_segundos: float = 0, solo=None, faltan=None) -> list:
    """Todos los hallazgos. Con tope_segundos corta la pasada ENTERA, también dentro de una caja (ninguna llamada a git
    pasa del tope): el arranque no se puede colgar. `solo`: rutas a mirar (todas si no se da); a `faltan` se agregan las que no
    se llegaron a revisar."""
    previo = E.LIMITE_GIT
    if tope_segundos:
        nuevo = time.monotonic() + tope_segundos
        E.LIMITE_GIT = nuevo if previo is None else min(previo, nuevo)

    def una(caja):
        c_path, c_nivel, _parent = caja
        try:
            _queda_tiempo()
            hs = hallazgos_caja(c_path, c_nivel)
            _queda_tiempo()   # una caja cortada a la mitad no deja hallazgos a medias
            return hs
        except TiempoAgotado:
            if faltan is not None:
                faltan.append(str(c_path))
            return []
        except Exception as e:   # un hallazgo roto no tapa a los demás
            return [dict(id=_id(str(c_path), "err"), grupo=2, tipo="no_se_pudo_revisar", caja=str(c_path), nombre=c_path.name,
                         evidencia=f"no se pudo revisar ({type(e).__name__})")]
    try:
        with ThreadPoolExecutor(E.HILOS_REVISAR) as hilos:   # solo mira; los arreglos se aplican después, de a uno
            cajas = [c for c in E.descubrir_cajas(raiz) if not c[0].name.startswith(".") and (not solo or str(c[0]) in solo)
                     and not set(c[0].relative_to(raiz).parts) & CARPETAS_AJENAS]   # copias de terceros: no se les hace ningún commit
            return [h for hs in hilos.map(una, cajas) for h in hs]
    finally:
        E.LIMITE_GIT = previo


# ---------------------------------------------------------------- aplicar
def _commit(caja: Path, cambios: dict, mensaje: str):
    """Guarda EXACTAMENTE esos bytes ({ruta: contenido, o None para sacarla}) en la rama principal, y devuelve el commit o None.
    Se arma en un índice aparte y no se vuelve a leer el disco: lo que otra sesión tenga sin guardar, preparado para guardar o esté
    escribiendo ahora no entra. La rama avanza solo si nadie la movió mientras tanto; si algo falla, git queda como estaba."""
    c0, rama = git(caja, "symbolic-ref", "-q", "HEAD")
    c1, cabeza = git(caja, "rev-parse", "HEAD")
    if c0 != 0 or c1 != 0 or rama != "refs/heads/" + rama_principal(caja):
        return None
    with tempfile.TemporaryDirectory(prefix="metodo-orden-") as td:
        aparte = {"GIT_INDEX_FILE": os.path.join(td, "indice")}
        if git(caja, "read-tree", cabeza, entorno=aparte)[0] != 0:
            return None
        for n, (rel, contenido) in enumerate(cambios.items()):
            if contenido is None:
                paso = git(caja, "update-index", "--force-remove", "--", rel, entorno=aparte)
            else:
                _c, previo = git(caja, "ls-tree", cabeza, "--", rel)
                if not previo and git(caja, "check-ignore", "-q", "--", rel)[0] == 0:
                    return None   # está ignorado: la persona decidió que git no lo guarde
                if isinstance(contenido, str):   # un contenido que git ya tiene, por su sha
                    c2, blob = 0, contenido
                else:
                    copia = Path(td) / f"contenido-{n}"
                    copia.write_bytes(contenido)
                    c2, blob = git(caja, "hash-object", "-w", "--path=" + rel, str(copia))
                modo = previo.split(" ")[0] if previo else "100644"
                paso = git(caja, "update-index", "--add", "--cacheinfo", f"{modo},{blob},{rel}", entorno=aparte) if c2 == 0 else (1, "")
            if paso[0] != 0:
                return None
        c3, arbol = git(caja, "write-tree", entorno=aparte)
        if c3 != 0:
            return None
        c4, sha = git(caja, "commit-tree", arbol, "-p", cabeza, "-m",
                      mensaje + "\n\nAutomático (metodo, orden de carpetas). Deshacer: estructura.py deshacer")
    if c4 != 0 or git(caja, "update-ref", "-m", "orden de carpetas", rama, sha, cabeza)[0] != 0:
        return None
    for _ in range(20):   # el índice de verdad, solo en estas rutas; otra sesión puede tenerlo tomado un instante
        if git(caja, "reset", "-q", "--", *cambios)[0] == 0:
            return sha
        time.sleep(0.1)
    git(caja, "update-ref", "-m", "orden de carpetas: se deshace", rama, cabeza, sha)
    return None


def deshecho(id_: str) -> bool:
    ultimo = next((e for e in reversed(leer_registro()) if e.get("id") == id_), None)
    return bool(ultimo and ultimo.get("estado") == "deshecho")


def verificador_valido(v) -> bool:
    """Lista cerrada (ej. «gemini», «codex», «claude-opus»). Texto libre como «ok» o «yo» no vale."""
    if not isinstance(v, str):
        return False
    v = v.strip().lower()
    if not v or len(v) > 40 or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", v):
        return False
    return any(v == x or v.startswith((x + "-", x + ".")) for x in VERIFICADORES)


def _primero_traer(h: dict) -> bool:
    """Orden de los arreglos: primero traer lo de GitHub, después lo que hace un commit."""
    return h["tipo"] != "caja_atrasada"


def aplicar_uno(h: dict, verificado_por: str = "") -> dict:
    """Aplica UN hallazgo. Devuelve la entrada del registro (estado aplicado / omitido / fallo)."""
    caja = Path(h["caja"])
    base = dict(id=h["id"], fecha=datetime.now().isoformat(timespec="seconds"), caja=h["caja"], tipo=h["tipo"], grupo=h["grupo"],
                evidencia=h.get("evidencia", ""), verificado_por=verificado_por)
    if h["grupo"] == 3:
        return dict(base, estado="omitido", motivo="es de la persona: nunca se aplica solo")
    if deshecho(h["id"]):
        return dict(base, estado="omitido", motivo="la persona lo deshizo: no se vuelve a aplicar solo")
    if h["grupo"] == 2:
        if not verificador_valido(verificado_por):
            return dict(base, estado="omitido", motivo="falta --verificado-por con una IA conocida (" + ", ".join(VERIFICADORES) + ")")
        base["verificacion"] = "declarada"   # la escribe quien corre el comando; el programa no la comprueba
    ocupado = arbol_ocupado(caja)
    if ocupado:
        return dict(base, estado="omitido", motivo=ocupado)
    t = h["tipo"]
    if t != "caja_atrasada":
        c_a, atras = git(caja, "rev-list", "--count", f"HEAD..origin/{rama_principal(caja)}")
        if c_a == 0 and atras != "0":   # un commit acá dejaría la copia y GitHub cada uno por su lado
            return dict(base, estado="omitido", motivo="primero hay que traer lo que está en GitHub")
    if t in ("ruta_movida", "ruta_candidata"):
        rel = h["archivo"]
        if not puede_escribir(rel):
            return dict(base, estado="omitido", motivo="el bucle solo escribe el CLAUDE.md y documentos de docs/")
        if not archivo_limpio(caja, rel):
            return dict(base, estado="omitido", motivo=f"{rel} tiene cambios sin guardar (puede estar editándolo otra sesión)")
        f = caja / rel
        if f.is_symlink() or not f.resolve().is_relative_to(caja.resolve()):
            return dict(base, estado="omitido", motivo="el archivo es un enlace o sale de la caja")
        try:
            antes_b = f.read_bytes()
            antes_txt = antes_b.decode("utf-8")
        except (OSError, ValueError):
            return dict(base, estado="omitido", motivo=f"{rel} no se pudo leer como texto")
        # solo en las líneas que el control miró (las históricas, como changelogs, no se tocan)
        lineas = antes_txt.split("\n")
        nuevas = [l if E._HISTORICA.search(l) else l.replace(f"`{h['antes']}`", f"`{h['despues']}`") for l in lineas]
        nuevo_txt = "\n".join(nuevas)
        if nuevo_txt == antes_txt:
            return dict(base, estado="omitido", motivo="la ruta ya no aparece")
        faltan_despues = E.rutas_citadas_que_faltan(nuevo_txt, caja)
        if h["antes"] in faltan_despues or h["despues"] in faltan_despues:   # prueba que lo verifica
            return dict(base, estado="fallo", motivo="la verificación no pasó; no se escribió nada")
        nuevo_b = nuevo_txt.encode("utf-8")   # en bytes: el fin de línea que tenía el archivo no cambia
        try:
            if f.read_bytes() != antes_b or not archivo_limpio(caja, rel):   # otra sesión lo tocó justo ahora
                return dict(base, estado="omitido", motivo="el archivo cambió mientras se preparaba el arreglo")
            f.write_bytes(nuevo_b)
        except OSError as e:
            return dict(base, estado="omitido", motivo=f"no se pudo escribir ({type(e).__name__})")
        sha = _commit(caja, {rel: nuevo_b}, f"orden: {rel} cita {h['despues']} en vez de {h['antes']}")
        if not sha:
            c_h, en_head = git(caja, "show", f"HEAD:{rel}")
            if c_h == 0 and en_head == nuevo_txt.strip():   # otra sesión ya hizo el mismo arreglo: no se le devuelve el texto viejo
                return dict(base, estado="omitido", motivo="otra sesión ya lo arregló")
            if not _si_sigue_igual(f, nuevo_b, lambda: f.write_bytes(antes_b)):
                return dict(base, estado="fallo", motivo="no se pudo commitear; otra sesión está escribiendo el archivo y no se le tocó")
            return dict(base, estado="fallo", motivo="no se pudo commitear; se restauró el texto")
        return dict(base, estado="aplicado", commit=sha, antes=h["antes"], despues=h["despues"],
                    deshacer=f"estructura.py deshacer {h['id']}")
    if t == "doc_vivo":
        rel = h["archivo"]
        if not puede_escribir(rel):
            return dict(base, estado="omitido", motivo="el bucle solo escribe el CLAUDE.md y documentos de docs/")
        if (caja / rel).exists():
            return dict(base, estado="omitido", motivo="ya existe")
        tramo, enlace = caja, False
        for parte in Path(rel).parts:   # docs/ (o una subcarpeta) no puede ser un enlace que lleve afuera
            tramo = tramo / parte
            enlace = enlace or tramo.is_symlink()
        if enlace or not (caja / rel).resolve().is_relative_to(caja.resolve()):
            return dict(base, estado="omitido", motivo="la ruta sale de la caja (enlace)")
        try:
            E.crear_nuevo(caja, rel, h["contenido"])
        except OSError as e:
            return dict(base, estado="omitido", motivo=f"no se pudo escribir ({type(e).__name__})")
        if not (caja / rel).exists():
            return dict(base, estado="fallo", motivo="no se pudo crear")
        contenido = h["contenido"].encode("utf-8")   # lo que escribió `crear_nuevo`, no lo que haya ahora en el disco
        sha = _commit(caja, {rel: contenido}, f"orden: agrega {rel} (documento vivo del molde)")
        if not sha:
            _si_sigue_igual(caja / rel, contenido, (caja / rel).unlink)
            return dict(base, estado="fallo", motivo="no se pudo commitear")
        return dict(base, estado="aplicado", commit=sha, despues=rel, deshacer=f"estructura.py deshacer {h['id']}")
    if t == "reanudar_en_raiz":
        return _mover_reanudar(caja, base)
    if t == "caja_atrasada":
        c5, sucio = git(caja, "status", "--porcelain", "--untracked-files=no")
        if c5 != 0 or sucio.strip():
            return dict(base, estado="omitido", motivo="tiene cambios sin guardar")
        if _trae_sensibles(caja, h["rama"]):
            return dict(base, estado="omitido", motivo="lo que trae GitHub incluye archivos sensibles (hooks, permisos, lo que corre solo): lo decide la persona")
        pisa = pisaria(caja, "HEAD", f"origin/{h['rama']}")
        if pisa:
            return dict(base, estado="omitido", motivo=f"traer lo de GitHub pisaría {pisa[0]}, que está en el disco y no en git (R8)")
        c0, previo = git(caja, "rev-parse", "HEAD")
        # --no-overwrite-ignore: si lo que llega pisaría algo ignorado (una carpeta con su propio repositorio), no avanza
        code, _ = git(caja, "merge", "-q", "--ff-only", "--no-overwrite-ignore", f"origin/{h['rama']}")
        c1, atras = git(caja, "rev-list", "--count", f"HEAD..origin/{h['rama']}")
        if code != 0 or atras != "0":
            return dict(base, estado="fallo", motivo="no pudo avanzar")
        c2, nuevo_head = git(caja, "rev-parse", "HEAD")
        return dict(base, estado="aplicado", commit=previo, antes=previo[:8], despues="origin/" + h["rama"], cabeza_nueva=nuevo_head,
                    deshacer=f"estructura.py deshacer {h['id']}")
    return dict(base, estado="omitido", motivo="tipo sin arreglo automático")


def _si_sigue_igual(f: Path, contenido: bytes, hacer) -> bool:
    """Corre `hacer` solo si el archivo todavía tiene lo que puso el arreglo: lo que otra sesión escribió encima no se pisa."""
    try:
        if f.read_bytes() != contenido:
            return False
        hacer()
        return True
    except OSError:
        return False


def _mover_reanudar(caja: Path, base: dict) -> dict:
    """Copia el REANUDAR.md de la raíz a su lugar único, comprueba que quedó idéntico, lo guarda en UN commit
    (deshacer = git revert) y recién ahí saca el viejo. Si algo falla, la raíz queda como estaba."""
    viejo, nuevo = Path(RR.ruta_vieja(caja)), Path(RR.ruta(caja))
    tramo = caja
    for parte in Path(RR.RELATIVA).parts[:-1]:   # .claude/ y .claude/prompts/ no pueden ser enlaces que lleven afuera
        tramo = tramo / parte
        if tramo.is_symlink():
            return dict(base, estado="omitido", motivo="una carpeta del camino es un enlace")
    if viejo.is_symlink() or nuevo.exists() or nuevo.is_symlink():
        return dict(base, estado="omitido", motivo="ya no hay nada que mover (o el lugar nuevo está ocupado)")
    if not archivo_limpio(caja, RR.NOMBRE):
        return dict(base, estado="omitido", motivo=f"{RR.NOMBRE} tiene cambios sin guardar (puede estar editándolo otra sesión)")
    creado = False   # solo se borra el lugar nuevo si LO CREAMOS nosotros (otra sesión pudo ocuparlo justo ahora)
    try:
        original = viejo.read_bytes()
        nuevo.parent.mkdir(parents=True, exist_ok=True)
        with open(nuevo, "xb") as f:
            creado = True
            f.write(original)
        copia_ok = nuevo.read_bytes() == original and viejo.read_bytes() == original   # idéntico, y nadie lo tocó mientras tanto
    except OSError as e:
        copia_ok = False
        motivo_io = f"no se pudo copiar ({type(e).__name__})"
    else:
        motivo_io = "la copia no quedó idéntica al original"

    if not copia_ok:
        if creado:
            _si_sigue_igual(nuevo, original, nuevo.unlink)
        return dict(base, estado="fallo", motivo=motivo_io + "; la raíz quedó como estaba")
    sha = _commit(caja, {RR.NOMBRE: None, RR.RELATIVA: original}, f"orden: mueve {RR.NOMBRE} a {RR.RELATIVA} (único lugar del traspaso)")
    if not sha:
        _si_sigue_igual(nuevo, original, nuevo.unlink)
        return dict(base, estado="fallo", motivo="no se pudo guardar el movimiento; la raíz quedó como estaba")
    _si_sigue_igual(viejo, original, viejo.unlink)   # si otra sesión lo cambió recién, queda en el disco con lo suyo
    return dict(base, estado="aplicado", commit=sha, antes=RR.NOMBRE, despues=RR.RELATIVA, deshacer=f"estructura.py deshacer {base['id']}")


def pregunta_de_la_persona(hs: list) -> str:
    """UNA pregunta de sí/no, en criollo: qué se encontró, qué se propone, por qué."""
    if not hs:
        return ""
    h = hs[0]
    mas = f" (y {len(hs) - 1} más parecidas; las veo después de esta)" if len(hs) > 1 else ""
    t = h["tipo"]
    if t == "caja_atrasada_sensible":
        prop = "traer los cambios de GitHub a esta carpeta"
        por = f"lo que llega incluye {h['archivo']}, que puede ejecutarse solo en tu compu; por eso no lo traigo sin tu sí"
    elif t == "archivo_sensible":
        prop, por = f"crear {h['archivo']} con los permisos mínimos", "toca lo que se ejecuta solo en tu compu, por eso no lo hago sin tu sí"
    elif t == "estructura_R1":
        prop, por = "crear su repositorio privado en GitHub y subir la carpeta", "sin esa copia, un error en la compu te hace perder el trabajo"
    elif t == "estructura_R6":
        prop, por = "sacar el archivo de GitHub sin borrarlo de tu compu y cambiar las claves que tenga", "no tiene que estar donde otros lo ven"
    else:
        prop, por = "planificar el cambio con vos antes de tocar nada", "mueve carpetas y no se arregla de un golpe"
    return (f"En «{h['nombre']}» encontré: {h['evidencia']}.\nPropongo: {prop}.\nPorque: {por}.{mas}\n"
            f"Mi recomendación: sí. ¿Lo hago? (sí / no)")


# ---------------------------------------------------------------- comandos
def comando_auto(raiz_arg=None, aplicar=False, silencioso=False) -> int:
    raiz = Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos"
    hs = todos(raiz)
    g1 = sorted((h for h in hs if h["grupo"] == 1), key=_primero_traer)
    g2 = [h for h in hs if h["grupo"] == 2]
    g3 = [h for h in hs if h["grupo"] == 3]
    aplicados = 0
    if aplicar:
        for h in g1:
            e = aplicar_uno(h)
            registrar(e)
            if e["estado"] == "aplicado":
                aplicados += 1
            if not silencioso:
                print(("✓ " if e["estado"] == "aplicado" else "• ") + f"{h['nombre']}: {h['evidencia']} → {e['estado']}"
                      + (f" ({e['motivo']})" if e.get("motivo") else ""))
    elif not silencioso:
        for h in g1:
            print(f"→ [grupo 1, se aplicaría solo] {h['nombre']}: {h['evidencia']}")
    if not silencioso:
        for h in g2:
            print(f"? [grupo 2, juicio] {h['id']} {h['nombre']}: {h['evidencia']}  → estructura.py aplicar {h['id']} --verificado-por <IA>")
        if g3:
            print("\n" + pregunta_de_la_persona(g3))
        print(f"Resumen: {len(g1)} seguro(s) · {len(g2)} de juicio · {len(g3)} para vos" + (f" · aplicados {aplicados}" if aplicar else ""))
    return 0


def comando_aplicar(id_: str, verificado_por: str, raiz_arg=None) -> int:
    raiz = Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos"
    if not verificador_valido(verificado_por):
        print(f"«--verificado-por {verificado_por}» no es una IA conocida. Usá una de: {', '.join(VERIFICADORES)} "
              "(ej. gemini, codex, claude-opus). No se aplicó nada.")
        return 1
    print("Nota: «--verificado-por» queda registrado como declaración de quien corre el comando; "
          "el programa no puede comprobar que otra IA lo haya visto.")
    for h in todos(raiz):
        if h["id"] == id_:
            e = aplicar_uno(h, verificado_por)
            registrar(e)
            print(f"{e['estado']}: {h['evidencia']}" + (f" ({e['motivo']})" if e.get("motivo") else ""))
            return 0 if e["estado"] == "aplicado" else 1
    print(f"No encuentro el hallazgo {id_} (puede que ya esté arreglado).")
    return 1


def _deshacer_commit(caja: Path, sha: str) -> str:
    """Devuelve lo que guardó ese arreglo a como estaba antes, con un commit nuevo. '' si salió, o por qué no.
    Lo que otra sesión tenga sin guardar o preparado para guardar en otros archivos no se toca."""
    pisa = pisaria(caja, sha, sha + "^")
    if pisa:
        return f"pisaría {pisa[0]}, que está en el disco y no en git"
    c0, rutas = git(caja, "diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", sha)
    rutas = [r for r in rutas.split("\0") if r]
    if c0 != 0 or not rutas:
        return "no encuentro ese arreglo en la historia"
    for r in rutas:
        if not archivo_limpio(caja, r):
            return f"{r} tiene cambios sin guardar"

    def blob(cuando, ruta):
        c, b = git(caja, "rev-parse", "-q", "--verify", f"{cuando}:{ruta}")
        return b if c == 0 and b else None
    if any(blob("HEAD", r) != blob(sha, r) for r in rutas):   # alguien siguió escribiendo encima: lo resuelve git o no se hace
        if git(caja, "revert", "--no-edit", sha, "--")[0] == 0:
            return ""
        git(caja, "revert", "--abort")   # nunca dejar el repositorio a mitad de un conflicto
        return "esos archivos cambiaron después del arreglo, o hay otro trabajo preparado para guardar"
    try:
        estaba = {r: (caja / r).read_bytes() if (caja / r).is_file() else None for r in rutas}
    except OSError as e:
        return f"no se pudo leer ({type(e).__name__})"
    antes = {r: blob(sha + "^", r) for r in rutas}
    if not _commit(caja, antes, f"orden: deshace {sha[:8]}"):
        return "no se pudo guardar el cambio (otra sesión puede estar guardando); probá de nuevo"
    for r in rutas:
        f = caja / r
        if estaba[r] is None:
            if not f.exists():
                git(caja, "checkout-index", "-q", "--", r)
        elif antes[r] is None:
            _si_sigue_igual(f, estaba[r], f.unlink)
        else:
            _si_sigue_igual(f, estaba[r], lambda: git(caja, "checkout-index", "-q", "-f", "--", r))
    return ""


def comando_deshacer(id_: str = None) -> int:
    reg = leer_registro()
    if not id_:
        ultimos = {e.get("id"): e for e in reg if e.get("estado") in ("aplicado", "deshecho")}
        hechos = [e for e in ultimos.values() if e["estado"] == "aplicado"][-20:]
        for e in reversed(hechos):
            print(f"{e['id']}  {e['fecha'][:10]}  {Path(e['caja']).name}: {e.get('evidencia', e['tipo'])}")
        print("Para deshacer uno: estructura.py deshacer <código>" if hechos else "No hay arreglos automáticos para deshacer.")
        return 0
    ultimo = next((e for e in reversed(reg) if e.get("id") == id_), None)
    if ultimo and ultimo.get("estado") == "deshecho":
        print("Ese arreglo ya se deshizo.")
        return 1
    for e in reversed(reg):
        if e.get("id") == id_ and e.get("estado") == "aplicado":
            caja = Path(e["caja"])
            if not _sha_valido(e.get("commit")):
                print("El registro de ese arreglo no tiene un commit válido: no se toca nada.")
                return 1
            ocupado = arbol_ocupado(caja)
            if ocupado:
                print(f"No se puede deshacer ahora: {ocupado}")
                return 1
            if e["tipo"] == "caja_atrasada":
                c0, cabeza = git(caja, "rev-parse", "HEAD")
                if cabeza != e.get("cabeza_nueva"):   # hubo commits propios después: no se retrocede a ciegas
                    print("No se deshace: la carpeta tiene commits posteriores al avance (se perderían). Hacelo a mano o pedime ayuda.")
                    return 1
                pisa = pisaria(caja, "HEAD", e["commit"])
                if pisa:
                    motivo = f"pisaría {pisa[0]}, que está en el disco y no en git"
                elif git(caja, "diff", "--cached", "--quiet")[0] != 0:   # retroceder desarma lo que otra sesión preparó
                    motivo = "hay trabajo preparado para guardar en esa carpeta"
                else:
                    motivo = "" if git(caja, "reset", "--keep", e["commit"], "--")[0] == 0 else "hay cambios sin guardar en archivos que cambiarían"
            else:
                motivo = _deshacer_commit(caja, e["commit"])
            if motivo:
                print(f"No se pudo deshacer (la carpeta quedó como estaba): {motivo}")
                return 1
            registrar(dict(id=id_, fecha=datetime.now().isoformat(timespec="seconds"), caja=e["caja"], tipo=e["tipo"], grupo=e["grupo"],
                           estado="deshecho"))
            print(f"Deshecho: {e['tipo']} en {caja.name}.")
            return 0
    print(f"No hay un arreglo aplicado con id {id_}.")
    return 1


def resumen_semanal(raiz_arg=None, hs=None) -> list:
    """3 líneas: «arreglé N cosas, nada pendiente»."""
    desde = (datetime.now() - timedelta(days=SEMANA)).isoformat(timespec="seconds")
    reg = [e for e in leer_registro() if e.get("fecha", "") >= desde]
    hechos = [e for e in reg if e.get("estado") == "aplicado"]
    deshechos = {e["id"] for e in reg if e.get("estado") == "deshecho"}
    hechos = [e for e in hechos if e["id"] not in deshechos]
    raiz = Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos"
    if hs is None:
        try:
            hs = todos(raiz)
        except Exception:
            hs = []
    quedan2 = sum(1 for h in hs if h["grupo"] == 2)
    quedan3 = [h for h in hs if h["grupo"] == 3]
    por_tipo = {}
    for e in hechos:
        por_tipo[e["tipo"]] = por_tipo.get(e["tipo"], 0) + 1
    l1 = f"Orden de carpetas: arreglé {len(hechos)} cosa(s) esta semana" + (
        " (" + ", ".join(f"{n} {t.replace('_', ' ')}" for t, n in por_tipo.items()) + ")" if hechos else "") + "."
    l2 = (f"Quedan {quedan2} de juicio que decido con evidencia y una segunda IA." if quedan2 else "Nada de juicio pendiente.")
    l3 = (f"Tenés {len(quedan3)} pregunta(s) de sí/no (te las hago de a una)." if quedan3 else "Nada pendiente para vos.")
    return [l1, l2, l3]


def comando_resumen(raiz_arg=None) -> int:
    for l in resumen_semanal(raiz_arg):
        print(l)
    return 0


def comando_config(encender: bool, apagar: bool) -> int:
    if encender == apagar:
        on, motivo = estado_encendido()
        print("Aplicación automática: " + ("ENCENDIDA" if on else "APAGADA") + f" ({motivo}). Usá --encender o --apagar.")
        return 0
    archivo_config().parent.mkdir(parents=True, exist_ok=True)
    try:
        cfg = json.loads(archivo_config().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg["aplicar"] = bool(encender)
    archivo_config().write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("Aplicación automática " + ("ENCENDIDA (por vos)" if encender else "APAGADA (por vos)") + ". Todo al día ✓")
    return 0


def semanal(raiz: Path, solo=None) -> list:
    """Lo que corre la primera vez de cada semana, al abrir sesión. Nunca rompe el arranque. Devuelve las carpetas que quedaron a
    medio hacer (sin revisar, o con un arreglo que no se llegó a empezar)."""
    faltan = []
    try:
        if not aplicar_encendido() and not leer_registro():
            return []   # apagado y sin historia: no recorre las carpetas en el arranque
        t0 = time.monotonic()
        hs = todos(raiz, tope_segundos=TOPE_REVISAR, solo=solo, faltan=faltan)
        sin_ver, aplicados = len(faltan), 0
        if aplicar_encendido():
            for h in sorted((x for x in hs if x["grupo"] == 1), key=_primero_traer):   # nunca el grupo 2: su verificación es una declaración
                if time.monotonic() - t0 >= TOPE_TOTAL:
                    faltan.append(h["caja"])   # no se empieza un arreglo pasado el tope; queda para la próxima
                    continue
                e = aplicar_uno(h)
                registrar(e)
                aplicados += e["estado"] == "aplicado"
        decidir = [h for h in hs if h["grupo"] != 1]
        lineas = resumen_semanal(str(raiz), decidir)
        if sin_ver or solo or len(decidir) > MAX_DECIDIR:   # mucho de golpe, o a medias: una sola línea y dónde verlo
            lineas = [lineas[0] + (" Hay cosas para decidir, sin apuro: se ven con `estructura.py auto`." if decidir else "")
                      + (f" Me faltó mirar {sin_ver} carpeta(s): sigo al abrir la próxima sesión." if sin_ver else "")]
            if solo and not aplicados and not sin_ver:
                lineas = []   # segunda parte sin novedades: ya se dijo
        if aplicados:
            lineas[0] += " Para verlas o deshacerlas: `estructura.py deshacer`."
        for l in lineas:
            print(l)
    except Exception:
        pass
    return sorted(set(faltan))


OTRA_LO_ESTA_HACIENDO = 300   # segundos: una traba más vieja que esto es de una corrida que se cortó


def comando_semanal(raiz_arg=None) -> int:
    """El hook de apertura del bucle de orden. Va aparte del aviso de estructura: si la app corta un hook por tiempo descarta lo
    que dijo, y juntos el más largo se llevaba al otro. Marca de la semana: «hecho», o las carpetas que faltan (sigue la próxima
    sesión). La traba deja correr a una sola sesión: la app puede abrir varias juntas."""
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    estado = Path(base) if base else Path.home() / ".claude" / "metodo-estado"
    iso = datetime.now().isocalendar()
    marca, traba = estado / f"orden-{iso[0]}-W{iso[1]:02d}.txt", estado / "orden-corriendo.txt"

    def pendientes():
        return marca.read_text(encoding="utf-8").splitlines() if marca.is_file() else []
    try:
        if pendientes() == ["hecho"]:
            return 0
        estado.mkdir(parents=True, exist_ok=True)
        try:
            open(traba, "x").close()
        except FileExistsError:
            if abs(time.time() - traba.stat().st_mtime) < OTRA_LO_ESTA_HACIENDO:
                return 0
            os.utime(traba)
        antes = pendientes()   # de nuevo, ya con la traba: otra sesión pudo terminar recién
    except (OSError, ValueError):
        return 0   # sin poder marcar correría en cada apertura
    try:
        if antes != ["hecho"]:
            faltan = semanal(Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos", antes)
            # si no avanzó nada (una carpeta que no entra en el tope), no insiste en cada apertura: vuelve la otra semana
            marca.write_text("\n".join(faltan) if faltan and faltan != antes else "hecho", encoding="utf-8")
            for vieja in estado.glob("orden-????-W??.txt"):
                if vieja != marca:
                    vieja.unlink()
    except OSError:
        pass
    finally:
        try:
            traba.unlink()
        except OSError:
            pass
    return 0
