#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""raices_agentes — la LISTA de carpetas donde viven los agentes propios de la persona (no solo ~/.claude/agents).

Disparador: encadenado — lo importan los programas que inventarían o controlan agentes (catalogo-check.sh, catalogo-sync.py,
  repetidos.py, disparadores.py, reglas-salud.py, agentes-etiqueta.py, aviso-piezas-nuevas.py, hooks/skill-en-agente.py);
  el plugin `metodo` (mapa_lector.py, disparadores.py, skill-en-agente.py) lleva su propia copia con el mismo formato para que
  funcione en la máquina del cliente. Prueba de disparo: scripts/tests/test_raices_agentes.py.
  A mano: `python3 raices_agentes.py` (raíces y cuántos agentes hay en cada una) · `--archivos` · `--nombres` · `--buscar <nombre>` · `--raices`.
  Con paquetes: `--nombres --con-paquetes` suma los agentes de los paquetes instalados como `<paquete>:<nombre>`;
  `--buscar <nombre> --con-paquetes` busca también ahí (nombre suelto o `<paquete>:<nombre>`); `--paquetes` lista solo esos;
  `--incluir-desactivados` muestra también los de paquetes apagados en settings, marcados «(desactivado)».
  Sin `--con-paquetes` la salida es la de siempre (la leen disparadores.py, herramientas-para.py y mapa_lector.py).

Por qué (decidido el 2026-11-10): los PM y especialistas de un proyecto viven en `<proyecto>/.claude/agents/` y el kit de pyme en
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
import re
import stat
import sys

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


# --- Agentes de paquetes instalados ---------------------------------------------------------------------------
# Por qué: «una pieza por función» archiva la copia local cuando un paquete trae la misma; sin esto, quien busca ve
# solo la archivada y concluye «no existe». Fuente: <config>/plugins/installed_plugins.json (solo la versión instalada:
# su installPath) + el campo `agents` del plugin.json, o <installPath>/agents/*.md si no lo declara.
# Lectura segura: los archivos de un paquete se leen capados y solo si su ruta real queda dentro del paquete.

_NOMBRE_SEGURO = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _seguro(nombre):
    """El nombre tal cual solo si son letras, números, «.», «_» o «-»; si no, None (tabuladores o códigos de terminal no salen)."""
    return nombre if isinstance(nombre, str) and _NOMBRE_SEGURO.match(nombre) else None


