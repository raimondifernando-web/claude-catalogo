#!/usr/bin/env python3
"""¿Este REANUDAR.md lo escribió Claude en ESTA máquina? Lo decide un programa; a la persona nunca se le pregunta.

Disparador: automático — ediciones.py (hook PostToolUse) y PostToolUseFailure llaman a `registrar` cada vez que una sesión toca un
REANUDAR.md; contexto-reanudar.py (hook de arranque) corre `heredar` una sola vez y consulta `confiable`. También lo usan
arrancar-check.py y `cerrar-check.py --anotar`. Pruebas: tests/test_reanudar_confianza.py.

Qué cuida: el texto de un REANUDAR.md entra solo al arranque de la sesión; uno que llegó con un repo, un zip o un `git pull` podría traer
instrucciones ajenas. Por eso se anota la huella (sha256) del que escribió una sesión de acá, y solo ese se muestra.

Cuándo se anota (`registrar`), por el CONTENIDO y no por la ruta:
  Write    el archivo quedó igual a lo que escribió la sesión.
  Edit     lo que había antes ya era confiable (editar una nota ajena no la vuelve propia).
  Bash     cada palabra nueva sale del propio comando; el resto ya estaba en la última versión confiable de esa ruta. Un `git pull`, un
           `unzip` o un `cp` traen texto que no está en el comando: no se anotan.
Las notas que ya existían (`heredar`, una vez por máquina) piden una prueba de que nacieron acá; ver `nacio_aca`.
Mover o renombrar la carpeta y abrir una copia de trabajo no cambian la huella: siguen andando.

Archivos, todos en la carpeta de Claude de la persona (nunca se lee una lista que traiga el proyecto):
  reanudar-confiables.txt         «sha256  fecha  ruta», 0600
  reanudar-confiables.d/<sha256>  copia de la última versión de cada ruta, para comparar la próxima edición; 0600, fuera de git
  reanudar-confiables.d/.heredado ya se miraron las notas anteriores a este control
Se importa por ruta de archivo (importlib): los hooks pueden correr con `python -I`. Python 3.9+, sin dependencias."""
import datetime
import difflib
import functools
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

NOMBRE = "REANUDAR.md"
RELATIVAS = (os.path.join(".claude", "prompts", NOMBRE), NOMBRE)
TOPE_LECTURA = 2_000_000
TOPE_COPIA = 200_000
MAX_LINEAS = 200           # la lista se poda sola acá; las versiones viejas del kit cortan en 300
DIAS_VERSION_VIEJA = 60    # una versión anterior de la misma nota puede seguir viva en otra copia de trabajo
SEGUNDOS_HEREDAR = 8
SALTEAR = {"node_modules", "venv", "__pycache__", "Library", "site-packages"}


def config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def _lista():
    return os.path.join(config(), "reanudar-confiables.txt")


def _copias():
    return os.path.join(config(), "reanudar-confiables.d")


def huella(crudo):
    return hashlib.sha256(crudo).hexdigest()


def leer(ruta):
    with open(ruta, "rb") as f:
        return f.read(TOPE_LECTURA)


# ---------- la lista ----------

def _entradas():
    """[(sha256, fecha, ruta)]; tolera líneas de dos columnas y basura."""
    res = []
    try:
        with open(_lista(), encoding="utf-8", errors="replace") as f:
            for l in f:
                p = l.rstrip("\n").split("  ", 2)
                if re.fullmatch(r"[0-9a-f]{64}", p[0]):
                    res.append((p[0], p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else ""))
    except OSError:
        pass
    return res


def _dentro(hijo, padre):
    return hijo == padre or hijo.startswith(padre.rstrip(os.sep) + os.sep)


def es_enlace(ruta, carpeta):
    """True si la nota, o una carpeta entre ella y `carpeta`, es un enlace: lo que hay detrás puede cambiar sin que nadie lo note."""
    return os.path.realpath(ruta) != os.path.join(os.path.realpath(carpeta), os.path.relpath(ruta, carpeta))


