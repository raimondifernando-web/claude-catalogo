#!/usr/bin/env python3
"""conectores_repetidos — encuentra conectores conectados dos veces (la misma herramienta por dos caminos) y mide con
cuánto abre cada sesión. Solo informa: no apaga, desconecta ni cambia la configuración.

Disparador: automático — lo llama salud_conectores.py en su refresco diario (segundo plano) y la línea sale en el aviso de
apertura que ya existe (vigia/aviso.py). A mano: `conectores_repetidos.py`. Apagar: CONECTORES_REPETIDOS_OFF=1.
Prueba de disparo: scripts/tests/test_repetidos.py.

Por qué: un mismo conector puede quedar sumado en la computadora y en la cuenta de Claude; cada sesión abre con los dos,
gasta de más y nadie lo ve.

Lee los registros de las sesiones recientes (<config de Claude>/projects), SOLO nombres de conectores y funciones y el
contador de tokens de la primera respuesta. No lee conversaciones, archivos de configuración de conectores ni claves.
Librería estándar, sin red.

Uso: conectores_repetidos.py [--dias 14] [--max-sesiones 40] [--proyectos RUTA] [--salida RUTA]
Escribe <config de Claude>/vigia/CONECTORES-REPETIDOS.md y una línea de resumen por pantalla.
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
FUNCION = re.compile(r"mcp__(.+?)__(.+)")
TOPE_LECTURA = 20_000_000
# Lo único que muestra un conector sin firmar: es igual en todos y no dice qué hace.
DE_FIRMA = {"authenticate", "complete_authentication"}
# Pares que se parecen en los nombres pero no son lo mismo. Cada uno con su motivo.
DISTINTOS = {frozenset(("Claude_Browser", "claude-in-chrome")): "el navegador de la app y el Chrome de la persona"}
# Los nombres vienen de los registros (los elige quien publica el conector): con signos raros no llegan al informe ni al aviso.
NOMBRE_LIMPIO = re.compile(r"^[A-Za-z0-9._:@ -]{1,80}$")
MARCAS = ('"deferred_tools_delta"', '"mcp_instructions_delta"', '"api-request-shape"', '"usage"')


def config():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join("~", ".claude")).expanduser()


def apagado():
    return os.environ.get("CONECTORES_REPETIDOS_OFF") == "1"


def limpio(texto, defecto="(nombre con signos raros)"):
    return texto if NOMBRE_LIMPIO.match(texto) else defecto


def norma(nombre):
    return nombre.lower().replace("-", "_")


def leer_apertura(ruta):
    """Devuelve ({conector: {funciones}}, {conector: nombre visible}, tokens de apertura).

    Los conectores de la Mac suelen terminar de conectar después de la primera respuesta: por eso se sigue leyendo
    (hasta TOPE_LECTURA) aunque el dato de tokens ya esté."""
    conectores, nombres, tokens = {}, {}, None
    leido = 0
    with open(ruta, encoding="utf-8", errors="replace") as f:
        for linea in f:
            leido += len(linea)
            if leido > TOPE_LECTURA:
                break
            if not any(m in linea for m in MARCAS):
                continue
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            a = d.get("attachment") or {}
            funciones = []
            if a.get("type") == "deferred_tools_delta":
                funciones = a.get("addedNames") or []
            elif a.get("type") == "mcp_instructions_delta":
                for n, b in zip(a.get("addedNames") or [], a.get("addedBlocks") or []):
                    m = re.search(r'connector is named "([^"]+)"', b)
                    if m and NOMBRE_LIMPIO.match(m[1]):
                        nombres[n] = m[1]
            elif d.get("type") == "api-request-shape":
                funciones = [t.get("name", "") for t in (d.get("shape") or {}).get("tools") or []]
            for n in funciones:
                m = FUNCION.match(n)
                if m and m[2] not in DE_FIRMA and NOMBRE_LIMPIO.match(m[1]) and NOMBRE_LIMPIO.match(m[2]):
                    conectores.setdefault(m[1], set()).add(m[2])
            if tokens is None and d.get("type") == "assistant":
                u = (d.get("message") or {}).get("usage") or {}
                t = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                tokens = t or None
    return conectores, nombres, tokens


def donde(conector):
    if UUID.fullmatch(conector) or conector.startswith("claude_ai_"):
        return "cuenta de Claude"
    return "paquete" if conector.startswith("plugin_") else "esta computadora"


def comparar(conectores):
    """Pares que hacen lo mismo: comparten al menos 3 funciones y el 40 % del más chico, o son idénticos."""
    pares, lista = [], sorted(conectores)
    for i, a in enumerate(lista):
        for b in lista[i + 1:]:
            if frozenset((a, b)) in DISTINTOS:
                continue
            fa = {norma(x): x for x in conectores[a]}
            fb = {norma(x): x for x in conectores[b]}
            comunes = fa.keys() & fb.keys()
            menor = min(len(fa), len(fb))
            if (len(comunes) >= 3 and len(comunes) >= 0.4 * menor) or (len(comunes) >= 2 and fa.keys() == fb.keys()):
                pares.append((a, b, len(comunes), sorted(fa[k] for k in fa.keys() - comunes),
                              sorted(fb[k] for k in fb.keys() - comunes)))
    return sorted(pares, key=lambda p: -p[2])


def _fecha(ruta):
    try:
        return ruta.stat().st_mtime
    except OSError:
        return 0


def analizar(proyectos, dias=14, max_sesiones=40, ahora=None):
    desde = (ahora or time.time()) - dias * 86400
    recientes = sorted((p for p in Path(proyectos).glob("*/*.jsonl") if _fecha(p) > desde),
                       key=lambda p: -_fecha(p))[:max_sesiones]
    union, nombres, aperturas, veces = {}, {}, [], {}
    for ruta in recientes:
        try:
            conectores, n, tokens = leer_apertura(ruta)
        except (OSError, AttributeError, TypeError, ValueError):
            continue
        if not conectores:
            continue
        nombres.update(n)
        if tokens:
            aperturas.append(tokens)
        for c, f in conectores.items():
            union.setdefault(c, set()).update(f)
            veces.setdefault(c, set()).add(ruta)
    pares = [p for p in comparar(union) if veces[p[0]] & veces[p[1]]]
    return {"sesiones": len(recientes), "con_conectores": len(set().union(*veces.values())) if veces else 0,
            "aperturas": aperturas, "pares": pares, "nombres": nombres,
            "juntos": {(p[0], p[1]): len(veces[p[0]] & veces[p[1]]) for p in pares}}


def nombre_visible(r, c):
    n = r["nombres"].get(c, c)
    return "conector de la cuenta sin nombre" if UUID.fullmatch(n) else n


def pares_para_aviso(r):
    """["X (cuenta de Claude) y Y (Mac)", …] para la línea de apertura."""
    return [f"«{nombre_visible(r, p[0])}» ({donde(p[0])}) y «{nombre_visible(r, p[1])}» ({donde(p[1])})" for p in r["pares"]]


def informe(r):
    def rotulo(c):
        return f"{nombre_visible(r, c)} ({donde(c)})"
    med = int(statistics.median(r["aperturas"])) if r["aperturas"] else None
    out = ["# Conectores conectados dos veces", "",
           f"Medido el {time.strftime('%Y-%m-%d')} en {r['con_conectores']} sesiones recientes con conectores "
           f"(de {r['sesiones']} miradas).",
           f"Una sesión abre con {med:,} tokens (la del medio).".replace(",", ".") if med else "Sin dato de apertura.", ""]
    if not r["pares"]:
        out.append("Ningún conector repetido.")
    for a, b, comunes, solo_a, solo_b in r["pares"]:
        out += [f"## {rotulo(a)} y {rotulo(b)}",
                f"- Funciones en común: {comunes}. Juntos en {r['juntos'][(a, b)]} sesiones.",
                f"- Solo en {rotulo(a)}: {', '.join(solo_a) or 'nada'}",
                f"- Solo en {rotulo(b)}: {', '.join(solo_b) or 'nada'}", ""]
    out += ["", "Antes de sacar uno: pasar al otro lo que solo él tiene (también las skills que entrega), ver qué agentes lo "
            "nombran, comprobar que el que queda conecta, y tener el sí de la persona."]
    return "\n".join(out) + "\n", med


def escribir_informe(texto, salida):
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    Path(salida).write_text(texto, encoding="utf-8")


def ruta_informe():
    return config() / "vigia" / "CONECTORES-REPETIDOS.md"


def main(argv=None):
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="Informa conectores conectados dos veces.")
    p.add_argument("--dias", type=int, default=14)
    p.add_argument("--max-sesiones", type=int, default=40)
    p.add_argument("--proyectos", default=str(config() / "projects"))
    p.add_argument("--salida", default=str(ruta_informe()))
    a = p.parse_args(argv)
    if apagado():
        return 0
    r = analizar(a.proyectos, a.dias, a.max_sesiones)
    if not r["con_conectores"]:
        print("conectores-repetidos: SIN DATOS — no pude leer conectores en ninguna sesión reciente (¿cambió el formato?) ✗")
        return 2
    texto, med = informe(r)
    escribir_informe(texto, a.salida)
    print(f"conectores-repetidos: {len(r['pares'])} par(es) repetido(s) · apertura {med or 'sin dato'} tokens → {a.salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
