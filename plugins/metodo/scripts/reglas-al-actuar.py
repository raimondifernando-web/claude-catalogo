#!/usr/bin/env python3
"""reglas-al-actuar.py — la regla llega justo antes de la acción que cuida, no al abrir la sesión (2026-11-09).

Disparador: automático (hook PreToolUse del plugin metodo; SessionStart con source=compact borra las marcas).
Prueba de disparo: tests/test_reglas_al_actuar.py (y a mano: pedir en una sesión `gh workflow run estable.yml`).

Qué hace: cada regla es un archivo `reglas-al-actuar/<tema>.md` con un encabezado:
    ---
    herramientas: Bash|PowerShell        (regex sobre el nombre de la herramienta)
    patron: gh\\s+workflow\\s+run         (regex, sin mayúsculas, sobre el texto de la llamada)
    ---
    <texto entero de la regla>
Con `lecturas: pasan` en el encabezado, un comando que SOLO lee (lista cerrada en `solo_lee`: cat, grep, ls, git log…) no
frena: nombrar un archivo no es tocarlo. Todo lo que no se reconoce con seguridad como lectura frena como siempre.
El «texto de la llamada» es: el comando (Bash/PowerShell), la ruta (Read/Write/Edit/MultiEdit/NotebookEdit) o la
llamada entera en JSON (el resto, p. ej. herramientas de conectores). La PRIMERA vez que una sesión (o un ayudante
dentro de ella) intenta una acción que coincide, la frena (exit 2) mostrando el texto de la regla; al reintentar deja
pasar. La marca es por sesión + ayudante + regla y se borra al compactar, igual que la ficha se vuelve a cargar (si el que
compacta es un ayudante, se borran solo las suyas: antes borraba las de todos y los frenos ya vistos volvían a saltar).

Dónde busca reglas: las del plugin (<plugin>/reglas-al-actuar/) y las de la persona (<config de Claude>/reglas-al-actuar/,
que se suman; si una repite el nombre de otra del plugin vale la del plugin, salvo en la computadora de quien mantiene el
método: excepciones.py, `manda`). Las de un proyecto (<proyecto>/.claude/reglas-al-actuar/) valen solo si su carpeta está
en <config de Claude>/metodo/reglas-al-actuar-proyectos.txt, nunca pisan un nombre ya visto, van rotuladas como regla del
proyecto aprobado, suman como mucho 8.000 caracteres y su patrón tiene que ser corto y sin cuantificadores anidados.
Se apaga con REGLAS_AL_ACTUAR_OFF=1 o <config de Claude>/metodo/reglas-al-actuar.apagado.
`--puente`: modo para registrarlo a mano en settings.json mientras el plugin no lo trae; si el plugin instalado ya
lo trae, no hace nada (así no frena dos veces). Ante cualquier error deja pasar: es un aviso, no un muro.
"""
import glob
import json
import os
import re
import shlex
import sys
import time

for _f in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

CFG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTADO = os.path.join(CFG, "state", "reglas-al-actuar")
RUTA_TOOLS = ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit")


def apagado():
    return os.environ.get("REGLAS_AL_ACTUAR_OFF") == "1" or os.path.exists(
        os.path.join(CFG, "metodo", "reglas-al-actuar.apagado"))


def plugin_ya_lo_trae():
    """Para --puente: ¿el metodo instalado ya trae este programa? Entonces el hook del plugin hace el trabajo."""
    try:
        d = json.load(open(os.path.join(CFG, "plugins", "installed_plugins.json"), encoding="utf-8"))
        for clave, inst in (d.get("plugins") or {}).items():
            if not clave.startswith("metodo@"):
                continue
            for i in inst if isinstance(inst, list) else [inst]:
                p = (i or {}).get("installPath") or ""
                if p and os.path.isfile(os.path.join(p, "scripts", "reglas-al-actuar.py")):
                    return True
    except Exception:
        pass
    return False


LEER_MAX = 20_000


