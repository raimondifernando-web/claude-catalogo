#!/bin/bash
# skillspector-instalar.sh — instala NVIDIA SkillSpector, fijado, como SEGUNDO escáner (opcional) de la cuarentena de skills externas.
# Disparador: encadenado — lo llama cuarentena-skills.sh la primera vez que se trae una skill, solo si hay `uv`. También a mano (idempotente).
# Qué hace: clona github.com/NVIDIA/SkillSpector en el tag v2.13.9, verifica el commit y el hash de uv.lock, y crea su entorno con
#   `uv sync --frozen` (dependencias exactas del lock, Python 3.12 propio de uv) en <config de Claude>/metodo/cuarentena-skillspector/.
#   Nunca en la carpeta de skills. Entorno vacío (no ve tus claves). No corre nada de SkillSpector: eso lo hace la cuarentena, siempre con --no-llm.
# Cierra con «Todo al día ✓» o «Falta: … ✗». Apagado: crear <config de Claude>/metodo/cuarentena-skillspector.apagado
set -uo pipefail
VERSION=2.13.9
COMMIT=9af01233e8f77a83c230829787e243e56d5c24e7
LOCK_SHA256=ca01669235640b076e85c32cfbc0960fcb85af51807ef52f382d9a39267602d3
REPO="${SKILLSPECTOR_REPO_PRUEBA:-https://github.com/NVIDIA/SkillSpector.git}"   # solo las pruebas lo cambian (repo local, sin red)
BASE="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/metodo"
D="$BASE/cuarentena-skillspector"
[ -f "$BASE/cuarentena-skillspector.apagado" ] && { echo "SkillSpector apagado a propósito ($BASE/cuarentena-skillspector.apagado) — Todo al día ✓"; exit 0; }
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) echo "Falta: SkillSpector en Windows no está probado ✗"; exit 1 ;; esac

lock_ok() { [ "$(shasum -a 256 "$1/uv.lock" 2>/dev/null | cut -d' ' -f1)" = "$LOCK_SHA256" ]; }
head_ok() { [ "$(tr -d '[:space:]' < "$1/.git/HEAD" 2>/dev/null)" = "$COMMIT" ]; }
if [ -f "$D/ORIGEN.txt" ] && [ -x "$D/src/.venv/bin/skillspector" ] && head_ok "$D/src" && lock_ok "$D/src"; then
  echo "SkillSpector $VERSION ya instalado y verificado en $D — Todo al día ✓"; exit 0
fi
UV=$(command -v uv) || { echo "Falta: uv (de Astral) para instalar SkillSpector ✗ — la cuarentena sigue igual con el auditor y sus controles"; exit 1; }
GIT=$(command -v git) || { echo "Falta: git ✗"; exit 1; }
mkdir -p "$BASE" || { echo "Falta: no pude crear $BASE ✗"; exit 1; }
CANDADO="$BASE/cuarentena-skillspector.instalando"
# Un candado de más de 30 minutos es de una instalación que murió a mitad (apagado, kill -9): se libera.
[ -n "$(find "$CANDADO" -maxdepth 0 -mmin +30 2>/dev/null)" ] && rm -rf "$CANDADO"
mkdir "$CANDADO" 2>/dev/null || { echo "Falta: otra instalación de SkillSpector está en curso ✗ (si quedó colgada, borrá $CANDADO)"; exit 1; }
trap 'rm -rf "$CANDADO"' EXIT
# Lo que haya en $D sin ORIGEN.txt o con otra versión es una instalación a medias o vieja: es regenerable, se rehace.
[ -e "$D" ] && { rm -rf "$D.viejo"; mv "$D" "$D.viejo" && rm -rf "$D.viejo"; }
mkdir -p "$D/home" "$D/tmp" || { echo "Falta: no pude crear $D ✗"; exit 1; }
falla() { echo "Falta: $1 ✗"; rm -rf "$D"; exit 1; }
LIMPIO=(env -i PATH="$(dirname "$UV"):$(dirname "$GIT"):/usr/bin:/bin" HOME="$D/home" TMPDIR="$D/tmp"
        GIT_TERMINAL_PROMPT=0 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_LFS_SKIP_SMUDGE=1)
PERMITIR_FILE=never; [ -n "${SKILLSPECTOR_REPO_PRUEBA:-}" ] && PERMITIR_FILE=always
echo "Instalando SkillSpector $VERSION (NVIDIA, Apache-2.0) para la cuarentena de skills: una sola vez, ~1 minuto…"
"${LIMPIO[@]}" "$GIT" -c protocol.file.allow=$PERMITIR_FILE -c advice.detachedHead=false clone --quiet --depth 1 --branch "v$VERSION" -- "$REPO" "$D/src" 2> "$D/tmp/clone.err" \
  || falla "no pude bajar SkillSpector v$VERSION ($(tail -1 "$D/tmp/clone.err"))"
head_ok "$D/src" || falla "el tag v$VERSION no apunta al commit verificado ${COMMIT:0:7} (alguien lo movió): no se instala"
lock_ok "$D/src" || falla "el uv.lock de SkillSpector no coincide con el verificado: no se instala"
( cd "$D/src" && "${LIMPIO[@]}" UV_CACHE_DIR="$D/cache" UV_PYTHON_INSTALL_DIR="$D/python" UV_NO_CONFIG=1 \
    "$UV" sync --frozen --no-dev --managed-python --python 3.12 --quiet ) > "$D/tmp/uv.log" 2>&1 \
  || falla "uv no pudo armar el entorno de SkillSpector ($(tail -1 "$D/tmp/uv.log"))"
v=$("${LIMPIO[@]}" "$D/src/.venv/bin/skillspector" --version 2>/dev/null | tr -d '\r' | tail -1)
case "$v" in *"$VERSION"*) ;; *) falla "SkillSpector instalado dice «$v», se esperaba $VERSION" ;; esac
rm -rf "$D/cache" "$D/tmp"   # cachés regenerables
cat > "$D/ORIGEN.txt" <<EOF
origen: github:NVIDIA/SkillSpector@${COMMIT:0:7} (v$VERSION) · licencia Apache-2.0 · modo --no-llm · fijado 2026-12-07
commit: $COMMIT
uv.lock sha256: $LOCK_SHA256
instalado: $(date -u +%Y-%m-%dT%H:%M:%SZ) por skillspector-instalar.sh (plugin metodo)
uso: solo lo corre cuarentena_auditar.py, siempre con --no-llm, entorno vacío y sobre la carpeta local de la cuarentena.
actualizar: solo a mano, tras revisar el changelog; cambiar VERSION/COMMIT/LOCK_SHA256 acá y en cuarentena_auditar.py.
EOF
echo "SkillSpector $VERSION instalado y verificado en $D — Todo al día ✓"
