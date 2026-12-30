#!/usr/bin/env python3
"""portero — ante cada pedido de trabajo elige qué skill o ayudante corresponde, y no deja empezar sin abrirlo.

Por qué existe: con muchas skills instaladas, Claude Code recorta el listado, la sesión ve casi todas solo por el nombre y no las abre.
Qué hace:
  1. Mensaje nuevo (UserPromptSubmit): un modelo barato mira TODO lo instalado con su explicación y los últimos mensajes, y elige
     (portero_elegir.py). La sesión recibe «Para este pedido corresponde: skill X …». Tope: 8 segundos.
  2. Antes de la primera acción de trabajo (PreToolUse) y antes de dar por terminada una respuesta (Stop), si la elegida no se abrió, frena
     con su nombre (portero_freno.py). Leer y buscar no se frena. Salida: la skill metodo:no-corresponde con motivo y razón; otra llamada al
     modelo barato decide si es cierta, y queda anotada.
  3. Lo mismo para el encargo de cada ayudante (PreToolUse de Agent|Task + SubagentStart + SubagentStop).
  4. A la vez y por separado, elige qué ayudante es del oficio y qué clase de trabajo es; con eso el radar dice IA, modelo y esfuerzo
     (portero_reparto.py). Si la sesión se pone a hacerlo ella, se frena una sola vez por pedido. Si esto falla, lo demás sigue igual.
Si el elegidor falla o está apagado, el mensaje sigue con el aviso de antes, sin IA: cruza las palabras del pedido con un índice y una
tabla de tipos de trabajo (OFICIOS) e imprime UNA línea consultiva (hasta 800 caracteres). La caída se avisa en pantalla.
No le preguntan al elegidor: "/comando", confirmaciones (sí/ok/dale…), saludos y charla corta, avisos del sistema.
Qué sale de la computadora: el pedido, los últimos mensajes, el encargo de cada ayudante, la razón para no abrir una pieza, el nombre de la
carpeta y las explicaciones de lo instalado van al mismo servicio de Claude de la sesión; a nadie más.
Qué se guarda: qué pieza se eligió y si se abrió. Nunca el texto del pedido (el aviso por palabras anota ≤6 palabras normalizadas).

Archivos: índice ~/.claude/mapa/portero-indice.json · en ~/.claude/state/portero/: <sesión>.json (estado), pendientes/, elegidor/,
elegidor.jsonl (qué se eligió y qué pasó), registro.jsonl (el aviso por palabras; formato fijo), errores.log.

Disparador: automático (UserPromptSubmit; PreToolUse; PostToolUse y PostToolUseFailure de Skill|Agent|Task; PostToolUse de Read (con una pieza pendiente); SubagentStart; Stop y SubagentStop).
Apagado: PORTERO_OFF=1 o ~/.claude/state/portero/apagado (todo) · PORTERO_ELEGIDOR_OFF=1 o ~/.claude/state/portero/elegidor-apagado (queda
el aviso por palabras, sin IA ni frenos) · PORTERO_REPARTO_OFF=1 o ~/.claude/state/portero/reparto-apagado (solo lo de 4).
Probar: echo '{"prompt":"armame un Excel de gastos del mes","session_id":"x","cwd":"/tmp"}' | python3 "${CLAUDE_PLUGIN_ROOT}/scripts/portero.py"
Pruebas: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_portero*.py" (desde la raíz del repo)
"""
import contextlib
import glob
import hashlib
import hmac
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
CFG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(HOME, ".claude")
MAPA_DIR = os.path.join(CFG, "mapa")
MAPA_JSON = os.path.join(MAPA_DIR, "mapa.json")
INDICE = os.path.join(MAPA_DIR, "portero-indice.json")
ESTADO = os.environ.get("PORTERO_ESTADO") or os.path.join(CFG, "state", "portero")

UMBRAL = 2.5          # puntaje mínimo de la mejor pieza para hablar
RELATIVO = 0.45       # una candidata se muestra si llega a esta parte del puntaje de la mejor
MAX_SKILLS, MAX_AGENTES, MAX_VECES = 4, 1, 2      # por mensaje, y veces que una misma pieza se muestra en la sesión
MAX_GLOSA = 80
MAX_LINEA = 800
# El tope del listado deja casi todas las skills sin descripción, y la sesión no las mira sola: se le pide que mire y se le muestra qué hacen.
PEDIDO_DE_MIRAR = ("Antes de hacerlo a mano, mirá tu lista de skills y ayudantes: si una es del oficio de este pedido, abrila con la "
                   "herramienta Skill. Si ninguna cambia cómo se hace, seguí sin nombrarlas. Para esto: ")
MIN_PEDIDO = 25
MIN_PALABRAS = 4         # con el elegidor: «no doy más con esto» es corto y es un pedido; de la charla se ocupa es_charla
MAX_ENTRADA = 2_000_000  # bytes que se guardan de lo que manda Claude Code: con más, calla
DIAS_ESTADO = 30         # un estado de sesión más viejo se borra
ESPERA_MAPA = 120        # segundos que puede tardar el armado suelto del mapa; después se corta
MAX_LECTURA = 500_000  # tope antes de buscar etiquetas: un pegado enorme no demora el mensaje (B16)
VERSION_INDICE = 3
RITUALES = {"arrancar", "cerrar", "fable-start", "otra-sesion"}
NO_CORRESPONDE = "no-corresponde"      # la skill con la que Claude dice que la pieza elegida no va

ETIQUETAS = ("<task-notification", "<command-", "<cross-session-message", "<system-reminder", "<side-sessions-event", "<ci-monitor-event", "<agent-message", "<local-command", "<bash-input", "<bash-stdout")

_NOMBRES_ETIQUETA = "|".join(re.escape(e[1:]) for e in ETIQUETAS)
_BLOQUE_ETIQUETA = re.compile(r"<(?:%s)[^<>]*>.*?(?:</(?:%s)[^<>]*>|\Z)" % (_NOMBRES_ETIQUETA, _NOMBRES_ETIQUETA), re.DOTALL)


def quitar_etiquetas(prompt, tope=MAX_LECTURA):
    """Saca los bloques de sistema (<system-reminder>…</system-reminder>, etc.; uno sin cerrar llega hasta el final)."""
    return _BLOQUE_ETIQUETA.sub(" ", prompt[:tope])
CONFIRMA = {"si", "ok", "okay", "dale", "listo", "no", "gracias", "perfecto", "bueno", "genial", "adelante", "hecho",
            "vale", "claro", "seguime", "segui", "continua", "continuar", "buenisimo", "joya", "barbaro", "muchas",
            "por", "favor", "entendido", "exacto", "correcto", "bien", "todo", "eso", "esa", "ese", "yes", "thanks"}