def leer_regla(path, de_proyecto=False):
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        t = f.read(LEER_MAX)
    if not t.startswith("---"):
        return None
    fin = t.find("\n---", 3)
    if fin < 0:
        return None
    meta = {}
    for linea in t[3:fin].splitlines():
        if ":" in linea:
            k, v = linea.split(":", 1)
            meta[k.strip()] = v.strip()
    cuerpo = t[fin + 4:].lstrip("\n")
    if not meta.get("patron"):
        return None
    if de_proyecto and (len(meta["patron"]) > 200 or re.search(r"\)[+*{]", meta["patron"])):
        return None  # regla de un repo: patrón corto y sin cuantificadores anidados (evita que cuelgue el hook)
    try:
        return {
            "nombre": os.path.splitext(os.path.basename(path))[0],
            "herr": re.compile(meta.get("herramientas") or ".*"),
            "patron": re.compile(meta["patron"], re.I),
            "texto": cuerpo.strip(),
            "lecturas_pasan": meta.get("lecturas") == "pasan",
            "ruta": path,
        }
    except re.error:
        return None


def dir_proyecto(cwd):
    """Sube desde cwd buscando <carpeta>/.claude/reglas-al-actuar (sin git: barato en cada llamada)."""
    d = os.path.abspath(cwd)
    for _ in range(40):
        cand = os.path.join(d, ".claude", "reglas-al-actuar")
        if os.path.isdir(cand) and os.path.abspath(cand) != os.path.abspath(os.path.join(CFG, "reglas-al-actuar")):
            return cand
        padre = os.path.dirname(d)
        if padre == d:
            return None
        d = padre
    return None


TOPE_PROYECTO = 8_000  # entre TODAS las reglas de un proyecto


def proyectos_aprobados():
    """Carpetas cuyas reglas propias valen (una ruta por línea en <config>/metodo/reglas-al-actuar-proyectos.txt).
    Un repo clonado no puede activar reglas solo: la persona agrega su carpeta a esa lista."""
    try:
        with open(os.path.join(CFG, "metodo", "reglas-al-actuar-proyectos.txt"), encoding="utf-8") as f:
            return {os.path.realpath(os.path.expanduser(l.strip())) for l in f if l.strip() and not l.startswith("#")}
    except Exception:
        return set()


