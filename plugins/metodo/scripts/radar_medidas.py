"""Medidas por esfuerzo del radar: qué modelo y con cuánto esfuerzo conviene HOY para una etapa, calculado y no opinado.

Disparador: encadenado — `radar.py actualizar` (que se lanza solo en segundo plano al abrir la primera sesión del día) baja las
medidas; `radar.py ruteo <etapa>` las usa. También manual: `radar.py medidas` muestra la escalera de hoy.

La regla es la misma para todas las marcas y ninguna se nombra acá:
  1. Solo cuentan filas medidas AL esfuerzo que se va a usar. Un modelo nuevo no hereda el puntaje del anterior.
  2. Si la diferencia entre dos filas entra en el margen de error, es empate y queda la más barata.
  3. Se arranca en la más barata y se sube mientras cada punto extra cueste hasta el tope del nivel (`topes`, en RADAR.yaml).
  4. Sin medida que sirva no se inventa nada: el ruteo sigue como estaba y lo dice.

Dos orígenes, los dos locales en `<config>/metodo/radar/`:
  - medidas.json   lo baja este programa todos los días de Arena (Hugging Face, CC-BY-4.0), sin clave y sin IA.
  - lecturas.json  opcional, lo escribe una persona: una medición más específica que leyó en otro lado. Nunca viaja al catálogo.
                   Manda sobre Arena mientras esté al día; vence sola (ver `lectura_vigente`), así no queda una foto vieja.
Solo biblioteca estándar.
"""
import hashlib
import json
import math
import os
import re
import time
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

FUENTE_ARENA = "https://datasets-server.huggingface.co/rows?"
DATASET = "lmarena-ai/leaderboard-dataset"
ESFUERZOS = ("low", "medium", "high", "xhigh", "max")
DIAS_AVISO, DIAS_VENCE = 3, 21        # medidas de Arena (se publican a diario): a los 3 días sin una nueva avisa; a los 21 no se usa más
DIAS_LECTURA = 14                     # una lectura hecha a mano vence a las dos semanas aunque nadie la toque
MAX_PAGINAS = 10
PLAZO = 120                           # segundos para bajar una tabla entera
MAX_FILAS = 500                       # combinaciones de modelo y esfuerzo que se miran como mucho
MIN_FILAS = 10                        # menos que esto es una respuesta rota: se conserva la anterior
ID_OK = re.compile(r"[a-z][a-z0-9.-]{1,60}")
ALIAS_OK = re.compile(r"[a-z]{2,20}")     # el radar se baja de internet: un alias raro no llega a la línea «Ruteo:»


# --------------------------------------------------------------------------- #
# Leer la fuente
# --------------------------------------------------------------------------- #
def partir_nombre(nombre):
    """«GPT-6.3 Astra (Medium)» → ('gpt-6.3-astra', 'medium'). Sin esfuerzo declarado o con uno desconocido: None."""
    m = re.match(r"^(.+?)\s*\(([A-Za-z]+)\)$", str(nombre or "")[:81].strip()) if len(str(nombre or "")) <= 80 else None
    if not m or m.group(2).lower() not in ESFUERZOS:
        return None
    ident = re.sub(r"\s+", "-", m.group(1).strip().lower())
    if ident.startswith("claude-"):
        ident = ident.replace(".", "-")          # así se escriben los ids de esa API; no cambia ningún puntaje
    return (ident, m.group(2).lower()) if ID_OK.fullmatch(ident) else None


def _num(v):
    try:
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    except OverflowError:        # un entero con cientos de cifras
        return None


def _tabla(traer, config):
    """La tabla entera de la última publicación, de a 100 filas (se filtra acá: el filtro del servidor tarda y a veces se corta)."""
    filas, limite = [], time.monotonic() + PLAZO
    for i in range(MAX_PAGINAS):
        if time.monotonic() > limite:
            raise ValueError("la fuente tardó demasiado")
        url = FUENTE_ARENA + urllib.parse.urlencode({"dataset": DATASET, "config": config, "split": "latest", "offset": i * 100, "length": 100})
        try:
            d = traer(url)
        except OSError:          # incluye el corte por tiempo: un reintento y listo
            d = traer(url)
        r = [x.get("row") or {} for x in (d or {}).get("rows") or []]
        if len(r) > 100:
            raise ValueError("la fuente mandó más filas de las pedidas")
        filas += r
        if len(r) < 100:
            break
    return filas


