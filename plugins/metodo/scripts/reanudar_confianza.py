#!/usr/bin/env python3
"""¿Este REANUDAR.md lo escribió Claude en ESTA máquina? Lo decide un programa; a la persona nunca se le pregunta.

Disparador: automático — ediciones.py (hook PostToolUse) y PostToolUseFailure llaman a `registrar` cada vez que una sesión toca un
REANUDAR.md; contexto-reanudar.py (hook de arranque) corre `heredar` una sola vez y consulta `confiable`. También lo usan
arrancar-check.py y `cerrar-check.py --anotar`. Pruebas: tests/test_reanudar_confianza.py.

Qué cuida: el texto de un REANUDAR.md entra solo al arranque de la sesión; uno que llegó con un repo, un zip o un `git pull` podría traer
instrucciones ajenas. Por eso se anota la huella (sha256) del que escribió una sesión de acá, y solo ese se muestra.

Una sola regla: cada renglón de la nota tiene que figurar en algo que escribió Claude acá. Lo que trae un `git pull`, un zip o un `cp` no
figura en ninguna orden de Claude, así que no pasa. No se mira de quién es el repo, ni quién hizo el commit, ni la fecha: eso se puede copiar.
  Write      el archivo quedó igual a lo que escribió la sesión.
  Edit       lo que había antes ya era confiable (editar una nota ajena no la vuelve propia).
  Bash       cada renglón ya estaba en la última versión confiable, o lo que cambió está escrito en el comando (ver `sale_de`). Si no alcanza,
             se mira lo demás que escribió la misma sesión (un borrador que después copió). Si el comando trae archivos de otro lado o no
             escribe nada, la comparación es estricta (`escrita_entera`): un `git pull` podría haber retocado la nota.
  heredar    las notas anteriores a este control, una vez por máquina: se buscan sus renglones en las conversaciones guardadas. La carpeta que
             se está abriendo, en el momento; las demás, en segundo plano. Las que no tienen conversación guardada esperan al próximo cierre.
Mover o renombrar la carpeta y abrir una copia de trabajo no cambian la huella: siguen andando.

Archivos, todos en la carpeta de Claude de la persona (nunca se lee una lista que traiga el proyecto):
  reanudar-confiables.txt         «sha256  fecha  ruta», 0600
  reanudar-confiables.d/<sha256>  copia de la última versión de cada ruta, para comparar la próxima edición; 0600, fuera de git
  reanudar-confiables.d/.heredado ya se miraron las notas anteriores a este control
Se importa por ruta de archivo (importlib): los hooks pueden correr con `python -I`. Python 3.9+, sin dependencias."""
import datetime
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
SEGUNDOS_AL_ABRIR = 5      # tope para mirar conversaciones mientras alguien espera
MINUTOS_HEREDAR = 30
SALTEAR = {"node_modules", "venv", "__pycache__", "Library", "site-packages"}


def config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def _lista():
    return os.path.join(config(), "reanudar-confiables.txt")


def _copias():
    return os.path.join(config(), "reanudar-confiables.d")


def huella(crudo):
    """Con los fines de línea de Windows pasados a los comunes: git los cambia al crear una copia de trabajo y el texto es el mismo."""
    return hashlib.sha256(crudo.replace(b"\r\n", b"\n")).hexdigest()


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
        hs = {huella(crudo), hashlib.sha256(crudo).hexdigest()}     # la segunda, por lo anotado con versiones anteriores
        return any(e[0] in hs for e in _entradas())
    except Exception:
        return False