VERBOS_TAREA = {"armar", "armame", "arma", "armalo", "crear", "crea", "creame", "hacer", "haceme", "hace", "analizar",
                "analiza", "analizame", "revisar", "revisa", "revisame", "escribir", "escribi", "escribime", "disenar",
                "disena", "disename", "calcular", "calcula", "calculame", "buscar", "busca", "buscame", "investigar",
                "investiga", "implementar", "implementa", "arreglar", "arregla", "arreglame", "generar", "genera",
                "preparar", "prepara", "redactar", "redacta", "redactame", "construir", "construi", "optimizar",
                "optimiza", "auditar", "audita", "convertir", "convierte", "exportar", "exporta", "mejorar", "mejora",
                "actualizar", "actualiza", "migrar", "migra", "planificar", "planifica", "traducir", "traduci",
                "resumir", "resumi", "armemos", "hagamos", "necesito", "quiero", "build", "create", "write",
                "analyze", "review", "design", "fix", "implement", "make", "generate"}
GENERICAS = {"usar", "uso", "cuando", "when", "use", "user", "para", "this", "that", "with", "quiero", "necesito",
             "puedes", "podes", "poder", "hacer", "algo", "cosa", "cosas", "tambien", "ahora", "favor", "mas",
             "tengo", "tenes", "tiene", "esta", "este", "estos", "estas", "todo", "toda", "todos", "todas", "nuevo",
             "nueva", "otro", "otra", "como", "pero", "porque", "luego", "antes", "despues", "mismo", "misma",
             "cada", "cual", "donde", "quien", "hay", "ser", "son", "fue", "van", "vamos", "sobre", "entre", "momento",
             "hora", "horas", "dia", "dias", "vez", "veces"} | set("""
about aca across agent agente agentes ahora algo all alla also and antes any archivo archivos
are asi asks based bien build cada cambio cambios can carpeta claude code como con cosa
cosas create cual cuales cuando dato del desde despues dia dias donde ejemplo entre esta estas
este esto estos etc favor fila file files for from fue hace hacer hacia
haiku hasta hay hecho help high hora including into its las linea lineas lista listo los
low luego make mas medium misma mismo momento muy necesito need needs new nombre not nueva
nuevo onto opus otra otro para parte partes paso pasos pedido pedidos pero poder podes por
porque project projects proyecto proyectos puedes punto puntos que quien quiero ruteo say says segun ser
sesion sesiones sin sino sirve skill skills sobre sola solo son sonnet such tambien tarea tareas
task tasks tech tenes tengo texto that the their them these this those through tiene toda
todas todo todos tras una unas unos usala usalo usar use used user users using uso
vamos van veces vez via wants when with work working you your
""".split())

_PALABRAS_VACIAS = {"de", "la", "el", "los", "las", "un", "una", "unos", "unas", "para", "con", "por", "sin", "sobre",
                    "entre", "tras", "hacia", "desde", "hasta", "del", "al", "que", "como", "cual", "cuales", "the",
                    "and", "for", "with", "from", "that", "this", "these", "those", "into", "onto", "about"}


def _normalizar_local(texto):
    if not texto:
        return ""
    nfd = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def raiz(p):
    """Raíz corta, para que 'planificar' y 'planificación', o 'reportes' y 'reporte', coincidan."""
    for s in ("amientos", "amiento", "aciones", "acion", "iendo", "ando", "arla", "arlo", "ing", "es", "s"):
        if p.endswith(s) and len(p) - len(s) >= 4:
            return p[:-len(s)]
    return p


def palabras(texto):
    out = []
    for w in re.findall(r"[a-z0-9]+", _normalizar_local(texto)):
        if len(w) >= 3 and w not in GENERICAS and w not in _PALABRAS_VACIAS and not w.isdigit():
            out.append(raiz(w))
    return out


# Las descripciones están en castellano o en inglés: cada renglón es una idea y todas sus formas valen por igual.
PARES = """
mail correo email emails newsletter
presentacion diapositiva slide deck pptx powerpoint
anuncio pauta campana ads campaign ppc
planilla excel spreadsheet xlsx
seguridad vulnerabilidad agujero security vulnerability owasp
informe reporte report
diseno disena disenar design ui interfaz pantalla boton visual
celular movil mobile responsive
traducir traduccion translation
factura facturacion invoice billing
grafico graficos chart graph dataviz visualization
tablero dashboard panel
reunion reuniones meeting minuta
contrato contract clausula nda
precio precios pricing
prueba pruebas test tests testing tdd
error falla fallo bug roto rompe debug debugging diagnosticar traceback
arreglar arregla corregir fix
revisar revisa review auditar audita audit
codigo code
publicar desplegar deploy deployment hosting launch
servidor server vps backend
base datos database sql postgres postgresql
rendimiento lento lenta velocidad performance slow
accesibilidad accessibility wcag
investigar investigacion research
plan planear planea planificar planning
criticar critica critique critic
escribir redactar redacta writing copywriting copy
humanizar humaniza humanizalo humanize
buscador posicionamiento seo
tienda ecommerce shop shopify
cliente clientes customer
venta ventas vender sales
prospecto lead leads prospecting
legal ley socio socios sociedad srl law
impuesto impuestos tax
broker acciones bolsa stock ibkr trading inversion inversiones
presupuesto gastos patrimonio finanzas finance finances budget
auto automotor vehiculo
nota notas vault obsidian
video videos animacion animation motion
imagen imagenes foto fotos image photo
marca brand branding
automatizar automatizacion automation workflow n8n zapier
conector conectores mcp connector
permiso permisos permission permissions
hook hooks aviso avisos
documento documentacion documentation docs
word docx
pdf
libro notebook notebooklm cuaderno
mapa mapas maps map gis
rama ramas unir commit merge branch git
respaldo backup
modelo modelos model models
precision esfuerzo radar
vigia novedades
transcribir audio transcribe transcripcion
whatsapp chat chats mensaje mensajes
python script scripts
app aplicacion application
navegador chrome browser
encuesta encuestas survey
inventario stock inventory reposicion
runway caja cash cfo
odoo erp
api endpoint
arquitectura architecture sistema
refactor simplificar simplify
"""
PAR = {}
for _g in PARES.strip().splitlines():
    for _w in _g.split():
        PAR.setdefault(raiz(_w), set()).update(raiz(x) for x in _g.split())

_INICIO_TAREA = re.compile(r"(?:^|\n)[ \t]*(?:task|tarea)[ \t]*(?:\([^)\n]{0,80}\))?:[ \t]*", re.I)
_NO_ES_TAREA = re.compile(r"[ \t]*(?:ruteo|limites?|no toques|no tocar)\b")


def solo_la_tarea(pedido):
    """De un encargo de otra sesión, solo lo que hay que hacer: sin los antecedentes, la línea de ruteo ni lo que no se toca.
    Sin la marca «Task:» queda el pedido entero."""
    m = _INICIO_TAREA.search(pedido[:20000])
    if m and len(pedido) - m.end() >= MIN_PEDIDO:
        pedido = pedido[m.end():]
    renglones = [r for r in pedido[:4000].split("\n") if not _NO_ES_TAREA.match(_normalizar_local(r))]
    texto = re.sub(r"https?://\S+|`[^`\n]{25,}`|~?/[\w./~-]{12,}", " ", "\n".join(renglones))
    return texto.strip()[:1500]


