#!/usr/bin/env python3
"""Mantiene al día las skills y agentes propios con lo que publican Anthropic, OpenAI y Google (plugin `metodo`).

Disparador: encadenado — una familia «comando» de `circuito.py` (pasada diaria). Manual: `piezas-al-dia.py ver`.
Prueba de disparo: `piezas-al-dia.py ver --sin-red` contesta una línea sin escribir nada.

Qué mira, sin IA y sin gastar saldo:
  1. modelos retirados o con fecha de apagado, en las páginas oficiales de cada marca (una bajada por día);
  2. formas de usar un modelo que su guía oficial da por rotas o dañinas (radar/practicas.json: cada regla lleva la cita
     textual de la guía y un ejemplo malo y uno bueno que la prueban).
Solo cuenta el USO (código, `model:`, bloques de código), no la mención en un texto.

Qué hace con lo que encuentra:
  · pieza PROPIA + modelo que ya no anda o se apaga + un único reemplazo oficial → `ciclo` lo cambia solo: guarda copia,
    cambia, vuelve a revisar; si algo no cierra, deja todo como estaba. Queda en el historial y `deshacer` lo revierte.
  · pieza de un AUTOR EXTERNO → nunca se toca por dentro: avisa para traer la versión nueva o anotar un parche local.
  · lo demás → propuesta, con la cita y el arreglo.
Una pieza es propia SOLO si consta: `piezas-al-dia.py mia <nombre>`, un ORIGEN.txt que lo diga o un CATALOGO.yaml al lado con «origen: propia».
Sin eso, o con señales de otro autor, no se toca.

    piezas-al-dia.py ver [--json] [--raiz DIR]...      muestra; no cambia nada
    piezas-al-dia.py ciclo [--json] [--raiz DIR]...    muestra y aplica lo propio sin riesgo (como mucho 5 por día)
    piezas-al-dia.py mia <nombre>                      anota que esa skill o ayudante es tuyo (se puede cambiar solo)
    piezas-al-dia.py deshacer <id>                     vuelve atrás un cambio del historial
    piezas-al-dia.py citas                             comprueba en internet que cada cita siga en su guía

Solo biblioteca estándar.
"""
import argparse
import ast
import contextlib
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
PRACTICAS = os.path.join(os.path.dirname(AQUI), "radar", "practicas.json")
FUENTES = {
    "Anthropic": "https://platform.claude.com/docs/en/about-claude/model-deprecations.md",
    "OpenAI": "https://developers.openai.com/api/docs/deprecations.md",
    "Google": "https://aistudio.google.com/docs/deprecations.md",
}
DE_LA_MARCA = {                # lo único que puede salir de cada página: nombres de modelos de esa marca (una página rota no cambia otra cosa)
    "Anthropic": re.compile(r"claude-[a-z0-9.-]{2,60}"),
    "OpenAI": re.compile(r"(gpt|o\d|whisper|tts|codex|dall-e|sora|chatgpt|text-embedding|omni)-[a-z0-9.-]{1,60}"),
    "Google": re.compile(r"(gemini|gemma|imagen|veo|lyria)-[a-z0-9.-]{1,60}"),
}
HOSTS = ("platform.claude.com", "code.claude.com", "developers.openai.com", "aistudio.google.com")
AVISAR_DIAS = 120               # un apagado se avisa con esta anticipación
CAMBIOS_MAX = 5                 # cambios solos por corrida
DIAS_VIEJO = 14                 # con las páginas sin bajar hace más de esto no se aplica nada
DIAS_CONTAR = 7              # cuánto se sigue contando un cambio hecho solo
MAX_ARCHIVO = 400000
CODIGO = (".py", ".js", ".mjs", ".ts", ".tsx", ".sh", ".json", ".yaml", ".yml", ".toml")
SALTEAR = re.compile(r"(^|/)(node_modules|\.git|__pycache__|tests?|evals?|fixtures|parches-locales|_archivo)(/|$)|\.(test|spec)\.\w+$|(^|/)test_|changelog|migrat|ORIGEN|NOTA-LOCAL", re.I)
HISTORIA = re.compile(r"deprecat|retir|legacy|shut ?down|no longer|sunset|obsolet|\bold\b|\bviej|\bantes\b|migr", re.I)
TOKEN = re.compile(r"(?<![\w./-])[a-z][a-z0-9]*(?:[.-][a-z0-9]+)+(?![\w/-])")
MESES = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def estado(*x):
    return os.path.join(config(), "metodo", "piezas", *x)


