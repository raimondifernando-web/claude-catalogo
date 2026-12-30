#!/usr/bin/env bash
# freno-n8n.sh — lanza el freno de ejecuciones de n8n (hook PreToolUse de Bash, PowerShell y los conectores de n8n).
# Pasa la entrada y el código de salida (el 2 es el que frena). A diferencia de los otros lanzadores: si no hay Python o el
# programa falta, frena SOLO los pedidos que tocan ejecuciones de n8n; todo lo demás pasa.
# Disparador: automático (hooks/hooks.json, antes de la herramienta). Apagar: FRENO_N8N=0.
[ "$FRENO_N8N" = "0" ] && exit 0
# La entrada se lee una sola vez. Si no menciona «execution» (todo lo que este freno mira lo contiene), sale sin arrancar Python.
if command -v cat >/dev/null 2>&1; then ENTRADA=$(cat); else IFS= read -r -d '' ENTRADA || true; fi
shopt -s nocasematch
case "$ENTRADA" in *execution*) ;; *) exit 0 ;; esac
sin_programa() {
  case "$ENTRADA" in
    *__n8n_executions*|*__get_workflow_execution*|*api/v1/executions*includeData*|*rest/executions/*|*execution_data*)
      echo "[freno n8n] Frenado por las dudas: no puedo revisar este pedido de ejecuciones de n8n ($1). Para apagar el freno: FRENO_N8N=0." >&2
      exit 2 ;;
  esac
  exit 0
}
SRC="${BASH_SOURCE[0]//\\//}"
case "$SRC" in */*) DIR="${SRC%/*}" ;; *) DIR=. ;; esac
[ -f "$DIR/freno-n8n.py" ] || sin_programa "falta el programa"
case "${METODO_SO_PRUEBA:-$(uname -s 2>/dev/null)}" in
  MINGW*|MSYS*|CYGWIN*)
    . "$DIR/_python-windows.sh" 2>/dev/null || sin_programa "falta una parte del paquete"
    elegir_python_windows || sin_programa "no encontré Python"
    printf '%s' "$ENTRADA" | PYTHONUTF8=1 "${PYC[@]}" "$DIR/freno-n8n.py"
    exit $? ;;
esac
PY=$(command -v python3 2>/dev/null)
[ -z "$PY" ] && [ -x /usr/bin/python3 ] && PY=/usr/bin/python3
[ -z "$PY" ] && sin_programa "no encontré python3"
# Mac sin las herramientas de línea de comandos: /usr/bin/python3 es un aviso de instalación, no se lanza
if [ "$PY" = "/usr/bin/python3" ] && command -v xcode-select >/dev/null 2>&1 && ! xcode-select -p >/dev/null 2>&1; then
  sin_programa "faltan las herramientas de Apple que traen Python"
fi
printf '%s' "$ENTRADA" | "$PY" "$DIR/freno-n8n.py"
