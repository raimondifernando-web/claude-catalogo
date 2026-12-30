#!/usr/bin/env python3
"""freno-n8n — no deja imprimir en el chat el contenido completo de una ejecución de n8n (datos de clientes y claves).

n8n guarda el pedido completo de cada ejecución, encabezados incluidos, y se lo devuelve a quien lo pida: mirando una
ejecución para diagnosticar otra cosa quedan a la vista claves y datos de clientes.

Regla: se permite solo la forma segura; lo dudoso se frena con la salida correcta.
  · conectores de n8n: listar sin datos; ver una ejecución con mode="filtered" y nodeNames que no sean de entrada, sin
    includeInputData; mode="preview" (solo estructura); borrar.
  · Bash y PowerShell: una orden que pide ejecuciones por la API de n8n con sus datos (o lee la tabla de ejecuciones).

Disparador: automático — hook PreToolUse (hooks/hooks.json → freno-n8n.sh). Apagar: FRENO_N8N=0 o el archivo
<config de Claude>/metodo/freno-n8n.apagado.
A diferencia de los otros frenos, si algo falla con un pedido sospechoso, frena. Con cualquier otro pedido, deja pasar.
Es una baranda, no un muro. Límite conocido: no ve lo que un programa propio pida por dentro, ni reconoce un nodo de entrada que tenga otro nombre.
Solo lee el JSON del hook; no muestra la orden (puede traer claves). Sin red.
"""
import json
import os
import re
import sys

# Por el final del nombre: el conector puede llamarse distinto en cada computadora.
TOOL = "__n8n_executions"
TOOL_OFICIAL = "__get_workflow_execution"
# Nodos cuya salida ES el pedido que entró (ahí viven los encabezados con claves).
TRIGGER_RE = re.compile(r"webhook|trigger|\bform\b|\bchat\b", re.IGNORECASE)
# Último recurso cuando el pedido no se puede interpretar.
SOSPECHOSO_RE = re.compile(r"__n8n_executions|__get_workflow_execution|(?:api/v1|rest)/executions|execution_data", re.IGNORECASE)

PIDE_RE = re.compile(r"\b(?:curl|wget|irm|iwr|invoke-restmethod|invoke-webrequest|xh)\b|(?:^|[;&|\n]\s*)https?\s+"
                     r"|requests\.|http\.client|urlopen|fetch\(|axios|downloadstring|httpclient", re.IGNORECASE)
RUTA_API_RE = re.compile(r"(?:api/v1|rest)/executions", re.IGNORECASE)
RUTA_INTERNA_RE = re.compile(r"rest/executions/[^\s\"'?]+", re.IGNORECASE)
CON_DATOS_RE = re.compile(r"includedata(?![\s\"']*[=:][\s\"']*\$?(?:false|0)\b)", re.IGNORECASE)
BASE_RE = re.compile(r"\b(?:sqlite3|psql|mysql|mariadb|pg_dump)\b[\s\S]{0,2000}?\bexecution_data\b", re.IGNORECASE)

MOTIVO_SHELL = ("la orden pide ejecuciones de n8n con sus datos, y ahí viajan datos de clientes y claves en claro. "
                "Pedí solo la lista (sin includeData) o usá el conector de n8n nombrando los nodos posteriores.")


def config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def apagado():
    return os.environ.get("FRENO_N8N") == "0" or os.path.exists(os.path.join(config(), "metodo", "freno-n8n.apagado"))


def analizar_conector(inp):
    """Motivos de bloqueo para el conector `n8n_executions`. Vacía = permitido."""
    accion = str(inp.get("action") or "").strip().lower()
    if accion == "delete":
        return []
    if accion == "list":
        if inp.get("includeData"):
            return ["`action=list` con `includeData` trae los datos de cada ejecución, incluido el pedido que entró."]
        return []
    if accion != "get":
        return ["acción no reconocida: se frena porque no se sabe qué devuelve."]
    motivos = []
    modo = str(inp.get("mode") or "summary").strip().lower()  # el valor de fábrica es "summary"
    if inp.get("includeInputData"):
        motivos.append("`includeInputData` devuelve la entrada del nodo, que es la salida del anterior (puede ser el pedido que entró).")
    if modo == "preview":   # solo la estructura, sin datos (documentación de n8n-mcp: «preview: Structure only, no data»)
        return motivos
    if modo != "filtered":
        motivos.append("sin `mode=\"filtered\"` vuelven todos los nodos de la ejecución, incluido el de entrada.")
    else:
        motivos += _nodos(inp.get("nodeNames"))
    return motivos


def analizar_oficial(inp):
    """Conector oficial: sin datos = permitido; con datos, solo nodos nombrados que no sean de entrada."""
    return _nodos(inp.get("nodeNames")) if inp.get("includeData") else []


def _nodos(nodos):
    if not isinstance(nodos, list) or not nodos or not all(isinstance(n, str) for n in nodos):
        return ["faltan los nombres de los nodos (`nodeNames`): sin ellos vuelven todos, incluido el de entrada."]
    malos = [n for n in nodos if TRIGGER_RE.search(n)]
    return ["estos nodos son la entrada del pedido y traen sus encabezados: " + ", ".join(m[:60] for m in malos) + "."] if malos else []


def analizar_orden(orden):
    """Motivos de bloqueo para una orden de Bash o PowerShell."""
    if BASE_RE.search(orden):
        return [MOTIVO_SHELL]
    if not PIDE_RE.search(orden):
        return []
    baja = orden.lower()
    if not (RUTA_API_RE.search(orden) or ("/executions" in baja and "n8n" in baja)):
        return []
    return [MOTIVO_SHELL] if CON_DATOS_RE.search(orden) or RUTA_INTERNA_RE.search(orden) else []


def motivos_de(datos):
    nombre = str(datos.get("tool_name") or "")
    inp = datos.get("tool_input")
    if nombre in ("Bash", "PowerShell"):
        return analizar_orden(str((inp or {}).get("command") or ""))
    if not nombre.startswith("mcp__") or not nombre.endswith((TOOL, TOOL_OFICIAL)):
        return []
    if not isinstance(inp, dict):
        return ["no se entiende el pedido: se frena por las dudas."]
    return analizar_conector(inp) if nombre.endswith(TOOL) else analizar_oficial(inp)


def frenar(motivos):
    razon = "\n".join(["[freno n8n] Frenado para no mostrar datos de clientes ni claves:"]
                      + ["  - " + m for m in motivos]
                      + ["", "Forma segura: pedí la ejecución con mode=\"filtered\" y nodeNames (solo nodos posteriores), sin includeInputData:",
                         '  action="get" mode="filtered" nodeNames=["<nodo posterior>"]',
                         "Los nombres de los nodos salen de leer el flujo (no la ejecución). Para ver solo la estructura: mode=\"preview\".",
                         "Si la persona necesita ver el dato entero, que lo mire ella en la pantalla de n8n."])
    # ASCII puro: la consola de Windows puede no ser UTF-8.
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": razon}}))
    sys.stderr.buffer.write((razon + "\n").encode("utf-8", "replace"))
    return 2


def main():
    if apagado():
        return 0
    crudo = ""
    try:
        crudo = sys.stdin.buffer.read().decode("utf-8", "replace")
        motivos = motivos_de(json.loads(crudo))
    except Exception:
        motivos = ["no pude revisar un pedido que toca ejecuciones de n8n."] if SOSPECHOSO_RE.search(crudo) else []
    return frenar(motivos) if motivos else 0


if __name__ == "__main__":
    sys.exit(main())