SEGURO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:.\-]{0,63}")
CONECTOR = re.compile(r"(?=.{1,64}\Z)[A-Za-z0-9_][A-Za-z0-9_:.\-]*(?: [A-Za-z0-9_:.\-]+){0,3}")   # los de claude.ai llevan espacios: hasta 4 palabras
MODELO = re.compile(r"[a-z0-9.\-]{1,30}")
TOPE_LOG = 1024 * 1024


def seguro(texto, tipo=""):
    """Lista blanca para los nombres que vienen de mapa.json (plugins de terceros): una sola palabra (un conector, hasta cuatro), 64 caracteres."""
    return isinstance(texto, str) and (CONECTOR if tipo == "mcp" else SEGURO).fullmatch(texto) is not None


def cerrar_permisos(ruta):
    """0600 también si el archivo ya existía (os.open solo pone el permiso al crearlo)."""
    try:
        os.chmod(ruta, 0o600)
    except OSError:
        pass


def asegurar_dir(ruta):
    os.makedirs(ruta, mode=0o700, exist_ok=True)


def rotar(ruta):
    try:
        if os.path.getsize(ruta) > TOPE_LOG:
            os.replace(ruta, ruta + ".1")
    except OSError:
        pass


def anexar(ruta, texto):
    """Agrega una línea a un archivo privado (0600), rotándolo a .1 al pasar 1 MB."""
    asegurar_dir(os.path.dirname(ruta))
    rotar(ruta)
    fd = os.open(ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    cerrar_permisos(ruta)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(texto)


def huella_secreta(sesion, texto):
    """La marca de un texto, mezclada con un secreto al azar de esta sesión: con el registro en la mano no se puede comprobar si alguien pidió tal cosa.
    El secreto se borra en la primera limpieza después de una hora sin uso (al abrir una sesión o en otra consulta). Si no se puede guardar, cada marca es única: se consulta de más, nunca se cruza."""
    ruta, sal = os.path.join(ESTADO, "elecciones", sesion + ".sal"), b""
    try:
        asegurar_dir(os.path.dirname(ruta))
        for _ in range(20):
            try:
                fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(os.urandom(32))
            except (FileExistsError, PermissionError):
                pass
            with open(ruta, "rb") as f:
                sal = f.read()
            edad = time.time() - os.path.getmtime(ruta)
            if len(sal) == 32:
                if edad > 600:
                    os.utime(ruta)       # en uso: que no venza a mitad de la sesión
                break
            if edad > 5:
                os.unlink(ruta)          # la dejó a medias uno que murió
            time.sleep(0.01)             # otro proceso la está escribiendo
    except OSError as e:
        log_error("sal: %s" % donde(e))
    return hmac.new(sal if len(sal) == 32 else os.urandom(32), texto.encode("utf-8", "replace"), hashlib.sha256).hexdigest()


def escribir_privado(ruta, texto):
    asegurar_dir(os.path.dirname(ruta))
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    cerrar_permisos(ruta)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)


def escribir_atomico(ruta, texto):
    """Escribe aparte y cambia de una vez: otra sesión o un ayudante nunca lee un archivo a medias."""
    tmp = "%s.tmp%d-%d" % (ruta, os.getpid(), time.time_ns() % 1000000)
    escribir_privado(tmp, texto)
    try:
        insistir(lambda: os.replace(tmp, ruta))
    except PermissionError:
        os.unlink(tmp)
        raise


def insistir(hacer):
    """Windows niega por un instante leer o borrar un archivo que otro proceso está cambiando: no es que no esté. Hasta 0,35 segundos."""
    for intento in range(8):
        try:
            return hacer()
        except PermissionError:
            if intento == 7:
                raise
            time.sleep(0.05)


def leer_json(ruta):
    def leer():
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    return insistir(leer)


def donde(e):
    """Qué falló y en qué renglón, sin el texto del error: algunos traen adentro lo que se estaba procesando."""
    t = e.__traceback__
    while t and t.tb_next:
        t = t.tb_next
    return "%s en %s:%s" % (type(e).__name__, os.path.basename(t.tb_frame.f_code.co_filename) if t else "?", t.tb_lineno if t else "?")


def log_error(msg):
    try:
        anexar(os.path.join(ESTADO, "errores.log"),
               "%s %s\n" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), str(msg)[:300].replace("\n", " ")))
    except Exception:
        pass


# ---------------------------------------------------------------- índice

def _puede_skill(herramientas):
    """Misma regla que skill-en-agente.py: sin lista (o '*') carga skills; con lista, solo si trae Skill."""
    if not herramientas:
        return True
    if isinstance(herramientas, str):
        herramientas = [herramientas]
    return any(h in ("*", "Skill") for h in herramientas) or any("All" in str(h) for h in herramientas)


def _ruta_agente(plugin, archivo, rutas_plugin):
    base = rutas_plugin.get(plugin)
    if not base:
        return ""
    base = os.path.expanduser(base)
    for pat in (os.path.join(base, "agents", archivo), os.path.join(base, "agents", "**", archivo), os.path.join(base, archivo)):
        hit = glob.glob(pat, recursive=True)
        if hit:
            return hit[0].replace(HOME, "~", 1)
    return os.path.join(base, "agents", archivo).replace(HOME, "~", 1)


def construir_indice():
    with open(MAPA_JSON, encoding="utf-8") as f:
        m = json.load(f)
    rutas_plugin = {p.get("nombre"): p.get("ruta_instalacion", "") for p in m.get("plugins", [])}
    piezas = []

    def add(tipo, nombre, corto, desc, usos, **extra):
        if corto in RITUALES:
            return             # arrancar y cerrar los pide la persona o la apertura: no son el oficio de ningún pedido
        veces = {}
        for w in palabras(str(desc)[:3000]):
            veces[w] = veces.get(w, 0) + 1
        nom = sorted(set(palabras(corto.replace("-", " ").replace("_", " "))))
        piezas.append(dict(t=tipo, n=nombre, c=corto, nw=nom, w=veces, l=sum(veces.values()), g=limpiar_glosa(desc), u=int(usos or 0), **extra))

    for s in m.get("skills_personales", []):
        add("skill", s["nombre"], s["nombre"], s.get("descripcion", ""), s.get("usos_90d"), k=True, p="")
    for a in m.get("agentes", []):
        add("agente", a["nombre"], a["nombre"], a.get("descripcion", ""), a.get("usos_90d"), k=True, p="",
            md=a.get("modelo") or "", sk=_puede_skill(a.get("herramientas")), pm=bool(a.get("es_pm")))
    for s in m.get("skills_plugin", []):
        corto = s["nombre"]
        add("skill", s.get("invocacion") or "%s:%s" % (s.get("plugin"), corto), corto, s.get("descripcion", ""),
            s.get("usos_90d"), k=bool(s.get("cargado", True)), p=s.get("plugin", ""))
    for a in m.get("agentes_plugin", []):
        corto = a["nombre"]
        cargado = bool(a.get("cargado", True))
        extra = {} if cargado else {"r": _ruta_agente(a.get("plugin", ""), a.get("archivo", ""), rutas_plugin)}
        add("agente", a.get("invocacion") or "%s:%s" % (a.get("plugin"), corto), corto, a.get("descripcion", ""),
            a.get("usos_90d"), k=cargado, p=a.get("plugin", ""), md=a.get("modelo") or "",
            sk=_puede_skill(a.get("herramientas")), pm=False, **extra)
    vistos = set()
    for s in m.get("servidores_mcp", []):
        nom = (s.get("nombre") or "").strip()
        clave = nom.lower()
        if len(nom) < 3 or clave in ("mcp", "memory") or clave in vistos or not s.get("habilitado"):
            continue
        vistos.add(clave)
        add("mcp", nom, nom, "", s.get("usos_90d"), k=True, p=s.get("plugin", ""))
    # frecuencia de documento (para pesar por rareza); las piezas sin nombre propio útil no suman
    df = {}
    for p in piezas:
        for w in set(p["nw"]) | set(p["w"]):
            df[w] = df.get(w, 0) + 1
    nombres = sorted({p["c"].lower() for p in piezas} | {p["n"].lower() for p in piezas})
    indice = {"v": VERSION_INDICE, "mapa_mtime": os.path.getmtime(MAPA_JSON), "N": len(piezas), "df": df,
              "medio": sum(p["l"] for p in piezas) / max(1, len(piezas)),
              "piezas": piezas, "nombres": nombres}
    tmp = INDICE + ".tmp%d" % os.getpid()
    escribir_privado(tmp, json.dumps(indice, ensure_ascii=False, separators=(",", ":")))
    os.replace(tmp, INDICE)
    return indice


