#!/usr/bin/env python3
"""seguridad.py — chequeo de seguridad mensual de tus repositorios. Solo lectura: no cambia nada en ellos.

Qué mira en cada repositorio de tu lista (nunca muestra el valor de una clave: solo nombres, conteos y estados):
  REPO-001  la carpeta existe y es un repositorio git
  ENV-001   los archivos de claves (.env y parecidos) tienen permisos solo para vos (600; en Windows, cerrados a otras cuentas)
  ENV-002   las claves que anotaste están (se cuentan por NOMBRE; el valor no se lee)
  GIT-001   el .gitignore deja afuera los archivos .env
  GIT-002   no hay archivos de claves guardados en el repositorio (.env, .pem, .key, id_rsa, credentials.json…)
  GH-001    el repositorio en GitHub es privado (o lo marcaste como público a propósito) y la dirección no lleva clave
  ACT-001   las acciones de GitHub están fijadas por su código de 40 caracteres, no por un nombre que puede cambiar
  ACT-002   cada flujo de GitHub declara sus permisos
  ACT-003   ningún flujo usa pull_request_target (deja correr código ajeno con tus permisos)
  DIST-001  si el repo es para repartir (marcado "distribucion"), no tiene ningún archivo .env

La lista de repositorios es tuya, en <config de Claude>/metodo/seguridad.json (si no existe, no hace nada):
  {"repos": [{"ruta": "~/mi-repo", "claves": ["NOMBRE_DE_LA_CLAVE"]},
             {"ruta": "~/otro-repo", "publico": true, "distribucion": true}]}
Para sumar uno sin editar a mano:  python3 seguridad.py agregar ~/mi-repo

Uso:
  python3 seguridad.py correr     corre el chequeo, deja el informe y una línea de resultado
  python3 seguridad.py agregar RUTA [--claves A,B] [--publico] [--distribucion]
Lo corre solo, una vez por mes y en segundo plano, seguridad-auto.sh (hook del paquete metodo).
"""
import datetime as dt
import json
import os
import re
import stat
import subprocess
import sys

# Windows: la consola usa cp1252 y los ✓/✗ y acentos hacían caer el script; se fuerza UTF-8 en entrada y salida.
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import tempfile
import threading
from pathlib import Path

# Windows busca programas primero en la carpeta actual: un «git» dejado en un proyecto ajeno no se tiene que ejecutar
os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"

ESTADOS = ("PASS", "FLAG", "REVISAR", "NA")
SALTEAR = {".git", "node_modules", ".venv", "venv", "__pycache__", "graphify-out", ".next", "dist", "build"}
EJEMPLOS = {".env.example", ".env.sample", ".env.template", ".env.dist"}
TOPE_PROPIO = 1200   # 20 minutos: más que los 15 de quien lo lanza, que es quien avisa
QUE_ES = {
    "REPO-001": "no encontré la carpeta o no es un repositorio",
    "ENV-001": "archivos de claves con permisos abiertos",
    "ENV-002": "faltan claves que anotaste",
    "GIT-001": "el .gitignore no deja afuera los .env",
    "GIT-002": "hay archivos de claves guardados en el repositorio",
    "GH-001": "repositorio público o dirección con clave",
    "ACT-001": "acciones de GitHub sin fijar",
    "ACT-002": "flujos de GitHub sin permisos declarados",
    "ACT-003": "flujo con pull_request_target",
    "DIST-001": "archivos .env en un repo para repartir",
}


def base_config():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")) / "metodo"


def item(cid, estado, evidencia):
    return {"id": cid, "estado": estado, "evidencia": evidencia}


def git(raiz, *args):
    # -c core.fsmonitor=false: que un repo no pueda hacer correr un programa propio al consultarlo
    return subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(raiz)] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, check=False)


def es_archivo_de_claves(nombre):
    nombre = nombre.lower()   # en Windows y Mac las mayúsculas no distinguen archivos
    if nombre in EJEMPLOS:
        return False
    return nombre == ".env" or nombre.startswith(".env.") or nombre.endswith(".env")


