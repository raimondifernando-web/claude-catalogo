#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""saldos-ia.py — saldo y estado de las IA de pago por uso de CADA persona, con su edad, para el panel «Uso y actividad»
(plugin paneles) y el radar (radar.py lee <CEREBRO_HOME o ~/.cerebro>/saldos-ia.json).

Uso: saldos-ia.py leer | auto | estado [--json] | saldo perplexity <US$> [--fecha AAAA-MM-DD] [--cargado <US$>] | reactivar perplexity
  leer   → consulta lo que se puede consultar GRATIS con las llaves que la persona ya cargó y deja saldos-ia.json:
           · Perplexity (llave del plugin perplexity: llavero, servicio local.perplexity, cuenta api): pedido inválido a
             propósito, sin costo (Perplexity revisa el crédito antes que el formato). Estado ok/agotado; el monto no lo da
             ninguna API: se anota a mano con `saldo perplexity <US$>` (lo leés en console.perplexity.ai → Billing).
           · OpenRouter (solo si hay una llave de GESTIÓN en el llavero: servicio metodo-openrouter, cuenta gestion):
             GET /api/v1/credits, gratis → saldo = cargado − usado.
           · Claude API: no hay saldo por API. Se muestra lo gastado por `claude-api` en ESTA computadora (hoy y en el mes) y
             un estimado: el crédito anotado en claude-api (límites) menos todo lo gastado por claude-api.
           · Codex: el cupo sale de sus propios registros (~/.codex/sessions), sin red → cupo-codex.json.
           · Gemini API: no tiene consulta gratis del saldo; queda «sin dato».
           Sin llave, esa fila queda «sin dato»: nunca es un error.
  auto   → lo que corre el hook: como mucho cada 30 min, en segundo plano y sin imprimir nada (no frena la sesión).
  estado → lo guardado, recalculado ahora, sin llamar a nadie.
Reglas: un dato nunca se presenta como actual si es viejo (consulta de más de 3 h → «sin dato»; monto anotado a mano de más
de 48 h → «sin lectura reciente», con su edad). Las llaves salen del almacén del sistema a la memoria y de ahí solo a la
cabecera hacia el servidor oficial; nunca se imprimen, guardan ni van en argumentos de comando. No sigue redirecciones.
Si saldos-ia.json o cupo-codex.json los escribe OTRO programa en esta computadora, no los pisa.
Solo biblioteca estándar: Mac, Windows y Linux, Python 3.9+.

