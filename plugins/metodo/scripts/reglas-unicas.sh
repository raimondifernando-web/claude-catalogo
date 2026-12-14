#!/usr/bin/env bash
# reglas-unicas.sh — lanza el freno de reglas repetidas (hook PreToolUse de Write|Edit|MultiEdit del paquete metodo).
# Busca python de forma robusta, le pasa la entrada y devuelve su código de salida solo si es 2 (el que frena).
# Cualquier otra cosa —no hay python, error propio, macOS sin herramientas de línea de comandos— deja pasar sin ruido:
# es un guardarraíl, nunca un muro. Disparador: automático (hooks/hooks.json, antes de cada edición).
# con `read` (de bash): en Windows, /dev/stdin no existe para todos los bash de Git y la entrada llegaba vacía
IFS= read -r -d '' ENTRADA || true
SRC="${BASH_SOURCE[0]//\\//}"
case "$SRC" in */*) DIR="${SRC%/*}" ;; *) DIR=. ;; esac
[ "$(uname -s 2>/dev/null)" = "Darwin" ] && ! xcode-select -p >/dev/null 2>&1 && exit 0   # sin esto macOS abre un cartel pidiendo instalar herramientas
case "${METODO_SO_PRUEBA:-$(uname -s 2>/dev/null)}" in   # Windows (0.85.0): python3, python o «py -3», como los otros frenos
  MINGW*|MSYS*|CYGWIN*)
    . "$DIR/_python-windows.sh" 2>/dev/null || exit 0
    elegir_python_windows || exit 0
    printf '%s' "$ENTRADA" | PYTHONUTF8=1 "${PYC[@]}" "$DIR/reglas-unicas.py" hook
    [ $? -eq 2 ] && exit 2
    exit 0 ;;
esac
for py in python3 python; do
  command -v "$py" >/dev/null 2>&1 || continue
  printf '%s' "$ENTRADA" | "$py" "$DIR/reglas-unicas.py" hook
  r=$?
  [ "$r" -eq 2 ] && exit 2
  [ "$r" -eq 0 ] && exit 0
done
exit 0
