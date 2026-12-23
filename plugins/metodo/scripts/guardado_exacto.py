#!/usr/bin/env python3
"""guardado_exacto.py — guardar en git UN cambio propio en una carpeta donde otras sesiones pueden estar trabajando.

Disparador: encadenado — lo usa estructura_orden.py (el orden automático y su «deshacer»). No se corre a mano.

Qué asegura:
  · el commit lleva exactamente los bytes que recibe: lo que otra sesión tenga sin guardar, preparado o escribiendo no entra;
  · nada de eso se pisa en el disco ni en el índice: si algo no está como se leyó, no se hace nada;
  · mientras cambia algo tiene la traba del propio git (`.git/index.lock`): otra sesión no puede preparar ni guardar en el medio;
  · antes de tocar deja anotado qué va a hacer (`diario`): si la compu se apaga a la mitad, `recuperar` lo termina o lo deshace.

`git` es la función de quien llama: git(caja, *args, entorno=None, timeout=10) -> (código, salida).
"""
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

A_MEDIAS = ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG")
FIRMA = "metodo: guardado automático en curso "


class NoSePudo(Exception):
    """Motivo, en criollo, por el que no se guardó. La carpeta queda como estaba."""


def _git_crudo(*args):
    """Para lo que devuelve bytes."""
    import estructura as E
    return subprocess.run(["git", "--no-optional-locks", *args], capture_output=True, timeout=60, env=E.entorno_limpio())


def sin_enlaces(caja: Path, rel: str) -> Path:
    """La ruta en el disco, si queda adentro de la caja y ningún tramo es un enlace. Se mira ANTES de leer: un enlace puede llevar a algo privado."""
    partes = rel.split("/")
    if not rel or rel.startswith("/") or "\\" in rel or ":" in partes[0] or any(p in ("", ".", "..") or p.lower() == ".git" for p in partes):
        raise NoSePudo("una de las rutas sale de la carpeta")
    f = caja
    for p in partes:
        f = f / p
        if f.is_symlink():
            raise NoSePudo(f"{rel} es un enlace o sale de la caja")
    if not f.parent.resolve().is_relative_to(caja.resolve()):
        raise NoSePudo(f"{rel} es un enlace o sale de la caja")
    return f


def _nuevo(f: Path, datos: bytes):
    """Crea el archivo desde cero. Nunca escribe a través de uno que ya estaba: podría ser un enlace a otra parte."""
    if os.path.lexists(f):
        f.unlink()
    with open(f, "xb") as fh:
        fh.write(datos)


def contenido(caja: Path, objeto: str, rel: str) -> bytes:
    """Los bytes de un objeto de git como quedarían en el disco en `rel` (con el fin de línea y los filtros de la carpeta)."""
    r = _git_crudo("-C", str(caja), "cat-file", "--filters", "--path=" + rel, objeto)
    if r.returncode != 0:
        raise NoSePudo(f"git no pudo leer {rel}")
    return r.stdout


def crudo(caja: Path, objeto: str) -> bytes:
    """Los bytes tal cual los guarda git."""
    r = _git_crudo("-C", str(caja), "cat-file", "blob", objeto)
    if r.returncode != 0:
        raise NoSePudo("git no pudo leer su historia")
    return r.stdout


def blob_en(git, caja: Path, cuando: str, rel: str):
    """(modo, blob) de `rel` en ese commit, o None si no estaba. Un error no es «no estaba»."""
    c, l = git(caja, "ls-tree", cuando, "--", rel)
    if c != 0:
        raise NoSePudo("git no pudo leer su historia")
    return (l.split()[0], l.split()[2]) if l else None


def hacer_blob(git, caja: Path, rel: str, datos: bytes, *extra) -> str:
    with tempfile.TemporaryDirectory(prefix="metodo-orden-") as td:
        copia = Path(td) / "contenido"
        copia.write_bytes(datos)
        c, b = git(caja, "hash-object", *extra, *(() if "--no-filters" in extra else ("--path=" + rel,)), str(copia))
    if c != 0:
        raise NoSePudo("git no pudo guardar el contenido")
    return b


def unir_textos(actual: bytes, base: bytes, otro: bytes):
    """Une los cambios base→otro sobre `actual`. None si chocan."""
    with tempfile.TemporaryDirectory(prefix="metodo-orden-") as td:
        rutas = []
        for n, b in enumerate((actual, base, otro)):
            rutas.append(os.path.join(td, str(n)))
            Path(rutas[-1]).write_bytes(b)
        r = _git_crudo("merge-file", "-p", *rutas)
        return r.stdout if r.returncode == 0 else None


