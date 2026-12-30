#!/usr/bin/env python3
"""freno-ux — antes de cambiar cómo se ve una pantalla sin el especialista, frena UNA vez y lo recuerda.

Frena antes de un Write/Edit/MultiEdit (o de una orden de Bash o PowerShell que escribe) sobre un archivo de interfaz
(*.css/*.scss/*.html/*.jsx/*.tsx/*.vue/*.svelte, y *.js/*.mjs dentro de web/ static/ public/ frontend/ ui/ www/).
No frena si: quien edita es el especialista (`escala-desarrollo:frontend-developer`; `email-designer` para mails), es un
retoque de 1-2 líneas (hasta 6 por sesión), o ya frenó una vez a ese actor en la sesión. Al repetir la acción, pasa.
No mira node_modules, tests, docs, .claude, carpetas de armado ni temporales.

Disparador: automático — hook PreToolUse (hooks/hooks.json). Apagar: FRENO_UX=0 o el archivo
<config de Claude>/metodo/freno-ux.apagado.
Límite conocido: no ve lo que se escribe por dentro de otro programa. Si algo falla, deja pasar. Solo lee el JSON del hook y
anota una marca chica en <config de Claude>/metodo/freno-ux-estado/. Sin red.
"""
import datetime
import json
import os
import re
import sys
import tempfile
import time

PERMITIDOS = {"frontend-developer", "email-designer"}
EXT_UI = {".css", ".scss", ".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte"}
EXT_JS = {".js", ".mjs"}
CARPETAS_JS = {"web", "static", "public", "frontend", "ui", "www"}
IGNORAR = {"node_modules", ".git", "graphify-out", "tests", "test", "__pycache__", "docs", ".claude", "_archivo", "dist", "build", ".build"}
TEMPORALES = ("/tmp/", "/private/tmp/", "/private/var/folders/", "/var/folders/")
MAX_LINEAS = 2
MAX_RETOQUES = 6
DIAS_MARCA = 30

PIEZAS = re.compile(r'"[^"]*"|\'[^\']*\'|>>?|[;&|\n]+|[^\s"\';&|<>]+')
ULTIMO_ES_DESTINO = {"cp", "mv", "copy", "move", "cpi", "mi", "copy-item", "move-item"}
TODOS_SON_DESTINO = {"tee", "tee-object", "set-content", "add-content", "out-file", "sc", "ac", "new-item", "ni"}
MARCAS_DESTINO = {"-path", "-literalpath", "-filepath", "-destination"}


def config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def apagado():
    return os.environ.get("FRENO_UX") == "0" or os.path.exists(os.path.join(config(), "metodo", "freno-ux.apagado"))


def es_interfaz(ruta, cwd=""):
    """True si la ruta (con / o con \\) es un archivo de interfaz de producto."""
    if not ruta:
        return False
    ruta = os.path.expanduser(ruta).replace("\\", "/")
    if not (ruta.startswith("/") or re.match(r"[A-Za-z]:", ruta)):
        ruta = (cwd or "").replace("\\", "/").rstrip("/") + "/" + ruta
    real = os.path.normpath(ruta).replace("\\", "/")
    baja = real.lower()
    temporal = tempfile.gettempdir().replace("\\", "/").lower().rstrip("/") + "/"
    if baja.startswith(TEMPORALES) or baja.startswith(temporal) or "/appdata/local/temp/" in baja:
        return False
    partes = [p for p in baja.split("/") if p]
    if any(p in IGNORAR for p in partes[:-1]):
        return False
    ext = os.path.splitext(baja)[1]
    if ext in EXT_UI:
        return True
    return ext in EXT_JS and any(p in CARPETAS_JS for p in partes[:-1])