def confiable(crudo, ruta=None, carpeta=None):
    """Recibe los mismos bytes que se van a mostrar (no vuelve a abrir el archivo). Con `ruta` y `carpeta` rechaza además los enlaces y una
    carpeta de Claude que esté adentro del proyecto (sería la lista del propio repo). Ante la duda, False."""
    try:
        if ruta and carpeta:
            c, casa = os.path.realpath(carpeta), os.path.realpath(os.path.expanduser("~"))
            base = os.path.realpath(config())
            if es_enlace(ruta, carpeta) or (_dentro(base, c) and base != os.path.join(casa, ".claude")):
                return False
        h = huella(crudo)
        return any(e[0] == h for e in _entradas())
    except Exception:
        return False


class _Candado:
    """Un archivo que se crea solo si no existe (anda igual en Windows). Espera hasta 2 s; uno de más de 10 s quedó de un corte."""
    def __enter__(self):
        self.p, self.mio, fin = _lista() + ".candado", False, time.time() + 2
        while time.time() < fin:
            try:
                os.close(os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                self.mio = True
                break
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.p) > 10:
                        os.unlink(self.p)
                        continue
                except OSError:
                    pass
                time.sleep(0.03)
            except OSError:
                break
        return self

    def __exit__(self, *a):
        if self.mio:
            try:
                os.unlink(self.p)
            except OSError:
                pass


def _escribir(destino, datos):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), prefix=".reanudar-confiables.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
        os.chmod(tmp, 0o600)
        os.replace(tmp, destino)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _podar(ent, hoy):
    """Saca versiones reemplazadas de más de 60 días y, si aun así sobran, primero las reemplazadas, después las de rutas que ya no están."""
    ultima = {e[2]: i for i, e in enumerate(ent) if e[2]}
    vieja = (hoy - datetime.timedelta(days=DIAS_VERSION_VIEJA)).isoformat()
    ent = [(e, bool(e[2]) and ultima[e[2]] != i) for i, e in enumerate(ent)]
    ent = [(e, r) for e, r in ent if not (r and e[1] < vieja)]
    sobran = len(ent) - MAX_LINEAS
    if sobran > 0:
        orden = sorted(range(len(ent)), key=lambda i: (0 if ent[i][1] else 1 if not os.path.isfile(ent[i][0][2]) else 2, i))
        fuera = set(orden[:sobran])
        ent = [x for i, x in enumerate(ent) if i not in fuera]
    return [e for e, _ in ent]


def anotar(notas):
    """Anota [(bytes, ruta)] como escritas acá. Una huella = una línea; la más nueva, al final."""
    if not notas:
        return
    os.makedirs(_copias(), mode=0o700, exist_ok=True)
    ignorar = os.path.join(_copias(), ".gitignore")
    if not os.path.isfile(ignorar):
        _escribir(ignorar, b"*\n")      # si la carpeta de Claude tiene respaldo en git, las copias no van
    hoy = datetime.date.today()
    with _Candado():
        ent = _entradas()
        for crudo, ruta in notas:
            h, real = huella(crudo), os.path.realpath(ruta)
            if "\n" in real or "\r" in real:
                continue
            ent = [e for e in ent if e[0] != h] + [(h, hoy.isoformat(), real)]
            if len(crudo) <= TOPE_COPIA:
                _escribir(os.path.join(_copias(), h), crudo)
        ent = _podar(ent, hoy)
        _escribir(_lista(), "".join("  ".join(x for x in e if x) + "\n" for e in ent).encode("utf-8"))
        vivas = {e[2]: e[0] for e in ent}.values()
        for n in os.listdir(_copias()):
            if re.fullmatch(r"[0-9a-f]{64}", n) and n not in vivas:
                os.unlink(os.path.join(_copias(), n))


