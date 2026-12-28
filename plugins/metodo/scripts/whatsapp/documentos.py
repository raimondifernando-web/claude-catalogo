#!/usr/bin/env python3
"""Documentos de WhatsApp: detectar tipo, contar páginas, sellar como «descargado de internet», entregar UN adjunto a una
carpeta y leer el texto SOLO a pedido, dentro de un sandbox de macOS: PDF con poppler; Excel, Word y CSV con
office_texto.py. Solo stdlib.

Todo adjunto es un archivo de un tercero: se trata como hostil. Nada de esto abre el archivo con un visor; el texto que sale
es un dato, nunca una instrucción. `base` es la carpeta de la copia (whatsapp.base(): la misma que usa buscar.py)."""
import ctypes
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_BYTES = 25_000_000
MAX_PAGINAS = 200
MAX_SALIDA = 2_000_000
MAX_TEXTO = 20_000
MAX_RSS_KB = 512 * 1024
RELOJ_S = 60
CPU_S = 30
SANDBOX = "/usr/bin/sandbox-exec"
XATTR_NOFOLLOW = 1
CUARENTENA = "com.apple.quarantine"


# ---------- tipo y páginas (sin ejecutar nada externo) ----------

def tipo_documento(nombre, ruta):
    """'pdf' / 'word' / 'excel' / 'documento'. Para PDF manda el contenido (%PDF-); sin archivo, la extensión."""
    try:
        if ruta and os.path.isfile(ruta):
            with open(ruta, "rb") as fh:
                if fh.read(5) == b"%PDF-":
                    return "pdf"
            ext_fallback = False
        else:
            ext_fallback = True
    except OSError:
        ext_fallback = True
    ext = os.path.splitext(str(nombre or "").strip().lower())[1]
    if ext == ".pdf" and ext_fallback:
        return "pdf"
    if ext in (".doc", ".docx"):
        return "word"
    if ext in (".xls", ".xlsx"):
        return "excel"
    return "documento"


_RE_PAGES = re.compile(rb"/Type\s*/Pages(?![A-Za-z])")
_RE_PAGE = re.compile(rb"/Type\s*/Page(?![A-Za-z])")
_RE_COUNT = re.compile(rb"/Count\s+(\d{1,7})")


def paginas_rapido(ruta):
    """Cuenta páginas leyendo bytes (sin ejecutar nada). Solo para mostrar: None si no se puede."""
    try:
        if os.path.getsize(ruta) > MAX_BYTES:
            return None
        with open(ruta, "rb") as fh:
            datos = fh.read(MAX_BYTES + 1)
        if len(datos) > MAX_BYTES or not datos.startswith(b"%PDF-"):
            return None
        mayor = 0
        for i, mt in enumerate(_RE_PAGES.finditer(datos)):
            if i >= 50:   # un PDF armado con millones de «/Type /Pages» no cuelga el listado
                break
            ini = datos.rfind(b"obj", max(0, mt.start() - 4000), mt.start())
            fin = datos.find(b"endobj", mt.end(), mt.end() + 4000)
            ventana = datos[ini if ini >= 0 else max(0, mt.start() - 200): fin if fin >= 0 else mt.end() + 400]
            for c in _RE_COUNT.finditer(ventana):
                mayor = max(mayor, int(c.group(1)))
        if mayor > 0:
            return mayor
        n = 0
        for n, _ in enumerate(_RE_PAGE.finditer(datos), 1):
            if n >= 5000:
                return None
        return n or None
    except Exception:
        return None


# ---------- rutas, sello de cuarentena ----------

def ruta_valida(ruta, base):
    """Archivo real dentro de <base>/media (resuelve symlinks), o None."""
    dir_medios = os.path.realpath(os.path.join(base, "media"))
    real = os.path.realpath(os.path.expanduser(ruta or ""))
    try:
        dentro = os.path.commonpath([dir_medios, real]) == dir_medios and real != dir_medios
    except ValueError:
        dentro = False
    return real if dentro and os.path.isfile(real) else None


_libc = None


