#!/usr/bin/env python3
"""portero_control — una vez por semana mira si se sigue eligiendo y abriendo la pieza correcta, y avisa si baja del 80 %.

Cuatro medidas, ninguna abre sesiones enteras:
  elegir   le pasa al elegidor los pedidos de ejemplo de portero-pedidos.json y mira si elige una de las que sirven: una consulta corta por pedido.
           Cuenta solo los pedidos para los que hay una instalada.
  abrir    de lo que pasó de verdad en las sesiones de los últimos 7 días (elegidor.jsonl): de las elegidas, cuántas se abrieron. No gasta nada.
           Mira si el freno anduvo, nunca cuánto se usó cada pieza.
  reparto  lo mismo con el ayudante y con la clase de trabajo (portero_reparto.py): 12 pedidos de portero-pedidos-reparto.json. Y de las sesiones,
           sin gastar: de los trabajos nuevos de la semana, cuántos hizo el ayudante elegido, cuántos otro y cuántos la sesión sin dar un motivo. Seguir algo
           a medias no es un trabajo nuevo; lo que la sesión hizo con un motivo se cuenta aparte. Avisa si el elegido hizo menos de la mitad.
  nuevas   de lo instalado hace poco, lo que Claude no encuentra cuando hace falta (lo midió portero_cobertura.py). No gasta nada.
Cuánto gasta: unas 32 consultas cortas del plan de la persona. Nace PRENDIDO: se apaga creando el archivo
<config de Claude>/state/portero/control-semanal-apagado y se prende borrándolo. Avisa como mucho una vez por día,
en la pantalla de la persona. Si no pudo medir no avisa: prueba de nuevo al día siguiente.

  portero_control.py ver       el último resultado (por defecto)
  portero_control.py correr    lo corre ahora
  portero_control.py uso [<días>]   de los trabajos de verdad (7 días si no se dice): cuántos se hicieron con lo elegido, cuántos por una excepción válida, cuántos sin
                               razón, y por qué no salió otra IA. Sale del registro: no consulta a nadie y no gasta nada
  portero_control.py medir [<archivo> …] [<cuántos>]   la medida completa, con las dos elecciones a la vez y en las condiciones de una sesión; gasta dos
                               consultas por pedido (una si trae charla previa: ahí se mide si distingue seguir de empezar; o si dice «puede»: ahí se mide quién va y si
                               puede hacerlo, y el detalle de cada caso queda en state/portero/medida-casos.json) y no toca el último resultado
  portero_control.py auto      lo que llama el hook: salvo que esté apagado, avisa si el último dio mal y lo lanza suelto si pasaron 7 días

Disparador: automático (SessionStart → `auto`), salvo que esté apagado; a pedido con `correr`.
Pruebas: scripts/tests/test_portero_control.py
"""
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import portero as P                 # noqa: E402
import portero_cobertura as C       # noqa: E402
import portero_elegir as E          # noqa: E402
import portero_reparto as R         # noqa: E402
import portero_suelta as S          # noqa: E402

PISO = 0.80
PISO_SEGUIDO = 0.50      # cuánto de lo elegido se usa de verdad: a veces conviene que lo haga la sesión. Provisorio: se ajusta con las primeras semanas
CADA = 7 * 86400
MINIMO_REAL = 10         # lo mismo para lo que pasó en las sesiones
MINIMO = 5               # con menos pedidos que se puedan medir, el porcentaje no dice nada
PEDIDOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portero-pedidos.json")
PEDIDOS_REPARTO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portero-pedidos-reparto.json")
RESULTADO = os.path.join(P.ESTADO, "control.json")
APAGADO = os.path.join(P.ESTADO, "control-semanal-apagado")
MARCA = os.path.join(P.ESTADO, "control-corriendo")


def corto(n):
    return str(n).split(":")[-1]


def medibles(pedidos, piezas):
    hay = {corto(n) for n in piezas}
    return [p for p in pedidos if hay & set(p["sirven"])]


def uso_real(desde):
    """(abiertas, sin abrir) de las elegidas en las sesiones desde esa fecha. Las que se saltearon con una razón aprobada no cuentan."""
    bien = mal = 0
    try:
        with open(os.path.join(P.ESTADO, "elegidor.jsonl"), encoding="utf-8", errors="replace") as f:
            for r in f:
                try:
                    d = json.loads(r)
                    if d["fecha"] < desde:
                        continue
                    n = len(d["piezas"])
                    bien += n if d["evento"] in ("abierta", "delegada") else 0
                    mal += n if d["evento"] in ("salteada", "no-se-pudo") else 0
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return bien, mal