def indice_valido(ind):
    try:
        if not (isinstance(ind, dict) and isinstance(ind["N"], int) and isinstance(ind.get("medio"), (int, float)) and isinstance(ind["df"], dict)
                and isinstance(ind["piezas"], list) and isinstance(ind["nombres"], list)):
            return False
        for p in ind["piezas"]:
            if not (isinstance(p["n"], str) and isinstance(p["c"], str) and isinstance(p["nw"], list)
                    and isinstance(p["w"], dict) and isinstance(p["l"], int) and p["t"] in ("skill", "agente", "mcp")):
                return False
        return True
    except (KeyError, TypeError):
        return False


def lanzador_mapa():
    propio = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mapa.py")
    otro = os.path.join(CFG, "scripts", "mapa")
    return propio if os.path.isfile(propio) else otro if os.path.isfile(otro) else None


def armar_mapa():
    """Corre en un proceso aparte (`portero.py --armar-mapa`): arma el mapa y lo corta si se cuelga, para que no quede dando vueltas. Dice si anduvo."""
    try:
        return subprocess.run([sys.executable, lanzador_mapa(), "actualizar"], timeout=ESPERA_MAPA, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except subprocess.TimeoutExpired:
        log_error("mapa actualizar: se cortó a los %s s" % ESPERA_MAPA)
        return False


def lanzar_mapa(que="--armar-mapa"):
    """Pide el mapa (o la lista del elegidor) suelto: el mensaje no espera."""
    if que == "--armar-mapa" and not lanzador_mapa():
        return
    aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    try:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), que], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **aparte)
    except Exception as e:
        log_error("mapa actualizar: %s" % e)


def cargar_indice():
    mapa_ok = os.path.isfile(MAPA_JSON)
    if not mapa_ok:
        # una sola vez por carpeta de estado: pedirle a `mapa` que lo genere
        marca = os.path.join(ESTADO, "intento-mapa")
        if not os.path.exists(marca):
            escribir_privado(marca, "")
            lanzar_mapa()        # el portero habla desde el próximo mensaje, con el mapa ya hecho
        if not os.path.isfile(INDICE):
            return None
    if mapa_ok and (not os.path.isfile(INDICE) or os.path.getmtime(MAPA_JSON) > os.path.getmtime(INDICE)):
        try:
            return construir_indice()
        except Exception as e:
            log_error("construir índice: %s" % e)
    try:
        with open(INDICE, encoding="utf-8") as f:
            ind = json.load(f)
        if not indice_valido(ind):
            log_error("índice con forma inválida: se reconstruye")
            try:
                os.remove(INDICE)
            except OSError:
                pass
            return construir_indice() if mapa_ok else None
        if ind.get("v") != VERSION_INDICE and mapa_ok:
            return construir_indice()
        return ind
    except Exception as e:
        log_error("leer índice: %s" % e)
        return None


# ---------------------------------------------------------------- puntaje
# BM25 por campos (nombre y descripción), con el puntaje dividido por el largo del pedido: un encargo largo no suma por largo.
# Medido 2026-12-25 con pedidos reales etiquetados: ver tests/test_portero.py.

# Tipo de trabajo → piezas que cambian cómo se hace, aunque el pedido no comparta palabras con su descripción (un arreglo de código no
# dice «test-driven»). Se muestra la primera que exista en esta computadora. Orden: de lo más específico a lo más general.
OFICIOS = [
    (r"(skill|habilidad)\w* (nueva|propia)|(crear|armar|mejorar|optimizar|puntuar)\w* (una |la |esta |mi )?(skill|habilidad)|skill\b.{0,40}\b(resumen|que me)", ("skill-creator",)),
    (r"(agente|ayudante) nuevo|(crear|armar)\w* (un |el )?(agente|ayudante)", ("agent-creator", "crear-agente")),
    (r"(encontr|baj|instal|busc|vi)\w* .{0,40}\b(skill|habilidad)", ("buscar-skill-externa",)),
    (r"\b(dud|decid|elegi|convien|opcion)\w*.{0,80}\b(o|entre|versus|vs)\b", ("council", "decisiones-tecnicas")),
    (r"\b(plane|planific|plan de trabajo|como encarar|disena la solucion|arquitectura)\w*", ("fable-plan", "planear")),
    (r"\b(critic|destrui|que le falta|abogado del diablo)\w*", ("fable-critic", "criticar")),
    (r"\b(seguridad|vulnerab|permisos|credencial|acceso)\w*", ("security-and-hardening", "revision-seguridad")),
    (r"\b(pantalla|interfaz|boton|celular|se ve|diseno web|landing|maqueta|ux)\b", ("frontend-ui-engineering", "frontend-design")),
    (r"\b(error|falla|fallo|bug|rompe|rompio|roto|no anda|no funciona|causa|diagnostic)\w*", ("debugging-and-error-recovery",)),
    (r"\b(implement|program|codigo|funcion|script|endpoint|refactor|prueba automatica|pruebas|tests?)\w*", ("test-driven-development",)),
    (r"\b(lento|lenta|tarda|rendimiento|velocidad)\b", ("performance-optimization",)),
    (r"\b(investig|averigu|compar|fuentes)\w*", ("research-deep-dive", "deep-research")),
    (r"\b(mail|correo|mensaje|propuesta|posteo|carta|respuesta|texto)\b.{0,60}\b(cliente|proveedor|socio|publicar|mandar|enviar|suen|human)\w*", ("humanizalo",)),
]
OFICIOS = [(re.compile(rx), cortos) for rx, cortos in OFICIOS]
MAX_OFICIOS = 2