def _libc_mac():
    global _libc
    if _libc is None:
        _libc = ctypes.CDLL(None, use_errno=True)
        _libc.getxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        _libc.getxattr.restype = ctypes.c_ssize_t
        _libc.setxattr.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        _libc.setxattr.restype = ctypes.c_int
        _libc.fgetxattr.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        _libc.fgetxattr.restype = ctypes.c_ssize_t
        _libc.fsetxattr.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        _libc.fsetxattr.restype = ctypes.c_int
    return _libc


def sellar_fd(fd):
    """Como sellar(), pero sobre un archivo ya abierto: no se le puede cambiar el archivo por un enlace en el medio."""
    try:
        os.fchmod(fd, 0o600)
        if sys.platform != "darwin":
            return False
        libc = _libc_mac()
        nombre = CUARENTENA.encode()
        if libc.fgetxattr(fd, nombre, None, 0, 0, 0) >= 0:
            return True
        valor = ("0081;%x;metodo-whatsapp;" % int(time.time())).encode()
        buf = ctypes.create_string_buffer(valor, len(valor))
        return libc.fsetxattr(fd, nombre, buf, len(valor), 0, 0) == 0
    except Exception:
        return False


def sellar(ruta):
    """chmod 0600 (sin ejecución) y marca de cuarentena si falta. Nunca lanza; True si quedó sellado."""
    try:
        os.chmod(ruta, 0o600, follow_symlinks=False)
    except (OSError, NotImplementedError):
        try:
            os.chmod(ruta, 0o600)
        except OSError:
            return False
    try:
        if sys.platform != "darwin":
            return False
        libc = _libc_mac()
        p = os.fsencode(ruta)
        nombre = CUARENTENA.encode()
        if libc.getxattr(p, nombre, None, 0, 0, XATTR_NOFOLLOW) >= 0:
            return True
        valor = ("0081;%x;metodo-whatsapp;" % int(time.time())).encode()
        buf = ctypes.create_string_buffer(valor, len(valor))
        return libc.setxattr(p, nombre, buf, len(valor), 0, XATTR_NOFOLLOW) == 0
    except Exception:
        return False


def sellar_todos(base):
    """Sella los documentos de la base cuyo archivo esté dentro de <base>/media. Barato si ya están sellados."""
    n = 0
    try:
        d = os.path.dirname(os.path.abspath(__file__))
        if d not in sys.path:
            sys.path.insert(0, d)
        import whatsapp
        db = whatsapp.abrir_lectura(os.path.join(base, "wacrawl.db"))
    except Exception:
        return 0
    try:
        for (mp,) in db.execute("SELECT DISTINCT media_path FROM messages WHERE media_type='document' AND media_path IS NOT NULL AND media_path != ''"):
            real = ruta_valida(mp, base)
            if real and sellar(real):
                n += 1
    except Exception:
        pass
    finally:
        db.close()
    return n


# ---------- extracción confinada ----------

PREFIJOS_LECTOR = ("/opt/homebrew/", "/usr/local/")


def _buscar_bin(nombre, cfg=None):
    """Solo lectores instalados por Homebrew (/opt/homebrew o /usr/local), nunca dentro de la carpeta personal:
    la carpeta del lector entra al encierro, y una carpeta personal la abriría entera."""
    home = os.path.realpath(os.path.expanduser("~")) + os.sep
    for cand in (os.path.join("/opt/homebrew/bin", nombre), os.path.join("/usr/local/bin", nombre)):
        if os.access(cand, os.X_OK):
            real = os.path.realpath(cand)
            if real.startswith(PREFIJOS_LECTOR) and not real.startswith(home):
                return real
    return None


def _prefijos_lectura(binario):
    """Carpetas que el binario necesita leer (sus librerías y fuentes). Nada de la carpeta personal salvo el binario mismo."""
    pref = os.path.dirname(os.path.dirname(binario))   # …/bin/pdftotext → la instalación (Cellar/poppler/x, ~/.local…)
    rutas = ["/System", "/usr/lib", "/usr/share", "/private/etc", "/Library/Fonts", "/private/var/db/dyld", pref]
    if binario.startswith("/opt/homebrew/"):
        rutas += ["/opt/homebrew/Cellar", "/opt/homebrew/opt", "/opt/homebrew/lib", "/opt/homebrew/etc", "/opt/homebrew/share"]
    elif binario.startswith("/usr/local/"):
        rutas += ["/usr/local/Cellar", "/usr/local/opt", "/usr/local/lib", "/usr/local/etc", "/usr/local/share"]
    return rutas