def trabajos_reales(desde):
    """De los trabajos nuevos repartidos desde esa fecha, con qué se hicieron. «ayudante»: [los que hizo el elegido, esos más los que hizo otro más los que hizo
    la sesión sin motivo]. «con_motivo»: los que hizo la sesión y dijo por qué, por clase. «siguen»: los que no eran un trabajo nuevo. «no_contesto»: turnos que
    terminaron sin exigir el ayudante porque el reparto no había contestado. Modelo y esfuerzo: [bien, medidos].
    Lo que no se pudo saber queda afuera: nunca cuenta como bien."""
    d = {"trabajos": 0, "delegados": 0, "ayudante": [0, 0], "otro": 0, "general": 0, "sin_motivo": 0, "con_motivo": {}, "siguen": 0, "no_contesto": 0, "modelo": [0, 0], "esfuerzo": [0, 0]}
    with contextlib.suppress(OSError), open(os.path.join(P.ESTADO, "elegidor.jsonl"), encoding="utf-8", errors="replace") as f:
        for r in f:
            with contextlib.suppress(ValueError, KeyError, TypeError):
                x = json.loads(r)
                if x["fecha"] < desde or x["evento"] not in ("reparto", "reparto-delegado", "reparto-en-sesion", "ayudante-no-va"):
                    continue
                motivo = str(x.get("motivo") or "")
                if x["evento"] == "ayudante-no-va":
                    d["no_contesto"] += motivo == "no-contesto"
                    continue
                if x["evento"] == "reparto":
                    d["siguen"] += motivo == "sigue-a-medias"
                    continue
                if motivo == "sin-confirmar" or (x["evento"] == "reparto-en-sesion" and motivo != "sin-motivo" and motivo not in R.VALIDOS):
                    continue             # no se sabe cómo terminó, o es de antes de la 0.99.4 y no trae clase: ni a favor ni en contra
                d["trabajos"] += 1
                otra_ia = motivo == "otra-ia" and str(x.get("ruteo") or "").split("/")[0] in R.OTRAS
                hubo = bool(x.get("quien")) or otra_ia           # si nadie era del oficio no hay elegido con quien comparar
                if x["evento"] == "reparto-delegado":
                    d["delegados"] += 1
                    bien = hubo and (motivo == "el-elegido" or otra_ia)
                    d["ayudante"][0] += bien
                    d["ayudante"][1] += hubo
                    d["otro" if hubo else "general"] += not bien
                elif motivo == "sin-motivo":
                    d["sin_motivo"] += 1
                    d["ayudante"][1] += hubo
                else:
                    d["con_motivo"][motivo] = d["con_motivo"].get(motivo, 0) + 1
                for k in ("modelo", "esfuerzo") if motivo not in R.VALIDOS else ():         # con una excepción válida no había que usar lo elegido
                    v = x.get("con_" + k)
                    d[k][0] += v == "si"
                    d[k][1] += v in ("si", "no")
    return d


def _renglones():
    """El registro, con la parte que ya se corrió al archivo anterior."""
    for n in ("elegidor.jsonl.1", "elegidor.jsonl"):
        with contextlib.suppress(OSError), open(os.path.join(P.ESTADO, n), encoding="utf-8", errors="replace") as f:
            yield from f


CRECIO = {"se-cambio": "siguieron con otro ayudante o modelo", "siguio-igual": "los siguió el mismo, sin decir que faltara algo", "sin-terminar": "quedaron sin terminar y no se sabe quién los siguió", "ya-corresponde": "ya corrían con el modelo que correspondía",
          "se-paso-solo": "se delegaron sin que hiciera falta avisar", "se-paso-sin-freno": "terminaron sin aviso, porque no se supo con qué seguir o solo faltaba la última prueba"}


def _modelo(x):
    x = str(x or "")
    return x.capitalize() if x in ("haiku", "sonnet", "opus", "fable") else x if x in R.OTRAS else "sin dato"


