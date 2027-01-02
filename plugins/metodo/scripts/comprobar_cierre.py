"""comprobar_cierre — al cerrar el turno: ¿el control se habría activado? Solo anota; nunca frena ni dice nada a la sesión.

Lee la charla desde el final, por bloques y con tope de tiempo, hasta lo último que ya se comprobó o ya se contó.
Qué es trabajo lo dice portero_freno.es_trabajo; los archivos que editaron los ayudantes, el registro de ediciones.py.

Disparador: encadenado (comprobar.py cierre). Pruebas: scripts/tests/test_comprobar.py
"""
import json
import os
import re
import time
import zlib
from datetime import datetime

import comprobar as C
import ediciones as ED
import portero as P
import portero_freno as F

ACCIONES, ARCHIVOS = 8, 3
TOPE_LECTURA = 5.0
BLOQUE = 1 << 20
EDITAN = ED.HERRAMIENTAS_ARCHIVO
RIESGO = ("sistema", "cuentas", "pantalla", "codigo", "documento")      # ante un empate gana el primero
POR_EXTENSION = {"cuentas": "xlsx xls xlsm csv tsv ods numbers", "documento": "md txt doc docx pdf ppt pptx odt rtf key pages",
                 "pantalla": "html htm css scss tsx jsx vue svelte", "codigo": "py js mjs cjs ts sh ps1 rb go rs swift java kt c h cpp cs php sql"}
TIPO_DE_EXTENSION = {e: t for t, es in POR_EXTENSION.items() for e in es.split()}
TIPO_DE_FILA = {"calcular": "cuentas", "documentar": "documento", "leer": "documento", "investigar": "documento", "planear": "documento",
                "implementar": "codigo", "probar": "codigo", "revisar": "codigo", "seguridad": "codigo"}

_ANTES = r"(?:^|[;&|\n]\s*)(?:\w+=\S+\s+)*"
PRUEBA = re.compile(_ANTES + r"""(?:(?:\S*python[\d.]*|py\s+-3)\s+(?:-\S+\s+)*?(?:-m\s+(?:pytest|unittest)\b|\S*test_\w+\.py)|pytest\b|"""
                    r"""(?:(?:bash|sh)\s+|\./)\S*(?:pruebas(?:\.sh|\.d/\S+\.sh)|controles\.sh)|(?:npm|pnpm|yarn)\s+(?:run\s+)?test\b|"""
                    r"""(?:cargo|go|swift)\s+test\b|make\s+test\b|(?:npx\s+)?(?:vitest|jest)\b)""")
UNIR = re.compile(_ANTES + r"""(?:(?:sh|bash|python3?)\s+)?["']?[^\s;&|"']*unir-a-main["']?(?=\s|$)""")
ROJO = re.compile(r"FAILED|\bFAIL\b|Traceback|\b[1-9]\d* (?:failed|failures?|errors?)\b|✗")
VERDE = re.compile(r"\bOK\b|\bpassed\b|✓")
NO_CAMBIA = re.compile(r"^\s*(?:cd\s+\S+\s*&&\s*)?git\s+(?:-C\s+\S+\s+)?(?:add|commit|push|fetch)\b(?!.*(?:&&|;|\|))")
CORTE = re.compile(r"&&|\|\||;|\n|\||(?<![>\d])&(?![>\d])")
REVISA_OTRO = re.compile(r"delegar\.py\b.*--revisar", re.S)

# Lo que llega a otra persona o a un sitio en uso. Solo por el nombre de la herramienta o el comando; las de la propia app no cuentan.
_DE_LA_APP = re.compile(r"^mcp__(?:ccd_|claude-artifacts|terminal|visualize)")
_ENVIA = re.compile(r"(?:^|_)(?:send|forward)(?:_|$)|^reply$|^teams_reply|(?:^|_)respond_to_event$")
_PUBLICA = re.compile(r"^(?:create_deployment|request_promote|theme_publish|ads_activate_entity|publish(?:[_-][a-z0-9_-]*)?)$")
_PUBLICA_CMD = re.compile(r"(?:^|[;&|\n])[ \t]*(?:\w+=[^\s;&|]*[ \t]+)*(?:npx\s+)?(?:vercel\b[^;&|\n]*--prod\b|wrangler\s+(?:pages\s+)?deploy\b|firebase\s+deploy\b|"
                          r"netlify\s+deploy\b[^;&|\n]*--prod\b|npm\s+publish\b|gh\s+release\s+create\b)")