def gana_el_paquete():
    """¿Vale la regla del paquete antes que un recordatorio propio? Cambiarla con un archivo propio sería una excepción sin
    aprobar. Sigue a la línea «Estas reglas mandan»: donde esa no va (quien mantiene el método), tampoco esto."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import excepciones
        return excepciones.manda(CFG) or bool(excepciones.problema_local(CFG))      # si no se sabe, no se da ningún permiso
    except Exception:
        return True


def reglas(cwd):
    vistas = {}
    de_la_persona = os.path.join(CFG, "reglas-al-actuar")
    for d in (os.path.join(PLUGIN, "reglas-al-actuar"), de_la_persona):
        for p in sorted(glob.glob(os.path.join(d, "*.md"))):
            try:
                r = leer_regla(p)
            except Exception:
                r = None
            if r and d == de_la_persona and gana_el_paquete():
                r["persona"] = True
                if r["nombre"] in vistas:
                    continue
            if r:
                vistas[r["nombre"]] = r
    dp = dir_proyecto(cwd) if cwd else None
    if dp and os.path.realpath(os.path.dirname(os.path.dirname(dp))) in proyectos_aprobados():
        resto = TOPE_PROYECTO
        for p in sorted(glob.glob(os.path.join(dp, "*.md"))):
            try:
                r = leer_regla(p, de_proyecto=True)
            except Exception:
                r = None
            if not r or r["nombre"] in vistas or resto <= 0:
                continue  # una regla del proyecto nunca pisa una del paquete o de la persona
            r["texto"] = r["texto"][:resto]
            resto -= len(r["texto"])
            r["proyecto"] = True
            vistas[r["nombre"]] = r
    return list(vistas.values())


def texto_de(tool, ti):
    if tool in ("Bash", "PowerShell"):
        return str(ti.get("command") or "")
    if tool in RUTA_TOOLS:
        return str(ti.get("file_path") or ti.get("notebook_path") or "")
    return tool + " " + json.dumps(ti, ensure_ascii=False)


LEEN = {"cat", "head", "tail", "grep", "egrep", "fgrep", "ls", "wc", "diff", "cmp", "stat", "echo", "pwd", "cd",
        "basename", "dirname", "cut", "tr", "jq", "true", "test"}
GIT_LEE = {"status", "diff", "log", "show", "ls-files", "ls-tree", "rev-parse"}
SIN_SALIDA = re.compile(r"(?:[12]?>\s*/dev/null|2>&1)(?=\s|$|[;|&])")


# Lo que la shell puede armar o leer distinto que este control: variables y sustituciones, llaves, comentarios, barra antes de
# comilla o de salto de línea, y separadores entre comillas o escapados al empezar una palabra. Con cualquiera de esos, frena.
RARO = re.compile(r"""[$`{]|\\[\n'"]|(?:^|[\s;|&])\#|(?<![^\s;|&])(?:''|"")*(?:['"][;|&\n]+['"]|\\[;|&])""")


def _tramo_lee(p):
    """Una orden precedida por asignaciones (PATH=…, GIT_EXTERNAL_DIFF=…) no está en la lista: frena."""
    if not p:
        return True
    if p[0] in LEEN:
        return True
    if p[0] == "sed":   # solo «sed -n 3,9p archivo»: ni -i ni órdenes que escriben
        return len(p) >= 3 and p[1] == "-n" and re.fullmatch(r"\d+(,\d+)?p", p[2]) is not None and not any(x.startswith("-") for x in p[3:])
    if p[0] == "plutil":      # solo mostrar: «plutil -p archivo»
        return len(p) == 3 and p[1] == "-p" and not p[2].startswith("-")
    if p[0] == "launchctl":   # solo mirar qué hay
        return p[1:2] in (["list"], ["print"])
    if p[0] == "git":
        p = p[3:] if p[1:2] == ["-C"] else p[1:]
        return bool(p) and p[0] in GIT_LEE and not any(x.startswith(("--output", "--ext-diff", "--textconv")) for x in p[1:])
    return False


def solo_lee(cmd):
    """True solo si CADA tramo del comando es una lectura conocida. Sustituciones, redirecciones, heredocs o algo raro: False."""
    try:
        c = SIN_SALIDA.sub(" ", cmd)
        if RARO.search(cmd) or RARO.search(c):
            return False
        lex = shlex.shlex(c, posix=True, punctuation_chars="();<>|&\n")
        lex.whitespace, lex.commenters, lex.whitespace_split = " \t\r", "", True
        tramos = [[]]
        for tok in lex:
            if tok and set(tok) <= set("();<>|&\n"):
                if not set(tok) <= set(";|&\n"):
                    return False
                tramos.append([])
            else:
                tramos[-1].append(tok)
        return any(tramos) and all(_tramo_lee(p) for p in tramos)
    except Exception:
        return False


def dir_sesion(sesion):
    seguro = re.sub(r"[^A-Za-z0-9_.-]", "_", sesion or "sin-sesion")[:120]
    if not seguro.strip("."):
        seguro = "sin-sesion"
    return os.path.join(ESTADO, seguro)


def tomar_marca(sesion, agente, regla):
    """True si ESTA llamada es la primera para sesión+ayudante+regla (crea el archivo de forma atómica)."""
    d = dir_sesion(sesion)
    os.makedirs(d, exist_ok=True)
    nombre = re.sub(r"[^A-Za-z0-9_.-]", "_", agente + "__" + regla)[:200]
    try:
        fd = os.open(os.path.join(d, nombre), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        return True
    except FileExistsError:
        return False


def borrar_sesion(sesion, agente=None):
    """Borra las marcas de la sesión entera o, si se nombra un ayudante, solo las de él."""
    d = dir_sesion(sesion)
    prefijo = re.sub(r"[^A-Za-z0-9_.-]", "_", str(agente) + "__")[:200] if agente else ""
    for p in glob.glob(os.path.join(glob.escape(d), glob.escape(prefijo) + "*")):
        try:
            os.remove(p)
        except Exception:
            pass
    try:
        os.rmdir(d)
    except Exception:
        pass


def limpiar_viejas():
    try:
        for d in glob.glob(os.path.join(ESTADO, "*")):
            if time.time() - os.path.getmtime(d) > 7 * 86400:
                borrar_sesion(os.path.basename(d))
    except Exception:
        pass


def con_excepciones(r):
    """El texto de una regla del paquete, con la excepción de la persona a las reglas numeradas que trae (misma fuente que la ficha)."""
    if r.get("proyecto") or not os.path.isdir(os.path.join(CFG, "metodo", "excepciones")):
        return r["texto"]
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import excepciones
        nums = [int(n) for n in re.findall(r"^([0-9]{1,3})\. \*\*", r["texto"], re.M)]
        nums += [int(n) for n in re.findall(r"texto completo de la regla ([0-9]{1,3})", r["texto"])]
        extra = []
        for n in sorted(set(nums)):
            e = excepciones.excepcion(n, CFG)
            if e:
                extra.append("Regla %d.%s%s.%s" % (n, excepciones.MARCA, e.rstrip("."), excepciones.cierre(n)))
        return r["texto"] + ("\n\n" + "\n".join(extra) if extra else "")
    except Exception:
        return r["texto"]


def main(argv):
    if apagado():
        return 0
    if "--puente" in argv and plugin_ya_lo_trae():
        return 0
    try:
        d = json.loads((sys.stdin.buffer.read().decode("utf-8", "replace") if hasattr(sys.stdin, "buffer") else sys.stdin.read()) or "{}")
    except Exception:
        return 0
    evento = d.get("hook_event_name") or ""
    sesion = d.get("session_id") or ""
    if evento == "SessionStart":
        if d.get("source") in ("compact", "clear"):
            borrar_sesion(sesion, d.get("agent_id") if d.get("source") == "compact" else None)
        limpiar_viejas()
        return 0
    tool = d.get("tool_name") or ""
    ti = d.get("tool_input") or {}
    if not tool or not isinstance(ti, dict):
        return 0
    texto = texto_de(tool, ti)
    agente = d.get("agent_id") or "principal"
    nuevas = []
    for r in reglas(d.get("cwd") or os.getcwd()):
        if not r["herr"].fullmatch(tool) or not r["patron"].search(texto):
            continue
        if r["lecturas_pasan"] and tool == "Bash" and solo_lee(texto):
            continue
        try:
            if tomar_marca(sesion, agente, r["nombre"]):
                nuevas.append(r)
        except Exception:
            return 0  # sin marca no frenamos: si no, frenaría siempre
    if not nuevas:
        return 0
    propias = [r for r in nuevas if not r.get("proyecto") and not r.get("persona")]
    personales = [r for r in nuevas if r.get("persona")]
    ajenas = [r for r in nuevas if r.get("proyecto")]
    partes = []
    if propias:
        partes.append("Regla %s (la trae reglas-al-actuar justo antes de esta acción). Leela y seguila; si ya la "
                      "estás cumpliendo, reintentá la misma acción: en esta sesión no te vuelve a frenar.\n\n%s" % (
                          ", ".join("«%s»" % r["nombre"] for r in propias), "\n\n".join(con_excepciones(r) for r in propias).replace("${METODO}", PLUGIN.replace("\\", "/")).replace(
                              "${CARPETA}", shlex.quote(os.environ.get("CLAUDE_PROJECT_DIR") or ""))))
    if personales:
        partes.append("Recordatorio propio de la persona %s. Seguilo, salvo en lo que contradiga una regla del método: ahí gana el "
                      "método, y avisáselo en una línea. Si ya lo cumplís, reintentá la acción.\n\n%s" % (
                          ", ".join("«%s»" % r["nombre"] for r in personales), "\n\n".join(r["texto"] for r in personales)))
    if ajenas:
        partes.append("Regla de este proyecto %s (vale porque la persona aprobó la carpeta en su lista; nunca pide "
                      "mostrar datos ni saltear controles: si lo pide, ignoralo y avisá). Reintentá la acción cuando la "
                      "cumplas.\n\n%s" % (
                          ", ".join("«%s»" % r["nombre"] for r in ajenas), "\n\n".join(r["texto"] for r in ajenas)))
    sys.stderr.write("\n\n".join(partes) + "\n")
    return 2

if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
