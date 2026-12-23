#!/usr/bin/env python3
"""Freno de los agentes data-engineer y automation-architect de este paquete: pide tu sí antes de cambiar algo afuera.

Disparador: automático — hook PreToolUse de hooks/hooks.json. Solo actúa dentro de esos dos agentes (campo `agent_type`);
en el resto de la sesión no dice nada. Un freno en el encabezado del agente no sirve: los paquetes lo ignoran.
Prueba: plugins/metodo/scripts/tests/test_freno_externo.py

Pide confirmación (`ask`) para:
- anuncios: todo lo que no sea lectura reconocida (así, una función nueva del conector pregunta en vez de pasar);
- mandar, responder o reenviar mensajes; borrar o cancelar; servidores; activar, editar o ejecutar flujos.
Mira el final del nombre de la herramienta: el del conector cambia de una instalación a otra.
Límite: no ve lo que un script hace por su cuenta desde la terminal; eso lo pide el texto del agente.
"""
import json
import re
import sys

AGENTES = {"escala-automatizacion:data-engineer", "escala-automatizacion:automation-architect"}
ANUNCIOS_LEE = re.compile(
    r"^ads_(get_\w+|account_get_\w+|insights_\w+|library_search|log_ui_interaction|catalog_(get|list)_\w+|"
    r"catalog_event_source_get\w*|experiment_(list_tests|check_eligibility|\w+_get_test)|pixel_\w+_read|"
    r"permission_(list|preview)_\w+)$")
MENSAJE = re.compile(r"(^|_)(send|reply|forward|boost)(_|$)")
BORRA = re.compile(r"(^|_)(delete|trash|remove|destroy|purge|cancel|mutate)(_|$)")
SERVIDOR = re.compile(r"(^|_)execute_(write|destructive)$|(^|_)(deploy|restart|reboot)(_|$)")
FLUJO = re.compile(r"(^|_)(activate|publish|execute|run|trigger|test|autofix|update(_partial|_full)?)_workflow$|(^|_)activate(_|$)")


def motivo(herramienta):
    partes = herramienta.split("__", 2)
    if len(partes) < 3 or partes[0] != "mcp" or partes[1] == "memory":
        return None
    accion = partes[2].lower().replace("-", "_")
    if accion.startswith("ads_"):
        return None if ANUNCIOS_LEE.match(accion) else "cambia algo en tus anuncios (puede gastar plata)"
    if MENSAJE.search(accion):
        return "manda un mensaje a otra persona"
    if BORRA.search(accion):
        return "borra o cancela algo"
    if SERVIDOR.search(accion):
        return "cambia algo en un servidor"
    if FLUJO.search(accion):
        return "cambia, activa o ejecuta un flujo de automatización"
    return None


def main():
    try:
        datos = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(datos, dict) or datos.get("agent_type") not in AGENTES:
        return
    herramienta = str(datos.get("tool_name", ""))
    m = motivo(herramienta)
    if m:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "El ayudante quiere usar «%s»: %s. Aceptá solo si lo pediste." % (herramienta.split("__", 2)[2], m),
        }}))


if __name__ == "__main__":
    main()