_ENTRE_COMILLAS = re.compile(r""""[^"]*"|'[^']*'""")


def sale_afuera(nombre, ti):
    """«envio», «publicacion» o «»."""
    if nombre in ("Bash", "PowerShell"):
        return "publicacion" if _PUBLICA_CMD.search(_ENTRE_COMILLAS.sub(" ", str(ti.get("command") or "")[:8000])) else ""
    if not nombre.startswith("mcp__") or _DE_LA_APP.match(nombre):
        return ""
    corto = nombre.split("__")[-1].lower()
    return "envio" if _ENVIA.search(corto) else "publicacion" if _PUBLICA.match(corto) else ""


def renglones(ruta, hasta):
    """Los renglones de la charla, del último al primero. Si se acaba el tiempo, para y devuelve False."""
    with open(ruta, "rb") as f:
        pos = f.seek(0, 2)
        partes = []                                   # pedazos del renglón que todavía no empezó, del final al principio
        while pos > 0:
            if time.time() >= hasta:
                return False
            n = min(BLOQUE, pos)
            pos -= n
            f.seek(pos)
            trozos = f.read(n).split(b"\n")
            if len(trozos) == 1:
                partes.append(trozos[0])
                continue
            yield trozos.pop() + b"".join(reversed(partes))
            while len(trozos) > 1:
                if time.time() >= hasta:
                    return False
                yield trozos.pop()
            partes = [trozos[0]]
        yield b"".join(reversed(partes))
    return True


def acciones(ruta, hasta, desde=0.0):
    """(hora, nombre, entrada, falló, salida) de cada herramienta de la sesión, la más nueva primero. El valor final dice si llegó entero."""
    resultados = {}
    lector = renglones(ruta, hasta)
    while True:
        try:
            renglon = next(lector)
        except StopIteration as fin:
            return fin.value is not False
        if b'"tool_use"' not in renglon and b'"tool_result"' not in renglon:
            continue
        try:
            d = json.loads(renglon.decode("utf-8", "replace"))
            if d.get("isSidechain"):
                continue
            bloques = [b for b in d["message"]["content"] if isinstance(b, dict)]
            hora = datetime.fromisoformat(str(d.get("timestamp")).replace("Z", "+00:00")).timestamp()
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        for b in reversed(bloques):
            if b.get("type") == "tool_result":
                c = b.get("content")
                if isinstance(c, list):
                    c = "\n".join(str(x.get("text") or "") for x in c if isinstance(x, dict))
                resultados[b.get("tool_use_id")] = (b.get("is_error") is True, str(c or "")[-4000:])
            elif b.get("type") == "tool_use":
                if hora <= desde:
                    return True
                fallo, salida = resultados.pop(b.get("id"), (False, ""))
                ti = b.get("input") if isinstance(b.get("input"), dict) else {}
                yield hora, str(b.get("name") or ""), ti, fallo, salida


def extension(ruta):
    return os.path.splitext(str(ruta))[1].lower().lstrip(".")


def tipo_de_accion(nombre, ti):
    if nombre.startswith("mcp__"):
        n = nombre.lower()
        if any(x in n for x in ("chrome", "browser", "preview", "figma", "playwright", "computer")):
            return "pantalla"
        if "sheet" in n:
            return "cuentas"
        return "documento" if any(x in n for x in ("docs", "slides")) else "sistema"
    if nombre in ("Bash", "PowerShell"):
        return "codigo" if PRUEBA.search(str(ti.get("command") or "")) else "sistema"
    return ""


def tipo_de(archivos, sueltas, fila=""):
    votos = {}
    for t in [TIPO_DE_EXTENSION.get(extension(a), "codigo") for a in archivos] + list(sueltas) + [TIPO_DE_FILA.get(fila, "")]:
        if t:
            votos[t] = votos.get(t, 0) + 1
    return max(RIESGO, key=lambda t: (votos.get(t, 0), -RIESGO.index(t))) if votos else "codigo"


