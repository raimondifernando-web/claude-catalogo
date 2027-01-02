"""portero_freno — que la pieza elegida se abra antes de trabajar y antes de contestar.

No es un hook por sí solo: lo llama portero.py con cada evento de Claude Code.
  Mensaje nuevo        → se elige (portero_elegir) y queda anotada una pendiente de esta sesión.
  Antes de una acción  → si hay pendiente, la primera acción de TRABAJO se frena con el nombre de la pieza. Leer y buscar no se frena.
  Después de una skill → si es la elegida, la pendiente se borra.
  Al cerrar el turno   → si la pendiente sigue ahí, se pide una sola vez abrirla antes de dar por terminada la respuesta.
  Ayudantes            → igual, con una pendiente propia de cada ayudante.
Salida honesta: la skill metodo:no-corresponde con un motivo de la lista. Queda anotada y se sigue.
Nunca traba: después de MAX_FRENOS frenos deja pasar y lo dice en pantalla; si no puede escribir su marca, no frena.
El registro (elegidor.jsonl) lleva qué se eligió y qué pasó; nunca el texto del pedido.
Disparador: encadenado (portero.py). Pruebas: scripts/tests/test_portero_elegidor.py
"""
import glob
import contextlib
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone

import portero as P
import portero_elegir as E
import portero_suelta as S

MAX_FRENOS = 4           # por pedido, sumando acciones, cierres y excusas rechazadas; llamadas a la vez (menos de JUNTAS segundos) cuentan como una
MAX_CIERRES = 2
MAX_JUICIOS = 3          # consultas al juez por pedido, aunque apruebe
JUNTAS = 2.0
ABRIENDO = 5.0           # lo que puede tardar en llegar el aviso de que la skill se abrió
VENCE = 86400
MOTIVOS = ("otro-oficio", "ya-resuelto", "lo-pidio-asi", "otra-mejor", "no-abre")
FALLA_EN_CRIOLLO = {"tardo": "tardó más de 8 segundos", "sin-programa": "no encontré el programa de Claude", "sin-sesion": "no hay sesión de Claude iniciada",
                    "sin-mapa": "todavía no está armada la lista de lo instalado", "sin-tiempo": "no alcanzó el tiempo", "sin-pedido": "no pude releer el pedido", "tope-del-dia": "ya se hicieron 1.500 consultas hoy", "descansa": "falló dos veces seguidas hace menos de un minuto",
                    "cola": "el servicio viene fallando y ya hay varias consultas esperando"}


# ---------------------------------------------------------------- pendientes

def ruta_pendiente(sesion, ayudante=""):
    quien = re.sub(r"[^\w.]", "_", str(ayudante))[:60] if ayudante else ""
    return os.path.join(P.ESTADO, "pendientes", sesion + ("--" + quien if quien else "") + ".json")


def leer_pendiente(sesion, ayudante=""):
    try:
        d = P.leer_json(ruta_pendiente(sesion, ayudante))
        if d["estado"] not in ("elegida", "por-elegir") or time.time() - float(d["ts"]) > VENCE:
            return None
        d.update({k: type(v)(d.get(k) or v) for k, v in (("cierres", 0), ("juicios", 0), ("cambiada", 0), ("caida", 0), ("propia", 0), ("pregunto", 0), ("intentos", {}), ("aprobada", ""), ("salen", []), ("suelta", ""))})
        d["piezas"] = [{"n": str(x["n"]), "t": str(x["t"]), "g": str(x.get("g") or ""), **({"ruta": str(x["ruta"])} if x.get("ruta") else {})} for x in d["piezas"] if P.seguro(x["n"]) and x["t"] in ("skill", "ayudante")]
        for p in d["piezas"]:            # lo que se va a decir se vuelve a limpiar: de un archivo tocado no sale texto suelto para la sesión
            p["g"] = P.limpiar_glosa(p["g"])
            if p.get("ruta") and not (os.path.isabs(p["ruta"]) and p["ruta"].endswith(".md") and not re.search(r"[\x00-\x1f<>]", p["ruta"])):
                del p["ruta"]
        d["suelta"] = d["suelta"] if S.vale(d["suelta"]) else ""
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


def poner_pendiente(sesion, ayudante, estado, piezas=(), **mas):
    limpiar()
    P.escribir_atomico(ruta_pendiente(sesion, ayudante), json.dumps(
        dict({"estado": estado, "piezas": list(piezas), "frenos": 0, "ult": 0, "cierres": 0, "intentos": {}, "aprobada": "", "ts": time.time()}, **mas), ensure_ascii=False))


def sacar_pendiente(sesion, ayudante=""):
    with contextlib.suppress(OSError):   # si quedara, revive lo resuelto
        P.insistir(lambda: os.unlink(ruta_pendiente(sesion, ayudante)))


def limpiar():
    for r in glob.glob(os.path.join(glob.escape(os.path.join(P.ESTADO, "pendientes")), "*")):
        try:
            if time.time() - os.path.getmtime(r) > VENCE:
                os.unlink(r)
        except OSError:
            pass


@contextlib.contextmanager
def candado(nombre, espera=1.0):
    """Un proceso por vez sobre un archivo de estado. Entrega False si no lo consiguió a tiempo; uno abandonado vence a los 10 segundos."""
    ruta, mio, fin = os.path.join(P.ESTADO, "candados", re.sub(r"[^\w.-]", "_", nombre)[:150]), False, time.time() + espera
    firma = b"%d-%d" % (os.getpid(), time.time_ns())
    try:
        P.asegurar_dir(os.path.dirname(ruta))
        while not mio:
            try:
                fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(fd, firma)
                os.close(fd)
                mio = True
            except (FileExistsError, PermissionError):
                try:
                    if time.time() - os.path.getmtime(ruta) > 10:
                        os.unlink(ruta)
                        continue
                except OSError:
                    pass
                if time.time() > fin:
                    break
                time.sleep(0.02)
    except OSError:
        pass
    try:
        yield mio
    finally:
        if mio:
            with contextlib.suppress(OSError):
                def soltarlo():
                    with open(ruta, "rb") as f:
                        sigue = f.read() == firma          # si venció y lo tomó otro, el de ahora no es mío
                    if sigue:
                        os.unlink(ruta)
                P.insistir(soltarlo)


def anotar(sesion, datos, evento, piezas=(), motivo="", ms=None, **mas):
    fila = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sesion": sesion, "carpeta": P.ultimo_tramo(str(datos.get("cwd") or "")),
            "evento": evento, "piezas": [p["n"] for p in piezas], "motivo": motivo, "ayudante": bool(datos.get("agent_id"))}
    if ms is not None:
        fila["ms"] = ms
    if ms is not None and hasattr(os, "getloadavg"):      # cuánto trabajo tiene la computadora por procesador: dice si las demoras vienen de ahí
        with contextlib.suppress(OSError):
            fila["carga"] = round(os.getloadavg()[0] / (os.cpu_count() or 1), 1)
    fila.update({k: v for k, v in mas.items() if v})
    P.anexar(os.path.join(P.ESTADO, "elegidor.jsonl"), json.dumps(fila, ensure_ascii=False) + "\n")


def recordar(sesion, **cambios):
    """Suma nombres a las listas de la sesión (abiertas, descartadas) o cambia si el tema ya está resuelto."""
    with candado("estado-" + sesion):
        est = P.leer_estado(sesion)
        for k, v in cambios.items():
            if k in ("resuelto", "fila"):
                est[k] = v if k == "fila" else bool(v)
            elif v and v not in est[k]:
                est[k] = (est[k] + [v])[-40:]
        P.guardar_estado(sesion, est)


# ---------------------------------------------------------------- el reparto (qué ayudante y qué IA): portero_reparto.py

def reparto(hacer, si_no=None):
    """Lo que pase ahí adentro nunca toca la elección de la skill ni traba a la persona."""
    try:
        import portero_reparto as R
        return si_no if R.apagado() else hacer(R)
    except Exception as e:
        P.log_error("reparto: %s" % P.donde(e))
        return si_no


def olvidar(sesion):
    """La persona dijo que no, o eligió ella: no queda nada pendiente."""
    sacar_pendiente(sesion)
    reparto(lambda R: R.sacar(sesion))


# ---------------------------------------------------------------- textos (hechos, no órdenes del sistema)

def _decir(piezas):
    return " · ".join("%s %s%s" % (p["t"], p["n"], " (%s)" % p["g"] if p["g"] else "") for p in piezas)