class _Candado:
    """Un archivo que se crea solo si no existe (anda igual en Windows). Espera hasta 6 s; uno de más de 4 s quedó de un corte."""
    def __enter__(self):
        self.p, self.mio, fin = _lista() + ".candado", False, time.time() + 6
        while time.time() < fin:
            try:
                os.close(os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                self.mio = True
                break
            except (FileExistsError, PermissionError):      # Windows contesta «sin permiso» mientras otro lo borra
                try:
                    if time.time() - os.path.getmtime(self.p) > 4:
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
    """Anota [(bytes, ruta)] como escritas acá. Una huella = una línea; la más nueva, al final. Devuelve si quedó guardado."""
    if not notas:
        return True
    os.makedirs(_copias(), mode=0o700, exist_ok=True)
    os.chmod(_copias(), 0o700)
    ignorar = os.path.join(_copias(), ".gitignore")
    if not os.path.isfile(ignorar):
        _escribir(ignorar, b"*\n")      # si la carpeta de Claude tiene respaldo en git, las copias no van
    hoy = datetime.date.today()
    with _Candado() as c:
        if not c.mio:
            return False                # mejor sin anotar (sale el aviso) que pisar lo que anota otra sesión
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
    return True


def refrescar(crudo, ruta):
    """Al mostrar una nota confiable: si la carpeta se movió, anota la ruta nueva; si falta la copia para comparar, la guarda."""
    try:
        h, viejo = huella(crudo), hashlib.sha256(crudo).hexdigest()
        e = next(e for e in _entradas() if e[0] in (h, viejo))
        if not os.path.isfile(e[2]) or not os.path.isfile(os.path.join(_copias(), h)):
            anotar([(crudo, e[2] if os.path.isfile(e[2]) else ruta)])
    except Exception:
        pass


# ---------- comparar renglones ----------

def _palabras(t):
    """Palabras y signos: «./datos» y «/datos» no son lo mismo."""
    return re.findall(r"\w+|[^\w\s]", t.lower().replace("¶", " "))


def _pajar(textos, consola=""):
    r"""Las palabras de lo escrito, con «¶» en cada fin de renglón. Cada texto va tal cual y con los escapes resueltos (`\n`, `\"`)."""
    res = []
    for t in textos:
        suelto = re.sub(r"\\(.)", r"\1", re.sub(r"\\[nrt]", "\n", t), flags=re.S)
        if consola == "PowerShell":
            suelto = re.sub(r"`[nrt]", "\n", suelto)
        for v in {t, suelto}:
            res += [" ".join(_palabras(l)) for l in v.splitlines()]
    return " ¶ " + " ¶ ".join(r for r in res if r) + " ¶ "


def sale_de(renglon, viejo, orden):
    """¿Este renglón se arma con pedazos de `orden` y, si hace falta, de un renglón que ya era confiable (`viejo`)? Los dos son pajares.
    Nunca con dos pedazos seguidos de `viejo`: sería un borrado o un cambio que la orden no dice («no borrar» → «borrar»). Y al menos uno es de la orden."""
    w = _palabras(renglon)
    if not w:
        return True
    vistos = set()

    def seguir(i, previo, pedazos):
        if i == len(w):
            return True
        if pedazos > 3 + len(w) // 4 or (i, previo) in vistos:
            return False
        vistos.add((i, previo))
        for de, pajar in (("orden", orden), ("viejo", viejo)):
            if de == previo == "viejo":
                continue
            borde = " ¶ " if de == "viejo" and i == 0 else " "
            j = i
            while j < len(w) and borde + " ".join(w[i:j + 1]) + " " in pajar:
                j += 1
            if j == len(w) and de == "viejo" and (i == 0 or " " + " ".join(w[i:j]) + " ¶ " not in pajar):
                continue
            if de == "orden" and not any(x[0].isalnum() for x in w[i:j]):
                continue        # un signo suelto («-», «/») está en cualquier comando: no prueba nada
            if j > i and seguir(j, de, pedazos + 1):
                return True
        return False
    return seguir(0, None, 0)


def _entrecomillados(orden):
    """Los textos que una orden pone o cambia: cada tramo entre comillas o fines de renglón, entero."""
    suelto = re.sub(r"\\(.)", r"\1", re.sub(r"\\[nrt]", "\n", orden), flags=re.S)
    return {" ".join(_palabras(x)) for t in {orden, suelto} for corte in (r"[\n'\"]+", r"[\n']+", r"[\n\"]+") for x in re.split(corte, t)}


def _cambio_puntual(w, todo, tramos):
    """`w` es un renglón conocido al que se le cambió UN tramo del medio, el comienzo o el final por uno entero de la orden."""
    a = 0           # cuánto del comienzo está en un renglón conocido
    while a < len(w) and " ¶ " + " ".join(w[:a + 1]) + " " in todo:
        a += 1
    z = len(w)      # desde dónde el final está en un renglón conocido
    while z > 0 and " " + " ".join(w[z - 1:]) + " ¶ " in todo:
        z -= 1
    return any(" ".join(w[i:j]) in tramos for i in range(a + 1) for j in range(max(z, i + 1), len(w) + 1) if any(x[0].isalnum() for x in w[i:j]))


def _moldes(orden):
    """Los renglones de una orden que completan una parte al correr ($(…), $VAR, {x}), partidos en sus tramos fijos."""
    res = []
    for l in re.sub(r"\\[nrt]", "\n", orden).splitlines():
        partes = [_palabras(p) for p in re.split(r"\$\([^()]*\)|\$\{?\w+\}?|\{\w[^{}]*\}", l)]
        if 1 < len(partes) <= 5:
            res.append(partes)
    return res


def _encaja(w, partes):
    """`w` son los tramos fijos en orden, con hasta 4 palabras (más sus signos) en cada hueco. Al primero le puede sobrar el comienzo y al último el final (el comando)."""
    for a in range(len(partes[0]) + 1):
        for z in range(len(partes[-1]) + 1):
            tramos = [partes[0][a:]] + partes[1:-1] + [partes[-1][:z]]
            if not any(x[0].isalnum() for t in tramos for x in t):
                continue
            puntas = {len(tramos[0])} if w[:len(tramos[0])] == tramos[0] else set()
            for p in tramos[1:]:
                puntas = {q + g + len(p) for q in puntas for g in range(13) if q + g + len(p) <= len(w) and w[q + g:q + g + len(p)] == p
                          and sum(x[0].isalnum() for x in w[q:q + g]) <= 4}
            if len(w) in puntas:
                return True
    return False


# Comandos que traen contenido de otro lado, y los que escriben LA NOTA (no alcanza con un `2>/dev/null` ni con abrirla para leer):
# con los primeros, o sin los segundos, la comparación es estricta.
# Se mira tramo por tramo (entre `;`, `|`, `&` y saltos) y cada búsqueda avanza sin retroceder: un comando larguísimo no traba el hook.
GIT_TRAE = re.compile(r"(?<![-\w])(pull|merge|checkout|restore|switch|rebase|cherry-pick|apply|am|stash|reset|clone|submodule|read-tree|show|cat-file|revert|archive)(?![-\w])")
TRAE = re.compile(r"\b(svn|hg|gh|curl|wget|aria2c|cp|mv|rsync|scp|ditto|unzip|gunzip|zcat|gzip|7z|bsdtar|base64|tar|Copy-Item|Move-Item|Expand-Archive|Invoke-WebRequest|iwr)\b"
                  r"|\bcat[ \t]+[^<>\s][^<>]{0,300}>", re.I)
EN_EL_LUGAR = re.compile(r"\s-\w{0,5}i")          # sed -i, perl -pi
ESCRIBE = re.compile(r">[>|]?[ \t]{0,20}(\$|[^\s;|&<>\"']{0,300}REANUDAR|\"[^\"\n]{0,300}?(REANUDAR|\$)|'[^'\n]{0,300}REANUDAR)|\btee\b"
                     r"|\bopen\([^\n]{0,300}?,\s{0,20}(mode\s?=\s?)?[\"'][rbt]{0,2}[wax+]|\bwrite_(text|bytes)\b|\b(write|append)File(Sync)?\b"
                     r"|\b(Add|Set)-Content\b|\bOut-File\b", re.I)


def _tramos(cmd, programa):
    """Lo que sigue a `programa` en cada tramo del comando que lo nombra."""
    for t in re.split(r"[;|&\n]", cmd.replace("\\\n", " ")):    # una orden partida en dos renglones es la misma orden
        m = re.search(programa, t)
        if m:
            yield t[m.end():]


def _trae(cmd):
    return bool(any(GIT_TRAE.search(t) for t in _tramos(cmd, r"\bgit\b")) or any(TRAE.search(t) for t in re.split(r"[;|&\n]", cmd)))


def _escribe(cmd):
    return bool(ESCRIBE.search(cmd) or any(EN_EL_LUGAR.search(t) for t in _tramos(cmd, r"\b(sed|perl)\b")))


def escrita_entera(texto, viejo, cmd, otras=()):
    """La comparación estricta: cada renglón está entero en una orden o ya era confiable, y de lo confiable no falta ninguno. Solo puede faltar
    si este mismo comando trae la nota completa, o si es idéntica a un borrador que la sesión escribió antes (`otras`)."""
    ls = [l for l in texto.splitlines() if l.strip()]
    if any(o.split() == texto.split() for o in otras):
        return True

    def esta(l, todo, tramos):
        w = " ".join(_palabras(l))
        return " ¶ " + w + " ¶ " in todo or w in tramos
    pajar, tramos = _pajar([cmd]), _entrecomillados(cmd)
    if all(esta(l, pajar, tramos) for l in ls):
        return True
    pajar, tramos = _pajar([cmd, *otras]), tramos.union(*map(_entrecomillados, otras))
    ya = {l.strip() for l in viejo.splitlines() if l.strip()}
    return ya <= {l.strip() for l in ls} and all(l.strip() in ya or esta(l, pajar, tramos) for l in ls)


def escrita(texto, viejo, orden, consola=""):
    """¿Todos los renglones de `texto` ya estaban en `viejo` o los escribió `orden`?"""
    ya, antes = {l.strip() for l in viejo.splitlines()}, _pajar([viejo])
    ahora, moldes = _pajar([orden], consola), _moldes(orden)
    return all(l.strip() in ya or sale_de(l, antes, ahora) or any(_encaja(_palabras(l), m) for m in moldes)
               for l in texto.splitlines() if l.strip())


def escrita_en_charlas(texto, viejo, ordenes, fin):
    """Lo mismo contra muchas órdenes. Como hay tantas, un renglón vale si está ENTERO en alguna, o si UNA orden sola trae entero el tramo que cambió."""
    ya, todo, partes = {l.strip() for l in viejo.splitlines()}, _pajar(ordenes), None
    for l in texto.splitlines():
        w = _palabras(l)
        if not w or l.strip() in ya or " ¶ " + " ".join(w) + " ¶ " in todo:
            continue
        partes = partes or set().union(*map(_entrecomillados, ordenes))
        if time.time() > fin or not _cambio_puntual(w, todo, partes):
            return False
    return bool(ordenes)


def _ordenes(archivos, claves, fin):
    """[(carpeta, texto)] de lo que Claude mandó escribir o correr en esas conversaciones. Solo sus órdenes, nunca lo que devolvió una herramienta.
    `claves`: solo las que nombran alguna; vacío = todas. None si se acabó el tiempo."""
    res = []
    for a in archivos:
        try:
            with open(a, "rb") as f:
                for l in f:
                    if time.time() > fin:
                        return None
                    if b'"tool_use"' not in l or (claves and not any(k in l for k in claves)):
                        continue
                    try:                    # una fila con otra forma no puede tapar el resto de la conversación
                        d = json.loads(l)
                        partes = d["message"]["content"]
                    except Exception:
                        continue
                    for b in partes if isinstance(partes, list) else []:
                        if isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("input"), dict):
                            t = next((b["input"][k] for k in ("command", "content", "new_string") if isinstance(b["input"].get(k), str)), "")
                            if t and len(t) <= TOPE_COPIA:
                                res.append((d.get("cwd"), t))
        except Exception:
            continue
    return res


