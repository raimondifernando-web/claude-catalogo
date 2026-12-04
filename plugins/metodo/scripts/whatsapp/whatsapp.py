#!/usr/bin/env python3
"""WhatsApp de solo lectura para Claude, en la Mac de quien lo pide. Solo stdlib (Python 3.9+).

Disparador: por intención (skill /metodo:whatsapp: «mirá mi WhatsApp», «qué me escribió X») + automático (el hook de
apertura de sesión corre `auto`, que NO hace nada hasta que la persona aceptó en la ventana de macOS).

Qué hace, en orden:
  estado     dice en una línea en qué punto está (sin aceptar, falta el permiso, lista, apagada…).
  preparar   muestra en pantalla (ventana de macOS) qué se instala y que lo que Claude lea sale a Anthropic; si la
             persona aprieta «Acepto», lo registra y instala: wacrawl 0.4.2 fijado por huella (el mismo binario auditado),
             carpeta privada 0700 fuera de Time Machine y una tarea de launchd que copia WhatsApp cada hora.
  permiso    guía el ÚNICO paso a mano: abre Ajustes › Acceso total al disco y muestra el copiador en Finder.
  actualizar trae lo nuevo de WhatsApp ya (como mucho una vez por minuto) y espera a que termine.
  buscar     busca en la copia (solo lectura): ver buscar.py.
  apagar     para la tarea y la saca; la copia queda (se borra solo si la persona lo pide).
  prender    vuelve a instalar la tarea (si ya había aceptado).
  auto       lo llama el hook: si ya aceptó y falta algo, lo instala en segundo plano; si no aceptó, no hace nada.

Nunca envía mensajes, nunca lee la base de WhatsApp directamente (eso lo hace wacrawl, en su propia copia), nunca
pide el permiso para Claude ni para la Terminal: solo para el copiador.
"""
import datetime
import hashlib
import json
import os
import platform
import plistlib
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

# ---------- lo fijado (auditado 2026-10-07: wacrawl b4971ac, PASS con condiciones; mismo binario que usa quien acompaña) ----------
WACRAWL_VERSION = "0.4.2"
TARBALL_URL = ("https://github.com/openclaw/wacrawl/releases/download/v0.4.2/"
               "wacrawl_0.4.2_darwin_arm64.tar.gz")
TARBALL_SHA256 = "d972f2772e42b1cef4f4d597b37a8a0a1ccde47014dcbabd00a18d81ea4a048f"
BINARIO_SHA256 = "feba9828c31484d22bb86fdd5bf860b9b00a43d34eacb6537bdf9290312bdc7a"
FIRMA_ID = "org.openclaw.wacrawl"
FIRMA_TEAM = "FWJYW4S8P8"
MAX_TARBALL = 20_000_000

LABEL = "local.metodo.whatsapp-copia"
REINTENTO_S = 6 * 3600
INTERVALO_S = 3600
ORIGEN_WHATSAPP = "~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared"
TEXTO_VERSION = 1

TEXTO_ACEPTAR = (
    "WhatsApp para Claude (solo lectura)\n\n"
    "Si aceptás:\n"
    "• Se instala en esta Mac un copiador de WhatsApp (wacrawl 0.4.2, verificado) que hace una copia de solo "
    "lectura cada hora en una carpeta privada, fuera de Time Machine. Nunca manda mensajes.\n"
    "• Claude lee esa copia SOLO cuando vos se lo pedís. Lo que lee (tus mensajes y los de tus contactos) se manda "
    "a Anthropic para poder responderte.\n"
    "• Para leer PDF se instala el lector poppler (si tenés Homebrew).\n"
    "• macOS te va a pedir un permiso (Acceso total al disco) solo para ese copiador: lo das vos.\n"
    "• Se apaga cuando quieras: decile a Claude «apagá WhatsApp»."
)

# Textos del permiso: los usa la ventana de `permiso` y la skill.
TEXTO_PERMISO = (
    "Último paso (lo hacés vos, una sola vez):\n\n"
    "1. En la ventana de Ajustes que se abrió (Acceso total al disco), arrastrá «wacrawl» desde la ventana de "
    "Finder a la lista. Si pide tu contraseña de la Mac, ponela.\n"
    "2. Dejá su interruptor prendido.\n\n"
    "Solo ese archivo: no le des el permiso a Claude ni a la Terminal."
)