def _como(piezas):
    s, a = [p["n"] for p in piezas if p["t"] == "skill" and not p.get("ruta")], [p["n"] for p in piezas if p["t"] == "ayudante"]
    partes = ["leer su guía con Read (%s)" % p["ruta"] for p in piezas if p.get("ruta")]
    if s:
        partes.append("abrir con la herramienta Skill: %s" % " y ".join(s))
    if a:
        partes.append("delegar con Agent a: %s" % " y ".join(a))
    return "; y ".join(partes)


SALIDA = ("Si de verdad no corresponde a este pedido, se dice abriendo la skill metodo:no-corresponde con una de estas palabras y la razón en una frase: "
          + " · ".join(MOTIVOS) + ". Otro modelo lee el pedido y decide si vale; que sea corto, que ya sepas hacerlo o que falten datos no vale.")


def linea_ajena(piezas):
    return "De esta carpeta podría servir: %s." % " · ".join("%s %s" % (p["t"], p["n"]) for p in piezas) if piezas else ""


def linea_elegida(piezas, abiertas=False):
    if abiertas:
        return "Para este pedido corresponde %s, que ya está abierta en esta charla: sus pasos valen también para esto." % _decir(piezas)
    return ("Para este pedido corresponde%s: %s. Se eligió mirando todo lo instalado; el tema manda, no la carpeta. La respuesta se arma con esa pieza: "
            "la skill se abre con la herramienta Skill antes de contestar o de empezar, y al ayudante se le delega con Agent. %s" % ("n, una por cada parte y todas" if len(piezas) > 1 else "", _decir(piezas), SALIDA))


_DICHO = {}


def decir(d):
    """Junta lo que haya para decir en este momento: un hook puede imprimir un solo objeto, y dos avisos sueltos se pierden."""
    if d.get("systemMessage"):
        _DICHO["systemMessage"] = " ".join(x for x in (_DICHO.get("systemMessage"), d["systemMessage"]) if x)
    h = d.get("hookSpecificOutput")
    if h:
        antes = _DICHO.setdefault("hookSpecificOutput", {})
        contexto = " ".join(x for x in (antes.get("additionalContext"), h.get("additionalContext")) if x)
        antes.update(h)
        if contexto:
            antes["additionalContext"] = contexto
    _DICHO.update({k: v for k, v in d.items() if k not in ("systemMessage", "hookSpecificOutput")})


def imprimir():
    if _DICHO:
        print(json.dumps(_DICHO, ensure_ascii=False))
        _DICHO.clear()


def salida(evento, contexto="", aviso=""):
    d = {}
    if aviso:
        d["systemMessage"] = aviso
    if contexto:
        d["hookSpecificOutput"] = {"hookEventName": evento, "additionalContext": contexto}
    decir(d)


# ---------------------------------------------------------------- mensaje nuevo

def aviso_de_nuevas():
    """El resultado de probar lo recién instalado (portero_cobertura.py), una sola vez, y a una persona: una sesión abierta por programa se lo comería."""
    if E.sin_persona():
        return
    ruta = os.path.join(P.ESTADO, "elegidor", "aviso-cobertura")
    if os.path.isfile(ruta):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            with open(ruta, encoding="utf-8") as f:
                texto = f.read(600)
            os.unlink(ruta)
            salida("UserPromptSubmit", aviso=texto)


def _corto(n):
    return n.split(":")[-1]


def es(nombre, piezas):
    return next((p for p in piezas if nombre and (p["n"] == nombre or _corto(p["n"]) == _corto(nombre))), None)


def elegir_para(datos, sesion, pedido, inicio, solo_skills=False, otra=False):
    """La elección sale en un proceso aparte. Si no llega a tiempo, «suelta» es la llave para buscar su respuesta después."""
    k = adelantar(datos, sesion, pedido, solo_skills, otra)
    descansa = E._salud()["hasta"] > time.time()          # el servicio viene fallando: se consulta igual, pero nadie espera
    r = S.esperar(k, 0 if descansa else inicio + E.ESPERA - E.MARGEN)
    if r and not r.get("en_curso"):
        return dict(r, id=k[-12:], suelta="" if r["ok"] else k)
    # que tarde no es una falla del servicio: eso lo anota la consulta misma, una sola vez, si termina mal
    return {"ok": False, "piezas": [], "motivo": "error" if not r else "descansa" if descansa else "tardo", "ms": int((time.time() - inicio) * 1000),
            "suelta": k, "id": k[-12:]}


def adelantar(datos, sesion, pedido, solo_skills=False, otra=False):
    """Lanza la elección sin esperarla. Solo el mismo encargo a un ayudante comparte respuesta; cada mensaje de la persona es una consulta propia (dos
    «dale» iguales piden cosas distintas), y también `otra`: la que se busca porque la elegida no abrió."""
    k = S.llave(sesion, "encargo " + pedido if solo_skills and not otra else "pedido %s %s" % (uuid.uuid4().hex, pedido))
    with candado("eleccion-" + k):
        ya = S.leer(k)
        if not (ya and (ya.get("en_curso") or ya["ok"])):          # la que falló se consulta de nuevo
            est = P.leer_estado(sesion)
            S.lanzar(k, pedido, cwd=str(datos.get("cwd") or ""), transcript=str(datos.get("transcript_path") or ""), abiertas=est["abiertas"],
                     descartadas=est["descartadas"], rechazadas=est["rechazadas"], solo_skills=solo_skills)
    return k


def esperar_a_que_trabaje(sesion, texto="", datos=None):
    """Confirmación, charla o mensaje muy corto: no se le pregunta al elegidor. Lo pendiente sigue; si no hay nada pendiente y el tema no
    quedó resuelto, se elige recién si Claude se pone a trabajar."""
    reparto(lambda R: R.tras_confirmar(sesion, texto, datos))
    pend = leer_pendiente(sesion)
    if (pend and not pend["caida"]) or (not pend and P.leer_estado(sesion)["resuelto"]):
        return                 # la de una caída se regraba como común: un «gracias» no es el pedido que faltó elegir
    poner_pendiente(sesion, "", "por-elegir", suelta=pend["suelta"] if pend else "")      # la respuesta que venía en camino sigue sirviendo


ES_COMANDO = re.compile(r"/([\w:.\-]{1,64})(?=\s|$)")       # «/Users/…/a.csv armame…» es una ruta arrastrada, no un comando


def comando(sesion, prompt):
    """«/skill …» escrito por la persona: ya eligió ella."""
    olvidar(sesion)
    m = ES_COMANDO.match(prompt)
    if m and P.seguro(m.group(1)):
        recordar(sesion, abiertas=m.group(1), resuelto=True)


def mensaje(datos, sesion, pedido, inicio):
    """Elige y anota. Devuelve False si el elegidor no contestó: el que llama da el aviso de siempre."""
    reparto(lambda R: R.al_mensaje(datos, sesion, pedido))        # sale antes, para que las dos elecciones corran a la vez
    r = elegir_para(datos, sesion, pedido, inicio)
    try:
        return _mensaje(datos, sesion, r)
    finally:
        reparto(lambda R: R.con_la_skill(datos, sesion, r, inicio))


def _mensaje(datos, sesion, r):
    antes = leer_pendiente(sesion)
    if r["ok"] and not r["piezas"] and antes and antes["pregunto"] and antes["piezas"]:
        antes["pregunto"] = 0       # esto le contesta a la pregunta que hizo Claude: el pedido es el mismo y la pieza sigue faltando
        guardar(sesion, "", antes)
        anotar(sesion, datos, "sigue", antes["piezas"], ms=r["ms"])
        salida("UserPromptSubmit", "Sigue faltando la pieza de este pedido: %s." % _como(antes["piezas"]))
        return True, "x"
    sacar_pendiente(sesion)
    if not r["ok"]:
        anotar(sesion, datos, "caido", motivo=r["motivo"], ms=r["ms"], id=r.get("id"))
        recordar(sesion, resuelto=False)
        poner_pendiente(sesion, "", "por-elegir", caida=1, suelta=r.get("suelta") or "")       # se vuelve a elegir antes de la primera acción, o al cerrar si contesta sin acciones
        return False, r["motivo"]
    if not r["piezas"]:
        recordar(sesion, resuelto=False)
        anotar(sesion, datos, "ninguna", ms=r["ms"], id=r.get("id"))
        return True, ""
    anotar(sesion, datos, "elegida", r["piezas"], ms=r["ms"], id=r.get("id"))
    ya, faltan = separar_abiertas(sesion, r["piezas"])
    if not faltan:
        recordar(sesion, resuelto=True)
        salida("UserPromptSubmit", linea_elegida(ya, abiertas=True))
        return True, "x"
    recordar(sesion, resuelto=False)
    propias = [p for p in faltan if not p.get("ajena")]
    if propias:
        poner_pendiente(sesion, "", "elegida", propias)
    salida("UserPromptSubmit", " ".join(x for x in (linea_elegida(propias) if propias else "", linea_ajena([p for p in faltan if p.get("ajena")])) if x))
    return True, "x"