def del_reparto(sesion):
    """(fila, grave) de lo último que anotó el portero para esta sesión. Si no está, nada."""
    fila, grave = "", False
    try:
        with open(os.path.join(P.ESTADO, "elegidor.jsonl"), "rb") as f:
            f.seek(max(0, f.seek(0, 2) - 100000))
            for x in f.read().decode("utf-8", "replace").splitlines():
                if sesion in x:
                    try:
                        d = json.loads(x)
                        if d.get("sesion") == sesion and d.get("fila"):
                            fila = str(d["fila"])
                    except (ValueError, AttributeError):
                        pass
    except OSError:
        pass
    try:
        d = P.leer_json(F.ruta_pendiente(sesion, "reparto"))
        fila, grave = str(d.get("fila") or fila), d.get("grave") is True
    except (OSError, ValueError, AttributeError):
        pass
    return fila, grave


def editados_por_registro(sesion, desde):
    """Lo que anotó ediciones.py, incluidos los archivos que tocó un ayudante (en la charla principal no se ven)."""
    out = {}
    try:
        with open(os.path.join(ED.dir_registro(), sesion + ".jsonl"), encoding="utf-8", errors="replace") as f:
            for x in f:
                try:
                    d = json.loads(x)
                    if d["h"] in EDITAN and float(d["t"]) > desde:
                        out[str(d["p"])] = float(d["t"])
                except (ValueError, KeyError, TypeError):
                    pass
    except OSError:
        pass
    return out


def medir(ruta, desde, hasta):
    """{"acciones", "archivos", "sueltas", "ultimo", "entero", "hora", "afuera"}. «ultimo» es lo más nuevo que dice algo sobre si está comprobado."""
    m = {"acciones": 0, "archivos": set(), "sueltas": [], "otras": False, "ultimo": "", "entero": False, "hora": desde, "afuera": ""}
    lector = acciones(ruta, hasta, desde)
    while True:
        try:
            hora, nombre, ti, fallo, salida = next(lector)
        except StopIteration as fin:
            m["entero"] = bool(fin.value)
            return m
        except OSError:                # sin charla que leer: queda «no-medido»
            return m
        m["hora"] = max(m["hora"], hora)
        m["afuera"] = m["afuera"] or ("" if fallo else sale_afuera(nombre, ti))
        cmd = str(ti.get("command") or "") if nombre in ("Bash", "PowerShell") else ""
        if C.es_revision(nombre, ti) or REVISA_OTRO.search(cmd):
            continue
        if cmd and UNIR.search(cmd) and "--probar" not in cmd:
            if not fallo and not ROJO.search(salida):
                m["ultimo"] = m["ultimo"] or "unido"
        elif cmd and PRUEBA.search(cmd):
            resto = CORTE.split(cmd[PRUEBA.search(cmd).end():], 1)
            if len(resto) > 1 and not F.solo_mira(resto[1]):      # algo cambia después de probar, en el mismo comando
                m["ultimo"] = m["ultimo"] or "cambio"
            verde = not (fallo or ti.get("run_in_background") or ROJO.search(salida) or "|| true" in cmd) and ("|" not in cmd or VERDE.search(salida))
            m["ultimo"] = m["ultimo"] or ("verde" if verde else "roja")
        if fallo or not F.es_trabajo(nombre, ti):
            continue
        m["acciones"] += 1
        if nombre in EDITAN:
            a = ti.get("file_path") or ti.get("notebook_path")
            if a:
                m["archivos"].add(ED._norm(str(a)))
        else:
            t = tipo_de_accion(nombre, ti)
            if t:
                m["sueltas"].append(t)
            # acciones de sistema, pantalla o conector: las pruebas en verde no dicen nada de ellas
            if (nombre.startswith("mcp__") or cmd) and not (cmd and (PRUEBA.search(cmd) or re.match(r"\s*(?:cd\s+\S+\s*&&\s*)?git\s+(?:add|commit)\b[^;&|]*$", cmd))):
                m["otras"] = True
        if not (cmd and (PRUEBA.search(cmd) or UNIR.search(cmd) or NO_CAMBIA.search(cmd))):
            m["ultimo"] = m["ultimo"] or "cambio"


