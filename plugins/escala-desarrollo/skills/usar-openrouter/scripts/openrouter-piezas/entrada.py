# -*- coding: utf-8 -*-
"""entrada.py — los filtros de openrouter: qué archivo puede viajar, qué carpetas no salen, cómo se arma el mensaje y cómo se abre la conexión.
No es un programa: lo carga ../openrouter.

Disparador: encadenado — lo carga openrouter en cada corrida. Prueba de disparo: scripts/tests/test_openrouter.py."""
import datetime, math, os, re, stat, sys, unicodedata, urllib.request

CONFIG_EXTRA = []   # otras carpetas de configuración cuyas listas sensibles también frenan (las agrega el programa)

TOPE_PEDIDO = 100 * 1024
TRAMOS_SECRETOS = {"secret", "secrets", "credential", "credentials", "credencial", "credenciales", ".envs", ".ssh", ".aws",
                   ".azure", ".gnupg", ".kube", ".docker"}
TRAMOS_DEBILES = {"key", "keys", "private"}
PARES_SECRETOS = {(".config", "gh"), (".config", "gcloud"), (".claude", "projects")}
NOMBRE_SECRETO = re.compile(
    r"^(\.env(?![._-](example|sample|template|dist)$)([._-].*)?|.+\.env|\.envrc|\.netrc|\.npmrc|\.pypirc|\.pgpass|\.git-credentials"
    r"|\.mcp\.json|\.claude\.json|settings\.local\.json|id_(rsa|ed25519|ecdsa|dsa)[^/]*|known_hosts|authorized_keys|kubeconfig"
    r"|.*\.(pem|key|p12|p8|pfx|ppk|ovpn|tfvars|tfstate|tfstate\.backup|keystore|jks|kdbx|keychain(-db)?)"
    r"|client_secret.*\.json|service-account.*\.json|\.yarnrc\.yml|auth\.json|\.htpasswd|local\.settings\.json"
    r"|\.vault-token|\.my\.cnf|pip\.conf|\.zsh_history|\.bash_history|history\.jsonl|.*transcripts?.*\.(jsonl|json|txt|md))$",
    re.I)
NOMBRE_SENSIBLE = re.compile(r"token(?!s)|secret|credential|credencial", re.I)
EXT_DATOS = {"", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".txt", ".db", ".properties", ".xml", ".plist",
             ".config", ".csv", ".sqlite", ".sqlite3", ".hcl", ".json5"}
EXT_COPIA = {".bak", ".old", ".orig"}
TRAMOS_NO_COPIAR = {".gemini", ".agents", ".antigravity", ".codex", ".cursor"}
CONTENIDO_BASE = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![0-9A-Z])|(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36}"
    rb"|(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}|(?<![A-Za-z0-9])xox[abpr]-|(?<![A-Za-z0-9_])AIza[0-9A-Za-z_-]{35}"
    rb"|(?<![A-Za-z0-9])[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|(?<![A-Za-z0-9_])ntn_[A-Za-z0-9]{20,}|(?<![A-Za-z0-9_])secret_[A-Za-z0-9]{40,}"
    rb"|(?<![A-Za-z0-9_])hf_[A-Za-z0-9]{30,}|glpat-[A-Za-z0-9_-]{20,}|(?<![A-Za-z0-9_])ya29\.[A-Za-z0-9_-]{20,}"
    rb"|(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    rb'|"private_key"\s*:')
CONTENIDO_EXTRA = (rb"-----BEGIN [A-Z ]*PRIVATE KEY BLOCK-----|(?<![A-Za-z0-9])APP_USR-[0-9]{8,}-|(?<![A-Za-z0-9_])EAA[A-Za-z0-9]{40,}"
                   rb"|(?<![A-Za-z0-9_])GOCSPX-[A-Za-z0-9_-]{20,}|(?<![A-Za-z0-9_])SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
                   rb"|(?<![A-Za-z0-9_])shpat_[A-Za-z0-9]{20,}|://[^/\s:@]{1,64}:[^/\s@]{3,}@")
