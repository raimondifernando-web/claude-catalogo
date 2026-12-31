#!/usr/bin/env python3
"""portero_marcha — qué hizo Claude de verdad en la charla: para no confundir «seguir algo empezado» con algo que solo se había propuesto, planeado o preguntado.

El que elige el reparto ve lo que se dijo, no lo que se hizo. Acá se mira la charla: qué acciones de trabajo hubo (editar, correr, delegar) desde que empezó el último trabajo nuevo.
Con eso: se le da el dato al que elige; si la persona aceptó algo y no hay nada empezado, es un trabajo nuevo aunque él diga que sigue; y cuando la sesión se queda un trabajo
diciendo «sigue algo a medias» o «depende de lo charlado», se comprueba.
Qué se guarda: dónde empezó el último trabajo nuevo (una posición en el archivo de la charla) y qué clase era. Nunca texto, ni nombres de archivos.

Disparador: encadenado (portero_reparto.py, al elegir y cuando la sesión da una razón para quedarse el trabajo).
Pruebas: scripts/tests/test_portero_marcha.py
"""
import contextlib
import json
import os
import re

import portero as P
import portero_freno as F

LEE = 16_000_000             # bytes de charla que se miran, desde el mensaje para atrás
MIRAN = ("explorar", "investigar", "planear", "leer", "revisar", "seguridad")         # después de uno de estos, hacer otra cosa es empezar, salvo que ya se haya cambiado algo
_ACEPTA = re.compile(r"^\W*(?:si(?=\s*(?:[,.;:!]|$)|\s+(?:dale|hac|por fa|porfa|quiero|arm|avanz|me |claro|obvio))|dale|ok|okay|okey|bueno|listo|perfecto|genial|buenisimo|de acuerdo|me (?:gusta|cierra|parece bien|sirve)|"
                     r"hace(?:lo|la|los|las)|hagamos\w*|arma(?:lo|la)|construi(?:lo|la)|avanza\w*|adelante|arranca\w*|empeza\w*|anda con|vamos con|yes|sure|go ahead|do it)(?!\w)")
_VUELVE = re.compile(r"\b(?:segui\w*|sigamos|continu\w+|termin\w+|volve\w*|volvamos|retom\w+|lo que (?:falta|queda)|el resto|keep going|continue)\b")
_CAMBIA = re.compile(r"\b(?:sed|perl)\s+-\w*i|\btee\s|(?:^|[;&|]\s*)(?:cp|mv|rm|mkdir|touch|patch|install)\s|\bgit\s+(?:commit|apply|push|merge)\b|(?<![<>=&\d-])>{1,2}\s*[\w\"'$/~.]", re.M)
_ARCHIVO = re.compile(r"[\w.\-]{1,60}\.[A-Za-z][A-Za-z0-9]{0,5}(?![\w.])")
_NO_CORRIO = re.compile(r"hook error|doesn't want to|requested permissions|permission (?:check|to use)|was (?:denied|blocked)|has been denied", re.I)


def _ruta(sesion):
    return F.ruta_pendiente(sesion, "reparto")[:-5] + ".marcha"


def largo(datos):
    """Cuánto mide la charla. 0 si todavía no empezó; None si no se pudo medir."""
    try:
        return os.path.getsize(str((datos or {}).get("transcript_path") or ""))
    except FileNotFoundError:
        return 0
    except (OSError, TypeError, ValueError):
        return None


def limpia(m):
    """La marca, venga de donde venga: {"ini", "pos", "fila", "acepta"}. None si no sirve."""
    try:
        ini, pos = max(0, int(m["ini"])), max(0, int(m["pos"]))
        return {"ini": ini if ini <= pos else 0, "pos": pos, "fila": str(m.get("fila") or "") if re.fullmatch(r"[a-z]{0,20}", str(m.get("fila") or "")) else "", "acepta": m.get("acepta") is True}
    except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
        return None


def ahora(datos, sesion, texto):
    """Al llegar un mensaje: hasta dónde va la charla, dónde empezó el último trabajo nuevo y si la persona está aceptando algo. None si la charla no se pudo medir."""
    m, pos = {}, largo(datos)
    with contextlib.suppress(OSError, ValueError, AttributeError, TypeError):
        m = dict(P.leer_json(_ruta(sesion)))
    m = {"ini": m.get("pos") or 0, "fila": m.get("fila"), "pos": pos, "acepta": acepta(texto)}
    return limpia(m) or limpia(dict(m, ini=0))           # con la marca dañada, se mira la charla entera