def bajar(traer, categorias):
    """{'fecha', 'filas': {categoría: [fila]}}. El puntaje sale de la tabla por tipo de trabajo y el costo de la general, que es
    la única que lo trae: es la mediana de US$ por tarea de ese modelo a ese esfuerzo. ValueError si la respuesta no sirve."""
    costo = {}
    for r in _tabla(traer, "agent"):
        c = _num(r.get("cost_per_task_p50"))
        if r.get("category") == "overall" and c and c > 0:
            costo[r.get("model_name")] = c
    tabla = _tabla(traer, "agent_task_outcome")
    out, fechas = {}, set()
    for cat in categorias:
        if not re.match(r"^[a-z_]{2,20}$", str(cat)):
            continue
        filas = []
        for r in tabla:
            if r.get("category") != cat:
                continue
            n, p, a, b = partir_nombre(r.get("model_name")), _num(r.get("index_score")), \
                _num(r.get("index_score_ci_lower")), _num(r.get("index_score_ci_upper"))
            if not n or None in (p, a, b) or not a <= p <= b or r.get("model_name") not in costo:
                continue
            filas.append({"modelo": n[0], "esfuerzo": n[1], "puntaje": round(p, 1), "error": round((b - a) / 3.92, 2),
                          "costo": round(costo[r["model_name"]], 4)})
            fechas.add(str(r.get("leaderboard_publish_date"))[:10])
        if len(filas) < MIN_FILAS:
            raise ValueError("solo %d filas con puntaje, esfuerzo y costo en «%s»" % (len(filas), cat))
        out[cat] = filas
    if not out or not all(_fecha(f) for f in fechas):
        raise ValueError("respuesta sin categorías o sin fecha")
    return {"fuente": "Arena (Hugging Face, CC-BY-4.0)", "fecha": max(fechas), "filas": out}