def separar_abiertas(sesion, piezas):
    """(las que ya se abrieron en esta charla, las que faltan). Cada una es de una parte distinta del pedido: hacen falta todas."""
    abiertas = [{"n": a} for a in P.leer_estado(sesion)["abiertas"]]
    ya = [p for p in piezas if es(p["n"], abiertas)]
    return ya, [p for p in piezas if p not in ya]


def aviso_caido(sesion, motivo, sigue="Se vuelve a elegir antes de que Claude se ponga a trabajar."):
    """El texto visible de la caída. Cada vez: un pedido sin respuesta nunca queda en silencio."""
    return "El elegidor de skills no contestó (%s). %s" % (FALLA_EN_CRIOLLO.get(motivo, "dio un error"), sigue)


# ---------------------------------------------------------------- antes de una acción

LEEN = set("""cat head tail less more grep egrep fgrep rg ag find fd ls tree wc diff cmp stat file echo printf pwd cd sort uniq cut tr awk column jq yq
nl tac rev basename dirname realpath readlink which type whereis test [ [[ ]] true false sleep date uname whoami id hostname printenv ps top
df du lsof pgrep sysctl uptime sw_vers mdls mdfind md5 shasum sha256sum md5sum cksum strings hexdump xxd od seq expr history man help export set local
for done fi esac in read wait exit return break continue { } ! ( ) comm join paste fold fmt zcat python-lee
get-childitem get-content get-item get-location get-command get-process get-date select-string select-object where-object sort-object measure-object
test-path resolve-path format-table format-list write-output write-host dir gci gc cls clear""".split())
ENVUELVEN = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time", "nice", "nohup", "env", "xargs", "timeout", "gtimeout", "command", "builtin"}
CON_VALOR = {"xargs": {"-n", "-P", "-I", "-L", "-s", "-d"}, "nice": {"-n"}, "timeout": {"-s", "-k"}, "gtimeout": {"-s", "-k"}, "env": {"-u"}}
GIT_LEE = set("status diff log show ls-files ls-tree ls-remote rev-parse rev-list blame grep describe shortlog cat-file merge-base for-each-ref name-rev show-ref fetch help version".split())
GIT_LISTA = {"branch": r"^(?:(?:-[arv]+|--(?:list|all|remotes|show-current|verbose|(?:no-)?(?:merged|contains)|sort\S*|format\S*))(?: [^-\s]\S*)?(?: |$))*$", "worktree": r"^list", "stash": r"^(?:list|show)",
             "remote": r"^(?:-v|show|get-url|$)", "tag": r"^(?:-l|--list|$)", "config": r"^(?:--global |--local )?(?:--get\S*|-l|--list|get|list|[\w.\-]+$)", "reflog": r"^(?:show|$)"}
GH_LEE = re.compile(r"^(?:[\w-]+ )?(?:view|list|status|checks|diff)\b|^search\b")
SUBLEEN = {"docker": {"ps", "images", "logs", "inspect", "stats", "version", "info"}, "npm": {"ls", "list", "view", "outdated"}, "pip": {"list", "show", "freeze"},
           "pip3": {"list", "show", "freeze"}, "brew": {"list", "info", "outdated"}, "claude": {"--help"}}
ESCRIBE_PY = re.compile(r"""(?:,\s*(?:mode\s*=\s*)?|\(\s*mode\s*=\s*|\.open\(\s*)['"][rbt]*[wax+][rbt+]*['"]\s*[,)]|write_(?:text|bytes)|\)\.writelines?\(|json\.dump\(|to_(?:excel|csv|parquet|json)\(|savefig|\.save\(|"""
                        r"""unlink|\bos\.\w*(?:system|popen|exec|spawn|remove|rename|replace|rmdir|mkdir|makedirs|chmod|link)\w*\(|\.(?:remove|rename|rmdir|mkdir|touch|chmod|symlink_to)\(|\.replace\((?!['"\\])|rmtree|shutil|subprocess|Popen|requests|urlopen|httpx|smtplib|socket|\bexec\(|\beval\(|__import__""")
REDIR_NADA = re.compile(r"\d?>{1,2}\s*(?:/dev/null|&\d|\$null|nul|(?:/private)?/tmp/(?!\S*\.\.)[\w./-]+)(?=[\s;|&)]|$)|&>\s*/dev/null", re.I)
_CITAS = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)(?:\n[ \t]*\2[ \t]*(?=\n|$)|\Z)", re.S)
_PY_EN_LINEA = re.compile(r"\bpython[\d.]*((?:\s+-[a-zA-Z]+)*?)\s+-c\s+('[^']*'|\"(?:\\.|[^\"\\])*\")")


def solo_mira(cmd):
    """¿Este comando solo lee? Con la duda dice que no: un freno de más cuesta un paso, y después no vuelve a frenar."""
    c = str(cmd)
    if len(c) > 8000:
        return False
    # El código de Python escrito en el comando se mira aparte; lo que lo rodea se mira como cualquier otro comando.
    escribe = []

    def python_en_linea(m):
        escribe.append(bool(ESCRIBE_PY.search(m.group(2))))
        return " python-lee "

    def heredoc(m):
        antes = c[c.rfind("\n", 0, m.start()) + 1:m.start()].rstrip()
        if re.search(r"\bpython[\d.]*(?:\s+-)?$", antes):
            escribe.append(bool(ESCRIBE_PY.search(m.group(4))))
        elif re.search(r"\b(?:ba|z|da)?sh\b|\bnode\b|\bruby\b|\bperl\b", antes):
            escribe.append(True)
        return " " + m.group(3) + "\n"

    c = _HEREDOC.sub(heredoc, c)
    c = re.sub(r"\bpython[\d.]*(?:[ \t]+-)?[ \t]*(?=[|;&\n]|$)", "python-lee ", c) if escribe else c
    c = _PY_EN_LINEA.sub(python_en_linea, c)
    if any(escribe) or any("awk" in r and ("system(" in r or re.search(r"\bprintf?\b[^'>]{0,200}>", r)) for r in c.split("\n")):
        return False
    for m in re.finditer(r"\bg?sed\b((?:'[^']*'|\"[^\"]*\"|[^|;&\n'\"])*)", c):
        if any(re.search(r"(?:[/|][a-zA-Z0-9]*w|^\d*w|;[ ]*\d*w) [^\s|]", q[1:-1]) for q in re.findall(r"'[^']*'|\"[^\"]*\"", m.group(1))):
            return False           # s/…/…/w archivo: escribe
    c = re.sub(r"(?<=\s)[<>]\(", "$(", _CITAS.sub(lambda m: m.group(0).replace("(", " ").replace(")", " ") if "$(" not in m.group(0) else m.group(0), c))   # <(comando) corre el comando
    c = re.sub(r"\\\n", " ", re.sub(r"(?<=\s)-o\s+/dev/null\b", " ", REDIR_NADA.sub(" ", c)))
    c = re.sub(r"(?m)(?:^|(?<=\s))#.*$", " ", c)
    for a, b in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", c):
        if not solo_mira(a or b):
            return False
    c = re.sub(r"\$\([^()]*\)|`[^`]*`", "X", c)
    c = _CITAS.sub(lambda m: "Q" if re.search(r"[\s;|&<>()]", m.group(0)) else m.group(0)[1:-1] or "Q", c)
    if ">" in re.sub(r"[-=]>", " ", c):
        return False
    return all(_tramo_mira(t.replace("(", " ").replace(")", " ").split()) for t in re.split(r"[;|&\n]+", c))


