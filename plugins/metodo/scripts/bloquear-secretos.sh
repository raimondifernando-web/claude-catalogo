#!/usr/bin/env bash
# bloquear-secretos.sh — lanza el freno anti-secretos (hook PreToolUse de Bash, Read y Grep, y PreSkillShellCommand).
# Busca python3 de forma robusta y pasa la entrada, la salida y el código de salida tal cual (el 2 es el que frena).
# Si no hay python o falta el programa, deja pasar (no rompe nada y nunca devuelve un 2 por error) y AVISA UNA VEZ por
# sesión con JSON por la salida estándar: «systemMessage» lo ve la persona y «additionalContext», Claude.
# Un aviso por stderr con salida 0 no lo ve nadie («Claude never sees stderr from a hook that exits 0», docs de hooks).
# Solo usa cosas de bash (sin cat/sed/dirname), para que el aviso salga aunque el PATH venga vacío.
# La entrada NO se guarda en una variable: Python la lee directo (más rápido; con una entrada grande, leerla en bash
# podía pasarse del tiempo del hook y dejar pasar todo). Solo avisar() la lee, para sacar el session_id.
avisar() {
  local sid="" marca ENTRADA=""
  # con `read` (de bash): en Windows, /dev/stdin no existe para todos los bash de Git
  IFS= read -r -d '' ENTRADA || true
  if [[ $ENTRADA =~ \"session_id\"[[:space:]]*:[[:space:]]*\"([A-Za-z0-9._-]+)\" ]]; then sid=${BASH_REMATCH[1]}; fi
  [ -n "$sid" ] || sid="dia-$(date +%Y%m%d 2>/dev/null)"
  marca="${TMPDIR:-/tmp}/bloquear-secretos-aviso-${UID}-$sid"
  # F9: si la marca es un enlace simbólico (alguien lo dejó en la carpeta temporal compartida) no se escribe: `: >` pisaría el archivo al que apunta
  if [ ! -L "$marca" ]; then
    [ -e "$marca" ] && exit 0
    ( set -o noclobber; : > "$marca" ) 2>/dev/null
  fi
  printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$1" "$1"
  exit 0
}
# Windows (F3 del security check 0.35.0): ruta con barras invertidas normalizada y python3 / python / «py -3» probados de verdad (ver _python-windows.sh).
# En Mac y Linux este bloque no se ejecuta y todo sigue igual que siempre.
SRC="${BASH_SOURCE[0]//\\//}"
case "$SRC" in */*) DIR="${SRC%/*}" ;; *) DIR=. ;; esac
case "${METODO_SO_PRUEBA:-$(uname -s 2>/dev/null)}" in
  MINGW*|MSYS*|CYGWIN*)
    . "$DIR/_python-windows.sh" 2>/dev/null || avisar "Aviso: el freno anti-secretos no está activo (falta _python-windows.sh en el paquete)."
    elegir_python_windows || avisar "Aviso: el freno anti-secretos no está activo en esta sesión (no encontré Python: python3, python ni py -3). Las claves pueden quedar a la vista."
    [ -f "$DIR/bloquear-secretos.py" ] || avisar "Aviso: el freno anti-secretos no está activo (falta bloquear-secretos.py en el paquete)."
    PYTHONUTF8=1 "${PYC[@]}" "$DIR/bloquear-secretos.py"
    exit $? ;;
esac
PY=$(command -v python3 2>/dev/null)
[ -z "$PY" ] && [ -x /usr/bin/python3 ] && PY=/usr/bin/python3
[ -z "$PY" ] && avisar "Aviso: el freno anti-secretos no está activo en esta sesión (no encontré python3). Las claves pueden quedar a la vista."
# En una Mac sin las herramientas de línea de comandos, /usr/bin/python3 es un aviso de instalación: no lo lanzamos en cada comando
if [ "$PY" = "/usr/bin/python3" ] && command -v xcode-select >/dev/null 2>&1 && ! xcode-select -p >/dev/null 2>&1; then
  avisar "Aviso: el freno anti-secretos no está activo (falta instalar las herramientas de línea de comandos de Apple, que traen Python)."
fi
[ -f "$DIR/bloquear-secretos.py" ] || avisar "Aviso: el freno anti-secretos no está activo (falta bloquear-secretos.py en el paquete)."
"$PY" "$DIR/bloquear-secretos.py"