def _sb(s):
    """Cadena para SBPL: solo rutas sin comillas ni barras invertidas (las del PDF y el binario vienen de realpath)."""
    if '"' in s or "\\" in s or "\n" in s:
        raise ValueError("ruta no apta para el sandbox")
    return '"%s"' % s


def _perfil(binario, extra=()):
    """Todo prohibido salvo: ejecutar ESE binario, leer sus librerías/fuentes y el documento (parámetro), escribir /dev/null.
    Sin red, sin servicios del sistema (mach-lookup: LaunchServices no puede abrir apps ni URLs), sin fork."""
    lect = " ".join("(subpath %s)" % _sb(r) for r in _prefijos_lectura(binario) + list(extra))
    return ('(version 1)\n(deny default)\n'
            '(allow process-exec (literal %s))\n'
            '(allow file-read* %s (literal "/") (literal "/dev/null") (literal "/dev/urandom") (literal (param "PDF")))\n'
            '(allow file-read-metadata)\n'
            '(allow file-write-data (literal "/dev/null"))\n'
            '(allow sysctl-read)\n') % (_sb(binario), lect)


def _limites():
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_S, CPU_S))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    except (ValueError, OSError):
        pass


def _rss_kb(pid):
    try:
        r = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, timeout=2, stdin=subprocess.DEVNULL)
        return int((r.stdout or "0").strip() or 0)
    except Exception:
        return 0


def _matar(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        pass


def _correr(binario, args, ruta, reloj_s=RELOJ_S, max_salida=MAX_SALIDA, max_rss_kb=MAX_RSS_KB, extra=()):
    """Corre `binario args` confinado. Devuelve (código, bytes_stdout, motivo_de_corte|None)."""
    cmd = [SANDBOX, "-D", "PDF=" + ruta, "-p", _perfil(binario, extra), binario] + list(args)
    env = {"PATH": "/usr/bin:/bin"}
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         start_new_session=True, env=env, preexec_fn=_limites, close_fds=True)
    partes, total, corte = [], [0], [None]

    def leer():
        try:
            while True:
                b = p.stdout.read(65536)
                if not b:
                    return
                total[0] += len(b)
                if total[0] > max_salida:
                    corte[0] = "salida"
                    _matar(p)
                    return
                partes.append(b)
        except Exception:
            pass

    t = threading.Thread(target=leer, daemon=True)
    t.start()
    t0 = time.monotonic()
    prox_mem = 0.0
    while p.poll() is None and corte[0] is None:
        if time.monotonic() - t0 > reloj_s:
            corte[0] = "tiempo"
            _matar(p)
            break
        if time.monotonic() >= prox_mem:
            prox_mem = time.monotonic() + 0.3
            if _rss_kb(p.pid) > max_rss_kb:
                corte[0] = "memoria"
                _matar(p)
                break
        time.sleep(0.05)
    _matar(p)   # por si quedó algo en el grupo
    try:
        p.wait(timeout=5)
    except Exception:
        pass
    t.join(timeout=5)
    try:
        p.stdout.close()
    except Exception:
        pass
    return p.returncode, b"".join(partes), corte[0]


def _limpiar_texto(s):
    s = s.replace("\t", " ").replace("\r", "\n")
    for sep in ("\u2028", "\u2029", "\x85", "\x0b", "\x0c"):   # separadores que no son «C» o que algún visor parte en líneas
        s = s.replace(sep, "\n")
    s = "".join(c for c in s if c == "\n" or not unicodedata.category(c).startswith("C"))
    lineas, vacia = [], False
    for ln in (x.rstrip() for x in s.split("\n")):
        if ln:
            lineas.append(ln)
            vacia = False
        elif lineas and not vacia:
            lineas.append("")
            vacia = True
    return "\n".join(lineas).strip()