def uso(dias=7):
    """De cada trabajo repartido, cómo terminó. Lo anterior a la 0.99.8 no trae el modelo de la sesión: se cuenta aparte y no se opina."""
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat(timespec="seconds")
    d, porque, sin_otras, ias, viejos = {"bien": 0, "otra": 0, "sin": 0, "duda": 0, "nose": 0}, {}, {}, {}, 0
    elegidos, hechos, tamanos = {}, {}, {"trabajos": 0, "crecieron": 0}
    aparte, hechos_aparte, quedo, corregidos, sesiones = {"sigue-a-medias": 0, "chico": 0}, {}, {}, 0, {"bien": 0, "luego": 0, "aparte": 0, "aparte_bien": 0}
    suma = lambda c, k, n=1: c.update({k: c.get(k, 0) + n})
    como_salio = lambda x: "otra" if "no" in (x.get("con_ayudante"), x.get("con_modelo")) else "bien" if x.get("con_modelo") == "si" else "nose"
    for r in _renglones():
        with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
            x = json.loads(r)
            if x["fecha"] < desde or x["evento"] not in ("reparto", "reparto-delegado", "reparto-en-sesion", "reparto-despues", "tamano"):
                continue
            motivo = str(x.get("motivo") or "")
            if x["evento"] == "tamano":
                if x.get("previsto") in ("chico", "sigue") and motivo != "cortado":        # el cortado se cuenta cuando se sabe quién siguió
                    tamanos["trabajos"] += 1
                    if motivo in CRECIO:
                        tamanos["crecieron"] += 1
                        suma(tamanos, motivo)
                continue
            if x.get("medida") != 2:
                viejos += x["evento"] != "reparto" or motivo in ("chico", "sigue-a-medias")
                continue
            if x["evento"] == "reparto":
                quedo.pop(x.get("sesion"), None)
                corregidos += x.get("corregido") is True and motivo not in aparte
                if x.get("ruteo"):
                    ia = str(x["ruteo"]).split("/")[0]
                    if ia in ("Claude Code",) + R.OTRAS:
                        ias[ia] = ias.get(ia, 0) + 1
                        suma(elegidos, _modelo(str(x["ruteo"]).split("/")[1] if ia == "Claude Code" else ia))
                    for k in [k for k in R.SIN_OTRAS if k in (x.get("sin_otras") or [])]:
                        sin_otras[k] = sin_otras.get(k, 0) + 1
                if motivo in aparte:
                    aparte[motivo] += 1
                    suma(hechos_aparte, _modelo(x.get("modelo_sesion")))
            elif x["evento"] == "reparto-en-sesion":
                suma(hechos, _modelo(x.get("modelo_sesion")))
                donde = (porque, motivo) if motivo in R.VALIDOS else (d, "duda" if motivo == "no-comprobado" else "sin")
                suma(*donde)
                quedo[x.get("sesion")] = donde + (_modelo(x.get("modelo_sesion")),)
            elif x["evento"] == "reparto-despues" and x.get("clase") != "nuevo":          # seguía algo o era chico, y al final se lo pasó a otra sesión
                sesiones["aparte"] += 1
                sesiones["aparte_bien"] += x.get("con_modelo") == "si"
            elif x["evento"] == "reparto-despues":
                antes = quedo.pop(x.get("sesion"), None)
                if antes:                # figuraba como hecho por la sesión: se cuenta una sola vez, donde terminó
                    suma(antes[0], antes[1], -1)
                    suma(hechos, antes[2], -1)
                    suma(hechos, _modelo(x.get("con")))
                    d[como_salio(x)] += 1
                    sesiones["luego"] += como_salio(x) == "bien"
            else:
                suma(hechos, _modelo(x.get("con")))
                d[como_salio(x)] += 1
                sesiones["bien"] += motivo == "sesion" and como_salio(x) == "bien"
    porque, hechos = {k: n for k, n in porque.items() if n > 0}, {k: n for k, n in hechos.items() if n > 0}
    validas, criollo = sum(porque.values()), R.PORQUE
    orden = lambda c: sorted(c.items(), key=lambda x: (-x[1], x[0]))
    total = sum(d.values()) + validas
    fuera = sum(aparte.values())
    if not total and not fuera:
        return "Uso real de los últimos %d días: ningún trabajo para contar todavía%s." % (dias, " (%d son de una versión que no anotaba el modelo de la sesión)" % viejos if viejos else "")
    return "\n".join(x for x in (
        "Uso real de los últimos %d días. Trabajos nuevos: %d. Salieron con lo elegido: %d." % (dias, total, d["bien"]),
        "- %d con lo elegido (ayudante y modelo)%s%s" % (d["bien"], ", %d en otra sesión" % sesiones["bien"] if sesiones["bien"] else "",
            ", %d porque después se abrió otra sesión con el modelo elegido" % sesiones["luego"] if sesiones["luego"] else ""),
        "- %d los hizo la sesión por una excepción válida%s" % (validas, ": " + ", ".join("%d %s" % (n, criollo[k]) for k, n in orden(porque)) if porque else ""),
        "- %d los hizo la sesión sin una razón válida" % d["sin"],
        "- %d los hizo la sesión y no se pudo comprobar si correspondía" % d["duda"] if d["duda"] else "",
        "- %d salieron con otro ayudante o modelo que el elegido" % d["otra"],
        "- %d salieron, pero no se sabe con qué modelo" % d["nose"] if d["nose"] else "",
        "%d veces el elegidor dijo que seguía algo y en la charla no había nada empezado: se tomó como nuevo." % corregidos if corregidos else "",
        "Aparte, %d que no había que mandar a otro: %d seguían algo empezado y %d eran de uno o dos pasos%s%s." % (fuera, aparte["sigue-a-medias"], aparte["chico"],
            ". Con qué modelo: " + ", ".join("%s %d" % (k, n) for k, n in orden(hechos_aparte)), "; en %d después se abrió otra sesión, %d con el modelo que correspondía" % (sesiones["aparte"], sesiones["aparte_bien"]) if sesiones["aparte"] else "") if fuera else "",
        "Modelo elegido: %s." % ", ".join("%s %d" % (k, n) for k, n in orden(elegidos)) if elegidos else "",
        "Modelo con que se hizo lo nuevo: %s." % ", ".join("%s %d" % (k, n) for k, n in orden(hechos)) if hechos else "",
        "De %d que empezaron como algo chico o seguir algo empezado, %d resultaron más grandes%s." % (tamanos["trabajos"], tamanos["crecieron"], ": " + ", ".join(
            "%d %s" % (tamanos[k], v) for k, v in CRECIO.items() if tamanos.get(k)) if tamanos["crecieron"] else "") if tamanos["trabajos"] else "",
        "IA elegida: %s." % ", ".join("%s %d" % (k, n) for k, n in orden(ias)) if ias else "",
        "Por qué no salió otra IA (puede haber más de una causa por trabajo): %s." % ", ".join("%s %d" % (k, n) for k, n in orden(sin_otras)) if sin_otras else "",
        "Aparte, %d trabajos de una versión que no anotaba el modelo de la sesión: no se cuentan." % viejos if viejos else "") if x)


