#!/usr/bin/env python3
"""portero — hook UserPromptSubmit, sin IA: ante un pedido de trabajo muestra qué skill, ayudante o conector encaja y qué hace.

Por qué existe: con muchas skills instaladas, Claude Code recorta el listado y la sesión ve casi todas solo por el nombre.
Qué hace: lee el JSON del hook (stdin: prompt, session_id, cwd), se queda con la tarea (en el encargo de otra sesión, lo que
sigue a «Task:»), la cruza con un índice (~/.claude/mapa/portero-indice.json, armado desde ~/.claude/mapa/mapa.json) y con una
tabla de tipos de trabajo (OFICIOS), e imprime UNA línea (hasta 800 caracteres) por stdout:
  … Para esto: skill xlsx (planillas con fórmulas) · agente analista-de-bi (sonnet; tableros) · conector Notion
Es un aviso consultivo (código 0), nunca frena nada. Si parece tarea y no hay nada que encaje, sugiere
/metodo:buscar-skill-externa una sola vez por sesión. Una misma pieza se muestra hasta 2 veces por sesión.
Calla ante: pedidos de menos de 25 caracteres, "/comando", confirmaciones (sí/ok/dale…), etiquetas de sistema, preguntas de estado o
charla corta («¿en qué quedó?», «no entiendo»), pedidos que ya nombran una skill o agente (arrancar y cerrar no cuentan), o apagado. El texto del pedido no sale de acá ni se
guarda: el registro lleva solo ≤6 palabras normalizadas y, de la carpeta, solo el último tramo.
Ya no lee ~/.claude/mapa/portero-sinonimos.json: lo aprendido por coincidencia empeoraba el acierto (medido 2026-12-25).

Archivos: índice ~/.claude/mapa/portero-indice.json (se rehace solo si mapa.json es más nuevo) · estado por sesión
~/.claude/state/portero/<sesión>.json · registro ~/.claude/state/portero/registro.jsonl (formato fijo, lo lee el ciclo semanal) ·
errores en errores.log.

Disparador: automático (UserPromptSubmit; PreToolUse de Agent|Task + SubagentStart para los ayudantes). Apagado: PORTERO_OFF=1 o ~/.claude/state/portero/apagado
Probar: echo '{"prompt":"armame un Excel de gastos del mes","session_id":"x","cwd":"/tmp"}' | python3 "${CLAUDE_PLUGIN_ROOT}/scripts/portero.py"
Pruebas: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_portero.py" -v (desde la raíz del repo)
"""
import glob
import hashlib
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
MAX_ENTRADA = 2_000_000  # bytes que se guardan de lo que manda Claude Code: con más, calla
DIAS_ESTADO = 30         # un estado de sesión más viejo se borra
MAX_LECTURA = 500_000  # tope antes de buscar etiquetas: un pegado enorme no demora el mensaje (B16)
VERSION_INDICE = 3
RITUALES = {"arrancar", "cerrar", "fable-start", "otra-sesion"}

ETIQUETAS = ("<task-notification", "<command-", "<cross-session-message", "<system-reminder", "<side-sessions-event", "<ci-monitor-event", "<agent-message", "<local-command", "<bash-input", "<bash-stdout")

_NOMBRES_ETIQUETA = "|".join(re.escape(e[1:]) for e in ETIQUETAS)
_BLOQUE_ETIQUETA = re.compile(r"<(?:%s)[^<>]*>.*?(?:</(?:%s)[^<>]*>|\Z)" % (_NOMBRES_ETIQUETA, _NOMBRES_ETIQUETA), re.DOTALL)


def quitar_etiquetas(prompt):
    """Saca los bloques de sistema (<system-reminder>…</system-reminder>, etc.; uno sin cerrar llega hasta el final)."""
    return _BLOQUE_ETIQUETA.sub(" ", prompt[:MAX_LECTURA])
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
# «Sin pieza para esto» solo si el pedido abre pidiendo hacer algo nuevo: medido con 2.780 mensajes reales, sin esto era casi todo ruido.
VERBOS_CREAR = {"armar", "armame", "arma", "armemos", "crear", "crea", "creame", "haceme", "disenar", "disena", "disename", "calcular",
                "calcula", "calculame", "redactar", "redacta", "redactame", "construir", "construi", "generar", "convertir", "convierte",
                "exportar", "exporta", "traducir", "traduci", "build", "create", "generate", "convert"}
