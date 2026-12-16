#!/bin/bash
# Instala Headroom (versión fija, solo el núcleo) en un entorno aislado. Se puede repetir sin romper nada.
# Todo viene de requisitos.txt con hashes (--require-hashes): si algún archivo no coincide, no instala.
set -e
VER="0.40.0"
VENV="${HEADROOM_VENV:-$HOME/.cache/headroom/venv}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
export HEADROOM_BEACON=off HEADROOM_OFFLINE=false
WIN=""; PY="$VENV/bin/python"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) WIN=1; PY="$VENV/Scripts/python.exe";; esac
UV="$(command -v uv || true)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
[ -z "$UV" ] && [ -x /opt/homebrew/bin/uv ] && UV=/opt/homebrew/bin/uv
if [ -z "$UV" ] && [ -z "$WIN" ]; then echo "Falta uv: corré «Poner todo al día» (lo instala) y repetí  ✗"; exit 1; fi
LISTO="$VENV/.instalado-$VER"   # se escribe al final: una instalación cortada a la mitad no cuenta como buena
if [ -f "$LISTO" ] && [ -x "$PY" ] && "$PY" -I -c "import importlib.metadata as m,sys;sys.exit(m.version('headroom-ai')!='$VER')" 2>/dev/null; then
  echo "Headroom $VER ya instalado ✓"; exit 0
fi
# «--clear» vacía la carpeta: una elegida a mano, solo si es un entorno de Python (o no hay nada)
if ! [ "$VENV" -ef "$HOME/.cache/headroom/venv" ] && [ -n "$(ls -A "$VENV" 2>/dev/null)" ] && [ ! -f "$VENV/pyvenv.cfg" ]; then echo "Falta: $VENV ya existe y no es un entorno de Python; no la toco. Si no tiene nada tuyo, borrala y repetí  ✗"; exit 1; fi
mkdir -p "$(dirname "$VENV")"
rm -f "$LISTO"
if [ -n "$UV" ]; then
  "$UV" venv -q --clear --python 3.12 "$VENV" 2>/dev/null || "$UV" venv -q --clear "$VENV"
  "$UV" pip install -q --python "$PY" --require-hashes -r "$AQUI/requisitos.txt"
else   # Windows sin uv: el Python de python.org alcanza
  PYW=""; for v in 3.12 3.13 3.14; do py -$v -c '' >/dev/null 2>&1 && { PYW="-$v"; break; }; done   # versiones con instaladores comprobados
  [ -n "$PYW" ] || { echo "Falta Python 3.12, 3.13 o 3.14, de python.org  ✗"; exit 1; }
  py "$PYW" -m venv --clear "$VENV"
  "$PY" -m pip install -q --disable-pip-version-check --only-binary :all: --require-hashes -r "$AQUI/requisitos.txt"
fi
touch "$LISTO"
echo "Headroom $VER instalado y verificado por hash en $VENV ✓"
