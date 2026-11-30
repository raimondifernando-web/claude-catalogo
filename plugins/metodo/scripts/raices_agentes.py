#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""raices_agentes — la LISTA de carpetas donde viven los agentes propios de Fer (no solo ~/.claude/agents).

Disparador: encadenado — lo importan los programas que inventarían o controlan agentes (catalogo-check.sh, catalogo-sync.py,
  repetidos.py, disparadores.py, reglas-salud.py, agentes-etiqueta.py, aviso-piezas-nuevas.py, hooks/skill-en-agente.py);
  el plugin `metodo` (mapa_lector.py, disparadores.py, skill-en-agente.py) lleva su propia copia con el mismo formato para que
  funcione en la máquina del cliente. Prueba de disparo: scripts/tests/test_raices_agentes.py.
  A mano: `python3 raices_agentes.py` (raíces y cuántos agentes hay en cada una) · `--archivos` · `--nombres` · `--buscar <nombre>` · `--raices`.

Por qué (decisión de Fer, 2026-11-10): los PM y especialistas de un proyecto viven en `<proyecto>/.claude/agents/` y el kit de pyme en
una sola copia enlazada a las carpetas que lo usan; `~/.claude/agents/` queda para los especialistas generales. Cada programa que
antes leía solo `~/.claude/agents` lee ahora TODAS las raíces, así los conteos, el mapa, el portero y el catálogo ven todo.

