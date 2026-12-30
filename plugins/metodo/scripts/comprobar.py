#!/usr/bin/env python3
"""comprobar.py — que un trabajo mediano, grande o delicado lo compruebe otra IA que no lo hizo. Etapa 1: mira, nunca frena.

  cierre     (Stop, entrada JSON por stdin)  anota si el control SE HABRÍA activado. Apagado salvo que
             <config>/state/comprobar/modo diga «mirar». No imprime nada.
  candado    (PreToolUse, stdin)             solo para el ayudante «comprobador»: niega todo lo que no sea mirar.
  revisar    --carpeta D --pedido ARCHIVO [--tipo T] [--autora IA]... [--archivos A...] [--personas] [--claves]
             [--si N] [--pruebas] [--dry-run] [--json]
  veredicto  --quien claude [--encargo CARPETA]                 lee el informe del ayudante por stdin y lo registra.
  informe    [--dias 7]

El registro (<config>/state/comprobar/registro.jsonl) guarda fecha, tipo, veredicto y duración: nunca el pedido, nombres de
archivos ni el texto del informe. El candado decide por el nombre de la herramienta: no es una barrera de seguridad. Límite en
pantallas: el aviso no dice en qué dirección está la página, así que un clic que lleva afuera desde localhost no se ve.
El motivo «delicado» (`grave`) hoy no se activa: el portero todavía no guarda ese dato.

Disparador: automático (metodo/hooks/hooks.json: `cierre` en Stop, `candado` en PreToolUse de los conectores; lo demás se lo quita
su ficha) · encadenado (`revisar` lo corre la sesión; `veredicto`, tras el ayudante).
Pruebas: scripts/tests/test_comprobar.py
Python 3.9+, solo biblioteca estándar.
"""
import json
import os
import re
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

AYUDANTES = ("comprobador", "metodo:comprobador")
NOMBRE_IA = {"Antigravity": "Gemini", "Codex": "ChatGPT", "Claude Code": "Claude"}


# ---------------------------------------------------------------- estado

def carpeta_estado():
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(cfg, "state", "comprobar")


def anotar(evento, **datos):
    import portero as P
    fila = dict({"fecha": int(time.time()), "evento": evento}, **datos)
    P.asegurar_dir(carpeta_estado())
    P.anexar(os.path.join(carpeta_estado(), "registro.jsonl"), json.dumps(fila, ensure_ascii=False) + "\n")


def anotar_error(donde, e):
    try:
        anotar("error", donde=donde, tipo=type(e).__name__)
    except Exception:
        pass


def sid_valido(s):
    return s if isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", s) else ""