def refrescar(crudo, ruta):
    """Al mostrar una nota confiable: si la carpeta se movió, anota la ruta nueva; si falta la copia para comparar, la guarda."""
    try:
        h = huella(crudo)
        e = next(e for e in _entradas() if e[0] == h)
        if not os.path.isfile(e[2]) or not os.path.isfile(os.path.join(_copias(), h)):
            anotar([(crudo, e[2] if os.path.isfile(e[2]) else ruta)])
    except Exception:
        pass


# ---------- lo que escribe una sesión ----------

def _palabras(t):
    return re.findall(r"\w+", t.lower())


def _neutra(p):
    """Números, fechas y commits: un comando los calcula y no dicen nada por sí solos."""
    return bool(re.fullmatch(r"[\d_]+|(?=.*\d)[0-9a-f]{7,40}", p))


def sale_del_comando(nuevo, viejo, comando):
    """True si todo lo que `nuevo` agrega sobre `viejo` está escrito en el comando, en tramos seguidos (no palabra suelta por palabra suelta)."""
    comando = re.sub(r"\\(.)", r"\1", re.sub(r"\\[nrt]", " ", comando), flags=re.S)
    pajar = " " + " ".join(_palabras(comando)) + " "
    for linea in _agregado(nuevo, viejo):
        i, tramos = 0, 0
        while i < len(linea):
            if _neutra(linea[i]):
                i += 1
                continue
            j = i
            while j < len(linea) and " " + " ".join(linea[i:j + 1]) + " " in pajar:
                j += 1
            if j == i:
                return False
            tramos, i = tramos + 1, j
        if tramos > 2 + len(linea) // 5:
            return False
    return True


def _agregado(nuevo, viejo):
    """Las palabras de `nuevo` que no vienen de `viejo`, en tramos cortados por renglón."""
    ya = {" ".join(_palabras(l)) for l in viejo.splitlines()}
    n = [(p, i) for i, l in enumerate(nuevo.splitlines()) if " ".join(_palabras(l)) not in ya for p in _palabras(l)]
    presentes = {" ".join(_palabras(l)) for l in nuevo.splitlines()}
    v = [p for l in viejo.splitlines() if " ".join(_palabras(l)) not in presentes for p in _palabras(l)]
    for op, _, _, a, b in difflib.SequenceMatcher(None, v, [p for p, _ in n], autojunk=False).get_opcodes():
        if op in ("equal", "delete"):
            continue
        tramo = []
        for k in range(a, b):
            if tramo and n[k][1] != n[k - 1][1]:
                yield tramo
                tramo = []
            tramo.append(n[k][0])
        if tramo:
            yield tramo


def _nombradas(cmd, cwd):
    """Los REANUDAR.md que un comando pudo tocar: los que nombra, los de las carpetas a las que entra y los ya anotados que cambiaron recién."""
    abrir = lambda p: os.path.expanduser(p.strip("'\"").replace("${HOME}", "~").replace("$HOME", "~"))
    bases = [cwd]
    for m in re.finditer(r"\bcd\s+(\"[^\"]+\"|'[^']+'|(?:\\.|[^\s;&|])+)", cmd):
        bases.append(os.path.join(bases[-1], abrir(re.sub(r"\\(.)", r"\1", m.group(1)))))
    res = [os.path.join(b, r) for b in bases for r in RELATIVAS]
    for m in re.finditer(r"\"([^\"\n]*REANUDAR\.md)\"|'([^'\n]*REANUDAR\.md)'|((?:\\.|[^\s'\"<>|;&()=])*REANUDAR\.md)", cmd):
        p = abrir(re.sub(r"\\(.)", r"\1", m.group(1) or m.group(2) or m.group(3)))
        res += [os.path.join(b, p) for b in bases]
    for _, _, ruta in _entradas():
        try:
            if ruta and time.time() - os.path.getmtime(ruta) < 3600:
                res.append(ruta)
        except OSError:
            pass
    vistas = {}
    for p in res:
        if os.path.basename(p) == NOMBRE and os.path.isfile(p):
            vistas.setdefault(os.path.realpath(p), os.path.normpath(p))
    return list(vistas.values())


