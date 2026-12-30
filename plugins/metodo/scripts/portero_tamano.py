#!/usr/bin/env python3
"""portero_tamano — «chico» no es para siempre: mientras se trabaja se cuentan los pasos, y si resultó más grande se vuelve a elegir con qué se sigue.

El tamaño lo dice al empezar un modelo que todavía no vio el trabajo, y a veces se equivoca. Acá se cuentan los pasos de verdad (cada herramienta que usó Claude, según la
charla), sin consultar a nadie. Al cruzar el límite se frena UNA vez: se pide delegar lo que falta, con qué quedó hecho, qué falta y qué archivos. Si solo falta la última
prueba o el informe se repite la acción y se termina. Si ya corre con el modelo que corresponde a ese tamaño, no se frena.
Con qué se sigue lo decidió el radar al empezar («crece», en portero_reparto): acá no se elige ningún modelo.
Se mira: lo que se queda la sesión por chico o por seguir algo, y los ayudantes que salieron de un reparto.
Qué se guarda: tamaño previsto, pasos y qué pasó (elegidor.jsonl). Nunca texto del pedido ni de la charla.

Disparador: encadenado (portero_freno.py antes de cada acción y al cerrar; portero.py cuando arranca un ayudante; portero_reparto.py cuando empieza el trabajo).
Pruebas: scripts/tests/test_portero_tamano.py
"""
import contextlib
import glob
import json
import os
import re
import time

import portero as P
import portero_freno as F

# Pasos a partir de los que se vuelve a mirar. Salen de contar trabajos reales: 31 chicos (3 de cada 4, hasta 15) y ayudantes de tres días (9 de cada 10 de Sonnet, hasta 37;
# ninguno de Haiku pasó de 16). «sigue» es un supuesto: no había ninguno anotado. Revisarlos con `portero_control.py uso`. Opus y Fable no tienen límite: no hay a quién pasarlo.
LIMITES = {"chico": 15, "sigue": 20, "haiku": 15, "sonnet": 40}
UN_BOCADO = 16_000_000       # bytes nuevos de charla que se leen por acción; el resto, en la que sigue
ABANDONADO = 6 * 3600        # un ayudante que se cortó sin avisar no deja su cuenta abierta para siempre
# La última prueba o guardar lo hecho: no es momento de pasarle el trabajo a otro.
_TERMINA = re.compile(r"(?i)(?:^|[;&|(\s/])(?:pytest|unittest|jest|vitest|tox|ctest|verificar[\w-]*|(?:npm|pnpm|yarn|make|cargo|go|swift|gradle|mvn) (?:run )?test\w*|tests?[\w/.-]*\.(?:sh|py)|git (?:add|commit|push|diff|status))\b")


def _ruta(sesion, cual=""):
    return F.ruta_pendiente(sesion, "tamano" + ("." + cual if cual else ""))


def _leer(ruta):
    try:
        st = P.leer_json(ruta)
        c = st.get("crece") if isinstance(st.get("crece"), dict) else {}
        r = _r().ruteo_limpio(c.get("ruteo"))
        return {"previsto": st["previsto"] if st["previsto"] in ("chico", "sigue", "normal") else "normal", "fila": st.get("fila") if st.get("fila") in _r().FILAS else "",
                "tipo": st["tipo"] if P.seguro(st.get("tipo")) else "", "pos": max(0, int(st["pos"])), "n": max(0, int(st["n"])), "ts": float(st["ts"]),
                "modelo": st["modelo"] if st.get("modelo") in ("haiku", "sonnet", "opus", "fable") else "", "frenado": float(st.get("frenado") or 0), "dicho": st.get("dicho") is True, "volvio": st.get("volvio") is True,
                "corresponde": st.get("corresponde") is True, "crece": {"quien": c["quien"] if P.seguro(c.get("quien")) else "", "ruteo": r} if r else None}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _r():
    import portero_reparto as R          # se cargan uno al otro: recién cuando hace falta
    return R


def _guardar(ruta, st):
    P.escribir_atomico(ruta, json.dumps(st, ensure_ascii=False))