Disparador: automático — hooks SessionStart y Stop del plugin metodo (`auto`, cada 30 min como mucho); también a mano.
Prueba: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_saldos_ia.py" -v
"""
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# Windows: la consola usa cp1252 y los ✓/✗ y acentos hacían caer el script; se fuerza UTF-8 en entrada y salida.
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

AQUI = os.path.dirname(os.path.realpath(__file__))
ESCRITOR = "metodo/saldos-ia"

# Modo prueba: solo si SALDOS_IA_PRUEBA_URL apunta EXACTAMENTE a 127.0.0.1. En ese modo las llaves salen de variables de
# prueba y no se toca el almacén del sistema. Cualquier otro host corta: una llave real nunca puede salir hacia otro servidor.
_PRUEBA_URL = os.environ.get("SALDOS_IA_PRUEBA_URL")
if _PRUEBA_URL:
    from urllib.parse import urlsplit
    try:
        _host = urlsplit(_PRUEBA_URL).hostname
    except ValueError:
        _host = None
    if _host != "127.0.0.1":
        print("Falta: SALDOS_IA_PRUEBA_URL solo se acepta hacia 127.0.0.1 (modo prueba) ✗")
        sys.exit(1)
PRUEBA = bool(_PRUEBA_URL)

URL_OR = (_PRUEBA_URL or "https://openrouter.ai") + "/api/v1/credits"
URL_PX = (_PRUEBA_URL or "https://api.perplexity.ai") + "/v1/responses"
LLAVES = {"perplexity": ("local.perplexity", "api"), "openrouter": ("metodo-openrouter", "gestion")}
SONDA_VIGENTE_S = 3 * 3600
LECTURA_VIGENTE_S = 48 * 3600
CADA_S = 30 * 60
CANDADO_VIEJO_S = 180
CODEX_VIGENTE_S = 24 * 3600
SALDO_BAJO = 1.00
NOMBRES = {"gemini": "Gemini API", "openrouter": "OpenRouter", "perplexity": "Perplexity", "claude": "Claude API"}
RE_CLAVES = re.compile(r"(?:AIza[0-9A-Za-z_\-]{20,}|sk-or-[0-9A-Za-z_\-]{10,}|pplx-[0-9A-Za-z]{10,}|sk-ant-[0-9A-Za-z_\-]{10,})")


# ---------------------------------------------------------------------------------------------- dónde
def cerebro():
    """La misma carpeta que lee radar.py: CEREBRO_HOME o ~/.cerebro."""
    c = os.environ.get("CEREBRO_HOME", "").strip()
    # Solo una ruta absoluta (igual que el panel): una relativa escribiría dentro de la carpeta del proyecto.
    return Path(c) if c and os.path.isabs(c) else Path.home() / ".cerebro"


def config_claude():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))


def resumen_ruta():
    return cerebro() / "saldos-ia.json"


def estado_ruta():
    """Lo propio de este programa (sondas y montos anotados a mano), aparte de cualquier otro archivo de la carpeta."""
    return cerebro() / "saldos-ia-metodo.json"


def candado_ruta():
    return cerebro() / "saldos-ia.candado"


def codex_ruta():
    return cerebro() / "cupo-codex.json"


def gasto_claude_ruta():
    return config_claude() / "metodo" / "claude-api" / "gasto.jsonl"


def limites_claude_ruta():
    return config_claude() / "metodo" / "claude-api.json"


def gasto_perplexity_rutas():
    # El contador del plugin perplexity anota en CEREBRO_HOME, o en ~/.cerebro si existe, o en <config>/metodo/.
    return [cerebro() / "perplexity-gasto.jsonl", config_claude() / "metodo" / "perplexity-gasto.jsonl"]


# ---------------------------------------------------------------------------------------------- archivos
def leer_json(p, tope=262144):
    try:
        with open(p, encoding="utf-8") as f:
            crudo = f.read(tope + 1)
        if len(crudo) > tope:
            return {}
        d = json.loads(crudo)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def asegurar_carpeta(c):
    """La carpeta, en 0700 si la crea este programa (una que ya existe no se toca)."""
    c = Path(c)
    if not c.exists():
        c.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            c.chmod(0o700)
        except OSError:
            pass


def guardar(p, d):
    """Atómico y nacido en 0600; la carpeta, en 0700 si la crea."""
    p = Path(p)
    asegurar_carpeta(p.parent)
    tmp = p.with_name(".%s.%d.%s.tmp" % (p.name, os.getpid(), os.urandom(6).hex()))
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1, ensure_ascii=False))
        f.flush()
        os.fsync(f.fileno())
    os.replace(str(tmp), str(p))
    try:
        p.chmod(0o600)
    except OSError:
        pass


def es_propio(p):
    """Un archivo que no existe o que escribió este programa. Uno de otro programa (por ejemplo, otro escritor de saldos
    de la persona) no se pisa nunca."""
    p = Path(p)
    if not p.exists():
        return True
    return leer_json(p).get("escritor") == ESCRITOR


# ---------------------------------------------------------------------------------------------- textos
def edad_txt(seg):
    seg = max(0, int(seg))
    if seg < 90 * 60:
        return "%d min" % max(1, round(seg / 60))
    if seg < 48 * 3600:
        return "%d h" % round(seg / 3600)
    return "%d d" % round(seg / 86400)


def usd(x):
    return ("-" if x < 0 else "") + "US$%.2f" % abs(x)


def mensaje(texto, k):
    """Lo que dijo el servidor, recortado y sin nada con forma de llave."""
    try:
        m = json.loads(texto).get("error", {})
        m = m.get("message", "") if isinstance(m, dict) else str(m)
    except Exception:
        m = texto
    m = " ".join(str(m).split())
    if k:
        m = m.replace(k, "***")
    return RE_CLAVES.sub("***", m)[:160]


# ---------------------------------------------------------------------------------------------- el contrato del panel
def panel(sonda, saldo, saldo_ts, ahora=None, saldo_automatico=False):
    """estado ok|agotado|sin dato, color verde|amarillo|rojo|gris, texto, saldo (solo si está vigente), saldo_ultimo,
    edades y valido_hasta_epoch. saldo_automatico: el monto vino de la API en la misma consulta (OpenRouter)."""
    ahora = time.time() if ahora is None else ahora
    sonda = sonda or {}
    s_ep = sonda.get("epoch")
    s_edad = None if not s_ep else ahora - s_ep
    if s_edad is None:
        estado, motivo = "sin dato", "todavía no se consultó"
    elif s_edad > SONDA_VIGENTE_S:
        estado, motivo = "sin dato", "la última consulta es de hace %s" % edad_txt(s_edad)
    elif sonda.get("resultado") in ("ok", "agotado"):
        estado, motivo = sonda["resultado"], sonda.get("motivo", "")
    else:
        estado, motivo = "sin dato", sonda.get("motivo") or "la consulta no pudo decidir"
    l_edad = None if (saldo is None or not saldo_ts) else ahora - saldo_ts
    tope = SONDA_VIGENTE_S if saldo_automatico else LECTURA_VIGENTE_S
    vigente = l_edad is not None and l_edad <= tope
    if saldo_automatico and estado == "sin dato":
        vigente = False
    if vigente and ((estado == "ok" and saldo <= 0) or (estado == "agotado" and saldo > 0)):
        vigente = False
    ult = "" if l_edad is None else " (último saldo: %s hace %s)" % (usd(saldo), edad_txt(l_edad))
    if estado == "agotado":
        color, texto = "rojo", "AGOTADO · sin crédito (consultado hace %s)%s" % (edad_txt(s_edad), ult)
    elif estado == "ok":
        if vigente:
            color = "amarillo" if saldo < SALDO_BAJO else "verde"
            texto = "ok · saldo %s (%s hace %s)" % (usd(saldo), "consultado" if saldo_automatico else "leído", edad_txt(l_edad))
        elif l_edad is None:
            color, texto = "amarillo", "ok · saldo sin leer (no hay API: se lee en el panel del proveedor)"
        else:
            color, texto = "amarillo", "ok · saldo sin lectura reciente%s" % ult
    else:
        color, texto = "gris", "sin dato · %s%s" % (motivo, ult)
    return {"estado": estado, "color": color, "texto": texto, "motivo": motivo,
            "saldo": saldo if vigente else None, "saldo_vigente": bool(vigente), "saldo_ultimo": saldo,
            "saldo_edad_s": None if l_edad is None else int(l_edad),
            "sonda_edad_s": None if s_edad is None else int(s_edad),
            "calculado_epoch": int(ahora),
            "valido_hasta_epoch": int(s_ep + SONDA_VIGENTE_S) if s_ep else int(ahora)}


# ---------------------------------------------------------------------------------------------- las llaves (por referencia)
def _almacen():
    if sys.platform == "darwin":
        return "macos"
    if os.name == "nt":
        return "windows"
    if shutil.which("secret-tool"):
        return "secret-tool"
    return None


def clave(prov):
    """La llave de la persona, leída en el último momento, o None. Nunca se imprime ni se guarda."""
    if PRUEBA:
        return os.environ.get("SALDOS_IA_CLAVE_" + prov.upper()) or None
    servicio, cuenta = LLAVES[prov]
    a = _almacen()
    try:
        if a == "macos":
            r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", servicio, "-a", cuenta, "-w"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=20)
        elif a == "secret-tool":
            r = subprocess.run([shutil.which("secret-tool") or "secret-tool", "lookup", "service", servicio, "account", cuenta],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=20)
        elif a == "windows":
            if AQUI not in sys.path:
                sys.path.insert(0, AQUI)
            import claude_api_base  # Administrador de credenciales (CredReadW), el mismo del paquete
            v = claude_api_base.win_leer(servicio).strip()
            return v or None
        else:
            return None
    except Exception:
        return None
    v = r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""
    return v or None


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirección rechazada", headers, fp)


_ABRIR = urllib.request.build_opener(_SinRedirecciones).open


def pedir(url, k, cuerpo=None):
    """(código, texto) sin seguir redirecciones; (None, motivo) si no hubo conexión."""
    h = {"content-type": "application/json", "authorization": "Bearer " + k, "user-agent": "metodo-saldos-ia/1"}
    req = urllib.request.Request(url, data=None if cuerpo is None else json.dumps(cuerpo).encode(),
                                 method="GET" if cuerpo is None else "POST", headers=h)
    try:
        with _ABRIR(req, timeout=20) as r:
            return r.status, r.read(4000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return e.code, "redirección rechazada (para no reenviar la llave)"
        try:
            return e.code, (e.read(4000).decode("utf-8", "ignore") if e.fp else "")
        except Exception:
            return e.code, ""
    except Exception:
        return None, "sin conexión"


# ---------------------------------------------------------------------------------------------- sondas (gratis)
def sonda_openrouter(ahora):
    """(sonda, saldo) o (None, None) si no hay llave de gestión: esa fila queda «sin dato» en el panel."""
    k = clave("openrouter")
    if not k:
        return None, None
    codigo, texto = pedir(URL_OR, k)
    msg = mensaje(texto, k)
    del k
    base = {"epoch": int(ahora), "http": codigo}
    if codigo == 200:
        try:
            d = json.loads(texto)["data"]
            total, usado = float(d["total_credits"]), float(d["total_usage"])
        except Exception:
            return {**base, "resultado": "sin dato", "motivo": "respuesta de OpenRouter sin los números esperados"}, None
        saldo = round(total - usado, 4)
        return {**base, "resultado": "agotado" if saldo <= 0 else "ok", "motivo": "",
                "total_credits": total, "total_usage": usado}, saldo
    if codigo is None:
        return {**base, "resultado": "sin dato", "motivo": "sin conexión con OpenRouter"}, None
    if codigo in (401, 403):
        return {**base, "resultado": "sin dato", "motivo": "OpenRouter rechazó la llave de gestión (%d: %s)" % (codigo, msg[:60])}, None
    return {**base, "resultado": "sin dato", "motivo": "respuesta inesperada de OpenRouter (HTTP %s)" % codigo}, None


def sonda_perplexity(ahora):
    """Pedido inválido a propósito (cuerpo vacío) a la Agent API: no se cobra. Con crédito: 400 de formato; sin crédito:
    401/402 «insufficient_quota»; llave falsa: 401 invalid_api_key. None si no hay llave."""
    k = clave("perplexity")
    if not k:
        return None
    codigo, texto = pedir(URL_PX, k, {})
    msg = mensaje(texto, k)
    agotado = "insufficient_quota" in texto or re.search(r"exceeded your current quota|add credits", msg, re.I)
    del k
    base = {"epoch": int(ahora), "http": codigo}
    if codigo is None:
        return {**base, "resultado": "sin dato", "motivo": "sin conexión con Perplexity"}
    if agotado and codigo in (401, 402, 403, 429):
        return {**base, "resultado": "agotado", "motivo": msg}
    if codigo in (400, 422):
        return {**base, "resultado": "ok", "motivo": "la llave tiene crédito (pedido de prueba rechazado por formato, sin costo)"}
    if codigo in (401, 403):
        return {**base, "resultado": "sin dato", "motivo": "Perplexity rechazó la llave (HTTP %d)" % codigo}
    if codigo == 200:
        # Si Perplexity aceptara (y cobrara) el pedido vacío, repetirlo cada 30 min sería gasto: se suspende la consulta.
        return {**base, "resultado": "sin dato", "suspender": True,
                "motivo": "Perplexity aceptó el pedido de prueba: la consulta queda suspendida (reactivar: saldos-ia.py reactivar perplexity)"}
    return {**base, "resultado": "sin dato", "motivo": "respuesta inesperada de Perplexity (HTTP %s)" % codigo}


# ---------------------------------------------------------------------------------------------- Claude API (local)
def _registros_claude():
    try:
        with open(gasto_claude_ruta(), encoding="utf-8") as f:
            lineas = f.read(8 * 1024 * 1024).splitlines()
    except OSError:
        return None
    regs = []
    for ln in lineas:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if isinstance(o, dict):
            regs.append(o)
    return regs


def _usd(o):
    v = o.get("usd")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and 0 < v < 1e6 else 0.0


def gasto_claude(ahora):
    """{hoy_usd, mes_usd, total_usd} de lo que anotó claude-api en esta computadora, o None sin registro. Igual que el
    propio claude-api: una reserva sin cerrar (corrida cortada de golpe) cuenta su peor caso."""
    regs = _registros_claude()
    if regs is None:
        return None
    hoy = time.strftime("%Y-%m-%d", time.localtime(ahora))
    cerradas = {str(r.get("reserva")) for r in regs if r.get("tipo") != "reserva" and r.get("reserva")}
    h = m = t = 0.0
    for r in regs:
        if r.get("tipo") == "reserva" and str(r.get("id")) in cerradas:
            continue
        u = _usd(r)
        f = str(r.get("fecha", ""))
        t += u
        if f[:7] == hoy[:7]:
            m += u
            if f[:10] == hoy:
                h += u
    return {"hoy_usd": round(h, 2), "mes_usd": round(m, 2), "total_usd": round(t, 2)}


def credito_claude():
    """(crédito anotado en claude-api, cuándo se anotó) o None. Solo se lee: nunca se crea el archivo de límites."""
    p = limites_claude_ruta()
    d = leer_json(p)
    try:
        c = float(d["credito_usd"])
        ep = p.stat().st_mtime
    except Exception:
        return None
    return (c, ep) if 0 < c < 1e6 else None


def panel_claude(ahora):
    """Fila de Claude API: no hay saldo por API, solo lo gastado por claude-api en esta computadora y un estimado."""
    g = gasto_claude(ahora)
    cr = credito_claude()
    fila = {"estado": "ok" if (g or cr) else "sin dato", "color": "gris", "cuenta": False, "calculado_epoch": int(ahora),
            "sonda_edad_s": 0, "valido_hasta_epoch": int(ahora + SONDA_VIGENTE_S),
            "local_hoy_usd": None if g is None else g["hoy_usd"], "local_mes_usd": None if g is None else g["mes_usd"],
            "local_rotulo": "claude-api en esta computadora",
            "motivo": "" if (g or cr) else "todavía no se usó claude-api en esta computadora"}
    if cr:
        gastado = g["total_usd"] if g else 0.0
        fila.update(saldo_estimado_usd=round(max(0.0, cr[0] - gastado), 2), base_usd=round(cr[0], 2),
                    anotado_epoch=int(cr[1]), gastado_desde_usd=gastado,
                    base_fuente="crédito anotado en claude-api menos lo gastado por claude-api en esta computadora")
    if g:
        fila["texto"] = "en claude-api de esta computadora: hoy %s · mes %s" % (usd(g["hoy_usd"]), usd(g["mes_usd"]))
    else:
        fila["texto"] = "sin uso de claude-api en esta computadora"
    return fila


def gasto_perplexity(ahora):
    """«gastó ~US$X en 30 días · N consultas (estimado)» del contador del plugin perplexity, o None."""
    n, c, hubo = 0, 0.0, False
    for ruta in gasto_perplexity_rutas():
        try:
            with open(ruta, encoding="utf-8") as f:
                lineas = f.read(4 * 1024 * 1024).splitlines()[-5000:]
        except OSError:
            continue
        hubo = True
        for ln in lineas:
            try:
                o = json.loads(ln)
                ts = float(o["ts"])
            except Exception:
                continue
            if ahora - 30 * 86400 <= ts <= ahora + 60:
                n += 1
                v = o.get("costo_usd")
                c += v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e4 else 0
    if not hubo:
        return None
    return "gastó ~%s en 30 días · %d %s (estimado)" % (usd(c), n, "consulta" if n == 1 else "consultas")


# ---------------------------------------------------------------------------------------------- Codex (de sus registros)
_RE_VENTANA = re.compile(r'"(primary|secondary)"\s*:\s*\{([^{}]*)\}')


def cupo_codex(ahora):
    """{ts, pct?, resets_at?, five_hour?, seven_day?} del último registro de cupo de Codex, o None. Sin red, sin IA.
    Una ventana cuya renovación ya pasó no dice nada del cupo de hoy: se descarta."""
    base = os.environ.get("SALDOS_IA_CODEX_DIR") if PRUEBA else None
    base = Path(base) if base else Path.home() / ".codex" / "sessions"
    try:
        archivos = sorted(base.glob("*/*/*/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    except OSError:
        return None
    for f in archivos:
        ultima = None
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for linea in fh:
                    if '"rate_limits"' in linea:
                        ultima = linea
        except OSError:
            continue
        if not ultima:
            continue
        ts = None
        m = re.search(r'"timestamp"\s*:\s*"([0-9T:\-.]+)Z?"', ultima)
        if m:
            try:
                ts = datetime.datetime.strptime(m.group(1)[:19], "%Y-%m-%dT%H:%M:%S").replace(
                    tzinfo=datetime.timezone.utc).timestamp()
            except ValueError:
                ts = None
        if ts is None:
            try:
                ts = f.stat().st_mtime
            except OSError:
                ts = ahora
        out = {"ts": int(ts), "escritor": ESCRITOR}
        for _nombre, cuerpo in _RE_VENTANA.findall(ultima):
            try:
                pct = float(re.search(r'"used_percent"\s*:\s*([0-9.]+)', cuerpo).group(1))
            except (AttributeError, ValueError):
                continue
            r = re.search(r'"resets_at"\s*:\s*(\d+)', cuerpo)
            resets = int(r.group(1)) if r else None
            if resets is not None and resets <= ahora:
                continue
            if not 0 <= pct <= 100:
                continue
            w = re.search(r'"window_minutes"\s*:\s*(\d+)', cuerpo)
            minutos = int(w.group(1)) if w else None
            v = {"pct": int(round(pct))}
            if resets:
                v["resets_at"] = resets
            if minutos == 300:
                out["five_hour"] = v
            elif minutos == 10080:
                out["seven_day"] = v
            elif "pct" not in out:
                out.update(v)
        if any(k in out for k in ("pct", "five_hour", "seven_day")):
            return out
        return None
    return None


# ---------------------------------------------------------------------------------------------- armar y guardar
def leer(ahora=None):
    ahora = time.time() if ahora is None else ahora
    est = leer_json(estado_ruta())
    o = est.get("openrouter") or {}
    s, saldo = sonda_openrouter(ahora)
    if s is not None:
        o["sonda"] = s
        if saldo is not None:
            o.update(saldo_usd=saldo, leido_ts=int(ahora))
        est["openrouter"] = o
    else:
        est.pop("openrouter", None)        # sin llave: nada guardado que pueda parecer actual
    p = est.get("perplexity") or {}
    if p.get("suspendida"):
        sp = {"epoch": int(ahora), "http": None, "resultado": "sin dato",
              "motivo": "consulta suspendida porque Perplexity aceptó el pedido de prueba (reactivar: saldos-ia.py reactivar perplexity)"}
    else:
        sp = sonda_perplexity(ahora)
        if sp is not None and sp.pop("suspender", False):
            p["suspendida"] = True
    if sp is not None:
        p["sonda"] = sp
        est["perplexity"] = p
    elif not p.get("saldo_usd"):
        est.pop("perplexity", None)
    else:
        p.pop("sonda", None)
        est["perplexity"] = p
    est["escritor"] = ESCRITOR
    guardar(estado_ruta(), est)
    if es_propio(codex_ruta()):
        c = cupo_codex(ahora)
        if c:
            guardar(codex_ruta(), c)
    return resumir(ahora, est)


def resumir(ahora=None, est=None):
    """Arma saldos-ia.json (mismo contrato que lee el panel y radar.py). None si el archivo es de otro programa."""
    ahora = time.time() if ahora is None else ahora
    est = leer_json(estado_ruta()) if est is None else est
    prov = {}
    o = est.get("openrouter")
    if isinstance(o, dict) and o.get("sonda"):
        prov["openrouter"] = panel(o.get("sonda"), o.get("saldo_usd"), o.get("leido_ts"), ahora, True)
        tc = o["sonda"].get("total_credits")
        if isinstance(tc, (int, float)) and tc > 0:
            prov["openrouter"].update(base_usd=float(tc), base_fuente="créditos cargados")
    p = est.get("perplexity")
    if isinstance(p, dict) and (p.get("sonda") or p.get("saldo_usd")):
        prov["perplexity"] = panel(p.get("sonda"), p.get("saldo_usd"), p.get("leido_ts"), ahora)
        # Base = lo cargado (última recarga), nunca el saldo mismo: comparar el saldo contra sí mismo daba siempre 100 %.
        base = p.get("cargado_usd") if isinstance(p.get("cargado_usd"), (int, float)) else p.get("saldo_usd")
        if isinstance(base, (int, float)) and base > 0:
            prov["perplexity"].update(base_usd=float(base), base_fuente="cargados" if "cargado_usd" in p else "último saldo leído a mano")
        gp = gasto_perplexity(ahora)
        if gp:
            prov["perplexity"]["detalle"] = gp
    prov["claude"] = panel_claude(ahora)
    if not es_propio(resumen_ruta()):
        return None
    guardar(resumen_ruta(), {"escritor": ESCRITOR, "generado_epoch": int(ahora),
                             "generado": time.strftime("%Y-%m-%d %H:%M", time.localtime(ahora)),
                             "regla": "panel vence en valido_hasta_epoch: pasado eso, mostrar «sin dato»; nunca un número viejo como actual",
                             "proveedores": prov})
    return prov


def linea(prov):
    if prov is None:
        return "Saldos IA: los escribe otro programa en esta computadora; no los piso ✓"
    partes = []
    for k in ("gemini", "openrouter", "perplexity", "claude"):
        v = prov.get(k)
        partes.append("%s %s" % (NOMBRES[k], v["texto"] if v else "sin dato (sin llave o sin consulta gratis)"))
    return "Saldos IA: " + " · ".join(partes)


def anotar_saldo(prov, v, fecha=None, cargado=None):
    if prov != "perplexity":
        print("Falta: «saldo» solo es para perplexity (OpenRouter se lee solo) ✗")
        return 1
    try:
        monto = float(v.replace(",", "."))
    except ValueError:
        print("Falta: el monto no es un número ✗")
        return 1
    if not (0 <= monto < 1e6):
        print("Falta: monto fuera de rango ✗")
        return 1
    if fecha:
        try:
            ep = time.mktime(time.strptime(fecha + " 12:00", "%Y-%m-%d %H:%M"))
        except ValueError:
            print("Falta: la fecha va como AAAA-MM-DD ✗")
            return 1
        if ep > time.time():
            print("Falta: la fecha de lectura está en el futuro ✗")
            return 1
    else:
        ep = time.time()
    est = leer_json(estado_ruta())
    p = est.get("perplexity") or {}
    # Lo cargado: explícito con --cargado; si no, una lectura más alta que lo cargado es una recarga.
    if cargado is not None:
        try:
            c = float(str(cargado).replace(",", "."))
        except ValueError:
            c = float("nan")
        if not (math.isfinite(c) and 0 < c < 1e6):
            print("Falta: --cargado tiene que ser un número entre 0 y 1.000.000 ✗")
            return 1
        p["cargado_usd"] = c
    elif not isinstance(p.get("cargado_usd"), (int, float)):
        previo = p.get("saldo_usd") if isinstance(p.get("saldo_usd"), (int, float)) else 0
        p["cargado_usd"] = max(monto, previo)
    elif monto > p["cargado_usd"]:
        p["cargado_usd"] = monto
    p.update(saldo_usd=monto, leido_ts=int(ep), nota="leído en console.perplexity.ai (Billing)")
    est["perplexity"] = p
    est["escritor"] = ESCRITOR
    guardar(estado_ruta(), est)
    resumir()
    print("Saldo de Perplexity anotado: %s ✓" % usd(monto))
    return 0


# ---------------------------------------------------------------------------------------------- auto (hook)
def _toca_leer(ahora):
    if not es_propio(resumen_ruta()):
        return False
    gen = leer_json(resumen_ruta()).get("generado_epoch")
    return not (isinstance(gen, (int, float)) and 0 <= ahora - gen < CADA_S)


MARCA_CANDADO = "%d.%s" % (os.getpid(), os.urandom(6).hex())


def soltar_candado(marca):
    """Borra el candado solo si es el propio (otro proceso pudo tomarlo después de que este venciera)."""
    c = candado_ruta()
    try:
        with open(c, encoding="utf-8") as f:
            if f.read(64).strip() != marca:
                return
        c.unlink()
    except OSError:
        pass


def _tomar_candado(ahora):
    c = candado_ruta()
    try:
        if c.exists() and ahora - c.stat().st_mtime > CANDADO_VIEJO_S:
            c.unlink()
    except OSError:
        pass
    try:
        asegurar_carpeta(c.parent)
        fd = os.open(str(c), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(MARCA_CANDADO)
        return True
    except OSError:
        return False


def auto():
    """El hook: decide en milisegundos y, si toca, lanza `leer` en segundo plano. Nunca imprime ni falla."""
    ahora = time.time()
    if not _toca_leer(ahora) or not _tomar_candado(ahora):
        return 0
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen([sys.executable, "-I", os.path.realpath(__file__), "leer", "--silencioso", "--soltar-candado", MARCA_CANDADO], **kw)
    except OSError:
        soltar_candado(MARCA_CANDADO)
    return 0


def main(a):
    cmd = a[0] if a else "estado"
    if cmd == "auto":
        try:
            return auto()
        except Exception:
            return 0
    if cmd == "leer":
        try:
            prov = leer()
        finally:
            if "--soltar-candado" in a:
                i = a.index("--soltar-candado")
                if i + 1 < len(a):
                    soltar_candado(a[i + 1])
        if "--silencioso" not in a:
            print(linea(prov))
        return 0
    if cmd == "estado":
        prov = resumir()
        print(json.dumps(prov, ensure_ascii=False) if "--json" in a else linea(prov))
        return 0
    if cmd == "reactivar" and a[1:2] == ["perplexity"]:
        est = leer_json(estado_ruta())
        if isinstance(est.get("perplexity"), dict):
            est["perplexity"].pop("suspendida", None)
            est["escritor"] = ESCRITOR
            guardar(estado_ruta(), est)
        print("Consulta de Perplexity reactivada ✓")
        return 0
    if cmd == "saldo" and len(a) > 2:
        f = a[a.index("--fecha") + 1] if "--fecha" in a and a.index("--fecha") + 1 < len(a) else None
        c = a[a.index("--cargado") + 1] if "--cargado" in a and a.index("--cargado") + 1 < len(a) else None
        return anotar_saldo(a[1], a[2], f, c)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
