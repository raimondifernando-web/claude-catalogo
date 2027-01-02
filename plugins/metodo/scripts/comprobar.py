#!/usr/bin/env python3
"""comprobar.py — mirar cuándo haría falta que otra IA compruebe un trabajo antes de darlo por listo. Solo mira: nunca frena y no
le dice nada a la sesión.

  cierre     (Stop, entrada JSON por stdin)  anota si haría falta una comprobación y por qué. Apagado salvo que
             <config>/state/comprobar/modo diga «mirar». No imprime nada.
  pensar     (lo lanza `cierre`, stdin)      le pregunta a Claude, en segundo plano, si el trabajo vale una revisión, y lo anota.
  informe    [--dias 7]                      cuenta lo anotado.

La pregunta lleva el pedido, las acciones y el cierre, y va al mismo Claude de la persona (el que ya los vio), sin herramientas ni
conectores. El registro (<config>/state/comprobar/registro.jsonl) guarda fecha, tipo, motivo y cantidades: nunca el pedido ni nombres de
archivos. El motivo «delicado» (`grave`) hoy no se activa: el portero todavía no guarda ese dato.

Disparador: automático (metodo/hooks/hooks.json, Stop) · manual a propósito (`informe`, cuando alguien quiere ver los números).
Pruebas: scripts/tests/test_comprobar.py
Python 3.9+, solo biblioteca estándar.
"""
import json
import os
import re
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

AYUDANTES = ("comprobador", "metodo:comprobador")


# ---------------------------------------------------------------- estado

def carpeta_estado():
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(cfg, "state", "comprobar")


def anotar(evento, **datos):
    import portero as P
    fila = dict({"fecha": int(time.time()), "evento": evento}, **datos)
    P.asegurar_dir(carpeta_estado())
    P.anexar(os.path.join(carpeta_estado(), "registro.jsonl"), json.dumps(fila, ensure_ascii=False) + "\n")


def anotar_error(donde, e):
    try:
        anotar("error", donde=donde, tipo=type(e).__name__)
    except Exception:
        pass


def sid_valido(s):
    return s if isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", s) else ""


def leer_sesion(sesion):
    import portero as P
    try:
        d = P.leer_json(os.path.join(carpeta_estado(), "sesiones", sesion + ".json"))      # insiste: en Windows otro proceso la puede estar escribiendo
        return {k: v for k, v in d.items() if isinstance(v, (int, float))} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_sesion(sesion, **cambios):
    if not sesion:
        return
    import portero as P
    d = os.path.join(carpeta_estado(), "sesiones")
    if os.path.islink(d):                     # lleva a otra carpeta: ahí no se escribe ni se borra
        return
    P.asegurar_dir(carpeta_estado())
    P.asegurar_dir(d)
    for n in os.listdir(d):
        try:
            if n.endswith(".json") and time.time() - os.path.getmtime(os.path.join(d, n)) > 14 * 86400:
                os.unlink(os.path.join(d, n))
        except OSError:
            pass
    P.escribir_atomico(os.path.join(d, sesion + ".json"), json.dumps(dict(leer_sesion(sesion), **cambios)))


# ---------------------------------------------------------------- ¿esto es la revisión misma?

_PY = r"""(?:"[^"\n]*(?:python[\d.]*|py)(?:\.exe)?"|'[^'\n]*python[\d.]*'|[^\s;&|"']*python[\d.]*(?:\.exe)?|py(?:\.exe)?\s+-3)"""
_REVISION = re.compile(r"""^\s*(?:&\s*)?(?:cd\s+(?:"[^"\n]*"|'[^'\n]*'|[^\s;&|]+)\s*&&\s*)?(?:(?:""" + _PY + r""")\s+)?"""
                       r"""(?:"[^"\n]*comprobar\.py"|'[^'\n]*comprobar\.py'|[^\s;&|"']*comprobar\.py)\s+(?:revisar|veredicto)\b""")


