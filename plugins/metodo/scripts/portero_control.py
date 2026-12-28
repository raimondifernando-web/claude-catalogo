#!/usr/bin/env python3
"""portero_control — una vez por semana prueba con pedidos de ejemplo si las sesiones abren la pieza correcta, y avisa si baja del 80 %.

Qué hace: abre 10 sesiones limpias de Claude (una por pedido de portero-pedidos.json; ninguna toca archivos: solo pueden leer, abrir skills y
delegar) y mira si abrieron una de las que sirven. Cuenta solo los pedidos para los que hay una instalada. Nunca mira cuánto se usó cada una.
Cuánto gasta: unas 10 conversaciones cortas del plan de la persona. Por eso nace APAGADO: se prende creando el archivo
<config de Claude>/state/portero/control-semanal y se apaga borrándolo.

  portero_control.py ver       el último resultado (por defecto)
  portero_control.py correr    lo corre ahora
  portero_control.py auto      lo que llama el hook: si está prendido, avisa si el último dio mal y lo lanza suelto si pasaron 7 días

Disparador: automático (SessionStart → `auto`), solo si está prendido; a pedido con `correr`.
Pruebas: scripts/tests/test_portero_control.py
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import portero as P                 # noqa: E402
import portero_elegir as E          # noqa: E402

PISO = 0.80
CADA = 7 * 86400
MINIMO = 5               # con menos pedidos que se puedan medir, el porcentaje no dice nada
ESPERA = 180
PEDIDOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portero-pedidos.json")
RESULTADO = os.path.join(P.ESTADO, "control.json")
PRENDIDO = os.path.join(P.ESTADO, "control-semanal")
MARCA = os.path.join(P.ESTADO, "control-corriendo")


def corto(n):
    return str(n).split(":")[-1]


def medibles(pedidos, piezas):
    hay = {corto(n) for n in piezas}
    return [p for p in pedidos if hay & set(p["sirven"])]


def abiertas(salida):
    """Las skills y ayudantes que abrió una sesión, desde su salida en renglones JSON."""
    out = []
    for r in salida.splitlines():
        try:
            d = json.loads(r)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("type") != "assistant" or d.get("parent_tool_use_id"):
            continue
        for b in (d.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Skill", "Agent", "Task"):
                i = b.get("input") or {}
                out.append(corto(i.get("skill") or i.get("subagent_type") or ""))
    return out


def probar(pedido):
    """[piezas abiertas] o None si la sesión no llegó a contestar."""
    exe = E.programa_claude()
    if not exe:
        return None
    cmd = ([sys.executable] if exe.endswith(".py") else []) + [
        exe, "-p", "--model", E.modelo(), "--output-format", "stream-json", "--verbose", "--max-turns", "4", "--no-session-persistence",
        "--strict-mcp-config", "--mcp-config", _sin_conectores(), "--allowedTools", "Skill,Read,Glob,Grep",
        "--disallowedTools", "Bash,PowerShell,Edit,Write,NotebookEdit,WebFetch,WebSearch,AskUserQuestion,Workflow"]
    env = E.entorno()
    env.pop("PORTERO_OFF", None)
    env["PORTERO_CONTROL"] = "1"
    neutra, borrar = E._carpeta_neutra()
    aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    try:
        p = subprocess.Popen(cmd, cwd=neutra, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **aparte)
        try:
            crudo, _ = p.communicate(pedido.encode("utf-8"), timeout=ESPERA)
        except subprocess.TimeoutExpired:
            E._cortar(p)
            p.communicate()
            return None
    except OSError:
        return None
    finally:
        if borrar:
            E.shutil.rmtree(neutra, ignore_errors=True)
    texto = crudo.decode("utf-8", "replace")
    return abiertas(texto) if '"type":"result"' in re.sub(r'": "', '":"', texto) else None


def _sin_conectores():
    ruta = os.path.join(P.ESTADO, "elegidor", "sin-conectores.json")
    if not os.path.isfile(ruta):
        P.escribir_atomico(ruta, '{"mcpServers":{}}')
    return ruta


def correr():
    with open(PEDIDOS, encoding="utf-8") as f:
        pedidos = json.load(f)
    P.escribir_privado(MARCA, "")
    piezas = E.piezas_instaladas()
    bien, mal, sin = 0, [], 0
    for p in medibles(pedidos, piezas):
        r = probar(p["pedido"])
        if r is None:
            sin += 1
        elif set(r) & set(p["sirven"]):
            bien += 1
        else:
            mal.append({"esperaba": p["sirven"][0], "abrio": r[:3]})
    medidos = bien + len(mal)
    d = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ts": time.time(), "bien": bien, "medidos": medidos, "sin_respuesta": sin,
         "alcanza": medidos >= MINIMO, "mal": mal}
    P.escribir_atomico(RESULTADO, json.dumps(d, ensure_ascii=False))
    os.path.exists(MARCA) and os.unlink(MARCA)
    return d


def leer():
    try:
        with open(RESULTADO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("medidos"), int) and isinstance(d.get("bien"), int) else None
    except (OSError, ValueError):
        return None


def contar(d):
    if not d:
        return "Control de skills: todavía no se corrió."
    if not d.get("alcanza"):
        return "Control de skills: no se pudo medir (contestaron %d de los pedidos de prueba; hacen falta %d)." % (d["medidos"], MINIMO)
    por = 100 * d["bien"] // d["medidos"]
    return "Control de skills: abrieron la correcta %d de %d (%d %%)%s" % (d["bien"], d["medidos"], por, "." if d["bien"] >= PISO * d["medidos"] else
        ", por debajo del 80 %%. No abrieron: %s." % ", ".join(str(m.get("esperaba")) for m in d.get("mal", [])))


def auto():
    if os.environ.get("PORTERO_CONTROL") or os.environ.get("PORTERO_OFF") == "1" or not os.path.exists(PRENDIDO):
        return
    d = leer()
    if d and (not d.get("alcanza") or d["bien"] < PISO * d["medidos"]):
        print(contar(d))
    if d and time.time() - float(d.get("ts") or 0) < CADA:
        return
    try:
        if time.time() - os.path.getmtime(MARCA) < 7200:
            return               # otra sesión ya lo lanzó
    except OSError:
        pass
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
        P.log_error("control: %r" % e)
        if que != "auto":
            print("Control de skills: falló (%s)." % type(e).__name__)
            sys.exit(1)
