#!/usr/bin/env python3
"""Instala o actualiza un CLI de npm del perfil del vigía dejando UNA sola copia.

Disparador: encadenado — lo corre la skill `vigia` (paso «Aplicar») y la tarea diaria
que aplica lo seguro del vigía, para las novedades `cli-npm` y `cli-duplicado`. Manual:
`python3 actualizar_cli.py <paquete>@<versión>`. Prueba de disparo: la fila «CLI» de la
tabla de la skill lo nombra; las pruebas (`tests/test_vigia.py`, `TestActualizarCli`)
lo corren con binarios falsos.

Por qué existe: un mismo programa instalado en dos carpetas (pasó con Codex: una copia
en nvm y otra en ~/.local/share/npm-global). `npm i -g` actualiza solo la que encuentra
primero, y lo que corre solo, con otro PATH, seguía usando la vieja. Acá el proceso está
armado para que no quede basura: en el mismo acto

1. instala en el LUGAR OFICIAL del programa (uno solo, anotado en el perfil del vigía);
2. saca las otras copias de ESE programa (nunca toca un archivo de otro programa);
3. verifica que quedó una sola copia, con la versión pedida.

Todo o nada: las copias que se sacan primero se apartan (se renombran, sin borrar) y el
lugar oficial se respalda antes de instalar. Si cualquier paso falla, todo vuelve a como
estaba y se avisa en una línea. Recién con la verificación en verde se borra lo apartado.

Lugar oficial: el que ya diga `lugar_oficial` en el perfil; si no, el que usan los
procesos que corren solos (lo anota el vigía en sus corridas automáticas); si hay una
sola copia, esa; si no hay ninguna, la carpeta global del npm de esta máquina. Si no se
puede saber, frena sin tocar nada. Lo elegido se guarda en el perfil.

Salida: una línea, «Todo al día ✓ …» o «Falta: … ✗». Código 0 si quedó bien, 1 si no.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _cargar_vigia():
    if "vigia" in sys.modules:
        return sys.modules["vigia"]
    spec = importlib.util.spec_from_file_location("vigia", str(AQUI / "vigia.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vigia"] = mod
    spec.loader.exec_module(mod)
    return mod


vigia = _cargar_vigia()

TIMEOUT_NPM = 600
PATRON_PEDIDO = re.compile(r"^(?P<pkg>(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*)@(?P<ver>\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)$")


class Frena(Exception):
    """Algo impide seguir. El mensaje es la línea que ve la persona."""


def _mismo(a: str, b: str) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


# --------------------------------------------------------------------------- #
# Lugar oficial
# --------------------------------------------------------------------------- #


def _leer_json(ruta: Path) -> dict:
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _npm_de(prefijo: str | None) -> str | None:
    """El npm que corresponde a esa carpeta (el de su node, si es una de nvm)."""
    if prefijo:
        for nombre in ("bin/npm", "npm.cmd", "npm"):
            c = Path(prefijo) / nombre
            if vigia._es_archivo(c) and os.access(c, os.X_OK):
                return str(c)
    return vigia.encontrar_ejecutable("npm", vigia.rutas_extra("npm"))


def _prefijo_global_npm() -> str | None:
    npm = _npm_de(None)
    if not npm:
        return None
    r = subprocess.run([npm, "prefix", "-g"], capture_output=True, text=True, timeout=60)
    salida = (r.stdout or "").strip()
    return salida if r.returncode == 0 and salida and os.path.isabs(salida) else None


def es_de_gestor_de_versiones(prefijo: str) -> bool:
    """Carpetas que cambian cuando cambia la versión de node (nvm, fnm, volta, asdf…):
    lo que corre solo no las tiene en su PATH, así que nunca son el lugar oficial si
    hay otra opción."""
    partes = {p.lower() for p in Path(prefijo).parts}
    return bool(partes & {".nvm", ".fnm", "fnm", ".volta", ".asdf", ".nodenv", ".n"}) or "node-versions" in partes


def elegir_lugar_oficial(pkg: str, perfil: dict, estado: dict, copias: list) -> tuple:
    """Devuelve (prefijo, de_donde_salio). Nunca adivina: si no se puede saber, frena."""
    anotado = (perfil.get("lugar_oficial") or {}).get(pkg)
    if anotado:
        if not (os.path.isabs(anotado) and os.path.isdir(anotado)):
            raise Frena(f"Falta: el lugar_oficial anotado para {pkg} no es una carpeta que exista ({anotado}) ✗")
        return anotado, "perfil"
    estables = [c for c in copias if c["prefijo"] and not es_de_gestor_de_versiones(c["prefijo"])]
    if len(estables) == 1:
        return estables[0]["prefijo"], "la copia que no depende de la versión de node"
    fondo = (((estado.get("base") or {}).get(f"cli-copias:{pkg}")) or {}).get("prefijo_fondo")
    if fondo and not es_de_gestor_de_versiones(fondo) and any(_mismo(c["prefijo"], fondo) for c in estables):
        return fondo, "lo que corre solo"
    if not estables and len(copias) == 1 and copias[0]["prefijo"]:
        return copias[0]["prefijo"], "la única copia"
    if not copias:
        glob_ = _prefijo_global_npm()
        if glob_:
            return glob_, "carpeta global de npm"
        raise Frena(f"Falta: no encontré npm para instalar {pkg} ✗")
    raise Frena(
        f"Falta: {pkg} tiene {len(copias)} copias y todavía no sé cuál usa lo que corre solo; "
        "esperá la próxima corrida automática del vigía o anotá lugar_oficial en el perfil ✗"
    )


def guardar_lugar_oficial(ruta_perfil: Path, pkg: str, prefijo: str) -> None:
    """Anota el lugar en el perfil sin tocar el resto de lo que dice."""
    crudo = _leer_json(ruta_perfil) if ruta_perfil.exists() else {}
    if ruta_perfil.exists() and not crudo:
        raise Frena("Falta: el perfil del vigía no se puede leer; no lo piso ✗")
    oficiales = crudo.get("lugar_oficial") if isinstance(crudo.get("lugar_oficial"), dict) else {}
    if oficiales.get(pkg) == prefijo:
        return
    oficiales[pkg] = prefijo
    crudo["lugar_oficial"] = oficiales
    ruta_perfil.parent.mkdir(parents=True, exist_ok=True)
    vigia.escribir_json_atomico(ruta_perfil, crudo)


# --------------------------------------------------------------------------- #
# Apartar y devolver (todo o nada)
# --------------------------------------------------------------------------- #


class Transaccion:
    """Lleva la cuenta de lo apartado para poder devolver todo si algo falla."""

    def __init__(self):
        self.movidos: list = []  # (original, apartado)
        self.respaldos: list = []  # carpetas de respaldo a borrar al final
        self.oficial_respaldo: tuple | None = None  # (carpeta del paquete, copia)
        self.archivos_respaldo: list = []  # (archivo, copia o None si no existía)
        self.carpetas_vigiladas: list = []  # (carpeta, nombres que había antes)

    def _carpeta_respaldo(self, junto_a: Path) -> Path:
        destino = junto_a.parent / f".vigia-respaldo-{uuid.uuid4().hex[:8]}"
        destino.mkdir()
        self.respaldos.append(destino)
        return destino

    def apartar(self, ruta: Path, junto_a: Path | None = None) -> None:
        """Renombra (no copia, no borra) dentro del mismo disco: es atómico. Los paquetes
        se apartan al lado de su carpeta de instalación, nunca dentro de `node_modules`
        (npm podría tomar el respaldo por un paquete suelto y borrarlo)."""
        destino = self._carpeta_respaldo(junto_a or ruta) / ruta.name
        os.rename(ruta, destino)
        self.movidos.append((ruta, destino))

    def respaldar_oficial(self, carpeta_pkg: Path, prefijo: Path) -> None:
        if not carpeta_pkg.is_dir():
            return
        copia = self._carpeta_respaldo(prefijo / "x") / carpeta_pkg.name
        shutil.copytree(carpeta_pkg, copia, symlinks=True)
        self.oficial_respaldo = (carpeta_pkg, copia)

    def respaldar_archivo(self, ruta: Path, junto_a: Path) -> None:
        """Copia de un archivo que npm reescribe (su lista interna `.package-lock.json`)."""
        if vigia._es_archivo(ruta):
            copia = self._carpeta_respaldo(junto_a) / ruta.name
            shutil.copy2(ruta, copia)
            self.archivos_respaldo.append((ruta, copia))
        else:
            self.archivos_respaldo.append((ruta, None))

    def vigilar(self, carpeta: Path, es_nuestro) -> None:
        """Anota qué hay en la carpeta: al deshacer se saca solo lo que apareció después Y
        es de este programa según `es_nuestro(nombre)` (enlaces nuevos, carpetas
        temporales de npm). Lo que otro programa cree ahí al mismo tiempo no se toca."""
        try:
            antes = set(os.listdir(carpeta)) if carpeta.is_dir() else set()
        except OSError:
            antes = set()
        self.carpetas_vigiladas.append((carpeta, antes, es_nuestro))

    @staticmethod
    def _sacar(ruta: Path) -> None:
        if os.path.islink(ruta) or not os.path.isdir(ruta):
            os.unlink(ruta)
        else:
            shutil.rmtree(ruta)

    def deshacer(self, carpeta_oficial: Path | None) -> list:
        """Devuelve todo a su lugar. Lo que no pudo volver se informa (nunca se calla)."""
        problemas = []
        for carpeta, antes, es_nuestro in self.carpetas_vigiladas:
            try:
                nuevos = set(os.listdir(carpeta)) - antes if carpeta.is_dir() else set()
            except OSError:
                nuevos = set()
            for nombre in nuevos:
                try:
                    if nombre.startswith(".vigia-respaldo-") or not es_nuestro(nombre):
                        continue
                    self._sacar(carpeta / nombre)
                except OSError as e:
                    problemas.append(f"{carpeta / nombre}: {e}")
        for original, apartado in reversed(self.movidos):
            try:
                if os.path.lexists(original):
                    self._sacar(original)  # lo puso npm en el lugar de lo apartado
                os.rename(apartado, original)
            except OSError as e:
                problemas.append(f"{original}: {e}")
        for archivo, copia in self.archivos_respaldo:
            try:
                if copia is not None:
                    shutil.copy2(copia, archivo)
                elif os.path.lexists(archivo):
                    os.unlink(archivo)
            except OSError as e:
                problemas.append(f"{archivo}: {e}")
        if self.oficial_respaldo:
            carpeta, copia = self.oficial_respaldo
            try:
                if os.path.lexists(carpeta):
                    shutil.rmtree(carpeta)
                shutil.copytree(copia, carpeta, symlinks=True)
            except OSError as e:
                problemas.append(f"{carpeta}: {e}")
        elif carpeta_oficial is not None and os.path.lexists(carpeta_oficial):
            # No había nada antes: se saca lo que se acaba de instalar.
            try:
                shutil.rmtree(carpeta_oficial)
            except OSError as e:
                problemas.append(f"{carpeta_oficial}: {e}")
        if not problemas:
            self.limpiar()
        return problemas

    def limpiar(self) -> None:
        for carpeta in self.respaldos:
            shutil.rmtree(carpeta, ignore_errors=True)
        self.respaldos = []


def es_instalacion_global_de_npm(copia: dict, binarios: list) -> bool:
    """Solo se toca una copia que instaló npm global: su paquete está en el formato de npm
    (`<prefijo>/lib/node_modules/<pkg>`, o `<prefijo>/node_modules/<pkg>` en Windows), el
    lanzador de npm está en su lugar (`<prefijo>/bin/<x>`, o `<prefijo>/<x>.cmd`) y lleva
    a ese paquete, y ningún otro gestor la instaló (Homebrew deja `INSTALL_RECEIPT.json`)."""
    if not copia.get("prefijo"):
        return False
    pref = Path(copia["prefijo"])
    for carpeta in [pref] + list(pref.parents)[:4]:
        if vigia._es_archivo(carpeta / "INSTALL_RECEIPT.json"):
            return False
    lugares = [pref / "bin"] + ([pref] if os.name == "nt" else [])
    for lugar in lugares:
        for b in binarios:
            for nombre in vigia._nombres_ejecutable(b):
                destino = vigia._paquete_npm_de(lugar / nombre, copia["_pkg"])
                if destino is not None and _mismo(str(destino), copia["paquete"]):
                    return True
    return False


def dias_publicada(pkg: str, version: str) -> float | None:
    """Días desde que la versión salió en npm. None = no se pudo saber. Se le pregunta a
    npm (`npm view <pkg> time --json`): el documento completo del registro de un paquete
    con miles de versiones pesa más de 20 MB y el vigía no baja tanto."""
    from datetime import datetime, timezone

    npm = _npm_de(None)
    if not npm:
        return None
    try:
        # Desde la carpeta personal: el `.npmrc` de un proyecto podría apuntar a otro registro.
        r = subprocess.run(
            [npm, "view", pkg, "time", "--json"], capture_output=True, text=True, timeout=120, cwd=str(Path.home())
        )
        tiempos = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    fecha = vigia.parsear_fecha(tiempos.get(version)) if isinstance(tiempos, dict) else None
    if fecha is None:
        return None
    return (datetime.now(timezone.utc) - fecha).total_seconds() / 86400


def _entradas_de(copia: dict, binarios: list) -> list:
    """Los ejecutables que llevan a esta copia: los que encontró la búsqueda y los que
    npm deja en su carpeta (`<prefijo>/bin/<x>`, o `<prefijo>/<x>.cmd` en Windows),
    solo si apuntan a ESTE paquete."""
    pkg_dir = copia["paquete"]
    candidatas = [Path(e) for e in copia["entradas"]]
    pref = Path(copia["prefijo"])
    for b in binarios:
        for nombre in vigia._nombres_ejecutable(b):
            candidatas += [pref / "bin" / nombre]
            if os.name == "nt":
                candidatas += [pref / nombre]
    salida, vistas = [], set()
    for c in candidatas:
        try:  # la carpeta resuelta (/var y /private/var son la misma), el nombre tal cual
            clave = os.path.normcase(os.path.join(os.path.realpath(c.parent), c.name))
        except (OSError, ValueError):
            continue
        if clave in vistas or not os.path.lexists(c):
            continue
        vistas.add(clave)
        destino = vigia._paquete_npm_de(c, copia["_pkg"])
        if destino is not None and _mismo(str(destino), pkg_dir):
            salida.append(c)
    return salida


def _instalar(pkg: str, version: str, prefijo: str) -> None:
    npm = _npm_de(prefijo)
    if not npm:
        raise Frena(f"Falta: no encontré npm para instalar {pkg} ✗")
    env = dict(os.environ)
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")
    extra = {"start_new_session": True} if os.name != "nt" else {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    try:
        proc = subprocess.Popen(
            [npm, "install", "-g", "--prefix", prefijo, f"{pkg}@{version}"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, **extra,
        )
    except OSError as e:
        raise Frena(f"Falta: npm no pudo instalar {pkg}@{version} ({vigia.truncar(str(e), 120)}) ✗") from e
    try:
        salida, error = proc.communicate(timeout=TIMEOUT_NPM)
    except subprocess.TimeoutExpired as e:
        # Se corta npm y todo lo que lanzó, antes de deshacer: nada sigue escribiendo.
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except OSError:
            pass
        proc.communicate()
        raise Frena(f"Falta: npm tardó más de {TIMEOUT_NPM // 60} minutos instalando {pkg}@{version} ✗") from e
    if proc.returncode != 0:
        raise Frena(f"Falta: npm no pudo instalar {pkg}@{version} ({vigia.truncar(error or salida or '', 120)}) ✗")


def _limpiar_registro_npm(pkg: str, prefijo: str) -> None:
    """Después del éxito, que npm olvide la copia sacada (su lista interna). Si falla, no
    cambia nada: el programa ya no está."""
    npm = _npm_de(prefijo)
    if not npm:
        return
    try:
        subprocess.run([npm, "uninstall", "-g", "--prefix", prefijo, pkg], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        pass


def which_a(binarios: list) -> list:
    """Lo mismo que `which -a`, sin ejecutar nada: cada ejecutable con ese nombre en el PATH."""
    salida = []
    for carpeta in (os.environ.get("PATH") or "").split(os.pathsep):
        for b in binarios:
            for nombre in vigia._nombres_ejecutable(b):
                c = Path(carpeta) / nombre
                if vigia._es_archivo(c) and os.access(c, os.X_OK):
                    salida.append(str(c))
    return salida


DIAS_MINIMOS = 3


def actualizar(pkg: str, version: str, ruta_perfil: Path, ruta_estado: Path, sin_espera: bool = False) -> str:
    perfil, _ = vigia.cargar_perfil(ruta_perfil, False)
    if pkg not in perfil["clis"]["npm"]:
        raise Frena(f"Falta: {pkg} no está en clis.npm del perfil del vigía; solo se tocan los CLIs del perfil ✗")
    estado = _leer_json(ruta_estado)
    carpetas = vigia.carpetas_de_binarios()
    copias = vigia.copias_npm(pkg, carpetas)
    for c in copias:
        c["_pkg"] = pkg
    binarios = vigia._binarios_del_paquete(pkg, carpetas)
    sueltas = [c for c in copias if not es_instalacion_global_de_npm(c, binarios)]
    if sueltas:
        raise Frena(
            f"Falta: hay una copia de {pkg} que no instaló npm global ({vigia._corta_home(sueltas[0]['ruta'])}, "
            "por ejemplo de Homebrew, de un proyecto o de desarrollo); no la toco: revisala a mano ✗"
        )
    oficial, origen = elegir_lugar_oficial(pkg, perfil, estado, copias)
    otras = [c for c in copias if not _mismo(c["prefijo"], oficial)]
    actual = next((c for c in copias if _mismo(c["prefijo"], oficial)), None)

    if actual and actual["version"] == version and not otras:
        guardar_lugar_oficial(ruta_perfil, pkg, oficial)
        return f"Todo al día ✓ {pkg} {version}, una sola copia en {vigia._corta_home(oficial)}"

    # Una versión recién publicada no se instala sola: si le robaron la cuenta al autor,
    # el código malo corre en la máquina. Con el OK de una persona, `--sin-espera`.
    if not (actual and actual["version"] == version) and not sin_espera:
        dias = dias_publicada(pkg, version)
        if dias is None:
            raise Frena(f"Falta: no pude ver en npm cuándo salió {pkg}@{version}; no instalo sin saberlo ✗")
        if dias < DIAS_MINIMOS:
            raise Frena(
                f"Falta: {pkg}@{version} salió hace menos de {DIAS_MINIMOS} días; se instala sola después, "
                "o antes con el OK de la persona (--sin-espera) ✗"
            )

    tx = Transaccion()
    carpeta_oficial = Path(actual["paquete"]) if actual else None
    try:
        if carpeta_oficial is not None:
            tx.respaldar_oficial(carpeta_oficial, Path(oficial))
        raiz_mod = Path(oficial) / ("node_modules" if os.name == "nt" else "lib/node_modules")
        tx.respaldar_archivo(raiz_mod / ".package-lock.json", Path(oficial) / "x")
        base_pkg = pkg.split("/")[-1]
        nombres_bin = {n.lower() for b in binarios for n in vigia._nombres_ejecutable(b)}
        es_del_paquete = lambda n, base=base_pkg: n == base or n.startswith(f".{base}-")  # noqa: E731
        tx.vigilar((raiz_mod / pkg).parent, es_del_paquete)
        if "/" in pkg:
            # La carpeta `@scope` nueva sale solo si quedó vacía (otra instalación podría usarla).
            scope = pkg.split("/")[0]
            def scope_vacio(n, sc=scope, r=raiz_mod):
                if n != sc or not (r / sc).is_dir() or os.path.islink(r / sc):
                    return False
                with os.scandir(r / sc) as it:
                    return not any(it)

            tx.vigilar(raiz_mod, scope_vacio)
        for carpeta_bin in ([Path(oficial) / "bin"] + ([Path(oficial)] if os.name == "nt" else [])):
            # Ejecutable nuevo de este programa: por nombre, o porque lleva a su paquete
            # (los que solo trae la versión nueva no tienen nombre conocido de antes).
            tx.vigilar(carpeta_bin, lambda n, c=carpeta_bin: n.lower() in nombres_bin or vigia._paquete_npm_de(c / n, pkg) is not None)
        # 1. Sacar las otras copias (apartadas, todavía recuperables).
        for c in otras:
            for entrada in _entradas_de(c, binarios):
                tx.apartar(entrada)
            tx.apartar(Path(c["paquete"]), junto_a=Path(c["prefijo"]) / "x")
        # 2. Instalar en el lugar oficial.
        _instalar(pkg, version, oficial)
        # 3. Verificar: una sola copia, en el lugar oficial, con la versión pedida.
        despues = vigia.copias_npm(pkg, vigia.carpetas_de_binarios())
        if carpeta_oficial is None:
            carpeta_oficial = next((Path(c["paquete"]) for c in despues if _mismo(c["prefijo"], oficial)), None)
        if len(despues) != 1 or not _mismo(despues[0]["prefijo"], oficial) or despues[0]["version"] != version:
            detalle = "; ".join(f"{vigia._corta_home(c['ruta'])} ({c['version']})" for c in despues) or "ninguna copia"
            raise Frena(f"Falta: después de instalar no quedó una sola copia de {pkg} {version} ({detalle}); volví todo atrás ✗")
        # 4. Anotar el lugar oficial (si no se puede, también vuelve todo atrás).
        guardar_lugar_oficial(ruta_perfil, pkg, oficial)
    except Exception as e:  # noqa: BLE001 — todo error vuelve atrás
        if carpeta_oficial is None:
            despues = vigia.copias_npm(pkg, vigia.carpetas_de_binarios())
            carpeta_oficial = next((Path(c["paquete"]) for c in despues if _mismo(c["prefijo"], oficial)), None)
        problemas = tx.deshacer(carpeta_oficial)
        if problemas:
            raise Frena(
                f"Falta: falló a la mitad y NO pude dejar todo como estaba ({vigia.truncar('; '.join(problemas), 200)}); "
                f"lo apartado quedó en carpetas .vigia-respaldo-* ✗"
            ) from e
        if isinstance(e, Frena):
            mensaje = str(e)
            if "volví todo atrás" not in mensaje:
                mensaje = mensaje.replace(" ✗", "; no cambió nada ✗")
            raise Frena(mensaje) from e
        raise Frena(f"Falta: {pkg} no se actualizó ({type(e).__name__}: {vigia.truncar(str(e), 120)}); no cambió nada ✗") from e

    # 5. Recién ahora, con todo verificado: borrar lo apartado.
    tx.limpiar()
    for c in otras:
        _limpiar_registro_npm(pkg, c["prefijo"])
    quitadas = ", ".join(vigia._corta_home(c["prefijo"]) for c in otras)
    extra = f"; saqué {len(otras)} copia(s) vieja(s): {quitadas}" if otras else ""
    return f"Todo al día ✓ {pkg} {version} en {vigia._corta_home(oficial)} (lugar oficial: {origen}){extra}"


MINUTOS_VENCE_BLOQUEO = TIMEOUT_NPM // 60 + 5


def _proceso_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # existe pero es de otro usuario
    return True


def _tomar_bloqueo(ruta: Path) -> bool:
    """Un bloqueo que queda de un proceso muerto, o más viejo que el tope, se libera solo."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            datos = _leer_json(ruta)
            edad = time.time() - float(datos.get("desde") or 0)
            if _proceso_vivo(int(datos.get("pid") or 0)) and edad < MINUTOS_VENCE_BLOQUEO * 60:
                return False
            vencido = ruta.with_name(f"{ruta.name}.vencido-{uuid.uuid4().hex[:8]}")
            try:
                os.rename(ruta, vencido)  # solo uno de dos procesos gana este renombre
            except OSError:
                return False
            if _leer_json(vencido) != datos:
                # Entre leerlo y apartarlo, otro proceso puso un bloqueo nuevo: se devuelve.
                try:
                    os.rename(vencido, ruta)
                except OSError:
                    pass
                return False
            try:
                os.unlink(vencido)
            except OSError:
                pass
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "desde": time.time()}, f)
        return True
    return False


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(prog="actualizar_cli", description="Instala o actualiza un CLI de npm dejando una sola copia.")
    ap.add_argument("pedido", help="<paquete>@<versión exacta>, por ejemplo @openai/codex@0.172.0")
    ap.add_argument("--perfil", default=None, help="perfil.json del vigía (default: el de siempre)")
    ap.add_argument(
        "--sin-espera", action="store_true", dest="sin_espera",
        help=f"instala aunque la versión tenga menos de {DIAS_MINIMOS} días publicada; solo con el OK de la persona",
    )
    args = ap.parse_args(argv)
    m = PATRON_PEDIDO.match(args.pedido.strip())
    if not m:
        print("Falta: el pedido es <paquete>@<versión exacta> (ej. @openai/codex@0.172.0) ✗")
        return 1
    ruta_perfil, _ = vigia.ruta_perfil(args.perfil)
    ruta_estado = vigia.resolver_rutas().estado_json
    bloqueo = vigia.dir_vigia() / ".lock-actualizar-cli"
    if not _tomar_bloqueo(bloqueo):
        print("Falta: ya hay otra actualización de CLI en marcha; probá en unos minutos ✗")
        return 1
    try:
        print(actualizar(m.group("pkg"), m.group("ver"), ruta_perfil, ruta_estado, args.sin_espera))
        return 0
    except Frena as e:
        print(str(e))
        return 1
    finally:
        try:
            os.unlink(bloqueo)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
