"""sesiones_hijas — lo que arrancar-check.py y cerrar-check.py miden sobre las sesiones hijas (metodo 0.44.0).

SOLO LEE los datos que la app de escritorio guarda en disco (claude-code-sessions/*/*/local_*.json) y git. Nunca archiva nada:
archivar lo hace la sesión con `archive_session`, sin preguntarle a la persona. Por qué existe: un texto de arranque (REANUDAR)
que dice «ofrecer archivar estas sesiones» afirma un estado que cambia, y la persona terminaba decidiendo algo que no es suyo.
El estado real se mide acá; el REANUDAR no lo afirma.
"""
import glob
import json
import os
import re
import subprocess
import time

UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
VIEJO_DIAS = 14
FRASE_ARCHIVAR = re.compile(
    r"ofrecer\s+archivar|archivarlas?\b|siguen\s+en\s+la\s+barra\s+lateral|(?:solo|sólo)\s+con\s+el\s+s[ií]\s+de|¿(?:las\s+)?archivo", re.I)


def carpeta_sesiones():
    h = os.path.expanduser("~")
    for c in (os.environ.get("CLAUDE_SESIONES_DIR", ""), os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude-code-sessions"),
              os.path.join(h, "Library", "Application Support", "Claude", "claude-code-sessions"),
              os.path.join(h, ".config", "Claude", "claude-code-sessions")):
        if c and os.path.isdir(c):
            return c
    return None


# Campos que los programas del paquete leen de cada sesión (C326). El resto no se guarda: la app anota ahí la configuración de
# conectores y capturas de cada turno (`remoteMcpServersConfig` solo es el 97 % de 1 GB) y guardarlo entero llevaba un
# programa a ~3,3 GB de memoria. Si un programa nuevo lee otro campo, se agrega acá (hay una prueba que lo recuerda).
CAMPOS = frozenset({
    "sessionId", "cliSessionId", "title", "cwd", "originCwd", "worktreePath", "branch", "spawnedFrom", "isArchived",
    "lineageDetached", "lastActivityAt", "prs", "sideSessionReportOwed", "queuedSideSessionNotes", "steeredByRemoteClient",
    "postTurnSummary", "postTurnSummaryFor", "lastAssistantUuid"})
_TEXTO = ("sessionId", "cliSessionId", "title", "cwd", "originCwd", "worktreePath", "branch", "postTurnSummaryFor", "lastAssistantUuid")
_TIPOS = {**{k: str for k in _TEXTO}, "spawnedFrom": (dict, str), "prs": list, "queuedSideSessionNotes": list, "lastActivityAt": (int, float)}
CACHE_VERSION = 2   # 2: sin textos de la conversación (M3); una copia vieja no se lee y se reemplaza


def _recortar(d):
    """Solo los CAMPOS, y sin textos: del resumen del turno queda si existe; de los informes en cola, de qué sesión son."""
    r = {k: v for k, v in d.items() if k in CAMPOS and _bien(k, v)}
    if "postTurnSummary" in r:
        r["postTurnSummary"] = bool(r["postTurnSummary"])
    if "queuedSideSessionNotes" in r:
        notas = r["queuedSideSessionNotes"]
        r["queuedSideSessionNotes"] = [{"sessionId": n.get("sessionId")} if isinstance(n, dict) else {}
                                       for n in notas]
    return r


def _bien(campo, valor):
    """¿El dato tiene el tipo que esperan los programas? Uno dañado se descarta: no puede cortar el freno de hijas (B15)."""
    if campo == "prs":
        return isinstance(valor, list) and all(isinstance(p, dict) for p in valor)
    return campo not in _TIPOS or isinstance(valor, _TIPOS[campo])


def _archivo_cache():
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(cfg, "metodo", "cache", "sesiones-hijas.json")