def _bytes(f: Path):
    """Contenido del archivo, o None si no hay nada en esa ruta."""
    try:
        return f.read_bytes()
    except FileNotFoundError:
        if f.is_symlink():
            raise NoSePudo(f"{f.name} es un enlace")
        return None
    except OSError as e:
        raise NoSePudo(f"no se pudo leer {f.name} ({type(e).__name__})")


def _comprobar(git, caja: Path, rama: str, base: str, cambios: dict, viejos: dict):
    """Nadie movió nada desde que se leyó: rama, último commit, índice y disco."""
    if git(caja, "symbolic-ref", "-q", "HEAD") != (0, rama) or git(caja, "rev-parse", "HEAD") != (0, base):
        raise NoSePudo("otra sesión guardó o cambió de rama justo ahora")
    if any((caja / ".git" / m).exists() for m in A_MEDIAS):
        raise NoSePudo("git está a mitad de algo")
    for rel, (antes, _nuevo) in cambios.items():
        # «icase»: en Mac y Windows CLAUDE.md y claude.md son el mismo archivo del disco
        c, out = git(caja, "ls-files", "-v", "-s", "-z", "--", ":(top,literal,icase)" + rel)
        esperado = f"H {viejos[rel][0]} {viejos[rel][1]} 0\t{rel}\0" if viejos[rel] else ""
        # la letra que no es «H» dice que alguien le pidió a git que no mire ese archivo: tiene algo propio que no quiere guardar
        if c != 0 or out.rstrip("\0") != esperado.rstrip("\0"):
            raise NoSePudo(f"{rel} tiene algo preparado para guardar, o git no lo sigue de la forma normal")
        padre = caja
        for parte in Path(rel).parts[:-1]:   # en Mac y Windows «Docs» y «docs» son la misma carpeta, pero para git son dos
            if (padre / parte).exists() and parte not in os.listdir(padre):
                raise NoSePudo(f"ya hay una carpeta «{parte}» escrita con otras mayúsculas")
            padre = padre / parte
        sin_enlaces(caja, rel)
        if _bytes(caja / rel) != antes:
            raise NoSePudo(f"{rel} tiene cambios sin guardar (puede estar editándolo otra sesión)")


def _cambiar(f: Path, antes, nuevo, aparte: Path):
    """Pasa el archivo de `antes` a `nuevo` (None = no existe) solo si sigue como `antes`. Todo o nada."""
    if antes is None:
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(f, "xb") as fh:
                fh.write(nuevo)
        except FileExistsError:
            raise NoSePudo(f"{f.name} apareció recién: no se toca")
        return
    if nuevo is None:
        os.replace(f, aparte)
        if aparte.read_bytes() == antes:
            aparte.unlink()
            return
        if not f.exists():
            os.replace(aparte, f)   # alguien le escribió en ese instante: vuelve a su lugar con lo suyo
        raise NoSePudo(f"{f.name} cambió recién: no se toca")
    _nuevo(aparte, nuevo)
    shutil.copymode(f, aparte)
    viejo = None if os.name == "nt" else open(f, "rb")   # Windows no deja reemplazar un archivo abierto: ahí se niega solo
    try:
        if f.read_bytes() != antes:
            raise NoSePudo(f"{f.name} cambió recién: no se toca")
        os.replace(aparte, f)
        if viejo:
            real = viejo.read()
            if real != antes:   # alguien le escribió entre la última mirada y el reemplazo: se le devuelve
                _nuevo(aparte, real)
                shutil.copymode(f, aparte)
                os.replace(aparte, f)
                raise NoSePudo(f"{f.name} cambió recién: no se toca")
    finally:
        if viejo:
            viejo.close()
        if os.path.lexists(aparte):
            aparte.unlink()


def _volver(caja: Path, cambios: dict, aparte: Path) -> bool:
    """Deja como estaba lo que ya se había cambiado. Lo que otra sesión escribió encima se queda con lo suyo. False si algo no se pudo."""
    bien = True
    for rel, (antes, nuevo) in cambios.items():
        try:
            hay = _bytes(caja / rel)
            if hay == nuevo and hay != antes:
                _cambiar(caja / rel, hay, antes, aparte)
            elif antes is None and hay is not None and nuevo.startswith(hay):   # se cortó mientras lo escribía
                (caja / rel).unlink()
        except NoSePudo:
            pass   # cambió recién: es de otra sesión
        except OSError:
            bien = False
    return bien


def _copiar_indice(origen: Path, destino: Path):
    """Copia entera o nada, y con su fecha: git la usa para saber qué archivos tiene que volver a mirar (con fecha nueva, una edición
    hecha en ese mismo segundo le quedaba invisible)."""
    parcial = destino.with_name(destino.name + "-parcial")
    _nuevo(parcial, origen.read_bytes())
    shutil.copystat(origen, parcial)
    os.replace(parcial, destino)


