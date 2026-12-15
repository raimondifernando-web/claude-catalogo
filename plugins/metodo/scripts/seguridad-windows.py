#!/usr/bin/env python3
"""seguridad-windows.py — en Windows, lanza el chequeo de seguridad mensual (seguridad.py correr) en segundo plano.

Es el par de lo que seguridad-auto.sh hace en Mac con os.fork, que el Python de Windows no tiene. Solo biblioteca estándar.
Disparador: automático, desde seguridad-auto.sh (hook SessionStart) y solo en Windows.

  seguridad-windows.py lanzar <config de Claude>/metodo      vuelve enseguida: deja el supervisor corriendo aparte
  seguridad-windows.py supervisar <config de Claude>/metodo  uso interno: corre el chequeo con tope de 15 minutos

El candado se libera por antigüedad y no mirando si el proceso vive: en Windows, os.kill(pid, 0) no pregunta, MANDA Ctrl+C.
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MES = 30 * 24 * 3600
TOPE = 900                  # 15 minutos, igual que en Mac
CANDADO_VIEJO = TOPE + 300  # ninguna corrida sana dura tanto
REINTENTO = 24 * 3600       # una corrida cortada se reintenta como mucho una vez por día
INTENTOS = 3                # cortes seguidos; después espera al mes siguiente en vez de insistir todos los días
AQUI = Path(__file__).resolve().parent


def edad(ruta):
    """Segundos desde el último cambio, o None si no existe. Una fecha en el futuro cuenta como vieja."""
    try:
        e = time.time() - ruta.stat().st_mtime
    except OSError:
        return None
    return e if e > -60 else float("inf")


def marca_de(ruta):
    """Identifica esta versión del archivo (cambia cada vez que se reemplaza), o None si no existe."""
    try:
        s = ruta.stat()
    except OSError:
        return None
    return s.st_mtime_ns, s.st_ino


def anotar(d, texto):
    """Deja la línea que seguridad-auto.sh muestra una vez al abrir."""
    fd, tmp = tempfile.mkstemp(dir=str(d), prefix=".seguridad-")
    with os.fdopen(fd, "wb") as f:
        f.write((texto + "\n").encode("utf-8"))
    os.replace(tmp, str(d / "seguridad.resultado"))


def cortes_seguidos(d):
    """Cuántas corridas seguidas se cortaron, contando esta. Si el contador no se puede leer, empieza de nuevo; si no se
    puede escribir, cuenta como el último intento: sin contador, insistiría todos los días para siempre."""
    ruta = d / "seguridad.cortes"
    try:
        n = int(ruta.read_text(encoding="ascii")) + 1
    except (OSError, ValueError):
        n = 1
    try:
        ruta.write_text(str(n), encoding="ascii")
    except OSError:
        return INTENTOS
    return n


def argumentos_de_fondo():
    if os.name != "nt":   # solo para las pruebas en Mac y Linux
        return [{"start_new_session": True}]
    # Consola propia y oculta: la heredan git y gh, así no aparece ninguna ventana negra. Se intenta además salir del
    # grupo de procesos de Claude Code (si no, cerrarlo cortaría el chequeo); si Windows no deja, se lanza igual.
    base = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    return [{"creationflags": base | subprocess.CREATE_BREAKAWAY_FROM_JOB}, {"creationflags": base}]


def lanzar(d):
    ultimo, candado = edad(d / "seguridad.ultimo"), d / "seguridad.corriendo"
    e = edad(candado)
    if e is not None:   # se mira ANTES que el mes: uno viejo es una corrida que se cortó (PC apagada, Claude cerrado)
        if e <= CANDADO_VIEJO or (ultimo is not None and ultimo < REINTENTO):
            return 0    # sigue corriendo, o ya se probó hoy: el candado queda y mañana se reintenta
        viejo = d / "seguridad.corriendo.viejo.{}".format(os.getpid())
        try:
            os.replace(str(candado), str(viejo))
        except OSError:
            return 0
        shutil.rmtree(str(viejo), ignore_errors=True)
        if cortes_seguidos(d) >= INTENTOS:
            (d / "seguridad.ultimo").touch()
            try:
                (d / "seguridad.cortes").unlink()
            except OSError:
                pass
            anotar(d, "el chequeo se cortó y no insiste ✗ (vuelve a probar en un mes)")
            return 0
        # Se ve solo si el reintento también se corta: si termina, deja su propio resultado encima.
        anotar(d, "el chequeo se cortó antes de terminar ✗ (se reintenta solo, una vez por día)")
    elif ultimo is not None and ultimo < MES:
        return 0
    try:
        candado.mkdir()   # dos aperturas a la vez: gana una. En el peor caso corren dos, y las dos solo leen
    except OSError:
        return 0
    (d / "seguridad.ultimo").touch()
    for extra in argumentos_de_fondo():
        try:
            # cwd = la carpeta del método: Windows busca «git» primero en la carpeta actual, y la del proyecto es ajena
            subprocess.Popen([sys.executable, "-I", str(AQUI / "seguridad-windows.py"), "supervisar", str(d)],
                             cwd=str(d), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, **extra)
            return 0
        except OSError:
            continue
    shutil.rmtree(str(candado), ignore_errors=True)
    anotar(d, "el chequeo no pudo arrancar ✗")
    return 1


def cortar(proceso):
    """Corta el chequeo y lo que haya lanzado (un git trabado en un disco de red seguiría vivo)."""
    try:
        if os.name == "nt":
            taskkill = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "taskkill.exe")
            subprocess.run([taskkill, "/T", "/F", "/PID", str(proceso.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
        else:
            os.killpg(proceso.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    proceso.kill()
    proceso.wait(timeout=30)


def supervisar(d):
    # Llegar hasta el final, bien o mal, corta la serie de corridas interrumpidas.
    candado, resultado, registro = d / "seguridad.corriendo", d / "seguridad.resultado", d / "seguridad.log"
    antes = marca_de(resultado)   # lanzar pudo dejar recién su propio aviso: ese no cuenta como resultado del chequeo
    codigo = 1
    try:
        banderas = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(str(registro), banderas, 0o600), "wb") as log:
            entorno = dict(os.environ, CLAUDE_CONFIG_DIR=str(d.parent), NoDefaultCurrentDirectoryInExePath="1")
            p = subprocess.Popen([sys.executable, "-I", str(AQUI / "seguridad.py"), "correr"], cwd=str(d), env=entorno,
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=os.name != "nt")
            try:
                codigo = p.wait(timeout=TOPE)
            except subprocess.TimeoutExpired:
                cortar(p)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        if codigo != 0 and marca_de(resultado) in (None, antes):   # se cortó o falló sin dejar resultado: que se vea al abrir
            anotar(d, "el chequeo no terminó ✗ (detalle en {})".format(registro))
        (d / "seguridad.cortes").unlink()
    except OSError:   # no había serie de cortes (lo normal) o no se pudo borrar
        pass
    finally:
        # Primero salir de la carpeta y después sacar el candado: en Windows, la carpeta donde está parado un programa
        # queda tomada, y «sin candado» tiene que querer decir que ya no la usa nadie.
        try:
            os.chdir(d.anchor)
        except OSError:
            pass
        shutil.rmtree(str(candado), ignore_errors=True)
    return 0


def main(argv):
    if len(argv) != 2 or argv[0] not in ("lanzar", "supervisar"):
        return 2
    d = Path(argv[1]).resolve()
    if not (d / "seguridad.json").is_file() or (d / "seguridad.apagado").exists():
        return 0
    return lanzar(d) if argv[0] == "lanzar" else supervisar(d)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