def sin_respuesta(desde):
    """De los pedidos consultados desde esa fecha: a tiempo, resueltos en la segunda oportunidad, o nunca (ahí eligió la sesión)."""
    como, abiertos = [], {}              # el segundo intento lleva la marca del primero y contesta a uno que había quedado sin respuesta
    with contextlib.suppress(OSError), open(os.path.join(P.ESTADO, "elegidor.jsonl"), encoding="utf-8", errors="replace") as f:
        for r in f:
            with contextlib.suppress(ValueError, KeyError, TypeError):
                x = json.loads(r)
                if x["fecha"] < desde or x["evento"] not in ("elegida", "ninguna", "caido"):
                    continue
                esperan = abiertos.setdefault((x["sesion"], x.get("id") or ""), [])
                segundo, cayo = x.get("intento") == 2, x["evento"] == "caido"
                if segundo and esperan:
                    if not cayo:
                        como[esperan.pop(0)] = "despues"
                    continue
                como.append("nunca" if cayo else "despues" if segundo else "a_tiempo")
                if cayo:
                    esperan.append(len(como) - 1)
    return {"pedidos": len(como), "a_tiempo": como.count("a_tiempo"), "despues": como.count("despues"), "nunca": como.count("nunca")}


def _sin_respuesta_en_criollo(t):
    if not t or not t.get("pedidos"):
        return ""
    return " De %d pedidos consultados, %d tuvieron respuesta a tiempo, %d en la segunda oportunidad y %d no la tuvieron%s." % (
        t["pedidos"], t["a_tiempo"], t["despues"], t["nunca"], " (contestados sin trabajar, o eligió la sesión)" if t["nunca"] else "")


def acierto(p, r):
    """(ayudante bien, fila bien) de una respuesta del reparto."""
    if p.get("charla"):
        return (not r["trabajo"],) * 2
    return corto(r["ayudante"]) in p["ayudantes"], bool(r["trabajo"]) and r["fila"] in p["filas"]


def medibles_reparto(pedidos, piezas):
    hay = {corto(n) for n in R.ayudantes(piezas, R.negados())}
    return [p for p in pedidos if p.get("sigue") or "" in p["ayudantes"] or hay & set(p["ayudantes"])]


def medir_reparto():
    """Los pedidos semanales del reparto. Sin radar: es un programa, no hay nada que medirle."""
    if R.apagado():
        return {}
    with open(PEDIDOS_REPARTO, encoding="utf-8") as f:
        cuales = medibles_reparto([p for p in json.load(f) if p.get("semanal")], E.piezas_instaladas())
    d = {"de": 0, "ayudante": 0, "fila": 0, "mal": [], "sin": 0}
    for p in cuales if len(cuales) >= MINIMO else []:
        r = R.repartir(p["pedido"], con_ruteo=True, tope=45, cuenta="control-")
        if not r["ok"]:
            d["sin"] += 1
            if d["sin"] == 3 and not d["de"]:
                break
            continue
        a, fila = acierto(p, r)
        d["de"] += 1
        d["ayudante"] += a
        d["fila"] += fila
        if not (a and fila):
            d["mal"].append({"esperaba": p["ayudantes"][0], "eligio": r["ayudante"], "fila": r["fila"]})
    return d


CASOS = os.path.join(P.ESTADO, "medida-casos.json")          # el detalle de la última medida a pedido
DEL_PAQUETE = [os.path.dirname(os.path.realpath(__file__)), os.path.join(os.path.dirname(os.path.realpath(__file__)), "tests")]


def _caso(p, r, fichas):
    """Un caso de la medida, para poder buscar la causa después sin volver a gastar. «puede»: si el elegido tiene lo que el trabajo necesita; «general» si no va
    ninguno del oficio; «nada-que-mirar» si el pedido no necesita ninguna herramienta. El texto se guarda solo si es de un examen del paquete."""
    pide, quien = [n for n in R.NECESITA if n in (p.get("puede", p.get("necesita")) or [])], r["ayudante"] or r.get("descartado") or ""
    falta = R.le_falta(fichas.get(quien), pide) if quien else []
    propio = p.get("_del_paquete") is True
    d = {"pedido": p["pedido"] if propio else p.get("_n", 0), "grupo": str(p.get("grupo") or "") if propio else "", "esperaba": p["ayudantes"] if propio else [], "eligio": r["ayudante"], "descarto": r.get("descartado") or "", "clase": r["fila"],
         "pide": pide, "declaro": r.get("declara") or [], "quedo": r.get("necesita") or [], "aviso": r.get("duda") or []}
    d["puede"] = "nada-que-mirar" if not pide else "general" if not r["ayudante"] else "no-se-sabe" if falta is None else "si" if not falta else "avisado" if set(falta) <= set(d["aviso"]) else "no"
    # el mismo elegido con la regla de la 0.99.4: solo lo declarado, incluido que haya que tocar archivos
    d["sin_deducir"] = "no" if falta and not R.le_falta(fichas.get(quien), d["declaro"]) else d["puede"]
    return d