def es_revision(nombre, ti):
    """¿Esta acción es pedir o registrar una comprobación? No es un trabajo nuevo: ni se cuenta ni hay que delegarla."""
    if not isinstance(ti, dict):
        return False
    if nombre in ("Agent", "Task"):
        return str(ti.get("subagent_type") or "").lower() in AYUDANTES
    if nombre not in ("Bash", "PowerShell"):
        return False
    cmd = str(ti.get("command") or "")
    t = re.match(r"""(?s)\s*@(["'])\r?\n(.*?)\r?\n\1@\s*\|\s*""", cmd)      # el informe por tubería de PowerShell
    if t and (t.group(1) == "'" or "$(" not in t.group(2)):
        cmd = cmd[t.end():]
    m = _REVISION.match(cmd)
    if not m:
        return False
    resto = cmd[m.end():].split("<<", 1)[0]           # lo de adentro del heredoc es el informe, no comandos
    resto = re.sub(r""""[^"$`]*"|'[^']*'|\d?>&\d""", " ", resto)
    return not re.search(r"[;&|`\n]|\$\(", resto.strip())


# ---------------------------------------------------------------- informe

def informe(dias):
    filas = []
    for nombre in ("registro.jsonl.1", "registro.jsonl"):
        try:
            with open(os.path.join(carpeta_estado(), nombre), encoding="utf-8") as f:
                for x in f:
                    try:
                        d = json.loads(x)
                        if d["fecha"] >= time.time() - dias * 86400:
                            filas.append(d)
                    except (ValueError, KeyError, TypeError):
                        pass
        except OSError:
            pass

    def contar(de, clave):
        c = {}
        for d in de:
            c[str(d.get(clave) or "—")] = c.get(str(d.get(clave) or "—"), 0) + 1
        return " · ".join("%s %d" % x for x in sorted(c.items(), key=lambda x: -x[1])) or "nada"

    cierres = [d for d in filas if d.get("evento") == "cierre"]
    si, no = [d for d in cierres if d.get("activa")], [d for d in cierres if not d.get("activa")]
    print("Últimos %d días" % dias)
    print("Se habría activado: %d de %d cierres" % (len(si), len(cierres)))
    print("  por tipo: %s" % contar(si, "tipo"))
    print("  por motivo: %s" % contar(si, "motivo"))
    print("No se activó, por motivo: %s" % contar(no, "motivo"))
    preguntados = [d for d in cierres if "contador" in d]
    if preguntados:
        print("Preguntados a Claude: %d (el contador solo habría activado %d; sin respuesta: %d)" % (
            len(preguntados), sum(1 for d in preguntados if d["contador"]), sum(1 for d in preguntados if d.get("sin_respuesta"))))
    print("Errores: %s" % contar([d for d in filas if d.get("evento") == "error"], "tipo"))


# ---------------------------------------------------------------- entrada

def _stdin(tope=4000000):
    return sys.stdin.buffer.read(tope).decode("utf-8", "replace")


def main(argv):
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    que = argv[0] if argv else ""
    if que == "cierre":
        if os.environ.get("COMPROBAR_OFF") == "1":            # la consulta que lanzó este mismo control: nunca se vuelve a mirar a sí misma
            return 0
        try:
            with open(os.path.join(carpeta_estado(), "modo"), encoding="utf-8-sig") as f:
                if f.read(40).strip() != "mirar":
                    return 0
        except (OSError, ValueError):
            return 0
        try:
            import comprobar_cierre
            comprobar_cierre.cierre(json.loads(_stdin()))
        except Exception as e:
            anotar_error("cierre", e)
        return 0
    if que == "pensar":
        try:
            import comprobar_importa
            comprobar_importa.pensar(json.loads(_stdin()))
        except Exception as e:
            anotar_error("pensar", e)
        return 0
    import argparse
    ap = argparse.ArgumentParser(prog="comprobar.py", description="Cuándo haría falta que otra IA compruebe un trabajo.")
    ap.add_subparsers(dest="que", required=True).add_parser("informe").add_argument("--dias", type=int, default=7)
    informe(max(1, ap.parse_args(argv).dias))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