# ---------- rutas ----------

def base():
    return os.path.expanduser(os.environ.get("METODO_WHATSAPP_DIR")
                              or "~/Library/Application Support/metodo-whatsapp")


def ruta(*partes):
    return os.path.join(base(), *partes)


def binario():
    return ruta("bin", "wacrawl")


def db():
    return ruta("wacrawl.db")


def dir_agentes():
    return os.path.expanduser(os.environ.get("METODO_WHATSAPP_AGENTES") or "~/Library/LaunchAgents")


def plist_ruta():
    return os.path.join(dir_agentes(), LABEL + ".plist")


def uid():
    return os.getuid()


# ---------- utilidades ----------

def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def guardar_json_0600(p, datos):
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(datos, fh, ensure_ascii=False, indent=1)
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def leer_json(p):
    try:
        with open(p) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def correr(cmd, timeout=60):
    """subprocess sin shell; devuelve (código, salida+errores)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def es_mac():
    return sys.platform == "darwin"


def es_arm():
    return platform.machine() == "arm64"


# ---------- aceptación ----------

def aceptado():
    d = leer_json(ruta("consentimiento.json"))
    return (bool(d.get("acepto")) and d.get("texto_version") == TEXTO_VERSION
            and d.get("texto_sha256") == huella_texto())


def huella_texto():
    return hashlib.sha256(TEXTO_ACEPTAR.encode()).hexdigest()


def registrar_aceptacion():
    os.makedirs(base(), mode=0o700, exist_ok=True)
    os.chmod(base(), 0o700)
    guardar_json_0600(ruta("consentimiento.json"), {
        "acepto": True,
        "fecha": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "medio": "ventana de macOS (botón «Acepto»)",
        "texto_version": TEXTO_VERSION,
        "texto_sha256": huella_texto(),
        "texto": TEXTO_ACEPTAR,
    })


def _applescript_texto(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dialogo(texto, botones, por_defecto, espera_s=300):
    """Ventana nativa de macOS. Devuelve el botón apretado o None (cerró, tardó o no hay pantalla)."""
    lista = "{" + ", ".join(_applescript_texto(b) for b in botones) + "}"
    script = ("display dialog %s with title %s buttons %s default button %s giving up after %d with icon note"
              % (_applescript_texto(texto), _applescript_texto("WhatsApp para Claude"), lista,
                 _applescript_texto(por_defecto), espera_s))
    rc, out = correr(["/usr/bin/osascript", "-e", script], timeout=espera_s + 30)
    if rc != 0 or "gave up:true" in out:
        return None
    for b in botones:
        if ("button returned:" + b) in out:
            return b
    return None


def pedir_aceptacion(dialogo_fn=None):
    """True solo si la persona aprieta «Acepto» en la ventana. Lo registra con fecha y el texto que vio."""
    dialogo_fn = dialogo_fn or dialogo
    r = dialogo_fn(TEXTO_ACEPTAR, ["No acepto", "Acepto"], "No acepto")
    if r == "Acepto":
        registrar_aceptacion()
        return True
    return False


# ---------- otra copia ya instalada (ej. la de quien acompaña) ----------

def otra_copia():
    """Ruta de un plist de launchd ajeno que ya corre wacrawl, o None. Con otra copia andando no se instala una segunda."""
    d = dir_agentes()
    try:
        nombres = sorted(os.listdir(d))
    except OSError:
        return None
    for n in nombres:
        if not n.endswith(".plist") or n == LABEL + ".plist":
            continue
        p = os.path.join(d, n)
        try:
            with open(p, "rb") as fh:
                if b"wacrawl" in fh.read(200_000):
                    return p
        except OSError:
            continue
    return None


# ---------- instalación ----------

def bajar(url, destino, bajar_fn=None):
    """Descarga solo por https (curl del sistema). bajar_fn(url, destino) para las pruebas."""
    if bajar_fn:
        return bajar_fn(url, destino)
    rc, out = correr(["/usr/bin/curl", "-fsSL", "--proto", "=https", "--tlsv1.2", "--max-filesize", str(MAX_TARBALL),
                      "--max-time", "180", "-o", destino, url], timeout=200)
    if rc != 0:
        raise RuntimeError("no pude bajar wacrawl de GitHub (¿hay internet?)")


def extraer_binario(tarball, destino):
    """Saca SOLO el archivo «wacrawl» de primer nivel (regular, sin enlaces ni rutas raras)."""
    with tarfile.open(tarball, "r:gz") as tf:
        cand = [m for m in tf.getmembers() if m.name.lstrip("./") == "wacrawl"]
        if len(cand) != 1 or not cand[0].isreg() or cand[0].size > 100_000_000:
            raise RuntimeError("el paquete de wacrawl no tiene la forma esperada")
        fh = tf.extractfile(cand[0])
        with open(destino, "wb") as out:
            shutil.copyfileobj(fh, out)


def verificar_firma(p, correr_fn=None):
    correr_fn = correr_fn or correr
    rc, out = correr_fn(["/usr/bin/codesign", "-dv", p])
    if "Identifier=" + FIRMA_ID not in out or "TeamIdentifier=" + FIRMA_TEAM not in out:
        raise RuntimeError("la firma de wacrawl no es la esperada")
    rc, out = correr_fn(["/usr/bin/codesign", "--verify", "--strict", p])
    if rc != 0:
        raise RuntimeError("la firma de wacrawl no valida")


def poner_binario(bajar_fn=None, correr_fn=None):
    """Deja bin/wacrawl con la huella auditada. Si ya está y coincide, no baja nada."""
    b = binario()
    if os.path.isfile(b) and not os.path.islink(b) and sha256_archivo(b) == BINARIO_SHA256:
        return False
    os.makedirs(os.path.dirname(b), mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base(), prefix=".bajando-") as tmp:
        tb = os.path.join(tmp, "wacrawl.tar.gz")
        bajar(TARBALL_URL, tb, bajar_fn)
        if os.path.getsize(tb) > MAX_TARBALL or sha256_archivo(tb) != TARBALL_SHA256:
            raise RuntimeError("el paquete bajado no es el auditado (huella distinta): no lo instalo")
        nuevo = os.path.join(tmp, "wacrawl")
        extraer_binario(tb, nuevo)
        if sha256_archivo(nuevo) != BINARIO_SHA256:
            raise RuntimeError("el programa bajado no es el auditado (huella distinta): no lo instalo")
        verificar_firma(nuevo, correr_fn)
        os.chmod(nuevo, 0o700)
        os.replace(nuevo, b)
    return True


def plist_datos():
    return {
        "Label": LABEL,
        # Argumentos directos al binario, sin shell: el permiso de macOS queda atado a ESE archivo.
        "ProgramArguments": [binario(), "--db", db(), "sync", "--copy-media"],
        "StartInterval": INTERVALO_S,
        "RunAtLoad": False,
        "ProcessType": "Background",
        "LowPriorityIO": True,
        "Nice": 10,
        "StandardOutPath": ruta("copia.log"),
        "StandardErrorPath": ruta("copia.log"),
    }


def plist_al_dia():
    try:
        with open(plist_ruta(), "rb") as fh:
            return plistlib.load(fh) == plist_datos()
    except Exception:
        return False


def escribir_plist():
    os.makedirs(dir_agentes(), exist_ok=True)
    tmp = plist_ruta() + ".tmp"
    with open(tmp, "wb") as fh:
        plistlib.dump(plist_datos(), fh)
    os.chmod(tmp, 0o600)
    os.replace(tmp, plist_ruta())


def cargar_tarea(correr_fn=None):
    correr_fn = correr_fn or correr
    dominio = "gui/%d" % uid()
    correr_fn(["/bin/launchctl", "bootout", "%s/%s" % (dominio, LABEL)])
    for _ in range(30):
        if correr_fn(["/bin/launchctl", "print", "%s/%s" % (dominio, LABEL)])[0] != 0:
            break
        time.sleep(1)
    rc, out = correr_fn(["/bin/launchctl", "bootstrap", dominio, plist_ruta()])
    if rc != 0:
        raise RuntimeError("macOS no aceptó la tarea de copia (launchctl bootstrap)")


def preparar_carpeta(correr_fn=None):
    correr_fn = correr_fn or correr
    os.makedirs(base(), mode=0o700, exist_ok=True)
    os.chmod(base(), 0o700)
    for n in ("copia.log",):
        p = ruta(n)
        if not os.path.exists(p):
            open(p, "a").close()
        os.chmod(p, 0o600)
    open(ruta(".metadata_never_index"), "a").close()   # que Spotlight no indexe la copia
    if es_mac():
        correr_fn(["/usr/bin/tmutil", "addexclusion", base()])   # fuera de Time Machine (sin sudo: exclusión pegada a la carpeta)


def poner_poppler(correr_fn=None):
    """Lector de PDF. Solo con Homebrew; si no hay, la lectura de PDF queda apagada y se dice."""
    correr_fn = correr_fn or correr
    if shutil.which("pdftotext") or os.access("/opt/homebrew/bin/pdftotext", os.X_OK):
        return "ya estaba"
    brew = shutil.which("brew") or ("/opt/homebrew/bin/brew" if os.access("/opt/homebrew/bin/brew", os.X_OK) else None)
    if not brew:
        return "sin Homebrew: los PDF no se van a poder leer"
    # Fórmula oficial de Homebrew (core); su versión la fija Homebrew, no este programa.
    rc, _ = correr_fn([brew, "install", "poppler"], timeout=900)
    return "instalado" if rc == 0 else "no se pudo instalar (los PDF no se van a poder leer)"


def instalar(bajar_fn=None, correr_fn=None, poppler=True):
    """Idempotente. Solo con la aceptación registrada. Devuelve líneas de resultado."""
    if not aceptado():
        raise RuntimeError("falta que la persona acepte en la ventana (whatsapp.py preparar)")
    if apagado():
        raise RuntimeError("está apagado a pedido: para volver, whatsapp.py prender")
    if otra_copia():
        raise RuntimeError("ya hay otra copia de WhatsApp andando en esta Mac: no instalo una segunda")
    lineas = []
    preparar_carpeta(correr_fn)
    try:
        import fcntl   # solo Mac/Linux; la pieza es de Mac (en Windows no hay launchd: ver estado())
    except ImportError:
        fcntl = None
    candado = os.open(ruta(".instalar.lock"), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if fcntl:
            fcntl.flock(candado, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(candado)
        raise RuntimeError("ya hay una instalación en curso")
    try:
        return lineas + _instalar(bajar_fn, correr_fn, poppler)
    finally:
        os.close(candado)


def _instalar(bajar_fn, correr_fn, poppler):
    lineas = []
    lineas.append("copiador: " + ("bajado y verificado" if poner_binario(bajar_fn, correr_fn) else "ya estaba, verificado"))
    if not plist_al_dia():
        escribir_plist()
        cargar_tarea(correr_fn)
        lineas.append("tarea de copia: instalada (cada %d min)" % (INTERVALO_S // 60))
    else:
        lineas.append("tarea de copia: ya estaba")
    if poppler:
        lineas.append("lector de PDF: " + poner_poppler(correr_fn))
    return lineas


# ---------- prender / apagar ----------

def apagado():
    return os.path.exists(ruta("apagado"))


def apagar(correr_fn=None):
    correr_fn = correr_fn or correr
    correr_fn(["/bin/launchctl", "bootout", "gui/%d/%s" % (uid(), LABEL)])
    if os.path.exists(plist_ruta()):
        os.unlink(plist_ruta())   # archivo generado por este programa: se rehace con «prender»
    if os.path.isdir(base()):
        open(ruta("apagado"), "a").close()


def prender(bajar_fn=None, correr_fn=None):
    if os.path.exists(ruta("apagado")):
        os.unlink(ruta("apagado"))
    return instalar(bajar_fn, correr_fn)


# ---------- abrir la copia (solo lectura) ----------

class NoSeLee(Exception):
    """La copia existe pero no se puede abrir para leer; el texto va tal cual a la persona."""


def _wal_vacio(ruta_db):
    try:
        return os.path.getsize(ruta_db + "-wal") == 0
    except FileNotFoundError:
        return True  # no hay -wal: todo está en la base
    except OSError:
        return False  # no se puede mirar: no se supone vacío (podría tener cambios pendientes)


def abrir_lectura(ruta_db, conectar=None):
    """Abre la copia de wacrawl en solo lectura, también cuando está en modo WAL.

    Por qué así (probado con bases de prueba, SQLite 3.46): wacrawl deja la base en modo WAL con un `-wal` y un
    `-shm` al lado. Con `mode=ro`, SQLite igual necesita abrir el `-shm` (y crearlo si falta); si no puede —la
    carpeta o ese archivo no se pueden escribir o leer, como pasa en el encierro de la app de escritorio— da
    «unable to open database file». Abrir «normal» + `query_only` falla en los mismos casos (no es el arreglo).
    1) `mode=ro` + `query_only`: nunca escribe datos; es lo normal.
    2) Si falla y el `-wal` está vacío (wacrawl lo vacía al terminar cada copia), todo está en la base:
       `mode=ro&immutable=1` la lee sin tocar `-wal` ni `-shm` y sin candados, con los mismos datos.
    3) Si el `-wal` tiene datos, hay una copia escribiéndose: leer solo la base daría datos a medias, así que se
       dice tal cual y no se adivina.
    Límite: si una copia arranca mientras se lee en modo inmutable, la lectura puede salir incompleta o dar
    «malformed»; nunca escribe, y se vuelve a mirar el -wal después de abrir."""
    conectar = conectar or sqlite3.connect
    uri = pathlib.Path(os.path.abspath(ruta_db)).as_uri()
    try:
        con = conectar(uri + "?mode=ro", uri=True)
        try:
            con.execute("PRAGMA query_only=1")
            con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
            return con
        except Exception:
            con.close()
            raise
    except sqlite3.Error as e:
        primero = e
    if not _wal_vacio(ruta_db):
        raise NoSeLee("la copia se está escribiendo ahora (%s): probá de nuevo en un par de minutos" % primero)
    con = None
    try:
        con = conectar(uri + "?mode=ro&immutable=1", uri=True)
        con.execute("PRAGMA query_only=1")
        con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.Error as e:
        if con is not None:
            con.close()
        raise NoSeLee("%s (y en modo inmutable: %s)" % (primero, e))
    if not _wal_vacio(ruta_db):  # empezó una copia entre que se miró el -wal y se abrió: no mezclar
        con.close()
        raise NoSeLee("la copia se está escribiendo ahora (%s): probá de nuevo en un par de minutos" % primero)
    return con


def probar_lectura(ruta_db):
    """None si la copia se puede leer; si no, el error tal cual."""
    try:
        con = abrir_lectura(ruta_db)
    except NoSeLee as e:
        return str(e)
    try:
        con.execute("SELECT 1 FROM messages LIMIT 1").fetchall()
        return None
    except sqlite3.Error as e:
        return str(e)
    finally:
        con.close()


# ---------- copia a pedido ----------

def corriendo(correr_fn=None):
    correr_fn = correr_fn or correr
    rc, out = correr_fn(["/bin/launchctl", "print", "gui/%d/%s" % (uid(), LABEL)])
    return rc == 0 and "state = running" in out


def actualizar(espera_max_s=240, correr_fn=None, dormir_fn=None):
    """Pide una copia ya y espera. Freno técnico: una por minuto, aunque un mensaje empuje a pedir más."""
    correr_fn = correr_fn or correr
    dormir_fn = dormir_fn or time.sleep
    if apagado() or not os.path.exists(plist_ruta()):
        return False, "la copia de WhatsApp está apagada: muestro lo que ya había"
    est = leer_json(ruta("estado.json"))
    try:
        ultima = float(est.get("pedido") or 0)
    except (TypeError, ValueError):
        ultima = 0
    if 0 <= time.time() - ultima < 60:
        return True, "ya pedí una copia hace menos de un minuto: muestro lo que hay"
    est["pedido"] = time.time()
    guardar_json_0600(ruta("estado.json"), est)
    if not corriendo(correr_fn):
        rc, _ = correr_fn(["/bin/launchctl", "kickstart", "gui/%d/%s" % (uid(), LABEL)])
        if rc != 0:
            return False, "no pude pedir la copia: muestro lo que ya había"
        dormir_fn(3)
    esperado = 0
    while corriendo(correr_fn) and esperado < espera_max_s:
        dormir_fn(5)
        esperado += 5
    if corriendo(correr_fn):
        return False, "la copia sigue en curso: muestro lo que había hasta recién"
    return True, "copia al día"


# ---------- estado ----------

PISTAS_PERMISO = ("operation not permitted", "permission denied", "full disk access", "not permitted",
                  "authorization denied")


def falta_permiso_en_log():
    try:
        with open(ruta("copia.log"), "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 20_000))
            cola = fh.read().decode("utf-8", "replace").lower()
    except OSError:
        return False
    return any(p in cola for p in PISTAS_PERMISO)


def estado():
    """(código, frase). Los códigos los usa la skill para saber qué hacer."""
    if not es_mac():
        return "NO_MAC", "La lectura de WhatsApp solo existe en Mac."
    if not es_arm():
        return "NO_SOPORTADO", ("Esta Mac es Intel: el copiador auditado es solo para Mac con chip Apple. "
                                "No se instala nada.")
    otra = otra_copia()
    if otra:
        return "OTRA_COPIA", "Ya hay otra copia de WhatsApp andando en esta Mac: usá esa; no instalo una segunda."
    if not os.path.isdir(os.path.expanduser(os.environ.get("METODO_WHATSAPP_ORIGEN") or ORIGEN_WHATSAPP)):
        return "SIN_WHATSAPP", "No encuentro WhatsApp de escritorio en esta Mac: instalalo y vinculalo con el teléfono."
    if apagado():
        return "APAGADO", "La copia de WhatsApp está apagada a pedido. Para volver: «prendé WhatsApp»."
    if not aceptado():
        return "SIN_ACEPTAR", "Todavía no aceptaste. Hace falta tu «Acepto» en la ventana de macOS."
    if not (os.path.isfile(binario()) and plist_al_dia()):
        return "SIN_INSTALAR", "Aceptado, pero falta instalar el copiador (se instala solo o con «preparar»)."
    if not os.path.isfile(db()) or os.path.getsize(db()) == 0:
        if falta_permiso_en_log():
            return "FALTA_PERMISO", "Falta el permiso de macOS (Acceso total al disco) para el copiador: un paso tuyo."
        return "SIN_COPIA", ("Todavía no hay copia. Si no diste el permiso de macOS, falta eso; si ya lo diste, "
                             "pedí «actualizá WhatsApp».")
    error = probar_lectura(db())
    if error:
        return "NO_SE_LEE", "Hay copia, pero no se puede leer: %s" % error
    hace = edad_copia_min()
    frase = "Lista. Última copia hace %d min." % hace
    if hace > 2 * INTERVALO_S // 60:
        frase += (" La copia corre cada hora solo mientras la Mac está despierta (dormida o con la tapa cerrada "
                  "se saltea); para traer lo último, pedí «actualizá WhatsApp».")
        codigo = ultimo_codigo_salida()
        if codigo:
            frase += " La última copia terminó con error (código %s): mirá copia.log." % codigo
    return "LISTO", frase


def edad_copia_min():
    """Minutos desde la última escritura de la copia. En modo WAL lo nuevo cae primero en el `-wal` y la base
    cambia de fecha recién cuando se vuelca: se mira la más nueva de las dos (antes solo la base: exageraba)."""
    fechas = []
    for p in (db(), db() + "-wal"):
        try:
            fechas.append(os.path.getmtime(p))
        except OSError:
            pass
    return int((time.time() - max(fechas)) // 60) if fechas else 0


def ultimo_codigo_salida(correr_fn=None):
    """El «last exit code» de la tarea de copia según launchd; None si no se sabe o fue 0."""
    correr_fn = correr_fn or correr
    try:
        rc, out = correr_fn(["/bin/launchctl", "print", "gui/%d/%s" % (uid(), LABEL)])
    except Exception:
        return None
    if rc != 0:
        return None
    for linea in out.splitlines():
        linea = linea.strip()
        if linea.startswith("last exit code ="):
            valor = linea.split("=", 1)[1].strip()
            return None if valor in ("0", "(never exited)") else valor
    return None


# ---------- permiso (el único paso a mano) ----------

def permiso(correr_fn=None, dialogo_fn=None):
    correr_fn = correr_fn or correr
    dialogo_fn = dialogo_fn or dialogo
    if not os.path.isfile(binario()):
        return "Todavía no está el copiador: primero «preparar»."
    correr_fn(["/usr/bin/open", "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"])
    correr_fn(["/usr/bin/open", "-R", binario()])
    r = dialogo_fn(TEXTO_PERMISO, ["Todavía no", "Listo"], "Listo", espera_s=600)
    return "listo" if r == "Listo" else "pendiente"


# ---------- hook de apertura ----------

def auto(lanzar_fn=None):
    """Lo llama el hook al abrir cada sesión. Rápido y callado: solo actúa si la persona ya aceptó."""
    if not (es_mac() and es_arm()) or not aceptado() or apagado() or otra_copia():
        return ""
    if os.path.isfile(binario()) and sha256_archivo(binario()) == BINARIO_SHA256 and plist_al_dia():
        return ""
    intento = leer_json(ruta("estado.json")).get("intento_instalar") or 0
    try:
        if 0 <= time.time() - float(intento) < REINTENTO_S:
            return ""   # un intento por cada 6 h: si falla, no se relanza en cada sesión
    except (TypeError, ValueError):
        pass
    est = leer_json(ruta("estado.json"))
    est["intento_instalar"] = time.time()
    guardar_json_0600(ruta("estado.json"), est)
    lanzar_fn = lanzar_fn or _lanzar_instalacion
    lanzar_fn()
    return "WhatsApp: terminando de instalar el copiador en segundo plano."


def _lanzar_instalacion():
    with open(ruta("instalacion.log"), "a") as log:
        os.chmod(ruta("instalacion.log"), 0o600)
        subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "instalar"], stdin=subprocess.DEVNULL,
                         stdout=log, stderr=log, start_new_session=True, close_fds=True)


# ---------- CLI ----------

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv.pop(0) if argv else "estado"
    try:
        if cmd == "estado":
            c, frase = estado()
            print("%s · %s" % (c, frase))
        elif cmd == "preparar":
            c, frase = estado()
            if c in ("NO_MAC", "NO_SOPORTADO", "OTRA_COPIA", "SIN_WHATSAPP", "APAGADO"):
                print("%s · %s" % (c, frase))
                return 1
            if not aceptado() and not pedir_aceptacion():
                print("NO_ACEPTO · No aceptaste: no se instaló nada.")
                return 1
            for ln in instalar():
                print(ln)
            c, frase = estado()
            print("%s · %s" % (c, frase))
        elif cmd == "instalar":
            for ln in instalar():
                print(ln)
        elif cmd == "permiso":
            print("PERMISO · " + permiso())
        elif cmd == "actualizar":
            ok, frase = actualizar()
            print(("OK · " if ok else "AVISO · ") + frase)
        elif cmd == "buscar":
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import buscar
            return buscar.main(argv)
        elif cmd == "apagar":
            apagar()
            print("APAGADO · La copia de WhatsApp quedó apagada. La copia guardada sigue en la Mac; "
                  "se borra solo si lo pedís.")
        elif cmd == "prender":
            for ln in prender():
                print(ln)
        elif cmd == "auto":
            msg = auto()
            if msg:
                print(msg)
        else:
            print("Uso: whatsapp.py estado|preparar|permiso|actualizar|buscar …|apagar|prender", file=sys.stderr)
            return 2
    except RuntimeError as e:
        print("ERROR · %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
