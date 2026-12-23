#!/usr/bin/env python3
"""estructura_orden — el bucle de orden que se arregla solo (C140). Lo usa estructura.py (subcomandos auto, aplicar, deshacer, resumen, orden-config).

Disparador: automático — hook de apertura propio (`estructura.py orden-semanal`, hooks.json), la primera vez de cada semana: el hook
muestra el informe que haya y lanza la pasada en un proceso aparte (la app corta los hooks a los 15 s y un arreglo no se corta a la mitad);
a mano: estructura.py auto | aplicar | deshacer | resumen | orden-config.

Tres grupos (decisión del dueño, 2026-10-16):
  1. SEGURO Y REVERSIBLE: se aplica solo (encendido por defecto; se apaga con `orden-config --apagar`).
     Un commit por arreglo, prueba que lo verifica, registro y comando de deshacer. Nunca hace push.
       · ruta movida: el CLAUDE.md cita una ruta que git muestra renombrada → se reescribe con la ruta nueva
       · documentos vivos que faltan (esqueleto de docs/PRD.md, decisiones.md, planes/)
       · caja atrasada respecto de GitHub que solo necesita avanzar (fast-forward, árbol limpio)
       · REANUDAR.md en la raíz (lugar viejo) → se mueve a .claude/prompts/REANUDAR.md: copia, comprobación byte a byte y un
         solo commit; si algo falla, no se toca. Es la única escritura bajo `.claude/` del bucle (texto inerte, ruta fija en reanudar_ruta.py)
  2. DE JUICIO: lo decide Claude con evidencia del disco y la verifica una segunda IA; se aplica con
     `estructura.py aplicar <id> --verificado-por <IA>` (IA de una lista cerrada; es una declaración, no un control).
       · ruta citada que no existe, sin renombrado en git, pero hay UN solo archivo con ese nombre en la caja
  3. DE LA PERSONA: nunca se aplica solo; llega como UNA pregunta de sí/no (qué se encontró, qué se propone, por qué).
       · cualquier cosa sensible (hooks, settings, .mcp.json, .github/, lo que corre solo), borrar o mover carpetas,
         caja sin repositorio, claves versionadas, decisiones de negocio
Nunca borra ni mueve nada. Solo escribe el CLAUDE.md y .md de docs/ (lista de permitidos), nunca ejecuta hooks de git, y guarda
únicamente lo suyo aunque otra sesión esté trabajando en la misma carpeta (guardado_exacto.py).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta
from pathlib import Path

for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import estructura as E
import guardado_exacto as G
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
TOPE_REVISAR = 600   # segundos que la pasada mira carpetas; corre aparte, así que no demora a nadie. Lo que no entre lo dice el informe
SEMANA = 7
MAX_DECIDIR = 3      # más que esto, el resumen sale en una línea


class TiempoAgotado(Exception):
    """Se terminó el tiempo de la pasada: lo que falta queda para la próxima."""


# ---------------------------------------------------------------- estado y config
def dir_config() -> Path:
    c = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(c) if c else Path.home() / ".claude"


def dir_estado() -> Path:
    """Siempre el mismo lugar. `CLAUDE_PLUGIN_DATA` no sirve: en un hook es la carpeta de este plugin y en la terminal de Claude la de
    otro, así que «deshacer» no encontraba lo que había hecho el hook."""
    return dir_config() / "metodo-estado" / "orden"


def _registros() -> list:
    """El registro, y los que dejaron versiones viejas en la carpeta de datos del plugin."""
    viejos = sorted((dir_config() / "plugins" / "data").glob("metodo*/orden/registro.jsonl"))
    return [*viejos, dir_estado() / "registro.jsonl"]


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
    """En el orden en que se escribió, no por la hora: el reloj puede retroceder (un viaje) y lo deshecho parecería anterior."""
    def leer(f):
        out = []
        try:
            lineas = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            return out
        for l in lineas:
            try:
                e = json.loads(l)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("id"):
                out.append(e)
        return out
    *viejos, actual = _registros()
    return sorted((e for f in viejos for e in leer(f)), key=lambda e: str(e.get("fecha", ""))) + leer(actual)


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


def git(caja, *args, entorno=None, timeout=10):
    """Toda llamada a git del bucle: sin hooks y dentro del tope total de la pasada (E.LIMITE_GIT recorta el tiempo)."""
    _queda_tiempo()
    return E.ejecutar_git(*args, cwd=caja, config=("core.hooksPath=" + _sin_hooks(),), entorno=entorno, timeout=timeout)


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
    propio = E.programas_propios(caja)
    if propio:
        return f"su configuración de git hace algo propio ({E.nombre_seguro(propio)})"
    code, rama = git(caja, "branch", "--show-current")
    if code != 0 or not rama:
        return "la carpeta está en un estado suelto (sin rama)"
    if rama != rama_principal(caja):
        return f"está trabajando en la rama {E.nombre_seguro(rama)} (los arreglos automáticos van solo en la rama principal)"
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
    propio = E.programas_propios(caja)
    if propio:   # ni mirarla: `git status` ya lo haría correr
        return [dict(id=_id(str(caja), "programa", propio), grupo=3, tipo="corre_programas", caja=str(caja), nombre=nombre,
                     evidencia=f"su configuración de git hace algo propio ({E.nombre_seguro(propio)}) y por eso no la miro sola")]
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


def _trae_sensibles(caja: Path, hasta: str) -> list:
    """Lo que el avance traería y puede correr solo: por ruta (es_sensible) o por modo (ejecutable, enlace, submódulo)."""
    code, out = git(caja, "diff", "--raw", "--no-renames", "-z", "HEAD", hasta, "--")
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


def _trajo_y_se_deshizo(caja: Path) -> bool:
    """¿La persona deshizo un «traer lo de GitHub» y eso todavía no volvió a entrar? Entonces no se trae solo, aunque llegue más."""
    ultimos = {e["id"]: e for e in leer_registro() if e.get("tipo") == "caja_atrasada" and e.get("caja") == str(caja)
               and e.get("estado") in ("aplicado", "deshecho")}
    trajo = {e["id"]: e.get("cabeza_nueva") for e in leer_registro() if e.get("estado") == "aplicado"}
    return any(_sha_valido(trajo.get(i)) and git(caja, "merge-base", "--is-ancestor", trajo[i], "HEAD")[0] != 0
               for i, e in ultimos.items() if e["estado"] == "deshecho")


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
    sens = _trae_sensibles(caja, f"origin/{ppal}")
    if sens:
        return dict(id=_id(str(caja), "aldia-sens", atras), grupo=3, tipo="caja_atrasada_sensible", caja=str(caja), nombre=caja.name, archivo=sens[0],
                    evidencia=f"la copia está {atras} cambio(s) atrás de GitHub y lo que falta traer incluye {sens[0]}, que es de los que corren solo en tu compu")
    c6, llega = git(caja, "rev-parse", f"origin/{ppal}")
    if c6 != 0:
        return None
    if _trajo_y_se_deshizo(caja):
        return dict(id=_id(str(caja), "aldia-deshecho", llega), grupo=3, tipo="caja_atrasada_deshecha", caja=str(caja), nombre=caja.name,
                    evidencia=f"la copia está {atras} cambio(s) atrás de GitHub, y la última vez que se trajeron lo deshiciste")
    return dict(id=_id(str(caja), "aldia", llega), grupo=1, tipo="caja_atrasada", caja=str(caja), nombre=caja.name,
                rama=ppal, atras=int(atras), evidencia=f"la copia está {atras} cambio(s) atrás de GitHub y no tiene nada propio sin subir")


def todos(raiz: Path, tope_segundos: float = 0, faltan=None) -> list:
    """Todos los hallazgos. Con tope_segundos corta la pasada ENTERA, también dentro de una caja (ninguna llamada a git
    pasa del tope): la pasada no se puede colgar. A `faltan` se agregan las que no se llegaron a revisar."""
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
            cajas = [c for c in E.descubrir_cajas(raiz) if not c[0].name.startswith(".")
                     and not set(c[0].relative_to(raiz).parts) & CARPETAS_AJENAS]   # copias de terceros: no se les hace ningún commit
            return [h for hs in hilos.map(una, cajas) for h in hs]
    finally:
        E.LIMITE_GIT = previo


# ---------------------------------------------------------------- aplicar
def lo_escribe_el_orden(rel: str) -> bool:
    return puede_escribir(rel) or rel in (RR.NOMBRE, RR.RELATIVA)


def _guardar(caja: Path, cabeza: str, cambios: dict, mensaje: str, entrada: dict) -> dict:
    """Guarda `cambios` y anota `entrada` en el registro, como una sola cosa (guardado_exacto.py). `cabeza`: el commit que había
    ANTES de leer los archivos; si otra sesión guardó después, no se hace nada. Levanta G.NoSePudo si no salió."""
    if not all(lo_escribe_el_orden(r) for r in cambios):   # también al deshacer: el registro es un archivo que alguien pudo tocar
        raise G.NoSePudo("ese arreglo toca algo que el orden automático no escribe")
    diario = dir_estado() / f"en-curso-{os.getpid()}.json"
    entrada = dict(entrada, commit=G.guardar(
        git, caja, "refs/heads/" + rama_principal(caja), cabeza, cambios,
        mensaje + "\n\nAutomático (metodo, orden de carpetas). Deshacer: estructura.py deshacer", diario, entrada))
    registrar(entrada)
    diario.unlink()
    return entrada


def recuperar() -> list:
    """Lo que un corte (se apagó la compu, se cerró todo) dejó a medias: se termina o se vuelve atrás. Solo con la traba tomada.
    Devuelve lo que no se pudo acomodar, para decirlo."""
    avisos = []
    for diario in dir_estado().glob("en-curso-*.json"):
        try:
            anotado = G.leer_diario(diario, lo_escribe_el_orden)
            if anotado is None:
                diario.unlink()
                continue
            propio = E.programas_propios(Path(anotado["caja"]))
            if propio:
                raise G.NoSePudo(f"su configuración de git hace algo propio: {E.nombre_seguro(propio)}")
            entrada = G.recuperar(git, diario, anotado)
        except (G.NoSePudo, OSError, ValueError) as e:
            try:
                caja = Path(json.loads(diario.read_text(encoding="utf-8"))["caja"])
            except (OSError, ValueError, KeyError, TypeError):
                caja = Path("?")
            m = re.search(r"-r(\d+)\.json$", diario.name)
            vez = int(m.group(1)) + 1 if m else 1
            seguir = vez < MAX_INTENTOS   # puede ser de un momento (otro programa con el archivo abierto)
            base = re.sub(r"(-r\d+)?\.json$", "", diario.name)
            os.replace(diario, diario.with_name(f"{base}-r{vez}.json" if seguir else base.replace("en-curso", "trabado") + ".json"))
            avisos.append(f"Un arreglo automático quedó a medias en {E.nombre_seguro(caja.name)} y no lo pude acomodar ({e}). "
                          + ("Pruebo de nuevo al abrir otra sesión." if seguir else f"No insisto más: los datos están en {dir_estado()}, archivo «trabado».")
                          + (" Si git dice que esa carpeta está trabada, es por el archivo .git/index.lock que quedó adentro." if (caja / ".git" / "index.lock").exists() else ""))
            continue
        if entrada and not any(e.get("commit") == entrada["commit"] and e["id"] == entrada["id"] for e in leer_registro()):
            registrar(entrada)
    return avisos


def deshecho(id_: str) -> bool:
    return _ultimo(id_).get("estado") == "deshecho"


def _ultimo(id_: str) -> dict:
    """Lo último que se HIZO con ese arreglo. Las veces que se dejó para después también se anotan y no cuentan."""
    return next((e for e in reversed(leer_registro()) if e.get("id") == id_ and e.get("estado") in ("aplicado", "deshecho")), {})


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
    """Aplica UN hallazgo y lo anota en el registro. Devuelve la entrada (estado aplicado / omitido / fallo)."""
    e = _aplicar(h, verificado_por)
    if e["estado"] != "aplicado" or h["tipo"] == "caja_atrasada":   # lo que lleva un commit ya quedó anotado con él
        registrar(e)
    return e


def _aplicar(h: dict, verificado_por: str) -> dict:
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
    c0, cabeza = git(caja, "rev-parse", "HEAD")   # antes de leer nada: si otra sesión guarda después, no se le pisa
    if c0 != 0:
        return dict(base, estado="omitido", motivo="la carpeta todavía no tiene ningún guardado")
    hecho = dict(base, estado="aplicado", deshacer=f"estructura.py deshacer {h['id']}")
    if t != "caja_atrasada":
        c_a, atras = git(caja, "rev-list", "--count", f"HEAD..origin/{rama_principal(caja)}")
        if c_a == 0 and atras != "0":   # un commit acá dejaría la copia y GitHub cada uno por su lado
            return dict(base, estado="omitido", motivo="primero hay que traer lo que está en GitHub")
    if t in ("ruta_movida", "ruta_candidata"):
        rel = h["archivo"]
        if not puede_escribir(rel):
            return dict(base, estado="omitido", motivo="el bucle solo escribe el CLAUDE.md y documentos de docs/")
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
            return _guardar(caja, cabeza, {rel: (antes_b, nuevo_b)}, f"orden: {rel} cita {h['despues']} en vez de {h['antes']}",
                            dict(hecho, antes=h["antes"], despues=h["despues"]))
        except G.NoSePudo as e:
            return dict(base, estado="omitido", motivo=str(e))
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
            return _guardar(caja, cabeza, {rel: (None, h["contenido"].encode("utf-8"))}, f"orden: agrega {rel} (documento vivo del molde)",
                            dict(hecho, despues=rel))
        except G.NoSePudo as e:
            return dict(base, estado="omitido", motivo=str(e))
    if t == "reanudar_en_raiz":
        return _mover_reanudar(caja, cabeza, base, hecho)
    if t == "caja_atrasada":
        c5, sucio = git(caja, "status", "--porcelain", "--untracked-files=no")
        if c5 != 0 or sucio.strip():
            return dict(base, estado="omitido", motivo="tiene cambios sin guardar")
        c1, llega = git(caja, "rev-parse", f"origin/{h['rama']}")   # una sola vez: se une lo mismo que se revisó, aunque llegue más
        if c1 != 0 or _trae_sensibles(caja, llega):
            return dict(base, estado="omitido", motivo="lo que trae GitHub incluye archivos sensibles (hooks, permisos, lo que corre solo): lo decide la persona")
        pisa = pisaria(caja, "HEAD", llega)
        if pisa:
            return dict(base, estado="omitido", motivo=f"traer lo de GitHub pisaría {E.nombre_seguro(pisa[0])}, que está en el disco y no en git (R8)")
        # --no-overwrite-ignore: si lo que llega pisaría algo ignorado (una carpeta con su propio repositorio), no avanza.
        # Sin tope corto: cortar a git mientras escribe deja la carpeta trabada
        git(caja, "merge", "-q", "--ff-only", "--no-overwrite-ignore", llega, timeout=3600)
        if git(caja, "rev-parse", "HEAD") != (0, llega):
            return dict(base, estado="fallo", motivo="no pudo avanzar")
        return dict(hecho, commit=cabeza, antes=cabeza[:8], despues="origin/" + h["rama"], cabeza_nueva=llega)
    return dict(base, estado="omitido", motivo="tipo sin arreglo automático")


def _mover_reanudar(caja: Path, cabeza: str, base: dict, hecho: dict) -> dict:
    """Pasa el REANUDAR.md de la raíz a su lugar único, en UN commit. Si algo falla, la raíz queda como estaba."""
    viejo, nuevo = Path(RR.ruta_vieja(caja)), Path(RR.ruta(caja))
    if nuevo.exists() or nuevo.is_symlink():
        return dict(base, estado="omitido", motivo="el lugar nuevo está ocupado")
    try:
        for r in (RR.NOMBRE, RR.RELATIVA):
            G.sin_enlaces(caja, r)
        original = viejo.read_bytes()
        return _guardar(caja, cabeza, {RR.RELATIVA: (None, original), RR.NOMBRE: (original, None)},
                        f"orden: mueve {RR.NOMBRE} a {RR.RELATIVA} (único lugar del traspaso)", dict(hecho, antes=RR.NOMBRE, despues=RR.RELATIVA))
    except (G.NoSePudo, OSError) as e:
        return dict(base, estado="omitido", motivo=str(e) if isinstance(e, G.NoSePudo) else "ya no hay nada que mover")


def _linea(h: dict) -> str:
    return f"{E.nombre_seguro(h['nombre'])}: {E.texto_seguro(h['evidencia'])}"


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
    elif t == "corre_programas":
        prop, por = "mirar juntos qué es y si lo pusiste vos", "llega con carpetas compartidas o archivos ZIP, y puede correr un programa solo en tu compu"
    elif t == "caja_atrasada_deshecha":
        prop, por = "volver a traer los cambios de GitHub", "la última vez lo deshiciste, así que no los traigo solo"
    elif t == "archivo_sensible":
        prop, por = f"crear {h['archivo']} con los permisos mínimos", "toca lo que se ejecuta solo en tu compu, por eso no lo hago sin tu sí"
    elif t == "estructura_R1":
        prop, por = "crear su repositorio privado en GitHub y subir la carpeta", "sin esa copia, un error en la compu te hace perder el trabajo"
    elif t == "estructura_R6":
        prop, por = "sacar el archivo de GitHub sin borrarlo de tu compu y cambiar las claves que tenga", "no tiene que estar donde otros lo ven"
    else:
        prop, por = "planificar el cambio con vos antes de tocar nada", "mueve carpetas y no se arregla de un golpe"
    return (f"En {E.nombre_seguro(h['nombre'])} encontré: {E.texto_seguro(h['evidencia'])}.\nPropongo: {prop}.\nPorque: {por}.{mas}\n"
            f"Mi recomendación: sí. ¿Lo hago? (sí / no)")


# ---------------------------------------------------------------- comandos
OCUPADO = "El orden automático está trabajando ahora: probá de nuevo en un minuto."


def _recuperar_y_decir():
    for aviso in recuperar():
        print(aviso)


def comando_auto(raiz_arg=None, aplicar=False, silencioso=False) -> int:
    with traba() if aplicar else nullcontext(True) as mia:
        if not mia:
            print(OCUPADO)
            return 1
        if aplicar:
            _recuperar_y_decir()
        return _auto(raiz_arg, aplicar, silencioso)


def _auto(raiz_arg, aplicar, silencioso) -> int:
    raiz = Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos"
    hs = todos(raiz)
    g1 = sorted((h for h in hs if h["grupo"] == 1), key=_primero_traer)
    g2 = [h for h in hs if h["grupo"] == 2]
    g3 = [h for h in hs if h["grupo"] == 3]
    aplicados = 0
    if aplicar:
        for h in g1:
            e = aplicar_uno(h)
            if e["estado"] == "aplicado":
                aplicados += 1
            if not silencioso:
                print(("✓ " if e["estado"] == "aplicado" else "• ") + _linea(h) + f" → {e['estado']}"
                      + (f" ({E.texto_seguro(e['motivo'])})" if e.get("motivo") else ""))
    elif not silencioso:
        for h in g1:
            print(f"→ [grupo 1, se aplicaría solo] {_linea(h)}")
    if not silencioso:
        for h in g2:
            print(f"? [grupo 2, juicio] {h['id']} {_linea(h)}  → estructura.py aplicar {h['id']} --verificado-por <IA>")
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
            with traba() as mia:
                if not mia:
                    print(OCUPADO)
                    return 1
                _recuperar_y_decir()
                e = aplicar_uno(h, verificado_por)
            print(f"{e['estado']}: {_linea(h)}" + (f" ({E.texto_seguro(e['motivo'])})" if e.get("motivo") else ""))
            return 0 if e["estado"] == "aplicado" else 1
    print(f"No encuentro el hallazgo {id_} (puede que ya esté arreglado).")
    return 1


def _deshacer_commit(caja: Path, cabeza: str, sha: str, entrada: dict) -> str:
    """Devuelve lo que guardó ese arreglo a como estaba antes, con un commit nuevo. '' si salió, o por qué no.
    Si después alguien siguió escribiendo en el mismo archivo, se saca solo el arreglo y lo demás queda."""
    c1, rutas = git(caja, "diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", sha)
    rutas = [r for r in rutas.split("\0") if r]
    if c1 != 0 or not rutas:
        return "no encuentro ese arreglo en la historia"
    cambios = {}
    try:
        for r in rutas:
            if not lo_escribe_el_orden(r):
                return "ese arreglo toca algo que el orden automático no escribe"
            f = G.sin_enlaces(caja, r)
            hay = f.read_bytes() if f.is_file() else None
            antes, arreglo = G.blob_en(git, caja, sha + "^", r), G.blob_en(git, caja, sha, r)
            # se compara como lo guarda git: en Windows el mismo texto puede tener otro fin de línea en el disco
            actual = None if hay is None else G.hacer_blob(git, caja, r, hay, "-w")
            vuelve = antes and antes[1]
            if actual != (arreglo and arreglo[1]):
                if not (actual and arreglo and antes):
                    return f"{r} cambió después del arreglo"
                unido = G.unir_textos(*(G.crudo(caja, b) for b in (actual, arreglo[1], antes[1])))
                if unido is None:
                    return f"{r} cambió después, justo en esa parte"
                vuelve = G.hacer_blob(git, caja, r, unido, "-w", "--no-filters")
            cambios[r] = (hay, G.contenido(caja, vuelve, r) if vuelve else None)
    except (G.NoSePudo, OSError) as e:
        return str(e) if isinstance(e, G.NoSePudo) else f"no se pudo leer ({type(e).__name__})"
    try:   # primero lo que vuelve a aparecer, después lo que se saca
        _guardar(caja, cabeza, dict(sorted(cambios.items(), key=lambda x: x[1][1] is None)), f"orden: deshace {sha[:8]}", entrada)
    except G.NoSePudo as e:
        return str(e)
    return ""


def comando_deshacer(id_: str = None) -> int:
    if not id_:
        return _deshacer(id_)
    with traba() as mia:
        if not mia:
            print(OCUPADO)
            return 1
        _recuperar_y_decir()
        return _deshacer(id_)


def _deshacer(id_) -> int:
    reg = leer_registro()
    if not id_:
        ultimos = {e.get("id"): e for e in reg if e.get("estado") in ("aplicado", "deshecho")}
        hechos = [e for e in ultimos.values() if e["estado"] == "aplicado"][-20:]
        for e in reversed(hechos):
            print(f"{e['id']}  {e['fecha'][:10]}  {_linea(dict(nombre=Path(e['caja']).name, evidencia=e.get('evidencia', e['tipo'])))}")
        print("Para deshacer uno: estructura.py deshacer <código>" if hechos else "No hay arreglos automáticos para deshacer.")
        return 0
    if deshecho(id_):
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
            c0, cabeza = git(caja, "rev-parse", "HEAD")
            nota = dict(id=id_, fecha=datetime.now().isoformat(timespec="seconds"), caja=e["caja"], tipo=e["tipo"], grupo=e["grupo"],
                        estado="deshecho")
            if e["tipo"] == "caja_atrasada":
                if cabeza != e.get("cabeza_nueva"):   # hubo commits propios después: no se retrocede a ciegas
                    print("No se deshace: la carpeta tiene commits posteriores al avance (se perderían). Hacelo a mano o pedime ayuda.")
                    return 1
                pisa = pisaria(caja, "HEAD", e["commit"])
                if pisa:
                    motivo = f"pisaría {E.nombre_seguro(pisa[0])}, que está en el disco y no en git"
                elif git(caja, "rev-parse", "HEAD") != (0, cabeza):
                    motivo = "otra sesión guardó justo ahora"
                elif git(caja, "merge-base", "--is-ancestor", e["commit"], "HEAD")[0] != 0:
                    motivo = "lo que había antes no está en la historia de esta carpeta"
                elif git(caja, "diff", "--cached", "--quiet")[0] != 0:   # retroceder desarma lo que otra sesión preparó
                    motivo = "hay trabajo preparado para guardar en esa carpeta"
                else:
                    motivo = "" if git(caja, "reset", "--keep", e["commit"], "--", timeout=3600)[0] == 0 else "hay cambios sin guardar en archivos que cambiarían"
            else:
                motivo = _deshacer_commit(caja, cabeza, e["commit"], nota)
            if motivo:
                print(f"No se pudo deshacer (la carpeta quedó como estaba): {motivo}")
                return 1
            if e["tipo"] == "caja_atrasada":
                registrar(nota)
            print(f"Deshecho: {e['tipo']} en {caja.name}.")
            return 0
    print(f"No hay un arreglo aplicado con id {id_}.")
    return 1


def hechos_de_la_semana() -> list:
    desde = (datetime.now() - timedelta(days=SEMANA)).isoformat(timespec="seconds")
    reg = [e for e in leer_registro() if e.get("fecha", "") >= desde]
    deshechos = {e["id"] for e in reg if e.get("estado") == "deshecho"}
    return [e for e in reg if e.get("estado") == "aplicado" and e["id"] not in deshechos]


def resumen_semanal(raiz_arg=None, hs=None) -> list:
    """3 líneas: «arreglé N cosas, nada pendiente»."""
    hechos = hechos_de_la_semana()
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


MAX_INTENTOS = 3


@contextmanager
def traba():
    """Una sola corrida escribe a la vez (la app puede abrir varias sesiones juntas). Da False si ya hay otra.
    Es un bloqueo del sistema operativo: si la corrida se corta, se libera solo."""
    f = dir_estado() / "corriendo.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(f.parent, 0o700)   # el registro y lo anotado tienen rutas y textos de la persona: solo los lee ella
    with open(f, "a+b") as fh:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            if os.name == "nt":
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


def _semana() -> str:
    iso = datetime.now().isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _marca() -> list:
    """[semana, «hecho» o número de intentos]"""
    try:
        m = (dir_estado() / "semana.txt").read_text(encoding="utf-8").split()
        return m if len(m) == 2 and m[0] == _semana() else [_semana(), "0"]
    except (OSError, ValueError):
        return [_semana(), "0"]


def _toca() -> bool:
    estado = _marca()[1]
    return estado != "hecho" and (not estado.isdigit() or int(estado) < MAX_INTENTOS)


def _escribir(f: Path, texto: str):
    f.parent.mkdir(parents=True, exist_ok=True)
    aparte = f.with_name(f"{f.name}.{os.getpid()}")
    aparte.write_text(texto, encoding="utf-8")
    os.replace(aparte, f)


def ordenar(raiz: Path) -> list:
    """Mira las carpetas, aplica lo seguro si está encendido y devuelve el informe (0 a 3 líneas)."""
    if not aplicar_encendido() and not leer_registro():
        return []   # apagado y sin historia
    faltan, fallos, despues = [], [], []
    hs = todos(raiz, tope_segundos=TOPE_REVISAR, faltan=faltan)
    if aplicar_encendido():
        for h in sorted((x for x in hs if x["grupo"] == 1), key=_primero_traer):   # nunca el grupo 2: su verificación es una declaración
            if not aplicar_encendido():
                break   # la persona lo pausó mientras corría
            try:
                e = aplicar_uno(h)
            except Exception as err:   # uno que falla no deja a los demás sin arreglar, y se dice
                e = dict(estado="fallo", motivo=type(err).__name__)
            if e["estado"] == "fallo":
                fallos.append(f"{E.nombre_seguro(h['nombre'])} ({e['motivo']})")
            elif e["estado"] == "omitido" and not deshecho(h["id"]):
                despues.append(f"{E.nombre_seguro(h['nombre'])} ({e['motivo']})")
    decidir = [h for h in hs if h["grupo"] != 1]
    lineas = resumen_semanal(str(raiz), decidir)
    aplicados = hechos_de_la_semana()   # del registro: incluye lo que guardó una pasada que se cortó antes de contarlo
    if len(decidir) > MAX_DECIDIR:   # mucho de golpe: una sola línea y dónde verlo
        lineas = [lineas[0] + " Hay cosas para decidir, sin apuro: se ven con `estructura.py auto`."]
    if aplicados:
        lineas[0] += " Para verlas o deshacerlas: `estructura.py deshacer`."
    if despues:
        lineas[0] += f" Dejé {len(despues)} para después: {', '.join(list(dict.fromkeys(despues))[:3])}."
    if fallos:
        lineas[0] += f" No salieron {len(fallos)}: {', '.join(fallos[:3])}."
    if faltan:
        lineas[0] += f" No llegué a mirar {len(faltan)} carpeta(s): {', '.join(E.nombre_seguro(Path(c).name) for c in faltan[:3])}."
    return lineas if aplicados or decidir or despues or fallos or faltan else []   # sin novedades, no dice nada


def pasada(raiz: Path) -> int:
    """La pasada de la semana, en su propio proceso: ordena, revisa todas las carpetas y deja el informe para la próxima sesión."""
    with traba() as mia:
        if not mia:
            return 0
        informe, mal = recuperar(), []
        if not _toca():
            if informe:
                _escribir(dir_estado() / "informe.txt", "\n".join(informe + [E.SON_DATOS]))
            return 0
        intento = int(_marca()[1]) + 1 if _marca()[1].isdigit() else 1
        _escribir(dir_estado() / "semana.txt", f"{_semana()} {intento}")   # antes de empezar: si algo la corta siempre, no se repite sin fin
        for que, parte in (("el orden de carpetas", ordenar), ("la revisión de carpetas", E.revision_de_la_semana)):
            try:
                informe += parte(raiz)
            except Exception as e:
                mal.append(f"No pude terminar {que} ({type(e).__name__})" + (": pruebo de nuevo al abrir otra sesión." if intento < MAX_INTENTOS
                                                                          else ". Probé tres veces: sigo la semana que viene."))
        _escribir(dir_estado() / "informe.txt", "\n".join(informe + mal + ([E.SON_DATOS] if any("«" in l for l in informe) else [])))
        if not mal or intento >= MAX_INTENTOS:
            _escribir(dir_estado() / "semana.txt", f"{_semana()} hecho")
    return 0


def comando_semanal(raiz_arg=None, ahora=False) -> int:
    """El hook de apertura: muestra el informe que dejó la última pasada y, si esta semana falta, la lanza en un proceso aparte.
    Aparte porque la app corta los hooks a los 15 s: la pasada no entra con muchas carpetas y un arreglo no se corta a la mitad."""
    raiz = Path(raiz_arg).resolve() if raiz_arg else Path.home() / "Proyectos"
    if ahora:
        return pasada(raiz)
    d = dir_estado()
    try:
        mio = d / f"informe-{os.getpid()}.txt"
        os.replace(d / "informe.txt", mio)   # lo muestra una sola sesión
        texto = mio.read_text(encoding="utf-8").strip()
        mio.unlink()
        if texto:
            print(texto)
    except OSError:
        pass
    if not raiz.is_dir():
        return 0
    if _marca()[1] == str(MAX_INTENTOS):   # el tercer intento no llegó a dejar informe: o está corriendo, o algo lo corta siempre
        with traba() as mia:
            if mia:
                print("El repaso semanal de carpetas se cortó tres veces sin terminar. Sigo la semana que viene.")
                _escribir(d / "semana.txt", f"{_semana()} hecho")
    if _toca() or any(d.glob("en-curso-*.json")):
        aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}   # NO_WINDOW | NEW_GROUP
        try:
            subprocess.Popen([sys.executable, str(Path(E.__file__).resolve()), "orden-semanal", "--ahora", "--raiz", str(raiz)], cwd=str(Path.home()),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **aparte)
        except OSError:
            pass
    return 0