def _sacar(ruta):
    with contextlib.suppress(OSError):
        P.insistir(lambda: os.unlink(ruta))


def _largo(ruta):
    with contextlib.suppress(OSError, TypeError, ValueError):
        return os.path.getsize(ruta)
    return 0


def _charla(datos, quien=""):
    """El archivo de la charla de la sesión, o el del ayudante."""
    ruta = str(datos.get("transcript_path") or "")
    if not quien:
        return ruta
    if not ruta or not re.fullmatch(r"[\w-]{1,80}", quien):
        return ""
    suya = str(datos.get("agent_transcript_path") or "")
    return suya if suya and os.path.isfile(suya) else os.path.join(ruta[:-6] if ruta.endswith(".jsonl") else ruta, "subagents", "agent-%s.jsonl" % quien)


def contar(ruta, st, de_ayudante=False):
    """Suma a `st` los pasos nuevos desde donde se había quedado. Lee solo lo agregado; un renglón a medio escribir queda para la próxima."""
    try:
        with open(ruta, "rb") as f:
            f.seek(st["pos"])
            crudo = f.read(UN_BOCADO)
    except (OSError, TypeError, ValueError):
        return st
    hasta = crudo.rfind(b"\n") + 1
    if not hasta and len(crudo) == UN_BOCADO:
        hasta = len(crudo)               # un renglón más grande que el bocado: es un pegado, no un paso
    for renglon in crudo[:hasta].split(b"\n"):
        if b'"assistant"' not in renglon:
            continue
        with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
            x = json.loads(renglon.decode("utf-8", "replace"))
            if x.get("type") != "assistant" or (x.get("isSidechain") and not de_ayudante):
                continue
            m = x["message"]
            fam = re.match(r"claude-([a-z]{3,10})-", str(m.get("model")))
            if fam and fam.group(1) in ("haiku", "sonnet", "opus", "fable"):
                st["modelo"] = fam.group(1)
            st["n"] += sum(1 for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_use") if isinstance(m.get("content"), list) else 0
    st["pos"] += hasta
    return st


def anotar(datos, sesion, st, que):
    r = (st.get("crece") or {}).get("ruteo") or {}
    F.anotar(sesion, datos, "tamano", motivo=que, previsto=st["previsto"], pasos=st["n"], fila=st["fila"], modelo=st["modelo"], sigue_con=r.get("modelo") if que in ("se-cambio", "siguio-igual", "cortado") else "")


# ---------------------------------------------------------------- cuándo empieza a contarse

def empieza_la_sesion(datos, sesion, d, previsto):
    """La sesión se queda el trabajo porque es chico o porque sigue algo."""
    _guardar(_ruta(sesion), {"previsto": previsto, "fila": d.get("fila") or "", "crece": d.get("crece"), "pos": _largo(str(datos.get("transcript_path") or "")), "n": 0, "ts": time.time()})


def sale_un_ayudante(sesion, d, tipo):
    """Se está por abrir el ayudante: cuando arranque, `nace` le pone nombre a esta cuenta."""
    if d.get("crece"):
        _guardar(_ruta(sesion, "nace%d" % time.time_ns()), {"previsto": "chico" if d.get("simple") else "normal", "fila": d.get("fila") or "", "tipo": tipo, "crece": d["crece"], "pos": 0, "n": 0, "ts": time.time()})


def nace(datos, sesion):
    """SubagentStart: es el del trabajo repartido si es de ese tipo. Uno solo se lleva la cuenta."""
    quien, tipo = str(datos.get("agent_id") or ""), str(datos.get("agent_type") or "")
    if not re.fullmatch(r"[\w-]{1,80}", quien):
        return
    for ruta in sorted(glob.glob(glob.escape(_ruta(sesion, "nace")[:-5]) + "*.json")):
        st = _leer(ruta)
        if st and st["tipo"] and tipo in (st["tipo"], st["tipo"].split(":")[-1]):
            with contextlib.suppress(OSError):
                os.replace(ruta, _ruta(sesion, quien))
                return


# ---------------------------------------------------------------- antes de cada acción

def mirar(datos, sesion, nombre, ti, quien, frenada):
    """True si esta acción queda frenada. Como mucho un freno por trabajo; si no se puede anotar, no se frena."""
    if quien:
        return _mirar_ayudante(datos, sesion, nombre, ti, quien, frenada)
    como = _r().delega(nombre, ti)
    if not frenada:
        _tras_un_corte(datos, sesion, nombre, ti, como)
    ruta = _ruta(sesion)
    st = _leer(ruta)
    if not st or frenada:
        return frenada
    contar(_charla(datos), st)
    if como:                             # se lo pasó a otro: hasta acá llegó lo que hizo la sesión
        _sacar(ruta)
        anotar(datos, sesion, st, "se-cambio" if st["frenado"] else "como-se-dijo" if st["n"] < LIMITES[st["previsto"]] else "se-paso-solo")
        if st["frenado"]:
            F.salida("PreToolUse", aviso=_quien_sigue(como, nombre, ti))
        return False
    if not F.es_trabajo(nombre, ti):
        _guardar(ruta, st)
        return False
    if st["frenado"]:
        if time.time() - st["frenado"] <= F.JUNTAS:
            return F.negar(_pedido(st, "sesion"))         # salió junto con la que se frenó
        if not st["dicho"]:
            F.salida("PreToolUse", aviso="Resultó más grande de lo previsto (%d pasos) y lo sigue %s." % (st["n"], _r()._la_sesion(_r().de_la_sesion(datos))))
        _guardar(ruta, dict(st, dicho=True))
        return False
    return _cruzo(datos, ruta, st, LIMITES[st["previsto"]], _r().de_la_sesion(datos)[0], nombre, ti, "sesion")


def _cruzo(datos, ruta, st, limite, modelo, nombre, ti, de_quien):
    r = (st["crece"] or {}).get("ruteo")
    if st["n"] < limite or st["corresponde"] or not r or not modelo or _termina(nombre, ti):       # sin saber con qué modelo corre no se lo frena
        _guardar(ruta, st)
        return False
    if modelo == r["modelo"]:
        _guardar(ruta, dict(st, corresponde=True))
        return False
    _guardar(ruta, dict(st, frenado=time.time()))
    return F.negar(_pedido(st, de_quien))


def _termina(nombre, ti):
    return nombre in ("Bash", "PowerShell") and bool(_TERMINA.search(str(ti.get("command") or "")[:20_000]))


def _receta(st):
    r, quien = st["crece"]["ruteo"], st["crece"]["quien"] or st["tipo"] or "general-purpose"
    return "Agent con subagent_type %s, model %s, effort %s (si la herramienta lo acepta) y esta línea copiada en el encargo: «%s»" % (quien, r["modelo"], r["esfuerzo"], r["linea"])


def _pedido(st, de_quien):
    if de_quien == "ayudante":
        return ("Este trabajo resultó más grande de lo previsto: van %d pasos. No lo sigas vos. Terminá acá y devolvé un informe que empiece con este renglón: «Falta terminar. Lo que falta se abre con %s». "
                "Después, qué quedó hecho, qué falta y qué archivos tocaste. Si solo falta la última prueba o el informe, repetí esta acción y terminalo. Este aviso no vuelve a aparecer.") % (st["n"], _receta(st))
    return ("Esto resultó más grande de lo previsto: van %d pasos y se había tomado como %s. Lo que falta se delega: %s. En el encargo va qué quedó hecho, qué falta y qué archivos se tocaron, "
            "para que no lo haga de nuevo. Si solo falta la última prueba o el informe, se repite esta misma acción y se termina acá. Este aviso no vuelve a aparecer.") % (
        st["n"], "algo chico" if st["previsto"] == "chico" else "seguir algo empezado", _receta(st))


def _quien_sigue(como, nombre, ti):
    R = _r()
    if como != "ayudante" or nombre == "Workflow":
        return "Resultó más grande de lo previsto: sigue en %s." % ("otra sesión" if como == "sesion" else "otra IA" if como == "otra-ia" else "un flujo de varios ayudantes")
    tipo, modelo, esfuerzo = str(ti.get("subagent_type") or "general-purpose"), str(ti.get("model") or "").lower(), str(ti.get("effort") or "")
    fam = next((x for x in ("haiku", "sonnet", "opus", "fable") if x in modelo), "")
    quien = "un ayudante general" if tipo.lower() in R.GENERICOS else "el ayudante " + tipo.split(":")[-1] if P.seguro(tipo) else "otro ayudante"
    return "Resultó más grande de lo previsto: sigue %s%s." % (quien, " con %s" % R._con_que("Claude Code", fam, esfuerzo) if fam else ", con el modelo de su ficha")


# ---------------------------------------------------------------- los ayudantes

def _mirar_ayudante(datos, sesion, nombre, ti, quien, frenada):
    ruta = _ruta(sesion, quien)
    st = _leer(ruta)
    if not st or frenada:
        return frenada
    contar(_charla(datos, quien), st, True)
    if st["modelo"] in ("opus", "fable"):
        _sacar(ruta)                     # no tiene límite: no se le agrega ni un instante más por acción
        return False
    if not F.es_trabajo(nombre, ti):
        _guardar(ruta, st)
        return False
    if st["frenado"]:
        if time.time() - st["frenado"] <= F.JUNTAS:
            return F.negar(_pedido(st, "ayudante"))
        _guardar(ruta, st)
        return False
    freno = _cruzo(datos, ruta, st, LIMITES.get(st["modelo"], LIMITES["sonnet"]), st["modelo"], nombre, ti, "ayudante")
    if freno:
        _guardar(_ruta(sesion, "corte"), st)
    return freno


def _tras_un_corte(datos, sesion, nombre, ti, como):
    """Un ayudante llegó al límite y volvió: con lo primero que haga la sesión se sabe quién sigue, y la persona lo ve."""
    ruta = _ruta(sesion, "corte")
    st = _leer(ruta)
    if not st or not st["volvio"] or not (como or F.es_trabajo(nombre, ti)):
        return
    _sacar(ruta)
    anotar(datos, sesion, st, "se-cambio" if como else "siguio-igual")
    F.salida("PreToolUse", aviso=_quien_sigue(como, nombre, ti) if como else "Resultó más grande de lo previsto para el ayudante (%d pasos) y lo sigue %s." % (st["n"], _r()._la_sesion(_r().de_la_sesion(datos))))


# ---------------------------------------------------------------- al terminar

def al_cerrar(datos, sesion, quien="", sigue=False, otro_pedido=False):
    """Terminó: se anota el tamaño real. `sigue`: Claude está preguntando algo y el trabajo continúa cuando le contesten. `otro_pedido`: un corte de antes ya no se cuenta en este."""
    if otro_pedido:
        _sacar(_ruta(sesion, "corte"))
    ruta = _ruta(sesion, quien)
    st = _leer(ruta)
    if quien:
        _sacar(ruta)
        if st:
            contar(_charla(datos, quien), st, True)
            corte = _leer(_ruta(sesion, "corte")) if st["frenado"] else None
            if corte:
                _guardar(_ruta(sesion, "corte"), dict(corte, volvio=True, n=st["n"]))
            anotar(datos, sesion, st, "cortado" if corte else "ya-corresponde" if st["corresponde"] else "como-se-dijo")
        return
    for r in glob.glob(glob.escape(_ruta(sesion, "nace")[:-5]) + "*.json"):
        _sacar(r)                        # no llegó a arrancar
    for r in glob.glob(glob.escape(_ruta(sesion)[:-5]) + ".*.json"):
        if time.time() - _edad(r) > ABANDONADO:
            _sacar(r)
    if not st:
        return
    contar(_charla(datos), st)
    if sigue:
        return _guardar(ruta, st)
    _sacar(ruta)
    if not st["modelo"]:
        st["modelo"] = _r().de_la_sesion(datos)[0]
    anotar(datos, sesion, st, "siguio-igual" if st["frenado"] else "ya-corresponde" if st["corresponde"] else "como-se-dijo" if st["n"] < LIMITES[st["previsto"]] else "se-paso-sin-freno")


def _edad(ruta):
    with contextlib.suppress(OSError):
        return os.path.getmtime(ruta)
    return time.time()
