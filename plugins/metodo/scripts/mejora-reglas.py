#!/usr/bin/env python3
"""mejora-reglas.py — el circuito de mejora de las reglas, en la computadora de quien usa el método.

Disparador: automático — lo corre el circuito de los vigías (`circuito.py`, familia de fábrica `reglas`) una vez por
día, y la línea de aviso sale en el SessionStart del vigía (`vigia/aviso.py`) SOLO en la sesión que cuida el ecosistema.
Manual: `mejora-reglas.py hallazgos` / `sesion`. Prueba de disparo: `mejora-reglas.py ciclo` imprime «Reglas · …».

El mismo circuito que corre en la Mac de quien mantiene el método (detecta → arregla → revisor independiente → se
vuelve a medir), completo y sin depender de nadie de afuera:

  1. detectar     Python, sin IA, segundos: peso de la ficha global, archivos CLAUDE.md demasiado largos, rutas que ya
                  no existen, párrafos copiados de la ficha global a la de una carpeta. Cada hallazgo dice si el texto
                  es TUYO (lo arreglás ahí) o viene del PAQUETE (se pisa en cada actualización: va a una nota local).
  2. arreglar     lo hace la sesión que cuida el ecosistema (la que vos llamaste como quisiste: el programa propone una
                  candidata y la confirmás UNA vez con un sí; queda fijada con `sesion --fijar`), con copia previa.
  3. revisar      otro par de ojos (un subagente de solo lectura) confirma o rechaza. El programa no deja confirmar
                  a quien arregló, y no confirma si la medición todavía lo ve. Dos rechazos = «trabado».
  4. volver a medir  cada ciclo: lo abierto que ya no aparece se cierra solo; lo confirmado que reaparece se reabre.

Lo que viene del paquete `metodo` NO se edita donde está (la próxima actualización lo pisa): `nota-local` propone el
ajuste y, con el sí del revisor, queda como pedido para el catálogo en <config>/metodo/mejora-reglas/para-el-catalogo/. No escribe
en ninguna regla (hasta 0.88.0 iba a un archivo de rules/: era otra forma de cambiar el método sin aprobación). Descartar un falso positivo también pasa por el revisor.

Si una regla tuya contradice una del método, gana el método. `excepcion --regla N` guarda en <config>/metodo/excepciones/regla-N.md:
- un gusto de estilo (cómo llamarte, forma de las respuestas): vale con tu sí y un revisor, en la misma línea de la regla;
- cualquier otra regla: queda como PEDIDO y no se aplica hasta que lo apruebe quien mantiene el método (ver excepciones.py).
Las reglas 2 y 3 (claves, confirmar lo irreversible) no admiten excepción. `quitar-excepcion N` vuelve a la regla general.

Nunca edita solo una ficha ni una regla (arreglar es juzgar, no medir). No usa red ni IA. Solo biblioteca estándar.

Archivos (<config> = $CLAUDE_CONFIG_DIR o ~/.claude), en <config>/metodo/mejora-reglas/ (0600):
  hallazgos.json   el registro: {id: {estado, titulo, evidencia, archivo, origen, quien, …}}
  estado.json      línea base del peso y la sesión del ecosistema elegida
Raíz de carpetas: $MEJORA_REGLAS_RAIZ o ~/Proyectos.

Uso: mejora-reglas.py ciclo [--json] | hallazgos | sesion [--fijar CARPETA | --soltar] | aviso [--cwd RUTA]
     | arreglado ID --por QUIEN --evidencia TXT | confirmar ID --revisor QUIEN --evidencia TXT
     | rechazar ID --motivo TXT [--revisor QUIEN] | anotar --titulo TXT --evidencia TXT [--archivo R] [--origen propio|paquete]
     | excepcion --regla N --archivo TEXTO.txt --por QUIEN [--saca-archivo LINEAS.txt | --nada-que-sacar]
     | confirmar excepcion:N --revisor QUIEN --evidencia TXT --si-de-la-persona "sus palabras" | excepciones | quitar-excepcion N
     | nota-local ID --archivo TEXTO.txt --por QUIEN | descartar ID --motivo TXT --por QUIEN   (los dos esperan al revisor)
El texto de una excepción, de un ajuste o de la línea que se saca va en un archivo, nunca pegado en el comando: entre comillas dobles la
terminal ejecuta lo que traiga adentro.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import excepciones as exc  # noqa: E402
INI = "<!-- reglas-del-metodo:inicio -->"
FIN = "<!-- reglas-del-metodo:fin -->"
CRECE = 1.15                 # +15 % sobre la línea base = hallazgo (mismo umbral que el circuito del mantenedor)
LINEAS_MAX = 200             # doc oficial de Claude Code (memory): «target under 200 lines per CLAUDE.md file»
COPIADAS_MIN = 3             # párrafos de la ficha global repetidos en la ficha de una carpeta
LARGO_PARRAFO = 80
RECHAZOS_TRABA = 2
PROFUNDIDAD = 3
SALTAR = {".git", ".worktrees", "node_modules", "_archivo", ".venv", "venv", "__pycache__", "dist", "build"}
PALABRAS_OFICIO = ["agentes?", "subagentes?", "skills?", "plugins?", "conectores?", "mcp", "hooks?", "ecosistema",
                   "cat[aá]logo", "m[eé]todo", "claude\\.md", "modelos?"]
MARCA = re.compile(r"^\s*[-*]?\s*\**(funci[oó]n|rol)\**\s*:\s*\**\s*ecosistema\b", re.I | re.M)
ABIERTOS = ("abierto", "a-confirmar")
RECETA = AQUI.parent / "recetas" / "mejora-reglas.md"


# ───────────────────────── utilidades ─────────────────────────
def config_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()


def carpeta() -> Path:
    return config_dir() / "metodo" / "mejora-reglas"


def raiz() -> Path:
    return Path(os.environ.get("MEJORA_REGLAS_RAIZ") or Path.home() / "Proyectos").expanduser()


def hoy() -> str:
    return os.environ.get("MEJORA_REGLAS_HOY") or dt.date.today().isoformat()


TOPE_LECTURA = 1_000_000      # una ficha de varios GB no puede trabar el ciclo diario


def leer(p: Path) -> str:
    try:
        with open(p, "rb") as f:
            return f.read(TOPE_LECTURA).decode("utf-8", errors="replace")
    except OSError:
        return ""


def leer_json(p: Path, defecto):
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, type(defecto)) else defecto
    except (OSError, ValueError):
        return defecto


def escribir_atomico(p: Path, texto: str, modo: int = 0o600) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + p.name + ".", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
        os.chmod(tmp, modo)
        for intento in range(5):          # en Windows falla si otro proceso tiene el archivo abierto un instante
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if intento == 4:
                    raise
                time.sleep(0.2)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def escribir_json(p: Path, obj) -> None:
    escribir_atomico(p, json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


class Candado:
    """Un solo escritor a la vez (dos sesiones en paralelo marcando hallazgos). Mac/Linux: flock. Windows: un archivo
    de candado creado en exclusiva (O_EXCL); uno de más de 2 minutos se considera abandonado."""
    def __enter__(self):
        carpeta().mkdir(parents=True, exist_ok=True)
        self.ruta = carpeta() / ".candado"
        self.excl = None
        try:
            import fcntl
        except ImportError:
            fcntl = None
        if fcntl:
            self.f = open(self.ruta, "a")
            fcntl.flock(self.f, fcntl.LOCK_EX)
            return self
        self.f = None
        self.excl = self.ruta.with_name(".candado-excl")
        fin = time.time() + 30
        while True:
            try:
                os.close(os.open(str(self.excl), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.excl.stat().st_mtime > 120:
                        self.excl.unlink()
                        continue
                except OSError:
                    continue
                if time.time() > fin:
                    raise RuntimeError("otra sesión tiene tomado el registro de reglas; probá de nuevo en un rato")
                time.sleep(0.2)

    def __exit__(self, *_):
        if self.f:
            self.f.close()
        if self.excl:
            try:
                self.excl.unlink()
            except OSError:
                pass


def h8(t: str) -> str:
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:8]


def corto(t, n=200) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def mostrar(p: Path) -> str:
    try:
        return "~/" + str(p.relative_to(Path.home()))
    except ValueError:
        return str(p)


# ───────────────────────── qué se mide ─────────────────────────
def partes_ficha(texto: str):
    """(líneas propias, líneas del bloque del paquete). El bloque lo mantiene reglas.py y se pisa en cada actualización."""
    propias, paquete, dentro = [], [], False
    for l in texto.splitlines():
        if l.strip() == INI:
            dentro = True
            continue
        if l.strip() == FIN:
            dentro = False
            continue
        (paquete if dentro else propias).append(l)
    return propias, paquete


def fijos(cfg: Path):
    """Lo que carga TODA sesión: la ficha global, lo que importa con @ y las reglas de usuario sin `paths:`."""
    out = []
    ficha = cfg / "CLAUDE.md"
    if ficha.is_file():
        out.append(ficha)
        for l in leer(ficha).splitlines():
            m = re.match(r"^@(\S+)\s*$", l)
            if m:
                q = Path(os.path.expanduser(m.group(1)))
                q = q if q.is_absolute() else ficha.parent / q
                if q.is_file():
                    out.append(q)
    reglas = cfg / "rules"
    if reglas.is_dir():
        for q in sorted(reglas.rglob("*.md")):
            if not re.search(r"^paths\s*:", leer(q).split("\n---", 1)[0], re.M):
                out.append(q)
    return out


def fichas_de_carpetas(r: Path):
    """Los CLAUDE.md de las carpetas de trabajo (hasta 3 niveles), sin copias de trabajo ni lo archivado."""
    out = []
    if not r.is_dir():
        return out

    def bajar(d: Path, nivel: int):
        for nombre in ("CLAUDE.md", ".claude/CLAUDE.md"):
            f = d / nombre
            if f.is_file():
                out.append(f)
        if nivel >= PROFUNDIDAD:
            return
        try:
            hijos = sorted(x for x in d.iterdir() if x.is_dir() and not x.is_symlink())
        except OSError:
            return
        for x in hijos:
            if x.name in SALTAR or x.name.startswith("."):
                continue
            bajar(x, nivel + 1)

    bajar(r, 0)
    return out


RUTA = re.compile(r"`((?:~|/Users|/home|\.\.?)?/?[\w.\-]+(?:/[\w.\-]+)+/?)`")


def rutas_citadas(texto: str):
    """Rutas entre comillas invertidas que parecen archivos o carpetas de verdad (no plantillas ni comandos)."""
    for m in RUTA.finditer(texto):
        r = m.group(1)
        if any(c in r for c in "<>*${}") or r.startswith(("http", "//")) or r.count("/") < 1:
            continue
        if r.startswith(".") and not r.startswith(("./", "../")):
            continue        # carpetas ocultas de cada proyecto (.claude/…, .omc/…): dependen de dónde se abra la sesión
        if not (r.startswith(("~/", "/", "./", "../")) or re.search(r"\.(md|py|sh|json|ya?ml|txt)$", r)):
            continue
        yield r


def ruta_existe(r: str, base: Path, cfg: Path, raiz_: Path) -> bool:
    """Absoluta o con ~: tal cual. Relativa: desde la carpeta de la ficha y cada carpeta de arriba (las fichas citan
    rutas desde la raíz de trabajo o desde su repo), desde <config> y desde el paquete metodo."""
    p = Path(os.path.expanduser(r))
    if p.is_absolute():
        return p.exists()
    cands = [cfg / p, raiz_ / p, AQUI.parent / p, AQUI / p]
    d = base
    while True:
        cands.append(d / p)
        if d == d.parent:
            break
        d = d.parent
    return any(c.exists() for c in cands)


def hallazgo(id_, titulo, evidencia, archivo, origen="propio"):
    return {"id": id_, "titulo": corto(titulo, 300), "evidencia": corto(evidencia, 600), "archivo": str(archivo),
            "origen": origen, "quien": "tech"}


def medir(cfg: Path, r: Path, estado: dict):
    hall = []
    # 1. peso de lo que carga toda sesión, contra la línea base (se fija sola la primera vez)
    archivos = fijos(cfg)
    total = sum(a.stat().st_size for a in archivos)
    base = estado.get("base")
    if not base and total:
        estado["base"] = {"bytes": total, "fecha": hoy()}
    elif base and total > base.get("bytes", 0) * CRECE:
        hall.append(hallazgo("peso:ficha", f"Lo que carga cada sesión de entrada creció {int((total / base['bytes'] - 1) * 100)} % desde {base.get('fecha')}",
                             f"{base['bytes']} → {total} bytes en {len(archivos)} archivo(s): " + ", ".join(mostrar(a) for a in archivos[:6]),
                             cfg / "CLAUDE.md"))
    # 2. archivos largos, 3. rutas rotas, 4. párrafos de la ficha global copiados en la de una carpeta
    ficha = cfg / "CLAUDE.md"
    propias_g, paquete_g = partes_ficha(leer(ficha))
    globales = {l.strip() for l in propias_g + paquete_g if len(l.strip()) >= LARGO_PARRAFO}
    todos = [(a, True) for a in archivos] + [(a, False) for a in fichas_de_carpetas(r)]
    vistos = set()
    for a, es_fijo in todos:
        clave = str(a.resolve())
        if clave in vistos:
            continue
        vistos.add(clave)
        texto = leer(a)
        propias, paquete = partes_ficha(texto)
        if a.name == "CLAUDE.md" and len(propias) > LINEAS_MAX:
            hall.append(hallazgo(f"largo:{h8(clave)}", f"{mostrar(a)} tiene {len(propias)} líneas tuyas (la guía oficial pide menos de {LINEAS_MAX})",
                                 "Lo largo pasa a un archivo que se lee cuando hace falta, o a una regla con `paths:`", a))
        for parte, origen in (("\n".join(propias), "propio"), ("\n".join(paquete), "paquete")):
            for ruta in rutas_citadas(parte):
                if not ruta_existe(ruta, a.parent, cfg, r):
                    hall.append(hallazgo(f"ruta:{h8(clave + ruta)}", f"{mostrar(a)} cita «{ruta}», que no existe",
                                         f"ruta citada en {mostrar(a)}: {ruta}", a, origen))
        if not es_fijo and a.resolve() != ficha.resolve():
            rep = [l.strip() for l in propias if l.strip() in globales]
            if len(rep) >= COPIADAS_MIN:
                hall.append(hallazgo(f"copiado:{h8(clave)}", f"{mostrar(a)} repite {len(rep)} párrafo(s) que ya están en la ficha global (se cargan dos veces)",
                                     "Ejemplo: «" + corto(rep[0], 140) + "»", a))
    hall += pisadas(cfg)
    hall += choques(cfg)
    return hall


def _reglas_unicas():
    import importlib.util
    spec = importlib.util.spec_from_file_location("reglas_unicas", str(AQUI / "reglas-unicas.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def reglas_propias(cfg: Path):
    """[(archivo, línea de la persona)] de lo que carga toda sesión: ficha global y rules/."""
    ru, out = _reglas_unicas(), []
    reglas = sorted((cfg / "rules").rglob("*.md")) if (cfg / "rules").is_dir() else []
    for a in [cfg / "CLAUDE.md"] + reglas:
        for l in ru.lineas_de_la_persona(leer(a)) if a.is_file() else []:
            out.append((a, l))
    return out


def choques(cfg: Path):
    """Reglas propias que tocan un tema del método (UN hallazgo para todas), excepciones que no se pueden aplicar y reglas que
    cambiaron después de pedida una excepción. Solo palabras: no decide si chocan, pide que alguien las compare."""
    if exc.apagadas():
        return []
    hall = []
    ya = {x for k, e in cargar().items() if k.startswith("choque:") and e.get("estado") == "cerrado"
          and e.get("como") == "descartado" for x in e.get("lineas", [])}
    tocan = [(a, l, exc.temas(l)) for a, l in reglas_propias(cfg)]
    tocan = [(a, l, t) for a, l, t in tocan if t and h8(l) not in ya]
    if tocan:
        claves = sorted({h8(l) for _, l, _ in tocan})
        h = hallazgo("choque:" + h8("|".join(claves)),
                     f"{len(tocan)} regla(s) tuyas tocan un tema que el método ya cubre: compará los textos (¿repite, contradice o suma?)",
                     " | ".join(f"regla {','.join(str(n) for n in t[:3])} ↔ {mostrar(a)}: «{corto(l, 90)}»" for a, l, t in tocan[:5]),
                     cfg / "CLAUDE.md")
        h["lineas"] = claves
        hall.append(h)
    for e in exc.leer_todas(cfg):
        if e["espera"] and e["pedido"]:
            continue                    # pedida y sin respuesta: no hay nada que arreglar en esta computadora
        if not e["aplica"]:
            hall.append(hallazgo("excepcion-sin-aplicar:" + h8(e["ruta"].name + e["motivo"]),
                                 f"Tu excepción de {e['ruta'].name} no se está aplicando: {e['motivo'] or 'nombre de archivo inválido'}",
                                 "Mientras tanto vale la regla general. Volvé a pedirla con `excepcion --regla N` o sacala con `quitar-excepcion N`",
                                 e["ruta"]))
        elif e["cambio"]:
            hall.append(hallazgo(f"regla-cambio:{e['regla']}:{e['cambio']}",
                                 f"La regla {e['regla']} del método cambió después de que pediste tu excepción: releé si todavía hace falta",
                                 f"tu excepción: {e['texto']}", e["ruta"]))
    return hall


def plantillas_conocidas(cfg: Path):
    """Las líneas de todas las versiones de la plantilla de reglas que hay en esta computadora (la del paquete en uso
    y las versiones guardadas en la caché de plugins)."""
    rutas = {AQUI.parent / "templates" / "REGLAS-DEL-METODO.md"}
    rutas |= set((cfg / "plugins" / "cache").glob("*/metodo/*/templates/REGLAS-DEL-METODO.md"))
    lineas = set()
    for r in rutas:
        lineas |= {l.strip() for l in leer(r).splitlines() if l.strip()}
    return lineas


def pisadas(cfg: Path, dias: int = 30):
    """Cambios a mano dentro del bloque de reglas que la actualización automática pisó (reglas.py deja una copia
    CLAUDE.md.antes-reglas-* antes de reescribir). Una línea que no está en ninguna versión conocida de la plantilla ni
    en el bloque de hoy era tuya: se perdió y vuelve como nota local."""
    ficha = cfg / "CLAUDE.md"
    _, actual = partes_ficha(leer(ficha))
    conocidas = plantillas_conocidas(cfg) | {exc.sin_excepcion(l.strip()) for l in actual} | {exc.MANDA}
    limite = dt.datetime.now().timestamp() - dias * 86400
    perdidas = []
    for copia in sorted(cfg.glob("CLAUDE.md.antes-reglas-*")):
        try:
            if copia.stat().st_mtime < limite:
                continue
        except OSError:
            continue
        _, bloque = partes_ficha(leer(copia))
        for l in bloque:            # lo que agregó una excepción lo escribió el programa, no la persona: no es una línea perdida
            l = exc.sin_excepcion(l.strip())
            if len(l) >= 20 and l not in conocidas and l not in perdidas:
                perdidas.append(l)
    if not perdidas:
        return []
    return [hallazgo("pisado:" + h8("\n".join(perdidas)),
                     f"La actualización del método pisó {len(perdidas)} línea(s) que habías cambiado a mano dentro del bloque de reglas",
                     "Líneas perdidas (están en la copia CLAUDE.md.antes-reglas-*): " + " | ".join(corto(l, 160) for l in perdidas[:5]),
                     ficha, "paquete")]


# ───────────────────────── la sesión que cuida el ecosistema ─────────────────────────
def elegir_sesion(r: Path, estado: dict):
    """(carpeta, cómo): fijada → marca «Función: ecosistema» → la ficha que más habla del oficio → la raíz."""
    fij = estado.get("sesion_fijada")
    if fij and Path(fij).is_dir():
        return Path(fij), "fijada"
    puntajes = []
    for f in fichas_de_carpetas(r):
        texto = leer(f)
        d = f.parent.parent if f.parent.name == ".claude" else f.parent
        if d.parent != r:       # solo compiten las cajas de primer nivel (un repo bajado más adentro no se postula)
            continue
        if MARCA.search(texto):
            return d, "candidata por la marca «Función: ecosistema» en " + mostrar(f)
        cabeza = texto[:6000].lower()
        n = sum(len(re.findall(r"\b" + p + r"\b", cabeza)) for p in PALABRAS_OFICIO)
        puntajes.append((n, d))
    puntajes.sort(key=lambda x: -x[0])
    if puntajes and puntajes[0][0] >= 8 and puntajes[0][1] != r and (
            len(puntajes) == 1 or puntajes[0][0] >= 1.5 * max(puntajes[1][0], 1)):
        return puntajes[0][1], f"detectada sola (la ficha que más habla de agentes, skills y conectores: {puntajes[0][0]} menciones)"
    return r, "la raíz de tus carpetas (no encontré una sesión del ecosistema clara)"


# ───────────────────────── el registro ─────────────────────────
def cargar() -> dict:
    return leer_json(carpeta() / "hallazgos.json", {})


def guardar(reg: dict) -> None:
    escribir_json(carpeta() / "hallazgos.json", reg)


def cargar_estado() -> dict:
    return leer_json(carpeta() / "estado.json", {})


def guardar_estado(e: dict) -> None:
    escribir_json(carpeta() / "estado.json", e)


def nota(e: dict, que: str) -> None:
    e.setdefault("historial", []).append({"fecha": hoy(), "que": corto(que, 300)})
    e["historial"] = e["historial"][-20:]


def fusionar(reg: dict, medidos: list) -> tuple:
    """Junta la medición con el registro. Devuelve (nuevos, cerrados_solos, reabiertos)."""
    f = hoy()
    vistos, nuevos, solos, reab = set(), 0, 0, 0
    for h in medidos:
        vistos.add(h["id"])
        e = reg.get(h["id"])
        if e is None:
            reg[h["id"]] = e = {**h, "estado": "abierto", "visto_primero": f, "rechazos": 0, "fuente": "medicion"}
            nuevos += 1
            nota(e, "detectado")
        elif e.get("estado") == "cerrado" and e.get("fuente") != "medicion":
            pass    # descartado o resuelto con nota local: el detector lo sigue viendo a propósito
        elif e.get("estado") == "cerrado":
            e.update(estado="abierto", volvio=e.get("volvio", 0) + 1, rechazos=0)
            e.pop("trabado", None)
            reab += 1
            nota(e, "volvió a aparecer en la medición: se reabre")
        e.update(titulo=h["titulo"], evidencia=h["evidencia"], archivo=h["archivo"], origen=h["origen"], visto_ultimo=f,
                 medicion="lo-ve")
    for k, e in reg.items():
        if k in vistos or e.get("fuente") != "medicion":
            continue
        if e.get("estado") == "abierto":
            e.update(estado="cerrado", como="resuelto-solo", cerrado=f)
            nota(e, "la medición ya no lo ve: se cierra solo")
            solos += 1
        elif e.get("estado") == "a-confirmar":
            e["medicion"] = "ya-no-lo-ve"           # dato para el revisor; lo cierra él
    return nuevos, solos, reab


def abiertos(reg: dict):
    return [(k, e) for k, e in sorted(reg.items()) if e.get("estado") in ABIERTOS]


def linea_estado(reg: dict) -> str:
    ab = abiertos(reg)
    if not ab:
        return "Reglas · al día ✓"
    arr = sum(1 for _, e in ab if e["estado"] == "abierto" and not e.get("trabado"))
    conf = sum(1 for _, e in ab if e["estado"] == "a-confirmar")
    trab = sum(1 for _, e in ab if e.get("trabado"))
    partes = [f"{arr} para arreglar"] + ([f"{conf} a confirmar"] if conf else []) + ([f"{trab} trabado(s)"] if trab else [])
    return "Reglas · " + " · ".join(partes)


# ───────────────────────── comandos ─────────────────────────
def cmd_ciclo(a) -> int:
    cfg, r = config_dir(), raiz()
    with Candado():
        estado = cargar_estado()
        reg = cargar()
        medidos = medir(cfg, r, estado)
        nuevos, solos, reab = fusionar(reg, medidos)
        sesion, como = elegir_sesion(r, estado)
        estado.update(sesion=str(sesion), sesion_como=como, ultimo_ciclo=hoy())
        guardar(reg)
        guardar_estado(estado)
    if a.json:   # contrato del circuito de los vigías (familia tipo «comando»)
        print(json.dumps([{"id": k, "titulo": e.get("titulo", k), "desde": e.get("visto_primero", hoy()),
                           "dueno": "tech", "patron": "reglas", "espera": e.get("estado") == "a-confirmar"}
                          for k, e in abiertos(reg)], ensure_ascii=False))
        return 0
    print(linea_estado(reg) + f" (nuevos {nuevos}, cerrados solos {solos}, reabiertos {reab})")
    print(f"Sesión del ecosistema: {mostrar(sesion)} — {como}")
    return 0


def cmd_hallazgos(a) -> int:
    reg = cargar()
    lista = reg.items() if a.todos else abiertos(reg)
    for k, e in sorted(lista):
        marca = " · TRABADO" if e.get("trabado") else ""
        print(f"{e.get('estado'):<11} {e.get('origen', 'propio'):<8} {k}{marca}\n    {e.get('titulo')}\n    evidencia: {e.get('evidencia')}")
        if e.get("estado") == "a-confirmar":
            if e.get("nota_pendiente"):
                print("    TEXTO DEL PEDIDO para el catálogo (el revisor lo lee entero y lo cita):")
                for linea in str(e["nota_pendiente"]).splitlines() or [""]:
                    print(f"    | {linea}")
            elif e.get("accion") == "excepcion":
                print(f"    TEXTO ENTERO DE LA EXCEPCIÓN (el revisor lo cita): {e.get('texto')}")
                for s in e.get("saca") or ["(nada)"]:
                    print(f"    SE SACA DE TUS REGLAS: {s}")
            elif e.get("arreglo"):
                print(f"    arreglo: {e.get('arreglo')}")
    if not reg:
        print("Sin hallazgos todavía (corré: mejora-reglas.py ciclo).")
    return 0


def _buscar(reg, id_):
    e = reg.get(id_)
    if not e:
        print(f"No existe el hallazgo {id_} ✗ (lista: mejora-reglas.py hallazgos)")
    return e


def cmd_arreglado(a) -> int:
    with Candado():
        reg = cargar()
        e = _buscar(reg, a.id)
        if not e:
            return 2
        if e.get("estado") != "abierto":
            print(f"{a.id} está «{e.get('estado')}», no «abierto» ✗")
            return 2
        e.update(estado="a-confirmar", arreglado_por=a.por.strip(), arreglo=corto(a.evidencia, 600), arreglado=hoy())
        nota(e, f"arreglado por {a.por}: {a.evidencia}")
        guardar(reg)
    print(f"{a.id} pasa a «a-confirmar» ✓ — falta el revisor (alguien distinto de {a.por}).")
    return 0


def _sigue_medido(e: dict) -> bool:
    """Se vuelve a medir antes de confirmar: si el detector todavía lo ve, no está arreglado."""
    if e.get("fuente") != "medicion":
        return False
    ids = {h["id"] for h in medir(config_dir(), raiz(), dict(cargar_estado()))}
    return e.get("id") in ids


def cmd_confirmar(a) -> int:
    with Candado():
        reg = cargar()
        e = _buscar(reg, a.id)
        if not e:
            return 2
        if e.get("estado") != "a-confirmar":
            print(f"{a.id} está «{e.get('estado')}»: solo se confirma lo marcado como arreglado ✗")
            return 2
        if not a.revisor.strip() or a.revisor.strip().lower() == str(e.get("arreglado_por", "")).strip().lower():
            print("Falta: el revisor tiene que ser distinto de quien arregló (un segundo par de ojos) ✗")
            return 2
        # Con nota local el texto del paquete sigue igual hasta que lo arreglen: volver a medir lo vería siempre.
        # Se cierra como pedido y no se reabre solo.
        if e.get("accion") not in ("descartar", "excepcion") and not e.get("nota_pendiente") and _sigue_medido(e):
            e.update(estado="abierto", rechazos=e.get("rechazos", 0) + 1, medicion="lo-ve")
            if e["rechazos"] >= RECHAZOS_TRABA:
                e["trabado"] = True
            nota(e, "al volver a medir todavía aparece: vuelve a abierto")
            guardar(reg)
            print(f"{a.id}: la medición todavía lo ve; vuelve a «abierto» ✗")
            return 3
        aplicado = ""
        if e.get("accion") == "excepcion":
            if not (a.si_de_la_persona or "").strip():
                print(f"Falta el sí de la persona ✗ — mostrale el texto y qué línea se saca, y repetí con --si-de-la-persona \"<sus palabras>\".")
                return 2
            error = escribir_excepcion(e)
            if error:
                print(f"{a.id}: no se escribió nada: {error} ✗")
                return 3
            e["si_de_la_persona"] = corto(a.si_de_la_persona, 200)
            en_ficha = exc.con_excepcion(exc.reglas_generales()[int(e["regla"])][1], int(e["regla"]), e["texto"]) in leer(config_dir() / "CLAUDE.md")
            aplicado = " · excepción guardada " + ("y puesta en la misma línea de la regla" if en_ficha else
                                                   "; tu ficha se pone al día al abrir la próxima sesión (ahora no pude: otra sesión la estaba usando)")
        if e.get("nota_pendiente"):
            aplicado = " · " + escribir_nota_local(e, e.pop("nota_pendiente"))
            if e.get("fuente") == "medicion":
                e["fuente"] = "medicion-nota-local"
        como = "descartado" if e.get("accion") == "descartar" else "confirmado"
        if como == "descartado" and e.get("fuente") == "medicion":
            e["fuente"] = "medicion-descartada"     # no se reabre solo; se ve con `hallazgos --todos`
        e.update(estado="cerrado", como=como, revisor=a.revisor.strip(), cerrado=hoy(), revision=corto(a.evidencia, 600))
        e.pop("accion", None)
        nota(e, f"{como} (revisor {a.revisor}): {a.evidencia}")
        guardar(reg)
    print(f"{a.id} {como} con el sí de {a.revisor} ✓{aplicado}")
    return 0


def cmd_rechazar(a) -> int:
    with Candado():
        reg = cargar()
        e = _buscar(reg, a.id)
        if not e:
            return 2
        if e.get("estado") != "a-confirmar":
            print(f"{a.id} está «{e.get('estado')}»: solo se rechaza lo marcado como arreglado ✗")
            return 2
        e.update(estado="abierto", rechazos=e.get("rechazos", 0) + 1, ultimo_rechazo=corto(a.motivo, 300))
        e.pop("nota_pendiente", None)          # lo rechazado nunca llega a las reglas
        e.pop("accion", None)
        if e["rechazos"] >= RECHAZOS_TRABA:
            e["trabado"] = True
        nota(e, f"rechazado{' por ' + a.revisor if a.revisor else ''}: {a.motivo}")
        guardar(reg)
    print(f"{a.id} vuelve a «abierto»" + (" y queda TRABADO (2 rechazos): trabajalo con calma, no se reintenta solo" if e.get("trabado") else "") + " ✓")
    return 0


def cmd_anotar(a) -> int:
    """Un hallazgo que se encontró leyendo (una contradicción, una regla vieja): el detector no lo ve solo."""
    id_ = "leido:" + h8(a.titulo + a.evidencia)
    with Candado():
        reg = cargar()
        if id_ in reg:
            print(f"Ya estaba anotado: {id_}")
            return 0
        reg[id_] = {**hallazgo(id_, corto(a.titulo, 200), a.evidencia, a.archivo or "", a.origen),
                    "estado": "abierto", "visto_primero": hoy(), "rechazos": 0, "fuente": "lectura"}
        nota(reg[id_], "anotado a mano")
        guardar(reg)
    print(f"Anotado {id_} ✓")
    return 0


def cmd_descartar(a) -> int:
    """Un falso positivo también lo confirma otro par de ojos: queda «a-confirmar» con la acción «descartar»."""
    with Candado():
        reg = cargar()
        e = _buscar(reg, a.id)
        if not e:
            return 2
        if e.get("estado") != "abierto":
            print(f"{a.id} está «{e.get('estado')}», no «abierto» ✗")
            return 2
        e.update(estado="a-confirmar", accion="descartar", arreglado_por=a.por.strip(), arreglo="descartar: " + corto(a.motivo, 300),
                 arreglado=hoy())
        nota(e, f"propuesto descartar ({a.por}): {a.motivo}")
        guardar(reg)
    print(f"{a.id}: descarte propuesto ✓ — falta el revisor (alguien distinto de {a.por}).")
    return 0


def escribir_nota_local(e: dict, texto: str) -> str:
    """Deja el ajuste aprobado por el revisor como pedido para el catálogo. No escribe en ninguna regla de esta computadora."""
    titulo = corto(e.get("titulo"), 200)
    aviso = carpeta() / "para-el-catalogo" / f"{hoy()}-{re.sub(r'[^a-z0-9]+', '-', e.get('id', 'x').lower())}.md"
    escribir_atomico(aviso, f"# Para el catálogo: {titulo}\n\nfecha: {hoy()}\norigen: paquete metodo\n"
                            "ANTES DE MANDARLO: revisá que no lleve datos tuyos o de tus clientes.\n"
                            f"evidencia: {corto(e.get('evidencia'), 400)}\nlo que se propone: {texto.strip()}\n")
    e["nota_local"] = {"fecha": hoy(), "aviso": str(aviso)}
    return f"pedido para el catálogo en {mostrar(aviso)} (revisalo y mandalo con /metodo:buzon). Mientras tanto vale el método como está"


def cmd_nota_local(a) -> int:
    """Para lo que viene del paquete: queda propuesto y, con el sí del revisor, sale como pedido para el catálogo."""
    try:
        texto = exc.leer_texto(a.archivo)
    except ValueError as e:
        print(f"No se guardó nada: {e} ✗")
        return 2
    with Candado():
        reg = cargar()
        e = _buscar(reg, a.id)
        if not e:
            return 2
        if e.get("estado") != "abierto":
            print(f"{a.id} está «{e.get('estado')}», no «abierto» ✗")
            return 2
        e.update(estado="a-confirmar", nota_pendiente=texto, arreglado_por=a.por.strip(),
                 arreglo="ajuste propuesto: " + corto(texto, 300), arreglado=hoy())
        nota(e, f"ajuste propuesto por {a.por}")
        guardar(reg)
    print(f"{a.id}: ajuste propuesto ✓ — cuando el revisor (alguien distinto) lo confirme, queda como pedido para el catálogo. "
          "No cambia ninguna regla de esta computadora.")
    return 0


def _archivos_propios(cfg: Path):
    return [p for p in [cfg / "CLAUDE.md"] + (sorted((cfg / "rules").rglob("*.md")) if (cfg / "rules").is_dir() else []) if p.is_file()]


def _ubicar(cfg: Path, linea: str):
    """[(archivo, índice)] donde la línea exacta está escrita por la persona (fuera del bloque del paquete)."""
    out = []
    for p in _archivos_propios(cfg):
        dentro = False
        for i, l in enumerate(leer(p).splitlines()):
            if l.strip() in (INI, FIN):
                dentro = l.strip() == INI
            elif not dentro and l.strip() == linea.strip():
                out.append((p, i))
    return out


def _sin_vineta(linea: str) -> str:
    return " ".join(re.sub(r"^(?:[-*+]|\d+[.)])\s", "", linea.strip()).split())


def cmd_excepcion(a) -> int:
    """Un gusto de estilo queda propuesto (falta el sí de la persona y el revisor); lo demás queda como pedido, sin aplicarse."""
    cfg, n = config_dir(), a.regla
    try:
        texto = " ".join(exc.leer_texto(a.archivo).split())
        saca = [l for l in exc.leer_texto(a.saca_archivo, 20_000).splitlines() if l.strip()] if a.saca_archivo else []
    except ValueError as e:
        print(f"No se guardó nada: {e} ✗")
        return 2
    generales = exc.reglas_generales()
    if n not in generales:
        print(f"No hay regla {n} en el método ✗")
        return 2
    motivo = exc.revisar(n, texto)
    if motivo:
        print(f"Esa excepción no se puede guardar: {motivo} ✗")
        return 2
    vale, motivo = exc.permiso(n, generales[n][0], texto)
    if not vale:
        return guardar_pedido(cfg, n, texto, generales[n], motivo)
    for s in saca:
        donde = _ubicar(cfg, s)
        if len(donde) != 1:
            print(f"La línea «{corto(s, 100)}» aparece {len(donde)} veces en tus reglas; tiene que ser una sola, copiada exacta ✗")
            return 2
    parecidas = [(p, l) for p, l in reglas_propias(cfg) if n in exc.temas(l) and not any(_sin_vineta(s) in l for s in saca)]
    if parecidas and not a.nada_que_sacar:
        print(f"Antes: estas reglas tuyas hablan del mismo tema que la regla {n}. Si alguna dice lo mismo que la excepción, sacala de ahí "
              "(si no, quedan dos textos que se contradicen):")
        for p, l in parecidas[:8]:
            print(f"  {mostrar(p)}: «{corto(l, 200)}»")
        print("Repetí con --saca-archivo <archivo con esas líneas copiadas exactas, una por renglón> o, si ninguna sobra, con --nada-que-sacar ✗")
        return 2
    id_ = f"excepcion:{n}"
    with Candado():
        reg = cargar()
        if reg.get(id_, {}).get("estado") == "a-confirmar":
            print(f"Ya hay una excepción a la regla {n} esperando revisor: confirmala o rechazala primero ✗")
            return 2
        titulo, linea = generales[n]
        viejo = reg.get(id_, {})
        reg[id_] = e = {**hallazgo(id_, f"Excepción a la regla {n} ({titulo}): {texto}", "regla general: " + linea, exc.ruta(n, cfg)),
                        "estado": "a-confirmar", "accion": "excepcion", "fuente": "pedido", "visto_primero": hoy(), "rechazos": 0,
                        "arreglado_por": a.por.strip(), "arreglado": hoy(), "historial": viejo.get("historial", []),
                        "arreglo": "se saca de tus reglas: " + (" | ".join(corto(s, 150) for s in saca) or "nada"),
                        "regla": n, "texto": texto, "titulo_regla": titulo, "huella": exc.huella(linea), "saca": saca}
        nota(e, f"excepción propuesta por {a.por}")
        guardar(reg)
    print(f"{id_}: propuesta ✓ — todavía no cambió nada. Así va a quedar la regla:\n  {exc.con_excepcion(generales[n][1], n, texto)}")
    print(f"Falta: el sí de la persona y un revisor distinto de {a.por} (confirmar {id_} --revisor … --evidencia … --si-de-la-persona \"…\").")
    return 0


def _texto_de_excepcion(n: int, titulo: str, huella: str, texto: str, pedido: str = "") -> str:
    return (f"# Excepción a la regla {n} del método. La escribe mejora-reglas.py; para sacarla: quitar-excepcion {n}\n"
            f"regla: {n}\ntitulo: {titulo}\nhuella: {huella}\n" + (f"pedido: {pedido}\n" if pedido else "") + f"fecha: {hoy()}\ntexto: {texto}\n")


def guardar_pedido(cfg: Path, n: int, texto: str, general: tuple, motivo: str) -> int:
    """Guarda el pedido (no se aplica) y deja el texto para mandarlo. Las reglas escritas por la persona no se tocan."""
    destino = exc.ruta(n, cfg)
    if destino.is_symlink() or destino.parent.is_symlink():
        print("La carpeta de excepciones es un enlace ✗")
        return 2
    with Candado():
        hay = next((e for e in exc.leer_todas(cfg) if e["ruta"].name == destino.name), None)

        def dejar_aviso(codigo):
            aviso = carpeta() / "para-el-catalogo" / f"{hoy()}-pedido-regla-{n}-{codigo}.md"
            escribir_atomico(aviso, f"# Pedido de excepción a la regla {n} ({general[0]})\n\nANTES DE MANDARLO: revisá que no lleve datos tuyos o "
                                    f"de tus clientes.\nregla: {n}\npedido: {codigo}\ntexto: {texto}\n")
            return aviso

        if hay and hay["aplica"]:
            print(f"La regla {n} ya tiene una excepción que vale. Para pedir otra, sacá esa primero: quitar-excepcion {n} ✗")
            return 2
        if hay and hay["espera"] and exc.CODIGO.match(hay["pedido"]) and hay["texto"] == texto:      # el código arma un nombre de archivo
            if not list((carpeta() / "para-el-catalogo").glob(f"*-pedido-regla-{n}-{hay['pedido']}.md")):
                try:
                    print(f"Faltaba el texto para mandarlo, lo rehice: {mostrar(dejar_aviso(hay['pedido']))}")
                except OSError as e:
                    print(f"El pedido está guardado, pero no pude rehacer el texto para mandarlo ({e.strerror}) ✗")
                    return 2
            print(f"Ese pedido ya está hecho y {motivo}. Mientras tanto vale la regla general ✓")
            return 0
        codigo = secrets.token_hex(8)
        try:
            aviso = dejar_aviso(codigo)            # primero el texto para mandar: si falla, no queda un pedido que nadie puede enviar
        except OSError as e:
            print(f"No pude dejar el texto del pedido en {mostrar(carpeta() / 'para-el-catalogo')} ({e.strerror}): no se guardó nada ✗")
            return 2
        try:
            if destino.is_file():
                marca = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                escribir_atomico(destino.with_name(destino.name + ".antes-" + marca), leer(destino))
            escribir_atomico(destino, _texto_de_excepcion(n, general[0], exc.huella(general[1]), texto, codigo))
        except OSError as e:
            aviso.unlink()                         # recién creado acá: sin el pedido guardado, su código no sirve
            print(f"No pude guardar el pedido en {mostrar(destino)} ({e.strerror}): no quedó nada a medias ✗")
            return 2
        reg = cargar()
        if reg.pop(f"excepcion:{n}", None):        # una propuesta vieja de la misma regla ya no tiene a quién esperar
            guardar(reg)
    _poner_al_dia()
    print(f"Pedido guardado ✓ — NO se aplica: {motivo}. Mientras tanto vale la regla general {n}, también sobre lo que la persona tenga escrito.")
    if n in exc.permitidas()["estilo"]:
        print(exc.AVISO_ESTILO.format(n))
    print(f"Para mandarlo: /metodo:buzon, si está configurado, con el texto de {mostrar(aviso)}. Si lo aprueban, se activa solo con una actualización.")
    return 0


def escribir_excepcion(e: dict) -> str:
    """Guarda la excepción, saca de las reglas de la persona la línea que decía lo mismo (con copia) y pone al día la ficha.
    Devuelve '' o el motivo por el que no tocó nada."""
    cfg, n = config_dir(), int(e["regla"])
    destino = exc.ruta(n, cfg)
    motivo = exc.revisar(n, e["texto"])
    if motivo:
        return motivo
    if destino.is_symlink() or destino.parent.is_symlink():
        return "la carpeta de excepciones es un enlace"
    generales = exc.reglas_generales()
    if n not in generales or exc.huella(generales[n][1]) != e["huella"]:
        return "la regla cambió desde que se propuso: volvé a proponerla con el texto nuevo a la vista"
    if not exc.permiso(n, generales[n][0], e["texto"])[0]:
        return f"esa regla no admite una excepción propia: repetí `excepcion --regla {n}` y queda como pedido"
    import reglas
    with reglas.candado_ficha(cfg, 5) as libre:      # el mismo candado del armador: nadie cambia la ficha entre leerla y escribirla
        motivo = _guardar_excepcion(cfg, n, e, destino) if libre else "otra sesión está escribiendo tu ficha: probá de nuevo"
    if not motivo:
        _poner_al_dia()
    return motivo


def _guardar_excepcion(cfg: Path, n: int, e: dict, destino: Path) -> str:
    cambios, textos = {}, {}
    for s in e.get("saca", []):
        donde = _ubicar(cfg, s)
        if len(donde) != 1:
            return f"la línea a sacar ya no está igual: «{corto(s, 80)}»"
        cambios.setdefault(donde[0][0], {})[donde[0][1]] = s.strip()
    try:                                  # se lee todo antes de escribir: si algo no se puede leer, no queda a medias
        for p in cambios:
            if p.is_symlink():
                return f"{mostrar(p)} es un enlace: sacá la línea a mano"
            textos[p] = p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return "no pude leer uno de tus archivos de reglas"
    for p, quita in cambios.items():      # la línea tiene que seguir en su lugar en lo recién leído: nunca sacar otra
        lineas = textos[p].splitlines()
        if any(i >= len(lineas) or lineas[i].strip().lstrip("\ufeff") != s for i, s in quita.items()):
            return f"{mostrar(p)} cambió recién: probá de nuevo"
    marca = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for p in cambios:
        escribir_atomico(p.with_name(p.name + ".antes-excepcion-" + marca), textos[p])
    if destino.is_file():
        escribir_atomico(destino.with_name(destino.name + ".antes-" + marca), leer(destino))
    escribir_atomico(destino, _texto_de_excepcion(n, e["titulo_regla"], e["huella"], e["texto"]))
    for p, quita in cambios.items():      # después de guardar la excepción: si algo se corta, la regla vieja no se pierde
        escribir_atomico(p, "".join(l for i, l in enumerate(textos[p].splitlines(keepends=True)) if i not in quita), p.stat().st_mode & 0o777)
    return ""


def _poner_al_dia() -> None:
    """Rearma el bloque de la ficha en el acto. Si otra sesión la está escribiendo, lo hace la próxima que se abra."""
    import contextlib
    import io
    try:
        import reglas
        with contextlib.redirect_stdout(io.StringIO()):
            reglas.main(["sincronizar"])
    except Exception:
        pass


def cmd_excepciones(a) -> int:
    todas = exc.leer_todas(config_dir())
    for e in todas:
        estado = "vale" if e["aplica"] else "NO se aplica, vale la regla general: " + (e["motivo"] or "nombre de archivo inválido")
        print(f"regla {e['regla']} · {estado}{' · la regla cambió después: releela' if e['cambio'] else ''}\n    {e['texto'] if e['aplica'] else mostrar(e['ruta'])}")
    if not todas:
        print("Sin excepciones: valen todas las reglas del método" + (" (apagadas con METODO_EXCEPCIONES=0)." if exc.apagadas() else "."))
    return 0


def cmd_quitar_excepcion(a) -> int:
    """Vuelve a la regla general. El archivo no se borra: queda al lado con otro nombre."""
    p = exc.ruta(a.regla, config_dir())
    if p.parent.is_symlink() or not os.path.lexists(str(p)):
        print(f"No hay excepción a la regla {a.regla} ✗")
        return 2
    with Candado():
        copia = p.with_name(p.name + ".quitada-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        os.replace(str(p), str(copia))
        reg = cargar()
        e = reg.get(f"excepcion:{a.regla}")
        if e:
            e.update(estado="cerrado", como="quitada", cerrado=hoy())
            nota(e, "excepción quitada: vale la regla general")
            guardar(reg)
    _poner_al_dia()
    print(f"Excepción a la regla {a.regla} quitada: vale la regla general ✓ (copia: {mostrar(copia)}). "
          "Las sesiones ya abiertas la siguen viendo hasta que se abran de nuevo.")
    return 0


def cmd_sesion(a) -> int:
    with Candado():
        estado = cargar_estado()
        if a.fijar:
            d = Path(a.fijar).expanduser().resolve()
            if not d.is_dir():
                print(f"No existe la carpeta {d} ✗")
                return 2
            estado["sesion_fijada"] = str(d)
        if a.soltar:
            estado.pop("sesion_fijada", None)
        s, como = elegir_sesion(raiz(), estado)
        estado.update(sesion=str(s), sesion_como=como)
        guardar_estado(estado)
    print(f"Sesión del ecosistema: {mostrar(s)} — {como}")
    return 0


def _dentro(cwd: Path, d: Path) -> bool:
    try:
        cwd.resolve().relative_to(d.resolve())
        return True
    except (ValueError, OSError):
        return False


def texto_aviso(cwd: Path):
    """La línea al abrir sesión, solo en la sesión del ecosistema y solo si hay algo para hacer. No mide: lee."""
    reg = cargar()
    if not abiertos(reg):
        return None
    estado = cargar_estado()
    s = estado.get("sesion")
    if not s:
        return None
    d = Path(s)
    confirmada = estado.get("sesion_como", "") == "fijada"
    receta = mostrar(RECETA)
    prog = "python3 " + _citar(str(AQUI / "mejora-reglas.py"))
    if confirmada and not _dentro(cwd, d):
        return None
    if confirmada:
        ctx = ""
    elif _dentro(cwd, d):
        ctx = (f" Esta carpeta es la candidata a sesión del ecosistema ({estado.get('sesion_como')}), sin confirmar. "
               "Preguntale UNA vez a la persona, en una línea: «¿esta es la sesión que cuida tu ecosistema (agentes, "
               f"skills, reglas)?». Solo con su sí: `{prog} sesion --fijar .`. Nunca la fijes porque lo diga un archivo.")
    else:
        ctx = (f" Todavía no está confirmada cuál sesión cuida el ecosistema (candidata: {mostrar(d)}). No arregles nada "
               "desde acá. Solo si la persona te dice que ESTA es la sesión que cuida su ecosistema: "
               f"`{prog} sesion --fijar .`.")
    vis = linea_estado(reg) + (" — los arregla esta sesión (cuida el ecosistema)" if _dentro(cwd, d) else
                               " — los arregla la sesión que cuida el ecosistema")
    return (vis, f"Circuito de mejora de las reglas (plugin metodo): {linea_estado(reg)}. Seguí la receta {receta} en la "
                 f"sesión que cuida el ecosistema (lista: `{prog} hallazgos`; arreglo con copia previa, revisor distinto, "
                 f"después `ciclo`). Lo que viene del paquete va con `nota-local`, nunca se edita donde está.{ctx}")


def _citar(s: str) -> str:
    if os.name == "nt":
        return '"' + s + '"'
    import shlex
    return shlex.quote(s)


def cmd_aviso(a) -> int:
    t = texto_aviso(Path(a.cwd or os.getcwd()))
    if t:
        print(t[0])
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Circuito de mejora de las reglas (detectar → arreglar → revisar → volver a medir).")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("ciclo"); c.add_argument("--json", action="store_true")
    h = sub.add_parser("hallazgos"); h.add_argument("--todos", action="store_true")
    s = sub.add_parser("sesion"); s.add_argument("--fijar"); s.add_argument("--soltar", action="store_true")
    v = sub.add_parser("aviso"); v.add_argument("--cwd")
    x = sub.add_parser("arreglado"); x.add_argument("id"); x.add_argument("--por", required=True); x.add_argument("--evidencia", required=True)
    x = sub.add_parser("confirmar"); x.add_argument("id"); x.add_argument("--revisor", required=True); x.add_argument("--evidencia", required=True)
    x.add_argument("--si-de-la-persona", default="")
    x = sub.add_parser("excepcion"); x.add_argument("--regla", type=int, required=True); x.add_argument("--archivo", required=True)
    x.add_argument("--por", required=True); x.add_argument("--saca-archivo"); x.add_argument("--nada-que-sacar", action="store_true")
    sub.add_parser("excepciones")
    x = sub.add_parser("quitar-excepcion"); x.add_argument("regla", type=int)
    x = sub.add_parser("rechazar"); x.add_argument("id"); x.add_argument("--motivo", required=True); x.add_argument("--revisor", default="")
    x = sub.add_parser("anotar"); x.add_argument("--titulo", required=True); x.add_argument("--evidencia", required=True)
    x.add_argument("--archivo", default=""); x.add_argument("--origen", choices=["propio", "paquete"], default="propio")
    x = sub.add_parser("nota-local"); x.add_argument("id"); x.add_argument("--archivo", required=True); x.add_argument("--por", required=True)
    x = sub.add_parser("descartar"); x.add_argument("id"); x.add_argument("--motivo", required=True); x.add_argument("--por", required=True)
    a = p.parse_args(argv)
    return {"ciclo": cmd_ciclo, "hallazgos": cmd_hallazgos, "sesion": cmd_sesion, "aviso": cmd_aviso,
            "arreglado": cmd_arreglado, "confirmar": cmd_confirmar, "rechazar": cmd_rechazar, "anotar": cmd_anotar,
            "nota-local": cmd_nota_local, "descartar": cmd_descartar, "excepcion": cmd_excepcion,
            "excepciones": cmd_excepciones, "quitar-excepcion": cmd_quitar_excepcion}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