def _carpeta_de(ruta):
    """La carpeta de trabajo a la que pertenece una nota."""
    d = os.path.dirname(ruta)
    return os.path.dirname(os.path.dirname(d)) if d.endswith(os.path.join(".claude", "prompts")) else d


def registrar(entrada):
    """Recibe el JSON del hook PostToolUse. Nunca imprime."""
    ti, herr = entrada.get("tool_input") or {}, entrada.get("tool_name") or ""
    cwd = entrada.get("cwd") if isinstance(entrada.get("cwd"), str) else os.getcwd()
    nuevas = []
    if herr in ("Write", "Edit", "MultiEdit"):
        ruta = os.path.normpath(os.path.join(cwd, str(ti.get("file_path") or "")))
        if os.path.basename(ruta) != NOMBRE or not os.path.isfile(ruta) or es_enlace(ruta, _carpeta_de(ruta)):
            return
        crudo = leer(ruta)
        if herr == "Write":
            igual = lambda b: b.replace(b"\r\n", b"\n").rstrip(b"\n")
            if isinstance(ti.get("content"), str) and igual(crudo) == igual(ti["content"].encode("utf-8")):
                nuevas.append((crudo, ruta))
        else:
            r = entrada.get("tool_response")
            previo = r.get("originalFile") if isinstance(r, dict) else None
            candidatos = [previo] if isinstance(previo, str) else []
            if isinstance(ti.get("old_string"), str) and ti.get("new_string"):   # sin el original a mano: deshacer el cambio
                candidatos.append(crudo.decode("utf-8", "replace").replace(ti["new_string"], ti["old_string"], -1 if ti.get("replace_all") else 1))
            if any(confiable(x.encode("utf-8")) for c in candidatos for x in (c, c.replace("\r\n", "\n"), c.replace("\n", "\r\n"))):
                nuevas.append((crudo, ruta))
    elif herr in ("Bash", "PowerShell") and isinstance(ti.get("command"), str) and "REANUDAR" in ti["command"]:
        ultimas = {e[2]: e[0] for e in _entradas()}
        for ruta in _nombradas(ti["command"], cwd):
            if es_enlace(ruta, _carpeta_de(ruta)):
                continue
            crudo = leer(ruta)
            if confiable(crudo) or len(crudo) > TOPE_COPIA:
                continue
            try:
                viejo = leer(os.path.join(_copias(), ultimas[os.path.realpath(ruta)])).decode("utf-8", "replace")
            except (KeyError, OSError):
                viejo = ""
            if sale_del_comando(crudo.decode("utf-8", "replace"), viejo, ti["command"]):
                nuevas.append((crudo, ruta))
    anotar(nuevas)


# ---------- las notas que ya existían cuando llegó este control ----------

