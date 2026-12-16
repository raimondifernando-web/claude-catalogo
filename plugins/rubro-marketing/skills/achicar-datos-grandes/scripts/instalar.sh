#!/bin/bash
# Instala Headroom (versión fija, solo el núcleo) en un entorno aislado. Se puede repetir sin romper nada.
# Todo viene de requisitos.txt con hashes (--require-hashes): si algún archivo no coincide, no instala.
set -e
VER="0.40.0"
PROPIA="$HOME/.cache/headroom/venv"
VENV="${HEADROOM_VENV:-$PROPIA}"; VENV="${VENV%/}"; VENV="${VENV:-/}"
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
# Instalar vacía la carpeta («--clear»). Solo se hace si no existe, si está vacía o si la creó este instalador, y en ese caso
# solo si adentro no hay nada más que lo de la instalación. Ante cualquier duda no se toca nada.
DUENO="$VENV/.creada-por-achicar-datos-grandes"
se_puede_vaciar() {
  [ -e "$VENV" ] || [ -L "$VENV" ] || return 0
  local cosas cosa
  [ -d "$VENV" ] && cosas="$(ls -A "$VENV" 2>/dev/null)" || return 1
  [ -n "$cosas" ] || return 0
  # sin la marca (versiones anteriores, o cortada al empezar) solo vale la carpeta de siempre, y nunca a través de un enlace
  [ -f "$DUENO" ] || { [ ! -L "$VENV" ] && [ ! -L "$PROPIA" ] && [ "$VENV" -ef "$PROPIA" ]; } || return 1
  while IFS= read -r cosa; do
    case "$cosa" in bin|lib|lib64|include|share|Scripts|Lib|Include|pyvenv.cfg|.gitignore|.lock|CACHEDIR.TAG|.DS_Store|.instalado-*|.creada-por-*) ;; *) return 1;; esac
  done <<< "$cosas"
}
if ! se_puede_vaciar; then
  echo "Falta: la carpeta $VENV ya existe y no la creó este instalador, o tiene cosas tuyas. No toqué nada. Elegí otra en HEADROOM_VENV, o mirá qué hay adentro y movelo  ✗"; exit 1
fi
mkdir -p "$(dirname "$VENV")"
rm -f "$LISTO"
if [ -n "$UV" ]; then
  "$UV" venv -q --clear --python 3.12 "$VENV" 2>/dev/null || "$UV" venv -q --clear "$VENV"
  : > "$DUENO"
  "$UV" pip install -q --python "$PY" --require-hashes -r "$AQUI/requisitos.txt"
else   # Windows sin uv: el Python de python.org alcanza
  PYW=""; for v in 3.12 3.13 3.14; do py -$v -c '' >/dev/null 2>&1 && { PYW="-$v"; break; }; done   # versiones con instaladores comprobados
  [ -n "$PYW" ] || { echo "Falta Python 3.12, 3.13 o 3.14, de python.org  ✗"; exit 1; }
  py "$PYW" -m venv --clear "$VENV"
  : > "$DUENO"
  "$PY" -m pip install -q --disable-pip-version-check --only-binary :all: --require-hashes -r "$AQUI/requisitos.txt"
fi
touch "$LISTO"
echo "Headroom $VER instalado y verificado por hash en $VENV ✓"