MAX_CHARLA = 600
_CHARLA = re.compile(r"\bque (?:quedo|paso|falta|sigue|significa|quiere decir)\b|\bcomo (?:va|van|viene|vienen|quedo|sigue|seguimos)\b"
                     r"|\bno (?:se si|entiendo|entendi|me quedo claro)\b|\ben la nada\b|\b(?:estas|estan|seguis|ya) avanzando\b"
                     r"|\bya (?:lo |la |se )?(?:hiciste|hizo|terminaste|termino|terminaron|quedo)\b"
                     r"|\ben que (?:quedo|quedamos|estado|estamos)\b|\bestoy perdido\b|\bque tengo que (?:hacer|aprobar)\b")
# Un encargo dentro de la pregunta manda: «¿cómo va la campaña? analizala». Órdenes e infinitivos, no lo ya hecho («¿lo arreglaste?»).
# «revisar» y «buscar» no cuentan: se usan igual para preguntar («revisá si ya terminó»).
_ENCARGO = re.compile(r"\b(?:arregl|agreg|actualiz|analiz|mand|document|explic|cambi|sac|sum|arm|cre|redact|disen|calcul|public|implement|program"
                      r"|prepar|export|optimiz|audit|migr|compar|investig|planific|complet|orden|borr|edit|mejor|proba|prob|corr|carg|instal|configur"
                      r"|dibuj|grafic|clasific|resolv|sub|escrib|resum|traduc|correg|corrig|conviert|convert|constru|pon|gener)"
                      r"(?:[aei]|[aei]r|[aei](?:me|nos)?l(?:[ao]s?|e)|[aei]me|[aei]nos|[aei]rl[aeo]s?|[aei]mos)\b"
                      r"|\b(?:necesito|quiero|haceme|hagamos|haga|haz|dame|pasame) (?:un|una|unos|unas|el|la|los|las)\b|\bhazlo\b|\bhaceme\b|\bhacelo\b"
                      r"|\bnecesito que (?!me |revis|mir|veas|entiend|sepas|leas)")
_HACE = re.compile(r"\bhac[eé] (?:un|una|unos|unas|el|la|los|las) (?!(?:mes|meses|ano|año|años|rato|tiempo|dia|día|dias|días|semanas?|par|monton|montón|horas?|minutos?)\b)", re.I)
# La forma de la orden, sin lista de verbos: «ajustá», «pasame», «enviale», «solucionalo». Afuera, lo que pide mirar o contar y lo que no es orden.
_ORDEN = re.compile(r"\b(?!(?:est|ac|all|quiz|ojal|mam|pap|sof|panam|revis|mir|busc|fij|cont|verific|cheque|esper|comprob)á)\w{3,}(?<!r)á\b"
                    r"|\b(?!(?:revis|mir|cont|dec|verific|cheque|comprob|entend|dej|mod|est|esc|reg|par|cic|vu)[aei](?:me|nos)?l[aeo]s?\b)"
                    r"\w{3,}(?:[aeiáéí](?:me|nos|te)?(?:l[ao]s?)|[aiáí]le)\b"
                    r"|\b(?:pas|sub|mand|baj|tra|sac|pon|busc|d)[aei]me\b", re.I)