# --------------------------------------------------------------------------- #
# Archivos locales
# --------------------------------------------------------------------------- #
def _fecha(t):
    try:
        return datetime.strptime(str(t)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _leer(ruta):
    try:
        ruta = Path(ruta)
        if not ruta.is_file() or ruta.stat().st_size > 2 * 1024 * 1024:
            return {}
        d = json.loads(ruta.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _filas_sanas(filas):
    out, vistas = [], set()
    for f in filas if isinstance(filas, list) else []:
        if not isinstance(f, dict) or len(out) >= MAX_FILAS or (str(f.get("modelo")), str(f.get("esfuerzo"))) in vistas:
            continue
        p, c, e = _num(f.get("puntaje")), _num(f.get("costo")), _num(f.get("error", 0))
        if p is None or not c or c <= 0 or e is None or e < 0 or f.get("esfuerzo") not in ESFUERZOS \
                or not ID_OK.fullmatch(str(f.get("modelo", ""))):
            continue
        vistas.add((f["modelo"], f["esfuerzo"]))
        out.append({"modelo": f["modelo"], "esfuerzo": f["esfuerzo"], "puntaje": p, "costo": c, "error": e})
    return out


def actualizar(R, radar, traer, base):
    """Baja las medidas y las guarda. Devuelve el texto para el informe; '' si el radar no pide ninguna."""
    cats = sorted({str(e.get("medida")) for e in _etapas(radar) if e.get("medida")})
    if not cats:
        return ""
    nuevo = bajar(traer, cats)
    if _fecha(nuevo["fecha"]) > R.hoy() + timedelta(days=1):      # un día de tolerancia por el huso horario
        raise ValueError("la fuente trae una fecha futura")
    R._escribir_atomico(Path(base) / "radar" / "medidas.json", json.dumps(nuevo, ensure_ascii=False, indent=1))
    return "Medidas por esfuerzo al día (%s, del %s)." % (nuevo["fuente"], nuevo["fecha"])


# --------------------------------------------------------------------------- #
# Qué filas se pueden usar
# --------------------------------------------------------------------------- #
def _conf(radar):
    return (radar.get("ruteo_claude") or {}).get("medidas") or {}


def _etapas(radar):
    return [e for e in ((radar.get("ruteo_claude") or {}).get("etapas") or []) if isinstance(e, dict)]


def modelos_codex():
    """{id: [niveles de esfuerzo]} que Codex dejó en ~/.codex/models_cache.json (solo lectura, nunca la red), o None si
    no se puede leer. Sirve para no pasarle a `codex exec` un modelo o esfuerzo que no existe."""
    home = os.environ.get("CODEX_HOME", "").strip()
    base = Path(home) if home and os.path.isabs(home) else Path.home() / ".codex"
    try:
        ruta = base / "models_cache.json"
        if not ruta.is_file() or ruta.stat().st_size > 4_000_000:
            return None
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        res = {}
        for m in datos.get("models", []):
            slug = m.get("slug") if isinstance(m, dict) else None
            if isinstance(slug, str) and ID_OK.fullmatch(slug):
                res[slug] = [x.get("effort") for x in m.get("supported_reasoning_levels") or []
                             if isinstance(x, dict) and isinstance(x.get("effort"), str)]
        return res or None
    except Exception:            # una lista rara es como no tener lista: nunca frena a quien la pide
        return None


def _versiones(R, radar, filas):
    """{modelo: (familia, versión, última conocida, ¿más nueva que la del radar?)}. Una versión medida más nueva que la del radar
    pasa a ser la última: así un modelo recién salido entra solo, sin esperar a que alguien apruebe la lista de vigentes."""
    familias = (radar.get("fuentes_auto") or {}).get("familias") or []
    vigente, medida = {}, {}
    for v in R.vigentes_por_familia(radar).values():
        fam = R.familia_de(v.get("modelo_api"), familias)
        if fam:
            vigente[fam[0]["id"]] = R._comparable(fam[1])
    for f in filas:
        fam = R.familia_de(f["modelo"], familias)
        if fam:
            medida[f["modelo"]] = (fam[0]["id"], R._comparable(fam[1]))
    ultima = dict(vigente)
    for i, v in medida.values():
        ultima[i] = max(v, ultima.get(i, v))
    return {m: (i, v, ultima[i], i in vigente and v > vigente[i]) for m, (i, v) in medida.items()}


def usables(R, radar, filas):
    """Filas que se pueden ejecutar hoy, cada una con su programa (`ia`) y el nombre con que se lo pide (`pedir`).
    - Lo que se pide por alias (siempre corre el último) solo vale si la medida es de la última versión.
    - Codex: lo que su propia lista ofrece en esta computadora, a ese esfuerzo; ahí entra solo un modelo recién salido.
    - El resto (o Codex sin lista): los vigentes del radar y los de `niveles`. Sin forma de saber si el plan trae el nuevo, no entra.
    - Un esfuerzo, un modelo o una familia «a pedido» queda afuera."""
    conf = _conf(radar)
    programas = [(str(p.get("empieza")), str(p.get("ia"))) for p in conf.get("programas") or [] if isinstance(p, dict)]
    pedido = {str(x) for x in conf.get("a_pedido") or []}
    vig = R.vigentes_por_familia(radar)
    ids = {str(v.get("modelo_api")) for v in vig.values()}
    for tabla in ((radar.get("ruteo_claude") or {}).get("niveles") or {}).values():
        ids |= {str(m) for m in (tabla or {}).values()}
    ofrece = {"Codex": modelos_codex()}
    vers = _versiones(R, radar, filas)
    out = []
    for f in filas:
        ia = next((i for pre, i in programas if f["modelo"].startswith(pre)), None)
        fam, v, ultima, _ = vers.get(f["modelo"], (None, None, None, False))
        if not ia or pedido & {f["esfuerzo"], f["modelo"], fam}:
            continue
        alias = (vig.get(fam) or {}).get("alias")
        lista = ofrece.get(ia)
        if alias:
            sirve = v == ultima
        elif lista is not None:
            sirve = f["modelo"] in lista and (not lista[f["modelo"]] or f["esfuerzo"] in lista[f["modelo"]])
        else:
            sirve = f["modelo"] in ids
        if sirve and (not alias or ALIAS_OK.fullmatch(str(alias))):
            out.append(dict(f, ia=ia, pedir=alias or f["modelo"]))
    return out


def lectura_vigente(lectura, diarias, altas, hoy):
    """¿La lectura hecha a mano sigue valiendo? (sí/no, aviso). `altas` = {modelo vigente: fecha en que salió}.
    Vence a los DIAS_LECTURA días, o antes: el día en que la medida diaria ya trae un modelo que salió después de la lectura.
    Si salió uno nuevo y todavía nadie lo midió, la lectura sigue y avisa."""
    f = _fecha(lectura.get("fecha"))
    if f is None or f > hoy:
        return False, "la lectura no tiene una fecha válida"
    if (hoy - f).days > DIAS_LECTURA:
        return False, "la lectura del %s venció: conviene releerla" % f.isoformat()
    leidos = {x["modelo"] for x in _filas_sanas(lectura.get("filas"))}
    nuevos = sorted(m for m, alta in altas.items() if m not in leidos and _fecha(alta) and _fecha(alta) > f)
    if not nuevos:
        return True, ""
    medidos = {x["modelo"] for x in diarias}
    return not any(m in medidos for m in nuevos), "salió %s después de la lectura del %s: conviene releerla" % (", ".join(nuevos[:3]), f.isoformat())


def medidas_para(R, radar, etapa, base):
    """{'filas', 'topes', 'empate', 'fuente', 'fecha', 'avisos'} para la etapa, o None si no hay nada que sirva."""
    cat = str(etapa.get("medida") or "")
    if not cat:
        return None
    hoy, conf, avisos = R.hoy(), _conf(radar), []
    relevo = _num(conf.get("relevo")) or 1.0
    carpeta = Path(base) / "radar"
    d = _leer(carpeta / "medidas.json")
    f = _fecha(d.get("fecha"))
    diarias = []
    if f and f <= hoy + timedelta(days=1):
        dias = (hoy - f).days
        if dias <= DIAS_VENCE:
            diarias = usables(R, radar, _filas_sanas((d.get("filas") or {}).get(cat)))
            if dias > DIAS_AVISO:
                avisos.append("medidas de hace %d días" % dias)
    lecturas = _leer(carpeta / "lecturas.json")
    if not lecturas and (carpeta / "lecturas.json").exists():
        avisos.append("lecturas.json no se puede leer")
    lec = lecturas.get(cat)
    if isinstance(lec, dict):
        altas = {v["modelo_api"]: v.get("alta") for v in R.vigentes_por_familia(radar).values() if ID_OK.fullmatch(str(v.get("modelo_api")))}
        altas.update({m: hoy.isoformat() for m, v in _versiones(R, radar, diarias).items() if v[3]})   # medido y más nuevo que la lista
        sirve, motivo = lectura_vigente(lec, diarias, altas, hoy)
        filas = usables(R, radar, _filas_sanas(lec.get("filas")))
        if sirve and len({f["ia"] for f in filas}) < 2:
            sirve, motivo = False, "la lectura trae una sola marca y no compara nada: no se usa"
        if sirve and filas and _topes(lec.get("topes")):
            avisos = [motivo] if motivo else []        # la edad de la medida diaria no importa si manda la lectura
            return {"filas": filas, "topes": _topes(lec["topes"]), "empate": _num(lec.get("empate")) or 0.0, "relevo": relevo,
                    "fuente": R._limpio(lec.get("fuente"), 60), "fecha": str(lec["fecha"])[:10], "avisos": avisos}
        avisos.append(motivo or "la lectura no se pudo usar")
    topes = _topes(conf.get("topes"))
    if not diarias or not topes:
        return None
    return {"filas": diarias, "topes": topes, "empate": 0.0, "relevo": relevo, "fuente": "Arena", "fecha": d["fecha"][:10], "avisos": avisos}


def aviso_apertura(R, radar, base):
    """Lo que la persona tiene que saber al abrir Claude: su lectura venció (o está por quedar atrás) o la medida diaria no llega.
    '' si está todo al día. Es la única vía por la que se entera: la línea «Ruteo:» la lee Claude, no ella."""
    for e in _etapas(radar):
        if not e.get("medida"):
            continue
        m = medidas_para(R, radar, e, base)
        if m is None:
            hay = (Path(base) / "radar" / "medidas.json").exists() or (Path(base) / "radar" / "lecturas.json").exists()
            return "para «%s» no hay mediciones al día: el ruteo usa el orden escrito a mano. Contáselo a la persona en una línea" % e["id"] if hay else ""
        if m["avisos"]:
            return "para «%s», %s. Hoy decide %s del %s. Contáselo a la persona en una línea" % (e["id"], "; ".join(m["avisos"]), m["fuente"], m["fecha"])
    return ""


def _topes(t):
    t = t if isinstance(t, dict) else {}
    out = {n: _num(t.get(n)) for n in ("N1", "N2", "N3")}
    return out if all(v and v > 0 for v in out.values()) and out["N1"] <= out["N2"] <= out["N3"] else None


# --------------------------------------------------------------------------- #
# La regla
# --------------------------------------------------------------------------- #
def supera(a, b, empate=0.0):
    """¿`a` rinde más que `b` por encima del margen de error de la diferencia (95 %)?"""
    return a["puntaje"] - b["puntaje"] > max(empate, 1.96 * math.hypot(a["error"], b["error"]))


def _orden(f):
    """De más barata a más cara; a igual costo, la que más rinde. El empate exacto lo corta un número sacado del nombre, que no
    favorece a ninguna marca (el orden alfabético sí: «claude» va antes que «gpt»)."""
    return f["costo"], -f["puntaje"], hashlib.sha256(("%s/%s" % (f["modelo"], f["esfuerzo"])).encode()).hexdigest()


def escalera(filas, tope=float("inf"), empate=0.0):
    """[(fila, US$ por punto extra)] desde la más barata hasta donde llega el tope. El orden de entrada no influye."""
    if not filas:
        return []
    e = min(filas, key=_orden)
    out = [(e, 0.0)]
    while True:
        s = [((f["costo"] - e["costo"]) / (f["puntaje"] - e["puntaje"]), _orden(f), f) for f in filas if supera(f, e, empate)]
        if not s:
            return out
        p, _, f = min(s, key=lambda x: x[:2])
        if p > tope:
            return out
        e = f
        out.append((f, max(p, 0.0)))


def elegir(medidas, nivel, ias):
    """La fila que toca para ese nivel entre los programas `ias`, o None si no hay una medida que lo resuelva.
    El nivel fija la calidad que se espera (la del ganador entre TODAS las marcas). Si lo que hay a mano rinde claramente menos:
    va lo más barato que sí llega, si no cuesta más de `relevo` veces lo que el ganador; si cuesta más → None (ni se baja la calidad
    ni se gasta de más: decide el orden del radar); si nada de lo que hay llega → lo que más rinde de lo que hay, con los mismos
    empates y el mismo límite de costo."""
    pasos = lambda filas: escalera(filas, medidas["topes"][nivel], medidas["empate"])
    a_mano = [f for f in medidas["filas"] if f["ia"] in ias]
    if not a_mano:
        return None
    vara, toca = pasos(medidas["filas"])[-1][0], pasos(a_mano)[-1][0]
    llegan = [f for f in a_mano if not supera(vara, f, medidas["empate"])]
    if not llegan:
        pagables = [f for f in a_mano if f["costo"] <= medidas["relevo"] * vara["costo"]]
        return escalera(pagables or a_mano, empate=medidas["empate"])[-1][0]
    f = toca if toca in llegan else min(llegan, key=_orden)
    if f["costo"] <= medidas["relevo"] * vara["costo"]:
        return f
    otras = [x for x in (elegir(medidas, nivel, {ia}) for ia in sorted(ias)) if x] if len(ias) > 1 else []
    return escalera(otras, empate=medidas["empate"])[-1][0] if otras else None      # que una llegue pero cara no deja afuera a las demás


def texto(R, radar, base):
    """Lo que imprime `radar.py medidas`: por etapa con medida, la escalera de hoy y qué toca en cada nivel."""
    out = []
    for e in _etapas(radar):
        if not e.get("medida"):
            continue
        m = medidas_para(R, radar, e, base)
        if m is None:
            out.append("%s: sin medidas que sirvan hoy; vale el orden escrito en el radar (radar.py actualizar)" % e.get("id"))
            continue
        out.append("%s — %s, del %s%s" % (e.get("id"), m["fuente"], m["fecha"], " · " + " · ".join(m["avisos"]) if m["avisos"] else ""))
        for f, p in escalera(m["filas"], empate=m["empate"]):
            out.append("  %-20s %-7s puntaje %7.1f · US$%.2f por tarea%s" % (
                f["modelo"], f["esfuerzo"], f["puntaje"], f["costo"], " · US$%.4f por punto extra" % p if p else ""))
        ias = {f["ia"] for f in m["filas"]}
        for n in ("N1", "N2", "N3"):
            f = elegir(m, n, ias)
            out.append("  %s (tope US$%s por punto) → %s %s" % (n, m["topes"][n], f["modelo"], f["esfuerzo"]))
    return "\n".join(out) or "Ninguna etapa del radar pide medidas."
