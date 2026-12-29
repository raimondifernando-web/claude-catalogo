#!/bin/bash
# al-dia-auto.sh — lo llama el hook SessionStart del paquete metodo. Nunca demora el arranque:
# 1) si la puesta al día automática dejó un aviso nuevo, lo dice una vez, en una línea;
# 2) una vez por día corre «Poner todo al día» (al-dia.sh --auto) en segundo plano: proceso aparte, sin terminal,
#    con tope de 30 minutos y una sola corrida a la vez. Si se corta, falla sin explicarse o lleva 5 intentos sin poder
#    confirmar nada (sin internet), también queda dicho: nunca deja de actualizar en silencio. Se apaga creando <config de Claude>/metodo/al-dia.apagado.
D="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/metodo"; mkdir -p "$D" 2>/dev/null || exit 0
S="$(cd "$(dirname "$0")" && pwd)/al-dia.sh"; R="$D/al-dia.resultado"; L="$D/al-dia.corriendo"; V="$D/al-dia.visto"
for F in "$R" "$V" "$D/al-dia.aviso" "$D/al-dia.aviso.visto" "$D/al-dia.sin-apple" "$D/al-dia.sin-confirmar" "$D/al-dia.ultimo"; do [ -L "$F" ] && rm -f "$F"; done   # un enlace ahí pisaría otro archivo
if [ -f "$R" ] && ! grep -q '^ok ' "$R" && [ "$R" -nt "$V" -o ! -f "$V" ]; then
  Q="pedile a Claude que lo revise"; [ -f "$D/buzon.json" ] && Q="contalo por /metodo:buzon"
  echo "Puesta al día automática: $(head -1 "$R" | tr -d '\000-\037\177' | cut -c1-400) Si dice ✗, $Q."; touch "$V"
fi
A="$D/al-dia.aviso"   # novedades que no son fallas (ej. plantilla nueva de tu ficha): una sola vez
if [ -f "$A" ] && [ "$A" -nt "$D/al-dia.aviso.visto" -o ! -f "$D/al-dia.aviso.visto" ]; then
  echo "Puesta al día: $(head -1 "$A" | tr -d '\000-\037\177' | cut -c1-400)"; touch "$D/al-dia.aviso.visto"
fi
[ -f "$D/al-dia.apagado" ] && exit 0
# Windows (F4 del security check 0.35.0): al-dia.sh es de Mac (plutil, Homebrew…); acá solo se aplican, una vez por día, las reglas que bloquean las carpetas de llaves y el apagado de la telemetría de HyperFrames.
case "${METODO_SO_PRUEBA:-$(uname -s 2>/dev/null)}" in
  MINGW*|MSYS*|CYGWIN*)
    [ -z "$(find "$D/deny-windows.ultimo" -mmin -1200 2>/dev/null)" ] || exit 0
    AQUI="$(cd "$(dirname "$0")" && pwd)"
    . "$AQUI/_python-windows.sh" 2>/dev/null || exit 0
    if elegir_python_windows; then
      PYTHONUTF8=1 "${PYC[@]}" "$AQUI/ajustes-windows.py" && touch "$D/deny-windows.ultimo"
    fi
    exit 0 ;;
  Darwin) ;;
  *) exit 0 ;;
esac
if ! xcode-select -p >/dev/null 2>&1; then   # sin las herramientas de Apple, python3 abriría su ventana: se dice una vez por semana
  if [ -z "$(find "$D/al-dia.sin-apple" -mtime -7 2>/dev/null)" ]; then
    echo "Puesta al día automática: no puede correr porque faltan las herramientas de Apple ✗ Pedile a Claude que las instale con vos."; touch "$D/al-dia.sin-apple"
  fi
  exit 0
fi
if [ -d "$L" ]; then   # candado: si el proceso que lo tomó ya no existe, se libera
  P=$(cat "$L/pid" 2>/dev/null)
  # vivo pero de otro programa: tras un reinicio, el número del que lo tomó puede ser de cualquiera
  if { [ -n "$P" ] && ! kill -0 "$P" 2>/dev/null; } || { [ -n "$P" ] && [ -n "$(find "$L" -maxdepth 0 -mmin +60 2>/dev/null)" ] && ! ps -ww -o command= -p "$P" 2>/dev/null | grep -q al-dia; } || { [ -z "$P" ] && [ -n "$(find "$L" -maxdepth 0 -mmin +1 2>/dev/null)" ]; }; then
    if mv "$L" "$L.viejo.$$" 2>/dev/null; then
      if [ "$(cat "$L.viejo.$$/pid" 2>/dev/null)" = "$P" ]; then rm -rf "$L.viejo.$$"
      else mv "$L.viejo.$$" "$L" 2>/dev/null; fi   # otra sesión lo acababa de tomar: se le devuelve
    fi   # sin pid: solo si quedó viejo; mv para no borrar uno recién tomado
  fi