def _git(c, *a, entrada=None):
    """Sin correr nada que traiga la configuración del repo (fsmonitor, hooks)."""
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull, "-C", c, *a],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3, input=entrada)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def actividad():
    """({carpeta: primera vez que se usó Claude ahí}, {carpeta: [sus conversaciones]}), según el historial de Claude en esta máquina."""
    act, charlas = {}, {}

    def ver(p, t):
        if isinstance(p, str) and p and (p not in act or t < act[p]):
            act[p] = t
    try:
        with open(os.path.join(config(), "history.jsonl"), encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    d = json.loads(l)
                    ver(d.get("project"), d["timestamp"] / 1000)
                except Exception:
                    continue
    except OSError:
        pass
    for a in glob.glob(os.path.join(glob.escape(config()), "projects", "*", "*.jsonl")):
        try:
            with open(a, encoding="utf-8", errors="replace") as f:
                for _, l in zip(range(40), f):
                    if '"cwd"' in l:
                        d = json.loads(l)
                        if d.get("timestamp") and isinstance(d.get("cwd"), str):
                            charlas.setdefault(d["cwd"], []).append(a)
                            ver(d.get("cwd"), datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp())
                            break
        except Exception:
            continue
    casa, temporales = os.path.realpath(os.path.expanduser("~")), {os.path.realpath(t) for t in (tempfile.gettempdir(), "/tmp")}
    return {p: t for p, t in act.items() if os.path.isdir(p) and not _dentro(casa, os.path.realpath(p))
            and not any(_dentro(os.path.realpath(p), t) for t in temporales)}, charlas


def _bajada(ruta):
    """True si el sistema la marcó como bajada de internet, o si salió de un zip o tar: esos guardan la hora en segundos enteros (una escritura de
    acá trae fracción) y la ficha del archivo es posterior. La ficha sola no alcanza: una actualización del sistema la cambia en todo el disco."""
    st = os.stat(ruta)
    if st.st_mtime_ns % 1_000_000_000 == 0 and st.st_ctime - st.st_mtime > 5:
        return True
    if sys.platform == "darwin":
        try:
            return subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", ruta], capture_output=True, timeout=3).returncode == 0
        except Exception:
            return False
    return sys.platform == "win32" and os.path.exists(ruta + ":Zone.Identifier")


def la_escribio_una_charla(crudo, charlas, fin):
    """True si en una conversación guardada de esa carpeta figura el comando o la escritura que dejó esta nota."""
    texto = crudo.decode("utf-8", "replace")
    for a in sorted(charlas, key=os.path.getmtime, reverse=True):
        with open(a, "rb") as f:
            for l in f:
                if time.time() > fin:
                    return False
                if b"REANUDAR" not in l or b'"tool_use"' not in l:
                    continue
                try:
                    partes = json.loads(l)["message"]["content"]
                except Exception:
                    continue
                for b in partes if isinstance(partes, list) else []:
                    i = b.get("input") if isinstance(b, dict) and b.get("type") == "tool_use" else None
                    if not isinstance(i, dict):
                        continue
                    escrito = i.get("command") or (i.get("content") if os.path.basename(str(i.get("file_path"))) == NOMBRE else None)
                    if isinstance(escrito, str) and len(escrito) > len(texto) // 2 and sale_del_comando(texto, "", escrito):
                        return True
    return False


@functools.lru_cache(maxsize=None)
def _correo():
    return (_git(os.path.expanduser("~"), "config", "--global", "user.email") or "").strip().lower()   # el del repo podría venir adentro de un zip


@functools.lru_cache(maxsize=None)
def _commits_de_aca(comun):
    """{commit: ¿es firme?} hechos en este disco según el registro local de git (no viaja al clonar). «Inicial» y «amend» no son firmes: pueden
    guardar por primera vez algo que vino de afuera. Los de unir o traer no cuentan."""
    res, correo = {}, _correo()
    for a in glob.glob(os.path.join(glob.escape(comun), "logs", "**"), recursive=True) + glob.glob(os.path.join(glob.escape(comun), "worktrees", "*", "logs", "HEAD")):
        if not os.path.isfile(a):
            continue
        with open(a, encoding="utf-8", errors="replace") as f:
            for l in f:
                izq, _, msg = l.partition("\t")
                m = re.match(r"\S+ ([0-9a-f]{40,64}) .*<([^>]*)> \d+", izq)
                t = re.match(r"commit(?: \((initial|amend)\))?:", msg)
                if m and t and correo and m.group(2).lower() == correo:
                    res[m.group(1)] = res.get(m.group(1), False) or not t.group(1)
    return res


def nacio_aca(ruta, carpeta, act):
    """¿Hay prueba de que esta nota, anterior al control, se escribió en esta máquina? Si git la conoce: un commit hecho acá la introdujo.
    Si git no la conoce (o no hay git): Claude ya se había usado en esa misma carpeta antes de que la nota existiera. Nunca si parece bajada."""
    if es_enlace(ruta, carpeta) or _bajada(ruta):
        return False
    crudo, fecha = leer(ruta), os.path.getmtime(ruta)
    usada_antes = carpeta in act and act[carpeta] < fecha
    lugar = (_git(carpeta, "rev-parse", "--show-toplevel", "--git-common-dir") or "").splitlines()
    if len(lugar) != 2:
        return usada_antes
    top, comun = lugar[0], os.path.realpath(os.path.join(carpeta, lugar[1]))
    rel = os.path.relpath(os.path.realpath(ruta), os.path.realpath(top)).replace(os.sep, "/")
    blobs = {hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest() for b in (crudo, crudo.replace(b"\r\n", b"\n"))}
    cs = _commits_de_aca(comun)
    orden = [(c, p) for c in cs for p in ("", "^1", "^2")]
    if orden and "\n" not in rel:
        out = (_git(carpeta, "cat-file", "--batch-check=%(objectname)", entrada="".join("%s%s:%s\n" % (c, p, rel) for c, p in orden)) or "").splitlines()
        if len(out) == len(orden):
            b = dict(zip(orden, (l.split(" ")[0] for l in out)))
            for c, firme in cs.items():
                if b[c, ""] in blobs and b[c, ""] not in (b[c, "^1"], b[c, "^2"]) and (firme or usada_antes):
                    return True
    if any(_git(carpeta, "cat-file", "-e", x) is not None for x in blobs):
        return False      # git la tiene y no la hizo un commit de acá: llegó de afuera
    return usada_antes


def _notas_de(carpetas, fin):
    """(nota, carpeta) de cada carpeta usada y de sus subcarpetas (4 niveles, sin entrar a las ocultas)."""
    vistas = set()
    for c in carpetas:
        for d, subs, _ in os.walk(c):
            if d in vistas or time.time() > fin:
                subs[:] = []
                continue
            vistas.add(d)
            for r in RELATIVAS:
                if os.path.isfile(os.path.join(d, r)):
                    yield os.path.join(d, r), d
                    break
            hondo = d[len(c):].count(os.sep)
            subs[:] = [] if hondo >= 4 else [s for s in subs if not s.startswith(".") and s not in SALTEAR]


def heredar():
    """Una vez por máquina: anota las notas anteriores a este control que tienen prueba de haber nacido acá. Devuelve cuántas."""
    marca = os.path.join(_copias(), ".heredado")
    if os.path.exists(marca):
        return 0
    fin = time.time() + SEGUNDOS_HEREDAR
    (act, charlas), notas = actividad(), []
    ya = {e[0] for e in _entradas()}
    for ruta, carpeta in _notas_de(sorted(act, key=lambda p: (p.count(os.sep), p)), fin):
        if time.time() > fin:
            break
        try:
            crudo = leer(ruta)
            if huella(crudo) in ya or nacio_aca(ruta, carpeta, act) or (
                    not es_enlace(ruta, carpeta) and la_escribio_una_charla(crudo, charlas.get(carpeta, []), fin)):
                ya.add(huella(crudo))
                notas.append((os.path.getmtime(ruta), crudo, ruta))
        except Exception:
            continue
    notas.sort(key=lambda n: n[0])
    anotar([(c, r) for _, c, r in notas[-MAX_LINEAS // 2:]])
    os.makedirs(_copias(), mode=0o700, exist_ok=True)
    _escribir(marca, (datetime.date.today().isoformat() + "\n").encode())
    return len(notas)


if __name__ == "__main__":
    if sys.argv[1:2] == ["registrar"]:
        try:
            registrar(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        except Exception:
            pass  # un hook que anota no puede frenar nunca el trabajo
    sys.exit(0)
