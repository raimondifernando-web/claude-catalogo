#!/bin/bash
# Disparador: automático — hook SessionStart del plugin metodo. Termina de instalar la copia de WhatsApp de solo
# lectura SOLO si la persona ya apretó «Acepto» en la ventana de macOS (whatsapp/whatsapp.py preparar). Sin esa
# aceptación sale enseguida sin hacer nada. Nunca lee mensajes. Se apaga con «apagá WhatsApp» (whatsapp.py apagar).
[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || exit 0
BASE="${METODO_WHATSAPP_DIR:-$HOME/Library/Application Support/metodo-whatsapp}"
[ -f "$BASE/consentimiento.json" ] || exit 0
[ -f "$BASE/apagado" ] && exit 0
xcode-select -p >/dev/null 2>&1 || exit 0
exec /usr/bin/python3 -I "$(dirname "$0")/whatsapp/whatsapp.py" auto