def destinos(orden):
    """Archivos que la orden (Bash o PowerShell) parece escribir."""
    tramos, actual, out = [], [], []
    for p in PIEZAS.findall(orden):
        if p[0] in ";&|\n":
            tramos.append(actual)
            actual = []
        else:
            actual.append(p)
    tramos.append(actual)
    for t in tramos:
        limpio = [p[1:-1] if p[:1] in "\"'" else p for p in t]
        out += [limpio[i + 1] for i, p in enumerate(t[:-1]) if p in (">", ">>")]
        if not limpio:
            continue
        orden0, resto = limpio[0].lower(), limpio[1:]
        if orden0 == "sudo" and resto:
            orden0, resto = resto[0].lower(), resto[1:]
        marcados = [resto[i + 1] for i, p in enumerate(resto[:-1]) if p.lower() in MARCAS_DESTINO]
        sueltos = [p for p in resto if not p.startswith("-") and p not in (">", ">>")]
        if orden0 in ULTIMO_ES_DESTINO:
            con_destino = [resto[i + 1] for i, p in enumerate(resto[:-1]) if p.lower() == "-destination"]
            out += con_destino or sueltos[-1:]
        elif orden0 in TODOS_SON_DESTINO:
            out += marcados or sueltos
        elif orden0 in ("sed", "perl") and any(re.match(r"-[a-z]*i|--in-place", p) for p in resto):
            out += sueltos
    return out


def lineas(texto):
    return len(str(texto or "").splitlines())


def es_retoque(herramienta, entrada):
    """True si cada cambio es de MAX_LINEAS líneas o menos. Write nunca lo es."""
    cambios = [entrada] if herramienta == "Edit" else (entrada.get("edits") or []) if herramienta == "MultiEdit" else []
    return bool(cambios) and all(lineas(c.get("old_string")) <= MAX_LINEAS and lineas(c.get("new_string")) <= MAX_LINEAS
                                 for c in cambios)


def ruta_estado(datos):
    clave = str(datos.get("session_id") or "dia-" + datetime.date.today().isoformat())
    if datos.get("agent_id"):
        clave += "-" + str(datos["agent_id"])
    return os.path.join(config(), "metodo", "freno-ux-estado", re.sub(r"[^A-Za-z0-9_-]", "_", clave)[:120] + ".json")


def leer_estado(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_estado(ruta, estado):
    """Si no se puede anotar, levanta OSError y el freno deja pasar: sin marca frenaría para siempre."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(estado, f)
    limpiar_viejas(os.path.dirname(ruta))


def limpiar_viejas(carpeta):
    """Borra las marcas propias (*.json de esta carpeta) de más de DIAS_MARCA días. Un fallo no importa."""
    corte = time.time() - DIAS_MARCA * 86400
    try:
        for n in os.listdir(carpeta):
            p = os.path.join(carpeta, n)
            try:
                if n.endswith(".json") and os.path.getmtime(p) < corte:
                    os.remove(p)
            except OSError:
                pass
    except OSError:
        pass


def mensaje(nombre):
    return (f"Interfaz: antes de cambiar `{nombre}`, que lo haga el especialista. Usá Agent con "
            "subagent_type=\"escala-desarrollo:frontend-developer\", contale qué archivo y qué se quiere ver, y nombrale la skill "
            "`frontend-design` (los ayudantes no la heredan). Si ese ayudante no está disponible, o la persona pidió que lo "
            "hagas vos, cargá `frontend-design` y repetí la misma acción: este aviso sale una sola vez.")


def main():
    if apagado():
        return 0
    datos = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
    if str(datos.get("agent_type") or "").split(":")[-1] in PERMITIDOS:
        return 0
    herramienta = datos.get("tool_name") or ""
    entrada = datos.get("tool_input") or {}
    cwd = datos.get("cwd") or os.getcwd()
    if herramienta in ("Bash", "PowerShell"):
        tocados = [d for d in destinos(str(entrada.get("command") or "")) if es_interfaz(d, cwd)]
    elif herramienta in ("Write", "Edit", "MultiEdit"):
        ruta = str(entrada.get("file_path") or "")
        tocados = [ruta] if es_interfaz(ruta, cwd) else []
    else:
        return 0
    if not tocados:
        return 0
    ruta = ruta_estado(datos)
    estado = leer_estado(ruta)
    if estado.get("frenado"):
        return 0
    if es_retoque(herramienta, entrada):
        estado["retoques"] = int(estado.get("retoques") or 0) + 1
        if estado["retoques"] <= MAX_RETOQUES:
            guardar_estado(ruta, estado)
            return 0
    estado["frenado"] = True
    guardar_estado(ruta, estado)
    nombre = tocados[0].replace("\\", "/").rsplit("/", 1)[-1][:80]
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": mensaje(nombre)}}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # un fallo del freno nunca traba la sesión