Archivo: <config de Claude>/metodo/raices-agentes.txt — una ruta por línea, `~` (= la carpeta que contiene a la config) y comodines
permitidos, `#` comenta. Solo valen `~` y `~/…` (`~otro` se ignora); una carpeta que existe con `[` en el nombre se toma literal.
Lectura segura (los agentes de un repo clonado no son confiables): `leible()` solo acepta archivos comunes cuyo destino real
está bajo la carpeta personal, la config o una raíz anotada; `leer_capado()` lee como mucho 64 KB y no se traba con un FIFO.
Si falta, la única raíz es <config>/agents. La variable RAICES_AGENTES (rutas separadas por «:», en Windows por «;») manda sobre todo.
Todas las funciones aceptan `claude_dir` (por defecto ~/.claude): así las pruebas usan una config temporal sin tocar la real.
"""
import functools
import glob
import os
import stat

POR_DEFECTO = ["~/.claude/agents"]
MAX_BYTES = 65536


def _cd(claude_dir=None):
    return os.path.abspath(os.path.expanduser(claude_dir or os.path.join("~", ".claude")))


def _home(cd):
    """La carpeta que contiene a la config (`~/.claude`). Con la config en otro lado (CLAUDE_CONFIG_DIR), la carpeta personal real."""
    return os.path.dirname(cd) if os.path.basename(cd) == ".claude" else os.path.expanduser("~")


def _lineas(cd):
    """Las raíces tal como están escritas (variable RAICES_AGENTES, archivo, o solo <config>/agents)."""
    env = os.environ.get("RAICES_AGENTES")
    if env:
        return [x for x in env.split(os.pathsep) if x.strip()]   # «:» en Mac/Linux, «;» en Windows
    try:
        with open(os.path.join(cd, "metodo", "raices-agentes.txt"), encoding="utf-8") as f:
            leidas = [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
        if leidas:
            return leidas
    except OSError:
        pass
    return [os.path.join(cd, "agents")]


def _partir(patron, home):
    """(base, resto) de una línea; solo `~` y `~/` se expanden. `~otro` → None (no se interpreta)."""
    if not patron.startswith("~"):
        return "", patron
    resto = patron[1:]
    if resto and resto[0] not in ("/", os.sep):
        return None
    return home, resto


def _expandir(patron, home):
    partes = _partir(patron, home)
    if partes is None:
        return []
    base, resto = partes
    literal = base + resto
    if os.path.isdir(literal) or not any(c in resto for c in "*?["):
        return [literal]
    return sorted(glob.glob(glob.escape(base) + resto))


def _dentro(real, carpeta):
    c = os.path.normcase(carpeta).rstrip(os.sep) + os.sep
    return os.path.normcase(real).startswith(c)


@functools.lru_cache(maxsize=32)
def _reales(carpetas):
    """Ruta real de cada carpeta, sin la raíz del disco. Guardado: el hook pregunta una vez por cada agente instalado."""
    reales = [os.path.realpath(c) for c in carpetas if c]
    return tuple(c for c in reales if os.path.dirname(c) != c)


def _confiables(cd, extra=()):
    """Carpetas (ruta real) donde puede vivir el destino de un agente: la personal, la config y lo que la persona anotó
    (de un patrón, solo la parte fija anterior al primer comodín: lo que escribió ella, no lo que trae un repo)."""
    home = _home(cd)
    out = [home, cd, os.path.join(cd, "agents"), os.path.join(cd, "kit-pyme", "agents")] + list(extra)
    for patron in _lineas(cd):
        partes = _partir(patron, home)
        if partes is None:
            continue
        base, resto = partes
        fijo = base + resto
        if not os.path.isdir(fijo):
            while any(c in fijo[len(base):] for c in "*?["):
                fijo = os.path.dirname(fijo)
        out.append(fijo)
    return _reales(tuple(out))


def leible(ruta, claude_dir=None, extra=()):
    """Ruta real del agente si es un archivo común dentro de una carpeta confiable; si no, None (enlace afuera, FIFO, roto)."""
    try:
        real = os.path.realpath(ruta)
        if not os.path.isfile(real):
            return None
        return real if any(_dentro(real, c) for c in _confiables(_cd(claude_dir), extra)) else None
    except (OSError, ValueError):
        return None


def leer_capado(ruta, tope=MAX_BYTES):
    """Texto (utf-8) de los primeros `tope` bytes de un archivo común, o None. Abre sin bloquear: un FIFO no traba."""
    try:
        fd = os.open(ruta, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return None
            return f.read(tope).decode("utf-8", "replace").replace("\r\n", "\n")
    except (OSError, ValueError):
        return None


def raices(claude_dir=None):
    """Carpetas de agentes existentes, en orden y sin repetir (dos rutas que apuntan al mismo lugar cuentan una vez)."""
    cd = _cd(claude_dir)
    home = _home(cd)
    out, vistos = [], set()
    for patron in _lineas(cd):
        for d in _expandir(patron, home):
            real = os.path.realpath(d)          # la ruta real solo para no repetir (enlaces); se devuelve la ruta tal como se pidió
            if os.path.isdir(d) and real not in vistos:
                vistos.add(real)
                out.append(os.path.abspath(d))
    return out


def archivos(claude_dir=None):
    """Todos los agentes (*.md directo en cada raíz; las subcarpetas son enlaces al kit y se cuentan por su raíz real). Sin repetir."""
    out, vistos = [], set()
    for r in raices(claude_dir):
        for f in sorted(glob.glob(os.path.join(glob.escape(r), "*.md"))):
            real = os.path.realpath(f)
            if real not in vistos and os.path.isfile(real):
                vistos.add(real)
                out.append(f)
    return out


def nombres(claude_dir=None):
    return [os.path.basename(f)[:-3] for f in archivos(claude_dir)]


def buscar(nombre, claude_dir=None):
    """Ruta del agente <nombre>.md en la primera raíz que lo tenga, o None."""
    for r in raices(claude_dir):
        f = os.path.join(r, nombre + ".md")
        if os.path.isfile(f):
            return f
    return None


def raiz_de(ruta_agente, claude_dir=None):
    """Etiqueta corta de la raíz: 'personal' (<config>/agents), 'kit-pyme' (<config>/kit-pyme/agents) o 'proyecto:<carpeta>'.
    Fuera de la carpeta personal devuelve solo el nombre de la carpeta del proyecto, nunca la ruta absoluta."""
    cd = _cd(claude_dir)
    real = os.path.realpath(os.path.dirname(ruta_agente))
    if real == os.path.realpath(os.path.join(cd, "agents")):
        return "personal"
    if real == os.path.realpath(os.path.join(cd, "kit-pyme", "agents")):
        return "kit-pyme"
    home = os.path.realpath(_home(cd))
    if not _dentro(real, home):
        while os.path.basename(real) in (".claude", "agents"):
            real = os.path.dirname(real)
        return "proyecto:" + ("~" if real == home else os.path.basename(real))
    rel = real[len(home) + 1:]
    partes = [p for p in rel.split(os.sep) if p not in ("Proyectos", ".claude", "agents")]
    return "proyecto:" + "/".join(partes)


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    if "--archivos" in a:
        print("\n".join(archivos()))
    elif "--nombres" in a:
        print("\n".join(nombres()))
    elif "--buscar" in a:
        r = buscar(a[a.index("--buscar") + 1])
        print(r or "")
        sys.exit(0 if r else 1)
    elif "--raices" in a:
        print("\n".join(raices()))
    else:
        for r in raices():
            print(f"{r}: {len(glob.glob(os.path.join(glob.escape(r), '*.md')))} agente(s)")
        print(f"Total sin repetir: {len(archivos())}")