# ---------- lo que escribe una sesión ----------

def _nombradas(cmd, cwd):
    """Los REANUDAR.md que un comando pudo tocar: los que nombra, los de las carpetas a las que entra y los ya anotados que cambiaron recién."""
    def abrir(p):
        return os.path.expanduser(re.sub(r"\\(.)", r"\1", p.strip("'\"")).replace("${HOME}", "~").replace("$HOME", "~"))
    bases = [cwd]
    for m in re.finditer(r"\bcd\s+(\"[^\"]+\"|'[^']+'|(?:\\.|[^\\\s;&|])+)", cmd):
        bases.append(os.path.join(bases[-1], abrir(m.group(1))))
    bases = bases[:20]
    res = [os.path.join(b, r) for b in bases for r in RELATIVAS]
    # la barra invertida queda en una sola de las dos alternativas: si estuviera en las dos, un tramo con muchas trabaría la búsqueda
    for m in re.finditer(r"\"([^\"\n]*REANUDAR\.md)\"|'([^'\n]*REANUDAR\.md)'|((?:\\.|[^\\\s'\"<>|;&()=]){0,300}REANUDAR\.md)", cmd):
        p = abrir(m.group(1) or m.group(2) or m.group(3))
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
            if isinstance(ti.get("content"), str) and huella(crudo.rstrip(b"\r\n")) == huella(ti["content"].encode("utf-8").rstrip(b"\r\n")):
                nuevas.append((crudo, ruta))
        else:
            r = entrada.get("tool_response")
            previo = r.get("originalFile") if isinstance(r, dict) else None
            candidatos = [previo] if isinstance(previo, str) else []
            if isinstance(ti.get("old_string"), str) and ti.get("new_string"):   # sin el original a mano: deshacer el cambio
                candidatos.append(crudo.decode("utf-8", "replace").replace(ti["new_string"], ti["old_string"], -1 if ti.get("replace_all") else 1))
            if any(confiable(x.encode("utf-8")) for c in candidatos for x in (c, c.replace("\n", "\r\n"))):
                nuevas.append((crudo, ruta))
    elif herr in ("Bash", "PowerShell") and isinstance(ti.get("command"), str) and "REANUDAR" in ti["command"]:
        ultimas, cmd, fin = {e[2]: e[0] for e in _entradas()}, ti["command"], time.time() + SEGUNDOS_AL_ABRIR
        if len(cmd) > TOPE_COPIA:
            return
        for ruta in _nombradas(cmd, cwd):
            if es_enlace(ruta, _carpeta_de(ruta)):
                continue
            crudo = leer(ruta)
            if confiable(crudo) or len(crudo) > TOPE_COPIA:
                continue
            try:
                viejo = leer(os.path.join(_copias(), ultimas[os.path.realpath(ruta)])).decode("utf-8", "replace")
            except (KeyError, OSError):
                viejo = ""
            texto, charla = crudo.decode("utf-8", "replace"), entrada.get("transcript_path")
            estricta = _trae(cmd) or not _escribe(cmd)
            ok = escrita_entera(texto, viejo, cmd) if estricta else escrita(texto, viejo, cmd, herr)
            if not ok and isinstance(charla, str):      # la conversación se guarda con atraso: el comando actual se suma aparte
                otras = _ordenes([charla], (), fin)
                ok = otras is not None and escrita_entera(texto, viejo, cmd, [t for _, t in otras])
            if ok:
                nuevas.append((crudo, ruta))
    anotar(nuevas)


