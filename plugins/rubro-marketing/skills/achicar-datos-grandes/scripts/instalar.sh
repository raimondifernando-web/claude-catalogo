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
if [ -x "$PY" ] && "$PY" -I -c "import importlib.metadata as m,sys;sys.exit(m.version('headroom-ai')!='$VER')" 2>/dev/null; then
  echo "Headroom $VER ya instalado ✓"; exit 0
fi
mkdir -p "$(dirname "$VENV")"
if [ -n "$UV" ]; then
  "$UV" venv -q --python 3.12 "$VENV" 2>/dev/null || "$UV" venv -q "$VENV"
  "$UV" pip install -q --python "$PY" --require-hashes -r "$AQUI/requisitos.txt"
else   # Windows sin uv: el Python de python.org alcanza (3.12 o más nuevo: para ese se fijó la lista)
  py -3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null || { echo "Falta Python 3.12 o más nuevo, de python.org  ✗"; exit 1; }
  py -3 -m venv "$VENV"
  "$PY" -m pip install -q --disable-pip-version-check --only-binary :all: --require-hashes -r "$AQUI/requisitos.txt"
fi
echo "Headroom $VER instalado y verificado por hash en $VENV ✓"