CONTENIDO_SECRETO = re.compile(CONTENIDO_BASE.pattern + b"|" + CONTENIDO_EXTRA)
CARPETAS_DE_LLAVES = [".ssh", ".aws", ".gnupg", ".config/gh", ".docker", ".kube", ".gemini", ".codex", "Library/Keychains",
                      ".config/gcloud", ".azure", ".oci", ".password-store", ".config/op", ".notebooklm", ".cerebro"]
CONFIG_CLAUDE = re.compile(r"^(settings.*\.json|launch\.json|mcp.*\.json)(\.(bak|old|orig))?$", re.I)
EXT_PLANILLA = (".csv", ".tsv", ".xls", ".xlsx", ".xlsm", ".ods", ".numbers")
NOMBRE_PERSONAS = re.compile(r"(cliente|contacto|empleado|nomina|nómina|sueldo|liquidaci|legajo|paciente|usuario|socio|suscriptor|"
                             r"(?<![a-z])leads?(?![a-z])|padron|padrón|alumno|candidato|curriculum|currículum|(?<![a-z])dni(?![a-z])|extracto)", re.I)
TOPE_ARCHIVO = 300 * 1024
TOPE_ENTRADA = 1024 * 1024
MAX_ARCHIVOS = 500


class Salida(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo, self.mensaje = codigo, mensaje


def _norm_ruta(p):
    return unicodedata.normalize("NFC", str(p)).replace("\\", "/").rstrip("/").casefold() + "/"


def _config_claude():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def _leer_lista(arch):
    """[(ruta, motivo)] de una lista de carpetas sensibles. Sin archivo: []. Existe y no se lee: falla cerrado."""
    if not os.path.exists(arch):
        return []
    try:
        with open(arch, encoding="utf-8-sig", errors="replace") as f:
            lineas = f.read().splitlines()
    except OSError:
        sys.stderr.write("Aviso de privacidad: no pude leer %s; por precaución no se manda nada ✗\n" % arch)
        return [(os.sep, "la lista de carpetas sensibles existe pero no se puede leer")]
    salida = []
    for l in lineas:
        l = l.strip()
        if not l or l.startswith("#"):
            continue
        ruta, _, motivo = l.partition("|")
        ruta = os.path.expanduser(ruta.strip())
        if not ruta:
            continue
        if not os.path.isabs(ruta):
            ruta = os.path.join(os.path.expanduser("~"), ruta)
        salida.append((os.path.realpath(ruta), motivo.strip() or "carpeta sensible"))
    return salida


def leer_sensibles():
    """<config>/metodo/sensibles.txt (METODO_SENSIBLES lo cambia, solo para pruebas). Las carpetas de CONFIG_EXTRA se SUMAN:
    una lista de más solo puede frenar más, nunca menos."""
    propia = os.environ.get("METODO_SENSIBLES")
    archivos = [propia] if propia else [os.path.join(c, "metodo", "sensibles.txt") for c in [_config_claude()] + CONFIG_EXTRA]
    salida = []
    for arch in archivos:
        salida += [x for x in _leer_lista(arch) if x not in salida]
    return salida


def aviso_planillas(nombres, tope=5):
    h = [n for n in nombres if os.path.basename(str(n)).lower().endswith(EXT_PLANILLA) and NOMBRE_PERSONAS.search(os.path.basename(str(n)))][:tope]
    if h:
        sys.stderr.write("Aviso: entre lo que se manda hay planillas que parecen tener datos de personas o clientes (%s). Esos datos solo van a una IA con «no entrenar» registrado.\n" % ", ".join(h))


def es_secreto(rel, debiles=True):
    partes = [x for x in rel.replace("\\", "/").split("/") if x]
    if not partes:
        return False
    bajas = [x.lower() for x in partes]
    tramos = TRAMOS_SECRETOS | TRAMOS_DEBILES if debiles else TRAMOS_SECRETOS
    if any(x in tramos for x in bajas) or any(p in PARES_SECRETOS for p in zip(bajas, bajas[1:])):
        return True
    nombre = partes[-1]
    if NOMBRE_SECRETO.match(nombre):
        return True
    raiz, ext = os.path.splitext(nombre)
    if ext.lower() in EXT_COPIA:
        if NOMBRE_SECRETO.match(raiz):
            return True
        ext = os.path.splitext(raiz)[1]
    return bool(NOMBRE_SENSIBLE.search(nombre)) and ext.lower() in EXT_DATOS


def no_se_copia(rel):
    """Config de otras herramientas, y dentro de .claude/ lo que es configuración (hooks/, settings*, launch, mcp), no notas."""
    partes = [x for x in rel.split("/") if x]
    bajas = [x.casefold() for x in partes]
    if any(x in TRAMOS_NO_COPIAR for x in bajas) or ".git" in bajas:
        return True
    if ".claude" in bajas:
        despues = bajas[bajas.index(".claude") + 1:]
        if "hooks" in despues[:-1] or (despues and CONFIG_CLAUDE.match(despues[-1])):
            return True
    return False


def motivo_nombre(rel, raiz=""):
    # Si el repo ES una carpeta .claude (ej. ~/.claude), sus rutas cuentan como «.claude/<ruta>»: así projects/, hooks/ y settings*.json quedan afuera.
    efectivo = ".claude/" + rel if os.path.basename(raiz.rstrip("/")) == ".claude" else rel
    if es_secreto(efectivo):
        return "nombre de archivo de claves o entornos"
    if no_se_copia(efectivo) or CONFIG_CLAUDE.match(os.path.basename(rel)):
        return "configuración de herramientas"
    return None


def leer_pedido(ruta):
    """El pedido es texto de la persona: archivo común, tuyo, ≤100 KB, sin forma de clave."""
    casa = os.path.realpath(os.path.expanduser("~"))
    real = os.path.realpath(ruta)
    for r in (os.path.abspath(ruta), real):
        if es_secreto(os.path.basename(r)):
            raise Salida(64, "Falta: «%s» parece un archivo de claves: no se manda ✗" % os.path.basename(ruta))
        if (r + "/").startswith(casa + "/"):
            rel = r[len(casa) + 1:]
            if es_secreto(rel, debiles=False) or any((rel + "/").lower().startswith(d.lower() + "/") for d in CARPETAS_DE_LLAVES):
                raise Salida(64, "Falta: «%s» está en una carpeta de llaves o de claves: no se manda ✗" % os.path.basename(ruta))
    try:
        fd = os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        raise Salida(64, "Falta: no pude abrir el pedido (%s; un enlace simbólico no se sigue) ✗" % e.__class__.__name__)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > TOPE_PEDIDO:
            raise Salida(64, "Falta: el pedido no es un archivo común o pasa de %d KB ✗" % (TOPE_PEDIDO // 1024))
        if st.st_uid != os.getuid():
            raise Salida(64, "Falta: el archivo del pedido no es tuyo: no lo mando ✗")
        crudo = os.read(fd, TOPE_PEDIDO + 1)
    finally:
        os.close(fd)
    if CONTENIDO_SECRETO.search(crudo):
        raise Salida(64, "Falta: el pedido trae algo con forma de clave: no se manda ✗")
    try:
        return crudo.decode("utf-8")
    except UnicodeDecodeError:
        raise Salida(64, "Falta: el pedido no es texto UTF-8 ✗")


def _cierre(texto):
    for etiqueta in ("archivo", "diff", "pedido"):
        texto = texto.replace("</" + etiqueta, "<\\/" + etiqueta)
    return texto


def _nombre_etiqueta(rel):
    return re.sub(r'[<>"\r\n]', "_", rel)


def estimar_tokens(*textos):
    """Por exceso a propósito: bytes/1,5 (código denso y los tokenizadores nuevos llegan a ~1,5 bytes por token)."""
    return math.ceil(sum(len(t.encode("utf-8")) for t in textos) / 1.5) + 300


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


ABRIR = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinRedireccion)   # sin proxies ni redirecciones: la llave no se desvía


def _fuera_de_limites(real):
    casa = os.path.realpath(os.path.expanduser("~"))
    if (real + "/").startswith(casa + "/"):
        rel = real[len(casa) + 1:]
        if es_secreto(rel, debiles=False) or any((rel + "/").lower().startswith(d.lower() + "/") for d in CARPETAS_DE_LLAVES):
            return True
    return False


def _leer_archivo(ruta, rel):
    """(texto, None) o (None, motivo)."""
    if os.path.islink(ruta):
        return None, "enlace simbólico"
    try:
        if os.path.getsize(ruta) > TOPE_ARCHIVO:
            return None, "pasa de %d KB" % (TOPE_ARCHIVO // 1024)
        with open(ruta, "rb") as f:
            crudo = f.read(TOPE_ARCHIVO + 1)
    except OSError:
        return None, "no se pudo leer"
    if CONTENIDO_SECRETO.search(crudo):
        return None, "contenido con forma de clave"
    if b"\x00" in crudo:
        return None, "binario"
    try:
        return crudo.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "no es texto UTF-8"


def reunir_entrada(rutas):
    """[(nombre, texto)], [(nombre, motivo)]. El freno de carpetas sensibles lo corre el programa ANTES, sobre cada ruta."""
    incluidos, excluidos = [], []
    for bruto in rutas:
        real = os.path.realpath(os.path.expanduser(bruto))
        if not os.path.exists(real):
            raise Salida(64, "Falta: no existe la entrada «%s» ✗" % bruto)
        if _fuera_de_limites(real):
            raise Salida(64, "Falta: «%s» está en una carpeta de llaves o de claves: no se manda ✗" % bruto)
        if os.path.isfile(real):
            base = os.path.dirname(real)
            lista = [real]
        else:
            base = real
            lista = []
            for dp, dns, fns in os.walk(real, followlinks=False):
                dns[:] = sorted(d for d in dns if not d.startswith(".") and not es_secreto(d, debiles=False))
                lista += [os.path.join(dp, f) for f in sorted(fns) if not f.startswith(".")]
        for ruta in lista:
            rel = os.path.relpath(ruta, base).replace("\\", "/")
            nombre = rel if os.path.isdir(real) else os.path.basename(real)
            motivo = motivo_nombre(nombre, base)
            if motivo:
                excluidos.append((nombre, motivo))
                continue
            texto, m = _leer_archivo(ruta, nombre)
            if m:
                excluidos.append((nombre, m))
                continue
            incluidos.append((nombre, texto))
            if len(incluidos) > MAX_ARCHIVOS:
                raise Salida(64, "Falta: más de %d archivos de entrada; elegí una carpeta más chica ✗" % MAX_ARCHIVOS)
    return incluidos, excluidos


def armar_mensaje(pedido, piezas):
    partes = ["<pedido>\n%s\n</pedido>" % _cierre(pedido.strip())]
    for rel, texto in piezas:
        partes.append('<archivo ruta="%s">\n%s\n</archivo>' % (_nombre_etiqueta(rel), _cierre(texto.rstrip("\n"))))
    return "\n\n".join(partes)


def escribir_respuesta(texto, salida, avisos, resguardo):
    """Escribe en --salida (sin sobrescribir) o stdout. Devuelve el destino ('' = stdout). Si falla, copia a salvo y avisa."""
    try:
        if salida:
            carpeta = os.path.dirname(os.path.abspath(salida))
            os.makedirs(carpeta, exist_ok=True)
            fd = os.open(salida, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, (texto + "\n").encode("utf-8"))
            finally:
                os.close(fd)
            return salida
        sys.stdout.write(texto + "\n")
        sys.stdout.flush()
        return ""
    except OSError as e:
        copia = os.path.join(resguardo, "ultima-respuesta.txt")
        try:
            os.makedirs(os.path.dirname(copia), exist_ok=True)
            fd2 = os.open(copia, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.write(fd2, (texto + "\n").encode("utf-8"))
            finally:
                os.close(fd2)
            donde = "; copia a salvo en " + copia
        except OSError:
            donde = ""
        avisos.append("no pude escribir --salida (%s); la respuesta va por stdout%s" % (e.__class__.__name__, donde))
        sys.stdout.write(texto + "\n")
        return ""