def _leer_json(ruta, avisar=False):
    import json
    texto = leer_capado(ruta, tope=4 * MAX_BYTES)
    if texto is None:
        return None
    if avisar and len(texto.encode("utf-8", "replace")) >= 4 * MAX_BYTES:
        sys.stderr.write("raices_agentes: %s supera %d KB; no se leen los paquetes\n" % (os.path.basename(ruta), 4 * MAX_BYTES // 1024))
        return None
    try:
        return json.loads(texto)
    except (ValueError, RecursionError):   # JSON roto o anidado sin fin: se ignora, no cae
        return None


def _frontmatter_name(ruta):
    texto = leer_capado(ruta)
    if not texto or not texto.startswith("---"):
        return None
    for l in texto.split("\n")[1:80]:
        if l.strip() == "---":
            return None
        if l.startswith("name:"):
            return _seguro(l.split(":", 1)[1].strip().strip("'\""))
    return None


def _activados(claude_dir=None):
    """enabledPlugins de settings.json + settings.local.json (el local manda). {clave@mercado: bool}."""
    cd = _cd(claude_dir)
    out = {}
    for nombre in ("settings.json", "settings.local.json"):
        d = _leer_json(os.path.join(cd, nombre)) or {}
        ep = d.get("enabledPlugins") if isinstance(d, dict) else None
        if isinstance(ep, dict):
            out.update({k: bool(v) for k, v in ep.items()})
    return out


def _archivos_de_paquete(ruta_paquete):
    base = os.path.realpath(ruta_paquete)
    meta = _leer_json(os.path.join(ruta_paquete, ".claude-plugin", "plugin.json"))
    meta = meta if isinstance(meta, dict) else {}
    declarados = meta.get("agents")
    if isinstance(declarados, str):
        declarados = [declarados]
    rutas = declarados if isinstance(declarados, list) and declarados else ["./agents"]
    out = []
    for r in rutas:
        if not isinstance(r, str):
            continue
        p = os.path.realpath(os.path.join(ruta_paquete, r))
        if not _dentro(p, base):          # «../» o enlace que sale del paquete: no se lee
            continue
        cands = sorted(glob.glob(os.path.join(glob.escape(p), "*.md"))) if os.path.isdir(p) else [p] if p.endswith(".md") else []
        for f in cands:
            real = os.path.realpath(f)
            if _dentro(real, base) and os.path.isfile(real):
                out.append(real)   # la ruta real ya controlada: se abre esa, no la que podría cambiar
    return _seguro(meta.get("name")), out


def agentes_de_paquetes(claude_dir=None, incluir_desactivados=False):
    """Agentes de los paquetes instalados: [{nombre: '<paquete>:<agente>', paquete, agente, archivo, activo, origen: 'paquete'}].
    Un paquete con `false` en enabledPlugins es desactivado (se excluye salvo incluir_desactivados); sin ajuste = activo."""
    cd = _cd(claude_dir)
    datos = _leer_json(os.path.join(cd, "plugins", "installed_plugins.json"), avisar=True)
    plugins = datos.get("plugins") if isinstance(datos, dict) else None
    if not isinstance(plugins, dict):
        return []
    estado = _activados(claude_dir)
    out, vistos = [], set()
    for clave, instalaciones in sorted(plugins.items()):
        if isinstance(instalaciones, dict):
            instalaciones = [instalaciones]
        if not isinstance(instalaciones, list):
            continue
        activo = estado.get(clave, True)
        if not activo and not incluir_desactivados:
            continue
        for inst in instalaciones:
            ruta = inst.get("installPath") if isinstance(inst, dict) else None
            pp = inst.get("projectPath") if isinstance(inst, dict) else None
            if isinstance(pp, str) and pp and (inst.get("scope") or "user") != "user":
                try:
                    aqui = os.path.realpath(os.getcwd())
                    base_pp = os.path.realpath(pp)
                except (OSError, ValueError):
                    continue
                if aqui != base_pp and not aqui.startswith(base_pp.rstrip(os.sep) + os.sep):
                    continue   # paquete de otro proyecto: Claude Code no lo carga acá
            if not isinstance(ruta, str) or not os.path.isdir(ruta):
                continue
            try:
                nombre_meta, archivos_p = _archivos_de_paquete(ruta)
            except (OSError, ValueError, RecursionError):   # un paquete raro no tira abajo el listado: se saltea
                continue
            paquete = nombre_meta or _seguro(clave.split("@", 1)[0]) or "paquete"
            for f in archivos_p:
                agente = _frontmatter_name(f) or _seguro(os.path.basename(f)[:-3])
                if not agente:
                    continue
                n = f"{paquete}:{agente}"
                if n in vistos:
                    continue
                vistos.add(n)
                out.append({"nombre": n, "paquete": paquete, "agente": agente, "archivo": f,
                            "activo": activo, "origen": "paquete"})
    return out


def buscar_con_paquetes(nombre, claude_dir=None, incluir_desactivados=False):
    """Todas las coincidencias: [(etiqueta, ruta)]. Raíces propias primero; después paquetes (nombre suelto o paquete:nombre)."""
    out = []
    propio = None if ":" in nombre else buscar(nombre, claude_dir)
    if propio:
        out.append((nombre, propio))
    for a in agentes_de_paquetes(claude_dir, incluir_desactivados):
        if nombre in (a["nombre"], a["agente"]):
            out.append((a["nombre"] + ("" if a["activo"] else " (desactivado)"), a["archivo"]))
    return out


if __name__ == "__main__":
    import sys
    a = sys.argv[1:]
    con_paq = "--con-paquetes" in a
    desact = "--incluir-desactivados" in a

    def _etq(x):
        return x["nombre"] + ("" if x["activo"] else " (desactivado)")

    if "--paquetes" in a:
        print("\n".join(_etq(x) for x in agentes_de_paquetes(incluir_desactivados=desact)))
    elif con_paq and "--nombres" in a:
        print("\n".join(nombres() + [_etq(x) for x in agentes_de_paquetes(incluir_desactivados=desact)]))
    elif con_paq and "--buscar" in a:
        r = buscar_con_paquetes(a[a.index("--buscar") + 1], incluir_desactivados=desact)
        print("\n".join(f"{e}\t{f}" for e, f in r))
        sys.exit(0 if r else 1)
    elif "--archivos" in a:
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