def _trabar(traba: Path, firma: str, aparte: Path):
    """Crea la traba ya firmada, o falla si existe: una traba vacía no se sabría de quién es."""
    _nuevo(aparte, firma.encode("utf-8"))
    try:
        try:
            os.link(aparte, traba)
        except FileExistsError:
            raise
        except OSError:   # el disco no admite enlaces duros
            with open(traba, "x", encoding="utf-8") as fh:
                fh.write(firma)
    finally:
        aparte.unlink()


def _reemplazar(origen: Path, destino: Path):
    for n in range(20):   # en Windows otro programa puede tenerlo abierto un instante
        try:
            os.replace(origen, destino)
            return
        except PermissionError:
            if n == 19:
                raise
            time.sleep(0.05)


def guardar(git, caja: Path, rama: str, base: str, cambios: dict, mensaje: str, diario: Path, entrada: dict) -> str:
    """Escribe `cambios` ({ruta: (bytes que hay, bytes que van)}; None = no existe) en el disco y los guarda en un commit sobre
    `base` en `rama` (refs/heads/…). Devuelve el commit o levanta NoSePudo con la carpeta como estaba.
    `diario`: archivo donde queda anotado; lo borra quien llama, cuando ya registró `entrada`."""
    gd = caja / ".git"
    traba, indice, indice_nuevo, indice_antes, aparte = (gd / "index.lock", gd / "index", gd / "metodo-indice", gd / "metodo-indice-antes",
                                                         gd / "metodo-archivo")
    viejos, nuevos = {}, {}
    with tempfile.TemporaryDirectory(prefix="metodo-orden-") as td:
        for rel, (antes, nuevo) in cambios.items():
            sin_enlaces(caja, rel)
            viejos[rel] = blob_en(git, caja, base, rel)
            if (antes is None) != (viejos[rel] is None) or (viejos[rel] and viejos[rel][0] not in ("100644", "100755")):
                raise NoSePudo(f"{rel} no está guardado en git como un archivo común")
            if antes is None and git(caja, "check-ignore", "-q", "--", rel)[0] == 0:
                raise NoSePudo(f"{rel} está ignorado: la persona decidió que git no lo guarde")
            if antes is not None and hacer_blob(git, caja, rel, antes) != viejos[rel][1]:
                raise NoSePudo(f"{rel} tiene cambios sin guardar (puede estar editándolo otra sesión)")
            nuevos[rel] = None if nuevo is None else (viejos[rel][0] if viejos[rel] else "100644", hacer_blob(git, caja, rel, nuevo, "-w"))
        _comprobar(git, caja, rama, base, cambios, viejos)

        def poner(en: dict):
            for rel, n in nuevos.items():
                args = ("--force-remove", "--", rel) if n is None else ("--add", "--cacheinfo", f"{n[0]},{n[1]},{rel}")
                if git(caja, "update-index", *args, entorno=en)[0] != 0:
                    raise NoSePudo("git no pudo preparar el cambio")
        en = {"GIT_INDEX_FILE": os.path.join(td, "indice")}
        if git(caja, "read-tree", base, entorno=en)[0] != 0:
            raise NoSePudo("git no pudo leer el último guardado")
        poner(en)
        c1, arbol = git(caja, "write-tree", entorno=en)
        c2, sha = git(caja, "commit-tree", arbol, "-p", base, "-m", mensaje) if c1 == 0 else (1, "")
        if c2 != 0:
            raise NoSePudo("git no pudo armar el guardado (¿falta tu nombre o correo en git?)")

    # hasta acá no cambió nada que otro vea
    firma = FIRMA + sha

    def b64(b):
        return None if b is None else base64.b64encode(b).decode("ascii")
    diario.parent.mkdir(parents=True, exist_ok=True)
    diario.write_text(json.dumps(dict(caja=str(caja), rama=rama, base=base, commit=sha, firma=firma, entrada=dict(entrada, commit=sha),
                                      viejos=viejos, nuevos=nuevos, cambios={r: [b64(a), b64(n)] for r, (a, n) in cambios.items()})), encoding="utf-8")
    try:
        _trabar(traba, firma, aparte)
    except OSError:
        diario.unlink()
        raise NoSePudo("otra sesión está guardando en esa carpeta")
    movido, hecho = False, False
    try:
        _comprobar(git, caja, rama, base, cambios, viejos)
        _copiar_indice(indice, indice_nuevo)
        poner({"GIT_INDEX_FILE": str(indice_nuevo)})
        _copiar_indice(indice, indice_antes)
        for rel, (antes, nuevo) in cambios.items():
            _cambiar(caja / rel, antes, nuevo, aparte)
        _reemplazar(indice_nuevo, indice)
        movido = True
        if git(caja, "update-ref", "-m", "orden de carpetas", rama, sha, base, timeout=120)[0] != 0:
            raise NoSePudo("otra sesión guardó justo ahora")
        hecho = True
        return sha
    except OSError as e:
        raise NoSePudo(f"no se pudo escribir ({type(e).__name__})")
    finally:
        volvio = True
        if not hecho:
            if movido:
                _reemplazar(indice_antes, indice)
            volvio = _volver(caja, cambios, aparte)
        _limpiar(gd, traba)
        if not hecho and volvio:   # si no, queda anotado y la próxima pasada lo vuelve a intentar
            diario.unlink()


