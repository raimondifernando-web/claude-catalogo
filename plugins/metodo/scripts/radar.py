#!/usr/bin/env python3
"""Radar de modelos del plugin `metodo`: qué IA conviene usar para cada cosa, con plan A, B y C.

La respuesta vive en un archivo único, `plugins/metodo/radar/RADAR.yaml` (lo mantiene un PR automático del catálogo,
que una persona aprueba). Este script lo lee y contesta, sin gastar cupo de IA y sin red (salvo `actualizar` y `probar`).

Comandos (los corre Claude desde la skill `radar`; el usuario no toca la terminal):
    ver [categoria]                      tabla legible: A/B/C con por qué y condiciones (sin categoría: el resumen)
    elegir <categoria> [--sensible]      el PRIMER plan disponible. Salta: cupo agotado (Codex se mide con codex-cupo),
                                         modelo retirado o que la última prueba marcó no disponible, y con --sensible
                                         los que no admiten datos privados. Dice qué saltó y por qué.
    json [--salida RUTA | --stdout]      exporta radar.json (para la pantalla «Radar» del Bicho)
    html [--salida RUTA]                 página local simple para mirarlo ya (<config>/metodo/radar.html)
    md [--salida RUTA]                   regenera RADAR.md (el que se lee en GitHub)
    actualizar [--directo]               baja el RADAR.yaml y el catálogo de modelos publicados y los guarda como caché local; si el
                                         catálogo tiene más de 2 días (o con --directo) lo reconstruye desde las fuentes públicas
                                         (models.dev, OpenRouter, LiteLLM, doc oficial). Sin red, queda lo último. Lo lanza solo
                                         `hoy`, una vez por día, en segundo plano
    modelos [proveedor] [--todos]        TODOS los modelos vigentes de cada IA que seguimos (Claude, OpenAI, Google, Perplexity,
                                         ElevenLabs y las demás de RADAR.yaml), con fecha, precio y contexto; --todos suma los anteriores
    comparar <A> <B> [--json]            qué diferencia hay entre dos modelos y para qué sirve cada uno: datos de las fuentes públicas
                                         (lo que falta dice «sin dato»), más lo que el radar sabe de ellos (planes, ranking, consejos)
    probar [--si]                        OPCIONAL, apagado por defecto: prueba gratis de que los modelos nombrados andan
                                         con TUS claves (variables de entorno, por nombre; nunca se imprimen)
    aviso                                una línea si el radar tiene más de 14 días o hay un retiro próximo de un modelo
                                         que usamos; nunca falla el arranque
    hoy                                  5-6 líneas para empezar la sesión: modelos vigentes, ruteo por tipo de tarea, cupo de
                                         las 3 IA y avisos. SIN red y SIN comandos lentos (solo cachés locales); nunca falla
    consejos [--armar CARPETA [--todo | --modelos a,b] | --traer CARPETA]    estado de los resúmenes de consejos de uso (radar/consejos/<modelo>.md, ≤10 líneas con la
                                         fuente arriba). --armar baja las guías oficiales a una carpeta nueva con el pedido para la
                                         IA más barata; --traer revisa lo que escribió y copia lo que pasa. No usa IA por sí mismo
    ruteo [<etapa o tarea>] [--sensible] sin nada: tabla de IA/modelo/esfuerzo por etapa del desarrollo; con una etapa, la decide
                                         con el cupo de hoy y da la línea «Ruteo: …» que va en el pedido a una hija o subagente
    recordar                             (lo llama el hook PreToolUse de Agent / start_session; lee el JSON del hook por stdin)
                                         agrega una línea de contexto si al delegar falta el modelo o sobra nivel/esfuerzo.
                                         NUNCA bloquea ni decide permisos: solo recuerda
    funciones [palabras ...] [--pendientes] mapa de funciones oficiales de Claude Code (FUNCIONES.md) o cambios pendientes
                                         de la doc oficial. Nunca falla

`<config>` es $CLAUDE_CONFIG_DIR si está definida; si no, ~/.claude.
Códigos de salida: 0 bien · 1 no hay ningún plan disponible / error de uso · 2 categoría desconocida.
Python 3.6+. Solo biblioteca estándar.
"""
import argparse
import html as _html
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import sys

# Windows: la consola usa cp1252 y los ✓/✗ y acentos hacían caer el script; se fuerza UTF-8 en entrada y salida.
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import radar_modelos as RM
import radar_ruteo as RR
import radar_medidas as RMED

AQUI = Path(__file__).resolve().parent
RADAR_EMPAQUETADO = AQUI.parent / "radar" / "RADAR.yaml"
CODEX_CUPO = AQUI / "codex-cupo"
CONSEJOS_DIR = AQUI.parent / "radar" / "consejos"
FUNCIONES_MD = AQUI.parent / "radar" / "FUNCIONES.md"
ETIQUETAS_OTRA_IA = {
    "imagenes_generar": "imágenes",
    "investigacion_web": "investigar en la web",
    "video": "video",
    "transcripcion": "transcribir audio",
    "voz_tts": "voz",
    "tareas_baratas": "tareas mecánicas baratas",
}
DIAS_CONSEJO_NUEVO = 14
MAX_LINEAS_CONSEJO = 10
URL_PUBLICADO = "https://raw.githubusercontent.com/raimondifernando-web/claude-catalogo/main/plugins/metodo/radar/RADAR.yaml"
URL_MODELOS = "https://raw.githubusercontent.com/raimondifernando-web/claude-catalogo/main/plugins/metodo/radar/MODELOS.json"
MODELOS_EMPAQUETADO = AQUI.parent / "radar" / "MODELOS.json"
DIAS_RECONSTRUIR = 4     # catálogo publicado con más días que esto: `actualizar` lo reconstruye desde las fuentes
DIAS_CATALOGO_VIEJO = 7  # y `hoy` avisa
HORAS_ENTRE_INTENTOS = 20
DIAS_VIEJO = 14
DIAS_SIN_CAMBIOS = 30   # datos publicados sin moverse en un mes: el actualizador automático puede estar roto
MIN_INDEPENDIENTES = 2   # spec §7.3: con menos, el orden A/B/C de la categoría es provisorio
DIAS_RETIRO_AVISO = 45
DIAS_PRUEBA_VALIDA = 30
TIMEOUT_RED = 20
MAX_BYTES = 32 * 1024 * 1024   # models.dev ya pesa ~5 MB

# Claves por referencia: solo el NOMBRE de la variable de entorno. El valor nunca se imprime ni se guarda.
CLAVES = {"Anthropic": "ANTHROPIC_API_KEY", "OpenAI": "OPENAI_API_KEY", "Google": "GEMINI_API_KEY"}


# --------------------------------------------------------------------------- #
# YAML mínimo (el subconjunto que usa RADAR.yaml): mapas, listas, escalares, [a, b] y {}.
# --------------------------------------------------------------------------- #
def _sin_comentario(linea):
    comilla = None
    for i, c in enumerate(linea):
        if comilla:
            if c == comilla and linea[i - 1] != "\\":
                comilla = None
        elif c in "\"'" and (i == 0 or linea[i - 1] in " \t-:[,{"):
            comilla = c
        elif c == "#" and (i == 0 or linea[i - 1] in " \t"):
            return linea[:i]
    return linea


def _partir_kv(texto):
    """'clave: valor' → (clave, valor) o None. Los dos puntos deben ir seguidos de espacio o fin."""
    if texto[:1] in "\"'[{":
        return None
    for i, c in enumerate(texto):
        if c == ":" and (i + 1 == len(texto) or texto[i + 1] == " "):
            return texto[:i].strip(), texto[i + 1:].strip()
    return None


def _partir_plano(texto):
    partes, actual, nivel, comilla = [], "", 0, None
    for c in texto:
        if comilla:
            actual += c
            if c == comilla:
                comilla = None
        elif c in "\"'":
            comilla = c
            actual += c
        elif c in "[{":
            nivel += 1
            actual += c
        elif c in "]}":
            nivel -= 1
            actual += c
        elif c == "," and nivel == 0:
            partes.append(actual)
            actual = ""
        else:
            actual += c
    if actual.strip():
        partes.append(actual)
    return partes


def _escalar(t):
    t = t.strip()
    if t == "" or t in ("~", "null", "Null", "NULL"):
        return None
    if t in ("true", "True"):
        return True
    if t in ("false", "False"):
        return False
    if t[0] == '"':
        return json.loads(t)
    if t[0] == "'":
        return t[1:-1].replace("''", "'")
    if t == "[]":
        return []
    if t == "{}":
        return {}
    if t[0] == "[" and t[-1] == "]":
        return [_escalar(p) for p in _partir_plano(t[1:-1])]
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    if re.fullmatch(r"-?\d+\.\d+", t):
        return float(t)
    return t


def yaml_cargar(texto):
    lineas = []
    for crudo in texto.splitlines():
        s = _sin_comentario(crudo).rstrip()
        if s.strip():
            lineas.append([len(s) - len(s.lstrip(" ")), s.strip()])
    if not lineas:
        return {}
    valor, i = _bloque(lineas, 0, lineas[0][0])
    if i != len(lineas):
        raise ValueError("YAML mal formado cerca de: " + lineas[i][1][:60])
    return valor


def _es_item(texto):
    return texto == "-" or texto.startswith("- ")


def _bloque(L, i, ind):
    return _lista(L, i, ind) if _es_item(L[i][1]) else _mapa(L, i, ind)


def _lista(L, i, ind):
    out = []
    while i < len(L) and L[i][0] == ind and _es_item(L[i][1]):
        resto = L[i][1][1:].lstrip()
        if not resto:
            i += 1
            if i < len(L) and L[i][0] > ind:
                v, i = _bloque(L, i, L[i][0])
            else:
                v = None
            out.append(v)
        elif _partir_kv(resto):
            L[i] = [ind + (len(L[i][1]) - len(resto)), resto]
            v, i = _mapa(L, i, L[i][0])
            out.append(v)
        else:
            out.append(_escalar(resto))
            i += 1
    return out, i


def _mapa(L, i, ind):
    out = {}
    while i < len(L) and L[i][0] == ind and not _es_item(L[i][1]):
        kv = _partir_kv(L[i][1])
        if kv is None:
            raise ValueError("se esperaba «clave: valor» y llegó: " + L[i][1][:60])
        clave, resto = kv
        i += 1
        if resto == "":
            if i < len(L) and (L[i][0] > ind or (L[i][0] == ind and _es_item(L[i][1]))):
                out[clave], i = _bloque(L, i, L[i][0])
            else:
                out[clave] = None
        else:
            out[clave] = _escalar(resto)
    return out, i


_PLANO = re.compile(r"^[A-Za-z0-9_./+-][A-Za-z0-9_./+ -]*$")
_RESERVADO = re.compile(r"^(true|false|null|~|yes|no|on|off)$", re.I)