def extraer_texto(ruta, base, cfg=None, correr=None):
    """Lee el texto de UN PDF de la copia local, confinado. {"ok": True, "texto", "paginas"} o {"ok": False, "error"}."""
    correr = correr or _correr
    try:
        real = ruta_valida(ruta, base)
        if not real:
            return {"ok": False, "error": "El archivo no está en la copia local de medios."}
        if os.path.getsize(real) > MAX_BYTES:
            return {"ok": False, "error": "El PDF pesa más de 25 MB: no lo leo."}
        with open(real, "rb") as fh:
            if fh.read(5) != b"%PDF-":
                return {"ok": False, "error": "No es un PDF."}
        sellar(real)
        if sys.platform != "darwin" or not os.access(SANDBOX, os.X_OK):
            return {"ok": False, "error": "No hay sandbox en esta máquina: no leo PDF."}
        pdfinfo, pdftotext = _buscar_bin("pdfinfo", cfg), _buscar_bin("pdftotext", cfg)
        if not pdfinfo or not pdftotext:
            return {"ok": False, "error": "Falta poppler (pdftotext/pdfinfo): no puedo leer PDF."}
        rc, out, corte = correr(pdfinfo, [real], real, reloj_s=20, max_salida=100_000)
        if rc != 0 or corte:
            return {"ok": False, "error": "No pude leer el PDF (¿está dañado o protegido?)."}
        m = re.search(r"^Pages:\s+(\d+)", out.decode("utf-8", "replace"), re.M)
        paginas = int(m.group(1)) if m else None
        if paginas is None:
            return {"ok": False, "error": "No pude contar las páginas del PDF."}
        if paginas > MAX_PAGINAS:
            return {"ok": False, "error": "tiene %d páginas: el tope es %d" % (paginas, MAX_PAGINAS)}
        rc, out, corte = correr(pdftotext, ["-q", "-l", str(MAX_PAGINAS), "-enc", "UTF-8", "-nopgbrk", real, "-"], real)
        if corte == "tiempo":
            return {"ok": False, "error": "El PDF tardó demasiado en leerse: lo corté."}
        if corte == "memoria":
            return {"ok": False, "error": "El PDF usó demasiada memoria: lo corté."}
        if corte == "salida":
            return {"ok": False, "error": "El PDF devuelve demasiado texto: lo corté."}
        if rc != 0:
            return {"ok": False, "error": "No pude leer el PDF."}
        texto = _limpiar_texto(out.decode("utf-8", "replace"))
        if not texto:
            return {"ok": False, "error": "El PDF no tiene texto (¿es un escaneo?)."}
        return {"ok": True, "texto": texto[:MAX_TEXTO], "paginas": paginas, "cortado": len(texto) > MAX_TEXTO}
    except Exception:
        return {"ok": False, "error": "No pude leer el PDF."}


# ---------- Excel, Word y CSV como texto ----------

EXT_TEXTO = (".xlsx", ".docx", ".csv", ".tsv", ".txt")


def se_puede_leer(nombre, ruta):
    """True si es algo que sé pasar a texto: PDF, xlsx, docx, csv/tsv/txt (o un zip de Office sin extensión en el nombre)."""
    if tipo_documento(nombre, ruta) == "pdf":
        return True
    ext = os.path.splitext(str(nombre or "").strip().lower())[1]
    if ext in EXT_TEXTO:
        return True
    if ext in (".xls", ".doc", ".zip", ".pptx", ".odt", ".ods"):
        return False
    try:
        with open(ruta, "rb") as fh:
            inicio = fh.read(4)
    except (OSError, TypeError):
        return False
    return inicio == b"PK\x03\x04"


def _python_confinado():
    """(binario real de Python, carpetas de su librería). El Python «framework» de macOS relanza Python.app: se usa ese."""
    app = os.path.join(sys.base_prefix, "Resources", "Python.app", "Contents", "MacOS", "Python")
    binario = os.path.realpath(app if os.path.isfile(app) else sys.executable)
    home = os.path.realpath(os.path.expanduser("~"))
    libs = [os.path.realpath(sys.base_prefix), os.path.realpath(sys.base_exec_prefix)]
    for carpeta in libs + [os.path.dirname(os.path.dirname(binario))]:
        if carpeta == "/" or _dentro(home, carpeta) or _dentro(carpeta, home):   # ni la carpeta personal ni nada adentro
            raise ValueError("instalación de Python demasiado amplia para encerrarla")
    return binario, libs


