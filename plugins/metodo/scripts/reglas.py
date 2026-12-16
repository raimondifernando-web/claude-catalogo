#!/usr/bin/env python3
"""reglas.py — mantiene al día, solo, el bloque de reglas del método en la ficha global del usuario.

Lo llama el hook SessionStart del paquete `metodo`. No pregunta nada y no muestra nada si no cambió nada.
- Las reglas viven en ~/.claude/CLAUDE.md entre <!-- reglas-del-metodo:inicio --> y <!-- reglas-del-metodo:fin -->.
- Si la plantilla del paquete instalado es distinta, reemplaza SOLO lo que está entre las marcas.
- Bloque viejo sin marcas (copiado a mano): lo migra solo si cada línea coincide con la plantilla; si no, no toca.
- Antes de cambiar guarda una copia con fecha y hora. Escritura atómica (archivo temporal + rename) y candado:
  si otra sesión está escribiendo, esta no hace nada.
- Tus excepciones (<config>/metodo/excepciones/, ver excepciones.py) van en la misma línea de la regla que cambian: Claude
  nunca recibe la regla general y tu excepción como dos textos sueltos. Si una no se puede usar, vale la regla y se dice.
Uso: python3 reglas.py sincronizar [--plantilla RUTA] [--ficha RUTA]
"""
import contextlib
import os, re, sys, tempfile, time
try:
    import fcntl   # Mac y Linux
except ImportError:   # Windows: candado con msvcrt (0.85.0, piloto Windows)
    fcntl = None
    import msvcrt
from pathlib import Path

INI = "<!-- reglas-del-metodo:inicio -->"
FIN = "<!-- reglas-del-metodo:fin -->"
TITULO = re.compile(r"^# Las [0-9]+ reglas del método\s*$")
FIN_LEGADO = "Lo corre quien verifica, no el mismo agente que hizo la copia."


def bloque_nuevo(plantilla: Path) -> list:
    lineas = plantilla.read_text(encoding="utf-8").splitlines()
    # línea 1 = título; líneas 3-4 = nota para quien copia (no van); desde la 5 en adelante, el texto
    return [INI, lineas[0]] + lineas[4:] + [FIN]


@contextlib.contextmanager
def candado_ficha(carpeta: Path, espera: float = 0):
    """True si esta sesión es la única que escribe la ficha; False si otra la está escribiendo."""
    fin = time.time() + espera
    with open(str(carpeta / ".reglas-del-metodo.lock"), "w") as candado:
        while True:
            try:
                if fcntl:
                    fcntl.flock(candado, fcntl.LOCK_EX | fcntl.LOCK_NB)
                else:
                    msvcrt.locking(candado.fileno(), msvcrt.LK_NBLCK, 1)
                libre = True
                break
            except OSError:
                libre = False
                if time.time() >= fin:
                    break
                time.sleep(0.1)
        yield libre


def con_excepciones(bloque: list, cfg: Path, plantilla: Path, previo=()) -> tuple:
    """(bloque con las excepciones que valen y la línea que dice quién manda, aviso: cuáles valen y cuáles no). Ante cualquier error, el bloque general."""
    try:
        import excepciones
        lineas, todas = excepciones.aplicar(bloque, cfg, plantilla)
        lineas = excepciones.con_manda(lineas, cfg, previo)
        return lineas, "\n".join(x for x in (excepciones.linea_de_vigentes(todas), excepciones.linea_de_aviso(todas), excepciones.aviso_local(cfg)) if x)
    except Exception as e:
        return bloque, ("Reglas del método: no pude revisar las excepciones ni poner la línea que dice qué regla manda ({}). Quedan las reglas "
                        "generales solas: reinstalá el paquete metodo ✗".format(type(e).__name__))


def numero(bloque: list) -> str:
    m = re.search(r"[0-9]+", bloque[1])
    return m.group(0) if m else "?"


def sin_vacias(lineas):
    return [l for l in lineas if l.strip()]