_NO_ORDEN = re.compile(r"\b(?:mode|esti|esca|escue|pantal|nove|pelicu|caute|clien?te|deta|ma|pa|sa|co|te|ve|se|tab|tit|art|simp|mu|ce|cap|circu|cabe|regu|plani|semi|mobi|para)l[aeo]s?\b", re.I)
# Dichos cuyas palabras no son el tema: «a medias» no es media ni «punta a punta» un filo.
_DICHOS = re.compile(r"\ba medias\b|\bde punta a punta\b|\bpunto por punto\b|\bpor (?:el|un|otro) (?:medio|lado)\b", re.I)
GENERICAS = {"usar", "uso", "cuando", "when", "use", "user", "para", "this", "that", "with", "quiero", "necesito",
             "puedes", "podes", "poder", "hacer", "algo", "cosa", "cosas", "tambien", "ahora", "favor", "mas",
             "tengo", "tenes", "tiene", "esta", "este", "estos", "estas", "todo", "toda", "todos", "todas", "nuevo",
             "nueva", "otro", "otra", "como", "pero", "porque", "luego", "antes", "despues", "mismo", "misma",
             "cada", "cual", "donde", "quien", "hay", "ser", "son", "fue", "van", "vamos", "sobre", "entre", "momento",
             "hora", "horas", "dia", "dias", "vez", "veces"} | set("""
about aca across agent agente agentes ahora algo all alla also and antes any archivo archivos
are asi asks based bien build cada cambio cambios can carpeta claude code como con cosa
cosas create cual cuales cuando dato del desde despues dia dias donde ejemplo entre esta estas
este esto estos etc favor fer fernando fila file files for from fue hace hacer hacia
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
    return _DICHOS.sub(" ", texto).strip()[:1500]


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


def escribir_privado(ruta, texto):
    asegurar_dir(os.path.dirname(ruta))
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    cerrar_permisos(ruta)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)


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


def cargar_indice():
    mapa_ok = os.path.isfile(MAPA_JSON)
    if not mapa_ok:
        # una sola vez por carpeta de estado: pedirle a `mapa` que lo genere
        marca = os.path.join(ESTADO, "intento-mapa")
        if not os.path.exists(marca):
            escribir_privado(marca, "")
            propio = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mapa.py")
            lanzador = propio if os.path.isfile(propio) else os.path.join(CFG, "scripts", "mapa")
            if os.path.isfile(lanzador):
                aparte = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
                try:             # suelto: el mensaje no espera; el portero habla desde el próximo, con el mapa ya hecho
                    subprocess.Popen([sys.executable, lanzador, "actualizar"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, **aparte)
                except Exception as e:
                    log_error("mapa actualizar: %s" % e)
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
# Medido 2026-12-25 con pedidos reales etiquetados: ver Tech/docs/2026-12-25-skills-vivas.md y tests/test_portero.py.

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


def es_charla(texto):
    """Pregunta de estado o comentario corto sin ningún encargo: ahí una skill sugerida estorba."""
    if len(texto) > MAX_CHARLA:
        return False
    t = _normalizar_local(texto)
    if not _CHARLA.search(t) or _HACE.search(texto) or _ORDEN.search(_NO_ORDEN.sub(" ", texto)):
        return False
    return not _ENCARGO.search(re.sub(r"\bme (?:lo |la )?genera\b", " ", t))      # «me genera dudas» no es un encargo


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


def leer_estado(sesion):
    try:
        with open(os.path.join(ESTADO, "%s.json" % sesion), encoding="utf-8") as f:
            e = json.load(f)
        vistas = {str(k): int(v) for k, v in dict(e.get("vistas") or {}).items()}
        return {"vistas": vistas, "hueco": bool(e.get("hueco"))}
    except Exception:
        return {"vistas": {}, "hueco": False}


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
    escribir_privado(os.path.join(ESTADO, "%s.json" % sesion), json.dumps(est))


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


def linea_ayudante(ind, pedido, tipo):
    """(línea, sugeridas, puntaje, palabras) o None: solo skills prendidas, con la ruta si ese ayudante no las puede cargar."""
    solo = dict(ind, piezas=[p for p in ind["piezas"] if p["t"] == "skill" and p["k"]])
    res = linea_para(solo, pedido, {})
    if not res:
        return None
    fichas = [p for p in ind["piezas"] if p["t"] == "agente" and tipo in (p["n"], p["c"])]
    carga = all(p.get("sk", True) for p in fichas if p["n"] == tipo) if any(p["n"] == tipo for p in fichas) else all(p.get("sk", True) for p in fichas)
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


def pedir_ayudante(datos, sesion):
    """PreToolUse de Agent: el arranque del ayudante no trae el pedido, así que se deja preparada la línea."""
    ti = datos.get("tool_input")
    ti = ti if isinstance(ti, dict) else {}
    tipo, pedido = str(ti.get("subagent_type") or "general-purpose"), ti.get("prompt")
    if not isinstance(pedido, str) or tipo.lower() in SIN_SUGERIR:
        return
    ind = cargar_indice()
    if not ind:
        return
    # si quien delega ya habló de skills no se le suma otra opinión
    callar = len(pedido.strip()) < MIN_PEDIDO or re.search(r"(?i)SKILL\.md|\bskills?\b", pedido[:20000])
    res = None if callar else linea_ayudante(ind, solo_la_tarea(pedido), tipo)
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
    huella = hashlib.sha1(pedido.encode("utf-8", "replace")).hexdigest()[:10]
    if not glob.glob(glob.escape(base) + "*-" + huella + ".json"):
        escribir_privado("%s%020d-%s.json" % (base, time.time_ns(), huella), json.dumps({"linea": res[0] if res else ""}))
    if res:
        registrar(sesion, str(datos.get("cwd") or ""), list(dict.fromkeys(res[3])), [dict(s, para=tipo[:60] if seguro(tipo) else "") for s in res[1]], res[2], False)


def arranca_ayudante(datos, sesion):
    """SubagentStart: entrega la línea más vieja preparada para ese tipo de ayudante, una sola vez."""
    for ruta in sorted(glob.glob(glob.escape(_sala(sesion, str(datos.get("agent_type") or ""))) + "*.json")):
        mia = ruta + ".mia%d" % os.getpid()
        try:
            vieja = time.time() - os.path.getmtime(ruta) > VENCE_AYUDANTE
            os.rename(ruta, mia)          # si dos arrancan juntos, solo uno se la lleva
            with open(mia, encoding="utf-8") as f:
                linea = json.load(f).get("linea")
            os.unlink(mia)
        except OSError:
            continue
        if vieja:
            continue
        if linea:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": linea}}, ensure_ascii=False))
        return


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
    global normalizar_texto, extraer_palabras_busqueda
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
        return pedir_ayudante(datos, sesion) if datos.get("tool_name") in ("Agent", "Task") else None
    if evento == "SubagentStart":
        return arranca_ayudante(datos, sesion)
    prompt = datos.get("prompt") or ""
    if not isinstance(prompt, str):
        return
    # C276: las hijas reciben una nota <system-reminder> en CADA mensaje; antes eso callaba al portero siempre.
    # Ahora se quitan los bloques de sistema y se evalúa lo que queda (si no queda pedido, calla igual).
    prompt = quitar_etiquetas(prompt)
    p = prompt.strip()
    if len(p) < MIN_PEDIDO or p.startswith("/") or any(e in prompt for e in ETIQUETAS) or es_confirmacion(p[:2000]):
        return
    if es_charla(p):
        return
    p = solo_la_tarea(p)
    cwd = str(datos.get("cwd") or "")
    ind = cargar_indice()
    if not ind:
        return
    if nombra_pieza(p, set(ind["nombres"]) - RITUALES):
        return
    est = leer_estado(sesion)
    cwd_words = set(palabras(ultimo_tramo(cwd)))
    res = linea_para(ind, p, est["vistas"], cwd_words)
    if res:
        linea, sugeridas, puntaje, hits = res
        for s in sugeridas:
            est["vistas"][s["nombre"]] = est["vistas"].get(s["nombre"], 0) + 1
        guardar_estado(sesion, est)
        registrar(sesion, cwd, list(dict.fromkeys(hits)), sugeridas, puntaje, False)
        print(linea)
        return
    if set(re.findall(r"[a-z0-9]+", _normalizar_local(p[:300]))[:4]) & VERBOS_CREAR and not est["hueco"]:
        est["hueco"] = True
        guardar_estado(sesion, est)
        registrar(sesion, cwd, [], [], 0.0, True)
        print("Sin pieza para esto: /metodo:buscar-skill-externa")


if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):   # Windows: la consola no es UTF-8 y el aviso lleva acentos (0.85.0)
        try:
            _f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        main()
    except Exception as e:  # nunca una excepción hacia afuera
        log_error(repr(e))
    sys.exit(0)
