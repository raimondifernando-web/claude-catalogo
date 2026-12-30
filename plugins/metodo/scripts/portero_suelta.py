#!/usr/bin/env python3
"""La elección de la skill, en un proceso aparte. El mensaje la espera hasta su tope; si tarda más no se corta: sigue sola y su respuesta se usa antes de
la primera acción. Así una computadora cargada demora la elección, pero no la pierde ni se paga dos veces.
Disparador: encadenado (lo llama portero_freno.py en cada pedido). El archivo guarda la respuesta, nunca el texto del pedido."""
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time

sys.modules.setdefault("portero_suelta", sys.modules[__name__])
import portero as P
import portero_elegir as E

TOPE = 25.0              # lo que puede durar sola; la persona nunca espera más que E.ESPERA
VIVE = TOPE + 10         # un «en curso» más viejo es de un proceso que murió
CARPETA = "elecciones"
A_LA_VEZ = 6             # con el servicio fallando, cuántas consultas sueltas puede haber juntas


def llave(sesion, texto):
    return "%s-%s" % (sesion, P.huella_secreta(sesion, texto)[:12])


def _ruta(k):
    return os.path.join(P.ESTADO, CARPETA, k + ".json")


def vale(k):
    """La llave vuelve de un archivo de estado: solo sirve si tiene esta forma (nunca una ruta)."""
    return isinstance(k, str) and re.fullmatch(r"[\w.-]{1,80}-[0-9a-f]{12}", k) is not None


def leer(k):
    """La respuesta, {"en_curso": 1}, o None si no hay nada que esperar. Leerla no la borra: vence sola, y así dos que la esperan la reciben los dos."""
    if not vale(k):
        return None
    try:
        d = P.leer_json(_ruta(k))
        edad = time.time() - float(d["ts"])
        if d.get("en_curso"):
            return d if edad < VIVE else None
        if edad > 600:
            return None
        return {"ok": d["ok"] is True, "motivo": str(d["motivo"])[:30], "ms": int(d["ms"]), "piezas": [
            {"n": str(x["n"]), "t": x["t"], "g": P.limpiar_glosa(str(x.get("g") or "")), "ajena": bool(x.get("ajena"))} for x in d["piezas"] if P.seguro(x["n"]) and x["t"] in ("skill", "ayudante")]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def sacar(k):
    with contextlib.suppress(OSError):
        P.insistir(lambda: os.unlink(_ruta(k)))


def limpiar():
    base = os.path.join(P.ESTADO, CARPETA)
    with contextlib.suppress(OSError):
        for n in os.listdir(base):
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(os.path.join(base, n)) > 3600:
                    os.unlink(os.path.join(base, n))


def tomar_turno():
    """El nombre del turno, o None si no hay lugar. Con el servicio andando no hay tope. Si viene fallando, cada consulta queda colgada hasta su propio tope
    y se juntan muchas: ahí entran A_LA_VEZ. La que no entra se dice y se vuelve a intentar; nunca se pierde callada."""
    base = os.path.join(P.ESTADO, "en-vuelo")
    try:
        import portero_freno as F
        P.asegurar_dir(base)
        with F.candado("en-vuelo"):              # si no se consigue se cuenta igual: con varias a la vez puede entrar alguna de más
            vivos = 0
            for n in os.listdir(base):
                r = os.path.join(base, n)
                with contextlib.suppress(OSError):
                    if abs(time.time() - os.path.getmtime(r)) < VIVE:        # también si el reloj de la computadora retrocedió
                        vivos += 1
                    else:
                        os.unlink(r)             # el que se murió sin avisar
            if vivos >= A_LA_VEZ and E._salud()["fallas"]:
                return None
            turno = "%d-%s" % (os.getpid(), os.urandom(6).hex())
            P.escribir_privado(os.path.join(base, turno), "")
            return turno
    except OSError as e:
        P.log_error("turno: %s" % P.donde(e))
        return ""                                # sin poder contar, se consulta


def dejar_turno(turno):
    if isinstance(turno, str) and re.fullmatch(r"\d{1,10}-[0-9a-f]{12}", turno):
        with contextlib.suppress(OSError):
            P.insistir(lambda: os.unlink(os.path.join(P.ESTADO, "en-vuelo", turno)))


def lanzar(k, pedido, **args):
    """True si salió."""
    limpiar()
    turno = tomar_turno()
    if turno is None:                    # queda contestada «no hubo lugar»: el que la espera lo dice y la vuelve a pedir
        with contextlib.suppress(OSError):
            P.escribir_atomico(_ruta(k), json.dumps({"ok": False, "motivo": "cola", "ms": 0, "piezas": [], "ts": time.time()}))
        return False
    marca = "%d-%d" % (os.getpid(), time.time_ns())
    aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    try:
        P.escribir_atomico(_ruta(k), json.dumps({"en_curso": 1, "marca": marca, "ts": time.time()}))
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=os.path.dirname(os.path.abspath(__file__)), stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **aparte)
        p.stdin.write(json.dumps({"llave": k, "marca": marca, "turno": turno, "pedido": pedido, "args": args}).encode("utf-8"))
        p.stdin.close()
        p.returncode = 0                 # queda suelto a propósito
        return True
    except OSError as e:
        P.log_error("suelta: %s" % P.donde(e))
        dejar_turno(turno)
        sacar(k)
        return False


def esperar(k, hasta):
    """La respuesta cuando esté; {"en_curso": 1} si no llegó a tiempo; None si no hay nada en camino."""
    while True:
        r = leer(k)
        if not r or not r.get("en_curso") or time.time() >= hasta:
            return r
        time.sleep(0.04)


def main():
    corte = threading.Timer(TOPE + 8, os._exit, (0,))
    corte.daemon = True
    corte.start()
    d = json.loads(sys.stdin.buffer.read(400_000).decode("utf-8"))
    E.ESPERA = TOPE
    try:
        r = E.elegir(d["pedido"], insistir=True, **d["args"])
    finally:
        dejar_turno(d.get("turno"))
    try:
        mia = P.leer_json(_ruta(d["llave"])).get("marca") == d["marca"]
    except (OSError, ValueError, AttributeError):
        mia = False
    if mia:                              # si mientras tanto salió otra con la misma llave, vale esa
        P.escribir_atomico(_ruta(d["llave"]), json.dumps(dict(r, ts=time.time()), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        P.log_error("suelta: %s" % P.donde(e))
    os._exit(0)