def empieza(sesion, m, fila):
    """Este pedido es un trabajo nuevo: lo que venga después se mide desde acá."""
    m = limpia(m)
    if m and m["pos"]:
        P.escribir_atomico(_ruta(sesion), json.dumps({"pos": m["pos"], "fila": fila or ""}))


def acepta(texto):
    """«Sí, hacelo», «dale con la primera». No si pide seguir o terminar algo: eso ya estaba empezado."""
    t = P._normalizar_local(str(texto or "")[:400])
    return bool(_ACEPTA.match(t)) and not _VUELVE.search(t)


# ---------------------------------------------------------------- lo que hay en la charla

def _archivos(nombre, ti):
    """Con qué trabaja una acción: los archivos que nombra, o el conector."""
    if nombre.startswith("mcp__"):
        return {nombre.rsplit("__", 1)[0]}
    if nombre in ("Bash", "PowerShell"):
        return set(_ARCHIVO.findall(str(ti.get("command") or "")[:20_000]))
    return {os.path.basename(str(ti.get(k) or "").replace("\\", "/"))[:60] for k in ("file_path", "notebook_path")} - {""}


def _edita(nombre, ti):
    if nombre in ("Bash", "PowerShell"):
        c = F.REDIR_NADA.sub(" ", str(ti.get("command") or "")[:20_000])
        return bool(_CAMBIA.search(c) or F.ESCRIBE_PY.search(c))
    return nombre != "ExitPlanMode"


def charla(ruta, m):
    """([(posición, "P" o "C" o "H", dato)], si quedó algo afuera, si hubo un mensaje de otra sesión o uno interrumpido, que acá no se ven). P: habló la persona. C: habló Claude. H: hizo algo, (herramienta, sus datos). None si no se puede leer."""
    import portero_reparto as R          # se cargan uno al otro
    desde = max(0, m["pos"] - LEE)
    try:
        with open(ruta, "rb") as f:
            f.seek(desde)
            crudo = f.read(m["pos"] - desde)
    except (OSError, TypeError, ValueError):
        return None
    if not crudo:
        return None
    sale, fallo, donde, faltan = [], set(), desde, False
    for i, renglon in enumerate(crudo.split(b"\n")):
        aca, donde = donde, donde + len(renglon) + 1
        if (desde and not i) or not (b'"user"' in renglon or b'"assistant"' in renglon or b'"queued_command"' in renglon):
            continue
        faltan = faltan or b"<cross-session-message" in renglon or b"[Request interrupted" in renglon
        with contextlib.suppress(ValueError, AttributeError, TypeError, KeyError):
            x = json.loads(renglon.decode("utf-8", "replace"))
            if x.get("isMeta") or x.get("isSidechain") or x.get("isCompactSummary"):
                continue
            a = x.get("attachment")
            if isinstance(a, dict):
                x = {"type": "user", "message": {"content": a.get("prompt")}} if a.get("type") == "queued_command" and a.get("commandMode") == "prompt" else {}
            c = (x.get("message") or {}).get("content")
            partes = [{"type": "text", "text": c}] if isinstance(c, str) else [b for b in c or [] if isinstance(b, dict)]
            for b in partes:
                if b.get("type") == "text":
                    t = P.quitar_etiquetas(str(b.get("text") or "")).strip()
                    if t and not t.startswith("[Request interrupted"):
                        sale.append((aca, "P" if x["type"] == "user" else "C", t))
                elif b.get("type") == "tool_use" and x["type"] == "assistant":
                    n, ti = str(b.get("name")), b.get("input") if isinstance(b.get("input"), dict) else {}
                    if n != "ExitPlanMode" and (F.es_trabajo(n, ti) or R.delega(n, ti)):
                        sale.append((aca, "H", (n, ti, b.get("id"))))
                elif b.get("type") == "tool_result" and b.get("is_error") and _NO_CORRIO.search(json.dumps(b.get("content"))[:4000]):
                    fallo.add(b.get("tool_use_id"))
    sale = [x for x in sale if not (x[1] == "H" and x[2][2] and x[2][2] in fallo)]          # lo que se frenó o se negó no se hizo
    while sale and sale[-1][1] == "P":
        sale.pop()                       # el mensaje de ahora, si ya se escribió
    return sale, desde > m["ini"], faltan