def de_oficio(ind, pedido):
    """Hasta MAX_OFICIOS skills por el tipo de trabajo. Mira el comienzo, que es donde se dice qué hacer."""
    texto = _normalizar_local(pedido[:900]).replace("\n", " ")
    propias = {}
    for p in ind["piezas"]:
        if p["t"] == "skill" and p["k"] and seguro(p["n"]):
            c = p["c"].lower()
            if c not in propias or (propias[c]["p"] and not p["p"]):
                propias[c] = p
    out = []
    for rx, cortos in OFICIOS:
        if rx.search(texto):
            p = next((propias[c] for c in cortos if c in propias), None)
            if p and p not in out:
                out.append(p)
        if len(out) >= MAX_OFICIOS:
            break
    return out


def largo_pedido(n):
    return math.sqrt(max(4, min(n, 60)))


def grupos_de(pedido):
    """[(formas {palabra: factor}, peso)]: cada idea del pedido con sus pares en el otro idioma. Lo primero que se pide pesa más."""
    q = {}
    for i, w in enumerate(palabras(pedido)):
        q.setdefault(w, 1.0 if i < 40 else 0.6)
    grupos, vistos = [], set()
    for w, peso in q.items():
        if w in vistos:
            continue
        formas = {w: 1.0}
        for x in PAR.get(w, ()):
            formas[x] = 1.0 if x in q else 0.7
            if x in q:
                vistos.add(x)
        grupos.append((formas, peso))
    return grupos


def puntuar(ind, grupos, cwd_words=frozenset()):
    """{tipo: [(puntaje, pieza, palabras que coincidieron)]} ordenado; las copias de una pieza cuentan una vez (gana la propia)."""
    N, df, medio = max(ind["N"], 1), ind["df"], ind["medio"] or 1
    divisor = largo_pedido(len(grupos))
    res = {"skill": [], "agente": [], "mcp": []}
    for p in ind["piezas"]:
        if not seguro(p["n"], p["t"]) or (p.get("p", "") and not seguro(p["p"])):
            continue
        nw, dw = p["nw"], p["w"]
        s, hit, en_nombre = 0.0, [], 0
        for formas, peso in grupos:
            mejor_forma, fue, por_nombre = 0.0, "", False
            for w, factor in formas.items():
                n = df.get(w)
                if not n:
                    continue
                idf = math.log(1 + (N - n + 0.5) / (n + 0.5))
                v = 0.0
                tf = dw.get(w, 0)
                if tf:
                    v = idf * tf * 2.2 / (tf + 1.2 * (0.5 + 0.5 * p["l"] / medio))
                if w in nw:
                    v += 1.6 * idf
                if v * factor > mejor_forma:
                    mejor_forma, fue, por_nombre = v * factor, w, w in nw
            if mejor_forma:
                s += mejor_forma * peso
                hit.append(fue)
                en_nombre += por_nombre
        de_la_carpeta = p["t"] == "agente" and bool(cwd_words & set(nw))
        if p.get("pm") and not (en_nombre or de_la_carpeta):
            continue           # un jefe de proyecto solo si el pedido lo nombra o se trabaja en su carpeta
        if p["t"] == "mcp" and (not en_nombre or p.get("u", 0) <= 0):
            continue
        if not hit or (len(hit) < 2 and not en_nombre):
            continue           # una sola palabra suelta de la descripción es casualidad
        s = s / divisor * (1 + 0.04 * math.log1p(p.get("u", 0))) + (2.0 if de_la_carpeta else 0.0)
        res[p["t"]].append((s, p, hit))
    for tipo, lista in res.items():
        lista.sort(key=lambda x: (-round(x[0], 3), 0 if x[1]["p"] == "" else 1, 0 if x[1]["k"] else 1))
        por_corto = {}
        for x in lista:
            c = x[1]["c"]
            ya = por_corto.get(c)
            if ya is None:
                por_corto[c] = x
            elif (ya[1]["p"] and not x[1]["p"] and x[0] >= ya[0] * 0.8) or (not ya[1]["k"] and x[1]["k"]):
                por_corto[c] = (max(ya[0], x[0]), x[1], x[2])
        res[tipo] = sorted(por_corto.values(), key=lambda x: -x[0])
    return res


def limpiar_glosa(desc):
    """Qué hace la pieza, corto y con lista blanca: la descripción puede venir de un paquete ajeno."""
    d = re.sub(r"[^\w ,;./+\-]", " ", str(desc or ""), flags=re.UNICODE)
    d = re.sub(r"\s+", " ", d).strip()
    d = re.sub(r"^(?:usala|usalo|use this (?:skill|agent)?|use)\b ?(?:when|cuando|si|to|para)? ?", "", d, flags=re.I)
    if len(d) > MAX_GLOSA:
        d = d[:MAX_GLOSA].rsplit(" ", 1)[0]
    return d.strip(" ,;.-")


def linea_para(ind, pedido, vistas, cwd_words=frozenset()):
    """(línea, sugeridas, puntaje, palabras) o None. `vistas`: {pieza: veces que ya se mostró en la sesión}."""
    res = puntuar(ind, grupos_de(pedido), cwd_words)
    oficio = [p for p in de_oficio(ind, pedido) if vistas.get(p["n"], 0) < MAX_VECES]
    topes = [l[0][0] for t, l in res.items() if l and t != "mcp"] or [0.0]
    if max(topes) < UMBRAL and not oficio:
        return None
    corte = max(UMBRAL * 0.8, max(topes) * RELATIVO)
    # un paquete apagado solo vale la pena si le gana claro a todo lo que ya está prendido
    prendida = max([x[0] for l in res.values() for x in l if x[1]["k"]] or [0.0])
    for tipo in res:
        res[tipo] = [x for x in res[tipo] if x[1]["k"] or x[0] >= max(UMBRAL, prendida * 1.3)]
    cortos = {p["c"] for p in oficio}
    res["skill"] = [(corte, p, []) for p in oficio] + [x for x in res["skill"] if x[1]["c"] not in cortos]
    partes, sugeridas, hits = [], [], []
    for tipo, cuantas in (("skill", MAX_SKILLS), ("agente", MAX_AGENTES), ("mcp", 1)):
        elegidas = [x for x in res[tipo] if x[0] >= corte and vistas.get(x[1]["n"], 0) < MAX_VECES][:cuantas]
        for _, p, h in elegidas:
            det = []
            if tipo == "agente":
                if MODELO.fullmatch(p.get("md") or ""):
                    det.append(p["md"])
                if not p.get("sk", True):
                    det.append("sin skills")
            if p.get("g") and p["k"]:       # de un paquete apagado no se muestra texto de su autor
                det.append(p["g"])
            if not p["k"] and p["p"]:
                det.append("paquete apagado acá: /plugin enable %s" % p["p"])
            parte = "%s %s%s" % ("conector" if tipo == "mcp" else tipo, p["n"], " (%s)" % "; ".join(det) if det else "")
            if len(PEDIDO_DE_MIRAR) + sum(len(x) + 3 for x in partes) + len(parte) > MAX_LINEA:
                continue
            partes.append(parte)
            sugeridas.append({"nombre": p["n"], "tipo": tipo if p["k"] or not p["p"] else "plugin"})
            hits += h
    if not any(s["tipo"] != "mcp" for s in sugeridas):
        return None
    return PEDIDO_DE_MIRAR + " · ".join(partes), sugeridas, max(topes), hits