fi
if [ -z "$(find "$D/al-dia.ultimo" -mmin -1200 2>/dev/null)" ] && [ -f "$S" ] && mkdir "$L" 2>/dev/null; then
  touch "$D/al-dia.ultimo"
  /usr/bin/python3 -I - "$S" "$L" "$D/al-dia.log" "$R" <<'PY' >/dev/null 2>&1 || { rm -rf "$L"; echo "no pudo arrancar en esta Mac ✗" > "$R"; }
import os, sys, time, signal
s, l, log, res = sys.argv[1:5]
intentos = os.path.join(os.path.dirname(res), "al-dia.sin-confirmar")   # una línea por corrida que terminó sin decir nada
def anotar(texto):                            # el aviso se ve al abrir la próxima sesión
    import tempfile
    t_fd, t_tmp = tempfile.mkstemp(dir=os.path.dirname(res), prefix=".al-dia-")
    try:
        with os.fdopen(t_fd, "w", encoding="utf-8") as f: f.write(texto + "\n")
        os.replace(t_tmp, res)
    except Exception:
        os.remove(t_tmp); raise
corto = log.replace(os.path.expanduser("~"), "~", 1)
def fecha():
    try: return os.stat(res).st_mtime_ns
    except OSError: return None
antes = fecha()
if os.fork(): sys.exit(0)
os.setsid()                                   # sin terminal: nadie puede pedir datos en la pantalla del usuario
try:
    with open(os.path.join(l, "pid"), "w") as f: f.write(str(os.getpid()))   # el candado tiene dueño antes de lanzar nada
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600); os.fchmod(fd, 0o600)
except OSError as e:
    try: anotar("no pudo empezar ✗ (%s)" % e.strerror)
    except Exception: pass
    import shutil; shutil.rmtree(l, ignore_errors=True); os._exit(1)
os.dup2(os.open(os.devnull, os.O_RDONLY), 0); os.dup2(fd, 1); os.dup2(fd, 2)
pid = os.fork()
if pid == 0:
    os.execv("/bin/bash", ["/bin/bash", s, "--auto"])
fin = time.monotonic() + 1800                      # tope de 30 minutos para TODO el grupo (claude, npm, curl…)
while True:
    hecho, estado = os.waitpid(pid, os.WNOHANG)
    if hecho:
        try:
            if fecha() != antes:              # al-dia.sh dejó su propio resultado: vale ese
                if os.path.exists(intentos): os.remove(intentos)
            elif estado != 0:                 # falló sin dejarlo: se rescata su última línea con ✗
                ult = [x.strip() for x in open(log, encoding="utf-8", errors="replace") if x.lstrip().startswith("✗")]
                anotar(ult[-1][:200] if ult else "se cortó antes de terminar ✗ (detalle en %s)" % corto)
            else:                             # terminó sin poder confirmar (sin internet): recién a los 5 intentos se dice
                with open(intentos, "a") as f: f.write(time.strftime("%Y-%m-%d") + "\n")
                n = sum(1 for _ in open(intentos))
                if n % 5 == 0: anotar("hace %d intentos que no puedo buscar novedades ✗ (¿internet?)" % n)
        except Exception: pass
        break
    if time.monotonic() > fin:               # monotonic: el tiempo con la tapa cerrada no cuenta
        try: anotar("no terminó en 30 minutos ✗ (detalle en %s)" % corto)   # antes de matar: el remate se lleva también a este proceso
        except Exception: pass
        signal.signal(signal.SIGTERM, signal.SIG_IGN)   # el supervisor sobrevive al aviso para poder rematar
        try: os.killpg(os.getpgid(0), signal.SIGTERM)
        except Exception: pass
        time.sleep(10)
        try: os.killpg(os.getpgid(0), signal.SIGKILL)   # también mata a este proceso: el candado lo libera la próxima sesión
        except Exception: pass
        break
    time.sleep(5)
import shutil; shutil.rmtree(l, ignore_errors=True)
PY
fi
exit 0