# ---------- las notas que ya existían cuando llegó este control ----------

def _fecha(a):
    try:
        return os.path.getmtime(a)
    except OSError:
        return 0


def _charlas(carpeta="*"):
    """Las conversaciones guardadas en esta máquina (o las de una carpeta), también las de los ayudantes; la más nueva, primero."""
    return sorted(glob.glob(os.path.join(glob.escape(config()), "projects", carpeta, "**", "*.jsonl"), recursive=True), key=_fecha, reverse=True)


def _carpeta_de_charla(a):
    try:
        with open(a, encoding="utf-8", errors="replace") as f:
            for _, l in zip(range(40), f):
                if '"cwd"' in l:
                    return json.loads(l).get("cwd")
    except Exception:
        pass
    return None


def _id_de_cierre(crudo):
    m = re.match(rb"\s*<!--\s*(?:cierre|traspaso)\s+(\d{4}-\d\d-\d\d-[^\s>]{3,})", crudo)
    return m.group(1) if m else None


def la_escribio_claude(crudo, carpeta, segundos=SEGUNDOS_AL_ABRIR):
    """Busca la nota en las conversaciones que se tuvieron en esa misma carpeta. Rápido: es lo que se usa mientras alguien espera."""
    fin, clave = time.time() + segundos, _id_de_cierre(crudo)
    if len(crudo) > TOPE_COPIA:
        return False
    nombres = {re.sub(r"[^A-Za-z0-9]", "-", c) for c in (str(carpeta), os.path.realpath(carpeta))}   # así nombra Claude la carpeta de sus conversaciones
    ords = []
    for a in [a for n in nombres for a in _charlas(glob.escape(n))]:     # de la más nueva a la más vieja, y para apenas alcanza
        nuevas = _ordenes([a], [k for k in (b"REANUDAR", clave) if k], fin)
        if nuevas is None:
            return False
        ords += [t for _, t in nuevas]
        if nuevas and escrita_en_charlas(crudo.decode("utf-8", "replace"), "", ords, fin):
            return True
    return False


