#!/usr/bin/env python3
"""Freno de los agentes data-engineer y automation-architect de este paquete: pide tu sí antes de cambiar algo afuera.

Disparador: encadenado — lo llama freno-externo.sh (hook PreToolUse de hooks/hooks.json), solo dentro de esos dos agentes
(campo `agent_type`). Un freno en el encabezado del agente no sirve: los paquetes lo ignoran.
Prueba: plugins/metodo/scripts/tests/test_freno_externo.py

Pide confirmación (`ask`) para:
- anuncios: todo lo que no sea lectura reconocida (así, una función nueva del conector pregunta en vez de pasar);
- el resto de los conectores: cualquier nombre con un verbo que cambia, manda, publica, compra, comparte o borra. Leer, dejar
  un borrador y crear un flujo apagado no preguntan.
Mira el final del nombre de la herramienta: el del conector cambia de una instalación a otra.
Límite: solo ve conectores. Lo que se haga desde la terminal, el navegador o el control de la pantalla lo pide el texto del
agente, y ahí valen los permisos normales de Claude Code.
"""
import json
import re
import sys

AGENTES = {"escala-automatizacion:data-engineer", "escala-automatizacion:automation-architect"}
ANUNCIOS_LEE = re.compile(
    r"^ads_(get_\w+|account_get_\w+|insights_\w+|library_search|log_ui_interaction|catalog_(get|list)_\w+|"
    r"catalog_event_source_get\w*|experiment_(list_tests|check_eligibility|\w+_get_test)|pixel_\w+_read|"
    r"permission_(list|preview)_\w+)$")
LEE = re.compile(
    r"^(api_|n8n_|notion_|outlook_|teams_|sharepoint_)?(get|list|search|read|retrieve|query|find|fetch|count|"
    r"validate|describe|preview|check|explore)(?!(_\w+)?_(and|or)_|_(replace|in|out)(_|$))(_|$)|^api_post_search$|(^|_)execute_read$|"
    r"^(outlook_)?(create|update)_(reply_|reply_all_)?draft$|^(n8n_)?create_workflow(_from_code)?$")
CAMBIA = re.compile(
    r"(^|_)(send|reply|forward|respond|share|invite|request|publish|unpublish|broadcast|schedule|boost|post|comment|buy|purchase|"
    r"subscribe|call|run|execute|trigger|test|autofix|activate|deactivate|enable|disable|pause|unpause|deploy|promote|rollback|"
    r"rolling|restart|reboot|start|stop|kill|restore|revert|install|import|create|update|edit|patch|put|replace|upsert|set|add|"
    r"move|rename|transfer|archive|manage|duplicate|copy|upload|write|modify|delete|trash|remove|destroy|purge|prune|cancel|"
    r"mutate|revoke|grant|authorize|clear|append|insert|assign|apply|merge|reset|approve|accept|save|"
    r"push|label|unlabel|finalize|drop|truncate|submit|close|refund|pay|charge|check_in|check_out|"
    r"crear|editar|agregar|anotar|reescribir|restaurar|borrar|eliminar|enviar|mandar|publicar|actualizar|pagar)(_|$)")
PIDE_BORRAR = re.compile(r"(^|_)(delete|remove|rollback|prune|truncate|activate|deactivate|publish)", re.I)


def normal(accion):
    """createCampaign, create-campaign y create_campaign son lo mismo."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", accion).lower().replace("-", "_")


def pregunta(herramienta, entrada=None):
    """El motivo por el que hay que preguntar, o None si se puede seguir."""
    partes = herramienta.split("__", 2)
    if len(partes) < 3 or partes[0] != "mcp" or partes[1] == "memory":
        return None
    accion = normal(partes[2])
    if accion.startswith("ads_"):
        return None if ANUNCIOS_LEE.match(accion) else "cambia algo en tus anuncios y puede gastar plata"
    pedidos = [normal(str(entrada[k])) for k in ("action", "mode", "operation") if entrada.get(k)] if isinstance(entrada, dict) else []
    if any(PIDE_BORRAR.search(p) or (CAMBIA.search(p) and not LEE.search(p) and not LEE.search(accion)) for p in pedidos):
        return "borra, activa, ejecuta o revierte algo"
    # Un filtro (`mode: test` en un listado) no vuelve escritura a una lectura; borrar o activar pregunta siempre (arriba).
    # `action: list` solo exime a las herramientas que administran varias cosas: agregado a un «mandar», no lo vuelve lectura
    if LEE.search(accion) or (pedidos and re.match(r"(n8n_)?manage_", accion) and all(LEE.search(p) for p in pedidos)):
        return None
    if CAMBIA.search(accion):
        return "cambia, manda o borra algo fuera de esta conversación"
    return None


def main():
    try:   # en bytes: con la codificación de Windows, una comilla tipográfica rompía la lectura y el freno callaba
        datos = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return
    if not isinstance(datos, dict) or datos.get("agent_type") not in AGENTES:
        return
    herramienta = str(datos.get("tool_name", ""))
    m = pregunta(herramienta, datos.get("tool_input"))
    if m:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "El ayudante quiere usar «%s»: %s. Aceptá solo si lo pediste." % (herramienta.split("__", 2)[2][:80], m),
        }}))


if __name__ == "__main__":
    main()
