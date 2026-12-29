#!/usr/bin/env python3
"""portero_control — una vez por semana mira si se sigue eligiendo y abriendo la pieza correcta, y avisa si baja del 80 %.

Tres medidas, ninguna abre sesiones enteras:
  elegir   le pasa al elegidor los pedidos de ejemplo de portero-pedidos.json y mira si elige una de las que sirven: una consulta corta por pedido.
           Cuenta solo los pedidos para los que hay una instalada.
  abrir    de lo que pasó de verdad en las sesiones de los últimos 7 días (elegidor.jsonl): de las elegidas, cuántas se abrieron. No gasta nada.
           Mira si el freno anduvo, nunca cuánto se usó cada pieza.
  nuevas   de lo instalado hace poco, lo que Claude no encuentra cuando hace falta (lo midió portero_cobertura.py). No gasta nada.
Cuánto gasta: unas 20 consultas cortas del plan de la persona. Nace PRENDIDO: se apaga creando el archivo
<config de Claude>/state/portero/control-semanal-apagado y se prende borrándolo. Avisa como mucho una vez por día,
en la pantalla de la persona. Si no pudo medir no avisa: prueba de nuevo al día siguiente.

  portero_control.py ver       el último resultado (por defecto)
  portero_control.py correr    lo corre ahora
  portero_control.py auto      lo que llama el hook: salvo que esté apagado, avisa si el último dio mal y lo lanza suelto si pasaron 7 días

Disparador: automático (SessionStart → `auto`), salvo que esté apagado; a pedido con `correr`.
Pruebas: scripts/tests/test_portero_control.py
"""
import contextlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import portero as P                 # noqa: E402
import portero_cobertura as C       # noqa: E402
import portero_elegir as E          # noqa: E402

PISO = 0.80
CADA = 7 * 86400
MINIMO_REAL = 10         # lo mismo para lo que pasó en las sesiones
MINIMO = 5               # con menos pedidos que se puedan medir, el porcentaje no dice nada
PEDIDOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portero-pedidos.json")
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
        si, no = uso_real((ahora - timedelta(seconds=CADA)).isoformat(timespec="seconds"))
        d = {"fecha": ahora.isoformat(timespec="seconds"), "ts": time.time(), "bien": bien, "medidos": medidos, "sin_respuesta": sin,
             "alcanza": medidos >= MINIMO, "pedidos": len(cuales), "mal": mal, "abiertas": si, "sin_abrir": no}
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
        ["nuevas"] if nuevas_flojas() else [])


def contar(d):
    mal = nuevas_flojas()
    return _medido(d) + (" Instaladas hace poco que no aparecen cuando hacen falta: %s. Pedile a Claude que lo arregle." % (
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
            auto()
        elif que in ("ver", "correr"):
            print(contar(correr() if que == "correr" else leer()))
        else:
            print(__doc__)
    except Exception as e:
        P.log_error("control: %s" % P.donde(e))
        if que != "auto":
            print("Control de skills: falló (%s)." % type(e).__name__)
            sys.exit(1)
