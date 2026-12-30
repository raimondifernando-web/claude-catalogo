#!/usr/bin/env python3
"""repetido_cargado — avisa si Claude tiene la misma pieza cargada dos veces (paneles, comandos o paquetes).

Disparador: automático — lo llama salud_conectores.py en su refresco diario (segundo plano) y la línea sale en el aviso de
apertura que ya existe (vigia/aviso.py). A mano: `repetido_cargado.py`. Apagar: REPETIDO_CARGADO_OFF=1.
Prueba de disparo: scripts/tests/test_repetidos.py.

Qué mira: los paquetes prendidos en los ajustes personales (solo `enabledPlugins` y `env.CLAUDE_CODE_PLUGIN_DIRS`) y las
carpetas sueltas de la variable CLAUDE_CODE_PLUGIN_DIRS. Repetido = dos piezas distintas que registran el mismo comando,
o dos con el mismo nombre. No mira skills ni conectores. Solo lee; no cambia nada.
"""
import argparse
import json
import os
import re
import sys

COMANDO = re.compile(r"""command\.register\(\s*\{[^{}]*?\bname:\s*['"]([\w:-]+)['"]""")


def leer_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def carpeta_config():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def limpio(texto):
    """Nombres y rutas vienen de archivos que puede escribir un tercero: sin signos raros y cortos antes de mostrarlos."""
    return re.sub(r"[^\w@.:/\\~ -]", "?", str(texto))[:80]


def apagado():
    return os.environ.get("REPETIDO_CARGADO_OFF") == "1"


def ajustes(cfg, ruta=None):
    """(paquetes prendidos, carpetas sueltas). Con `ruta` se mira solo ese archivo (para probar)."""
    d = leer_json(ruta or os.path.join(cfg, "settings.json"))
    prendidos = d.get("enabledPlugins") or {}
    sueltas = (d.get("env") or {}).get("CLAUDE_CODE_PLUGIN_DIRS", "").split(os.pathsep)
    if not ruta:
        sueltas += os.environ.get("CLAUDE_CODE_PLUGIN_DIRS", "").split(os.pathsep)
    return [k for k, v in prendidos.items() if v], [s for s in sueltas if s]


def piezas(cfg, prendidos, sueltas):
    """Lista de (cómo se la nombra, nombre del paquete, carpeta), sin repetir carpetas."""
    try:
        instalados = leer_json(os.path.join(cfg, "plugins", "installed_plugins.json")).get("plugins", {})
    except OSError:
        instalados = {}
    salida, vistas = [], set()

    def agregar(etiqueta, nombre, carpeta):
        real = os.path.realpath(os.path.expanduser(carpeta))
        if real not in vistas and os.path.isdir(real):
            vistas.add(real)
            salida.append((etiqueta, nombre, real))

    for clave in prendidos:
        for e in instalados.get(clave, []):
            if e.get("scope") == "user" and e.get("installPath"):
                agregar(f"el paquete «{limpio(clave)}»", clave.split("@")[0], e["installPath"])
    casa = os.path.expanduser("~")
    for s in sueltas:
        try:
            nombre = leer_json(os.path.join(os.path.expanduser(s), ".claude-plugin", "plugin.json"))["name"]
        except (OSError, ValueError, KeyError):
            nombre = os.path.basename(s.rstrip("/\\"))
        agregar(f"la copia suelta «{limpio(s.replace(casa, '~'))}»", nombre, s)
    return salida


def comandos(carpeta, sin_leer):
    """Comandos que registran los módulos de una pieza. Lo que existe y no se puede leer se anota en `sin_leer`."""
    ganchos = os.path.join(carpeta, "hooks")
    encontrados = set()
    try:
        modulos = leer_json(os.path.join(ganchos, "hooks.json")).get("modules") or []
        for m in modulos:
            with open(os.path.join(ganchos, m), encoding="utf-8", errors="replace") as f:
                encontrados.update(COMANDO.findall(f.read()))
    except FileNotFoundError:
        if os.path.exists(os.path.join(ganchos, "hooks.json")):
            sin_leer.append(carpeta)
    except (OSError, ValueError, AttributeError, TypeError):
        sin_leer.append(carpeta)
    return encontrados


def repetidos(lista, sin_leer):
    """Devuelve una línea por cada grupo de piezas que se pisan."""
    por_comando, por_nombre = {}, {}
    for etiqueta, nombre, carpeta in lista:
        por_nombre.setdefault(nombre, []).append(etiqueta)
        for c in comandos(carpeta, sin_leer):
            por_comando.setdefault(c, []).append(etiqueta)
    grupos = {}
    for c, quienes in por_comando.items():
        if len(quienes) > 1:
            grupos.setdefault(tuple(sorted(quienes)), []).append(f"/{c}")
    for nombre, quienes in por_nombre.items():
        if len(quienes) > 1:
            grupos.setdefault(tuple(sorted(quienes)), [])
    return [f"  • {' y '.join(quienes)}" + (f" (comparten {limpio(', '.join(sorted(cs)))})" if cs else " (mismo nombre)")
            for quienes, cs in sorted(grupos.items())]


def revisar(ruta_ajustes=None):
    """(líneas de repetidos, carpetas que no se pudieron leer)."""
    cfg = carpeta_config()
    prendidos, sueltas = ajustes(cfg, ruta_ajustes)
    sin_leer = []
    return repetidos(piezas(cfg, prendidos, sueltas), sin_leer), sin_leer


def main(argv=None):
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="Avisa si algo está cargado dos veces en Claude.")
    p.add_argument("--ajustes", help="mirar este archivo de ajustes en vez de los personales")
    a = p.parse_args(argv)
    if apagado():
        return 0
    try:
        lineas, sin_leer = revisar(a.ajustes)
    except (OSError, ValueError, AttributeError, TypeError) as e:
        print(f"Cargado dos veces (aviso): no pude revisar ({type(e).__name__}).")
        return 1
    if lineas:
        print(f"Cargado dos veces en Claude: {len(lineas)} caso(s). Mirá si es la misma pieza repetida o dos distintas "
              "que usan el mismo comando y contáselo a la persona en palabras simples (sacar algo o cambiar ajustes lleva su sí):")
        print("\n".join(lineas))
    if sin_leer:
        casa = os.path.expanduser("~")
        print("Cargado dos veces (aviso): no pude revisar " + ", ".join(limpio(c.replace(casa, "~")) for c in sin_leer) + ".")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