def es_union_de_windows(ruta):
    """Una «junction» de Windows lleva a otra carpeta, quizás fuera del repo; antes de Python 3.12 os.walk entra igual."""
    try:
        return getattr(os.lstat(ruta), "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)
    except OSError:
        return False


def archivos_env(raiz, saltear=SALTEAR, sin_leer=None):
    """Los archivos de claves del repo. `sin_leer`: lista donde se anota cada carpeta que no se pudo abrir (os.walk la saltea callado)."""
    hallados = []
    for carpeta, subcarpetas, archivos in os.walk(str(raiz), followlinks=False,
                                                onerror=None if sin_leer is None else sin_leer.append):
        subcarpetas[:] = [d for d in subcarpetas
                          if d not in saltear and not es_union_de_windows(os.path.join(carpeta, d))]
        for a in archivos:
            p = Path(carpeta) / a
            if es_archivo_de_claves(a) and not p.is_symlink() and p.is_file():
                hallados.append(p)
    return hallados


# Windows no tiene permisos 600: cada archivo lleva una lista de quién entra (formato SDDL).
# Pueden entrar sin problema: el sistema, los administradores (también los del dominio) y el dueño; más el usuario actual.
CUENTAS_PROPIAS = {"SY", "BA", "LA", "DA", "EA", "OW", "CO", "S-1-5-18", "S-1-5-32-544"}
# Grupos «cualquiera»: Todos, Usuarios (autenticados, avanzados, del dominio), Invitados, Anónimo, Interactivo, Red.
GRUPOS_ABIERTOS = {"WD", "AU", "BU", "BG", "LG", "PU", "AN", "IU", "NU", "DU", "DG", "S-1-1-0", "S-1-5-11", "S-1-5-7",
                   "S-1-5-4", "S-1-5-2", "S-1-5-113", "S-1-5-32-545", "S-1-5-32-546", "S-1-5-32-547"}


def entradas_sddl(sddl):
    """Las entradas de «D:…(…)(…)», o None si algo no se lee completo (nunca se adivina)."""
    m = re.match(r"D:[A-Z_]*", sddl)
    if not m:
        return None
    resto, entradas = sddl[m.end():], []
    while resto.startswith("("):
        nivel = fin = 0
        for n, c in enumerate(resto):
            nivel += (c == "(") - (c == ")")
            if nivel == 0:
                fin = n
                break
        if not fin:
            return None
        entradas.append(resto[1:fin])
        resto = resto[fin + 1:]
    return entradas if entradas and (not resto or resto.startswith("S:")) else None


def sddl_abierto(sddl, usuario):
    """True: entra un grupo general. False: solo el usuario, el sistema y los administradores. None: no se sabe."""
    if sddl.startswith("D:") and "NO_ACCESS_CONTROL" in sddl.split("(", 1)[0]:
        return True
    entradas = entradas_sddl(sddl)
    if entradas is None:
        return None
    duda = False
    for entrada in entradas:
        campos = entrada.split(";")
        if len(campos) >= 6 and campos[0] in ("D", "OD", "XD", "ZD"):   # negar no abre nada
            continue
        if len(campos) < 6 or campos[0] not in ("A", "OA", "XA", "ZA"):
            duda = True
            continue
        quien = campos[5]
        if quien in GRUPOS_ABIERTOS or re.fullmatch(r"S-1-5-21-[0-9-]+-(501|513|514)", quien):
            return True
        if quien not in CUENTAS_PROPIAS and quien != usuario:   # otra persona u otro grupo: que lo mire alguien
            duda = True
    return None if duda else False


def de_windows(programa):
    """Ruta completa de un programa de Windows: nunca se busca por nombre."""
    return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", programa)


def usuario_windows():
    """El identificador (SID) del usuario actual, o None."""
    try:
        r = subprocess.run([de_windows("whoami.exe"), "/user", "/fo", "csv", "/nh"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(rb'"(S-1-[0-9-]+)"\s*$', r.stdout)
    return m.group(1).decode("ascii") if m and r.returncode == 0 else None


def abierto_en_windows(ruta, usuario):
    """Le pregunta a icacls de Windows quién puede entrar al archivo. No lee el contenido. None = no se pudo saber."""
    try:
        with tempfile.TemporaryDirectory(prefix="seguridad-") as t:
            salida = os.path.join(t, "acl")
            r = subprocess.run([de_windows("icacls.exe"), str(ruta), "/save", salida, "/q"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
            with open(salida, "rb") as f:
                texto = f.read().decode("utf-16-le", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    lineas = [x.strip() for x in texto.splitlines() if x.strip()]   # una con el nombre y una con los permisos
    return sddl_abierto(lineas[1], usuario) if r.returncode == 0 and len(lineas) == 2 else None


def permisos_env(archivos):
    if not archivos:
        return item("ENV-001", "NA", "sin archivos de claves")
    if os.name == "nt":
        usuario = usuario_windows()
        estados = [abierto_en_windows(p, usuario) for p in archivos]
        evidencia = "{}/{} archivo(s) de claves cerrados a otras cuentas de la computadora".format(
            estados.count(False), len(archivos))
        return item("ENV-001", "FLAG" if True in estados else "REVISAR" if None in estados else "PASS", evidencia)
    bien = sum(stat.S_IMODE(p.stat().st_mode) & 0o077 == 0 for p in archivos)
    return item("ENV-001", "PASS" if bien == len(archivos) else "FLAG",
                "{}/{} archivo(s) de claves solo para vos".format(bien, len(archivos)))


def claves_por_nombre(archivos, nombres):
    if not nombres:
        return item("ENV-002", "NA", "no anotaste claves para buscar")
    cuenta = dict.fromkeys(nombres, 0)
    for p in archivos:
        with p.open("rb") as f:
            for linea in f:
                if b"=" not in linea:
                    continue
                # solo el nombre antes del «=»; el valor nunca se lee como texto ni se guarda
                nombre = linea.split(b"=", 1)[0].strip()
                if nombre.startswith(b"export "):
                    nombre = nombre[7:].strip()
                nombre = nombre.decode("ascii", "ignore")
                if nombre in cuenta:
                    cuenta[nombre] += 1
    faltan = [n for n in nombres if not cuenta[n]]
    return item("ENV-002", "FLAG" if faltan else "PASS",
                "están {}/{}".format(len(nombres) - len(faltan), len(nombres)) +
                ("; faltan: " + ", ".join(faltan) if faltan else ""))


def gitignore_env(raiz):
    if not (raiz / ".gitignore").is_file():
        return item("GIT-001", "FLAG", "no hay .gitignore")
    # le pregunta a git (respeta «!» y comodines); solo vale una regla de un .gitignore del proyecto
    r = git(raiz, "check-ignore", "-v", "--no-index", "--", ".env")
    salida = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    regla = salida.split("\t", 1)[0]
    fuente, patron = regla.split(":", 1)[0], regla.split(":", 2)[-1]
    ok = bool(salida) and fuente.endswith(".gitignore") and not fuente.startswith("/") and not patron.startswith("!")
    return item("GIT-001", "PASS" if ok else "FLAG", "regla para .env presente" if ok else "sin regla para .env")


def guardados_sensibles(raiz):
    r = git(raiz, "ls-files", "-z")
    if r.returncode:
        return item("GIT-002", "REVISAR", "no pude consultar git")
    rutas = [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]
    def sensible(ruta):
        n = Path(ruta).name.lower()
        return (es_archivo_de_claves(n) or n.endswith((".key", ".pem", ".p12", ".pfx", ".jks")) or
                n.startswith(("id_rsa", "id_ed25519", "id_ecdsa")) or n == "credentials.json")
    n = sum(sensible(x) for x in rutas)
    return item("GIT-002", "FLAG" if n else "PASS", "{} archivo(s) de claves guardado(s) en el repositorio".format(n))


def github(raiz, publico_a_proposito):
    r = git(raiz, "remote", "get-url", "origin")
    if r.returncode:
        return item("GH-001", "NA", "sin dirección de GitHub")
    url = r.stdout.decode("utf-8", "replace").strip()   # nunca se muestra: puede traer una clave
    if re.search(r"(?i)^https?://[^/\s]*@", url):
        return item("GH-001", "FLAG", "la dirección del repositorio lleva usuario o clave incrustados")
    m = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$", url, re.IGNORECASE)
    if not m or not re.match(r"[A-Za-z0-9]", m.group(1)):
        return item("GH-001", "NA", "el repositorio no está en GitHub")
    try:
        p = subprocess.run(["gh", "repo", "view", "--json", "isPrivate", "--", m.group(1)], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=30, check=False,
                           env=dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1"))
        privado = json.loads(p.stdout.decode() or "{}").get("isPrivate") if p.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        privado = None
    if privado is None:
        return item("GH-001", "REVISAR", "no pude preguntarle a GitHub (¿falta gh o su sesión?)")
    if privado:
        return item("GH-001", "PASS", "repositorio privado")
    return item("GH-001", "PASS" if publico_a_proposito else "FLAG",
                "repositorio público" + (" (marcado a propósito)" if publico_a_proposito else ""))


def flujos(raiz):
    carpeta = raiz / ".github" / "workflows"
    archivos = sorted(list(carpeta.glob("*.yml")) + list(carpeta.glob("*.yaml"))) if carpeta.is_dir() else []
    if not archivos:
        return [item(c, "NA", "sin flujos de GitHub") for c in ("ACT-001", "ACT-002", "ACT-003")]
    sin_fijar = sin_permisos = con_target = 0
    for p in archivos:
        t = p.read_text(encoding="utf-8", errors="ignore")
        sin_fijar += len(re.findall(r"(?m)^\s*(?:-\s*)?uses:\s*['\"]?(?!\./)[^@\s'\"]+@(?![0-9a-fA-F]{40}\b)\S+", t))
        sin_permisos += not re.search(r"(?m)^permissions\s*:", t)
        con_target += bool(re.search(r"(?m)^[^#\n]*\bpull_request_target\b", t))
    return [item("ACT-001", "FLAG" if sin_fijar else "PASS", "{} acción(es) sin fijar".format(sin_fijar)),
            item("ACT-002", "FLAG" if sin_permisos else "PASS",
                 "{}/{} flujo(s) sin permisos declarados".format(sin_permisos, len(archivos))),
            item("ACT-003", "FLAG" if con_target else "PASS", "{} flujo(s) con pull_request_target".format(con_target))]


def probar(ids, control, *args):
    """Si un control se cae, ese queda «a revisar» y los demás siguen: nunca se pierde lo que otro ya encontró."""
    try:
        r = control(*args)
        return r if isinstance(r, list) else [r]
    except Exception:
        return [item(c, "REVISAR", "no pude comprobarlo (permisos o archivos raros)") for c in ids]


def con_carpetas_sin_leer(it, sin_leer):
    """Con carpetas sin abrir no se puede decir «está bien», «no hay» ni «falta»; un problema encontrado sí vale igual."""
    if not sin_leer or (it["estado"] == "FLAG" and it["id"] != "ENV-002") or (it["estado"] == "PASS" and it["id"] == "ENV-002"):
        return it
    cual = os.path.basename(getattr(sin_leer[0], "filename", None) or "")
    cual = "".join(c if c.isprintable() else " " for c in cual)[:60]   # el nombre es ajeno y se muestra al abrir
    return item(it["id"], "REVISAR", "{}; {} carpeta(s) no se pudieron leer{}".format(
        it["evidencia"], len(sin_leer), " (por ejemplo «{}»)".format(cual) if cual else ""))


def revisar_repo(spec):
    raiz = Path(os.path.expanduser(str(spec.get("ruta", "")))).resolve()
    nombre = str(spec.get("nombre") or raiz.name)
    if not raiz.is_dir() or git(raiz, "rev-parse", "--git-dir").returncode:
        return {"nombre": nombre, "items": [item("REPO-001", "FLAG", "no encontré la carpeta o no es un repositorio")]}
    claves = [str(c) for c in spec.get("claves", []) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(c))]

    def para_repartir():
        sin_leer = []
        todos = archivos_env(raiz, {".git", "node_modules"}, sin_leer)   # dist/ y build/ son justo lo que se reparte
        return con_carpetas_sin_leer(item("DIST-001", "FLAG" if todos else "PASS", "{} archivo(s) .env".format(len(todos))), sin_leer)

    def de_los_env(control, *args):
        sin_leer = []
        return con_carpetas_sin_leer(control(archivos_env(raiz, sin_leer=sin_leer), *args), sin_leer)

    items = [item("REPO-001", "PASS", "repositorio encontrado")]
    items += probar(["ENV-001"], de_los_env, permisos_env)
    items += probar(["ENV-002"], de_los_env, claves_por_nombre, claves) if claves else [claves_por_nombre([], [])]
    items += probar(["GIT-001"], gitignore_env, raiz)
    items += probar(["GIT-002"], guardados_sensibles, raiz)
    items += probar(["GH-001"], github, raiz, bool(spec.get("publico")))
    items += probar(["ACT-001", "ACT-002", "ACT-003"], flujos, raiz)
    if spec.get("distribucion"):
        items += probar(["DIST-001"], para_repartir)
    return {"nombre": nombre, "items": items}


def nombre_seguro(n):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", n).strip(".-") or "repo"


def escribir(ruta, texto):
    fd, tmp = tempfile.mkstemp(dir=str(ruta.parent), prefix=".seguridad-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)
    os.chmod(tmp, 0o600)
    os.replace(tmp, str(ruta))


def informe(repo, fecha):
    tot = {e: sum(i["estado"] == e for i in repo["items"]) for e in ESTADOS}
    filas = ["| {} | {} | {} |".format(i["id"], i["estado"], i["evidencia"].replace("|", "/")) for i in repo["items"]]
    return "\n".join(["# Chequeo de seguridad — {} — {}".format(repo["nombre"], fecha), "",
                      "{} bien · {} ✗ · {} a revisar · {} no aplica".format(
                          tot["PASS"], tot["FLAG"], tot["REVISAR"], tot["NA"]), "",
                      "| Qué | Estado | Evidencia |", "|---|---|---|"] + filas) + "\n"


def leer_lista(cfg):
    datos = json.loads(cfg.read_text(encoding="utf-8"))
    repos = datos.get("repos") if isinstance(datos, dict) else None
    if not isinstance(repos, list) or not all(isinstance(r, dict) and r.get("ruta") for r in repos):
        raise ValueError("lista mal armada")
    return repos


def correr(cfg, salida):
    if not cfg.is_file():
        print("Chequeo de seguridad: no hay lista de repositorios ({}). No hice nada.".format(cfg))
        return 0
    salida.mkdir(parents=True, exist_ok=True)
    os.chmod(str(salida), 0o700)
    resultado = salida.parent / "seguridad.resultado"
    try:
        repos = leer_lista(cfg)
    except (ValueError, OSError):
        escribir(resultado, "la lista de repositorios tiene un error ✗ ({})\n".format(cfg))
        print("Chequeo de seguridad: la lista de repositorios tiene un error ✗ ({})".format(cfg))
        return 1
    fecha = dt.date.today().isoformat()
    carpeta = salida / fecha
    carpeta.mkdir(parents=True, exist_ok=True)
    os.chmod(str(carpeta), 0o700)
    revisados, usados = [], set()
    for spec in repos:
        try:
            r = revisar_repo(spec)
        except Exception:   # un repo que no se puede leer no frena a los demás
            r = {"nombre": str(spec.get("nombre") or Path(str(spec.get("ruta"))).name),
                 "items": [item("REPO-001", "REVISAR", "no pude revisarlo entero (permisos o archivos raros)")]}
        base = nombre_seguro(r["nombre"])
        archivo, n = base, 2
        while archivo in usados:
            archivo, n = "{}-{}".format(base, n), n + 1
        usados.add(archivo)
        escribir(carpeta / (archivo + ".md"), informe(r, fecha))
        revisados.append(r)
    escribir(carpeta / "resumen.json", json.dumps({"fecha": fecha, "repos": revisados}, ensure_ascii=False, indent=2) + "\n")
    fallas = [(r["nombre"], i["id"]) for r in revisados for i in r["items"] if i["estado"] == "FLAG"]
    # «No pude mirar» no es «está bien». Única excepción: GH-001, porque gh es opcional (queda escrito en el informe).
    dudas = [(r["nombre"], i["id"]) for r in revisados for i in r["items"]
             if i["estado"] == "REVISAR" and i["id"] != "GH-001"]
    if fallas or dudas:
        detalle = "; ".join("{}: {}".format(nombre_seguro(n)[:40], QUE_ES.get(cid, cid)) for n, cid in fallas[:3])
        mas = " y {} más".format(len(fallas) - 3) if len(fallas) > 3 else ""
        partes = ["{} ✗ ({}{})".format(len(fallas), detalle, mas)] if fallas else []
        if dudas:
            partes.append("{} sin poder comprobar ({})".format(
                len(dudas), "; ".join("{}: {}".format(nombre_seguro(n)[:40], cid) for n, cid in dudas[:3])))
        linea = "{}. Informe: {}".format(" · ".join(partes), carpeta)
    else:
        linea = "ok {}".format(fecha)
    escribir(resultado, linea + "\n")
    print("Chequeo de seguridad: " + (linea if fallas or dudas else "{} repositorio(s), todo bien ✓".format(len(revisados))))
    return 0


def agregar(cfg, ruta, claves, publico, distribucion):
    raiz = Path(os.path.expanduser(ruta)).resolve()
    if not raiz.is_dir():
        print("Falta: no encuentro la carpeta {} ✗".format(raiz)); return 1
    malas = [c for c in claves if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c)]
    if malas:
        print("Falta: los nombres de claves van sin valor, solo letras, números y _ ✗"); return 1
    repos = []
    if cfg.is_file():
        try:
            repos = leer_lista(cfg)
        except (ValueError, OSError):
            print("Falta: la lista {} tiene un error; no la toqué ✗".format(cfg)); return 1
    casa = str(Path.home().resolve())
    texto = str(raiz)
    if texto == casa or texto.startswith(casa + os.sep):
        texto = "~" + texto[len(casa):].replace(os.sep, "/")
    nuevo = {"ruta": texto}
    if claves: nuevo["claves"] = claves
    if publico: nuevo["publico"] = True
    if distribucion: nuevo["distribucion"] = True
    repos = [r for r in repos if Path(os.path.expanduser(str(r["ruta"]))).resolve() != raiz] + [nuevo]
    cfg.parent.mkdir(parents=True, exist_ok=True)
    escribir(cfg, json.dumps({"repos": repos}, ensure_ascii=False, indent=2) + "\n")
    print("Listo ✓ {} en la lista del chequeo de seguridad ({} repositorio(s))".format(raiz.name, len(repos)))
    return 0


def tope_propio(segundos):
    """Se corta solo: si quien lo lanzó ya no está para cortarlo (Claude cerrado, sesión terminada), no queda colgado."""
    t = threading.Timer(segundos, os._exit, (3,))
    t.daemon = True
    t.start()


def main(argv):
    if not argv or argv[0] not in ("correr", "agregar"):
        print(__doc__); return 2
    base = base_config()
    cfg = base / "seguridad.json"
    if argv[0] == "correr":
        tope_propio(TOPE_PROPIO)
        return correr(cfg, base / "seguridad")
    args = argv[1:]
    if not args or args[0].startswith("--"):
        print("Uso: python3 seguridad.py agregar RUTA [--claves A,B] [--publico] [--distribucion]"); return 2
    claves = []
    if "--claves" in args:
        i = args.index("--claves")
        claves = [c.strip() for c in (args[i + 1] if i + 1 < len(args) else "").split(",") if c.strip()]
    return agregar(cfg, args[0], claves, "--publico" in args, "--distribucion" in args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
