#!/bin/bash
# Instala Headroom (versión fija, solo el núcleo) en un entorno aislado. Se puede repetir sin romper nada.
# Todo viene de requisitos.txt con hashes (--require-hashes): si algún archivo no coincide, no instala.
set -e
VER="0.40.0"
PROPIA="$HOME/.cache/headroom/venv"
VENV="$PROPIA"
AQUI="$(cd "$(dirname "$0")" && pwd)"
export HEADROOM_BEACON=off HEADROOM_OFFLINE=false
no_toco() { echo "Falta: $1. No toqué nada. Mirá qué hay adentro y movelo  ✗"; exit 1; }

# 1) La ruta verdadera: se controla y se usa la misma. Sin «..» y sin un punto o espacio final, que Windows ignora.
VENV="${VENV//\\//}"; while [ "${VENV%/}" != "$VENV" ]; do VENV="${VENV%/}"; done
case "/$VENV/" in */../*|*./|*" /"|//) no_toco "no uso una ruta como «$VENV»";; esac
NOMBRE="${VENV##*/}"; ARRIBA="$(dirname "$VENV")"
if [ ! -e "$VENV" ] && [ ! -L "$VENV" ]; then mkdir -p "$ARRIBA"; fi
ARRIBA="$(cd "$ARRIBA" 2>/dev/null && pwd -P)" || no_toco "no puedo abrir la carpeta que contiene a $VENV"
VENV="${ARRIBA%/}/$NOMBRE"
WIN=""; PY="$VENV/bin/python"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*)
  WIN=1   # C:/… y no /c/…: así uv y Python la entienden aunque Git no traduzca las rutas (MSYS_NO_PATHCONV)
  if command -v cygpath >/dev/null 2>&1; then VENV="$(cygpath -m "$VENV")"; AQUI="$(cygpath -m "$AQUI")"; fi
  PY="$VENV/Scripts/python.exe";;
esac
DUENO="$VENV/.creada-por-achicar-datos-grandes"
LISTO="$VENV/.instalado-$VER"   # se escribe al final: una instalación cortada a la mitad no cuenta como buena

UV="$(command -v uv || true)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
[ -z "$UV" ] && [ -x /opt/homebrew/bin/uv ] && UV=/opt/homebrew/bin/uv
if [ -z "$UV" ] && [ -z "$WIN" ]; then echo "Falta uv: corré «Poner todo al día» (lo instala) y repetí  ✗"; exit 1; fi
if [ -f "$LISTO" ] && [ -x "$PY" ] && "$PY" -I -c "import importlib.metadata as m,sys;sys.exit(m.version('headroom-ai')!='$VER')" 2>/dev/null; then
  echo "Headroom $VER ya instalado ✓"; exit 0
fi

# 2) Rehacer una instalación vacía su carpeta. Ese permiso (--clear) se da solo si la creó este instalador y adentro no hay nada más
#    que lo de la instalación. Una carpeta nueva o vacía va sin ese permiso; en cualquier otro caso no se toca nada.
VACIAR=""
if [ -e "$VENV" ] || [ -L "$VENV" ]; then
  AJENA="la carpeta $VENV ya existe y no la creó este instalador, tiene cosas tuyas o está detrás de un enlace"
  [ -d "$VENV" ] && [ ! -L "$VENV" ] && [ -r "$VENV" ] && [ -x "$VENV" ] || no_toco "$AJENA"
  for cosa in "$VENV"/* "$VENV"/.[!.]* "$VENV"/..?*; do
    [ -e "$cosa" ] || [ -L "$cosa" ] || continue
    VACIAR="--clear"
    case "${cosa##*/}" in
      bin|lib|lib64|include|share|Scripts|Lib|Include|pyvenv.cfg|.gitignore|.lock|CACHEDIR.TAG|.DS_Store|.instalado-*|.creada-por-*) ;;
      *) no_toco "$AJENA";;
    esac
  done
  # sin la marca (versiones anteriores, o cortada al empezar) solo vale la carpeta de siempre, y si no está detrás de un enlace
  if [ -n "$VACIAR" ] && [ ! -f "$DUENO" ]; then
    [ "$VENV" -ef "$PROPIA" ] && [ ! -L "$PROPIA" ] && [ ! -L "$(dirname "$PROPIA")" ] || no_toco "$AJENA"
  fi
fi

# 3) Instalar
rm -f "$LISTO"
if [ -n "$UV" ]; then
  "$UV" venv -q $VACIAR --python 3.12 "$VENV" 2>/dev/null || "$UV" venv -q $VACIAR "$VENV"
  : > "$DUENO"
  "$UV" pip install -q --python "$PY" --require-hashes -r "$AQUI/requisitos.txt"
else   # Windows sin uv: el Python de python.org alcanza
  PYW=""; for v in 3.12 3.13 3.14; do py -$v -c '' >/dev/null 2>&1 && { PYW="-$v"; break; }; done   # versiones con instaladores comprobados
  [ -n "$PYW" ] || { echo "Falta Python 3.12, 3.13 o 3.14, de python.org  ✗"; exit 1; }
  py "$PYW" -m venv $VACIAR "$VENV"
  : > "$DUENO"
  "$PY" -m pip install -q --disable-pip-version-check --only-binary :all: --require-hashes -r "$AQUI/requisitos.txt"
fi
touch "$LISTO"
echo "Headroom $VER instalado y verificado por hash en $VENV ✓"