def _limpiar(gd: Path, traba=None):
    for f in (*gd.glob("metodo-*"), *([traba] if traba else [])):   # la traba, al final
        try:
            f.unlink()
        except OSError:
            pass


def leer_diario(diario: Path, permitida):
    """Lo que quedó anotado de un guardado cortado, o None si se cortó antes de terminar de anotarlo (no había tocado nada).
    Levanta NoSePudo si no es algo que `guardar` haya podido escribir: con eso no se toca ningún archivo."""
    try:
        d = json.loads(diario.read_text(encoding="utf-8"))
    except ValueError:
        return None
    try:
        caja = Path(d["caja"])
        d["viejos"], d["nuevos"] = ({r: tuple(x) if x else None for r, x in d[k].items()} for k in ("viejos", "nuevos"))
        d["cambios"] = {r: tuple(None if x is None else base64.b64decode(x, validate=True) for x in par) for r, par in d["cambios"].items()}
        bien = (caja.is_absolute() and all(re.fullmatch(r"[0-9a-f]{40,64}", d[k]) for k in ("commit", "base")) and d["firma"] == FIRMA + d["commit"]
                and re.fullmatch(r"refs/heads/[^\s~^:?*\[\\]+", d["rama"]) and isinstance(d["entrada"], dict) and d["entrada"]["commit"] == d["commit"]
                and isinstance(d["entrada"]["id"], str) and d["cambios"] and set(d["viejos"]) == set(d["nuevos"]) == set(d["cambios"])
                and all(len(par) == 2 and permitida(r) for r, par in d["cambios"].items())
                and all(x is None or (len(x) == 2 and all(isinstance(y, str) for y in x)) for k in ("viejos", "nuevos") for x in d[k].values()))
    except (ValueError, KeyError, TypeError, AttributeError):
        bien = False
    if not bien:
        raise NoSePudo("lo anotado no es válido")
    if not (caja / ".git").is_dir():
        raise NoSePudo("la carpeta ya no está ahí")
    for r in d["cambios"]:
        sin_enlaces(caja, r)
    return d


def recuperar(git, diario: Path, d: dict):
    """Termina o deshace un guardado que se cortó a la mitad. Devuelve la entrada del registro si el commit llegó a quedar, o None.
    `d`: lo que devolvió leer_diario. Solo llamarlo cuando quien lo empezó ya no corre. Levanta NoSePudo si no se pudo dejar bien (el diario queda)."""
    caja, viejos, nuevos, cambios = Path(d["caja"]), d["viejos"], d["nuevos"], d["cambios"]
    gd = caja / ".git"
    traba, indice_antes, aparte = gd / "index.lock", gd / "metodo-indice-antes", gd / "metodo-archivo"
    quedo = git(caja, "merge-base", "--is-ancestor", d["commit"], d["rama"])[0] == 0
    try:
        nuestra = traba.read_text(encoding="utf-8", errors="replace") == d["firma"]
    except OSError:
        nuestra = False   # la traba se saca al final: sin ella, o de otro, ya estaba terminado (o no había empezado)
    bien = True
    if nuestra and not quedo:
        if indice_antes.is_file():
            _reemplazar(indice_antes, gd / "index")
        bien = _volver(caja, cambios, aparte)
    elif not quedo:   # alguien sacó la traba a mano: se vuelve atrás solo lo que sigue siendo exactamente lo nuestro
        for rel, n in nuevos.items():
            c, l = git(caja, "ls-files", "-s", "--", ":(top,literal)" + rel)
            hay = tuple(l.split()[:2]) if l else None
            if hay == n and n != viejos[rel] and blob_en(git, caja, "HEAD", rel) == viejos[rel]:
                bien = git(caja, "reset", "-q", "--", rel)[0] == 0 and bien
        if all(blob_en(git, caja, "HEAD", r) == v for r, v in viejos.items()):
            bien = _volver(caja, cambios, aparte) and bien
    _limpiar(gd, traba if nuestra else None)
    if not bien:
        raise NoSePudo("no se pudo volver atrás")
    diario.unlink()
    return d["entrada"] if quedo else None