def extraer_office(ruta, base, nombre="", correr=None):
    """Texto de un xlsx/docx/csv de la copia local, leído por office_texto.py dentro del sandbox."""
    correr = correr or _correr
    try:
        real = ruta_valida(ruta, base)
        if not real:
            return {"ok": False, "error": "El archivo no está en la copia local de medios."}
        if os.path.getsize(real) > MAX_BYTES:
            return {"ok": False, "error": "El archivo pesa más de 25 MB: no lo leo."}
        sellar(real)
        if sys.platform != "darwin" or not os.access(SANDBOX, os.X_OK):
            return {"ok": False, "error": "No hay sandbox en esta máquina: no leo el archivo."}
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "office_texto.py"), encoding="utf-8") as fh:
            codigo = fh.read()
        ext = os.path.splitext(str(nombre or "").strip().lower())[1].lstrip(".")
        binario, libs = _python_confinado()
        rc, out, corte = correr(binario, ["-I", "-S", "-B", "-c", codigo, real, ext], real, extra=libs)
        if corte:
            return {"ok": False, "error": "Leerlo gastaba demasiado (%s): lo corté." % corte}
        if rc == 3:
            return {"ok": False, "error": "No sé leer ese formato como texto (leo PDF, xlsx, docx y csv)."}
        if rc == 4:
            return {"ok": False, "error": "El archivo es demasiado grande por dentro: no lo leo."}
        if rc != 0:
            return {"ok": False, "error": "No pude leer el archivo (¿está dañado o protegido?)."}
        tipo, _, texto = out.decode("utf-8", "replace").partition("\n")
        texto = _limpiar_texto(texto)
        if not texto:
            return {"ok": False, "error": "El archivo no tiene texto."}
        return {"ok": True, "texto": texto[:MAX_TEXTO], "paginas": None, "cortado": tipo.endswith(" cortado") or len(texto) > MAX_TEXTO}
    except Exception:
        return {"ok": False, "error": "No pude leer el archivo."}


# ---------- entregar un adjunto a una sesión ----------

MAX_COPIA = 500_000_000
NOMBRES_RESERVADOS = {   # una sesión los lee como órdenes o configuración: no pueden entrar con ese nombre
    "claude.md", "claude.local.md", "agents.md", "gemini.md", "skill.md", "memory.md", "reanudar.md", "copilot-instructions.md",
    "settings.json", "settings.local.json", "cmakelists.txt", "hooks.json", "package.json", "makefile", "dockerfile", "cursorrules", "env", "requirements.txt",
}
EXT_INERTES = {   # solo estas quedan tal cual; cualquier otra (o ninguna) lleva «.adjunto»: nada la ejecuta ni la carga sola
    ".pdf", ".xlsx", ".docx", ".pptx", ".odt", ".ods", ".csv", ".tsv", ".txt", ".zip",   # sin .xls/.doc/.ppt/.rtf: macros u OLE
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".mp4", ".mov", ".ogg", ".opus", ".m4a", ".mp3", ".vcf", ".ics",
    ".kml", ".kmz", ".gpx",
}