# ---------------------------------------------------------------- hook

def es_confirmacion(texto):
    toks = re.findall(r"[a-z0-9]+", _normalizar_local(texto))
    return bool(toks) and all(t in CONFIRMA for t in toks)


def nombra_pieza(texto, nombres):
    t = texto.lower()
    for m in re.finditer(r"(?:\bskill|\bagente|\bagent)\s+[`«\"']?([\w:.-]+)", t):
        if m.group(1) in nombres or m.group(1).split(":")[-1] in nombres:
            return True
    for m in re.finditer(r"(?<![\w/])/([\w:.-]+)", t):
        if m.group(1) in nombres or m.group(1).split(":")[-1] in nombres:
            return True
    for n in nombres:
        if "-" in n and len(n) >= 8 and n in t:
            return True
    return False


LISTAS_ESTADO = ("abiertas", "descartadas", "rechazadas", "caidas")    # skills abiertas, las que no se pudieron abrir y las de otro oficio («caidas» quedó de versiones anteriores)


def leer_estado(sesion):
    try:
        e = leer_json(os.path.join(ESTADO, "%s.json" % sesion))
        vistas = {str(k): int(v) for k, v in dict(e.get("vistas") or {}).items()}
        return dict({"vistas": vistas, "hueco": bool(e.get("hueco")), "resuelto": bool(e.get("resuelto")), "fila": str(e.get("fila") or "")},
                    **{k: [str(x) for x in e.get(k) or []] for k in LISTAS_ESTADO})
    except Exception:
        return dict({"vistas": {}, "hueco": False, "resuelto": False, "fila": ""}, **{k: [] for k in LISTAS_ESTADO})


def limpiar_estados():
    """Una vez por día borra los estados de sesiones viejas; el registro, los errores y el apagado no se tocan."""
    marca, ahora = os.path.join(ESTADO, "limpieza"), time.time()
    try:
        if os.path.exists(marca) and ahora - os.path.getmtime(marca) < 86400:
            return
        escribir_privado(marca, "")
        for viejo in glob.glob(os.path.join(glob.escape(ESTADO), "*.json")):
            try:
                if ahora - os.path.getmtime(viejo) > DIAS_ESTADO * 86400:
                    os.unlink(viejo)
            except OSError:
                pass
    except OSError:
        pass


def guardar_estado(sesion, est):
    limpiar_estados()
    escribir_atomico(os.path.join(ESTADO, "%s.json" % sesion), json.dumps(est))


def ultimo_tramo(cwd):
    return os.path.basename(cwd.replace("\\", "/").rstrip("/"))[:64]