def mirar(ruta, m):
    """Lo que hizo en la charla, contado. None si no se puede saber."""
    m = limpia(m)
    leido = charla(ruta, m) if m and ruta else None
    if not leido:
        return None
    sale, cortada, faltan = leido
    ultimo = max([i for i, x in enumerate(sale) if x[1] == "P"] or [-1])
    hechos = lambda xs: [(n, ti) for _, q, (n, ti, *_) in [x for x in xs if x[1] == "H"]]
    este = [x for x in sale if x[0] >= m["ini"]]
    return {"cortada": cortada, "trabajo": hechos(este), "turno": hechos(sale[ultimo + 1:]), "antes": hechos(sale[:ultimo + 1]), "dijo": [t for _, q, t in este if q == "P"], "hablo": bool(sale), "faltan": faltan}


def empezado(h, fila_antes, fila):
    """¿Ya había algo hecho de este trabajo? None si no se sabe. Después de mirar o planear, hacer es empezar, salvo que ya se haya cambiado algo."""
    if h is None:
        return None
    solo_cambios = fila_antes in MIRAN and fila != fila_antes
    if any(_edita(n, ti) or not solo_cambios for n, ti in h["trabajo"]):
        return True
    return None if h["cortada"] else False


def dato(h):
    """Un renglón para el que elige: lo que se hizo, que en la charla que ve no figura."""
    if h is None:
        return ""

    def cuenta(xs):
        nombres = sorted({a for n, ti in xs if n in ("Edit", "Write", "MultiEdit", "NotebookEdit") for a in _archivos(n, ti) if P.seguro(a)})[:5]          # de un comando, nada: puede traer un correo o una clave
        return "%d acciones%s" % (len(xs), " (%s)" % ", ".join(nombres) if nombres else "")
    return "Lo que Claude hizo de verdad, contado en la charla. En su último turno: %s. Antes: %s." % (
        cuenta(h["turno"]) if h["turno"] else "nada, solo habló o leyó", cuenta(h["antes"]) if h["antes"] else "nada")


# ---------------------------------------------------------------- cuando la sesión da una razón para quedárselo

def _palabras(t):
    return set(re.findall(r"[a-z0-9]{5,}", P._normalizar_local(t[:4000])))


def respalda(dijo, ruta, m, nombre, ti, pedido=""):
    """¿La charla sostiene «sigue algo a medias» o «depende de lo charlado»? True: se ve que sí. False: no había nada hecho, o nada dicho. «duda»: se leyó y no alcanza para saberlo.
    None: no se puede saber y preguntar no ayuda (no se lee, o lo anterior lo hizo un ayudante y su trabajo no está en esta charla)."""
    import portero_reparto as R
    m, pedido = limpia(m), P._normalizar_local(P.quitar_etiquetas(pedido, None)).strip()
    nada = "duda" if not pedido or _VUELVE.search(pedido) else False          # «seguí con aquello», o un pedido que no se lee: puede venir de otra charla, no se acusa
    if m and not m["pos"] and os.path.isfile(ruta):
        return nada                      # era el primer mensaje
    h = mirar(ruta, m)
    if h is None:
        return None
    if dijo == "sigue-a-medias":
        if _archivos(nombre, ti) & {a for n, x in h["trabajo"] for a in _archivos(n, x)}:
            return True
        if not h["trabajo"] and not h["antes"] and not h["turno"]:
            return None if h["cortada"] else "duda" if h["faltan"] else nada
        return None if h["trabajo"] and h["turno"] and R.delega(*h["turno"][-1]) else "duda"
    if not h["hablo"]:
        return None if h["cortada"] else "duda" if h["faltan"] else nada
    tema = set() if m["acepta"] else _palabras(pedido)
    return len([t for t in h["dijo"] if not P.es_confirmacion(t) and not P.es_charla(t) and (len(tema) < 3 or tema & _palabras(t))]) >= 2 or "duda"