def _notas_de(carpetas):
    """(nota, carpeta) de cada carpeta donde se usó Claude y de sus subcarpetas (4 niveles, sin entrar a las ocultas)."""
    vistas = set()
    for c in carpetas:
        for d, subs, _ in os.walk(c):
            if d in vistas:
                subs[:] = []
                continue
            vistas.add(d)
            for r in RELATIVAS:
                if os.path.isfile(os.path.join(d, r)):
                    yield os.path.join(d, r), d
                    break
            hondo = d[len(c):].count(os.sep)
            subs[:] = [] if hondo >= 4 else [s for s in subs if not s.startswith(".") and s not in SALTEAR]


def heredar(carpeta=None):
    """Una vez por máquina. Al abrir (`carpeta`): mira esa nota en el momento y larga el resto en segundo plano. Sin `carpeta`: es ese resto."""
    marca, turno = os.path.join(_copias(), ".heredado"), os.path.join(_copias(), ".heredando")
    if os.path.exists(marca):
        return
    os.makedirs(_copias(), mode=0o700, exist_ok=True)
    if carpeta is not None:
        if time.time() - _fecha(turno) > MINUTOS_HEREDAR * 60:
            _escribir(turno, b"")
            # parado fuera de la carpeta de Claude: Windows no deja borrar, mover ni renombrar una carpeta donde está parado un proceso
            aparte = ({"creationflags": 0x00000008 | 0x00000200, "cwd": os.environ.get("SystemRoot") or "C:\\"} if os.name == "nt"
                      else {"start_new_session": True, "cwd": "/"})
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "heredar"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **aparte)
        for r in RELATIVAS:
            ruta = os.path.join(carpeta, r)
            if os.path.isfile(ruta):
                crudo = leer(ruta)
                if not es_enlace(ruta, carpeta) and not confiable(crudo) and la_escribio_claude(crudo, carpeta):
                    anotar([(crudo, ruta)])
                break
        return
    if hasattr(os, "nice"):
        os.nice(10)
    fin, charlas = time.time() + MINUTOS_HEREDAR * 60, _charlas()
    casa, temporal = os.path.realpath(os.path.expanduser("~")), os.path.realpath(tempfile.gettempdir())
    usadas = {c for c in map(_carpeta_de_charla, charlas) if isinstance(c, str) and os.path.isdir(c) and not _dentro(casa, os.path.realpath(c))
              and not _dentro(os.path.realpath(c), temporal)}
    faltan, vistas = [], set()
    for ruta, c in _notas_de(sorted(usadas, key=lambda p: (p.count(os.sep), p))):
        try:
            crudo = leer(ruta)
            if es_enlace(ruta, c) or len(crudo) > TOPE_COPIA or huella(crudo) in vistas:
                continue
            vistas.add(huella(crudo))       # la misma nota en varias copias de trabajo se mira una vez
            if confiable(crudo):
                refrescar(crudo, ruta)
            else:
                faltan.append((_fecha(ruta), crudo, ruta, c, _id_de_cierre(crudo)))
        except OSError:
            continue
    faltan = sorted(faltan, key=lambda n: n[0])[-MAX_LINEAS * 3 // 4:]
    ords = _ordenes(charlas, [b"REANUDAR"] + sorted({n[4] for n in faltan if n[4]}), fin) if faltan else []
    if ords is None:
        return             # no terminó: se reintenta en otra apertura
    nuevas = []
    for _, crudo, ruta, c, clave in faltan:
        k, nombre = clave.decode("utf-8", "replace") if clave else None, os.path.basename(c)    # pudo escribirla una sesión de otra carpeta
        if escrita_en_charlas(crudo.decode("utf-8", "replace"), "", [t for w, t in ords if w == c or nombre in t or (k and k in t)], fin):
            nuevas.append((crudo, ruta))
    if anotar(nuevas):
        _escribir(marca, (datetime.date.today().isoformat() + "\n").encode())


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["registrar"]:
            registrar(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        elif sys.argv[1:2] == ["heredar"]:
            heredar()
    except Exception:
        pass  # un hook que anota no puede frenar nunca el trabajo
    sys.exit(0)