def _dump_escalar(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    if (_PLANO.match(s) and not _RESERVADO.match(s) and s == s.strip() and not re.fullmatch(r"-?[\d.]+", s)
            and not s.startswith("- ")):
        return s
    return json.dumps(s, ensure_ascii=False)


def _dump_vacio(v):
    return "[]" if isinstance(v, list) else "{}" if isinstance(v, dict) else _dump_escalar(v)


def yaml_volcar(valor, ind=0):
    pad = " " * ind
    out = []
    if isinstance(valor, dict):
        for k, v in valor.items():
            if isinstance(v, (dict, list)) and v:
                out.append("{}{}:".format(pad, k))
                out.append(yaml_volcar(v, ind + 2))
            else:
                out.append("{}{}: {}".format(pad, k, _dump_vacio(v)))
    elif isinstance(valor, list):
        for v in valor:
            if isinstance(v, dict) and v:
                sub = yaml_volcar(v, ind + 2).split("\n")
                out.append(pad + "- " + sub[0].lstrip())
                out.extend(sub[1:])
            elif isinstance(v, (dict, list)) and v:
                out.append(pad + "-")
                out.append(yaml_volcar(v, ind + 2))
            else:
                out.append("{}- {}".format(pad, _dump_vacio(v)))
    else:
        out.append(pad + _dump_escalar(valor))
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Lugares, fechas y carga
# --------------------------------------------------------------------------- #
def carpeta_config():
    propia = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    return Path(propia) if propia else Path.home() / ".claude"


def carpeta_metodo():
    return carpeta_config() / "metodo"


def hoy():
    falso = os.environ.get("RADAR_HOY", "").strip()
    if falso:
        try:
            return datetime.strptime(falso, "%Y-%m-%d").date()
        except ValueError:
            pass
    return date.today()


def a_fecha(texto):
    try:
        return datetime.strptime(str(texto)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def leer_yaml(ruta):
    return yaml_cargar(Path(ruta).read_text(encoding="utf-8"))


def cargar():
    """Devuelve (radar, origen). Usa la copia bajada con `actualizar` si es más nueva que la que viene en el plugin;
    si algo falla, la del plugin. Un archivo roto en la caché nunca tira el comando."""
    radar, origen = None, "plugin"
    if RADAR_EMPAQUETADO.exists():
        radar = leer_yaml(RADAR_EMPAQUETADO)
    cache = carpeta_metodo() / "radar" / "RADAR.yaml"
    try:
        if cache.exists():
            c = leer_yaml(cache)
            if isinstance(c, dict) and c.get("categorias") and (
                    radar is None or (a_fecha(c.get("actualizado")) or date.min) > (a_fecha(radar.get("actualizado")) or date.min)):
                radar, origen = c, "caché"
    except Exception:
        pass
    if radar is None:
        raise SystemExit("No encuentro el RADAR.yaml del plugin. Reinstalá el plugin `metodo`.")
    return radar, origen


def cargar_modelos():
    """(catálogo de modelos, origen) o (None, None). Usa la copia bajada o armada por `actualizar` si es más nueva que la del
    plugin. Un archivo roto nunca tira el comando."""
    elegido, origen = None, None
    for ruta, nombre in ((MODELOS_EMPAQUETADO, "plugin"), (carpeta_metodo() / "radar" / "MODELOS.json", "caché")):
        try:
            if ruta.exists() and ruta.stat().st_size < 8 * 1024 * 1024:
                c = RM.desde_texto(ruta.read_text(encoding="utf-8"))
                if elegido is None or (a_fecha(c.get("actualizado")) or date.min) > (a_fecha(elegido.get("actualizado")) or date.min):
                    elegido, origen = c, nombre
        except Exception:
            continue
    return elegido, origen


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


def buscar_categoria(radar, texto):
    n = _norm(texto)
    cats = radar.get("categorias") or []
    for c in cats:
        if n in (_norm(c.get("id", "")), _norm(c.get("nombre", ""))):
            return c
    cand = [c for c in cats if n and (_norm(c.get("id", "")).startswith(n) or n in _norm(c.get("nombre", "")))]
    return cand[0] if len(cand) == 1 else None


# --------------------------------------------------------------------------- #
# Disponibilidad
# --------------------------------------------------------------------------- #
def _buscar_bin(nombre, var_env):
    """Ruta absoluta y ejecutable de la CLI, o None. Una variable o un PATH con rutas relativas no cuentan: la
    herramienta se ejecuta con el repo del usuario como carpeta actual y no puede encontrarse un binario ahí."""
    def bueno(ruta):
        try:
            real = os.path.realpath(ruta)
            return real if os.path.isabs(real) and os.path.isfile(real) and os.access(real, os.X_OK) else None
        except (OSError, ValueError):
            return None

    propia = os.environ.get(var_env, "").strip()
    if propia:
        return bueno(propia) if os.path.isabs(propia) else None
    w = shutil.which(nombre)
    if w and os.path.isabs(w):
        r = bueno(w)
        if r:
            return r
    for c in (Path.home() / ".local" / "bin" / nombre, Path("/opt/homebrew/bin") / nombre, Path("/usr/local/bin") / nombre):
        r = bueno(str(c))
        if r:
            return r
    return None


def _pct_valido(v):
    """Porcentaje entre 0 y 100, o None (un cupo.json ajeno no puede hacer ver «ok» con -1 o nan)."""
    try:
        x = float(v)
    except (ValueError, TypeError):
        return None
    return x if 0.0 <= x <= 100.0 else None


def cupo_codex():
    """(nivel, texto). nivel: ok | alto | agotado | desconocido | no_disponible. Usa la misma lectura que `codex-cupo`.
    `no_disponible` = la CLI no está instalada o no tiene sesión iniciada (`codex login`): el plan se salta."""
    script = os.environ.get("RADAR_CODEX_CUPO", "").strip()
    if not script:   # con el lector reemplazado (pruebas) no se mira el equipo
        if not _buscar_bin("codex", "RADAR_CODEX_BIN"):
            return "no_disponible", "Codex: no está instalada"
        codex_home = os.environ.get("CODEX_HOME", "").strip()
        sesion = Path(codex_home) if codex_home and os.path.isabs(codex_home) else Path.home() / ".codex"
        if not (sesion / "auth.json").is_file():   # solo se mira que exista, nunca se abre
            return "no_disponible", "Codex: sin sesión iniciada (falta «codex login»)"
        script = str(CODEX_CUPO)
    try:
        r = subprocess.run(["bash", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                           cwd=tempfile.gettempdir(), timeout=10)
        texto = r.stdout.decode("utf-8", "replace").strip().splitlines()
        texto = texto[-1] if texto else "Codex: cupo desconocido"
        if r.returncode == 2:
            return "agotado", texto
        if r.returncode == 1:
            return "alto", texto
        if r.returncode == 0 and "desconocido" not in texto and "sin registros" not in texto:
            return "ok", texto
    except Exception:
        pass
    return "desconocido", "Codex: cupo desconocido"


def cupo_claude():
    """(nivel, texto). nivel: ok | alto | agotado | desconocido."""
    cerebro = os.environ.get("CEREBRO_HOME", "").strip()
    ruta_json = Path(cerebro) / "cupo.json" if cerebro else Path.home() / ".cerebro" / "cupo.json"
    try:
        if ruta_json.is_file() and ruta_json.stat().st_size < 65536:
            datos = json.loads(ruta_json.read_text(encoding="utf-8"))
            ts = float(datos.get("ts", 0))
            if 0 <= (time.time() - ts) < 900:
                pcts = []
                for k in ("five_hour", "seven_day"):
                    sub = datos.get(k)
                    if isinstance(sub, dict) and _pct_valido(sub.get("pct")) is not None:
                        pcts.append(_pct_valido(sub.get("pct")))
                if pcts:
                    max_pct = max(pcts)
                    nivel = "agotado" if max_pct >= 90 else "alto" if max_pct >= 70 else "ok"
                    return nivel, "Claude: %d%% usado" % round(max_pct)
    except Exception:
        pass

    bin_claude = _buscar_bin("claude", "RADAR_CLAUDE_BIN")
    if not bin_claude:
        return "desconocido", "Claude: cupo desconocido"

    try:
        r = subprocess.run(
            [bin_claude, "-p", "/usage", "--output-format", "text", "--no-session-persistence", "--setting-sources", "user",
             "--settings", '{"disableAllHooks":true}'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            cwd=tempfile.gettempdir(),
            timeout=30
        )
        if r.returncode != 0:
            return "desconocido", "Claude: cupo desconocido"
        salida = r.stdout.decode("utf-8", "replace")
        pcts = []
        for linea in salida.splitlines():
            linea_s = linea.strip()
            if linea_s.startswith("Current session:") or linea_s.startswith("Current week (all models):"):
                m = re.search(r"(\d+(?:\.\d+)?)\s*%", linea_s)
                if m:
                    pcts.append(float(m.group(1)))
        if pcts:
            max_pct = max(pcts)
            nivel = "agotado" if max_pct >= 90 else "alto" if max_pct >= 70 else "ok"
            return nivel, "Claude: %d%% usado" % round(max_pct)
    except Exception:
        pass
    return "desconocido", "Claude: cupo desconocido"


# --------------------------------------------------------------------------- #
# Antigravity: que una llamada automática no abra el navegador por error
# --------------------------------------------------------------------------- #
# Medido en los registros de `agy` (2026-10-21): el token de Google dura 1 hora y `agy` lo renueva solo, pero si al renovar
# NO hay red (la Mac recién despierta, el wifi cayó: «no such host»), el modo `-p` dispara el login interactivo y abre el
# navegador; sin nadie que lo atienda queda colgado. 29 pestañas de Google en 16 días, todas por eso (la sesión estaba
# vigente). La doc oficial no trae un modo «sin navegador», así que se evita desde afuera: (1) sin red no se lo llama,
# (2) si igual pidió login (se colgó o lo dice), se anota y no se lo vuelve a llamar por 24 h, (3) se avisa UNA vez.
AGY_HOST_LOGIN = "oauth2.googleapis.com"
AGY_ESPERA_LOGIN = 24 * 3600


def _dir_marca_agy():
    """Carpeta de la marca «necesita login». Igual que el Bicho: CEREBRO_HOME o ~/.cerebro si existe; si no, ~/.cache/metodo."""
    cerebro = os.environ.get("CEREBRO_HOME", "").strip()
    base = Path(cerebro) if cerebro and os.path.isabs(cerebro) else Path.home() / ".cerebro"
    return base if base.is_dir() else Path.home() / ".cache" / "metodo"


def _marca_agy():
    return _dir_marca_agy() / "agy-necesita-login.json"


def _estado_agy():
    estado = os.environ.get("RADAR_AGY_STATE", "").strip()
    return Path(estado) if estado and os.path.isabs(estado) else Path.home() / ".gemini" / "antigravity-cli"


def agy_hay_red():
    """True si se puede llegar al servidor donde `agy` renueva su token. RADAR_AGY_RED=si|no fuerza la respuesta (pruebas);
    con un agy falso (RADAR_AGY_BIN) no se toca la red real."""
    forzado = os.environ.get("RADAR_AGY_RED", "").strip().lower()
    if forzado in ("si", "no"):
        return forzado == "si"
    if os.environ.get("RADAR_AGY_BIN", "").strip():
        return True
    try:
        with socket.create_connection((AGY_HOST_LOGIN, 443), timeout=3):
            return True
    except OSError:
        return False


def _leer_marca_agy():
    try:
        m = json.loads(_marca_agy().read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else None
    except (OSError, ValueError):
        return None


def agy_marcar_login(segundos=AGY_ESPERA_LOGIN):
    """Anota que `agy` no se pudo consultar: no se lo llama hasta que pase el plazo o alguien entre a mano. Escritura atómica
    (otro programa puede leer a la vez)."""
    try:
        ruta = _marca_agy()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ahora = time.time()
        tmp = ruta.with_name(".%s.%d.tmp" % (ruta.name, os.getpid()))
        tmp.write_text(json.dumps({"ts": ahora, "hasta": ahora + segundos, "avisado": False}), encoding="utf-8")
        os.replace(str(tmp), str(ruta))
    except OSError:
        pass


def _agy_inicio_del_log(nombre):
    """Hora (epoch) en que arrancó la corrida de agy, sacada del nombre «cli-AAAAMMDD_HHMMSS.log» (hora local)."""
    m = re.match(r"cli-(\d{8})_(\d{6})\.log$", nombre)
    try:
        return time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")) if m else None
    except (ValueError, OverflowError):
        return None


def _agy_logs_desde(ts, maximo=5):
    """[(texto)] de los registros de `agy` que ARRANCARON después de `ts` (los más nuevos primero). Se mira la hora de arranque
    (no la de modificación): una sesión de agy abierta desde antes sigue escribiendo y no cuenta. Solo se leen registros ≤2 MB."""
    log = _estado_agy() / "log"
    out = []
    try:
        nombres = sorted(n for n in os.listdir(str(log)) if n.startswith("cli-") and n.endswith(".log"))[-maximo:]
        for n in reversed(nombres):
            ini = _agy_inicio_del_log(n)
            ruta = log / n
            if ini is None or ini <= ts or ruta.stat().st_size > 2_000_000:
                continue
            out.append(ruta.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        pass
    return out


def _agy_entro_bien(texto):
    """True si «authenticated via» aparece DESPUÉS del último «starting OAuth flow» (o si no hubo flujo): entró de verdad."""
    return texto.rfind("authenticated via") > texto.rfind("starting OAuth flow")


def _agy_entro_despues_de(ts):
    """True si un registro de `agy` que arrancó después de `ts` muestra una entrada correcta (alguien inició sesión a mano o
    la renovación anduvo). Solo se buscan dos frases fijas; no se lee ninguna credencial."""
    return any(_agy_entro_bien(t) for t in _agy_logs_desde(ts))


def agy_marcar_tras_cuelgue(desde):
    """`agy` no terminó en 30 s. Medido (29 casos): casi siempre fue la red, no la sesión; por eso el plazo depende del registro
    de ESA corrida: entró bien → no se anota · error de red → 15 min · pidió el navegador sin error de red → 24 h · sin dato → 30 min."""
    logs = _agy_logs_desde(desde - 5, maximo=1)
    if not logs:
        agy_marcar_login(1800)
    elif _agy_entro_bien(logs[0]):
        return
    elif "network error" in logs[0] or "no such host" in logs[0]:
        agy_marcar_login(900)
    elif "starting OAuth flow" in logs[0]:
        agy_marcar_login(AGY_ESPERA_LOGIN)
    else:
        agy_marcar_login(1800)


def agy_puede_correr():
    """(ok, motivo). motivo: «login» (pidió iniciar sesión hace poco) o «sin_red». No ejecuta agy."""
    m = _leer_marca_agy()
    if m is not None:
        try:
            vigente = time.time() < float(m.get("hasta", 0))
            ts = float(m.get("ts", 0))
        except (TypeError, ValueError):
            vigente, ts = False, 0.0
        if vigente and not _agy_entro_despues_de(ts):
            return False, "login"
        try:
            _marca_agy().unlink()
        except OSError:
            pass
    if not agy_hay_red():
        return False, "sin_red"
    return True, ""


def agy_aviso_login_una_vez():
    """Frase para `hoy` si hay una marca de login que todavía no se avisó (la marca se anota como avisada); si no, ''."""
    m = _leer_marca_agy()
    if not m or m.get("avisado"):
        return ""
    ok, motivo = agy_puede_correr()
    if ok or motivo != "login":
        return ""
    try:
        m["avisado"] = True
        _marca_agy().write_text(json.dumps(m), encoding="utf-8")
    except OSError:
        pass
    return "Antigravity (Gemini) está en pausa porque pidió iniciar sesión o no respondió: si sigue así, corré «agy» una vez en la terminal (se reanuda solo)"


RE_PIDE_LOGIN = re.compile(r"not logged in|\b(?:log ?in|sign ?in)\b|unauthenticated|not authenticated|authorization code", re.I)


def cupo_antigravity():
    """(nivel, texto). nivel: ok | alto | agotado | desconocido | no_disponible.
    `no_disponible` = la CLI no está instalada o `agy -p /usage` falla (sin sesión iniciada): el plan se salta."""
    bin_agy = _buscar_bin("agy", "RADAR_AGY_BIN")
    if not bin_agy:
        return "no_disponible", "Antigravity: no está instalada"
    # `agy -p /usage` SIN sesión iniciada abre el navegador para que el usuario entre con su cuenta de Google (pasó el
    # 2026-10-05). Para no abrirlo nunca, solo se le pregunta si ya se usó alguna vez (su historial existe; solo se mira que
    # exista, nunca se abre). Una ruta puesta a mano en RADAR_AGY_BIN (pruebas) se usa tal cual.
    if not os.environ.get("RADAR_AGY_BIN", "").strip():
        estado = os.environ.get("RADAR_AGY_STATE", "").strip()
        base = Path(estado) if estado and os.path.isabs(estado) else Path.home() / ".gemini" / "antigravity-cli"
        if not (base / "history.jsonl").is_file():
            return "no_disponible", "Antigravity: sin usar todavía (corré «agy» una vez e iniciá sesión)"

    ok, motivo = agy_puede_correr()
    if not ok:
        if motivo == "login":
            return "no_disponible", "Antigravity: en pausa (pidió iniciar sesión o no respondió; si sigue, corré «agy» una vez)"
        return "desconocido", "Antigravity: sin conexión ahora (no se lo consulta)"

    t0 = time.time()
    try:
        r = subprocess.run(
            [bin_agy, "-p", "/usage", "--output-format", "json"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            cwd=tempfile.gettempdir(),
            timeout=30
        )
        if r.returncode != 0:
            if RE_PIDE_LOGIN.search((r.stderr + r.stdout).decode("utf-8", "replace")):
                agy_marcar_login()
            return "no_disponible", "Antigravity: sin sesión iniciada o con error (corré «agy» una vez e iniciá sesión)"
        raiz = json.loads(r.stdout.decode("utf-8", "replace"))
        if isinstance(raiz, dict) and str(raiz.get("status", "")).upper() == "ERROR":
            return "no_disponible", "Antigravity: sin sesión iniciada o con error (corré «agy» una vez e iniciá sesión)"
        grupos = raiz.get("command", {}).get("data", {}).get("groups", [])
        if not isinstance(grupos, list):
            return "desconocido", "Antigravity: cupo desconocido"
        usados = []
        for g in grupos:
            if isinstance(g, dict) and str(g.get("name", "")).startswith("Gemini"):
                buckets = g.get("buckets", [])
                if isinstance(buckets, list):
                    for b in buckets:
                        if isinstance(b, dict):
                            rem = b.get("remaining_fraction")
                            if isinstance(rem, (int, float)):
                                usados.append(100.0 * (1.0 - float(rem)))
        if usados:
            max_usado = max(usados)
            nivel = "agotado" if max_usado >= 90 else "alto" if max_usado >= 70 else "ok"
            return nivel, "Antigravity: %d%% usado" % round(max_usado)
    except subprocess.TimeoutExpired:
        # colgado: la corrida decide el plazo (casi siempre fue la red; 24 h solo si pidió el navegador sin error de red)
        agy_marcar_tras_cuelgue(t0)
        return "no_disponible", "Antigravity: en pausa (no respondió; si sigue, corré «agy» una vez)"
    except Exception:
        pass
    return "desconocido", "Antigravity: cupo desconocido"


def cargar_prueba():
    try:
        return json.loads((carpeta_metodo() / "radar-probe.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def retiro_de(radar, modelo_api):
    for r in radar.get("retiros") or []:
        if modelo_api and r.get("modelo") == modelo_api:
            return r
    return None


def motivo_salto(plan, radar, sensible, prueba, cache_cupo):
    """Motivo por el que este plan no se puede usar ahora, o None si está disponible."""
    if sensible and not plan.get("datos_privados"):
        return "no admite datos privados" + (": " + plan["condiciones"] if plan.get("condiciones") else "")
    api = plan.get("modelo_api")
    r = retiro_de(radar, api)
    if r and r.get("tipo", "apagado") == "apagado":
        f = a_fecha(r.get("fecha"))
        if f and f <= hoy():
            return "el modelo %s se apagó el %s" % (api, r["fecha"])
    p = prueba.get(api) if api else None
    if p and p.get("disponible") is False:
        f = a_fecha(p.get("fecha"))
        if f is None or (hoy() - f).days <= DIAS_PRUEBA_VALIDA:
            return "la última prueba (%s) lo marcó no disponible: %s" % (p.get("fecha", "?"), p.get("motivo", "sin detalle"))
    lectores = {"codex": cupo_codex, "claude": cupo_claude, "antigravity": cupo_antigravity}
    tipo_cupo = plan.get("cupo")
    if tipo_cupo in lectores:
        if tipo_cupo not in cache_cupo:
            cache_cupo[tipo_cupo] = lectores[tipo_cupo]()
        nivel, texto = cache_cupo[tipo_cupo]
        if nivel == "agotado":
            return "cupo agotado (%s)" % texto
        if nivel == "no_disponible":   # sin instalar o sin cuenta: se pasa al plan siguiente, con el motivo a la vista
            return "no disponible (%s)" % texto
    prov = proveedor_saldo(plan)
    if prov:
        if "_saldos" not in cache_cupo:
            cache_cupo["_saldos"] = saldos_ia()
        s = cache_cupo["_saldos"].get(prov)
        if s and s["estado"] == "agotado":
            return "saldo agotado (%s)" % saldo_corto(dict(SALDO_PROV)[prov], s)
    return None


def elegir(radar, categoria, sensible=False, prueba=None, delegar=False):
    prueba = cargar_prueba() if prueba is None else prueba
    cache, saltados = {}, []
    planes = categoria.get("planes") or []
    if delegar:
        no_claude = [p for p in planes if not str(p.get("herramienta", "")).startswith("Claude Code")]
        claude = [p for p in planes if str(p.get("herramienta", "")).startswith("Claude Code")]
        planes = no_claude + claude
    for plan in planes:
        m = motivo_salto(plan, radar, sensible, prueba, cache)
        if m is None:
            return plan, saltados, cache
        saltados.append((plan, m))
    return None, saltados, cache


def _nombre_plan(p):
    modelo = p.get("modelo")
    return "%s (%s%s)" % (p.get("herramienta", "?"), p.get("proveedor", "?"), ", " + modelo if modelo else "")


# --------------------------------------------------------------------------- #
# Presentación
# --------------------------------------------------------------------------- #
def marca(p):
    return "" if p.get("verificado") else " [a verificar]"


def respaldo(c):
    """Cuántas fuentes independientes respaldan el orden A/B/C de la categoría (spec §7.2-3). Las del fabricante
    (`tipo: fabricante`) no cuentan: sirven para precios, ids y retiros, nunca para el orden."""
    indep = [ev for ev in c.get("evidencia") or [] if str(ev.get("tipo", "")).strip() == "independiente"]
    nombres = {str(ev.get("fuente", "")).strip() for ev in indep}
    # §7.1: el A/B/C todavía se escribe a mano. Para no ser provisorio, CADA plan tiene que citar en `respaldo`
    # alguna evidencia independiente de la categoría; contar fuentes sueltas no alcanza.
    planes = c.get("planes") or []
    citados = all(any(str(x).strip() in nombres for x in (p.get("respaldo") or [])) for p in planes) if planes else False
    return len(indep), len(indep) >= MIN_INDEPENDIENTES and citados


def texto_respaldo(c):
    n, ok = respaldo(c)
    if ok:
        return "Orden respaldado por %d fuentes independientes." % n
    if n >= MIN_INDEPENDIENTES:
        return "Orden PROVISORIO: hay %d fuentes independientes, pero no todos los planes se apoyan en ellas." % n
    return "Orden PROVISORIO: %d de %d fuentes independientes." % (n, MIN_INDEPENDIENTES)


def _niveles(p):
    """Niveles de un plan (herramienta según el tamaño de la tarea, con su costo). Solo textos; lo raro se ignora."""
    n = p.get("niveles") if isinstance(p, dict) else None
    return [str(x) for x in n if isinstance(x, (str, int, float))] if isinstance(n, list) else []


def texto_categoria(c):
    out = ["%s (%s)" % (c.get("nombre", c.get("id")), c.get("id")), "  " + texto_respaldo(c)]
    for p in c.get("planes") or []:
        out.append("  %s  %s%s" % (p.get("plan", "?"), _nombre_plan(p), marca(p)))
        if p.get("por_que"):
            out.append("      por qué: " + p["por_que"])
        out.append("      datos privados: %s" % ("sí" if p.get("datos_privados") else "NO"))
        if p.get("condiciones"):
            out.append("      condiciones: " + p["condiciones"])
        if p.get("como_ver_cupo"):
            out.append("      ver cupo: " + p["como_ver_cupo"])
        for n in _niveles(p):
            out.append("      nivel: " + n)
        if p.get("fuente"):
            out.append("      fuente: %s (%s)" % (p["fuente"], p.get("fecha", "sin fecha")))
    for ev in c.get("evidencia") or []:
        out.append("  evidencia (%s): %s — %s (%s)%s" % (
            ev.get("tipo", "?"), ev.get("fuente", "?"), ev.get("dice", ""), ev.get("fecha", "sin fecha"),
            "; conflicto: " + ev["conflicto"] if ev.get("conflicto") else ""))
    rk = c.get("ranking") or {}
    if rk.get("items"):
        out.append("  Ranking (%s, %s)%s:" % (rk.get("fuente", "?"), rk.get("fecha", "?"), "" if rk.get("verificado") else " [a verificar]"))
        for it in rk["items"][:5]:
            out.append("    %s. %s%s" % (it.get("puesto", "?"), it.get("modelo", "?"),
                                         " — %s" % it["puntaje"] if it.get("puntaje") not in (None, "") else ""))
    return "\n".join(out)


def retiros_proximos(radar, dias=DIAS_RETIRO_AVISO):
    """Retiros dentro de `dias` (o vencidos hace poco) de modelos que algún plan nombra."""
    usados = {}
    for c in radar.get("categorias") or []:
        for p in c.get("planes") or []:
            if p.get("modelo_api"):
                usados.setdefault(p["modelo_api"], []).append("%s %s" % (c.get("id"), p.get("plan")))
    out = []
    for r in radar.get("retiros") or []:
        f = a_fecha(r.get("fecha"))
        if r.get("tipo") == "no_antes":
            continue  # «no se retira antes de…» no es un retiro anunciado
        if f and r.get("modelo") in usados and hoy() - timedelta(days=30) <= f <= hoy() + timedelta(days=dias):
            out.append((r, usados[r["modelo"]]))
    return out


def ultima_comprobacion():
    """Fecha en que `actualizar` bajó bien el radar publicado (aunque no trajera cambios), o None."""
    try:
        return a_fecha((carpeta_metodo() / "radar" / "comprobado").read_text(encoding="utf-8").strip())
    except Exception:
        return None


def aviso_linea(radar):
    partes = []
    # Viejo = nadie lo comprobó en DIAS_VIEJO días. Si los datos no cambiaron pero `actualizar` confirmó que es lo
    # último publicado, no es viejo: sin esto, cualquier quincena tranquila disparaba el aviso para siempre.
    datos = a_fecha(radar.get("actualizado"))
    f = max((x for x in (datos, ultima_comprobacion()) if x), default=None)
    if f is None or (hoy() - f).days > DIAS_VIEJO:
        partes.append("el radar de modelos tiene %s (corré «radar.py actualizar»)" % (
            "fecha desconocida" if f is None else "%d días" % (hoy() - f).days))
    elif datos and (hoy() - datos).days > DIAS_SIN_CAMBIOS:
        partes.append("los datos del radar no cambian hace %d días: tomalo con cuidado" % (hoy() - datos).days)
    prox = retiros_proximos(radar)
    if prox:
        r, donde = prox[0]
        partes.append("se retira %s el %s y lo usa el plan %s%s" % (
            r["modelo"], r["fecha"], donde[0], " (+%d más)" % (len(prox) - 1) if len(prox) > 1 else ""))
    return "Radar: " + "; ".join(partes) if partes else ""


# --------------------------------------------------------------------------- #
# Modelos vigentes, ruteo por tipo de tarea, `hoy` y el recordatorio al delegar
# --------------------------------------------------------------------------- #
NIVELES = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
ESFUERZOS = {"low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 5}
ID_MODELO = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
EDAD_MAX_CUPO = {"claude": 1800, "codex": 24 * 3600, "antigravity": 1800}   # segundos
CACHE_CUPO = {"claude": "cupo.json", "codex": "cupo-codex.json", "antigravity": "cupo-agy.json"}
MAX_AVISOS_POR_SESION = {"generico": 1, "sobra": 3, "freno": 1, "sin_ruteo": 2}


def _tupla_version(texto):
    try:
        return tuple(int(x) for x in re.split(r"[.-]", str(texto)))
    except ValueError:
        return None


def _comparable(v):
    return tuple(v) + (0,) * (3 - len(v))


def familia_de(modelo_api, familias):
    """(familia, versión, id normalizado) si el modelo pertenece a una familia de `fuentes_auto.familias`, o None.
    Cada familia trae un `patron` con UN grupo: la versión («5-5», «6.1»). Los ids con puntos de Claude (OpenRouter
    dice claude-haiku-5.5) se pasan a guiones con `puntos_a_guion` para que coincidan con los de la API."""
    m_norm = str(modelo_api or "").strip().lower().split("/")[-1]
    for f in familias or []:
        if not isinstance(f, dict) or not f.get("patron"):
            continue
        cand = m_norm.replace(".", "-") if f.get("puntos_a_guion") else m_norm
        try:
            m = re.fullmatch(f["patron"], cand)
        except re.error:
            continue
        if m and m.groups():
            v = _tupla_version(m.group(1))
            if v:
                return f, v, cand
    return None


def vigentes_por_familia(radar):
    return {f["id"]: f for f in ((radar.get("vigentes") or {}).get("familias") or []) if isinstance(f, dict) and f.get("id")}


def modelo_de_alias(radar, alias):
    """Id del modelo vigente de un alias de Claude (haiku/sonnet/opus/fable), o None. Solo devuelve ids de forma válida."""
    for f in vigentes_por_familia(radar).values():
        if f.get("alias") == alias and ID_MODELO.match(str(f.get("modelo_api", ""))):
            return f["modelo_api"]
    return None


def planes_atrasados(radar):
    """Planes cuyo modelo es de una versión anterior a la vigente de su familia (solo avisa: el orden A/B/C se cambia a mano)."""
    familias = (radar.get("fuentes_auto") or {}).get("familias") or []
    vig = vigentes_por_familia(radar)
    out = []
    for c in radar.get("categorias") or []:
        for p in c.get("planes") or []:
            usa = familia_de(p.get("modelo_api"), familias)
            nuevo = vig.get(usa[0].get("id")) if usa else None
            if not nuevo:
                continue
            hay = familia_de(nuevo.get("modelo_api"), familias)
            if hay and _comparable(hay[1]) > _comparable(usa[1]):
                out.append({"categoria": c.get("nombre") or c.get("id"), "plan": p.get("plan"),
                            "usa": p.get("modelo_api"), "vigente": nuevo.get("modelo_api")})
    return out


def _limpio(texto, largo=60):
    """Texto de una sola línea y sin caracteres de control (lo que va al contexto de la sesión no trae formato ajeno)."""
    s = re.sub(r"[\x00-\x1f\x7f`]+", " ", str(texto or ""))
    return re.sub(r"\s+", " ", s).strip()[:largo]


def ruteo_filas(radar):
    """Filas válidas de `ruteo_claude.tareas` (nivel y esfuerzo dentro de los valores conocidos)."""
    out = []
    for t in ((radar.get("ruteo_claude") or {}).get("tareas") or []):
        if isinstance(t, dict) and t.get("nivel") in NIVELES and t.get("esfuerzo") in ESFUERZOS:
            out.append(t)
    return out


def fila_para(radar, texto):
    """La fila del ruteo que mejor calza con el texto de la tarea. Con varias, la de nivel más alto (el recordatorio
    prefiere callar antes que retar de más)."""
    norm = " %s " % _norm(texto)
    palabras = norm.split()
    elegida = None
    for t in ruteo_filas(radar):
        for kw in t.get("palabras") or []:
            raiz = str(kw).endswith("*")
            k = _norm(str(kw).rstrip("*"))
            if not k:
                continue
            if " " in k:
                hit = (" %s " % k) in norm
            elif raiz:   # «revis*»: cualquier palabra que empiece así
                hit = any(w.startswith(k) for w in palabras)
            elif len(k) < 4:
                hit = k in palabras
            elif len(k) <= 5:   # palabra corta: solo ella o su plural («plata» no calza con «plataforma», «code» no con «codex»)
                hit = any(w in (k, k + "s", k + "es") for w in palabras)
            else:   # palabra + sufijo corto: «count» no calza con «country»
                tope = len(k) + (4 if len(k) < 8 else 6)
                hit = any(w.startswith(k) and len(w) <= tope for w in palabras)
            if hit:
                clave = (NIVELES[t["nivel"]], ESFUERZOS[t["esfuerzo"]])
                if elegida is None or clave > elegida[0]:
                    elegida = (clave, t)
                break
    return elegida[1] if elegida else None


def _cupo_de_cache(clave, ahora=None):
    """(porcentaje usado | None, edad en segundos | None) leído de la caché local (la deja el Bicho).
    Porcentaje None = falta, es viejo, no es válido o todas sus ventanas ya se renovaron. Una ventana con `resets_at`
    vencido NO cuenta (ya empezó otra: nunca es «agotado»); la edad sirve para decir «último dato hace N h»."""
    ahora = time.time() if ahora is None else ahora
    cerebro = os.environ.get("CEREBRO_HOME", "").strip()
    base = Path(cerebro) if cerebro else Path.home() / ".cerebro"
    try:
        ruta = base / CACHE_CUPO[clave]
        if not ruta.is_file() or ruta.stat().st_size > 65536:
            return None, None
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if not datos.get("ts"):
            return None, None   # sin hora de anotación no hay antigüedad que decir
        edad = ahora - float(datos["ts"])
        if edad < 0:
            return None, None
        if edad > EDAD_MAX_CUPO[clave]:
            return None, edad
        def vigente(sub):
            try:
                r = float(sub.get("resets_at") or 0)
            except (TypeError, ValueError):
                return False
            return r <= 0 or r > ahora
        pcts = []
        if vigente(datos):
            pcts.append(_pct_valido(datos.get("pct")))
        for k in ("five_hour", "seven_day"):
            sub = datos.get(k)
            if isinstance(sub, dict) and vigente(sub):
                pcts.append(_pct_valido(sub.get("pct")))
        pcts = [x for x in pcts if x is not None]
        return (max(pcts) if pcts else None), edad
    except Exception:
        return None, None


def _nivel_pct(x):
    return "agotado" if x >= 90 else "alto" if x >= 70 else "ok"


def cupos_rapidos():
    """{clave: (nivel, porcentaje|None)} de las 3 IA leyendo SOLO cachés locales (las deja el Bicho). No lanza ningún programa:
    sin caché, o con una vieja, queda «sin dato». nivel: ok | alto | agotado | sin_dato."""
    out = {}
    for clave in ("claude", "codex", "antigravity"):
        x, _edad = _cupo_de_cache(clave)
        out[clave] = (_nivel_pct(x), x) if x is not None else ("sin_dato", None)
    return out


def _hace(edad):
    if edad is None:
        return ""
    return "hace %d min" % (edad // 60) if edad < 7200 else "hace %d h" % (edad // 3600) if edad < 172800 else "hace %d días" % (edad // 86400)


def _texto_cupo(nombre, nivel, pct, edad=None):
    if nivel == "sin_dato":
        return "%s sin dato%s" % (nombre, " (último %s)" % _hace(edad) if edad is not None else "")
    nota = {"agotado": " (agotado)", "alto": " (solo tareas chicas)"}.get(nivel, "")
    return "%s %d%%%s" % (nombre, round(pct), nota)


MAX_FILAS_RUTEO = 12


def ruteo_en_una_linea(radar):
    """Filas del ruteo agrupadas por nivel/esfuerzo. Un «*» marca el grupo con alguna fila sin dato independiente (provisoria)."""
    grupos = []
    for t in ruteo_filas(radar)[:MAX_FILAS_RUTEO]:
        clave = "%s/%s" % (t["nivel"], t["esfuerzo"])
        provisoria = t.get("verificado") is not True
        for g in grupos:
            if g[0] == clave:
                g[1].append(_limpio(t.get("corto") or t.get("id")))
                g[2] = g[2] or provisoria
                break
        else:
            grupos.append([clave, [_limpio(t.get("corto") or t.get("id"))], provisoria])
    grupos.sort(key=lambda g: (NIVELES[g[0].split("/")[0]], ESFUERZOS[g[0].split("/")[1]]))
    return " · ".join("%s%s = %s" % (c, "*" if prov else "", ", ".join(x)) for c, x, prov in grupos)


def otras_ia_linea(radar):
    """El plan A de cada categoría que Claude no cubre (proveedor distinto de Anthropic). Vacío si no corresponde."""
    try:
        partes = []
        for c in (radar.get("categorias") or []):
            if not isinstance(c, dict):
                continue
            plan_a = next((p for p in (c.get("planes") or []) if isinstance(p, dict) and p.get("plan") == "A"), None)
            if not plan_a:
                continue
            prov = str(plan_a.get("proveedor") or "").strip()
            if not prov or prov.lower() == "anthropic":
                continue
            cid = str(c.get("id") or "")
            etiqueta = ETIQUETAS_OTRA_IA.get(cid)
            if not etiqueta:
                etiqueta = _limpio(c.get("nombre", cid), 30).lower()
            mod = str(plan_a.get("modelo") or plan_a.get("herramienta") or "").strip()
            if plan_a.get("verificado") is not True:
                mod += "*"
            partes.append("%s = %s (%s)" % (etiqueta, mod, prov))
            if len(partes) >= 8:
                break
        if not partes:
            return ""
        return ("Otras IA (el plan A de cada categoría que Claude no cubre; * = sin verificar): %s. "
                "Con datos privados o de clientes: `radar.py elegir <categoría> --sensible`." % " · ".join(partes))
    except Exception:
        return ""


# --- Saldos de las IA de pago por uso (C285): los deja `saldos-ia leer` en <CEREBRO_HOME>/saldos-ia.json. Al contexto de la
# sesión solo llega lo que arma ESTE programa (estado, monto, edad): nunca el texto que devolvió un servidor.
SALDO_PROV = (("gemini", "Gemini API"), ("openrouter", "OpenRouter"), ("perplexity", "Perplexity"))
SALDO_ESTADOS = ("ok", "agotado", "sin dato")


def _cerebro_dir():
    cerebro = os.environ.get("CEREBRO_HOME", "").strip()
    return Path(cerebro) if cerebro else Path.home() / ".cerebro"


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e11 else None


def _edad_corta(seg):
    seg = max(0, int(seg))
    if seg < 90 * 60:
        return "%d min" % max(1, round(seg / 60))
    if seg < 48 * 3600:
        return "%d h" % round(seg / 3600)
    return "%d d" % round(seg / 86400)


def saldos_ia(ahora=None):
    """{proveedor: {estado, saldo, saldo_edad, sonda_edad}} con el vencimiento aplicado AHORA: pasado `valido_hasta_epoch`
    el estado es «sin dato» (un número viejo nunca se presenta como actual). Sin archivo, roto o enorme: {}. Sin red."""
    ahora = time.time() if ahora is None else ahora
    try:
        ruta = _cerebro_dir() / "saldos-ia.json"
        if not ruta.is_file():
            return {}
        with open(ruta, encoding="utf-8") as f:
            crudo = f.read(65537)
        if len(crudo) > 65536:
            return {}
        prov = (json.loads(crudo) or {}).get("proveedores") or {}
    except Exception:   # también RecursionError (JSON anidado a propósito): nunca debe tumbar el arranque de sesión
        return {}
    out = {}
    for k, _n in SALDO_PROV:
        p = prov.get(k) if isinstance(prov, dict) else None
        if not isinstance(p, dict) or p.get("estado") not in SALDO_ESTADOS:
            continue
        calc, hasta = _num(p.get("calculado_epoch")), _num(p.get("valido_hasta_epoch"))
        corrido = max(0, ahora - calc) if calc else None
        sano = calc is not None and hasta is not None and calc <= ahora + 300 and 0 <= hasta - calc <= 24 * 3600
        estado = p["estado"] if (sano and ahora <= hasta) else "sin dato"   # un vencimiento absurdo no deja nada fijo para siempre
        s_edad, l_edad = _num(p.get("sonda_edad_s")), _num(p.get("saldo_edad_s"))
        saldo = _num(p.get("saldo")) if p.get("saldo_vigente") is True and estado == "ok" else None
        out[k] = {"estado": estado, "saldo": saldo,
                  "sonda_edad": None if s_edad is None or corrido is None else s_edad + corrido,
                  "saldo_edad": None if l_edad is None or corrido is None else l_edad + corrido}
    return out


def saldo_corto(nombre, s):
    """«Perplexity AGOTADO (hace 5 min)» · «OpenRouter US$12.50 (hace 5 min)» · «Gemini API sin dato». Solo números propios."""
    if s["estado"] == "agotado":
        return "%s AGOTADO%s" % (nombre, " (hace %s)" % _edad_corta(s["sonda_edad"]) if s["sonda_edad"] is not None else "")
    if s["estado"] == "ok":
        if s["saldo"] is not None:
            return "%s %sUS$%.2f%s" % (nombre, "-" if s["saldo"] < 0 else "", abs(s["saldo"]),
                                      " (hace %s)" % _edad_corta(s["saldo_edad"]) if s["saldo_edad"] is not None else "")
        return "%s ok, saldo sin lectura reciente" % nombre
    return "%s sin dato" % nombre


def saldos_texto(saldos=None):
    saldos = saldos_ia() if saldos is None else saldos
    if not saldos:
        return ""
    partes = [saldo_corto(n, saldos[k]) for k, n in SALDO_PROV if k in saldos]
    return ("Saldos de pago por uso: %s; a una agotada no se le manda trabajo, y con «sin dato» se avisa antes de gastar."
            % " · ".join(partes))


def proveedor_saldo(plan):
    """Qué saldo de pago por uso consume un plan del radar: perplexity | openrouter | gemini (API de Google) | None."""
    h = str(plan.get("herramienta") or "").lower()
    if "perplexity" in h:
        return "perplexity"
    if "openrouter" in h:
        return "openrouter"
    if str(plan.get("proveedor") or "").lower() == "google" and plan.get("via") == "api":
        return "gemini"
    return None


def puente_gemini_texto():
    """Una frase con el estado y el saldo ESTIMADO del Puente Gemini, leída del archivo que deja el comando `puente-gemini`
    (`~/.cerebro/puente-gemini.json`). Sin archivo o roto: cadena vacía. No llama a ninguna API ni toca claves."""
    base = _cerebro_dir()
    try:
        ruta = base / "puente-gemini.json"
        if not ruta.is_file() or ruta.stat().st_size > 65536:
            return ""
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if (base / "saldos-ia.json").is_file():   # el saldo real va en la frase de saldos: acá solo si el puente está prendido
            return "Puente Gemini: encendido." if d.get("encendido") is True else ""
        saldo = d.get("saldo_estimado")
        if not isinstance(saldo, (int, float)) or isinstance(saldo, bool):
            saldo = float(d["saldo_base"]) - float(d.get("gastado_estimado", 0))
        return "Puente Gemini: %s · saldo ~US$%.2f (estimado; el real está en AI Studio → Gasto)." % (
            "encendido" if d.get("encendido") is True else "apagado", float(saldo))
    except Exception:   # JSON raro o anidado: sin frase, nunca un error al abrir sesión
        return ""


ID_VISIBLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/+-]{1,63}$")   # lo único que de una fuente pública llega solo al contexto de la sesión: un id sin espacios


def _vigente_de_alias(radar, catalogo, alias):
    """Id del modelo vigente de un alias de Claude: el del catálogo (el más fresco) y, si no hay, el de RADAR.yaml. Esto lo lee Claude
    al abrir: igual que en RADAR.yaml, un modelo que figura en una sola de las dos fuentes no alcanza (puede ser un error o un engaño)."""
    for m in RM.vigentes(catalogo, "anthropic") if catalogo else []:
        if not {"models.dev", "OpenRouter"} <= set(m.get("fuentes") or []):
            continue
        if m.get("familia") == "claude-" + alias and ID_MODELO.match(str(m.get("id", ""))) and not RM._es_vertical(m["id"]):
            return m["id"]
    return modelo_de_alias(radar, alias)


def modelos_vigentes_texto(radar, catalogo):
    """«Claude: Haiku = … · Fable = … | OpenAI: … | Google: … | Perplexity: … | ElevenLabs: …». Solo ids de forma válida."""
    claude = ["%s = %s" % (a.capitalize(), m) for a in ("haiku", "sonnet", "opus", "fable") for m in [_vigente_de_alias(radar, catalogo, a)] if m]
    partes = ["Claude: " + " · ".join(claude)] if claude else []
    for pid, info in ((catalogo or {}).get("proveedores") or {}).items():
        if pid == "anthropic" or not isinstance(info, dict) or not info.get("integrado"):
            continue
        ids = [_limpio(m.get("id"), 48) for m in RM.destacados(catalogo, pid, 5) if ID_VISIBLE.match(str(m.get("id", "")))]
        if ids:
            partes.append("%s: %s" % (_limpio(info.get("nombre") or pid, 20), ", ".join(ids)))
    return " | ".join(partes)


def hoy_lineas(radar, cupos=None, catalogo=None):
    """Las líneas de `radar.py hoy`. Sin red, sin comandos lentos."""
    cupos = cupos or cupos_rapidos()
    if catalogo is None:
        catalogo = cargar_modelos()[0]
    lineas = []
    modelos = modelos_vigentes_texto(radar, catalogo)
    de_modelos = (", catálogo de modelos del %s" % _limpio((catalogo or {}).get("actualizado", "?"), 10)) if catalogo else ""
    lineas.append("Radar de hoy (datos del %s%s). Modelos vigentes: %s." % (
        _limpio(radar.get("actualizado", "?"), 10), de_modelos, modelos if modelos else "sin lista en el radar"))
    ruteo = ruteo_en_una_linea(radar)
    if ruteo:
        lineas.append("Nivel/esfuerzo por tipo de tarea: %s (* = sin medición independiente: vale la política de modelos). Si la tarea tiene más "
                      "«sí» de los que supone la fila (¿hay que juzgar o decidir?, ¿equivocarse sale caro?, ¿hay mucho contexto?), subí un escalón por cada uno." % ruteo)
    nombres = (("claude", "Claude"), ("codex", "Codex"), ("antigravity", "Gemini"))
    acepto = RR.acepto_enviar(carpeta_metodo())      # sin su OK para mandar código afuera, no se sugiere
    libres = [n for k, n in nombres if acepto and k != "claude" and cupos.get(k, ("sin_dato",))[0] == "ok"]
    linea = "Cupo: " + " · ".join(_texto_cupo(n, *cupos.get(k, ("sin_dato", None)), edad=_cupo_de_cache(k)[1]) for k, n in nombres) + "."
    if libres:
        linea += " Con cupo libre: %s; %s revisiones y trabajo acotado con delegar.py." % (
            " y ".join(libres), "mandale" if len(libres) == 1 else "mandales")
    puente = puente_gemini_texto()
    if puente:
        linea += " " + puente
    saldos = saldos_texto()
    if saldos:
        linea += " " + saldos
    lineas.append(linea)
    otra = otras_ia_linea(radar)
    if otra:
        lineas.append(otra)
    avisos = []
    login = agy_aviso_login_una_vez()
    if login:
        avisos.append(login)
    try:
        medicion = RMED.aviso_apertura(sys.modules[__name__], radar, carpeta_metodo())
    except Exception as ex:
        medicion = "no pude leer las mediciones del ruteo (%s)" % type(ex).__name__
    if medicion:
        avisos.insert(0, _limpio(medicion, 300))
    base = _limpio(aviso_linea(radar), 300)
    if base:
        avisos.append(base[len("Radar: "):] if base.startswith("Radar: ") else base)
    if catalogo is None:
        avisos.append("no hay catálogo de modelos (corré «radar.py actualizar --directo»)")
    else:
        dias = RM.dias_de(catalogo, hoy())
        if dias is not None and dias > DIAS_CATALOGO_VIEJO:
            avisos.append("el catálogo de modelos tiene %d días (corré «radar.py actualizar --directo»)" % dias)
        recientes = [m for m in RM.nuevos(catalogo, hoy()) if ID_VISIBLE.match(str(m.get("id", "")))][:5]
        if recientes:
            nom = lambda p: _limpio(((catalogo.get("proveedores") or {}).get(p) or {}).get("nombre") or p, 20)
            avisos.append("modelos nuevos de los últimos %d días: %s" % (
                RM.DIAS_NUEVO, ", ".join("%s (%s, %s)" % (_limpio(m["id"], 48), nom(m.get("proveedor")), _limpio(m.get("alta"), 10)) for m in recientes)))
    estado = consejos_estado(radar)
    nuevos = [e for e in estado if e["nuevo"]]
    if nuevos:
        avisos.append("hay consejos de uso nuevos para %s (resumen en %s)" % (
            ", ".join(e["modelo"] for e in nuevos[:3]), _limpio(CONSEJOS_DIR, 160)))
    for prov, titulo, cambio in guias_cambiadas_sin_resumir(radar, estado)[:2]:
        avisos.append("la guía «%s — %s» cambió el %s y sus resúmenes de consejos son anteriores (radar.py consejos)" % (prov, titulo, cambio))
    for nombre, v, vig in _skills_viejas_para_hoy(radar)[:2]:
        avisos.append("la skill %s es de la versión %s y la vigente es %s: actualizala o apagala" % (_limpio(nombre, 60), v, vig))
    for a in planes_atrasados(radar)[:2]:
        avisos.append("salió %s y el plan %s de «%s» sigue en %s" % (
            _limpio(a["vigente"], 64), _limpio(a["plan"], 2), _limpio(a["categoria"], 40), _limpio(a["usa"], 64)))
    try:
        if not avisa_funciones_pendientes():
            raise LookupError   # el cliente recibe RADAR.yaml por la caché pero FUNCIONES.md viaja con el plugin: no se le puede pedir que lo rehaga
        rev_func, _ = cargar_funciones()
        pend = funciones_pendientes(radar, rev_func)
        if pend:
            avisos.append("hay %d cambios en la doc oficial de Claude Code que FUNCIONES.md todavía no refleja (radar.py funciones --pendientes)" % len(pend))
    except Exception:
        pass
    if avisos:
        lineas.append("Aviso: " + "; ".join(avisos) + ".")
    lineas.append("Al abrir un subagente o una sesión: poné `model` y `effort` según este ruteo y lo acotado mandalo a la IA con cupo "
                  "(regla 18: `radar.py elegir <categoría>`). Antes de armar algo a mano, mirá si Claude Code ya lo trae: `radar.py funciones <palabra>`. "
                  "Si preguntan qué diferencia hay entre dos modelos o cuál sirve para qué: `radar.py comparar <A> <B>` (no contestes de memoria); "
                  "todos los modelos de cada IA: `radar.py modelos`.")
    return [_limpio(x, 1300 if i == 0 else 700) for i, x in enumerate(lineas)]


def cmd_hoy(_a):
    try:
        radar, _ = cargar()
        catalogo = cargar_modelos()[0]
        actualizacion_automatica(catalogo)
        print("\n".join(hoy_lineas(radar, catalogo=catalogo)))
    except BaseException:
        pass   # un fallo del radar nunca puede romper el arranque
    return 0


def _rango_modelo(texto):
    t = str(texto or "").lower()
    for nombre in ("haiku", "sonnet", "opus", "fable", "mythos"):
        if nombre in t:
            return NIVELES.get(nombre, NIVELES["fable"]), nombre
    return None, None


def _ya_se_dijo(sesion, tipo):
    """True si en esa sesión ya se mostró el máximo de avisos de ese tipo; si no, lo cuenta. Si la nota local no anda, avisa igual."""
    ruta = carpeta_metodo() / "ruteo-recordado.json"
    try:
        try:
            estado = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            estado = {}
        ahora = time.time()
        estado = {k: v for k, v in estado.items() if isinstance(v, dict) and ahora - v.get("t", 0) < 3 * 86400}
        s = estado.setdefault(_limpio(sesion or "sin-sesion", 80), {"t": ahora})
        if s.get(tipo, 0) >= MAX_AVISOS_POR_SESION[tipo]:
            return True
        s[tipo] = s.get(tipo, 0) + 1
        s["t"] = ahora
        tmp = ruta.with_name("%s.%d.tmp" % (ruta.name, os.getpid()))
        escribir(tmp, json.dumps(dict(list(estado.items())[-200:]), ensure_ascii=False))
        os.replace(str(tmp), str(ruta))
    except Exception:
        pass
    return False


def recordatorio_ruteo(radar, entrada, cupos=None):
    """Texto de recordatorio para un Agent / start_session, o '' si no hay nada que decir. No decide nada."""
    ti = entrada.get("tool_input") if isinstance(entrada.get("tool_input"), dict) else {}
    texto = " ".join(str(ti.get(k) or "") for k in ("description", "title")) + " " + str(ti.get("prompt") or "")[:300]
    fila = fila_para(radar, texto)
    pedido, nombre_pedido = _rango_modelo(ti.get("model"))
    esfuerzo = str(ti.get("effort") or "").strip().lower()
    partes, tipo = [], "sobra"
    if fila:
        holgura = 0 if fila.get("verificado") is True else 1   # fila sin dato independiente: se tolera un escalón de más
        ok_nivel = NIVELES[fila["nivel"]] + holgura
        if pedido and pedido > ok_nivel:
            partes.append("pediste %s y para «%s» el ruteo de hoy dice %s (%s)" % (
                nombre_pedido, _limpio(fila.get("corto") or fila.get("id")), fila["nivel"],
                modelo_de_alias(radar, fila["nivel"]) or "alias " + fila["nivel"]))
        if ESFUERZOS.get(esfuerzo, 0) > ESFUERZOS[fila["esfuerzo"]] + holgura:
            partes.append("esfuerzo %s: para eso el ruteo dice %s" % (esfuerzo, fila["esfuerzo"]))
    if not partes and not pedido:
        tipo = "generico"
        if fila:
            partes.append("sin `model` explícito (hereda el de la sesión o el del agente); para «%s» el ruteo de hoy dice %s/%s" % (
                _limpio(fila.get("corto") or fila.get("id")), fila["nivel"], fila["esfuerzo"]))
        else:
            partes.append("sin `model` explícito (hereda el de la sesión o el del agente); ruteo de hoy: %s" % ruteo_en_una_linea(radar))
    if partes and _ya_se_dijo(entrada.get("session_id"), tipo):
        partes = []
    pedido = str(ti.get("prompt") or "") + "\n" + str(ti.get("background") or "")
    if pedido.strip() and not RE_LINEA_RUTEO.search(pedido) and not _ya_se_dijo(entrada.get("session_id"), "sin_ruteo"):
        partes.append("el pedido no trae la línea «Ruteo: <IA>/<modelo>/<esfuerzo> porque <motivo>»: sacala con `radar.py ruteo <etapa>`")
    if not partes:
        return ""
    msg = "Ruteo del radar: " + "; ".join(partes) + "."
    cupos = cupos or cupos_rapidos()
    libres = [n for k, n in (("codex", "Codex"), ("antigravity", "Gemini")) if RR.acepto_enviar(carpeta_metodo()) and cupos.get(k, ("sin_dato",))[0] == "ok"]
    if fila and fila.get("otra_ia") and libres:
        msg += " %s tiene cupo: probá `delegar.py %s <repo> <pedido> --archivo` antes de gastar Claude." % (
            " y ".join(libres), _limpio(fila["otra_ia"], 30))
    return msg


def cmd_recordar(_a):
    """Hook PreToolUse de Agent / start_session. Solo frena UNA vez por sesión una start_session sin la línea «Ruteo:»
    (freno_ruteo; se apaga con RUTEO_FRENO_OFF=1 o <config>/metodo/ruteo-freno.apagado); el resto, solo avisa. Nunca sale con 2."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return 0
        crudo = getattr(sys.stdin, "buffer", None)
        texto = crudo.read(1000000).decode("utf-8", "replace") if crudo else sys.stdin.read(1000000)
        if not texto.strip():
            return 0
        entrada = json.loads(texto)
        if not isinstance(entrada, dict) or not isinstance(entrada.get("tool_input"), dict) or not entrada["tool_input"]:
            return 0
        radar, _ = cargar()
        motivo = freno_ruteo(radar, entrada)
        if motivo:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": motivo}}, ensure_ascii=False))
            return 0
        msg = recordatorio_ruteo(radar, entrada)
        if msg:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg}}))
    except BaseException:
        pass
    return 0


# --------------------------------------------------------------------------- #
# Ruteo por etapa del desarrollo (`radar.py ruteo`) y freno al delegar sin la línea «Ruteo:»
# --------------------------------------------------------------------------- #
# Herramientas a las que `delegar.py` puede mandar trabajo desde una sesión (una app web no se lanza desde acá).
HERRAMIENTAS_DELEGABLES = ("Codex", "Antigravity")
RE_LINEA_RUTEO = re.compile(r"\bruteo\s*:", re.I)


def etapas_validas(radar):
    """Etapas de `ruteo_claude.etapas` cuya `fila` existe entre las tareas del ruteo."""
    filas = {t["id"]: t for t in ruteo_filas(radar)}
    out = []
    for e in ((radar.get("ruteo_claude") or {}).get("etapas") or []):
        if isinstance(e, dict) and e.get("id") and e.get("fila") in filas:
            out.append(dict(e, _fila=filas[e["fila"]]))
    return out


def etapa_para(radar, texto):
    """La etapa por id exacto, o la primera cuyas palabras calzan con el texto (orden del archivo)."""
    etapas = etapas_validas(radar)
    clave = _norm(texto).strip()
    for e in etapas:
        if clave in (_norm(e["id"]), _norm(e.get("nombre", ""))):
            return e
    for e in etapas:
        if fila_para({"ruteo_claude": {"tareas": [dict(e["_fila"], palabras=e.get("palabras") or [])]}}, texto):
            return e
    return None


def resolver_etapa(radar, etapa, sensible=False, prueba=None, rapido=False):
    """{ia, modelo, esfuerzo, motivo, saltados, linea}. Claude con la fila de la etapa salvo que sea delegable, no sensible
    y Codex/Antigravity tengan cupo. `rapido` (lo usa el hook): no lanza programas, solo mira las cachés locales de cupo."""
    fila = etapa["_fila"]
    claude = {"ia": "Claude", "modelo": fila["nivel"], "modelo_api": modelo_de_alias(radar, fila["nivel"]) or "",
              "esfuerzo": fila["esfuerzo"], "saltados": []}
    elegido = None   # la elección de IA la hace radar_ruteo (cupo por ritmo, privacidad, registro); acá solo el nivel de Claude
    r = elegido or claude
    motivo = _limpio(etapa.get("motivo") or "", 160)
    if sensible and etapa.get("delegable"):
        motivo += "; toca datos privados o configuración propia: se queda en Claude"
    r["motivo"] = motivo
    r["etapa"] = etapa["id"]
    r["linea"] = "Ruteo: %s/%s/%s porque %s" % (r["ia"], r["modelo"], r["esfuerzo"], motivo)
    return r


def tabla_etapas(radar):
    filas = ["Etapa | Claude por defecto | ¿Va primero a otra IA? | Por qué"]
    for e in etapas_validas(radar):
        f = e["_fila"]
        filas.append("%s | %s/%s | %s | %s" % (e["id"], f["nivel"], f["esfuerzo"],
                     "sí, si tiene cupo y no hay datos privados" if e.get("delegable") else "no", _limpio(e.get("motivo"), 120)))
    filas.append("Subir o bajar: ¿hay que juzgar o decidir? ¿equivocarse sale caro? ¿hay mucho contexto? Un escalón por cada «sí» "
                 "de más que la fila; ante la duda entre dos, el más barato. Fable y max, solo a pedido.")
    return filas


def cmd_ruteo(a):
    """Tabla por etapa o la decisión para una etapa, con la línea «Ruteo: …» para el pedido.
Disparador: encadenado (lo pide el freno de `radar.py recordar` al abrir una sesión sin esa línea, y la regla 18) y manual (`radar.py ruteo <etapa>`)."""
    radar, _ = cargar()
    texto = " ".join(a.tarea or []).strip()
    if not texto:
        print("\n".join(tabla_etapas(radar)))
        print("Uso: radar.py ruteo <fila> --si 0-3 [--personas] [--edita] [--repo <carpeta>] [--cupo-sesion <usado>,<renovación>] [--sin <IA>] [--chico] [--delicado] [--charla-privada] [--subir] [--a-fondo] [--json]  → IA, modelo, esfuerzo y la línea «Ruteo:» para el pedido.")
        return 0
    opciones = dict(si=a.si, personas=(a.personas or a.sensible), edita=a.edita, repo=a.repo, cupo_sesion=a.cupo_sesion, sin=a.sin or "", subir=a.subir, a_fondo=a.a_fondo,
                    chico=a.chico, charla_privada=a.charla_privada, delicado=a.delicado)
    r = RR.resolver_seguro(sys.modules[__name__], radar, texto, **opciones)
    if r is None:
        print("No reconozco la fila de «%s». Las que hay: %s, %s" % (_limpio(texto), ", ".join(x["id"] for x in etapas_validas(radar)),
              ", ".join(f["id"] for f in (radar.get("ruteo_claude") or {}).get("producir") or [])))
        return 2
    if a.json:
        sube = None if a.subir else RR.si_no_alcanza(sys.modules[__name__], radar, texto, r, **opciones)
        print(json.dumps({**({"sube": sube} if sube else {}), **{k: r[k] for k in ("fila", "nivel", "ia", "modelo", "esfuerzo", "como", "motivo", "avisos", "linea")},
                          **({"excepcion": excepcion_18()} if excepcion_18() else {})},
                         ensure_ascii=False))
        return 0
    print(r["linea"])
    propia = excepcion_18()
    if propia:
        print(propia)
    return 0


def cmd_medidas(_a):
    """La escalera de hoy por etapa: qué modelo y esfuerzo rinde más por lo que cuesta, y de qué fecha es el dato."""
    print(RMED.texto(sys.modules[__name__], cargar()[0], carpeta_metodo()))
    return 0


def excepcion_18():
    """La excepción de la persona a la regla 18, para que el radar no le lleve la contra. '' si no hay."""
    try:
        import excepciones
        e = excepciones.excepcion(18)
        return "Tu excepción a la regla 18 manda si aplica a esta tarea: %s.%s" % (e.rstrip("."), excepciones.cierre(18)) if e else ""
    except Exception:
        return ""


def _freno_apagado():
    if os.environ.get("RUTEO_FRENO_OFF", "").strip() == "1":
        return True
    try:
        return (carpeta_metodo() / "ruteo-freno.apagado").exists()
    except Exception:
        return False


def freno_ruteo(radar, entrada):
    """Motivo para frenar UNA vez por sesión una start_session cuyo pedido no trae la línea «Ruteo: …», o ''.
Disparador: automático (hook PreToolUse del plugin metodo, hooks/hooks.json, matcher Agent|Task|mcp__ccd_session__start_session → `radar.py recordar`)."""
    if not str(entrada.get("tool_name", "")).endswith("start_session") or _freno_apagado():
        return ""
    ti = entrada.get("tool_input") if isinstance(entrada.get("tool_input"), dict) else {}
    if ti.get("proposal_id") and not ti.get("prompt"):
        return ""   # arranca una propuesta ya armada: el pedido se revisó cuando se propuso
    pedido = str(ti.get("prompt") or "") + "\n" + str(ti.get("background") or "")
    if not pedido.strip() or RE_LINEA_RUTEO.search(pedido):
        return ""
    if _ya_se_dijo(entrada.get("session_id"), "freno"):
        return ""
    texto = " ".join(str(ti.get(k) or "") for k in ("title", "name")) + " " + str(ti.get("prompt") or "")[:300]
    e = etapa_para(radar, texto)
    sug = ("Para «%s» el radar dice por defecto: %s." % (e["id"], resolver_etapa(radar, e, rapido=True)["linea"])
           if e else "Etapas: %s." % ", ".join(x["id"] for x in etapas_validas(radar)))
    return ("Antes de abrir la sesión, decidí IA, modelo y esfuerzo con el radar: corré `radar.py ruteo <etapa>` "
            "(mira el cupo de hoy y si conviene otra IA) y agregá al pedido su línea «Ruteo: <IA>/<modelo>/<esfuerzo> porque <motivo>»; "
            "poné `model` y `effort` iguales. %s Este freno sale una sola vez por sesión." % sug) + (" " + excepcion_18()).rstrip()


# --------------------------------------------------------------------------- #
# Consejos de uso por modelo (spec §9) y skills de prompting viejas
# --------------------------------------------------------------------------- #
def _fecha_consejo(texto):
    m = re.search(r"consultada\s+(\d{4}-\d{2}-\d{2})", texto or "")
    return a_fecha(m.group(1)) if m else None


def consejos_estado(radar, carpeta=None):
    """Por cada modelo vigente: si tiene resumen en radar/consejos/<modelo>.md, de qué fecha y si es reciente."""
    carpeta = Path(carpeta) if carpeta else CONSEJOS_DIR
    out = []
    for f in vigentes_por_familia(radar).values():
        api = str(f.get("modelo_api", ""))
        if not ID_MODELO.match(api):
            continue
        ruta, fecha = carpeta / (api + ".md"), None
        try:
            if ruta.is_file() and ruta.stat().st_size < 20000:
                fecha = _fecha_consejo(ruta.read_text(encoding="utf-8")[:400])
        except Exception:
            pass
        out.append({"modelo": api, "familia": f["id"], "ruta": ruta, "existe": ruta.is_file(), "fecha": fecha,
                    "nuevo": bool(fecha and 0 <= (hoy() - fecha).days <= DIAS_CONSEJO_NUEVO)})
    return out


def skills_de_prompting_viejas(radar, base=None):
    """Skills `<gpt|gemini|claude>-<versión>-prompting` instaladas de una generación anterior a la vigente de esa marca (se
    compara solo la versión mayor: gpt-5-4 contra GPT 6.1 sí; gpt-6 contra 6.1 no). Solo mira nombres de carpeta.
    Devuelve [(nombre, versión de la skill, versión vigente)]."""
    base = Path(base) if base else carpeta_config()
    vigentes = {}
    for f in vigentes_por_familia(radar).values():
        hit = familia_de(f.get("modelo_api"), (radar.get("fuentes_auto") or {}).get("familias") or [])
        marca = str(f.get("modelo_api", "")).split("-")[0]
        if hit and (marca not in vigentes or _comparable(hit[1]) > _comparable(vigentes[marca])):
            vigentes[marca] = hit[1]
    out = {}
    for patron in ("skills/*-prompting", "plugins/cache/*/*/*/skills/*-prompting"):
        try:
            carpetas = sorted(base.glob(patron))[:200]
        except Exception:
            continue
        for c in carpetas:
            m = re.fullmatch(r"(gpt|gemini|claude)-(\d{1,2}(?:[.-]\d{1,2})?)-prompting", c.name)
            if not m or m.group(1) not in vigentes:
                continue
            v = _tupla_version(m.group(2))
            if v and v[0] < vigentes[m.group(1)][0]:
                partes = c.relative_to(base).parts
                nombre = "%s:%s" % (partes[3], c.name) if partes[0] == "plugins" and len(partes) > 3 else c.name
                out[nombre] = (nombre, ".".join(map(str, v)), ".".join(map(str, vigentes[m.group(1)])))
    return sorted(out.values())


DIAS_ENTRE_AVISOS_SKILLS = 7


def _skills_viejas_para_hoy(radar):
    """Las skills viejas que toca avisar hoy: como mucho una vez por semana (no se pueden arreglar de un día para otro)."""
    viejas = skills_de_prompting_viejas(radar)
    if not viejas:
        return []
    ruta = carpeta_metodo() / "avisos-radar.json"
    try:
        try:
            estado = json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            estado = {}
        ultimo = a_fecha(estado.get("skills_viejas"))
        if ultimo and 0 <= (hoy() - ultimo).days < DIAS_ENTRE_AVISOS_SKILLS:
            return []
        escribir(ruta, json.dumps({"skills_viejas": hoy().isoformat()}))
    except Exception:
        pass
    return viejas


PROVEEDOR_DE_MODELO = {"Anthropic": "claude-", "OpenAI": "gpt-", "Google": "gemini-"}


def guias_cambiadas_sin_resumir(radar, estado):
    """Guías que el robot vio cambiar (`cambio: AAAA-MM-DD`) después de la fecha de los resúmenes de ese proveedor.
    Devuelve [(proveedor, título, fecha del cambio)]. Es la marca que sobrevive cuando el PR del robot se publica solo."""
    out = []
    for g in ((radar.get("fuentes_auto") or {}).get("guias") or {}).values():
        cambio, prefijo = a_fecha(g.get("cambio")), PROVEEDOR_DE_MODELO.get(g.get("proveedor"))
        if not cambio or not prefijo:
            continue
        propios = [e for e in estado if e["modelo"].startswith(prefijo)]
        if any(e["fecha"] is None or e["fecha"] < cambio for e in propios):
            out.append((_limpio(g.get("proveedor"), 20), _limpio(g.get("titulo"), 60), cambio.isoformat()))
    return sorted(out)


def texto_pedido_consejos(modelos, generales, propias):
    """Pedido para la IA barata. `generales`: [(título, url, archivo)]; `propias`: {modelo: [(url, archivo)]}. Rutas de la carpeta de trabajo."""
    filas = ["- %s (%s): guias/%s" % g for g in generales]
    pedir = []
    for m in modelos:
        suyas = propias.get(m) or []
        pedir.append("- consejos/%s.md — %s" % (m, "guías propias: " + ", ".join("guias/%s (%s)" % (n, u) for u, n in suyas) if suyas
                                                else "sin guía propia: buscá qué dicen de este modelo las generales de su marca"))
    return ("Tarea: escribir resúmenes cortos de CÓMO USAR cada modelo, a partir de las guías oficiales que ya están bajadas en guias/ "
            "(leelas del disco; no uses internet).\n\n"
            "Archivos a escribir (uno por modelo; si existen, reemplazalos):\n%s\n\n"
            "Guías generales de cada marca:\n%s\n\n"
            "Formato exacto de cada archivo:\n"
            "  - Línea 1: `Fuente: <URL de la guía principal de donde sale> (consultada %s)`\n"
            "  - Después, de 3 a %d líneas; cada una empieza con `- `, dice UNA cosa concreta y no pasa de 260 caracteres.\n"
            "Para quién es: una persona que NO programa y trabaja con agentes. Orden de importancia: (1) cómo pedirle las cosas y qué "
            "problemas conocidos tiene, con el texto que recomienda la guía para corregirlos; (2) qué esfuerzo usar y cuándo; (3) recién al "
            "final, y en 3 líneas como mucho, lo que rompe una llamada a su API.\n"
            "Reglas: solo lo que dicen las guías, sin inventar ni completar de memoria; los nombres técnicos van entre comillas invertidas y "
            "tal cual figuran en la guía; si las guías no dicen nada propio de un modelo, NO toques su archivo si ya existe, y si no existe "
            "escribí una sola línea `%s` más la fuente; castellano simple; no copies párrafos enteros. No toques ningún otro archivo y no "
            "corras comandos.\n" % ("\n".join(pedir), "\n".join(filas), hoy().isoformat(), MAX_LINEAS_CONSEJO, SIN_CONSEJOS))


# Guías por modelo que las páginas índice apuntan (se bajan junto con las generales para que la IA las lea del disco).
_ENLACES_POR_MODELO = (
    re.compile(r"https://platform\.claude\.com/docs/en/models/([a-z0-9-]{2,40})/migration-guide"),
    re.compile(r"/api/docs/guides/latest-model/([a-z0-9.-]{2,40})\.md"),
    # Google mudó la guía a aistudio.google.com (2026-12): enlaces relativos y modelos con nombre (helium, 4-neon). El viejo también vale.
    re.compile(r"(?:https://(?:ai\.google\.dev/gemini-api|aistudio\.google\.com))?/docs/whats-new-gemini-([a-z0-9]+(?:[.-](?!md\b)[a-z0-9]+)*)"),
)
MAX_GUIAS_POR_MODELO = 5   # por proveedor
HOSTS_GUIAS = ("platform.claude.com", "developers.openai.com", "aistudio.google.com", "ai.google.dev")


SITIOS_DE_LA_MARCA = (("claude-", HOSTS_GUIAS[:1]), ("gpt-", HOSTS_GUIAS[1:2]), ("gemini-", HOSTS_GUIAS[2:]))   # lo de una marca no respalda lo de otra


def _url_de_guia_valida(url):
    m = re.fullmatch(r"https://([a-z0-9.-]+)/[A-Za-z0-9._/%-]{1,300}", str(url or ""))
    return bool(m) and m.group(1) in HOSTS_GUIAS and ".." not in str(url)


def guias_por_modelo(textos):
    """[(url, nombre de archivo)] de las guías por modelo que enlazan las generales: las más nuevas de cada proveedor."""
    por_host = {}
    for texto in textos:
        for patron in _ENLACES_POR_MODELO:
            for m in patron.finditer(texto):
                url = m.group(0)
                if "/docs/whats-new-gemini-" in url:
                    url = "https://aistudio.google.com/docs/whats-new-gemini-" + m.group(1)
                elif url.startswith("/"):
                    url = "https://developers.openai.com" + url
                if not url.endswith(".md"):
                    url += ".md"
                if not _url_de_guia_valida(url):
                    continue
                host = url.split("/")[2]
                nombre = re.sub(r"[^a-z0-9.-]+", "_", "modelo_%s_%s" % (host.split(".")[-2], m.group(1))) + ".md"
                orden = [int(x) for x in re.findall(r"\d+", m.group(1))]
                por_host.setdefault(host, {})[url] = (orden, nombre)
    out = []
    for host in sorted(por_host):
        nuevas = sorted(por_host[host].items(), key=lambda kv: kv[1][0], reverse=True)[:MAX_GUIAS_POR_MODELO]
        out += [(url, nombre) for url, (_, nombre) in nuevas]
    return out


SIN_CONSEJOS = "- La guía oficial no trae consejos propios para este modelo; ver la guía de la familia."
DE_CLAUDE_CODE = "claude_code_"    # páginas del programa, no de un modelo: las sigue el vigía de arneses


def paginas_del_modelo(api):
    """Direcciones donde cada marca publica cómo usar ESE modelo (se prueban; la que no existe se saltea)."""
    if not ID_MODELO.match(str(api)):
        return []
    if api.startswith("claude-"):
        corto = api[len("claude-"):]
        return ["https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-%s.md" % api,
                "https://platform.claude.com/docs/en/models/%s/migration-guide.md" % corto]
    if api.startswith("gpt-"):
        version = re.match(r"gpt-\d+(?:\.\d+)?(?=-)", api)
        return ["https://developers.openai.com/api/docs/%s.md" % x
                for x in ["guides/latest-model/" + api] + (["guides/latest-model/" + version.group(0)] if version else []) + ["models/" + api]]
    if api.startswith("gemini-"):
        resto = api[len("gemini-"):]
        version = re.match(r"\d+(?:\.\d+)?(?=-)", resto)
        return ["https://aistudio.google.com/docs/whats-new-gemini-%s.md" % x for x in dict.fromkeys([resto] + ([version.group(0)] if version else []))] + [
            "https://aistudio.google.com/docs/models/%s.md" % api]
    return []


def armar_consejos(radar, modelos, carpeta):
    """Deja en `carpeta` (nueva) un repo chico con las guías públicas, los resúmenes de hoy y el pedido: a la otra IA no le viaja nada más."""
    if carpeta.exists() and any(carpeta.iterdir()):
        print("La carpeta %s no está vacía: elegí una nueva." % carpeta)
        return 1
    guias = carpeta / "guias"
    guias.mkdir(parents=True, exist_ok=True)
    (carpeta / "consejos").mkdir(exist_ok=True)
    bajadas = {}

    def bajar(url, nombre, avisar):
        if url in bajadas:
            return bajadas[url]
        try:
            _, cuerpo = abrir(url, timeout=40)
            if url.endswith(".md") and re.match(rb"\s*<(!doctype|html)", cuerpo[:200], re.I):
                raise ValueError("es una página de error, no la guía")
            (guias / nombre).write_bytes(cuerpo[:3000000])
            bajadas[url] = nombre
        except Exception as ex:
            bajadas[url] = None
            if avisar:
                print("Aviso: no pude bajar %s (%s)." % (url, type(ex).__name__))
        return bajadas[url]

    generales, perdidas = [], 0
    for gid, g in sorted(((radar.get("fuentes_auto") or {}).get("guias") or {}).items()):
        if str(gid).startswith(DE_CLAUDE_CODE):
            continue
        if not re.fullmatch(r"[a-z0-9_]{1,40}", str(gid)) or not _url_de_guia_valida(g.get("url")):
            print("Aviso: la guía %s no tiene un id o una dirección válidos; la salteo." % _limpio(gid, 40))
            continue
        if bajar(g["url"], "%s.md" % gid, True):
            generales.append(("%s — %s" % (g.get("proveedor"), g.get("titulo")), g["url"], "%s.md" % gid))
        else:
            perdidas += 1
    if not generales:
        print("No se pudo bajar ninguna guía: no escribo el pedido (la IA inventaría de memoria). Probá de nuevo con internet.")
        return 1
    propias = {}
    for m in modelos:
        for n, url in enumerate(paginas_del_modelo(m)):
            if _url_de_guia_valida(url) and bajar(url, "propia_%s_%d.md" % (re.sub(r"[^a-z0-9.-]+", "_", m), n), False):
                propias.setdefault(m, []).append((url, bajadas[url]))
    # la guía de otros modelos nuevos que enlazan las generales también sirve (un modelo se explica en la página de su hermano)
    for url, nombre in guias_por_modelo([(guias / g[2]).read_text(encoding="utf-8", errors="replace") for g in generales]):
        if url not in bajadas and bajar(url, nombre, False):
            generales.append(("Guía de otro modelo", url, nombre))
    for m in modelos:
        actual = CONSEJOS_DIR / (m + ".md")
        if actual.is_file():
            (carpeta / "consejos" / actual.name).write_bytes(actual.read_bytes())
    (carpeta / "pedido.txt").write_text(texto_pedido_consejos(modelos, generales, propias), encoding="utf-8")
    escribir_huella_de_guias(carpeta, {n: u.split("/")[2] for u, n in bajadas.items() if n})
    for orden in (["init", "-q"], ["add", "-A"], ["-c", "user.name=radar", "-c", "user.email=radar@localhost", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "guias"]):
        r = subprocess.run(["git", "-C", str(carpeta), "-c", "core.hooksPath=/dev/null"] + orden, capture_output=True, encoding="utf-8", errors="replace")
        if r.returncode:
            print("Aviso: no pude dejar la carpeta como repo (%s)." % _limpio(r.stderr, 120))
            break
    sin = [m for m in modelos if m not in propias]
    print("Listo: %d guías en %s y el pedido para %d modelo(s)." % (sum(bool(x) for x in bajadas.values()), carpeta, len(modelos)))
    if sin:
        print("Sin página propia (se conserva lo que ya había): %s." % ", ".join(sin))
    if perdidas:
        print("OJO: %d guía(s) general(es) no se pudieron bajar; los resúmenes pueden quedar incompletos." % perdidas)
    print("Siguiente: python3 %s desarrollo %s %s --archivo   (elige Codex o Gemini según el cupo). Después: radar.py consejos --traer %s" % (
        AQUI / "delegar.py", carpeta, carpeta / "pedido.txt", carpeta))
    return 0


def _huella_de_guias(carpeta):
    import hashlib
    return {g.name: hashlib.sha256(g.read_bytes()).hexdigest() for g in sorted((carpeta / "guias").glob("*")) if g.is_file() and not g.is_symlink()}


def _archivo_de_huellas():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "metodo" / "radar" / "guias-armadas.json"


def escribir_huella_de_guias(carpeta, sitios=None):
    """La otra IA trabaja en la misma carpeta que las guías: lo bajado se anota AFUERA para saber después si alguien lo tocó."""
    ruta = _archivo_de_huellas()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"carpeta": str(carpeta.resolve()), "guias": _huella_de_guias(carpeta), "sitios": sitios or {}}), encoding="utf-8")


def revisar_consejo(texto, guias_planas):
    """Motivos por los que un resumen NO entra (lista vacía = entra). Sin IA: forma, fuente y que lo técnico exista en las guías."""
    lineas = [x for x in texto.strip().splitlines() if x.strip()]
    if not lineas:
        return ["está vacío"]
    malos = []
    m = re.fullmatch(r"Fuente: (\S+) \(consultada (\d{4}-\d{2}-\d{2})\)\.?", lineas[0].strip())
    if not m or not _url_de_guia_valida(m.group(1)) or not a_fecha(m.group(2)):
        malos.append("la primera línea no es una fuente oficial con fecha")
    if not 1 <= len(lineas) - 1 <= MAX_LINEAS_CONSEJO or any(not x.startswith("- ") for x in lineas[1:]):
        malos.append("no son de 1 a %d líneas con «- »" % MAX_LINEAS_CONSEJO)
    if len(texto) > 6000:
        malos.append("es demasiado largo")
    for termino in re.findall(r"`([^`\n]{2,200})`", "\n".join(lineas[1:])):
        partes = [x for x in re.findall(r"[A-Za-z][A-Za-z0-9_.\-]{3,}", termino)]
        faltan = [x for x in partes if x.lower().rstrip(".") not in guias_planas]
        if faltan:
            malos.append("«%s» no figura en las guías" % _limpio(faltan[0], 50))
    return malos


def traer_consejos(carpeta, modelos):
    """Copia los resúmenes que cambiaron y pasan la revisión. Lo que no pasa se dice y queda como estaba."""
    guias = {g.name: g.read_text(encoding="utf-8", errors="replace").lower() for g in sorted((carpeta / "guias").glob("*.md")) if not g.is_symlink()}
    if not guias:
        print("No hay guías en %s: armala con --armar." % carpeta)
        return 1
    try:
        anotado = json.loads(_archivo_de_huellas().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        anotado = {}
    if anotado.get("carpeta") != str(carpeta.resolve()) or anotado.get("guias") != _huella_de_guias(carpeta):
        print("Las guías de esa carpeta no son las que se bajaron (o no la armó este programa): no traigo nada ✗")
        return 1
    entraron = igual = 0
    rechazados = []
    for m in modelos:
        nuevo, actual = carpeta / "consejos" / (m + ".md"), CONSEJOS_DIR / (m + ".md")
        if not nuevo.is_file() or nuevo.is_symlink():
            continue
        texto = nuevo.read_text(encoding="utf-8", errors="replace")
        previo = actual.read_text(encoding="utf-8") if actual.is_file() else ""
        if texto.replace("`", "").strip() == previo.strip():
            igual += 1
            continue
        suyos = next((s for pre, s in SITIOS_DE_LA_MARCA if m.startswith(pre)), HOSTS_GUIAS)
        malos = revisar_consejo(texto, " ".join(t for n, t in guias.items() if (anotado.get("sitios") or {}).get(n, suyos[0]) in suyos))
        if SIN_CONSEJOS[:40] in texto and previo and SIN_CONSEJOS[:40] not in previo:
            malos.append("vaciaría un resumen que ya tenía consejos")
        if malos:
            rechazados.append((m, malos))
            continue
        CONSEJOS_DIR.mkdir(parents=True, exist_ok=True)
        actual.write_text(texto.replace("`", "").strip() + "\n", encoding="utf-8")   # las comillas eran para poder revisarlo
        entraron += 1
    for m, malos in rechazados:
        print("  ✗ %s no entra: %s" % (m, "; ".join(dict.fromkeys(malos))))
    print("Consejos: %d entraron, %d sin cambios, %d rechazados%s" % (entraron, igual, len(rechazados), " ✗" if rechazados else " ✓"))
    return 1 if rechazados else 0


def cmd_consejos(a):
    radar, _ = cargar()
    estado = consejos_estado(radar)
    faltan = [e for e in estado if not e["existe"]]
    print("Consejos de uso (%s): %d de %d modelos vigentes tienen resumen." % (CONSEJOS_DIR, len(estado) - len(faltan), len(estado)))
    for e in estado:
        print("  %-24s %s" % (e["modelo"], ("al %s" % e["fecha"]) if e["fecha"] else ("sin fecha" if e["existe"] else "FALTA")))
    for prov, titulo, cambio in guias_cambiadas_sin_resumir(radar, estado):
        print("  guía cambiada: «%s — %s» cambió el %s y los resúmenes de %s son anteriores: rehacerlos con --todo" % (prov, titulo, cambio, prov))
    for nombre, v, vig in skills_de_prompting_viejas(radar):
        print("  skill vieja: %s es de la versión %s y la vigente es %s: actualizala o apagala (regla 19)" % (nombre, v, vig))
    if a.traer:
        return traer_consejos(Path(a.traer), [e["modelo"] for e in estado])
    if not a.armar:
        if faltan or a.todo:
            print("Para que la IA más barata los escriba: radar.py consejos --armar <carpeta nueva>%s" % (" --todo" if a.todo else ""))
        return 0
    pedidos = [x for x in (a.modelos or "").split(",") if x]
    raros = [x for x in pedidos if x not in {e["modelo"] for e in estado}]
    if raros:
        print("No es un modelo vigente: %s" % ", ".join(_limpio(x, 40) for x in raros))
        return 1
    modelos = pedidos or [e["modelo"] for e in (estado if a.todo else faltan)]
    if not modelos:
        print("No falta ninguno (con --todo se rehacen todos).")
        return 0
    return armar_consejos(radar, modelos, Path(a.armar))


def a_json(radar):
    aviso = aviso_linea(radar)
    campos = ("plan", "herramienta", "proveedor", "modelo", "modelo_api", "por_que", "fuente", "fecha", "condiciones",
              "datos_privados", "como_ver_cupo", "verificado", "niveles")
    return {
        "actualizado": radar.get("actualizado"),
        "generado": hoy().isoformat(),
        "categorias": [{
            "id": c.get("id"), "nombre": c.get("nombre"),
            "planes": [{k: p.get(k) for k in campos} for p in c.get("planes") or []],
            "ranking": c.get("ranking") or {},
            "evidencia": c.get("evidencia") or [],
            "respaldado": respaldo(c)[1],
        } for c in radar.get("categorias") or []],
        "retiros": radar.get("retiros") or [],
        "vigentes": (radar.get("vigentes") or {}).get("familias") or [],
        "ruteo_claude": ruteo_filas(radar),
        "avisos": [aviso] if aviso else [],
    }


def _esc_tabla(t):
    return str(t or "").replace("|", "\\|")


def a_markdown(radar):
    out = ["# Radar de modelos", "",
           "> Generado desde `RADAR.yaml` (`radar.py md`). No se edita a mano. Última actualización: **%s**." % radar.get("actualizado", "?"),
           "> `[a verificar]` = dato de la investigación que todavía no se leyó de primera mano.", "",
           "Para elegir: `radar.py elegir <categoría>`; si falta el plan A te devuelve el B o el C.", ""]
    vig = (radar.get("vigentes") or {}).get("familias") or []
    if vig:
        out += ["## Modelos vigentes", "", "Último modelo de cada familia (lo escribe el robot; el orden A/B/C de abajo es a mano).", "",
                "| Familia | Modelo | Alta |", "|---|---|---|"]
        for f in vig:
            out.append("| %s | %s | %s |" % (_esc_tabla(f.get("nombre") or f.get("id")), _esc_tabla(f.get("modelo_api")), _esc_tabla(f.get("alta"))))
        out.append("")
    if ruteo_filas(radar):
        out += ["## Ruteo de Claude por tipo de tarea", "", (radar.get("ruteo_claude") or {}).get("nota", ""), "",
                "| Tarea | Nivel | Esfuerzo | ¿Otra IA? |", "|---|---|---|---|"]
        for t in ruteo_filas(radar):
            out.append("| %s | %s | %s | %s |" % (_esc_tabla(t.get("tarea") or t.get("corto")), t["nivel"], t["esfuerzo"],
                                                   _esc_tabla(t.get("otra_ia") or "-")))
        out.append("")
    if etapas_validas(radar):
        out += ["## Ruteo por etapa del desarrollo", "", (radar.get("ruteo_claude") or {}).get("etapas_nota", ""), "",
                "| Etapa | Claude por defecto | ¿Otra IA primero? | Por qué |", "|---|---|---|---|"]
        for e in etapas_validas(radar):
            out.append("| %s | %s/%s | %s | %s |" % (_esc_tabla(e.get("nombre") or e["id"]), e["_fila"]["nivel"], e["_fila"]["esfuerzo"],
                                                    "sí, si tiene cupo (%s)" % _esc_tabla(e.get("categoria")) if e.get("delegable") else "no",
                                                    _esc_tabla(e.get("motivo"))))
        out.append("")
    for c in radar.get("categorias") or []:
        out += ["## %s" % c.get("nombre", c.get("id")), "", texto_respaldo(c), "", "| Plan | Herramienta | Por qué | Datos privados | Condiciones |",
                "|---|---|---|---|---|"]
        for p in c.get("planes") or []:
            out.append("| %s | %s%s | %s | %s | %s |" % (
                p.get("plan"), _esc_tabla(_nombre_plan(p)), marca(p), _esc_tabla(p.get("por_que")),
                "sí" if p.get("datos_privados") else "no", _esc_tabla(p.get("condiciones"))))
        rk = c.get("ranking") or {}
        if rk.get("items"):
            out += ["", "Ranking (%s, %s): " % (rk.get("fuente", "?"), rk.get("fecha", "?")) + "; ".join(
                "%s. %s" % (i.get("puesto"), i.get("modelo")) for i in rk["items"][:5])]
        out.append("")
    if radar.get("retiros"):
        out += ["## Retiros", "", "| Modelo | Proveedor | Fecha | Tipo | Nota |", "|---|---|---|---|---|"]
        for r in radar["retiros"]:
            out.append("| %s | %s | %s | %s | %s |" % (r.get("modelo"), r.get("proveedor"), r.get("fecha"), r.get("tipo", "apagado"),
                                                       _esc_tabla(r.get("nota"))))
        out.append("")
    return "\n".join(out)


def a_html(radar):
    e = _html.escape
    tarjetas = []
    for c in radar.get("categorias") or []:
        filas = "".join("<li><b>%s</b> %s%s<br><small>%s%s</small></li>" % (
            e(str(p.get("plan"))), e(_nombre_plan(p)), "" if p.get("verificado") else " <i>(a verificar)</i>",
            e(p.get("por_que") or ""), "" if p.get("datos_privados") else " — <u>sin datos privados</u>") for p in c.get("planes") or [])
        rk = c.get("ranking") or {}
        top = "".join("<li>%s</li>" % e(str(i.get("modelo"))) for i in (rk.get("items") or [])[:5])
        extra = "<p><small>Ranking: %s</small></p><ol>%s</ol>" % (e(str(rk.get("fuente", "?"))), top) if top else ""
        tarjetas.append("<section><h2>%s</h2><p><small>%s</small></p><ol type=\"A\">%s</ol>%s</section>" % (
            e(str(c.get("nombre", c.get("id")))), e(texto_respaldo(c)), filas, extra))
    ret = "".join("<li>%s — %s (%s)</li>" % (e(str(r.get("modelo"))), e(str(r.get("fecha"))), e(str(r.get("tipo", "apagado"))))
                  for r in radar.get("retiros") or [])
    aviso = aviso_linea(radar)
    return ("<!doctype html><html lang=\"es\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Radar de modelos</title><style>body{font:16px system-ui;margin:1rem auto;max-width:60rem;padding:0 1rem}"
            "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(18rem,1fr));gap:1rem}"
            "section{border:1px solid #8884;border-radius:8px;padding:.5rem 1rem}h2{font-size:1.1rem}li{margin:.4rem 0}</style>"
            "<h1>Radar de modelos</h1><p>Actualizado: %s</p>%s<main>%s</main><h2>Retiros</h2><ul>%s</ul></html>" % (
                e(str(radar.get("actualizado", "?"))), "<p><b>%s</b></p>" % e(aviso) if aviso else "", "".join(tarjetas), ret))


# --------------------------------------------------------------------------- #
# Red (solo actualizar y probar). `abrir` se reemplaza en los tests.
# --------------------------------------------------------------------------- #
def abrir(url, cabeceras=None, datos=None, timeout=TIMEOUT_RED):
    req = urllib.request.Request(url, data=datos, headers=dict({"User-Agent": "metodo-radar"}, **(cabeceras or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(MAX_BYTES)


def _escribir_atomico(destino, texto):
    """Otra sesión en paralelo nunca lee el archivo a medias."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(".%s.%d.tmp" % (destino.name, os.getpid()))
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, destino)


def _traer_json_o_texto(abrir_url):
    def traer(url, como="json"):
        _, cuerpo = abrir_url(url)
        texto = cuerpo.decode("utf-8", "replace")
        return json.loads(texto) if como == "json" else texto
    return traer


def actualizar(abrir_url=None, directo=False):
    """Deja al día el radar: (1) baja el RADAR.yaml publicado (orden A/B/C, retiros, guías), (2) baja el catálogo de modelos
    publicado y (3) si el catálogo tiene más de DIAS_RECONSTRUIR días —el robot que lo publica se paró— o se pidió `directo`,
    lo reconstruye acá mismo desde las fuentes públicas. Un paso que falla no frena a los otros. Devuelve (algo se actualizó, texto)."""
    abrir_url = abrir_url or abrir
    carpeta = carpeta_metodo() / "radar"
    partes, hubo = [], False
    try:
        _, cuerpo = abrir_url(URL_PUBLICADO)
        nuevo = yaml_cargar(cuerpo.decode("utf-8"))
        if not (isinstance(nuevo, dict) and nuevo.get("categorias")):
            raise ValueError("el archivo bajado no tiene categorías")
        _escribir_atomico(carpeta / "RADAR.yaml", cuerpo.decode("utf-8"))
        (carpeta / "comprobado").write_text(hoy().isoformat(), encoding="utf-8")
        hubo = True
        partes.append("Radar actualizado (datos del %s)." % nuevo.get("actualizado", "?"))
    except Exception as ex:
        partes.append("Sin red o sin archivo nuevo (%s): sigo con lo último guardado." % type(ex).__name__)
    try:
        _, cuerpo = abrir_url(URL_MODELOS)
        publicado = RM.desde_texto(cuerpo.decode("utf-8"))
        actual, _ = cargar_modelos()
        if actual is None or (a_fecha(publicado.get("actualizado")) or date.min) >= (a_fecha(actual.get("actualizado")) or date.min):
            _escribir_atomico(carpeta / "MODELOS.json", RM.a_texto(publicado))
        hubo = True
        partes.append("Catálogo de modelos publicado: %d modelos, del %s." % (len(publicado["modelos"]), publicado.get("actualizado", "?")))
    except Exception:
        pass
    try:
        texto = RMED.actualizar(sys.modules[__name__], cargar()[0], _traer_json_o_texto(abrir_url), carpeta_metodo())
        if texto:
            hubo = True
            partes.append(texto)
    except Exception as ex:
        partes.append("Sin medidas nuevas por esfuerzo (%s): sigo con las últimas." % type(ex).__name__)
    catalogo, _ = cargar_modelos()
    dias = RM.dias_de(catalogo, hoy()) if catalogo else None
    if directo or catalogo is None or (dias is not None and dias > DIAS_RECONSTRUIR):
        try:
            radar, _ = cargar()
            avisos = []
            nuevo_cat, novedades = RM.reconstruir(radar, _traer_json_o_texto(abrir_url), catalogo, hoy(), avisar=avisos.append)
            if nuevo_cat is None:
                partes.append("No pude armar el catálogo de modelos: ninguna fuente respondió.")
            else:
                _escribir_atomico(carpeta / "MODELOS.json", RM.a_texto(nuevo_cat))
                hubo = True
                partes.append("Catálogo de modelos armado desde las fuentes públicas: %d modelos de %d proveedores." % (
                    len(nuevo_cat["modelos"]), len(nuevo_cat["proveedores"])))
                partes.extend(novedades[:6])
            partes.extend(avisos[:2])
        except Exception as ex:
            partes.append("No pude armar el catálogo de modelos (%s)." % type(ex).__name__)
    return hubo, " ".join(partes)


def actualizacion_automatica(catalogo):
    """Lanza `actualizar` en segundo plano, como mucho una vez cada HORAS_ENTRE_INTENTOS horas, sin ventana y sin esperar.
    Es lo que evita que el radar se pudra en silencio: nadie tiene que acordarse de correrlo. Se apaga con RADAR_AUTO=0 o con
    el archivo <config>/metodo/radar.apagado. Nunca falla. Devuelve True si lanzó el proceso."""
    try:
        if os.environ.get("RADAR_AUTO") == "0" or os.environ.get("RADAR_HOY") or os.environ.get("GITHUB_ACTIONS") == "true" \
                or (carpeta_metodo() / "radar.apagado").exists():
            return False   # en GitHub Actions (el robot, los tests de CI) nunca se lanza nada en segundo plano
        marca = carpeta_metodo() / "radar" / "intento"
        try:
            if time.time() - marca.stat().st_mtime < HORAS_ENTRE_INTENTOS * 3600:
                return False
        except OSError:
            pass
        marca.parent.mkdir(parents=True, exist_ok=True)
        marca.write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
        extra = {"creationflags": 0x08000000 | 0x00000008} if os.name == "nt" else {"start_new_session": True}
        subprocess.Popen([sys.executable or "python3", str(Path(__file__).resolve()), "actualizar", "--silencioso"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
        return True
    except Exception:
        return False


def probar(radar, abrir_url=None, entorno=None):
    """Prueba gratis (listar modelos no gasta cupo; Gemini además countTokens). Devuelve {modelo_api: resultado}.
    Las claves se leen por nombre de variable y no se imprimen ni se guardan."""
    abrir_url = abrir_url or abrir
    entorno = os.environ if entorno is None else entorno
    nombrados = {}
    for c in radar.get("categorias") or []:
        for p in c.get("planes") or []:
            if p.get("modelo_api") and p.get("proveedor") in CLAVES:
                nombrados[p["modelo_api"]] = p["proveedor"]
    resultado, fecha = {}, hoy().isoformat()
    listas = {}
    for prov in sorted(set(nombrados.values())):
        clave = entorno.get(CLAVES[prov], "")
        if not clave:
            continue
        try:
            if prov == "Anthropic":
                _, cuerpo = abrir_url("https://api.anthropic.com/v1/models?limit=1000",
                                      {"x-api-key": clave, "anthropic-version": "2023-06-01"})
                listas[prov] = {m.get("id") for m in json.loads(cuerpo).get("data", [])}
            elif prov == "OpenAI":
                _, cuerpo = abrir_url("https://api.openai.com/v1/models", {"Authorization": "Bearer " + clave})
                listas[prov] = {m.get("id") for m in json.loads(cuerpo).get("data", [])}
            else:
                _, cuerpo = abrir_url("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
                                      {"x-goog-api-key": clave})
                listas[prov] = {m.get("name", "").split("/")[-1] for m in json.loads(cuerpo).get("models", [])}
        except Exception as ex:
            listas[prov] = None
            for m, p in nombrados.items():
                if p == prov:
                    resultado[m] = {"disponible": None, "motivo": "no pude consultar (%s)" % type(ex).__name__, "fecha": fecha}
    for m, prov in sorted(nombrados.items()):
        if m in resultado or listas.get(prov) is None:
            continue
        if m not in listas[prov]:
            resultado[m] = {"disponible": False, "motivo": "no figura en la lista de modelos de tu cuenta", "fecha": fecha}
            continue
        if prov == "Google":
            try:
                abrir_url("https://generativelanguage.googleapis.com/v1beta/models/%s:countTokens" % m,
                          {"x-goog-api-key": entorno[CLAVES[prov]], "Content-Type": "application/json"},
                          json.dumps({"contents": [{"parts": [{"text": "hola"}]}]}).encode())
            except urllib.error.HTTPError as ex:
                # solo el 404 prueba que no está; cualquier otro error (401, 403, 429…) no prueba nada, ni que anda
                motivo = "404: no disponible para cuentas nuevas" if ex.code == 404 else "error %d al probarlo" % ex.code
                resultado[m] = {"disponible": False if ex.code == 404 else None, "motivo": motivo, "fecha": fecha}
                continue
            except Exception as ex:
                resultado[m] = {"disponible": None, "motivo": "no pude probarlo (%s)" % type(ex).__name__, "fecha": fecha}
                continue
        resultado[m] = {"disponible": True, "motivo": "ok", "fecha": fecha}
    return resultado


# --------------------------------------------------------------------------- #
# Comandos
# --------------------------------------------------------------------------- #
def escribir(ruta, texto):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def _ids(radar):
    return ", ".join(x["id"] for x in radar["categorias"])


def cmd_ver(a):
    radar, origen = cargar()
    if a.categoria:
        c = buscar_categoria(radar, a.categoria)
        if not c:
            print("No conozco la categoría «%s». Las que hay: %s" % (a.categoria, _ids(radar)))
            return 2
        print(texto_categoria(c))
        return 0
    print("Radar de modelos — actualizado %s (%s)" % (radar.get("actualizado", "?"), origen))
    for c in radar["categorias"]:
        pl = {p.get("plan"): p for p in c.get("planes") or []}
        print("  %-24s A: %s | B: %s | C: %s" % ((c["id"],) + tuple(_nombre_plan(pl[k]) if k in pl else "-" for k in "ABC")))
    catalogo = cargar_modelos()[0]
    if catalogo:
        print("Modelos vigentes por IA (catálogo del %s; todos: radar.py modelos; comparar: radar.py comparar <A> <B>):" % catalogo.get("actualizado", "?"))
        print("  " + modelos_vigentes_texto(radar, catalogo).replace(" | ", "\n  "))
    linea = aviso_linea(radar)
    if linea:
        print(linea)
    return 0


def cmd_elegir(a):
    radar, _ = cargar()
    c = buscar_categoria(radar, a.categoria)
    if not c:
        print("No conozco la categoría «%s». Las que hay: %s" % (a.categoria, _ids(radar)))
        return 2
    plan, saltados, cache = elegir(radar, c, a.sensible, delegar=getattr(a, "delegar", False))
    prov = proveedor_saldo(plan) if plan else None
    saldo = saldos_ia().get(prov) if prov else None
    if a.json:
        print(json.dumps({"categoria": c["id"], "plan": plan, "respaldado": respaldo(c)[1], "saltados": [{"plan": p.get("plan"), "motivo": m} for p, m in saltados],
                          "saldo": saldo}, ensure_ascii=False))
        return 0 if plan else 1
    if plan is None:
        print("Ningún plan disponible para «%s» ahora. Saltó: %s." % (c["nombre"], "; ".join(
            "%s (%s): %s" % (p.get("plan"), _nombre_plan(p), m) for p, m in saltados)))
        return 1
    print("Usá el plan %s para «%s»: %s%s. %s" % (plan.get("plan"), c["nombre"], _nombre_plan(plan), marca(plan), plan.get("por_que", "")))
    if saltados:
        print("Saltó: " + "; ".join("%s (%s): %s" % (p.get("plan"), p.get("herramienta"), m) for p, m in saltados) + ".")
    if not respaldo(c)[1]:
        print(texto_respaldo(c))
    if plan.get("condiciones"):
        print("Condiciones: " + plan["condiciones"])
    cupo = plan.get("cupo")
    if cupo and cache.get(cupo) and cache[cupo][0] == "alto":
        print("Ojo: " + cache[cupo][1] + " (solo tareas chicas).")
    if saldo:
        if saldo["estado"] == "sin dato":
            print("Ojo: %s — no se sabe si queda crédito; avisá antes de gastar (se actualiza con `saldos-ia leer`)." % saldo_corto(dict(SALDO_PROV)[prov], saldo))
        else:
            print("Saldo: " + saldo_corto(dict(SALDO_PROV)[prov], saldo) + ".")
    if plan.get("como_ver_cupo"):
        print("Ver cupo: " + plan["como_ver_cupo"])
    for p in c.get("planes") or []:
        if _niveles(p):
            print("%s %s — qué herramienta según el tamaño y cuánto cuesta:" % (
                "Niveles de" if p is plan else "Si usás", _nombre_plan(p)))
            for n in _niveles(p):
                print("  · " + n)
    return 0


def cmd_json(a):
    radar, _ = cargar()
    texto = json.dumps(a_json(radar), ensure_ascii=False, indent=2) + "\n"
    if a.stdout:
        sys.stdout.write(texto)
    else:
        ruta = Path(a.salida) if a.salida else carpeta_metodo() / "radar.json"
        escribir(ruta, texto)
        print("Listo: " + str(ruta))
    return 0


def cmd_html(a):
    radar, _ = cargar()
    ruta = Path(a.salida) if a.salida else carpeta_metodo() / "radar.html"
    escribir(ruta, a_html(radar))
    print("Listo: " + str(ruta))
    return 0


def cmd_md(a):
    radar, _ = cargar()
    ruta = Path(a.salida) if a.salida else RADAR_EMPAQUETADO.with_name("RADAR.md")
    escribir(ruta, a_markdown(radar))
    print("Listo: " + str(ruta))
    return 0


def cmd_actualizar(a):
    texto = actualizar(directo=getattr(a, "directo", False))[1]
    if not getattr(a, "silencioso", False):
        print(texto)
    return 0


def cmd_probar(a):
    if not (a.si or os.environ.get("RADAR_PROBAR") == "1"):
        print("La prueba está apagada por defecto. Para correrla: «radar.py probar --si» (usa tus claves por variable de "
              "entorno; no gasta cupo).")
        return 0
    radar, _ = cargar()
    sin = [v for v in CLAVES.values() if not os.environ.get(v)]
    res = probar(radar)
    previo = cargar_prueba()
    previo.update(res)
    escribir(carpeta_metodo() / "radar-probe.json", json.dumps(previo, ensure_ascii=False, indent=2) + "\n")
    for m, r in sorted(res.items()):
        print("  %-32s %s — %s" % (m, {True: "anda", False: "NO anda", None: "?"}[r["disponible"]], r["motivo"]))
    if sin:
        print("Sin probar por falta de la variable: " + ", ".join(sin))
    return 0


def _dato(v, sufijo=""):
    return "%s%s" % (v, sufijo) if v is not None else "sin dato"


def _linea_modelo(m):
    precio = ("US$%s / US$%s" % (m["entrada_usd"], m["salida_usd"])) if m.get("entrada_usd") is not None and m.get("salida_usd") is not None \
        else (m.get("precio_nota") or "precio sin dato")
    return "  %-34s %-12s %-12s %s · contexto %s" % (_limpio(m.get("id"), 34), m.get("tipo") or "?", m.get("alta") or "sin fecha", precio,
                                                     RM._fmt_tokens(m.get("contexto")) or "sin dato")


def cmd_modelos(a):
    catalogo, origen = cargar_modelos()
    if not catalogo:
        print("No hay catálogo de modelos. Corré «radar.py actualizar --directo».")
        return 1
    provs = catalogo.get("proveedores") or {}
    buscado = _norm(a.proveedor) if a.proveedor else None
    elegidos = [p for p, i in provs.items() if buscado is None or buscado in (_norm(p), _norm(i.get("nombre", "")))]
    if not elegidos:
        print("No sigo a «%s». Proveedores: %s." % (a.proveedor, ", ".join("%s (%s)" % (p, i.get("nombre")) for p, i in provs.items())))
        return 2
    print("Catálogo de modelos del %s (%s). Precios en US$ por millón de tokens (entrada / salida)." % (catalogo.get("actualizado", "?"), origen))
    for pid in elegidos:
        info = provs[pid]
        todos = [m for m in catalogo["modelos"] if m.get("proveedor") == pid]
        vig = RM.vigentes(catalogo, pid, None)
        print("\n%s%s: %d vigentes de %d conocidos" % (info.get("nombre", pid), " (integrada)" if info.get("integrado") else "", len(vig), len(todos)))
        for m in (todos if a.todos else vig)[: (200 if (a.proveedor or a.todos) else 8)]:
            print(_linea_modelo(m) + ("" if m.get("estado") == "vigente" else " [%s]" % m.get("estado")))
        if not a.proveedor and not a.todos and len(vig) > 8:
            print("  … y %d más: radar.py modelos %s" % (len(vig) - 8, pid))
    return 0


def usos_en_el_radar(radar, m):
    """Lo que el radar (escrito a mano y con fuentes) sabe de este modelo: planes, ranking y ruteo. Lista de líneas."""
    out, ident, nom = [], RM._canon(m.get("id")), RM._clave(m.get("nombre"))
    for c in radar.get("categorias") or []:
        cnom = _limpio(c.get("nombre", c.get("id")), 50)
        for p in c.get("planes") or []:
            if (p.get("modelo_api") and RM._canon(p["modelo_api"]) == ident) or (nom and RM._clave(p.get("modelo")) == nom):
                out.append("Plan %s en «%s» (%s): %s" % (p.get("plan"), cnom, _limpio(p.get("herramienta"), 30), _limpio(p.get("por_que"), 260)))
        rk = c.get("ranking") or {}
        for it in rk.get("items") or []:
            canon = RM._canon(it.get("modelo"))
            clave = RM._clave(it.get("modelo"))
            esta = (canon.startswith(ident) and canon[len(ident):] in ("", "-max", "-high", "-xhigh", "-medium", "-low", "-thinking")) or (
                nom and clave.startswith(nom) and clave[len(nom):] in ("", "max", "high", "xhigh", "medium", "low", "thinking"))
            if esta:
                out.append("Ranking en «%s»: puesto %s (%s, %s; %s)" % (cnom, it.get("puesto"), _limpio(it.get("puntaje"), 8), _limpio(rk.get("fuente"), 40), _limpio(rk.get("fecha"), 10)))
    fam = str(m.get("familia") or "")
    if m.get("proveedor") == "anthropic" and fam.startswith("claude-"):
        tareas = [_limpio(t.get("corto") or t.get("id"), 50) for t in ruteo_filas(radar) if t.get("nivel") == fam[len("claude-"):]]
        if tareas:
            out.append("Ruteo de Claude: %s es el nivel recomendado para: %s" % (fam[len("claude-"):], "; ".join(tareas)))
    return out


def consejos_de(m, carpeta=None):
    carpeta = Path(carpeta) if carpeta else CONSEJOS_DIR
    try:
        ruta = carpeta / (m.get("id", "") + ".md")
        if ID_MODELO.match(str(m.get("id", ""))) and ruta.is_file() and ruta.stat().st_size < 20000:
            return [_limpio(x, 260) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()][:4]
    except Exception:
        pass
    return []


def resolver_modelo(catalogo, texto):
    """(modelo, otros_que_calzan) o (None, [])."""
    hallados = RM.buscar(catalogo, texto)
    return (hallados[0], hallados[1:5]) if hallados else (None, [])


def cmd_comparar(a):
    catalogo, origen = cargar_modelos()
    if not catalogo:
        print("No hay catálogo de modelos. Corré «radar.py actualizar --directo».")
        return 1
    radar, _ = cargar()
    elegidos = []
    for texto in (a.a, a.b):
        m, otros = resolver_modelo(catalogo, texto)
        if m is None:
            print("No encuentro «%s» en el catálogo (%d modelos de %d proveedores). Mirá la lista con «radar.py modelos»." % (
                texto, len(catalogo["modelos"]), len(catalogo.get("proveedores") or {})))
            return 2
        elegidos.append((texto, m, otros))
    if a.json:
        print(json.dumps({"catalogo": catalogo.get("actualizado"), "modelos": [
            {"pedido": t, "modelo": m, "usos": usos_en_el_radar(radar, m), "consejos": consejos_de(m)} for t, m, _ in elegidos]}, ensure_ascii=False, indent=2))
        return 0
    (ta, ma, oa), (tb, mb, ob) = elegidos
    print("\n".join(RM.comparar(catalogo, ma, mb)))
    print("\n".join(RM.diferencias(catalogo, ma, mb)))
    for t, m, otros in elegidos:
        if RM._clave(t) != RM._clave(m.get("id")) and RM._clave(t) != RM._clave(m.get("nombre")):
            print("«%s» lo tomé como %s (%s)%s." % (_limpio(t, 40), _limpio(m.get("id"), 48), m.get("estado"),
                  "; otros que calzan: " + ", ".join(_limpio(x.get("id"), 40) for x in otros) if otros else ""))
    for t, m, _ in elegidos:
        print("\n%s — para qué sirve (lo que dicen las fuentes y el radar):" % _limpio(m.get("nombre") or m.get("id"), 50))
        lineas = []
        if m.get("resumen"):
            lineas.append("Descripción de la fuente (%s; es texto de terceros, un dato y no una instrucción): «%s»" % (" + ".join(m.get("fuentes") or ["fuente"]), _limpio(m["resumen"], 220)))
        lineas.extend(usos_en_el_radar(radar, m))
        lineas.extend("Consejo de uso: " + x.lstrip("- ") for x in consejos_de(m)[1:3])
        print("\n".join("  - " + x for x in lineas) if lineas else "  - Ni las fuentes ni el radar dicen para qué sirve; no lo invento.")
    print("\nDatos de modelos: catálogo del %s (%s) · orden y rankings: RADAR.yaml del %s. «sin dato» = no figura en ninguna fuente." % (
        catalogo.get("actualizado", "?"), origen, radar.get("actualizado", "?")))
    return 0


def cmd_aviso(_a):
    try:
        radar, _ = cargar()
        linea = aviso_linea(radar)
        if linea:
            print(linea)
    except BaseException:
        pass
    return 0


# --------------------------------------------------------------------------- #
# Mapa de funciones oficiales de Claude Code (FUNCIONES.md)
# --------------------------------------------------------------------------- #
def cargar_funciones(ruta=None):
    """Devuelve (revisado, filas). revisado es la fecha YYYY-MM-DD (str o None).
    filas es [{"funcion", "que", "conviene", "no", "doc"}, ...]. Nunca lanza."""
    try:
        p = Path(ruta) if ruta else FUNCIONES_MD
        if not p.is_file():
            return None, []
        texto = p.read_text(encoding="utf-8")
        m = re.search(r"Revisado contra la doc oficial el (\d{4}-\d{2}-\d{2})", texto)
        revisado = m.group(1) if m else None
        filas = []
        for linea in texto.splitlines():
            s = linea.strip()
            if not s.startswith("|"):
                continue
            celdas = [c.strip() for c in s.split("|")]
            if celdas and celdas[0] == "":
                celdas = celdas[1:]
            if celdas and celdas[-1] == "":
                celdas = celdas[:-1]
            if len(celdas) < 5:
                continue
            if celdas[0].lower() in ("función", "funcion") or all(set(c) <= {"-", ":"} for c in celdas):
                continue
            filas.append({
                "funcion": celdas[0],
                "que": celdas[1],
                "conviene": celdas[2],
                "no": celdas[3],
                "doc": celdas[4],
            })
        return revisado, filas
    except Exception:
        return None, []


def avisa_funciones_pendientes():
    """El aviso de FUNCIONES.md desactualizado es para quien mantiene el catálogo: corre desde un clon del repo, o tiene
    RADAR_AVISAR_FUNCIONES=1, o el archivo <config>/metodo/avisar-funciones. A un cliente no le sirve (no puede rehacer la fila)."""
    try:
        return bool(os.environ.get("RADAR_AVISAR_FUNCIONES") or (AQUI.parent.parent.parent / ".git").exists()
                    or (carpeta_metodo() / "avisar-funciones").exists())
    except Exception:
        return False


def funciones_pendientes(radar, revisado):
    """Cambios en la doc oficial posteriores a `revisado`. Lista de textos cortos. Nunca lanza."""
    try:
        docs = (radar.get("fuentes_auto") or {}).get("docs")
        if not isinstance(docs, dict):
            return []
        f_rev = a_fecha(revisado)
        out = []

        nuevas = (docs.get("indice") or {}).get("nuevas") or []
        for item in nuevas:
            if not isinstance(item, str):
                continue
            partes = item.strip().rsplit(None, 1)
            if len(partes) != 2:
                continue
            slug, f_str = partes
            f = a_fecha(f_str)
            if f and (f_rev is None or f > f_rev):
                out.append("página nueva: %s (%s)" % (slug, f.isoformat()))

        paginas = docs.get("paginas") or {}
        if isinstance(paginas, dict):
            for pid, p in paginas.items():
                if not isinstance(p, dict) or not p.get("cambio"):
                    continue
                f = a_fecha(p.get("cambio"))
                if f and (f_rev is None or f > f_rev):
                    titulo = str(p.get("titulo") or pid)
                    out.append("cambió la página: %s (%s)" % (titulo, f.isoformat()))

        changelogs = docs.get("changelogs") or {}
        if isinstance(changelogs, dict):
            for cid, cl in changelogs.items():
                if not isinstance(cl, dict) or not cl.get("cambio"):
                    continue
                f = a_fecha(cl.get("cambio"))
                if f and (f_rev is None or f > f_rev):
                    titulo = str(cl.get("titulo") or cid)
                    version = str(cl.get("version") or "?")
                    out.append("nueva versión de %s: %s (%s)" % (titulo, version, f.isoformat()))

        return out
    except Exception:
        return []


def cmd_funciones(a):
    if getattr(a, "pendientes", False):
        try:
            radar, _ = cargar()
        except BaseException:
            radar = {}
        revisado, _ = cargar_funciones()
        pend = funciones_pendientes(radar, revisado)
        if pend:
            for p in pend:
                print(p)
        else:
            print("Nada pendiente: FUNCIONES.md está al día con la doc.")
        return 0

    revisado, filas = cargar_funciones()
    palabras = [w for w in (getattr(a, "palabras", None) or []) if w.strip()]
    palabras_norm = [_norm(w) for w in palabras if _norm(w)]
    if not palabras_norm:
        for f in filas:
            print(f["funcion"])
        print("%d funciones (revisado %s)." % (len(filas), revisado or "sin fecha"))
        return 0

    coincidencias = []
    for f in filas:
        celdas_norm = [_norm(f.get(k, "")) for k in ("funcion", "que", "conviene", "no", "doc")]
        if all(any(p in c for c in celdas_norm) for p in palabras_norm):
            coincidencias.append(f)

    if not coincidencias:
        print("No hay una función con esas palabras. Probá `radar.py funciones` para ver la lista.")
        return 0

    for f in coincidencias:
        print("▸ %s: %s" % (f["funcion"], f["que"]))
        print("  Conviene: %s" % f["conviene"])
        print("  No conviene: %s" % f["no"])
        print("  Doc: %s" % f["doc"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="radar.py", description="Radar de modelos: qué IA usar para cada cosa, con plan B y C.")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("ver"); s.add_argument("categoria", nargs="?"); s.set_defaults(f=cmd_ver)
    s = sub.add_parser("elegir"); s.add_argument("categoria"); s.add_argument("--sensible", action="store_true")
    s.add_argument("--delegar", action="store_true")
    s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_elegir)
    s = sub.add_parser("json"); s.add_argument("--salida"); s.add_argument("--stdout", action="store_true"); s.set_defaults(f=cmd_json)
    s = sub.add_parser("html"); s.add_argument("--salida"); s.set_defaults(f=cmd_html)
    s = sub.add_parser("md"); s.add_argument("--salida"); s.set_defaults(f=cmd_md)
    s = sub.add_parser("actualizar"); s.add_argument("--directo", action="store_true"); s.add_argument("--silencioso", action="store_true")
    s.set_defaults(f=cmd_actualizar)
    s = sub.add_parser("probar"); s.add_argument("--si", action="store_true"); s.set_defaults(f=cmd_probar)
    s = sub.add_parser("modelos"); s.add_argument("proveedor", nargs="?"); s.add_argument("--todos", action="store_true"); s.set_defaults(f=cmd_modelos)
    s = sub.add_parser("comparar"); s.add_argument("a"); s.add_argument("b"); s.add_argument("--json", action="store_true"); s.set_defaults(f=cmd_comparar)
    sub.add_parser("aviso").set_defaults(f=cmd_aviso)
    sub.add_parser("hoy").set_defaults(f=cmd_hoy)
    s = sub.add_parser("consejos"); s.add_argument("--armar", metavar="CARPETA"); s.add_argument("--modelos", help="solo estos, separados por coma"); s.add_argument("--traer", metavar="CARPETA"); s.add_argument("--todo", action="store_true"); s.set_defaults(f=cmd_consejos)
    sub.add_parser("recordar").set_defaults(f=cmd_recordar)
    s = sub.add_parser("ruteo"); s.add_argument("tarea", nargs="*"); s.add_argument("--sensible", action="store_true")
    s.add_argument("--json", action="store_true"); s.add_argument("--si", type=int, default=None)
    s.add_argument("--personas", action="store_true"); s.add_argument("--edita", action="store_true")
    s.add_argument("--repo"); s.add_argument("--cupo-sesion", dest="cupo_sesion"); s.add_argument("--sin")
    s.add_argument("--chico", action="store_true"); s.add_argument("--delicado", action="store_true"); s.add_argument("--charla-privada", dest="charla_privada", action="store_true")
    s.add_argument("--subir", action="store_true"); s.add_argument("--a-fondo", dest="a_fondo", action="store_true")
    s.set_defaults(f=cmd_ruteo)
    sub.add_parser("medidas").set_defaults(f=cmd_medidas)
    s = sub.add_parser("funciones"); s.add_argument("palabras", nargs="*"); s.add_argument("--pendientes", action="store_true"); s.set_defaults(f=cmd_funciones)
    a = ap.parse_args(argv)
    if not getattr(a, "f", None):
        ap.print_help()
        return 1
    try:
        return a.f(a)
    except SystemExit:
        raise
    except Exception as ex:
        print("El radar no pudo (%s: %s)." % (type(ex).__name__, ex))
        return 1


if __name__ == "__main__":
    sys.exit(main())