def _leer_cache(ruta):
    """Las entradas guardadas, o None si no hay copia vigente (falta, está dañada o es de una versión vieja)."""
    try:
        with open(ruta, encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("v") == CACHE_VERSION and isinstance(d.get("a"), dict):
            return d["a"]
    except (OSError, ValueError, AttributeError, RecursionError):
        pass
    return None


def _sirve(hit, clave):
    """¿La entrada guardada es de este archivo y tiene forma de sesión? Si está dañada se relee el original (B15)."""
    return (isinstance(hit, list) and len(hit) == 2 and hit[0] == clave
            and isinstance(hit[1], dict) and isinstance(hit[1].get("sessionId"), str) and _recortar(hit[1]) == hit[1])


def _cerrar_permisos(ruta):
    """Deja la copia legible solo por su dueño (0600, carpeta 0700), también la que ya existía. En Windows manda la carpeta de la persona."""
    if os.name != "posix":
        return
    for camino, modo in ((os.path.dirname(ruta), 0o700), (ruta, 0o600)):
        try:
            if not os.path.islink(camino) and os.stat(camino).st_mode & 0o077:
                os.chmod(camino, modo)
        except OSError:
            pass


def _guardar_cache(ruta, datos):
    """Escritura atómica (varias sesiones pueden correr a la vez); si falla, no pasa nada: solo se pierde la caché."""
    tmp = f"{ruta}.{os.getpid()}.tmp"
    try:
        os.makedirs(os.path.dirname(ruta), mode=0o700, exist_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
            json.dump({"v": CACHE_VERSION, "a": datos}, fh, separators=(",", ":"))
        os.replace(tmp, ruta)
    except (OSError, ValueError, RecursionError):   # un dato muy anidado puede leerse bien y fallar al escribirse
        try:
            os.remove(tmp)
        except OSError:
            pass


def cargar(raiz=None, cache=None):
    """Todas las sesiones de la app (archivadas incluidas), solo con los CAMPOS que se usan. Lista vacía si no hay app.

    Se relee solo lo que cambió desde la última vez (caché por archivo: fecha + tamaño). `cache=False` la apaga; con
    CLAUDE_SESIONES_DIR puesta (pruebas o carpeta a mano) tampoco se usa, para no pisar la caché de las sesiones reales;
    `cache=<ruta>` fuerza una caché propia.
    """
    raiz = raiz or carpeta_sesiones()
    usar = cache is not False and (isinstance(cache, str) or not os.environ.get("CLAUDE_SESIONES_DIR"))
    ruta_cache = cache if isinstance(cache, str) else _archivo_cache()
    previo = _leer_cache(ruta_cache) if usar else {}
    cambio = previo is None and os.path.exists(ruta_cache)   # copia vieja o dañada: se pisa aunque no haya sesiones (M3)
    previo = previo or {}
    nuevo, ses = {}, []
    for f in glob.glob(os.path.join(raiz, "*", "*", "local_*.json")) if raiz else []:
        try:
            st = os.stat(f)
        except OSError:
            continue
        clave = [st.st_mtime_ns, st.st_size]
        hit = previo.get(f)
        if _sirve(hit, clave):
            d = hit[1]
        else:
            try:
                with open(f, encoding="utf-8") as fh:
                    d = _recortar(json.load(fh))
            except (OSError, ValueError, AttributeError, RecursionError):
                continue
            cambio = True
        if d.get("sessionId"):
            nuevo[f] = [clave, d]
            ses.append(d)
    if usar and (cambio or len(nuevo) != len(previo)):
        _guardar_cache(ruta_cache, nuevo)
    if usar:
        _cerrar_permisos(ruta_cache)
    return ses


def mi_sesion(ses):
    """La sesión actual: CLAUDE_CODE_SESSION_ID / CLAUDE_SESSION_ID; si no se sabe, None (no se adivina)."""
    por_cli = {s.get("cliSessionId"): s for s in ses}
    for var in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID"):
        v = os.environ.get(var)
        if v and v in por_cli:
            return por_cli[v]
    return None


def padre_de(s):
    sf = s.get("spawnedFrom")
    return sf.get("sessionId") if isinstance(sf, dict) else (sf if isinstance(sf, str) else None)


def pr_abierto(s):
    return any(isinstance(p, dict) and str(p.get("state", "")).upper() in ("OPEN", "DRAFT") for p in s.get("prs") or [])


def hijas_de(sid, ses, excluir=()):
    """Descendientes vivas (hijas, nietas…) de `sid`: sin detach y sin PR abierto propio. `excluir` saca a una sesión y a su rama (p. ej. la actual)."""
    out, vistos, cola = [], {sid, *excluir}, [sid]
    while cola:
        p = cola.pop(0)
        for s in ses:
            if padre_de(s) == p and s["sessionId"] not in vistos and not s.get("lineageDetached") and not s.get("isArchived") \
                    and not any(isinstance(x, dict) and str(x.get("state", "")).upper() in ("OPEN", "DRAFT") for x in s.get("prs") or []):
                vistos.add(s["sessionId"])
                out.append(s)
                cola.append(s["sessionId"])
    return out


# Caché de herramientas que no es trabajo de nadie (C127): una copia propia que solo tiene esto cuenta como limpia.
RUIDO = re.compile(r"(^|/)(\.omc|__pycache__|\.pytest_cache|node_modules)(/|$)|(^|/)\.DS_Store$")

# Qué hace la sesión SOLA con cada pendiente de una hija (C127): nada de esto es una pregunta para la persona.
ACCIONES = {
    "sin_guardar": 'SendMessage a la hija: «guardá (commit) lo tuyo, subí tu rama y avisame "listo"»; esperá a que termine su turno',
    "informe_debido": "esperá a que entregue (la app te avisa cuando termina su turno) o pedíselo con SendMessage; si tarda, ScheduleWakeup, nunca una tarea para la persona",
    "informe_sin_leer": "leé su informe (get_session) y pasá lo que sirva a PENDIENTES.md; recién ahí archivá",
}


def bloqueos_det(h, ses):
    """[(tipo, texto)]: motivos por los que NO conviene archivar `h` todavía. Se resuelven solos (ACCIONES)."""
    out = []
    dias = (time.time() * 1000 - (h.get("lastActivityAt") or time.time() * 1000)) / 86400000
    if h.get("sideSessionReportOwed") and dias <= VIEJO_DIAS:
        out.append(("informe_debido", "todavía no entregó su informe"))
    padre = next((s for s in ses if s["sessionId"] == padre_de(h)), None)
    if padre and any(n.get("sessionId") == h["sessionId"] for n in padre.get("queuedSideSessionNotes") or []):
        out.append(("informe_sin_leer", "su informe llegó pero nadie lo leyó"))
    wt = h.get("worktreePath")
    if wt and os.path.isdir(wt):
        try:
            st = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull, "-C", wt, "--no-optional-locks", "status", "--short", "-uall"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=20).stdout
        except Exception:
            st = ""
        sucios = [l for l in st.splitlines() if l.strip() and not RUIDO.search(l.strip().split(None, 1)[-1].split(" -> ")[-1].strip('"'))]
        if sucios:
            out.append(("sin_guardar", f"su copia propia tiene {len(sucios)} cambio(s) sin guardar ({wt})"))
    return out


def bloqueos_de(h, ses):
    return [t for _k, t in bloqueos_det(h, ses)]


def acciones_de(h, ses):
    """[«<qué> → <hacelo vos>»] para que la sesión resuelva sola lo que frena a `h`."""
    return [f"{t} → {ACCIONES[k]}" for k, t in bloqueos_det(h, ses)]


def pistas_archivar(s):
    """Por qué la app puede rechazar archivar `s` aunque no tenga trabajo pendiente, medido en el disco. [] = nada visible."""
    out = []
    if s.get("steeredByRemoteClient"):
        out.append("tiene un cliente remoto abierto (otra pantalla la está usando): cerrá esa ventana o esperá")
    if s.get("queuedSideSessionNotes"):
        out.append("tiene un informe en cola sin leer: leelo (get_session) y reintentá")
    return out


def clasificar(sesiones, ses):
    """(libres, retenidas): libres = sin trabajo ni informe pendiente → se archivan sin preguntar."""
    libres, ret = [], []
    for h in sesiones:
        b = bloqueos_de(h, ses)
        (ret if b else libres).append((h, b))
    return libres, ret


def reanudar_afirma_archivado(texto):
    return [m.group(0) for m in FRASE_ARCHIVAR.finditer(texto or "")]


def citadas_en(texto, ses, excluir=()):
    """Sesiones VIVAS cuyo id aparece en el texto. Las ya archivadas no se mencionan."""
    ids = set(re.findall(r"local_" + UUID, texto or ""))
    return [s for s in ses if s["sessionId"] in ids and not s.get("isArchived") and s["sessionId"] not in excluir]


ACTIVA_S = 20 * 60   # misma ventana que cierre-hijas.HIJA_ACTIVA_S


def estado(s, ahora=None):
    """'trabajando' | 'esperando' | 'terminada' — LA definición única de en qué está una sesión hija: los controles del cierre
    (cierre-mudanza, cierre-hijas, arrancar-check) la importan de acá y ninguno cuenta a su manera. Se mide solo con los datos
    que la app guarda en disco (el dict `s` de local_*.json), sin red ni git.
    - terminada: está archivada, o está quieta (ni trabajando ni esperando).
    - trabajando: NO archivada, con última actividad (`lastActivityAt`, milisegundos) de hace menos de ACTIVA_S segundos y SIN
      resumen de turno listo (`postTurnSummary` y `postTurnSummaryFor` == `lastAssistantUuid`).
    - esperando: NO archivada, NO trabajando, y con un PR abierto o un informe debido (`sideSessionReportOwed`, si no pasaron
      más de VIEJO_DIAS días: una abandonada hace semanas ya no espera a nadie).
    Prioridad: archivada > trabajando > esperando > terminada."""
    if s.get("isArchived"):
        return "terminada"
    ahora_s = time.time() if ahora is None else ahora
    act = s.get("lastActivityAt")
    if not isinstance(act, (int, float)):
        act = 0
    es_reciente = bool(act > 0 and (ahora_s * 1000 - act) < (ACTIVA_S * 1000))
    resumen_listo = bool(s.get("postTurnSummary")) and (s.get("postTurnSummaryFor") == s.get("lastAssistantUuid"))
    if es_reciente and not resumen_listo:
        return "trabajando"
    debe_informe = bool(s.get("sideSessionReportOwed")) and (act == 0 or (ahora_s * 1000 - act) <= VIEJO_DIAS * 86400000)
    if pr_abierto(s) or debe_informe:
        return "esperando"
    return "terminada"