def escribir_atomico(ficha: Path, lineas: list, fin_de_linea: str = "\n"):
    destino = ficha.resolve() if ficha.is_symlink() else ficha
    modo = destino.stat().st_mode & 0o777 if destino.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=".CLAUDE.md.", dir=str(destino.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(fin_de_linea.join(lineas) + fin_de_linea)
        os.chmod(tmp, modo)
        os.replace(tmp, destino)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise


_RESPALDADAS = set()   # fichas ya respaldadas en esta corrida: una sola copia aunque se cambie dos veces (reglas + guía)


def respaldo(ficha: Path, guardar: int = 5):
    if ficha.exists() and str(ficha) not in _RESPALDADAS:
        _RESPALDADAS.add(str(ficha))
        base = ficha.name + ".antes-reglas-" + time.strftime("%Y%m%d-%H%M%S")
        copia, i = ficha.with_name(base), 1
        while os.path.lexists(str(copia)):   # dos cambios en el mismo segundo: otra copia, nunca pisar ni abandonar el cambio
            copia, i = ficha.with_name("{}-{}".format(base, i)), i + 1
        fd = os.open(copia, os.O_WRONLY | os.O_CREAT | os.O_EXCL, ficha.stat().st_mode & 0o777)   # con los permisos de la ficha desde el inicio
        with os.fdopen(fd, "wb") as f: f.write(ficha.read_bytes())
        viejas = sorted(ficha.parent.glob(ficha.name + ".antes-reglas-*"))[:-guardar]
        for v in viejas:
            try: v.unlink()
            except OSError: pass


def sincronizar(plantilla: Path, ficha: Path) -> str:
    """Devuelve '' si no hizo nada, o una línea para mostrar."""
    if not plantilla.is_file():
        return ""
    general = bloque_nuevo(plantilla)
    crudo = ficha.read_bytes().decode("utf-8") if ficha.exists() else ""
    eol = "\r\n" if "\r\n" in crudo else "\n"
    actual = crudo.splitlines()
    ni, nf = actual.count(INI), actual.count(FIN)
    previo = actual[actual.index(INI):actual.index(FIN)] if ni == nf == 1 else []
    nuevo, _ = con_excepciones(general, ficha.parent, plantilla, previo)
    if ni or nf:
        if ni != 1 or nf != 1 or actual.index(INI) > actual.index(FIN):
            return "Reglas del método: las marcas de tu ficha están incompletas, no toqué nada. Que la sesión que cuida tu ecosistema las repare (mejora-reglas.py) ✗"
        a, b = actual.index(INI), actual.index(FIN)
        if actual[a:b + 1] == nuevo:
            return ""
        respaldo(ficha)
        escribir_atomico(ficha, actual[:a] + nuevo + actual[b + 1:], eol)
        return "Reglas del método actualizadas a {} ✓".format(numero(nuevo))
    titulos = [i for i, l in enumerate(actual) if TITULO.match(l)]
    if titulos:
        a = titulos[0]
        fin = next((i for i in range(a + 1, len(actual)) if FIN_LEGADO in actual[i]), None)
        permitidas = set(sin_vacias(general))
        completa = plantilla.with_name("REGLAS-DEL-METODO-COMPLETO.md")
        if completa.is_file():   # un bloque largo copiado a mano antes de la versión corta también se migra
            permitidas |= set(sin_vacias(completa.read_text(encoding="utf-8").splitlines()))
        if fin is None or any(l not in permitidas for l in sin_vacias(actual[a + 1:fin + 1])):
            return "Reglas del método: tu ficha tiene algo distinto a la plantilla, no toqué nada. Que la sesión que cuida tu ecosistema lo revise (mejora-reglas.py) ✗"
        respaldo(ficha)
        escribir_atomico(ficha, actual[:a] + nuevo + actual[fin + 1:], eol)
        return "Reglas del método actualizadas a {} ✓".format(numero(nuevo))
    ficha.parent.mkdir(parents=True, exist_ok=True)
    respaldo(ficha)
    escribir_atomico(ficha, actual + [""] + nuevo, eol)
    return "Reglas del método agregadas ({}) ✓".format(numero(nuevo))


GINI = "<!-- guia-modelos:inicio -->"
GFIN = "<!-- guia-modelos:fin -->"
IMPORTAR = "@GUIA-MODELOS.md"


def sincronizar_guia(base: Path, ficha: Path) -> str:
    """Escribe <config>/GUIA-MODELOS.md (armada con el radar del paquete) y hace que la ficha la importe.

    Solo escribe si cambió el radar. Si ya hay una guía propia (archivo sin nuestra marca o un `@GUIA-MODELOS.md` fuera de
    nuestro bloque) no toca nada. Nunca rompe la sincronización de reglas: cualquier error se calla."""
    try:
        import guia_modelos
        destino = base / "GUIA-MODELOS.md"
        crudo = ficha.read_bytes().decode("utf-8") if ficha.exists() else ""
        eol = "\r\n" if "\r\n" in crudo else "\n"
        actual = crudo.splitlines()
        tiene = GINI in actual and GFIN in actual and actual.index(GINI) < actual.index(GFIN)
        fuera = actual[:actual.index(GINI)] + actual[actual.index(GFIN) + 1:] if tiene else actual
        propia = (destino.exists() and guia_modelos.MARCA not in destino.read_text(encoding="utf-8")[:300]) \
            or any(l.strip() == IMPORTAR for l in fuera)
        if propia:
            return ""
        texto = guia_modelos.texto_actual()
        if texto is None:
            return ""
        hecho = []
        if not destino.exists() or destino.read_text(encoding="utf-8") != texto:
            fd, tmp = tempfile.mkstemp(prefix=".GUIA-MODELOS.", dir=str(base))
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(texto)
            os.chmod(tmp, 0o644)
            os.replace(tmp, destino)
            hecho.append("guía de modelos al día")
        if not tiene:
            respaldo(ficha)
            escribir_atomico(ficha, actual + ([""] if actual else []) + [GINI, IMPORTAR, GFIN], eol)
            hecho.append("importada en tu ficha")
        return ("Guía de modelos: " + ", ".join(hecho) + " ✓") if hecho else ""
    except Exception:
        return ""


NOMBRE = re.compile(r"^\s*(?:[-*]\s*)?(Llamame)\s*:\s*(.+?)\s*$")
VARIOS = re.compile(r"^\s*(?:[-*]\s*)?Personas en esta computadora\s*:\s*(.+?)\s*$")


def aviso_nombre(ficha: Path) -> str:
    """Regla 24: una línea para el arranque con el nombre de quien trabaja, o con lo que falta. Solo lee."""
    try:
        lineas = ficha.read_text(encoding="utf-8").splitlines() if ficha.exists() else []
    except (OSError, UnicodeDecodeError):
        return ""
    if INI in lineas and FIN in lineas and lineas.index(INI) < lineas.index(FIN):
        a, b = lineas.index(INI), lineas.index(FIN)
        lineas = lineas[:a] + lineas[b + 1:]     # el ejemplo que trae el bloque de reglas no cuenta
    limpias = [l.replace("*", "") for l in lineas]
    for l in limpias:
        m = VARIOS.match(l)
        if m:
            nombres = [n.strip() for n in re.split(r"[,;/]| y ", m.group(1)) if n.strip()]
            if len(nombres) > 1:
                return ("Quién habla: en esta computadora trabajan {} ({}). Preguntá quién es ANTES de saludar y "
                        "llamalo por su nombre en toda la sesión (regla 24).").format(len(nombres), ", ".join(nombres))
            if nombres:
                return "Quién habla: {}. Llamalo por ese nombre en toda la sesión, también al delegar (regla 24).".format(nombres[0])
    for l in limpias:
        m = NOMBRE.match(l)
        if m and m.group(2) not in ("…", "..."):
            return "Quién habla: {}. Llamalo por ese nombre en toda la sesión, también al delegar (regla 24).".format(m.group(2))
    return ("Falta cómo querés que te llame (línea «Llamame:») en la ficha personal: preguntá UNA vez «¿cómo querés que "
            "te llame?» y escribí la respuesta en {} (fuera del bloque de reglas) en una línea «Llamame: …». No asumas el "
            "nombre formal ni el del correo, y no lo vuelvas a preguntar (regla 24).").format(ficha)


def main(argv):
    if not argv or argv[0] != "sincronizar":
        print(__doc__); return 2
    args = dict(zip(argv[1::2], argv[2::2]))
    raiz = os.environ.get("CLAUDE_PLUGIN_ROOT", str(Path(__file__).resolve().parent.parent))
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude"))
    plantilla = Path(args.get("--plantilla", str(Path(raiz) / "templates" / "REGLAS-DEL-METODO.md")))
    ficha = Path(args.get("--ficha", str(base / "CLAUDE.md")))
    ficha.parent.mkdir(parents=True, exist_ok=True)
    with candado_ficha(ficha.parent) as libre:
        if not libre:
            return 0  # otra sesión está escribiendo: ella se encarga
        linea = sincronizar(plantilla, ficha)
        aviso_exc = con_excepciones([], ficha.parent, plantilla)[1]
        guia = "" if "✗" in linea else sincronizar_guia(ficha.parent, ficha)   # ficha con marcas rotas: no se toca nada
        try:   # el registro de IA con «no entrenar»: nace vacío y explicado; si no se puede, la sesión arranca igual
            import registro_no_entrena
            registro = registro_no_entrena.asegurar(base)
        except Exception:
            registro = ""
    if guia:
        print(guia)
    if linea:
        print(linea)
    if aviso_exc:
        print(aviso_exc)
    if registro:
        print(registro)
    nombre = aviso_nombre(ficha)
    if nombre:
        print(nombre)
    return 0


if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):   # Windows: la consola no es UTF-8 y los avisos llevan acentos
        try: _f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError): pass
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        sys.exit(0)  # nunca trabar el arranque de una sesión