def leer_sesion(sesion):
    try:
        with open(os.path.join(carpeta_estado(), "sesiones", sesion + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_sesion(sesion, **cambios):
    if not sesion:
        return
    import portero as P
    d = os.path.join(carpeta_estado(), "sesiones")
    P.asegurar_dir(carpeta_estado())
    P.asegurar_dir(d)
    for n in os.listdir(d):
        try:
            if time.time() - os.path.getmtime(os.path.join(d, n)) > 14 * 86400:
                os.unlink(os.path.join(d, n))
        except OSError:
            pass
    P.escribir_atomico(os.path.join(d, sesion + ".json"), json.dumps(dict(leer_sesion(sesion), **cambios)))


# ---------------------------------------------------------------- ¿esto es la revisión misma?

_PY = r"""(?:"[^"\n]*(?:python[\d.]*|py)(?:\.exe)?"|'[^'\n]*python[\d.]*'|[^\s;&|"']*python[\d.]*(?:\.exe)?|py(?:\.exe)?\s+-3)"""
_REVISION = re.compile(r"""^\s*(?:&\s*)?(?:cd\s+(?:"[^"\n]*"|'[^'\n]*'|[^\s;&|]+)\s*&&\s*)?(?:(?:""" + _PY + r""")\s+)?"""
                       r"""(?:"[^"\n]*comprobar\.py"|'[^'\n]*comprobar\.py'|[^\s;&|"']*comprobar\.py)\s+(?:revisar|veredicto)\b""")


def es_revision(nombre, ti):
    """¿Esta acción es pedir o registrar una comprobación? No es un trabajo nuevo: ni se cuenta ni hay que delegarla."""
    if not isinstance(ti, dict):
        return False
    if nombre in ("Agent", "Task"):
        return str(ti.get("subagent_type") or "").lower() in AYUDANTES
    if nombre not in ("Bash", "PowerShell"):
        return False
    cmd = str(ti.get("command") or "")
    t = re.match(r"""(?s)\s*@(["'])\r?\n(.*?)\r?\n\1@\s*\|\s*""", cmd)      # el informe por tubería de PowerShell
    if t and (t.group(1) == "'" or "$(" not in t.group(2)):
        cmd = cmd[t.end():]
    m = _REVISION.match(cmd)
    if not m:
        return False
    resto = cmd[m.end():].split("<<", 1)[0]           # lo de adentro del heredoc es el informe, no comandos
    resto = re.sub(r""""[^"$`]*"|'[^']*'|\d?>&\d""", " ", resto)
    return not re.search(r"[;&|`\n]|\$\(", resto.strip())


# ---------------------------------------------------------------- veredicto

_VEREDICTO = re.compile(r"(?i)^\s*[*_#-]*\s*COMPROBADO\s*[*_]*\s*:\s*[*_]*\s*(s[ií]|no se pudo|no)\b[*_.]*\s*(?:[—–:,-]+\s*(.*?))?[\s*_]*$")
_MENCION = re.compile(r"(?i)^[\s|>`*_#-]*COMPROBADO\s*[*_`]*\s*:[\s*_`]*(s[ií]\b)?")


def leer_veredicto(texto):
    """(«sí»|«no»|«no se pudo»|None, motivo). None = no hay veredicto. Decide la última línea no vacía, por posición; un «sí»
    con cualquier otra línea COMPROBADO distinta en el informe (citada o no) es «no se pudo»."""
    renglones = [x for x in str(texto).splitlines() if x.strip()]
    while renglones and renglones[-1].startswith("Aviso: en modo revisar"):      # lo agrega delegar.py después del informe
        renglones.pop()
    m = renglones and _VEREDICTO.match(renglones[-1])
    if not m:
        return None, ""
    veredicto = "sí" if m.group(1).lower() in ("sí", "si") else m.group(1).lower()
    otras = (_MENCION.match(x) for x in renglones[:-1])
    if veredicto == "sí" and any(o and not o.group(1) for o in otras):
        return "no se pudo", "el informe trae veredictos distintos"
    return veredicto, re.sub(r"[\x00-\x1f\x7f]", " ", m.group(2) or "").strip()[:200]


def linea_persona(quien, veredicto, motivo):
    motivo = motivo or "sin motivo escrito"
    if veredicto == "sí":
        return "Comprobado por %s: %s" % (quien, motivo)
    if veredicto == "no":
        return "Comprobado por %s: no pasa — %s" % (quien, motivo)
    if veredicto == "no se pudo":
        return "Sin comprobar: %s no pudo — %s" % (quien, motivo)
    return "Sin comprobar: %s no dejó veredicto" % quien


# ---------------------------------------------------------------- candado del ayudante

_LOCAL = re.compile(r"(?i)^(?:localhost|127\.0\.0\.1|::1|.+\.localhost|.+\.test)$")
_NAVEGADOR = re.compile(r"(?i)^mcp__[\w-]*(?:chrome|browser|preview|playwright|puppeteer|devtools)[\w-]*__(\w+)$")


def es_local(url):
    from urllib.parse import urlsplit
    u = str(url or "")
    if not u or "\\" in u or re.search(r"[\s\x00-\x1f]", u):
        return False
    try:
        p = urlsplit(u if "://" in u else "http://" + u)
        return p.scheme in ("http", "https") and "@" not in p.netloc and bool(_LOCAL.match(p.hostname or ""))
    except ValueError:
        return False


def _negar(motivo):
    # ensure_ascii: así la salida sirve aunque la consola no sea UTF-8
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": motivo}}))


# Lista de lo permitido: lo que no está acá se niega.
_LEEN_HERRAMIENTAS = {"Read", "Grep", "Glob", "LSP", "ToolSearch", "SubagentHandback", "WebSearch"}
_VERBOS_LEEN = set("get list search read fetch find view describe lookup show check inspect count screenshot buscar leer listar ver".split())
_VERBOS_HACEN = set(("create update delete remove write send add set edit insert append publish deploy upload move rename execute run post put patch "
                     "merge reply draft duplicate copy archive trash generate query authenticate navigate open close click type fill press crear editar "
                     "borrar agregar anotar enviar publicar").split())
_PAGINA_LEE = set("""read_page get_page_text find read_console_messages read_network_requests preview_logs preview_list preview_screenshot
preview_snapshot preview_inspect preview_console_logs preview_network tabs_context tabs_context_mcp tabs_create tabs_create_mcp resize_window
preview_resize""".split())
_PAGINA_TOCA = {"form_input", "preview_click", "preview_fill"}           # nada que evalúe código en la página
_COMPUTER_TOCA = {"left_click", "right_click", "double_click", "triple_click", "type", "key"}
_COMPUTER_MIRA = {"screenshot", "zoom", "wait", "scroll", "scroll_to"}

def _decidir_candado(d):
    """'' si se permite; si no, por qué no. No hay terminal: ningún comando se puede juzgar leyendo su texto."""
    nombre, ti = str(d.get("tool_name") or ""), d.get("tool_input") or {}
    no = "quien comprueba solo mira: sin terminal, no escribe, no envía y no abre sesiones; si falta ejecutar algo, es «no se pudo»"
    if nombre in _LEEN_HERRAMIENTAS:
        return ""
    if not nombre.startswith("mcp__") or nombre.startswith("mcp__ccd_"):
        return no
    m = _NAVEGADOR.match(nombre)
    if m:
        return _decidir_pagina(d, m.group(1), ti)
    palabras = re.split(r"[_\-]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", nombre.split("__")[-1]).lower())
    verbo = next((v for v in palabras if v in _VERBOS_LEEN or v in _VERBOS_HACEN), "")
    return "" if verbo in _VERBOS_LEEN and not (_VERBOS_HACEN - {"draft"}) & set(palabras) else no


def _decidir_pagina(d, corto, ti):
    # La página de cada pestaña se recuerda al navegar: un clic no dice en qué dirección cae.
    ruta = os.path.join(carpeta_estado(), "pantallas", "%s-%s.json" % (sid_valido(d.get("session_id")) or "x", sid_valido(d.get("agent_id")) or "x"))
    try:
        with open(ruta, encoding="utf-8") as f:
            pestanas = json.load(f)
    except (OSError, ValueError):
        pestanas = {}
    pestana = str(ti.get("tabId", ""))
    solo_local = "en pantallas solo se usa una que corre en esta computadora (localhost); andá primero ahí con navigate, una acción por vez"
    if corto in ("navigate", "preview_start"):
        if not es_local(ti.get("url")):
            return solo_local
        import portero as P
        pestanas[pestana] = True
        P.asegurar_dir(os.path.dirname(ruta))
        P.escribir_atomico(ruta, json.dumps(pestanas))
        return ""
    if corto in _PAGINA_LEE or (corto == "computer" and ti.get("action") in _COMPUTER_MIRA and not ti.get("save_to_disk")):
        return ""
    toca = corto in _PAGINA_TOCA or (corto == "computer" and ti.get("action") in _COMPUTER_TOCA)
    return "" if toca and pestanas.get(pestana) is True else solo_local


def candado(crudo):
    try:
        d = json.loads(crudo)
        if d.get("agent_type") not in AYUDANTES:
            return
    except Exception:
        if re.search(r'"agent_type"\s*:\s*"(?:metodo:)?comprobador"', crudo):
            _negar("no pude leer el pedido: ante la duda, no")
        return
    try:
        motivo = _decidir_candado(d)
    except Exception as e:
        anotar_error("candado", e)
        motivo = "el candado falló: ante la duda, no"
    if motivo:
        _negar(motivo)


# ---------------------------------------------------------------- informe

def informe(dias):
    filas = []
    for nombre in ("registro.jsonl.1", "registro.jsonl"):
        try:
            with open(os.path.join(carpeta_estado(), nombre), encoding="utf-8") as f:
                for x in f:
                    try:
                        d = json.loads(x)
                        if d["fecha"] >= time.time() - dias * 86400:
                            filas.append(d)
                    except (ValueError, KeyError, TypeError):
                        pass
        except OSError:
            pass

    def contar(de, clave):
        c = {}
        for d in de:
            c[str(d.get(clave) or "—")] = c.get(str(d.get(clave) or "—"), 0) + 1
        return " · ".join("%s %d" % x for x in sorted(c.items(), key=lambda x: -x[1])) or "nada"

    cierres = [d for d in filas if d.get("evento") == "cierre"]
    si, no = [d for d in cierres if d.get("activa")], [d for d in cierres if not d.get("activa")]
    revisiones = [d for d in filas if d.get("evento") == "revision"]
    ms = sorted(d["ms"] for d in revisiones if isinstance(d.get("ms"), int) and d["ms"] > 0)
    print("Últimos %d días" % dias)
    print("Se habría activado: %d de %d cierres" % (len(si), len(cierres)))
    print("  por tipo: %s" % contar(si, "tipo"))
    print("  por motivo: %s" % contar(si, "motivo"))
    print("No se activó, por motivo: %s" % contar(no, "motivo"))
    print("Revisiones: %d" % len(revisiones))
    print("  quién: %s" % contar(revisiones, "quien"))
    print("  veredictos: %s" % contar(revisiones, "veredicto"))
    print("  duración: %s" % ("mitad bajo %.1f min, máxima %.1f min" % (ms[len(ms) // 2] / 60000, ms[-1] / 60000) if ms else "sin dato"))
    print("Errores: %s" % contar([d for d in filas if d.get("evento") == "error"], "tipo"))


# ---------------------------------------------------------------- entrada

def _stdin(tope=4000000):
    return sys.stdin.buffer.read(tope).decode("utf-8", "replace")


def main(argv):
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    que = argv[0] if argv else ""
    if que == "cierre":
        try:
            with open(os.path.join(carpeta_estado(), "modo"), encoding="utf-8-sig") as f:
                if f.read(40).strip() != "mirar":
                    return 0
        except (OSError, ValueError):
            return 0
        try:
            import comprobar_cierre
            comprobar_cierre.cierre(json.loads(_stdin()))
        except Exception as e:
            anotar_error("cierre", e)
        return 0
    if que == "candado":
        candado(_stdin())
        return 0
    import argparse
    ap = argparse.ArgumentParser(prog="comprobar.py", description="Que otra IA compruebe un trabajo.")
    sub = ap.add_subparsers(dest="que")
    r = sub.add_parser("revisar")
    r.add_argument("--carpeta", required=True)
    r.add_argument("--pedido", required=True, help="archivo con el pedido textual de la persona")
    r.add_argument("--tipo", choices=("cuentas", "documento", "codigo", "pantalla", "sistema"))
    r.add_argument("--autora", action="append", default=[], help="IA que hizo el trabajo (se puede repetir)")
    r.add_argument("--archivos", nargs="*", default=None)
    r.add_argument("--si", type=int, default=1, choices=(0, 1, 2, 3))
    for marca in ("--personas", "--claves", "--pruebas", "--dry-run", "--json"):
        r.add_argument(marca, action="store_true")
    v = sub.add_parser("veredicto")
    v.add_argument("--quien", required=True, choices=("claude",))
    v.add_argument("--encargo", default="", help="carpeta del encargo, para borrarla")
    sub.add_parser("informe").add_argument("--dias", type=int, default=7)
    a = ap.parse_args(argv)
    if a.que == "informe":
        informe(max(1, a.dias))
        return 0
    if a.que not in ("revisar", "veredicto"):
        ap.print_help()
        return 64
    try:
        import comprobar_revisar as V
        return V.revisar(a) if a.que == "revisar" else V.veredicto(_stdin(), a.encargo)
    except Exception as e:
        anotar_error(a.que, e)
        print("Sin comprobar: el control falló (%s)" % type(e).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