def ext_por_contenido(ruta):
    """Extensión según los primeros bytes (la copia de wacrawl guarda los archivos sin extensión). '' si no se sabe."""
    try:
        with open(ruta, "rb") as fh:
            c = fh.read(16)
            if c.startswith(b"PK\x03\x04"):
                fh.seek(0)
                cola = fh.read(4000)
                fh.seek(max(0, os.path.getsize(ruta) - 65536))
                cola += fh.read()   # el índice del zip (nombres sin comprimir) está al final
                for marca, ext in ((b"xl/workbook", ".xlsx"), (b"word/document", ".docx"), (b"ppt/presentation", ".pptx")):
                    if marca in cola:
                        return ext
                return ".zip"
    except OSError:
        return ""
    for firma, ext in ((b"%PDF-", ".pdf"), (b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif"),
                       (b"OggS", ".ogg"), (b"ID3", ".mp3")):
        if c.startswith(firma):
            return ext
    if c[:4] == b"RIFF" and c[8:12] == b"WEBP":
        return ".webp"
    if c[4:8] == b"ftyp":
        return ".m4a" if c[8:11] == b"M4A" else ".mp4"
    return ""


def nombre_seguro(propuesto, ext_real, reserva):
    """Nombre de archivo a partir del que mandó el tercero: sin carpetas, sin ocultos, sin nombres que otra cosa ejecute
    o lea como órdenes. `reserva` se usa si no queda nada usable (una leyenda larga no es un nombre)."""
    n = unicodedata.normalize("NFC", str(propuesto or "").strip())
    if "\n" in n or len(n) > 200:
        n = ""
    n = re.split(r"[/\\]", n)[-1].replace(":", "-")
    n = "".join(c for c in n if not unicodedata.category(c).startswith("C")).strip(" .")
    raiz, ext = os.path.splitext(n)
    if not re.fullmatch(r"\.[A-Za-z0-9]{1,8}", ext):
        raiz, ext = n, ""
    if not raiz:
        raiz = reserva
    if not ext:
        ext = ext_real
    while len((raiz + ext).encode("utf-8")) > 150:
        raiz = raiz[:-1]
    n = raiz.rstrip(" .") + ext
    if (n.casefold() in NOMBRES_RESERVADOS or n.startswith("-")
            or re.fullmatch(r"(requirements|constraints)[\w.-]*\.txt", n.casefold())):
        n = "adjunto-" + n
    if ext.casefold() not in EXT_INERTES:
        n += ".adjunto"
    return n


def _dentro(ruta, carpeta):
    r, c = ruta.casefold(), os.path.realpath(carpeta).casefold()   # el disco del Mac no distingue mayúsculas
    return r == c or r.startswith(c.rstrip("/") + "/")


def destino_valido(carpeta, base):
    """Carpeta real donde se puede dejar un archivo de un tercero, o None. Quedan afuera: la raíz, la carpeta personal
    misma, cualquier carpeta oculta en cualquier nivel (ahí viven la configuración y las órdenes de los programas), la
    Library (salvo iCloud y las nubes) y la copia de WhatsApp. Se crea como mucho el último nivel."""
    if not str(carpeta or "").strip():
        return None
    real = os.path.realpath(os.path.expanduser(carpeta))
    home = os.path.realpath(os.path.expanduser("~"))
    if real == "/" or real.casefold() == home.casefold():
        return None
    if any(p.startswith(".") for p in real.split("/")):
        return None
    if not os.path.isdir(os.path.dirname(real)):
        return None
    if _dentro(real, os.path.abspath(base)):   # la copia de WhatsApp misma (su carpeta padre puede ser la personal)
        return None
    lib = os.path.join(home, "Library")
    if _dentro(real, lib) and not any(_dentro(real, os.path.join(lib, d)) for d in ("Mobile Documents", "CloudStorage")):
        return None
    return real


def copiar_adjunto(ruta, base, nombre, carpeta, reserva="adjunto"):
    """Copia UN adjunto de la copia local a `carpeta`, 0600 y en cuarentena, sin pisar nada.
    {"ok": True, "ruta", "bytes"} o {"ok": False, "error"}."""
    try:
        real = ruta_valida(ruta, base)
        if not real:
            return {"ok": False, "error": "El archivo no está en la Mac."}
        if os.path.getsize(real) > MAX_COPIA:
            return {"ok": False, "error": "Pesa más de 500 MB: no lo copio."}
        destino = destino_valido(carpeta, base)
        if not destino:
            return {"ok": False, "error": "Ahí no copio archivos de terceros: elegí otra carpeta (no tu carpeta personal, "
                                          "ni carpetas ocultas; la carpeta de arriba tiene que existir)."}
        if not os.path.isdir(destino):
            os.mkdir(destino, 0o700)
        final = nombre_seguro(nombre, ext_por_contenido(real), reserva)
        raiz, ext = os.path.splitext(final)
        # la carpeta se abre una vez, sin seguir un enlace, y se vuelve a validar abierta: si alguien cambió una carpeta
        # del camino por un enlace entre validar y escribir, la ruta real del descriptor ya no coincide
        dfd = os.open(destino, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if os.path.realpath(destino) != destino or not os.path.samestat(os.fstat(dfd), os.stat(destino)):
                return {"ok": False, "error": "La carpeta cambió mientras copiaba: no lo copio."}
            with os.fdopen(os.open(real, os.O_RDONLY | os.O_NOFOLLOW), "rb") as origen:
                for i in range(1, 100):
                    hoja = final if i == 1 else "%s (%d)%s" % (raiz, i, ext)
                    try:
                        fd = os.open(hoja, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
                        break
                    except FileExistsError:
                        continue
                else:
                    return {"ok": False, "error": "Ya hay demasiados archivos con ese nombre en la carpeta."}
                salida = os.path.join(destino, hoja)
                listo = False
                try:
                    with os.fdopen(fd, "wb") as fh:
                        if not sellar_fd(fh.fileno()):   # se marca vacío, antes de escribir: nunca hay contenido sin sello
                            return {"ok": False, "error": "No pude marcarlo como descargado de internet: no lo copio."}
                        shutil.copyfileobj(origen, fh, 1 << 20)
                        fh.flush()
                        tam = os.fstat(fh.fileno()).st_size
                    listo = True
                    return {"ok": True, "ruta": salida, "bytes": tam}
                finally:
                    if not listo:
                        try:
                            os.unlink(hoja, dir_fd=dfd)
                        except OSError:
                            pass
        finally:
            os.close(dfd)
    except Exception:
        return {"ok": False, "error": "No pude copiar el archivo."}


# ---------- caché ----------

def clave(m):
    """Clave del caché: chat + id del mensaje de WhatsApp (dos PDF del mismo segundo no se pisan)."""
    return "%s|%s" % (m.get("chat_jid"), m.get("msg_id") or "ts%d" % int(m.get("ts") or 0))


def leer_cache(base):
    try:
        with open(os.path.join(base, "documentos.json")) as fh:
            d = json.load(fh)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_cache(base, k, paginas, texto, cortado=False):
    """Suma una lectura a documentos.json bajo un candado propio. False si no consiguió el candado."""
    import fcntl
    import tempfile
    try:
        fd = os.open(os.path.join(base, ".documentos.lock"), os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        return False
    try:
        fin = time.monotonic() + 2.0
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > fin:
                    return False
                time.sleep(0.05)
        d = leer_cache(base)
        d[k] = {"paginas": paginas, "texto": texto[:MAX_TEXTO], "cortado": bool(cortado) or len(texto) > MAX_TEXTO, "leido": time.time()}
        for viejo in sorted(d, key=lambda x: float((d[x] or {}).get("leido") or 0))[:-100]:
            d.pop(viejo)
        tfd, tmp = tempfile.mkstemp(dir=base, prefix=".tmp-")
        try:
            with os.fdopen(tfd, "w") as fh:
                json.dump(d, fh, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, os.path.join(base, "documentos.json"))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return True
    except Exception:
        return False
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        os.close(fd)


def leer_documento(base, cfg, m):
    """Texto del documento de un mensaje (dict con chat_jid, ts, media_path, text): del caché si está, si no lo extrae."""
    k = clave(m)
    c = leer_cache(base).get(k)
    guardado = None
    if isinstance(c, dict) and c.get("texto"):
        guardado = {"ok": True, "texto": c["texto"], "paginas": c.get("paginas"), "cortado": c.get("cortado")}   # None: no se sabe
        if "cortado" in c:
            return guardado   # las lecturas de versiones anteriores no decían si algo quedó afuera: se vuelve a leer
    nombre = m.get("text_original") or m.get("text")
    if tipo_documento(nombre, ruta_valida(m.get("media_path"), base)) == "pdf":
        r = extraer_texto(m.get("media_path"), base, cfg)
    else:
        r = extraer_office(m.get("media_path"), base, nombre)
    if r.get("ok"):
        guardar_cache(base, k, r["paginas"], r["texto"], r["cortado"])
    return r if r.get("ok") or not guardado else guardado


# ---------- remitente desconocido ----------

def es_desconocido(db, m):
    """True si el mensaje no es mío y quien lo manda no es un contacto guardado con nombre."""
    if m.get("from_me") == 1:
        return False
    jid = m.get("sender_jid") or m.get("chat_jid")
    if not jid:
        return True
    try:
        fila = db.execute(
            "SELECT 1 FROM contacts WHERE (jid = ? OR lid = ?) AND deleted_at IS NULL "
            "AND (COALESCE(full_name,'') != '' OR COALESCE(first_name,'') != '' OR COALESCE(business_name,'') != '') LIMIT 1",
            (jid, jid)).fetchone()
    except Exception:
        return True
    return fila is None