def medir_quien(pedidos):
    """Los pedidos con «puede»: una consulta cada uno. Si el elegido es del oficio y si PUEDE hacer el trabajo, que es lo que importa: no si se adivinó la lista."""
    casos, sin, fichas = [], 0, R.herramientas()
    P.escribir_privado(CASOS, "[]")      # si no contesta nadie, no queda el detalle de otra medida
    for i, p in enumerate(pedidos):
        r = R.repartir(p["pedido"], con_ruteo=True, tope=45, cuenta="control-")
        if not r["ok"]:
            sin += 1
            print("%d/%d · no contestó" % (i + 1, len(pedidos)), flush=True)
            continue
        d = _caso(p, r, fichas)
        d["bien"] = corto(d["eligio"]) in p["ayudantes"]
        d["clase_bien"] = d["clase"] in p["filas"]
        casos.append(d)
        P.escribir_privado(CASOS, json.dumps(casos, ensure_ascii=False, indent=1))           # de a uno: si se corta, lo gastado no se pierde
        print("%d/%d · %s · %s · puede: %s%s" % (i + 1, len(pedidos), d["eligio"] or "—", d["clase"], d["puede"], " · descartó a " + d["descarto"] if d["descarto"] else ""), flush=True)
    cuantos = lambda campo, valor: sum(d[campo] == valor for d in casos)
    grupos = ", ".join("%s %d de %d" % (g or "sin grupo", sum(d["bien"] for d in casos if d["grupo"] == g), cuantos("grupo", g)) for g in sorted({d["grupo"] for d in casos}))
    piden = len(casos) - cuantos("puede", "nada-que-mirar")
    return ("Quién lo hace: ayudante correcto %d de %d (%s) · clase correcta %d de %d · de %d que necesitan una herramienta, el elegido la tiene en %d, se avisó que quizás no en %d, no se sabe en %d, no la tiene en %d y fue uno general en %d (con la regla de la 0.99.4 habría ido uno que no puede en %d) · sin respuesta %d.\n"
            "Caso por caso: %s" % (cuantos("bien", True), len(casos), grupos, cuantos("clase_bien", True), len(casos), piden, cuantos("puede", "si"), cuantos("puede", "avisado"),
                                  cuantos("puede", "no-se-sabe"), cuantos("puede", "no"), cuantos("puede", "general"), cuantos("sin_deducir", "no"), sin, CASOS))


def medir_seguir(pedidos):
    """Con una charla previa: si distingue seguir lo empezado de un trabajo nuevo, y si en los nuevos elige a uno que sepa y pueda. Una consulta por pedido."""
    d = {"siguen": [0, 0], "nuevos": [0, 0], "ayudante": 0, "sin": 0}
    mal, puede, fichas = [], [0, 0], R.herramientas()
    for i, p in enumerate(pedidos):
        with tempfile.TemporaryDirectory(prefix="metodo-medida-") as t:
            ruta = os.path.join(t, "charla.jsonl")
            # «Hizo»: una acción de Claude, [herramienta, sus datos]
            P.escribir_privado(ruta, "".join(json.dumps({"type": "user" if q == "Persona" else "assistant", "message": {"content": [{"type": "tool_use", "id": "u%d" % n, "name": x[0], "input": x[1]}] if q == "Hizo" else x}}, ensure_ascii=False) + "\n" for n, (q, x) in enumerate(p["previa"])))
            marcha = {"ini": 0, "pos": os.path.getsize(ruta), "fila": "", "acepta": R.M.acepta(p["pedido"])}
            r = R.repartir(R.CONFIRMO if P.es_confirmacion(p["pedido"]) else p["pedido"], transcript=ruta, con_ruteo=True, tope=45, cuenta="control-", marcha=marcha)
        if not r["ok"]:
            d["sin"] += 1
        else:
            cual, dijo = "siguen" if p["sigue"] else "nuevos", bool(r["a_medias"])
            # una charla sin trabajo tampoco frena ni nombra a nadie: para seguir vale lo mismo; para uno nuevo, no
            bien = (dijo or not r["trabajo"]) if p["sigue"] else (r["trabajo"] and not dijo)
            sabe = bien and (p["sigue"] or corto(r["ayudante"]) in p["ayudantes"])
            d[cual][0] += bien
            d[cual][1] += 1
            d["ayudante"] += bool(sabe and not p["sigue"])
            if not p["sigue"]:
                caso = _caso(p, r, fichas)
                puede[0] += bool(bien and caso["puede"] == "si")
                puede[1] += bool(p["necesita"])
            if not sabe:
                mal.append({"pedido": i + 1, "sigue": dijo, "ayudante": r["ayudante"], "sin_herramientas": r.get("descartado") or ""})
            elif not p["sigue"] and caso["puede"] not in ("si", "nada-que-mirar"):
                mal.append({k: caso[k] for k in ("eligio", "pide", "declaro", "puede")})
        print("%d/%d · con charla · %s" % (i + 1, len(pedidos), "no contestó" if not r["ok"] else "sigue" if r["a_medias"] else r["ayudante"] or "—"), flush=True)
    return ("Con charla previa: seguir lo empezado, bien %d de %d · trabajo nuevo, bien %d de %d (en esos, ayudante correcto %d y el elegido tiene lo que hace falta en %d de %d que necesitan una herramienta) · sin respuesta %d.\nNo acertó: %s" % (
        *d["siguen"], *d["nuevos"], d["ayudante"], *puede, d["sin"], json.dumps(mal, ensure_ascii=False) if mal else "ninguno"))