def cierre(datos):
    t0 = time.time()
    sesion = C.sid_valido(datos.get("session_id"))
    if not sesion or datos.get("agent_id") or datos.get("hook_event_name") == "SubagentStop":
        return
    try:
        tope = min(TOPE_LECTURA, float(os.environ.get("COMPROBAR_TOPE_LECTURA", TOPE_LECTURA)))
    except ValueError:
        tope = TOPE_LECTURA
    estado = C.leer_sesion(sesion)
    visto, contado = float(estado.get("veredicto_ts") or 0), float(estado.get("contado_ts") or 0)
    desde = max(visto, contado)
    m = medir(str(datos.get("transcript_path") or ""), desde, t0 + tope)
    for a, hora in editados_por_registro(sesion, desde).items():
        m["archivos"].add(ED._norm(a))
        m["hora"] = max(m["hora"], hora)          # el aviso anota después: si no, el mismo archivo se contaría otra vez
    n, na = m["acciones"], len(m["archivos"])
    fila, grave = del_reparto(sesion)
    delicado = grave or fila == "seguridad"
    solo_codigo = na and all(TIPO_DE_EXTENSION.get(extension(a)) == "codigo" for a in m["archivos"])
    fondo = datos.get("background_tasks") or []
    ruta = str(datos.get("transcript_path") or "")
    hay_trabajo = bool(n or na)
    activa, motivo, hecho, cerrado = False, "", False, True      # cerrado: no hace falta preguntar nada
    if m["afuera"]:                    # va siempre, aunque cierre preguntando, con un ayudante trabajando o ya unido
        activa, motivo = True, m["afuera"]
    elif not hay_trabajo and m["entero"] and visto > contado:
        motivo, hecho = "ya-comprobado", True
    elif F.es_pregunta(str(datos.get("last_assistant_message") or "")):
        motivo = "pregunta"
    elif any(isinstance(x, dict) and x.get("type") == "subagent" for x in fondo):
        motivo = "ayudante-trabajando"
    elif m["ultimo"] == "unido":
        motivo, hecho = "unido", True
    elif m["ultimo"] == "verde" and solo_codigo and not m["otras"] and not delicado:
        motivo, hecho = "pruebas-en-verde", True
    elif grave and hay_trabajo:
        activa, motivo = True, "delicado"
    else:
        cerrado = False
        motivo = "solo-lectura" if not hay_trabajo and m["entero"] else "chico" if m["entero"] else "no-medido"
        if n >= ACCIONES:
            activa, motivo = True, "acciones"
        elif na >= ARCHIVOS:
            activa, motivo = True, "archivos"
    res = {"activa": activa, "motivo": motivo, "tipo": tipo_de(m["archivos"], m["sueltas"], fila), "acciones": n, "archivos": na}
    hora = max(m["hora"], desde)
    if not cerrado and os.path.isfile(ruta):
        import comprobar_importa as I
        pedido = I.ultimo_pedido(ruta, t0 + tope, desde)
        if pedido and not (pedido["ts"] <= desde and not hay_trabajo):       # lo de ese pedido ya se contó y no hay nada nuevo
            pedido["fin"] = str(datos.get("last_assistant_message") or "") or pedido["fin"]
            texto = I.ficha(pedido)
            hora = max(hora, pedido["ts"])
            marca = zlib.crc32(("%s %s" % (hora, texto)).encode("utf-8", "replace"))      # dos avisos por lo mismo: se pregunta una vez
            if marca == estado.get("preguntado"):
                return
            if I.se_puede_preguntar(pedido):
                C.guardar_sesion(sesion, preguntado=marca)
                if I.lanzar({"sesion": sesion, "ficha": texto, "fila": res, "hora": hora, "cwd": str(datos.get("cwd") or "")}):
                    return                                                   # lo anota el otro proceso, con la respuesta
    if res["activa"] or hecho:
        C.guardar_sesion(sesion, contado_ts=hora)
    C.anotar("cierre", ms=int((time.time() - t0) * 1000), **res)
