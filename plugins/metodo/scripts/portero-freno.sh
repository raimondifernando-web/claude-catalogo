#!/usr/bin/env bash
# portero-freno.sh — lanza portero.py en los momentos que pasan todo el tiempo (antes de cada acción y al cerrar cada turno).
# Primero mira, sin abrir Python, si ESTA sesión tiene una pieza pendiente; casi siempre no hay y sale enseguida.
# Disparador: automático (hooks PreToolUse, Stop y SubagentStop de metodo). Windows: igual que reglas-al-actuar.sh (_python-windows.sh).
[ "${PORTERO_OFF:-}" = "1" ] && exit 0
[ "${PORTERO_ELEGIDOR_OFF:-}" = "1" ] && exit 0
SALA="${PORTERO_ESTADO:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}/state/portero}/pendientes"
[ -d "$SALA" ] || exit 0
shopt -s nullglob
HAY=("$SALA"/*.json)
QUEDO=("$SALA"/*.quedo)      # la sesión se quedó un trabajo; solo importa si después abre otra sesión
[ -n "${1:-}" ] && QUEDO=()
[ "$((${#HAY[@]} + ${#QUEDO[@]}))" -eq 0 ] && exit 0
if [ "${1:-}" = guia ]; then        # tras cada lectura: solo importa si alguna pieza quedó en «leé su guía»
  CON=()
  for f in "${HAY[@]}"; do { DENTRO=$(<"$f"); } 2>/dev/null; case "$DENTRO" in *'"ruta"'*) CON+=("$f") ;; esac; done
  [ "${#CON[@]}" -eq 0 ] && exit 0
  HAY=("${CON[@]}")
fi
ENTRADA=$(cat)
if [ "${1:-}" = delegar ]; then case "$ENTRADA" in *delegar.py*) ;; *) exit 0 ;; esac; fi        # tras un comando: solo importa si mandó el trabajo a otra IA
[ "${#QUEDO[@]}" -gt 0 ] && case "$ENTRADA" in *'__start_session"'*|*'__hand_off_to_session"'*) HAY+=("${QUEDO[@]}") ;; esac
[ "${#HAY[@]}" -eq 0 ] && exit 0
MIA=
for f in "${HAY[@]}"; do
  n="${f##*/}"; n="${n%.json}"; n="${n%%--*}"
  case "$ENTRADA" in *"\"$n\""*) MIA=1; break ;; esac
done
[ -z "$MIA" ] && exit 0
SRC="${BASH_SOURCE[0]//\\//}"
case "$SRC" in */*) DIR="${SRC%/*}" ;; *) DIR=. ;; esac
[ -f "$DIR/portero.py" ] || exit 0
case "${METODO_SO_PRUEBA:-$(uname -s 2>/dev/null)}" in
  MINGW*|MSYS*|CYGWIN*)
    . "$DIR/_python-windows.sh" 2>/dev/null || exit 0
    if elegir_python_windows; then printf '%s' "$ENTRADA" | PYTHONUTF8=1 "${PYC[@]}" "$DIR/portero.py" 2>/dev/null; fi
    exit 0 ;;
esac
PY=$(command -v python3 2>/dev/null)
[ -z "$PY" ] && [ -x /usr/bin/python3 ] && PY=/usr/bin/python3
[ -z "$PY" ] && exit 0
if [ "$PY" = "/usr/bin/python3" ] && command -v xcode-select >/dev/null 2>&1 && ! xcode-select -p >/dev/null 2>&1; then exit 0; fi
printf '%s' "$ENTRADA" | "$PY" "$DIR/portero.py" 2>/dev/null
exit 0