def medir(archivos=(PEDIDOS_REPARTO,), cuantos=0):
    """Como en una sesión: el reparto sale suelto y la skill se elige al mismo tiempo, con los topes de siempre."""
    pedidos = []
    for a in archivos:
        with open(a, encoding="utf-8") as f:
            propio = os.path.dirname(os.path.realpath(a)) in DEL_PAQUETE
            pedidos += [dict(p, _n=i + 1, _del_paquete=propio) for i, p in enumerate(json.load(f))]
    pedidos = medibles_reparto(pedidos, E.piezas_instaladas())
    con_charla, pedidos = [p for p in pedidos if p.get("previa")][:cuantos or None], [p for p in pedidos if not p.get("previa")][:cuantos or None]
    seguir = medir_seguir(con_charla) if con_charla else ""
    quien, pedidos = [p for p in pedidos if "puede" in p], [p for p in pedidos if "puede" not in p]
    if quien:
        seguir += ("\n" if seguir else "") + medir_quien(quien)
    if not pedidos:
        return seguir or "No hay pedidos que se puedan medir."
    bien, tardes, mal, skill_ok, a_tiempo, skill_bien, con_skill = [0, 0], [], [], 0, 0, 0, 0
    hay = {corto(n) for n, (t, _) in E.piezas_instaladas().items() if t == "skill"}
    for i, p in enumerate(pedidos):
        sesion, t0 = "medida-%d-%d" % (os.getpid(), i), time.time()
        R.lanzar({"cwd": ""}, sesion, p["pedido"])
        s = S.esperar(R.F.adelantar({"cwd": ""}, sesion, p["pedido"]), t0 + S.TOPE + 5)
        s = s if s and "ok" in s else {"ok": False, "piezas": [], "motivo": "tardo", "ms": int((time.time() - t0) * 1000)}
        a_tiempo += s["ok"] and s["ms"] <= (E.ESPERA - E.MARGEN) * 1000
        r = R.esperar(sesion, t0 + R.TOPE + R.TOPE_RADAR)
        R.sacar(sesion)
        skill_ok += s["ok"]
        otro = next((x["n"] for x in s["piezas"] if x["t"] == "ayudante"), "")
        if r and otro and not p.get("charla"):
            r = dict(r, ayudante=otro)           # igual que en una sesión: si la elección de la skill nombró un ayudante, es ese
        sirven = set(p.get("skills") or ())
        if s["ok"] and ("" in sirven or hay & sirven):               # como en el control semanal: solo si hay instalada una que sirva
            con_skill += 1
            elegidas = {corto(x["n"]) for x in s["piezas"] if x["t"] == "skill"}
            acerto = bool(elegidas & sirven) or ("" in sirven and not elegidas)
            skill_bien += acerto
            if not acerto:
                mal.append({"pedido": i + 1, "skill": sorted(elegidas)})
        listo = bool(r) and r["estado"] == "listo"
        if listo:
            a, fila = acierto(p, r)
            bien[0] += a
            bien[1] += fila
            tardes.append(r["ms"])
        if not (listo and a and fila):
            mal.append({"pedido": i + 1, "ayudante": r["ayudante"], "fila": r["fila"]} if listo else {"pedido": i + 1, "fallo": (r or {}).get("motivo") or "pausa"})
        print("%d/%d · skill: %s (%d ms) · reparto: %s" % (i + 1, len(pedidos), ", ".join(x["n"] for x in s["piezas"]) or s["motivo"] or "ninguna", s["ms"],
              "%s · %s (%d ms)" % (r["ayudante"] or "—", r["fila"], r["ms"]) if listo else "no contestó"), flush=True)
    n, tardes = len(pedidos), sorted(tardes) or [0]
    return (seguir + "\n" if seguir else "") + ("Medida del reparto: ayudante correcto %d de %d · clase de trabajo correcta %d de %d · skill correcta %s · la elección de la skill contestó en %d de %d (%d antes de los 8 segundos) · demora del reparto: "
            "la mitad en menos de %.1f s, 9 de cada 10 en menos de %.1f s.\nNo acertó: %s" % (
                bien[0], n, bien[1], n, "%d de %d" % (skill_bien, con_skill) if con_skill else "no medida", skill_ok, n, a_tiempo, tardes[len(tardes) // 2] / 1000, tardes[int(len(tardes) * .9)] / 1000,
                json.dumps(mal, ensure_ascii=False) if mal else "ninguno"))


def nuevas_flojas():
    """Lo instalado o cambiado que no aparece cuando hace falta. Se mira en el momento: si la arreglaron o la sacaron, deja de avisar."""
    h = E.huellas()
    return sorted(n for n, r in C.leer("cobertura.json", {}).items()
                  if isinstance(r, dict) and r.get("estado") == "no-aparece" and h.get(n) and r.get("visto") == h[n])


def correr():
    with open(PEDIDOS, encoding="utf-8") as f:
        pedidos = json.load(f)
    P.escribir_privado(MARCA, "")
    C.CUENTA = "control-"
    os.environ["PORTERO_CLAUDE"] = E.programa_claude(os.getcwd()) or os.devnull      # nunca uno que esté en la carpeta del proyecto
    try:
        bien, mal, sin, cuales = 0, [], 0, medibles(pedidos, E.piezas_instaladas())
        if len(cuales) < MINIMO:
            cuales = []                  # con tan pocas el porcentaje no diría nada: no se gasta
        for p in cuales:
            if sin == 3 and not bien and not mal:
                break                    # no contesta: no se insiste
            r = C.elegir((p["pedido"], {}))         # espera más y lleva su propia cuenta: no le saca nada a las sesiones abiertas
            if r is None:
                sin += 1
            elif {corto(x) for x in r} & set(p["sirven"]):
                bien += 1
            else:
                mal.append({"esperaba": p["sirven"][0], "eligio": r[:3]})
        medidos, ahora = bien + len(mal), datetime.now(timezone.utc)
        desde = (ahora - timedelta(seconds=CADA)).isoformat(timespec="seconds")
        si, no = uso_real(desde)
        d = {"fecha": ahora.isoformat(timespec="seconds"), "ts": time.time(), "bien": bien, "medidos": medidos, "sin_respuesta": sin,
             "alcanza": medidos >= MINIMO, "pedidos": len(cuales), "mal": mal, "abiertas": si, "sin_abrir": no,
             "reparto": medir_reparto() if medidos or not cuales else {}, "trabajos": trabajos_reales(desde), "consultas": sin_respuesta(desde)}
        if d["alcanza"] or not cuales:
            P.escribir_atomico(RESULTADO, json.dumps(d, ensure_ascii=False))      # si faltaron respuestas queda el anterior y se reintenta
        return d
    finally:
        with contextlib.suppress(OSError):
            os.unlink(MARCA)


def leer():
    try:
        with open(RESULTADO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("medidos"), int) and isinstance(d.get("bien"), int) else None
    except (OSError, ValueError):
        return None


def flojo(d):
    """Las medidas que dieron mal: «elegir», «abrir», «nuevas»."""
    si, no = int(d.get("abiertas") or 0), int(d.get("sin_abrir") or 0)
    return (["elegir"] if d["bien"] < PISO * d["medidos"] else []) + (["abrir"] if si + no >= MINIMO_REAL and si < PISO * (si + no) else []) + (
        ["nuevas"] if nuevas_flojas() else []) + (["reparto"] if _reparto_flojo(d) else []) + (["seguir"] if _no_se_sigue(d) else [])


def _reparto_flojo(d):
    r = d.get("reparto") or {}
    return r.get("de", 0) >= MINIMO and min(r["ayudante"], r["fila"]) < PISO * r["de"]


def _no_se_sigue(d):
    """Lo elegido que después no se usó en las sesiones: «ayudante», «modelo», «esfuerzo». Con pocos medidos no se opina."""
    t = d.get("trabajos") or {}
    return [k for k in ("ayudante", "modelo", "esfuerzo") if t.get(k, [0, 0])[1] >= MINIMO_REAL and t[k][0] < PISO_SEGUIDO * t[k][1]]


MOTIVO_EN_CRIOLLO = {"sigue-a-medias": "porque seguía algo a medias", "chico": "porque eran uno o dos pasos", "charlado": "porque dependía de lo charlado", "sin-herramientas": "porque el ayudante no tenía las herramientas",
                     "lo-pidio": "porque así lo decía el pedido", "ya-es-el-elegido": "porque ya trabajaba con lo elegido", "ya-encargada": "porque otra sesión se lo encargó"}


def _del_reparto(d):
    r, t = d.get("reparto") or {}, d.get("trabajos") or {}
    texto = ""
    if not r.get("de") and not R.apagado():
        texto = " Ayudantes: no se midió si se elige bien."
    if r.get("de", 0) >= MINIMO:
        texto = " Ayudantes: acertó el ayudante en %d de %d y la clase de trabajo en %d de %d%s." % (
            r["ayudante"], r["de"], r["fila"], r["de"], ", por debajo del 80 %. Falló con: " + ", ".join(m["esperaba"] for m in r["mal"]) if _reparto_flojo(d) else "")
    if t.get("trabajos"):
        bajo = _no_se_sigue(d)
        otros = ["%d %s" % (n, MOTIVO_EN_CRIOLLO[k]) for k, n in sorted((t.get("con_motivo") or {}).items()) if k in MOTIVO_EN_CRIOLLO]
        texto += " De %d trabajos nuevos de esa semana: %s. Lo elegido se usó en: %s%s." % (
            t["trabajos"], "%d los hizo el ayudante elegido, %d otro%s y %d esta sesión sin decir por qué%s" % (
                t["ayudante"][0], t.get("otro", 0), ", %d uno cualquiera porque no había del oficio" % t["general"] if t.get("general") else "", t.get("sin_motivo", 0),
                "; con motivo, " + ", ".join(otros) if otros else ""),
            ", ".join("%s %s" % (k, "%d de %d" % tuple(t[k]) if t[k][1] else "no medido") for k in ("ayudante", "modelo", "esfuerzo")),
            "; %s por debajo del %d %%" % (" y ".join(bajo), 100 * PISO_SEGUIDO) if bajo else "")
        if t.get("siguen"):
            texto += " Otros %d pedidos seguían algo ya empezado." % t["siguen"]
    elif not R.apagado():
        texto += " Si se trabaja con el ayudante, la IA y el esfuerzo elegidos: no medido, todavía no hubo trabajos repartidos."
    if t.get("no_contesto"):
        texto += " En %d pedidos no se exigió el ayudante porque el reparto no contestó antes de terminar." % t["no_contesto"]
    return texto


def contar(d):
    mal = nuevas_flojas()
    return _medido(d) + (_sin_respuesta_en_criollo(d.get("consultas")) + _del_reparto(d) if d else "") + (" Instaladas hace poco que no aparecen cuando hacen falta: %s. Pedile a Claude que lo arregle." % (
        ", ".join(mal[:8]) + (" y %d más" % (len(mal) - 8) if len(mal) > 8 else "")) if mal else "")


def _medido(d):
    if not d:
        return "Control de skills: todavía no se corrió."
    si, no = int(d.get("abiertas") or 0), int(d.get("sin_abrir") or 0)
    real = "En tus sesiones de esa semana se abrieron %d de %d elegidas%s." % (si, si + no, ", por debajo del 80 %" if "abrir" in flojo(d) else "") if si + no else (
        "En tus sesiones de esa semana no hubo ninguna para medir.")
    if not d.get("alcanza") and not d.get("pedidos", 1):
        return "Control de skills: casi ninguna de las skills de los pedidos de prueba está instalada, así que no se mide si elige bien. " + real
    if not d.get("alcanza"):
        return "Control de skills: no se pudo medir si elige bien (contestó %d de los pedidos de prueba; hacen falta %d). %s" % (d["medidos"], MINIMO, real)
    return "Control de skills: eligió la correcta en %d de %d pedidos de prueba (%d %%)%s %s" % (
        d["bien"], d["medidos"], 100 * d["bien"] // d["medidos"], "." if "elegir" not in flojo(d) else
        ", por debajo del 80 %%. Falló con: %s." % ", ".join(str(m.get("esperaba")) for m in d.get("mal", [])), real)


def auto():
    if os.environ.get("PORTERO_CONTROL") or os.environ.get("PORTERO_OFF") == "1" or os.path.exists(APAGADO) or E.apagado() or E.sin_persona():
        return
    d = leer()
    if d and flojo(d) and E._una_vez("control-aviso", 86400):
        print(json.dumps({"systemMessage": contar(d)}, ensure_ascii=False))
    if d and time.time() - float(d.get("ts") or 0) < CADA:
        return
    try:
        if time.time() - os.path.getmtime(MARCA) < 7200:
            return               # otra sesión ya lo lanzó
    except OSError:
        pass
    if not E._una_vez("control-intento", 86400):
        return                   # hoy ya se intentó y no se pudo medir
    P.escribir_privado(MARCA, "")
    aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "correr"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **aparte)


if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):
        try:
            _f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    que = (sys.argv[1:] or ["ver"])[0]
    try:
        if que == "auto":
            S.limpiar()                  # al abrir una sesión: lo vencido se va aunque no haya más consultas
            auto()
        elif que in ("ver", "correr"):
            print(contar(correr() if que == "correr" else leer()))
        elif que == "uso":
            print(uso(next((int(x) for x in sys.argv[2:] if x.isdigit() and 0 < int(x) < 1000), 7)))
        elif que == "medir":
            resto = sys.argv[2:]
            n = next((int(x) for x in resto if x.isdigit()), 0)
            print(medir([x for x in resto if not x.isdigit()] or (PEDIDOS_REPARTO,), n))
        else:
            print(__doc__)
    except Exception as e:
        P.log_error("control: %s" % P.donde(e))
        if que != "auto":
            print("Control de skills: falló (%s)." % type(e).__name__)
            sys.exit(1)