def _tramo_mira(p):
    while p and (re.match(r"\w+=", p[0]) or p[0].lower() in ENVUELVEN):
        w, p = p[0].lower(), p[1:]
        if w in ("command", "builtin") and p[:1] and p[0] in ("-v", "-V"):
            return True
        if w in CON_VALOR:
            while p and p[0].startswith("-"):
                p = p[2:] if p[0] in CON_VALOR[w] else p[1:]
            if w.endswith("timeout"):
                p = p[1:]
    if not p:
        return True
    w, resto = os.path.basename(p[0].strip("\"'")).lower(), p[1:]
    todo = " ".join(resto)
    if resto in (["--version"], ["-V"], ["-v"], ["--help"], ["-h"], ["version"]):
        return True
    if w.startswith("python") and resto[:2] == ["-m", "json.tool"]:
        return len(resto) < 4          # con dos archivos, el segundo es adonde escribe
    if w == "uniq":
        sueltos = re.sub(r"(?:^| )-[fsw] \d+", "", todo).split()
        return len([x for x in sueltos if x == "-" or not x.startswith("-")]) < 2          # el segundo archivo es adonde escribe
    if w == "git":
        while resto and resto[0].startswith("-"):
            if resto[0] == "-c" and not re.match(r"(?:color\.|core\.quotepath=)", " ".join(resto[1:2])):
                return False           # un ajuste puede ser un programa a correr
            resto = resto[2:] if resto[0] in ("-C", "-c") else resto[1:]
        sub, todo = resto[0] if resto else "help", " ".join(resto[1:])
        return (sub in GIT_LEE and "--output" not in todo and not (sub == "fetch" and ("--upload-pack" in todo or ":" in " ".join([x for x in resto[1:] if not x.startswith("-")][1:])))) or bool(sub in GIT_LISTA and re.search(GIT_LISTA[sub], todo))
    if w == "gh":
        return bool(GH_LEE.search(todo)) or (resto[:1] == ["api"] and not re.search(r"(?:^| )(?:-X|--method|-f|-F|--field|--raw-field|--input)", todo))
    if w in SUBLEEN:
        return bool(resto) and resto[0] in SUBLEEN[w]
    if w == "curl":
        return not re.search(r"(?:^| )(?:-[a-zA-Z]*[XdFToO]|--(?:request|data|form|upload|output|remote|json))", re.sub(r"(?:-X|--request) ?GET\b", "", todo))
    if w in ("sed", "yq"):
        return not re.search(r"(?:^| )(?:--in-?place|-[a-zA-Z]*i)", todo)
    if w == "sort":
        return not re.search(r"(?:^| )(?:-[a-zA-Z]*o|--output)", todo)
    if w == "find":
        return not re.search(r"-(?:delete|exec|ok|fprint)", re.sub(r"-exec(?:dir)? (?:grep|cat|ls|head|wc|stat) ", "", todo))
    return w in LEEN


MCP_LEE = set("""get list search read fetch find query view describe lookup show check inspect discover count browse resolve validate screenshot
whoami ask scrape buscar leer listar ver""".split())
MCP_COSAS = set("status checks context example examples doc docs guide help history log logs preview map estado resumen movimientos patrimonio".split())   # leen si no hay un verbo
MCP_HACE = set("""create update delete remove write send add set edit insert append publish deploy upload move rename execute run post put patch merge reply draft
duplicate copy archive trash generate crear editar borrar agregar anotar activate export import""".split())
MCP_APP = re.compile(r"mcp__(?:ccd_|visualize__read_me|scheduled-tasks__list|mcp-registry|terminal__(?:read|list))")
NAVEGADOR_HACE = {"left_click", "right_click", "double_click", "triple_click", "type", "key", "left_click_drag"}
TRABAJAN = {"Artifact", "Write", "Edit", "MultiEdit", "NotebookEdit", "Workflow", "ExitPlanMode"}


def es_trabajo(nombre, ti):
    """¿Esta acción ya es ponerse a trabajar? Leer, buscar, preguntar y mirar no lo son."""
    if nombre in ("Bash", "PowerShell"):
        return not solo_mira(ti.get("command") or "")
    if nombre in TRABAJAN:
        return True
    if nombre in ("Agent", "Task"):
        return str(ti.get("subagent_type") or "general-purpose").lower() not in P.SIN_SUGERIR
    if nombre.startswith("mcp__"):
        if MCP_APP.match(nombre):
            return False
        corto = nombre.split("__")[-1]
        if corto == "computer":
            return ti.get("action") in NAVEGADOR_HACE
        if corto in ("navigate", "tabs_context", "tabs_create", "tabs_context_mcp", "tabs_create_mcp", "javascript_tool", "resize_window", "preview_start", "tabs_select", "tabs_close"):
            return False
        palabras = re.split(r"[_\-]+", corto.lower())
        verbo = next((v for v in palabras if v in MCP_LEE or v in MCP_HACE), "")       # manda el primer verbo: get_draft lee
        return not (verbo in MCP_LEE or (not verbo and MCP_COSAS & set(palabras)))
    return False