def leer_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def escribir(ruta, datos, modo=0o600):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = "%s.tmp%d" % (ruta, os.getpid())
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo), "wb") as f:
            f.write(datos)
        os.replace(tmp, ruta)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def hoy():
    return dt.date.today()


# ---------------------------------------------------------------- páginas oficiales

class _MismosSitios(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://") or newurl.split("/")[2] not in HOSTS:
            raise ValueError("redirige afuera")
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302     # el Python 3.9 de macOS no sigue la 308


def bajar(url):
    if url.split("/")[2] not in HOSTS or not url.startswith("https://"):
        raise ValueError("dirección no permitida")
    with urllib.request.build_opener(_MismosSitios).open(urllib.request.Request(url, headers={"User-Agent": "metodo-piezas"}), timeout=30) as r:
        return r.read(3000000).decode("utf-8", "replace")


def fecha(texto):
    m = re.match(r"\W*([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}), (\d{4})", texto)
    try:
        return dt.date(int(m.group(3)), MESES[m.group(1).lower()], int(m.group(2))).isoformat()
    except (AttributeError, KeyError, ValueError):
        return None


def filas(texto):
    """Filas de las tablas markdown y HTML, en orden, con las celdas limpias."""
    for m in re.finditer(r"^\|([^\n]+)\|[ \t]*$|<tr>(.*?)</tr>", texto, re.M | re.S):
        if m.group(1) is not None:
            celdas = re.split(r"(?<!\\)\|", m.group(1))
        else:
            celdas = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", m.group(2), re.S)
        yield [" ".join(html.unescape(re.sub(r"<[^>]+>|~~|\*\*", "", c)).split()) for c in celdas]


def leer_retiros(texto, marca):
    """{id: {"fecha": AAAA-MM-DD, "reemplazos": [ids]}} de una página oficial de retiros."""
    out, col = {}, {}
    ids = lambda c: re.findall(r"`([a-z][a-z0-9]*(?:[.-][a-z0-9]+)+)`", c) or ([c] if re.fullmatch(r"[a-z][a-z0-9]*(?:[.-][a-z0-9]+)+", c) else [])
    for f in filas(texto):
        bajas = [c.lower() for c in f]
        cab = {}
        for i, c in enumerate(bajas):
            if re.fullmatch(r"(shutdown|(tentative )?retirement) date", c):
                cab["fecha"] = i
            elif "replacement" in c and len(c) < 40:
                cab["reemplazo"] = i
            elif re.fullmatch(r"(api model name|affected model|deprecated model|model)", c):
                cab["modelo"] = i
        if cab.keys() & {"fecha", "modelo"}:
            col = cab if {"fecha", "modelo"} <= cab.keys() else {}      # tabla de otra cosa (funciones, lanzamientos): no se lee
            continue
        if not col or len(f) <= max(col.values()):
            continue
        cuando = fecha(f[col["fecha"]])                # «Not sooner than…» o «No shutdown date» no son un retiro
        if not cuando:
            continue
        for x in ids(f[col["modelo"]]):
            if not DE_LA_MARCA[marca].fullmatch(x):
                continue
            v = out.setdefault(x, {"fecha": cuando, "reemplazos": []})
            v["fecha"] = cuando
            if "reemplazo" in col:
                v["reemplazos"] = [r for r in dict.fromkeys(ids(f[col["reemplazo"]])) if r != x and DE_LA_MARCA[marca].fullmatch(r)] or v["reemplazos"]
    return out


def retiros(red=True):
    """(mapa id → datos, fecha de la bajada más vieja, marcas sin dato). Usa la copia del día; si falla la red, la última buena."""
    cache = leer_json(estado("retiros.json"), {})
    cambio = False
    for marca, url in FUENTES.items():
        c = cache.get(marca) or {}
        if red and c.get("dia") != hoy().isoformat():
            try:
                r = leer_retiros(bajar(url), marca)
                if len(r) >= max(3, len(c.get("modelos") or {}) // 2):      # si la página cambió de forma, no se pierde lo bueno
                    cache[marca] = {"dia": hoy().isoformat(), "modelos": r}
                    cambio = True
            except Exception:
                pass
    if cambio:
        escribir(estado("retiros.json"), json.dumps(cache, ensure_ascii=False).encode())
    todo = {}
    for marca, c in cache.items():
        for x, v in (c.get("modelos") or {}).items():
            todo[x] = dict(v, marca=marca)
            corto = re.sub(r"-20\d{6}$", "", x)
            if marca == "Anthropic" and corto != x:
                todo.setdefault(corto, dict(v, marca=marca))
                todo.setdefault(corto + "-latest", dict(v, marca=marca))
    dias = [c.get("dia", "") for c in cache.values()]
    return todo, min(dias) if dias else "", [m for m in FUENTES if m not in cache]


def reemplazo(modelo, mapa):
    """El único reemplazo oficial vigente, o None si hay varios, ninguno, o el camino no termina."""
    visto = set()
    while modelo in mapa and modelo not in visto:
        visto.add(modelo)
        r = mapa[modelo]["reemplazos"]
        if len(r) != 1:
            return None
        modelo = r[0]
    return None if modelo in visto else modelo


# ---------------------------------------------------------------- piezas

def piezas(raices):
    """[(nombre, carpeta o archivo, archivos)] de skills/ y agents/ de cada raíz."""
    for raiz in raices:
        base = os.path.join(raiz, "skills")
        for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            d = os.path.join(base, n)
            if not n.startswith(("_", ".")) and os.path.isfile(os.path.join(d, "SKILL.md")):
                arch = []
                for c, subs, fs in os.walk(d):
                    subs[:] = sorted(x for x in subs if not SALTEAR.search(x))
                    arch += [os.path.join(c, f) for f in sorted(fs)]
                yield "skill " + n, d, arch
        base = os.path.join(raiz, "agents")
        for c, subs, fs in os.walk(base):
            subs[:] = [x for x in subs if not x.startswith(("_", "."))]
            for f in sorted(fs):
                if f.endswith(".md") and f != "README.md":
                    yield "agente " + f[:-3], os.path.join(c, f), [os.path.join(c, f)]


def propias():
    try:
        with open(estado("propias.txt"), encoding="utf-8") as f:
            return [x.strip() for x in f if x.strip()]
    except OSError:
        return []


def es_propia(ruta):
    """Solo si consta. Una skill copiada de afuera sin licencia ni origen no se distingue de una tuya mirándola."""
    if os.path.islink(ruta):
        return False
    nombre = re.sub(r"\.md$", "", os.path.basename(ruta))
    consta = nombre in propias()
    if os.path.isdir(ruta):
        try:
            with open(os.path.join(ruta, "ORIGEN.txt"), encoding="utf-8", errors="replace") as f:
                return bool(re.match(r"origen:\s*(propi[ao]|local)\b", f.read(300), re.I))     # el origen escrito manda
        except OSError:
            pass
    arriba = os.path.dirname(os.path.dirname(ruta))
    for d in (arriba, os.path.dirname(arriba)):
        try:
            with open(os.path.join(d, "CATALOGO.yaml"), encoding="utf-8") as f:
                m = re.search(r"^\s*%s:.*?origen: *[\"']?(\w+)" % re.escape(nombre), f.read(), re.M)
        except (OSError, UnicodeDecodeError):
            continue
        if m:
            return m.group(1).lower() == "propia"
    return consta


def lineas_de_uso(ruta, texto):
    """[(número, línea)] donde un nombre de modelo es USO: código, `model:` del encabezado o bloque de código de un .md."""
    md = ruta.endswith(".md")
    cerca, cabeza = False, md and texto.startswith("---")
    for n, l in enumerate(texto.splitlines(), 1):
        s = l.strip()
        if md:
            if cabeza:
                cabeza = not (n > 1 and s == "---")
                if s.startswith("model:"):
                    yield n, l
                continue
            if s.startswith("```"):
                cerca = not cerca
                continue
            if not cerca:
                continue
        if s.startswith(("#", "//", "*", "/*", "<!--")) or HISTORIA.search(s):
            continue
        yield n, l


def revisar(raices, mapa, reglas):
    limite = (hoy() + dt.timedelta(days=AVISAR_DIAS)).isoformat()
    out = []
    for nombre, pieza, archivos in piezas(raices):
        propia = es_propia(pieza)
        for a in archivos:
            if not a.endswith(CODIGO + (".md",)) or SALTEAR.search(os.path.relpath(a, pieza).replace("\\", "/") if a != pieza else os.path.basename(a)) or os.path.islink(a):
                continue
            try:
                if os.path.getsize(a) > MAX_ARCHIVO:
                    continue
                with open(a, encoding="utf-8", newline="") as f:
                    texto = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            uso = list(lineas_de_uso(a, texto))
            vistos = {}
            for n, l in uso:
                for m in TOKEN.finditer(l):
                    # entre comillas, o después de = : --model; suelto en una frase no es un uso
                    antes = l[max(0, m.start() - 20):m.start()]
                    if m.group(0) in mapa and re.search(r"""["'`]$|[=:]\s*$|--?m(odel)?[ =]$""", antes) and mapa[m.group(0)]["fecha"] <= limite:
                        vistos.setdefault(m.group(0), []).append(n)
            for x, ns in vistos.items():
                v = mapa[x]
                out.append({"tipo": "retiro", "pieza": nombre, "archivo": a, "lineas": ns, "propia": propia, "modelo": x, "marca": v["marca"],
                            "fecha": v["fecha"], "muerto": v["fecha"] <= hoy().isoformat(), "nuevo": reemplazo(x, mapa),
                            "opciones": v["reemplazos"], "fuente": FUENTES[v["marca"]]})
            for r in reglas:
                if r.get("con") and not re.search(r["con"], texto):
                    continue
                donde = uso if r.get("solo_uso", True) else list(enumerate(texto.splitlines(), 1))
                junto = "\n".join(l for _, l in donde)         # una llamada puede estar partida en varios renglones
                ns = sorted({donde[junto.count("\n", 0, m.start())][0] for m in re.finditer(r["patron"], junto)})
                if ns:
                    out.append({"tipo": "practica", "pieza": nombre, "archivo": a, "lineas": ns, "propia": propia, "regla": r["id"],
                                "marca": r["marca"], "que": r["que"], "arreglo": r["arreglo"], "fuente": r["guia"]})
    for h in out:
        clave = "%s|%s|%s" % (h["pieza"], h["archivo"], h.get("modelo") or h["regla"])
        h["id"] = "%s:%s" % (h["tipo"], hashlib.sha1(clave.encode()).hexdigest()[:10])
    return out


def nombre_limpio(texto):
    """El nombre de una carpeta o archivo ajeno lo lee Claude: sin símbolos ni saltos y corto."""
    return re.sub(r"[^\w.:/-]+", " ", texto, flags=re.UNICODE).strip()[:60]


def titulo(h):
    donde = "%s (%s, línea %s)" % (nombre_limpio(h["pieza"]), nombre_limpio(os.path.basename(h["archivo"])), ", ".join(map(str, h["lineas"][:3])))
    if h["tipo"] == "retiro":
        que = "usa %s, que %s el %s" % (h["modelo"], "dejó de andar" if h["muerto"] else "se apaga", h["fecha"])
        sale = "pasar a %s" % (h["nuevo"] or " o ".join(h["opciones"]) or "otro modelo (la marca no nombra reemplazo)")
    else:
        que, sale = h["que"], h["arreglo"]
    return "%s %s → %s%s" % (donde, que, sale, "" if h["propia"] else " · no figura como tuya: si es de otro autor, traer su versión nueva o anotar un parche local; si es tuya, `piezas-al-dia.py mia <nombre>`")


# ---------------------------------------------------------------- cambios solos

def sirve(ruta, texto):
    """El archivo sigue siendo válido en su formato (lo que se puede comprobar sin ejecutar nada)."""
    try:
        if ruta.endswith(".py"):
            ast.parse(texto)
        elif ruta.endswith(".json"):
            json.loads(texto)
        elif ruta.endswith(".md") and texto.startswith("---"):
            return bool(re.match(r"---\r?\n.*?\r?\n---", texto, re.S))
    except (SyntaxError, ValueError):
        return False
    return True


def aplicable(h, bajada, practicas_malas):
    """Propia, modelo con fecha de apagado, un único reemplazo de la misma marca, y sin otra cosa rota en el mismo archivo."""
    return (h["tipo"] == "retiro" and h["propia"] and h["nuevo"] and bajada >= (hoy() - dt.timedelta(days=DIAS_VIEJO)).isoformat()
            and h["nuevo"].split("-")[0] == h["modelo"].split("-")[0] and h["archivo"] not in practicas_malas)


def cambiar(h, raices, mapa, reglas, hist):
    """Cambia un hallazgo y comprueba el resultado. Devuelve la entrada del historial, o None (y todo queda como estaba).
    Se anota ANTES de escribir: si lo cortan a mitad, `recuperar` lo encuentra y lo vuelve atrás."""
    with open(h["archivo"], encoding="utf-8", newline="") as f:
        antes = f.read()
    lineas = antes.splitlines(True)
    exacto = re.compile(r"(?<![\w./-])%s(?![\w./-])" % re.escape(h["modelo"]))
    for n in h["lineas"]:
        lineas[n - 1] = exacto.sub(h["nuevo"], lineas[n - 1])
    ahora = "".join(lineas)
    if h["nuevo"] in antes:          # ya usa los dos (una tabla de precios, por ejemplo): cambiar uno repetiría la clave
        return None
    if ahora == antes or not sirve(h["archivo"], ahora) or (sirve(h["archivo"], antes) is False):
        return None
    cid = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + h["id"].split(":")[1]
    copia = estado("copias", cid)
    escribir(copia, antes.encode("utf-8"))
    modo = os.stat(h["archivo"]).st_mode & 0o777
    e = {"id": cid, "dia": hoy().isoformat(), "archivo": h["archivo"], "de": h["modelo"], "a": h["nuevo"], "pieza": h["pieza"],
         "fuente": h["fuente"], "copia": copia, "huella": hashlib.sha256(ahora.encode()).hexdigest(), "a_medias": True}
    hist.append(e)
    guardar(hist)
    escribir(h["archivo"], ahora.encode("utf-8"), modo)
    if any(x["id"] == h["id"] or (x["archivo"] == h["archivo"] and x["tipo"] == "practica") for x in revisar(raices, mapa, reglas)):
        escribir(h["archivo"], antes.encode("utf-8"), modo)       # el modelo nuevo no acepta algo que el archivo hace: es una propuesta
        hist.remove(e)
        guardar(hist)
        return None
    del e["a_medias"]
    guardar(hist)
    return e


def historial():
    """Si está y no se puede leer, es un error: tomarlo por vacío borraría el registro de lo cambiado."""
    try:
        with open(estado("historial.json"), encoding="utf-8") as f:
            hist = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise NoSePuede("no pude leer el historial de cambios (%s): no cambio nada" % estado("historial.json"))
    if not isinstance(hist, list):
        raise NoSePuede("el historial de cambios no tiene la forma esperada: no cambio nada")
    return hist


class NoSePuede(Exception):
    pass


@contextlib.contextmanager
def turno():
    """Una corrida por vez: dos juntas se pisarían el historial."""
    ruta = estado("en-uso")
    os.makedirs(os.path.dirname(ruta), mode=0o700, exist_ok=True)
    try:
        if time.time() - os.path.getmtime(ruta) > 600:        # quedó de una corrida que se cortó
            os.unlink(ruta)
    except OSError:
        pass
    try:
        os.close(os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        raise NoSePuede("hay otra revisión de piezas en curso: probá de nuevo en unos minutos")
    except OSError as ex:
        raise NoSePuede("no pude escribir en %s (%s)" % (os.path.dirname(ruta), type(ex).__name__))
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.unlink(ruta)


def guardar(hist):
    escribir(estado("historial.json"), json.dumps(hist, ensure_ascii=False, indent=1).encode())


def recuperar(hist):
    """Un cambio que se cortó antes de comprobarse vuelve atrás. Si después alguien tocó el archivo no se pisa: queda en el registro y se cuenta."""
    for e in [x for x in hist if x.get("a_medias")]:
        try:
            with open(e["archivo"], "rb") as f:
                actual = f.read()
            with open(e["copia"], "rb") as f:
                antes = f.read()
            if hashlib.sha256(actual).hexdigest() == e["huella"]:
                escribir(e["archivo"], antes, os.stat(e["archivo"]).st_mode & 0o777)
                actual = antes
        except OSError:
            continue
        if actual == antes:
            hist.remove(e)
        else:
            del e["a_medias"]
        guardar(hist)


def deshacer(cid):
    hist = historial()
    e = next((x for x in hist if x["id"] == cid), None)
    if not e:
        print("No encuentro ese cambio.")
        return 1
    try:
        with open(e["archivo"], "rb") as f:
            actual = f.read()
        with open(e["copia"], "rb") as f:
            antes = f.read()
    except OSError as ex:
        print("No pude leer el archivo o su copia (%s) ✗" % type(ex).__name__)
        return 1
    if e.get("deshecho") and actual == antes:
        print("Ese cambio ya se deshizo.")
        return 1
    if hashlib.sha256(actual).hexdigest() != e["huella"]:
        print("El archivo cambió después: no lo piso. La copia está en %s ✗" % e["copia"])
        return 1
    e.pop("a_medias", None)
    e["deshecho"] = hoy().isoformat()       # primero la marca: así no se vuelve a aplicar solo aunque esto se corte
    guardar(hist)
    try:
        escribir(e["archivo"], antes, os.stat(e["archivo"]).st_mode & 0o777)
    except OSError as ex:
        del e["deshecho"]
        guardar(hist)
        print("No pude escribir el archivo (%s): queda como estaba ✗" % type(ex).__name__)
        return 1
    print("Deshecho: %s vuelve a %s ✓" % (e["pieza"], e["de"]))
    return 0


def citas(reglas):
    """Cada regla sigue respaldada por su guía. Una cita que ya no está = regla a rehacer, no una regla que se sigue usando."""
    paginas, perdidas, sin_dato = {}, [], 0
    limpio = lambda t: " ".join(re.sub(r"[`*_\\]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", t).split()).lower()
    for r in reglas:
        try:
            if r["guia"] not in paginas:
                paginas[r["guia"]] = limpio(bajar(r["guia"]))
        except Exception:
            sin_dato += 1
            continue
        if limpio(r["cita"]) not in paginas[r["guia"]]:
            perdidas.append(r["id"])
    return perdidas, sin_dato


def main(argv=None):
    try:
        return _main(argv)
    except NoSePuede as ex:
        print("%s ✗" % ex, file=sys.stderr)
        return 2


def _main(argv):
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("orden", choices=("ver", "ciclo", "mia", "deshacer", "citas"))
    ap.add_argument("id", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--raiz", action="append", help="carpeta con skills/ y agents/ (se puede repetir; por defecto, tu configuración)")
    ap.add_argument("--sin-red", action="store_true")
    a = ap.parse_args(argv)
    if a.orden == "mia":
        if not re.fullmatch(r"[\w.-]{1,80}", a.id or ""):
            print("Decime el nombre de la skill o del ayudante, tal cual figura en su carpeta ✗")
            return 1
        lista = sorted(set(propias()) | {a.id})
        escribir(estado("propias.txt"), ("\n".join(lista) + "\n").encode("utf-8"))
        print("Anotada como tuya: %s ✓" % a.id)
        return 0
    if a.orden == "deshacer":
        with turno():
            return deshacer(a.id or "")
    reglas = (leer_json(PRACTICAS, {}) or {}).get("reglas") or []
    if a.orden == "citas":
        perdidas, sin_dato = citas(reglas)
        print("Citas: %d reglas, %d sin respaldo%s, %d sin poder comprobar %s" % (
            len(reglas), len(perdidas), " (%s)" % ", ".join(perdidas) if perdidas else "", sin_dato, "✗" if perdidas else "✓"))
        return 1 if perdidas else 0
    if a.orden == "ciclo":
        with turno():
            return mirar(a, reglas)
    return mirar(a, reglas)


def mirar(a, reglas):
    """`ver` y `ciclo`: revisa, en `ciclo` cambia lo que se puede, y cuenta todo."""
    raices = [os.path.abspath(os.path.expanduser(r)) for r in (a.raiz or [config()])]
    mapa, bajada, sin = retiros(red=not a.sin_red)
    viejo = not bajada or bajada < (hoy() - dt.timedelta(days=DIAS_VIEJO)).isoformat()
    hist, hechos, trabados = historial(), [], set()
    if a.orden == "ciclo":
        recuperar(hist)
    hallazgos = revisar(raices, mapa, reglas)
    if a.orden == "ciclo":
        deshechos = {(x["archivo"], x["de"]) for x in hist if x.get("deshecho")}
        malas = {h["archivo"] for h in hallazgos if h["tipo"] == "practica"}
        cupo = CAMBIOS_MAX - sum(x["dia"] == hoy().isoformat() for x in hist)
        for h in sorted(hallazgos, key=lambda h: h.get("fecha", "")):
            if len(hechos) < cupo and aplicable(h, bajada, malas) and (h["archivo"], h["modelo"]) not in deshechos:
                try:
                    e = cambiar(h, raices, mapa, reglas, hist)
                except OSError:                 # sin permiso, o abierto en Windows: se cuenta y se sigue con los demás
                    recuperar(hist)
                    trabados.add(h["id"])
                    continue
                if e:
                    hechos.append(e)
        if hechos:
            hallazgos = revisar(raices, mapa, reglas)
    if a.json:
        # lo cambiado también se cuenta, unos días: nadie tiene que enterarse por casualidad
        desde = (hoy() - dt.timedelta(days=DIAS_CONTAR)).isoformat()
        filas_json = [{"id": "cambio:" + e["id"], "titulo": "Ya cambié %s: %s → %s. Para volver atrás: piezas-al-dia.py deshacer %s" % (
            nombre_limpio(e["pieza"]), e["de"], e["a"], e["id"]), "desde": e["dia"], "dueno": "tech"} for e in hist if not e.get("deshecho") and e["dia"] >= desde]
        if sin or viejo:       # una lista vacía se leería como «todo bien»; y si hubo un cambio, eso se cuenta igual
            falta = "Sin datos al día de las páginas oficiales%s" % (" (%s)" % ", ".join(sin) if sin else "")
            if not filas_json:
                print(falta, file=sys.stderr)
                return 2
            filas_json.append({"id": "sin-datos", "titulo": falta, "desde": hoy().isoformat(), "dueno": "tech"})
        print(json.dumps(filas_json + [{"id": h["id"], "titulo": titulo(h) + (" · no pude escribir el archivo" if h["id"] in trabados else ""), "desde": hoy().isoformat(), "dueno": "tech"} for h in hallazgos], ensure_ascii=False))
        return 0
    for e in hechos:
        print("  ✓ %s: %s → %s (volver atrás: piezas-al-dia.py deshacer %s)" % (e["pieza"], e["de"], e["a"], e["id"]))
    for h in hallazgos:
        print("  • " + titulo(h) + (" · no pude escribir el archivo" if h["id"] in trabados else ""))
    if sin:
        print("  sin dato de: %s" % ", ".join(sin))
    if viejo:
        print("  los datos de las páginas oficiales no están al día: no cambio nada solo")
    print("Piezas al día ✓" if not hallazgos and not sin and not viejo else "Piezas: %d para mirar ⚠" % len(hallazgos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
