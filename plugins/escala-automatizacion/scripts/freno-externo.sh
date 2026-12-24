#!/bin/bash
# freno-externo.sh — lanza freno-externo.py solo dentro de los dos agentes de este paquete. En el resto de la sesión sale sin
# arrancar Python. Si Python falta o falla, pregunta igual: un freno que se cae no puede dejar pasar.
# Disparador: automático — hook PreToolUse de hooks/hooks.json (herramientas de conectores).
E="$(cat)"
[[ $E =~ \"agent_type\"[[:space:]]*:[[:space:]]*\"escala-automatizacion:(data-engineer|automation-architect)\" ]] || exit 0
P="$(cd "$(dirname "$0")" && pwd)/freno-externo.py"
for c in "python3" "python" "py -3"; do
  # en una Mac sin las herramientas de Apple, ese python3 abre una ventana en vez de correr
  [ "$c" = python3 ] && [ "$(command -v python3)" = /usr/bin/python3 ] && [ "$(uname -s)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1 && continue
  if S="$(printf '%s' "$E" | $c "$P" 2>/dev/null)"; then
    [ -z "$S" ] || printf '%s\n' "$S"
    exit 0
  fi
done
printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"No pude revisar este paso porque falta Python. Aceptá solo si lo pediste."}}'
exit 0