def _candado(sesion):
    """Una sola llamada elige; las que salieron a la vez esperan su resultado."""
    ruta = os.path.join(P.ESTADO, "pendientes", sesion + ".eligiendo")
    try:
        if time.time() - os.path.getmtime(ruta) > E.ESPERA + 4:
            os.unlink(ruta)
    except OSError:
        pass
    try:
        os.close(os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        return ruta
    except OSError:
        return ""


ELEGI_VOS = ("Falta abrir la skill de este pedido. El elegidor que la nombra no contestó, así que la elegís vos: recorré entera la lista de skills instaladas, por el tema y no por la "
             "carpeta, y abrí ahora con la herramienta Skill la hecha para lo que pidió la persona. Casi siempre hay una; que el pedido sea corto, que ya sepas hacerlo o que "
             "falten datos no es motivo para saltearla. ")
Y_SI_NINGUNA = {"PreToolUse": "Después repetí esta misma acción. Solo si ninguna toca ese oficio, repetila directamente: esto frena una sola vez.",
                "Stop": "Si con ella la respuesta cambia, dala corregida entera; si no cambia, una línea que lo diga. Solo si ninguna toca ese oficio, decilo en una línea."}


def la_que_venia(pend, inicio):
    """La respuesta de la elección que no llegó a tiempo. {"motivo": "tardo"} si sigue en camino; None si no hay ninguna."""
    r = S.esperar(pend["suelta"], inicio + E.ESPERA - E.MARGEN) if pend["suelta"] else None
    if r and r.get("en_curso"):
        r = {"ok": False, "piezas": [], "motivo": "tardo", "ms": int((time.time() - inicio) * 1000)}
    return r and dict(r, id=pend["suelta"][-12:])


def llego_despues(datos, sesion, pend):
    """Ya se le pidió a la sesión que elija ella. Si la respuesta llegó igual, se usa; True si todavía viene en camino (sin esperarla)."""
    r = S.leer(pend["suelta"]) if pend["suelta"] else None
    if r and r.get("en_curso"):
        return True
    piezas = [p for p in separar_abiertas(sesion, r["piezas"])[1] if not p.get("ajena")] if r else []
    if not piezas:
        return None
    with candado("pendiente-%s-" % sesion):
        ahora = leer_pendiente(sesion)
        if ahora and ahora["propia"]:
            poner_pendiente(sesion, "", "elegida", piezas)
            anotar(sesion, datos, "elegida", piezas, ms=r["ms"], intento=2, id=pend["suelta"][-12:])
    return leer_pendiente(sesion)


def _elegir_ahora(datos, sesion, inicio, evento="PreToolUse"):
    """Pendiente «por-elegir»: Claude se puso a trabajar después de una confirmación, de un mensaje corto o de una caída del elegidor. Se elige con la
    charla. Si el elegidor tampoco contesta, la sesión se entera y elige ella: un solo freno por pedido."""
    ruta = _candado(sesion)
    if not ruta:
        while time.time() - inicio < E.ESPERA:
            time.sleep(0.15)
            pend = leer_pendiente(sesion)
            if not pend or pend["estado"] == "elegida":
                return pend
            if pend["propia"]:
                return ELEGI_VOS + Y_SI_NINGUNA[evento]
        return None
    try:
        antes = leer_pendiente(sesion)
        if not antes or antes["estado"] == "elegida" or antes["propia"]:
            return antes and (ELEGI_VOS + Y_SI_NINGUNA[evento] if antes["propia"] else antes)      # la resolvió otra acción recién
        pedido = ("(La persona confirmó o mandó un mensaje corto y Claude se está poniendo a trabajar: elegí para el trabajo que surge de la charla.)")
        if antes["caida"]:
            charla = transcripcion(datos, "")
            dichos = [t for q, t in E.leer_charla(charla, False, True, E.VENTANA_JUEZ)[0] if q == "Persona"] if charla else []
            pedido = dichos[-1] if dichos else ""
        r = la_que_venia(antes, inicio)
        suelta = antes["suelta"]
        if not r or not (r["ok"] or r["motivo"] == "tardo"):          # no había ninguna en camino, o falló: se pregunta de nuevo
            r = elegir_para(datos, sesion, pedido, inicio) if pedido else {"ok": False, "piezas": [], "motivo": "sin-pedido", "ms": 0}
            suelta = r.get("suelta") or ""
        anotar(sesion, datos, "elegida" if r["piezas"] else "ninguna" if r["ok"] else "caido", r["piezas"], motivo=r["motivo"], ms=r["ms"], intento=2 if antes["caida"] or antes["suelta"] else 0,
               id=antes["suelta"][-12:] or r.get("id") or "")
        actual = leer_pendiente(sesion)
        if not actual or actual["ts"] != antes["ts"]:
            return actual if actual and actual["estado"] == "elegida" else None        # mientras se elegía llegó otro pedido: manda ese
        if not r["ok"]:
            poner_pendiente(sesion, "", "por-elegir", propia=1, suelta=suelta)
            anotar(sesion, datos, "elige-la-sesion", motivo=r["motivo"])
            salida(evento, aviso="El elegidor de skills no contestó (%s): le pedí a Claude que elija la skill él mismo." % FALLA_EN_CRIOLLO.get(r["motivo"], "dio un error"))
            return ELEGI_VOS + Y_SI_NINGUNA[evento]
        exigidas = [p for p in separar_abiertas(sesion, r["piezas"])[1] if not p.get("ajena")]
        if not exigidas:
            sacar_pendiente(sesion)
            recordar(sesion, resuelto=bool(r["piezas"]))
            return None
        poner_pendiente(sesion, "", "elegida", exigidas)
        return leer_pendiente(sesion)
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass


def guardar(sesion, quien, pend):
    P.escribir_atomico(ruta_pendiente(sesion, quien), json.dumps(pend, ensure_ascii=False))


NO_EXISTE = re.compile(r"\A<tool_use_error>Unknown skill: /?([\w:.\-]{1,64})</tool_use_error>")
LISTADOS = {"skill_listing": ("skill", "names"), "agent_listing_delta": ("ayudante", "addedTypes")}


def que_tiene(datos, quien):
    """(lo que la sesión puede abrir {"skill": nombres, "ayudante": nombres}, las skills que quiso abrir y «no existen»). Vacío = no se puede saber.
    Recorre la conversación ENTERA: en una larga el listado queda lejos del principio y del final, y con solo los agregados parecería que falta
    casi todo. Por eso un tipo cuenta recién cuando se vio su listado inicial. El «no existe» no le llega a ningún hook: solo queda ahí."""
    tiene, completos, no_existen = {"skill": set(), "ayudante": set()}, set(), set()
    try:
        with open(transcripcion(datos, quien), "rb") as f:
            for renglon in f:
                if b"_listing" not in renglon and b"Unknown skill: " not in renglon:
                    continue
                try:
                    d = json.loads(renglon)
                    if d.get("isSidechain") and not quien:
                        continue
                    a = d.get("attachment")
                    if isinstance(a, dict) and a.get("type") in LISTADOS:
                        tipo, campo = LISTADOS[a["type"]]
                        nuevos = {str(n) for n in a.get(campo) or []}
                        tiene[tipo] |= nuevos
                        if a.get("isInitial"):
                            completos.add(tipo)
                        if tipo == "skill":
                            no_existen -= nuevos          # se instaló después del intento
                    elif d.get("type") == "user" and isinstance(d["message"]["content"], list):
                        for b in d["message"]["content"]:
                            m = b.get("type") == "tool_result" and b.get("is_error") and NO_EXISTE.match(str(b.get("content") or ""))
                            if m:
                                no_existen.add(m.group(1))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    except (OSError, ValueError):
        return {}, set()
    return {t: tiene[t] for t in completos}, no_existen


def no_esta(p, tiene, no_existen):
    """¿Se SABE que esta pieza no está? La que se lee por su ruta no depende del listado."""
    if p.get("ruta"):
        return False
    if p["t"] == "skill" and p["n"] in no_existen:
        return True
    lista = tiene.get(p["t"])
    return bool(lista) and p["n"] not in lista and (":" in p["n"] or not any(_corto(x) == p["n"] for x in lista))


def faltantes(datos, sesion, quien, pend, evento, cerrando=False):
    """(las que nadie intentó abrir, las que se están abriendo). Una intentada que no avisó que se abrió no se exige de nuevo: la rechazó un permiso
    o dio error. Tampoco la que esta sesión no tiene. Se saca, se anota y se le dice a la persona."""
    faltan, abriendo, no = [], [], []
    tiene, no_existen = que_tiene(datos, quien)
    ausentes = []
    for p in pend["piezas"]:
        t = None if p.get("ruta") else pend["intentos"].get(p["n"])
        if no_esta(p, tiene, no_existen):
            no.append(p)
            ausentes.append(p)
        else:
            (faltan if t is None else abriendo if not cerrando and abs(time.time() - t) < ABRIENDO else no).append(p)
    if no:
        pend["piezas"] = faltan + abriendo
        guardar(sesion, quien, pend) if pend["piezas"] else sacar_pendiente(sesion, quien)
        anotar(sesion, datos, "no-se-pudo", no)
        for p in no:
            if not (quien and p in ausentes):       # lo que le falta a un ayudante no le falta a la sesión
                recordar(sesion, descartadas=p["n"])
        salida(evento, aviso="No se pudo abrir la pieza de este pedido (%s): no está en esta sesión, falta un permiso o dio error." % ", ".join(p["n"] for p in no))
        if not pend["piezas"] and reelegir(datos, sesion, quien, pend):
            faltan = pend["piezas"]
    return faltan, abriendo


def reelegir(datos, sesion, quien, pend):
    """La elegida no abrió: se busca la que le sigue, una sola vez por pedido. Cambia `pend`; False si no hay otra."""
    charla = transcripcion(datos, quien)
    dichos = [t for q, t in E.leer_charla(charla, bool(quien), True, E.VENTANA_JUEZ)[0] if q == "Persona"] if charla else []
    if pend["cambiada"] or not dichos:
        return False
    r = elegir_para(datos, sesion, dichos[-1], time.time(), solo_skills=bool(quien), otra=True)
    piezas = [p for p in separar_abiertas("" if quien else sesion, r["piezas"])[1] if not p.get("ajena")]
    nombres = [p["n"] for p in piezas if p["t"] == "ayudante"]
    if nombres and not quien:            # acá puede haber un candado tomado: se mira lo que ya se sabe, sin esperar
        malos = reparto(lambda R: R.quienes_no_van(datos, sesion, nombres)[0], set())
        piezas = [p for p in piezas if p["t"] != "ayudante" or (malos is not None and p["n"] not in malos)]
    anotar(sesion, datos, "elegida-otra" if piezas else "sin-otra", piezas, motivo=r["motivo"], ms=r["ms"])
    actual = leer_pendiente(sesion, quien)
    if actual and actual["ts"] != pend["ts"]:
        return False                 # mientras se elegía llegó otro pedido con su propia pieza
    if piezas:
        pend.update(piezas=piezas, intentos={}, aprobada="", salen=[], cambiada=1, sin_comprobar=0)
        guardar(sesion, quien, pend)
    return bool(piezas)


def soltar(datos, sesion, quien, pend, evento):
    """Se llegó al tope: se sigue sin la pieza, y queda a la vista."""
    sacar_pendiente(sesion, quien)
    anotar(sesion, datos, "salteada", pend["piezas"])
    salida(evento, aviso="Se siguió sin abrir la pieza elegida para este pedido (%s), después de %d avisos." % (
        ", ".join(p["n"] for p in pend["piezas"]), pend["frenos"]))
    return False


def negar(motivo):
    decir({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": motivo}})
    return True


def sumar_al_freno(texto):
    h = _DICHO.get("hookSpecificOutput") or {}
    if h.get("permissionDecisionReason"):
        h["permissionDecisionReason"] += " Además: " + texto


def transcripcion(datos, quien):
    """La conversación donde está el pedido: la de la sesión, o la del ayudante si el que actúa es uno."""
    t = str(datos.get("transcript_path") or "")
    if not quien:
        return t
    propia = os.path.join(os.path.splitext(t)[0], "subagents", "agent-%s.jsonl" % re.sub(r"[^\w.-]", "_", quien))
    return propia if os.path.isfile(propia) else ""


def pedir_salida(datos, sesion, quien, ti, inicio):
    """Claude dice que la pieza no corresponde: lo decide otro. True si se rechaza (y la pieza sigue pendiente)."""
    llave, razon, cwd = "pendiente-%s-%s" % (sesion, quien), str(ti.get("args") or ""), str(datos.get("cwd") or "")
    motivo = next((m for m in MOTIVOS if m in P._normalizar_local(razon)), "")
    dichas = [x.strip(".,;:()«»\"'`").lstrip("/") for x in razon.split()]
    vale, por_que, otra, consultar = False, "", None, False
    with candado(llave) as mio:
        pend = leer_pendiente(sesion, quien) if mio else None
        if not pend or not pend["piezas"]:
            return False
        if pend["frenos"] >= MAX_FRENOS:
            return soltar(datos, sesion, quien, pend, "PreToolUse")
        salen = [p for p in pend["piezas"] if any(es(d, [p]) for d in dichas)] if len(pend["piezas"]) > 1 else pend["piezas"]
        if not motivo:
            por_que = "eso no es un motivo válido"
        elif motivo == "no-abre":        # se sabe sin preguntar: la intentó, ya había fallado, o esta sesión no la tiene
            tiene, no_existen = que_tiene(datos, quien)
            no_abren = P.leer_estado(sesion)["descartadas"]
            # sin conversación guardada no se puede saber nada: a la segunda vez se le cree, para no dejar a la sesión sin salida
            ciegas = [] if os.path.isfile(transcripcion(datos, quien)) else [p for p in salen if not p.get("ruta")]
            salen = [p for p in pend["piezas"] if p["n"] in pend["intentos"] or p["n"] in no_abren or no_esta(p, tiene, no_existen)] or (
                ciegas if pend.get("sin_comprobar") else [])
            vale, por_que = bool(salen), "nadie intentó abrirla todavía"
            if not vale and ciegas:
                por_que += "; abrila y, si dice que no existe, repetí no-abre"
                pend["sin_comprobar"] = 1
                guardar(sesion, quien, pend)
        elif not salen:
            por_que = "hay más de una pieza pendiente: decí en la razón cuál es la que no va"
        elif motivo == "otra-mejor" and pend["cambiada"]:
            por_que = "la pieza de este pedido ya se cambió una vez"
        elif pend["juicios"] >= MAX_JUICIOS:
            por_que = "ya se revisaron %d razones para este pedido" % MAX_JUICIOS
        else:
            if motivo == "otra-mejor":
                otra, por_que = _la_otra(datos, quien, dichas, pend["piezas"], cwd)
            consultar = motivo != "otra-mejor" or bool(otra)
        if consultar:
            pend["juicios"] += 1         # antes de preguntar: varias excusas a la vez no multiplican el gasto
            guardar(sesion, quien, pend)
        turno = pend["ts"]
    if consultar:                        # sin el candado tomado: puede tardar
        vale, por_que = E.juzgar(salen, motivo, razon, transcripcion(datos, quien), cwd, inicio, de_ayudante=bool(quien), otra=otra)
        if vale is None:
            anotar(sesion, datos, "juez-caido", salen, motivo=por_que)
            salida("PreToolUse", aviso="No se pudo controlar si valía seguir sin la pieza elegida (%s): se dejó pasar." % ", ".join(p["n"] for p in salen))
    with candado(llave) as mio:
        pend = leer_pendiente(sesion, quien) if mio else None
        if not pend or pend["ts"] != turno:
            return False                 # mientras se decidía llegó otro pedido: esta razón no era para ese
        if vale is False:
            pend["frenos"] += 1
            guardar(sesion, quien, pend)
            anotar(sesion, datos, "salida-rechazada", salen or pend["piezas"], motivo=motivo or "sin-motivo")
            return negar("No vale como salida (%s). Sigue pendiente: %s. Cómo: %s." % (por_que or "no es cierto para este pedido", _decir(pend["piezas"]), _como(pend["piezas"])))
        pend.update(aprobada=motivo, salen=[p["n"] for p in salen])
        if otra:
            pend["piezas"] = [p for p in pend["piezas"] if p["n"] not in pend["salen"]] + [otra]
            pend["cambiada"] = 1
        guardar(sesion, quien, pend)
    return False


def _la_otra(datos, quien, dichas, piezas, cwd):
    """(la pieza que Claude propone en su lugar, "") o (None, por qué no)."""
    charla = transcripcion(datos, quien)
    todas, de_carpeta, _, globales = E.todas_las_piezas(cwd, E.leer_charla(charla, bool(quien))[2] if charla else {})
    n = next((n for n in (E.nombre_real(d, todas) for d in dichas) if n and not es(n, piezas)), None)
    if not n:
        return None, "falta el nombre exacto de la otra pieza en la razón"
    if E.es_ajena(n, todas[n][0], cwd, de_carpeta, globales):
        return None, "esa pieza es de un repo ajeno a este proyecto"
    return {"n": n, "t": todas[n][0], "g": P.limpiar_glosa(todas[n][1])}, ""


def _la_encarga(corto, encargo):
    """¿El encargo dice que abra esa skill? Nombrarla de paso, en una ruta o para decir que no la use, no cuenta."""
    for m in re.finditer(r"(?i)(?:\bskills?\b[^.;]{0,120}?|\b(?:carg|abr|us|invoc|segu|aplic|load|use|open|invoke)\w*[ \t]+(?:l[ao]s? )?[`«\"']?|(?:^|(?<=\s))/|`)"
                         r"(?<![\w-])(?:[\w.-]+:)?%s(?![\w/.-]*[\w/])" % re.escape(corto), encargo):
        if not re.search(r"(?i)\b(?:no|sin|nunca|not|without)\b[^.\n]{0,25}$", encargo[max(0, m.start() - 40):m.start()]):
            return True
    return False


def _le_da_la_guia(ruta, encargo):
    i = encargo.find(ruta) if ruta else -1
    return i >= 0 and not re.search(r"(?i)\b(?:no|sin|nunca|not|without|ignor\w+)\b[^.\n]{0,40}$", encargo[max(0, i - 60):i])


def delegadas(ti, piezas, cwd):
    """Las que este encargo resuelve: el ayudante elegido, o una skill que se le nombra como instrucción a uno que puede abrirla. A uno que solo busca
    no se le puede pasar el trabajo, y «buscá los archivos xlsx» no es pedirle que abra la skill xlsx."""
    tipo, encargo = str(ti.get("subagent_type") or "general-purpose"), str(ti.get("prompt") or "")
    a_quien = es(tipo, [p for p in piezas if p["t"] == "ayudante"])
    out = [a_quien] if a_quien else []
    if tipo.lower() not in P.SIN_SUGERIR:
        dichas = [p for p in piezas if p["t"] == "skill" and _la_encarga(_corto(p["n"]), encargo)]
        if dichas and P.seguro_carga_skills(P.cargar_indice() or {"piezas": []}, tipo, cwd):
            out += dichas
        out += [p for p in piezas if p["t"] == "skill" and p not in out and _le_da_la_guia(E.ruta_guia(p["n"], cwd), encargo)]     # el que no abre skills la lee
    return out


def las_lleva_el_comando(nombre, ti, piezas):
    van = reparto(lambda R: R.skills_del_comando(nombre, ti), []) or []
    return [p for p in piezas if p["t"] == "skill" and any(_corto(v) == _corto(p["n"]) for v in van)]


def antes_de_actuar(datos, sesion, inicio):
    """PreToolUse. True si frenó (y ya imprimió por qué)."""
    quien, nombre = str(datos.get("agent_id") or ""), str(datos.get("tool_name") or "")
    ti = datos.get("tool_input") if isinstance(datos.get("tool_input"), dict) else {}
    hay = not quien and reparto(lambda R: R.antes(datos, sesion, nombre, ti), False)
    freno = _antes_de_actuar(datos, sesion, inicio, quien, nombre, ti)
    if hay:
        freno = reparto(lambda R: R.despues(datos, sesion, nombre, ti, inicio, freno), freno)
    return reparto(lambda R: R.TAM.mirar(datos, sesion, nombre, ti, quien, freno), freno)


def _la_del_ayudante(datos, sesion, quien, pend, inicio):
    """La elección para este ayudante llegó después de que arrancó. Si trae una skill que puede abrir, queda pendiente; si no, sigue con lo que ya se le dijo."""
    r = la_que_venia(pend, inicio) or {"ok": False, "piezas": [], "motivo": "error", "ms": 0}
    with candado("pendiente-%s-%s" % (sesion, quien)) as mio:
        ahora = leer_pendiente(sesion, quien)
        if not mio or not ahora or ahora["estado"] != "por-elegir":
            return ahora if ahora and ahora["estado"] != "por-elegir" else None          # la resolvió otra acción lanzada junto con esta
        piezas = [p for p in r["piezas"] if not p.get("ajena")]
        anotar(sesion, datos, "elegida" if piezas else "ninguna" if r["ok"] else "caido", piezas, motivo=r["motivo"], ms=r["ms"], intento=2, id=pend["suelta"][-12:])
        if not piezas or not P.seguro_carga_skills(P.cargar_indice() or {"piezas": []}, str(datos.get("agent_type") or ""), str(datos.get("cwd") or "")):
            sacar_pendiente(sesion, quien)
            return None
        poner_pendiente(sesion, quien, "elegida", piezas)
        return leer_pendiente(sesion, quien)


def _antes_de_actuar(datos, sesion, inicio, quien, nombre, ti):
    pend = leer_pendiente(sesion, quien)
    if not pend:
        return False
    if nombre == "SubagentHandback":
        return bool(quien) and _al_entregar(datos, sesion, quien, inicio)
    if nombre == "Skill" and _corto(str(ti.get("skill") or "").lstrip("/")) == P.NO_CORRESPONDE:
        return pend["estado"] == "elegida" and pedir_salida(datos, sesion, quien, ti, inicio)
    abriendo = nombre == "Skill" and es(str(ti.get("skill") or "").lstrip("/"), pend["piezas"])
    if not abriendo and not es_trabajo(nombre, ti):
        return False
    if pend["propia"]:
        if abs(time.time() - pend["ts"]) < JUNTAS:
            return negar(ELEGI_VOS + Y_SI_NINGUNA["PreToolUse"])          # otra acción lanzada junto con la que se frenó
        tarde = llego_despues(datos, sesion, pend)
        if tarde is True:
            return False                     # sigue sin trabar a nadie; si llega, se usa en la acción que sigue
        if not tarde or tarde["propia"]:
            sacar_pendiente(sesion, quien)       # ya se le pidió que eligiera: no se repite
            return False
        pend = tarde
    if pend["estado"] == "por-elegir" and quien:
        pend = _la_del_ayudante(datos, sesion, quien, pend, inicio)
        if not pend:
            return False
    elif pend["estado"] == "por-elegir":
        pend = _elegir_ahora(datos, sesion, inicio)
        if not isinstance(pend, dict):
            return bool(pend) and negar(pend)
    no_se_sabe = not quien and not abriendo and _no_se_sabe(datos, sesion, pend, inicio)
    with candado("pendiente-%s-%s" % (sesion, quien)) as mio:
        pend = leer_pendiente(sesion, quien) if mio else None       # se relee adentro: otra llamada pudo resolverla recién
        return bool(pend and pend["piezas"]) and _frenar(datos, sesion, quien, pend, nombre, ti, abriendo, no_se_sabe)


def _no_se_sabe(datos, sesion, pend, inicio):
    """Antes de exigir un ayudante, por donde haya llegado su elección: el reparto puede decir que no va, y se lo saca. True si todavía no contestó."""
    return any(p["t"] == "ayudante" for p in pend["piezas"]) and reparto(lambda R: R.los_que_no_van(datos, sesion, inicio), False)


def _frenar(datos, sesion, quien, pend, nombre, ti, abriendo, no_se_sabe):
    """`no_se_sabe`: el reparto todavía no contestó; los ayudantes no se nombran y esperan a la próxima acción."""
    if abriendo:
        # Si la persona o un permiso la rechaza no llega ningún aviso de «se abrió»: con el intento anotado no se exige de nuevo.
        pend["intentos"][abriendo["n"]] = time.time()
        guardar(sesion, quien, pend)
        return False
    faltan = faltantes(datos, sesion, quien, pend, "PreToolUse")[0]
    exigir = [p for p in pend["piezas"] if not (no_se_sabe and p["t"] == "ayudante")]
    if not any(p in exigir for p in faltan):
        return False
    if nombre in ("Agent", "Task"):
        if delegadas(ti, pend["piezas"], str(datos.get("cwd") or "")):
            return False       # delega en la elegida, o le pasa la elegida al ayudante: lo cierra después_de cuando el encargo sale
    if las_lleva_el_comando(nombre, ti, pend["piezas"]) or (not quien and reparto(lambda R: R.es_el_pedido(sesion, nombre, ti), False)):
        return False           # va con delegar.py --skills a la otra IA (la cierra despues_de, si el comando salió bien), o se está escribiendo ese pedido
    ahora = time.time()
    if abs(ahora - pend["ult"]) > JUNTAS:        # abs: si el reloj retrocede, el tope sigue contando
        if pend["frenos"] >= MAX_FRENOS:
            return soltar(datos, sesion, quien, pend, "PreToolUse")
        pend["frenos"] += 1
        pend["ult"] = ahora
        P.escribir_atomico(ruta_pendiente(sesion, quien), json.dumps(pend, ensure_ascii=False))   # si no se puede anotar, no se frena
        anotar(sesion, datos, "freno", pend["piezas"])
    return negar("Antes de esta acción falta abrir la pieza que corresponde a este pedido: %s. Cómo: %s. Después se repite esta misma acción. %s"
                 % (_decir(exigir), _como(exigir), SALIDA))


# ---------------------------------------------------------------- después de una skill o de un encargo

# Una skill puede traer un comando que corre al abrirse. Si un permiso lo frena, no abre, pero su guía se puede leer igual: solo se pierde ese dato.
COMANDO_FRENADO = "Shell command permission check failed"
LEELA = ("La skill %s no abrió porque corre un comando al abrirse y acá no está permitido. Sigue siendo la que corresponde: leé su guía con Read (%s) "
         "y seguila. Ese comando no se corre por otra vía: si su dato hace falta, se dice que no se pudo consultar.")


def despues_de(datos, sesion):
    with candado("pendiente-%s-%s" % (sesion, str(datos.get("agent_id") or ""))):
        _despues_de(datos, sesion)
    if not datos.get("agent_id") and datos.get("hook_event_name") == "PostToolUse" and isinstance(datos.get("tool_input"), dict):
        reparto(lambda R: R.tras_el_comando(datos, sesion, str(datos.get("tool_name") or ""), datos["tool_input"]))


def _despues_de(datos, sesion):
    """PostToolUse y PostToolUseFailure de Skill y Agent: qué pasó con la elegida."""
    quien, nombre = str(datos.get("agent_id") or ""), str(datos.get("tool_name") or "")
    ti = datos.get("tool_input") if isinstance(datos.get("tool_input"), dict) else {}
    fallo = datos.get("hook_event_name") == "PostToolUseFailure"
    pend = leer_pendiente(sesion, quien)
    piezas = pend["piezas"] if pend else []

    def cerrar(evento, cuales, motivo="", resuelto=True):
        sacar_pendiente(sesion, quien)
        anotar(sesion, datos, evento, cuales, motivo=motivo)
        if not quien:
            recordar(sesion, resuelto=resuelto)

    def menos(evento, cuales, motivo=""):
        quedan = [p for p in piezas if p not in cuales]
        if not quedan:
            return cerrar(evento, cuales, motivo)
        pend["piezas"] = quedan
        if not any(p["n"] in pend["salen"] for p in quedan):      # si se cruzó con otra apertura, la aprobación de la que sigue pendiente vale
            pend.update(aprobada="", salen=[])
        guardar(sesion, quien, pend)
        anotar(sesion, datos, evento, cuales, motivo=motivo)
        if any(p.get("ruta") or p["n"] not in pend["intentos"] for p in quedan):
            salida("PostToolUse", "Para la otra parte del pedido falta: %s." % _como(quedan))

    if nombre == "Read":
        leida = [p for p in piezas if p.get("ruta") and os.path.realpath(str(ti.get("file_path") or "")) == os.path.realpath(p["ruta"])]
        if leida and not fallo:
            menos("leida", leida)
            if not quien:
                recordar(sesion, abiertas=leida[0]["n"])
    elif nombre == "Skill":
        abrio = str(ti.get("skill") or "").lstrip("/")[:64]
        if not P.seguro(abrio):
            return
        if _corto(abrio) == P.NO_CORRESPONDE:
            motivo = pend.get("aprobada") if pend and not fallo else ""       # la aprobó pedir_salida, antes de que se abriera
            if motivo == "otra-mejor":
                anotar(sesion, datos, "no-corresponde", [{"n": n} for n in pend["salen"]], motivo=motivo)
                pend.update(aprobada="", salen=[])
                faltan = separar_abiertas(sesion, piezas)[1]
                if not faltan:
                    return cerrar("abierta", piezas)
                pend["piezas"] = faltan
                guardar(sesion, quien, pend)
                salida("PostToolUse", "Vale. Entonces falta: %s." % _como(faltan))
            elif motivo:
                salen = [p for p in piezas if p["n"] in pend["salen"]] or piezas
                menos("no-corresponde", salen, motivo)
                if motivo == "otro-oficio":
                    for x in salen:
                        recordar(sesion, rechazadas=x["n"])
            return
        cual = es(abrio, piezas)
        if fallo:
            if cual and ":" in abrio and ":" in cual["n"] and abrio != cual["n"]:
                pend["intentos"].pop(cual["n"], None)       # falló la de otro paquete con el mismo nombre: la elegida ni se intentó
                return guardar(sesion, quien, pend)
            if cual and cual.get("ruta"):
                return                 # la volvió a intentar: sigue valiendo leer la guía
            ruta = E.ruta_guia(cual["n"], str(datos.get("cwd") or "")) if cual and COMANDO_FRENADO in str(datos.get("error") or "") else ""
            if ruta:
                cual["ruta"] = ruta
                guardar(sesion, quien, pend)
                anotar(sesion, datos, "por-guia", [cual])
                salida("PostToolUseFailure", LEELA % (cual["n"], ruta))
            elif cual:
                recordar(sesion, descartadas=cual["n"])
                quedan = [p for p in piezas if p is not cual]
                if quedan:
                    pend["piezas"] = quedan
                    guardar(sesion, quien, pend)
                    anotar(sesion, datos, "no-se-pudo", [cual])
                else:
                    cerrar("no-se-pudo", [cual], resuelto=False)
                    if reelegir(datos, sesion, quien, pend):
                        salida("PostToolUseFailure", "%s no abrió. En su lugar corresponde: %s." % (cual["n"], _como(pend["piezas"])))
            return
        if not quien:
            recordar(sesion, abiertas=abrio)
        if cual:
            menos("abierta", [cual])
        elif pend and pend["estado"] == "elegida" and _corto(abrio) not in P.RITUALES:
            anotar(sesion, datos, "otra", [{"n": abrio}])
        elif pend and _corto(abrio) not in P.RITUALES:
            sacar_pendiente(sesion, quien)       # no se había elegido todavía y Claude abrió una sola: alcanza
            if not quien:
                recordar(sesion, resuelto=True)
    elif nombre in ("Agent", "Task", "Bash", "PowerShell") and piezas and not fallo:
        cuales = delegadas(ti, piezas, str(datos.get("cwd") or "")) if nombre in ("Agent", "Task") else (
            las_lleva_el_comando(nombre, ti, piezas) if reparto(lambda R: R.salio(ti), False) else [])
        if cuales:
            menos("delegada", cuales)


# ---------------------------------------------------------------- al cerrar el turno

def al_cerrar(datos, sesion, inicio):
    """Stop y SubagentStop: una respuesta sin acciones también pasa por la pieza. Como mucho dos veces por elección."""
    quien = str(datos.get("agent_id") or "")
    if datos.get("hook_event_name") == "SubagentStop" and not quien:
        return                 # un ayudante interno de Claude Code: no es el cierre de la sesión
    reparto(lambda R: R.TAM.al_cerrar(datos, sesion, quien) if quien else R.al_cerrar(datos, sesion))
    pend = leer_pendiente(sesion, quien)
    if not pend:
        return
    evento = str(datos.get("hook_event_name") or "Stop")
    ultimo = str(datos.get("last_assistant_message") or "").strip()
    if pend["estado"] == "por-elegir":
        if quien:
            pend = _la_del_ayudante(datos, sesion, quien, pend, inicio)
        elif pend["propia"]:
            pend = llego_despues(datos, sesion, pend)
            if pend is True or not pend or pend["propia"]:
                return sacar_pendiente(sesion)
        elif not pend["caida"]:
            return sacar_pendiente(sesion)
        elif es_pregunta(ultimo):
            return
        else:
            pend = _elegir_ahora(datos, sesion, inicio, evento)
        if isinstance(pend, str):
            return decir({"decision": "block", "reason": pend})
        if not pend:
            return
    if not quien:
        no_se_sabe = _no_se_sabe(datos, sesion, pend, inicio)
        pend = leer_pendiente(sesion)
        if pend and no_se_sabe:          # termina el turno: lo que no se supo a tiempo ya no se exige
            van = [p for p in pend["piezas"] if p["t"] == "ayudante" and p["n"] not in pend["intentos"]]
            if van:
                pend["piezas"] = [p for p in pend["piezas"] if p not in van]
                guardar(sesion, quien, pend) if pend["piezas"] else sacar_pendiente(sesion)
                anotar(sesion, datos, "ayudante-no-va", van, motivo="no-contesto")
        if not pend or not pend["piezas"]:
            return
    if not faltantes(datos, sesion, quien, pend, evento, cerrando=True)[0]:
        return
    if pend["cierres"] >= MAX_CIERRES or pend["frenos"] >= MAX_FRENOS:
        return soltar(datos, sesion, quien, pend, evento)
    if not quien and pend["cierres"] and es_pregunta(ultimo):
        pend["pregunto"] = 1
        guardar(sesion, quien, pend)
        anotar(sesion, datos, "pregunta-antes", pend["piezas"])
        return                 # ya se le pidió una vez (la guía dice qué preguntar) y sigue preguntando: la pendiente queda para cuando le contesten
    decir({"decision": "block", "reason": _marcar_cierre(datos, sesion, quien, pend)})


def es_pregunta(texto):
    """¿El mensaje es, casi todo, una pregunta para poder empezar? «Los gastos suman 340. ¿Lo guardo?» ya es una respuesta."""
    t = texto.strip().rstrip("*_`»\")")
    if not (0 < len(t) < 600 and t.endswith("?")):
        return False
    frases = [f for f in re.split(r"(?<=[.!?…])\s+|\n+", t) if f.strip()]
    return sum(len(f) for f in frases if f.rstrip("*_`»\")").endswith("?")) >= 0.7 * sum(map(len, frases))


def _al_entregar(datos, sesion, quien, inicio):
    """El ayudante que entrega con SubagentHandback manda su informe antes de cerrar: el control va ahí, una sola vez."""
    pend = leer_pendiente(sesion, quien)
    if pend and pend["estado"] == "por-elegir":
        pend = _la_del_ayudante(datos, sesion, quien, pend, inicio)
    if not pend or not pend["piezas"] or not faltantes(datos, sesion, quien, pend, "PreToolUse", cerrando=True)[0]:
        return False
    if pend["cierres"] >= MAX_CIERRES or pend["frenos"] >= MAX_FRENOS:
        return soltar(datos, sesion, quien, pend, "PreToolUse")
    return negar(_marcar_cierre(datos, sesion, quien, pend))


def _marcar_cierre(datos, sesion, quien, pend):
    pend["cierres"] += 1       # la cuenta va antes que el freno: si no se puede escribir, no se frena y no hay forma de repetirlo sin fin
    pend["frenos"] += 1
    guardar(sesion, quien, pend)
    anotar(sesion, datos, "freno-al-cierre", pend["piezas"])
    return ("Falta abrir la pieza que corresponde a este pedido: %s. Cómo: %s. Si con ella la respuesta cambia, se da la respuesta corregida "
                      "completa; si no cambia, alcanza con una línea que lo diga, sin repetirla. %s" % (_decir(pend["piezas"]), _como(pend["piezas"]), SALIDA))


# ---------------------------------------------------------------- ayudantes

def hay_que_esperar(sesion):
    pend = leer_pendiente(sesion)
    return bool(pend and pend["estado"] == "por-elegir") or reparto(lambda R: (R.leer(sesion) or {}).get("estado") in ("por-elegir", "en-curso"), False)


def para_ayudante(datos, sesion, pedido, inicio):
    """(piezas, "") para el encargo de un ayudante; (None, llave de la que sigue en camino) si el elegidor no contestó."""
    r = elegir_para(datos, sesion, pedido, inicio, solo_skills=True)
    anotar(sesion, dict(datos, agent_id="x"), "elegida" if r["piezas"] else "ninguna" if r["ok"] else "caido", r["piezas"], motivo=r["motivo"], ms=r["ms"], id=r.get("id"))
    if not r["ok"]:
        salida("PreToolUse", aviso=aviso_caido(sesion, r["motivo"], "Al ayudante se le pidió que elija él."))
        return None, r["suelta"] if r["motivo"] in ("tardo", "descansa") else ""
    return [p for p in r["piezas"] if not p.get("ajena")], ""