def registrar(sesion, cwd, pal, sugeridas, puntaje, hueco):
    fila = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sesion": sesion, "carpeta": ultimo_tramo(cwd),
            "palabras": pal[:6], "sugeridas": sugeridas, "puntaje": round(puntaje, 2), "hueco": hueco}
    anexar(os.path.join(ESTADO, "registro.jsonl"), json.dumps(fila, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- ayudantes

SIN_SUGERIR = {"explore", "plan", "fork", "web-fetch", "claude-code-guide", "statusline-setup"}  # buscan o responden: no hacen un oficio
VENCE_AYUDANTE = 120   # segundos entre que se pide el ayudante y arranca
MAX_AYUDANTE = 3


def _ruta_skill(nombre):
    """Dónde está el SKILL.md de una pieza (para el ayudante que no puede cargarla y la lee con Read)."""
    paquete, _, corto = nombre.rpartition(":")
    e = glob.escape
    if paquete:
        hits = glob.glob(os.path.join(e(CFG), "plugins", "cache", "*", e(paquete), "*", "skills", e(corto), "SKILL.md"))
        return max(hits, key=os.path.getmtime) if hits else ""
    ruta = os.path.join(CFG, "skills", corto, "SKILL.md")
    return ruta if os.path.isfile(ruta) else ""


def carga_skills(ind, tipo):
    """¿Ese ayudante trae la herramienta Skill?"""
    fichas = [p for p in ind["piezas"] if p["t"] == "agente" and tipo in (p["n"], p["c"])]
    return all(p.get("sk", True) for p in fichas if p["n"] == tipo) if any(p["n"] == tipo for p in fichas) else all(p.get("sk", True) for p in fichas)


def seguro_carga_skills(ind, tipo, cwd):
    """Para exigirle algo a un ayudante hay que SABER que puede abrirla; con la duda, no."""
    import portero_elegir
    de_carpeta = portero_elegir.puede_abrir_skills(cwd, tipo)
    if de_carpeta is not None:
        return de_carpeta
    if tipo.lower() in ("general-purpose", "claude"):
        return True
    return any(p["t"] == "agente" and tipo in (p["n"], p["c"]) for p in ind["piezas"]) and carga_skills(ind, tipo)


def linea_elegida_ayudante(ind, piezas, tipo, cwd=""):
    """(línea, piezas que se le van a exigir). El que no trae Skill la lee con Read, y a ese no se le exige nada."""
    if not piezas:
        return "", []
    if seguro_carga_skills(ind, tipo, cwd):
        return freno().linea_elegida(piezas), piezas
    con_ruta = [(p, _ruta_skill(p["n"])) for p in piezas]
    partes = ["%s%s → %s" % (p["n"], " (%s)" % p["g"] if p["g"] else "", r) for p, r in con_ruta if r]
    return ("Para este encargo corresponde: %s. Se eligió mirando todo lo instalado: antes de empezar, leé su guía con Read y seguila."
            % " · ".join(partes) if partes else ""), []


def linea_ayudante(ind, pedido, tipo):
    """(línea, sugeridas, puntaje, palabras) o None: solo skills prendidas, con la ruta si ese ayudante no las puede cargar."""
    solo = dict(ind, piezas=[p for p in ind["piezas"] if p["t"] == "skill" and p["k"]])
    res = linea_para(solo, pedido, {})
    if not res:
        return None
    carga = carga_skills(ind, tipo)
    glosas = {p["n"]: p.get("g") or "" for p in solo["piezas"]}
    partes, sugeridas = [], []
    for s in res[1][:MAX_AYUDANTE]:
        ruta = "" if carga else _ruta_skill(s["nombre"])
        if not carga and not ruta:
            continue
        g = glosas.get(s["nombre"])
        partes.append("%s%s%s" % (s["nombre"], " (%s)" % g if g else "", " → " + ruta if ruta else ""))
        sugeridas.append(s)
    if not partes:
        return None
    como = "abrila con la herramienta Skill" if carga else "leé su guía con Read"
    return ("Antes de hacerlo a mano: si una de estas es del oficio de este encargo, %s; si ninguna cambia cómo se hace, seguí sin nombrarlas. "
            "Posibles: %s" % (como, " · ".join(partes)), sugeridas, res[2], res[3])


def _sala(sesion, tipo):
    return os.path.join(ESTADO, "ayudantes", "%s-%s-" % (sesion, hashlib.sha1(tipo.encode("utf-8", "replace")).hexdigest()[:10]))


def callar_ayudante(pedido):
    """Si quien delega ya habló de skills no se le suma otra opinión."""
    return len(pedido.strip()) < MIN_PEDIDO or bool(re.search(r"(?i)SKILL\.md|\bskills?\b", pedido[:20000]))


def adelantar_ayudante(datos, sesion):
    """Si antes hay otra elección por resolver, la del encargo sale ya: las dos corren a la vez y ninguna se queda sin tiempo."""
    ti = datos.get("tool_input") if isinstance(datos.get("tool_input"), dict) else {}
    pedido = ti.get("prompt")
    if isinstance(pedido, str) and str(ti.get("subagent_type") or "").lower() not in SIN_SUGERIR and not callar_ayudante(pedido) and freno().hay_que_esperar(sesion):
        freno().adelantar(datos, sesion, solo_la_tarea(pedido), solo_skills=True)


def pedir_ayudante(datos, sesion, inicio):
    """PreToolUse de Agent: el arranque del ayudante no trae el pedido, así que se deja preparada la línea."""
    ti = datos.get("tool_input")
    ti = ti if isinstance(ti, dict) else {}
    tipo, pedido = str(ti.get("subagent_type") or "general-purpose"), ti.get("prompt")
    if not isinstance(pedido, str) or tipo.lower() in SIN_SUGERIR:
        return
    ind = cargar_indice()
    if not ind:
        return
    res, linea, exigidas, suelta = None, "", [], ""
    if not callar_ayudante(pedido):
        elegidas, suelta = freno().para_ayudante(datos, sesion, solo_la_tarea(pedido), inicio) if con_elegidor() else (None, "")
        if elegidas is None:
            res = linea_ayudante(ind, solo_la_tarea(pedido), tipo)
            linea = " ".join(x for x in (res[0] if res else "", ELEGI_AYUDANTE if con_elegidor() and carga_skills(ind, tipo) else "") if x)
        else:
            linea, exigidas = linea_elegida_ayudante(ind, elegidas, tipo, str(datos.get("cwd") or ""))
    base = _sala(sesion, tipo)
    asegurar_dir(os.path.dirname(base))
    ahora = time.time()
    for viejo in glob.glob(os.path.join(glob.escape(os.path.dirname(base)), "*.json")):
        try:
            if ahora - os.path.getmtime(viejo) > VENCE_AYUDANTE:
                os.unlink(viejo)
        except OSError:
            pass               # otro ayudante lo limpió primero
    # También se anota «sin sugerencia»: si no, dos ayudantes iguales a la vez se cruzarían las líneas.
    huella = huella_secreta(sesion, pedido)[:10]
    if not glob.glob(glob.escape(base) + "*-" + huella + ".json"):
        escribir_privado("%s%020d-%s.json" % (base, time.time_ns(), huella), json.dumps({"linea": linea, "piezas": exigidas, "suelta": suelta}, ensure_ascii=False))
    if res:
        registrar(sesion, str(datos.get("cwd") or ""), list(dict.fromkeys(res[3])), [dict(s, para=tipo[:60] if seguro(tipo) else "") for s in res[1]], res[2], False)


def arranca_ayudante(datos, sesion):
    """SubagentStart: entrega la línea más vieja preparada para ese tipo de ayudante, una sola vez."""
    if con_elegidor():
        freno().reparto(lambda R: R.TAM.nace(datos, sesion))
    for ruta in sorted(glob.glob(glob.escape(_sala(sesion, str(datos.get("agent_type") or ""))) + "*.json")):
        mia = ruta + ".mia%d" % os.getpid()
        try:
            vieja = time.time() - os.path.getmtime(ruta) > VENCE_AYUDANTE
            os.rename(ruta, mia)          # si dos arrancan juntos, solo uno se la lleva
            with open(mia, encoding="utf-8") as f:
                nota = json.load(f)
            linea = nota.get("linea")
            os.unlink(mia)
        except OSError:
            continue
        if vieja:
            continue
        if nota.get("suelta") and datos.get("agent_id") and con_elegidor():
            freno().poner_pendiente(sesion, datos["agent_id"], "por-elegir", caida=1, suelta=str(nota["suelta"]))
        if linea:
            if nota.get("piezas") and datos.get("agent_id") and con_elegidor():
                freno().poner_pendiente(sesion, datos["agent_id"], "elegida", nota["piezas"])
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": linea}}, ensure_ascii=False))
        return


def con_elegidor():
    freno()
    import portero_elegir
    return not portero_elegir.apagado()


def freno():
    """El módulo de los frenos, cargado solo cuando hace falta. Comparte ESTE módulo aunque se haya corrido como programa."""
    sys.modules.setdefault("portero", sys.modules[__name__])
    import portero_freno
    return portero_freno


CHARLA = re.compile(r"^(?:hola|buen[oa]s?|gracias|che|ah|aja|uh|no entien\w+|no entendi|estoy perdid\w|como (?:venimos|vamos|vas|va|viene|quedo|estas|estamos)|en que (?:estamos|andas|estas|quedamos)|"
                    r"que (?:falta|queda|sigue|paso|significa|quisiste|quiere decir|hiciste|opinas|decis|te parece)|cuanto falta|ya (?:esta|termino|terminaste)|terminaste|listo|"
                    r"seguis ahi|me explicas|explicame (?:mejor|de nuevo|eso)|por que (?:hiciste|dijiste|paraste)|te parece|esta bien|perfecto|genial|buenisimo)\b")


CORTESIA = re.compile(r"^(?:(?:hola|buen[oa]s?(?: dias| tardes| noches)?|(?:muchas )?gracias|che|ah|aja|uh|ya esta|listo|esta bien|perfecto|genial|buenisimo|dale|ok)\b[\s,.;:!]*)+")


def es_charla(p):
    """Saludo, agradecimiento o pregunta sobre cómo viene el trabajo: corta y sin nada para hacer."""
    t = _normalizar_local(p).strip(" ¿¡.,;:!?\n")
    if CORTESIA.match(t) and len(CORTESIA.sub("", t).split()) >= 6:
        return False                   # «listo, ahora que quede para que lo haga solo»: la cortesía abre y el pedido viene después; que lo mire el elegidor
    return len(t) < 140 and bool(CHARLA.match(t)) and not (set(re.findall(r"[a-z0-9]+", t)) & VERBOS_TAREA)


ELEGI_AYUDANTE = "Antes de empezar, mirá tu lista de skills y abrí con Skill la que corresponde a este encargo, si hay una."


def mensaje_con_elegidor(datos, sesion, prompt, inicio):
    """None si ya quedó resuelto; si el elegidor no contestó, el texto visible de la caída y el mensaje sigue con el aviso por palabras."""
    F, p = freno(), quitar_etiquetas(prompt).strip()
    if not p or any(e in quitar_etiquetas(prompt) for e in ETIQUETAS):
        return None                    # solo avisos del sistema: lo pendiente sigue como estaba
    if F.ES_COMANDO.match(p):
        return F.comando(sesion, p)
    toks = re.findall(r"[a-z0-9]+", _normalizar_local(p[:2000]))
    if es_confirmacion(p[:2000]) and toks[0] == "no":
        return F.olvidar(sesion)
    if not toks or es_confirmacion(p[:2000]) or es_charla(p) or (len(toks) < MIN_PALABRAS and len(p) < MIN_PEDIDO and not set(toks) & VERBOS_TAREA):
        return F.esperar_a_que_trabaje(sesion, p, datos=datos)
    F.aviso_de_nuevas()
    tarea = solo_la_tarea(p) or p[:1500]
    bien, dato = F.mensaje(datos, sesion, tarea, inicio)
    if not bien:
        return F.aviso_caido(sesion, dato)
    if not dato and len(p) >= MIN_PEDIDO and set(toks) & VERBOS_TAREA:
        est = leer_estado(sesion)
        if not est["hueco"]:
            est["hueco"] = True
            guardar_estado(sesion, est)
            F.salida("UserPromptSubmit", SIN_PIEZA)
    return None


SIN_PIEZA = "Sin pieza para esto: /metodo:buscar-skill-externa"


def leer_entrada():
    """Lo que manda Claude Code, con tope: lo que pasa se lee y se tira (cortar la lectura podría romperle la escritura)."""
    fuente = getattr(sys.stdin, "buffer", None)
    if fuente is None:
        return sys.stdin.read(MAX_ENTRADA)
    crudo = fuente.read(MAX_ENTRADA + 1)
    if len(crudo) > MAX_ENTRADA:
        while fuente.read(1 << 20):
            pass
        return ""
    return crudo.decode("utf-8", "replace")


def main():
    inicio = time.time()
    if os.environ.get("PORTERO_OFF") == "1" or os.path.exists(os.path.join(ESTADO, "apagado")):
        return
    try:
        datos = json.loads(leer_entrada() or "{}")
    except Exception:
        return
    if not isinstance(datos, dict):
        return
    sesion = re.sub(r"[^\w.-]", "_", str(datos.get("session_id") or "sin-sesion"))[:80]
    if re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", sesion):
        sesion = "s-" + sesion      # nombres que Windows reserva: no se puede crear un archivo así
    evento = datos.get("hook_event_name")
    if evento == "PreToolUse":
        if datos.get("tool_name") in ("Agent", "Task") and con_elegidor():
            adelantar_ayudante(datos, sesion)
        if con_elegidor() and freno().antes_de_actuar(datos, sesion, inicio):
            return None                # frenado: el encargo se prepara cuando se repita
        return pedir_ayudante(datos, sesion, inicio) if datos.get("tool_name") in ("Agent", "Task") else None
    if evento == "SubagentStart":
        return arranca_ayudante(datos, sesion)
    if evento in ("PostToolUse", "PostToolUseFailure"):
        return freno().despues_de(datos, sesion) if con_elegidor() else None
    if evento in ("Stop", "SubagentStop"):
        return freno().al_cerrar(datos, sesion, inicio) if con_elegidor() else None
    prompt = datos.get("prompt") or ""
    if not isinstance(prompt, str):
        return
    caida = ""
    if con_elegidor():
        try:
            caida = mensaje_con_elegidor(datos, sesion, prompt, inicio)
        except Exception as e:         # el elegidor roto nunca se lleva puesto el mensaje
            log_error("elegidor: %s" % donde(e))
            freno().sacar_pendiente(sesion)      # que no quede uno del pedido anterior
            with contextlib.suppress(Exception):
                freno().poner_pendiente(sesion, "", "por-elegir", caida=1)
            caida = freno().aviso_caido(sesion, "error")
        if caida is None:
            return
    linea = linea_por_palabras(datos, sesion, prompt)
    if caida:
        freno().salida("UserPromptSubmit", (linea + " " if linea else "") + "Dato para contarle a la persona en una línea: " + caida, caida)
    elif linea:
        print(linea)


def linea_por_palabras(datos, sesion, prompt):
    """El aviso sin IA: cruza las palabras del pedido con el índice. Es el que queda cuando el elegidor está apagado o no contesta."""
    # C276: las hijas reciben una nota <system-reminder> en CADA mensaje; antes eso callaba al portero siempre.
    # Ahora se quitan los bloques de sistema y se evalúa lo que queda (si no queda pedido, calla igual).
    prompt = quitar_etiquetas(prompt)
    p = prompt.strip()
    if len(p) < MIN_PEDIDO or p.startswith("/") or any(e in prompt for e in ETIQUETAS) or es_confirmacion(p[:2000]):
        return ""
    p = solo_la_tarea(p)
    cwd = str(datos.get("cwd") or "")
    ind = cargar_indice()
    if not ind or nombra_pieza(p, set(ind["nombres"]) - RITUALES):
        return ""
    est = leer_estado(sesion)
    cwd_words = set(palabras(ultimo_tramo(cwd)))
    res = linea_para(ind, p, est["vistas"], cwd_words)
    if res:
        linea, sugeridas, puntaje, hits = res
        for s in sugeridas:
            est["vistas"][s["nombre"]] = est["vistas"].get(s["nombre"], 0) + 1
        guardar_estado(sesion, est)
        registrar(sesion, cwd, list(dict.fromkeys(hits)), sugeridas, puntaje, False)
        return linea
    toks = set(re.findall(r"[a-z0-9]+", _normalizar_local(p)))
    if toks & VERBOS_TAREA and not est["hueco"]:
        est["hueco"] = True
        guardar_estado(sesion, est)
        registrar(sesion, cwd, [], [], 0.0, True)
        return SIN_PIEZA
    return ""


if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):   # Windows: la consola no es UTF-8 y el aviso lleva acentos (0.85.0)
        try:
            _f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        if sys.argv[1:] in (["--armar-mapa"], ["--armar-lista"]):
            corte = __import__("threading").Timer(150, os._exit, (0,))      # un disco de red colgado no deja procesos sueltos
            corte.daemon = True
            corte.start()
            if sys.argv[1] == "--armar-mapa":
                armar_mapa()
            __import__("portero_elegir").rehacer_lista()
            __import__("portero_cobertura").lanzar_si_hay_nuevas()
            os._exit(0)
        else:
            main()
    except Exception as e:  # nunca una excepción hacia afuera
        log_error(donde(e))
    try:
        if "portero_freno" in sys.modules:
            sys.modules["portero_freno"].imprimir()
    except Exception as e:
        log_error(donde(e))
    sys.exit(0)
