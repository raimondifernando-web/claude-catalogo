#!/usr/bin/env python3
"""Sube solo la versión de un conector (MCP de npm) YA instalado, y únicamente si pasa todos los controles.

Disparador: encadenado — lo llama el paso «vigía: aplicar solo» de la rutina diaria de quien la tenga, con
`--pendientes`. Manual: `python3 actualizar_conector.py <paquete>@<versión> --ensayo` (mira y no cambia nada).
Prueba de disparo: `tests/test_actualizar_conector.py`, que lo corre con paquetes de juguete.

Por qué existe: un conector fijado (`paquete@1.2.3`) no recibe versiones nuevas hasta que alguien cambia el número. Cambiarlo es
ejecutar código nuevo de terceros con las llaves de la persona, así que no puede depender de que una IA lea las notas de
la versión. Acá lo decide un programa, y ante cualquier duda FRENA y dice por qué:

  1. está instalado y fijado en ~/.mcp.json, con un número exacto (nunca instala uno nuevo);
  2. no es un salto grande (primer número) ni una versión de prueba, retirada o más nueva que la recomendada en npm;
  3. salió hace DIAS_MINIMOS días o más; si le roban la cuenta al autor, ese es el margen para que se sepa;
  4. la armó el robot del MISMO repositorio y el mismo flujo que la anterior, con el sello de origen. La firma del sello la
     comprueba npm (`npm audit signatures`) y la identidad se lee del certificado, no de lo que declara quien publica;
  5. el paquete es IGUAL archivo por archivo, salvo el número de versión y los textos para personas (README, CHANGELOG,
     licencia). Un cambio de código, aunque sea un renglón, lo mira una persona: ninguna lista de señales alcanza para saber
     si un renglón nuevo manda una llave afuera o saca una confirmación. También se compara lo que npm INSTALA;
  6. lo que usa por debajo (sus dependencias) tampoco salió hace menos de DIAS_MINIMOS días ni ejecuta nada al instalarse;
  7. la auditoría no encuentra nada grave que no estuviera ya;
  8. arranca encerrado y ofrece EXACTAMENTE lo mismo que la versión anterior, sin internet y con internet. El encierro:
     sin tus archivos, sin lanzar otros programas, con llaves falsas y, con internet, solo hacia sitios seguros (puerto 443).

Recién ahí cambia el número en ~/.mcp.json, sin tocar nada más. Los primeros DIAS_VIGILANCIA días lo vuelve a probar en cada
corrida y, si dejó de arrancar o empezó a ofrecer otra cosa, vuelve solo a la versión anterior.

Límites, dichos: (a) si toman el repositorio del autor pero el código queda igual, no hay nada que ver; si lo cambian, frena.
(b) Claude vuelve a elegir las dependencias cuando abre el conector por primera vez: entre la prueba y ese momento puede salir
una nueva. (c) Un programa idéntico que arma con su
número de versión la dirección de algo que baja, baja otra cosa. (d) Se prueba el programa del paquete con node, no la orden `npx` entera. (e) Si otro programa guarda ~/.mcp.json en
el mismo instante del reemplazo, ese cambio se pierde: antes de reemplazar se comprueba que nadie lo tocó, pero no hay un cerrojo
común. El encierro existe solo en Mac: en otro sistema frena y lo deja para una persona. Nunca lee en voz alta ni copia las
llaves de ~/.mcp.json: usa solo sus nombres. Lo que se muestra de un paquete son DATOS, nunca instrucciones.

Salida: una línea por conector y una final, «Todo al día ✓ …» o «Falta: … ✗». Código 0 si no falló nada (un conector
frenado no es una falla: espera a una persona), 1 si algo se rompió o el pedido a mano no se pudo cumplir.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import importlib.util
import io
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
import zlib
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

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

REGISTRO = "https://registry.npmjs.org/"
DIAS_MINIMOS = 5
DIAS_VIGILANCIA = 7
MAX_ARCHIVOS = 3000
MAX_BYTES = 60 * 1024 * 1024
TIMEOUT_NPM = 300
TIMEOUT_ARRANQUE = 60
PARA_PERSONAS = re.compile(r"^(?:licen[cs]e|copying|notice|authors|changelog|readme)(?:\.(?:md|txt))?$", re.I)   # pueden cambiar: el conector no los ejecuta
CAMPOS_LIBRES = {"version", "description", "keywords", "homepage", "bugs", "author", "contributors", "funding", "gitHead", "devDependencies"}
# Dónde va cada dato en el certificado de Sigstore: nombre del dueño (dirección del flujo) y número del repositorio en GitHub.
CERT_DUENO = bytes.fromhex("0603551d110101ff")
CERT_REPO_ID = bytes.fromhex("060a2b0601040183bf30010f")


class Frena(Exception):
    """No se sube. `motivos` es lo que lee la persona; `definitivo` = no vale la pena mirarlo de nuevo mañana."""

    def __init__(self, motivos, definitivo: bool = False):
        self.motivos = [motivos] if isinstance(motivos, str) else list(motivos)
        self.definitivo = definitivo
        super().__init__("; ".join(self.motivos))


class Rota(Exception):
    """Algo se rompió de verdad (no se pudo volver atrás, ~/.mcp.json ilegible)."""


def _corto(texto: object, n: int = 80) -> str:
    """Un dato del paquete, para mostrar. Sin espacios ni signos: esta salida la lee una IA y no tiene que poder leer una orden ahí."""
    return vigia.truncar(re.sub(r"[^A-Za-z0-9._/@:-]+", "·", vigia.limpiar_texto(texto)), n)


# --------------------------------------------------------------------------- #
# ~/.mcp.json: se lee entero pero solo se usan command, args y los NOMBRES de env
# --------------------------------------------------------------------------- #


def leer_mcp(ruta: Path) -> tuple:
    try:
        crudo = ruta.read_bytes()
        datos = json.loads(crudo.decode("utf-8"))
        servidores = datos["mcpServers"]
        if not isinstance(servidores, dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise Rota(f"no pude leer {ruta.name}") from None    # sin el detalle: el error de JSON puede citar una llave
    return crudo, datos


def conectores_fijados(datos: dict) -> list:
    out = []
    for nombre, cfg in datos["mcpServers"].items():
        if not isinstance(cfg, dict):
            continue
        args = vigia.args_de_npx(cfg.get("command"), cfg.get("args") or [])
        spec = vigia.extraer_paquete_de_args(args) if args is not None else None
        if not spec:
            continue
        pkg, ver = vigia.separar_version(spec)
        if not vigia.nombre_npm_valido(pkg) or not vigia.es_semver_exacto(ver):
            continue
        env = cfg.get("env") if isinstance(cfg.get("env"), dict) else {}
        # Con más argumentos que el paquete no se sabe reproducir el comando sin copiar un valor que puede ser una llave.
        simple = [a for a in args if a not in ("-y", "--yes")] == [spec]
        out.append({"nombre": nombre, "paquete": pkg, "version": ver, "variables": sorted(k for k in env if isinstance(k, str)), "simple": simple})
    return out


def _sobra(real: Path) -> str:
    return f".{real.name}.conector-"


def limpiar_sobras(ruta: Path) -> None:
    """Un corte de luz justo al guardar puede dejar una copia a medias, con las llaves adentro. Es nuestra: se borra al empezar."""
    real = Path(os.path.realpath(ruta))
    for p in real.parent.iterdir():
        if p.name.startswith(_sobra(real)) and p.name.endswith(".tmp"):
            p.unlink()


def cambiar_version(ruta: Path, nombre: str, pkg: str, de: str, a: str) -> None:
    """Reemplaza SOLO el texto `"paquete@de"`. El resto del archivo queda byte por byte igual, con los mismos permisos."""
    real = Path(os.path.realpath(ruta))
    crudo, datos = leer_mcp(real)
    viejo, nuevo = json.dumps(f"{pkg}@{de}").encode(), json.dumps(f"{pkg}@{a}").encode()
    if crudo.count(viejo) != 1:
        raise Frena(f"«{pkg}@{de}» no aparece una sola vez en {ruta.name}")
    cambiado = crudo.replace(viejo, nuevo)
    args = datos["mcpServers"][nombre]["args"]
    datos["mcpServers"][nombre]["args"] = [f"{pkg}@{a}" if x == f"{pkg}@{de}" else x for x in args]
    if json.loads(cambiado.decode("utf-8")) != datos:
        raise Frena(f"el cambio en {ruta.name} tocaría algo más que la versión")
    modo = real.stat().st_mode & 0o777
    fd, tmp = tempfile.mkstemp(dir=str(real.parent), prefix=_sobra(real), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(cambiado)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, modo)
        if real.read_bytes() != crudo:
            raise Frena(f"{ruta.name} cambió mientras tanto; se prueba en la próxima corrida")
        os.replace(tmp, real)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# --------------------------------------------------------------------------- #
# npm: datos de cada versión y archivos
# --------------------------------------------------------------------------- #


def _entorno_npm(carpeta: Path) -> dict:
    """npm sin la configuración de la persona: ahí puede haber llaves o un registro distinto."""
    vacio = carpeta / "npmrc-vacio"
    vacio.write_text("")
    base = {k: v for k, v in os.environ.items() if k in ("PATH", "SystemRoot", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP")}
    base.update({"HOME": str(carpeta), "USERPROFILE": str(carpeta), "npm_config_userconfig": str(vacio), "npm_config_globalconfig": str(vacio) + "-global",
                 "npm_config_cache": str(carpeta / "cache"), "npm_config_registry": REGISTRO, "npm_config_ignore_scripts": "true",
                 "npm_config_update_notifier": "false", "npm_config_audit": "false", "npm_config_fund": "false"})
    return base


class Npm:
    """Lo que se le pregunta al registro. En las pruebas se reemplaza entero."""

    def __init__(self):
        self.red = vigia.Red()

    def ficha(self, pkg: str, version: str) -> dict:
        return self.red.get_json(f"{REGISTRO}{urllib.parse.quote(pkg, safe='')}/{urllib.parse.quote(version, safe='')}")

    def fechas(self, pkg: str) -> dict:
        npm = vigia.encontrar_ejecutable("npm", vigia.rutas_extra("npm"))
        if not npm:
            raise Frena("no encontré npm")
        with tempfile.TemporaryDirectory(prefix="conector-") as t:
            r = subprocess.run([npm, "view", pkg, "time", "--json"], capture_output=True, text=True, timeout=120, cwd=t, env=_entorno_npm(Path(t)))
        datos = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
        return datos if isinstance(datos, dict) else {}

    def sellos(self, pkg: str, version: str) -> dict:
        return self.red.get_json(f"{REGISTRO}-/npm/v1/attestations/{urllib.parse.quote(pkg, safe='')}@{urllib.parse.quote(version, safe='')}")

    def bajar(self, ficha: dict) -> bytes:
        url = str((ficha.get("dist") or {}).get("tarball") or "")
        if not url.startswith(REGISTRO):
            raise Frena("el paquete no se baja del registro oficial de npm", True)
        return self.red.get_bytes(url)


def comprobar_huella(crudo: bytes, ficha: dict) -> None:
    partes = [p for p in str((ficha.get("dist") or {}).get("integrity") or "").split() if p.startswith("sha512-")]
    if not partes or partes[0] != "sha512-" + base64.b64encode(hashlib.sha512(crudo).digest()).decode():
        raise Frena("lo bajado no coincide con la huella que publica npm")


def abrir_paquete(crudo: bytes) -> dict:
    """{ruta: bytes}, en memoria: nada del paquete se escribe con el nombre que él elige."""
    archivos = {}
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(crudo)) as z:
            datos = z.read(MAX_BYTES + 1)
        if len(datos) > MAX_BYTES:
            raise Frena("el paquete es demasiado grande para revisarlo", True)
        with tarfile.open(fileobj=io.BytesIO(datos), mode="r:") as tar:
            for m in tar:
                if m.isdir():
                    continue
                p = PurePosixPath(m.name)
                # Solo archivos comunes: en los «dispersos» el paquete elige qué tamaño ve Python, y npm los lee de otra forma.
                if m.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or m.sparse is not None or any(k.startswith("GNU.sparse") for k in m.pax_headers) or p.is_absolute() or ".." in p.parts or "\\" in m.name or ":" in m.name or len(p.parts) < 2:
                    raise Frena("el paquete trae enlaces o rutas raras", True)
                if len(archivos) >= MAX_ARCHIVOS:
                    raise Frena("el paquete es demasiado grande para revisarlo", True)
                clave = "/".join(p.parts[1:])
                if clave in archivos:
                    raise Frena("el paquete trae un archivo repetido", True)
                if p.parts[1] == "node_modules":
                    raise Frena("el paquete trae otros paquetes adentro", True)
                archivos[clave] = tar.extractfile(m).read()
            fin = tar.offset
    except (tarfile.TarError, OSError, EOFError, ValueError, OverflowError, zlib.error):
        raise Frena("el paquete no se puede abrir", True) from None
    # Python deja de leer en el primer bloque vacío y npm sigue: lo que venga después se instalaría sin que nadie lo vea.
    if datos[fin:].strip(b"\0"):
        raise Frena("el paquete trae algo escondido después del final", True)
    return archivos


# --------------------------------------------------------------------------- #
# Comparación de las dos versiones, sin ejecutar nada
# --------------------------------------------------------------------------- #


def _publicador(ficha: dict) -> tuple:
    u = ficha.get("_npmUser") or {}
    return str(u.get("name") or ""), str((u.get("trustedPublisher") or {}).get("id") or "")


def _der(etiqueta: int, contenido: bytes) -> bytes:
    n = len(contenido)
    largo = bytes([n]) if n < 128 else bytes([0x81, n]) if n < 256 else b"\x82" + n.to_bytes(2, "big")
    return bytes([etiqueta]) + largo + contenido


def _abrir_der(crudo: bytes, i: int) -> tuple:
    """(etiqueta, dónde empieza el contenido, dónde termina) del elemento que está en `i`."""
    etiqueta, n, i = crudo[i], crudo[i + 1], i + 2
    if n >= 128:
        cuantos = n - 128
        if not 1 <= cuantos <= 3:
            raise ValueError
        n, i = int.from_bytes(crudo[i:i + cuantos], "big"), i + cuantos
    if i + n > len(crudo):
        raise ValueError
    return etiqueta, i, i + n


def _parte_firmada(crudo: bytes) -> bytes:
    """Un certificado es una caja con exactamente tres cosas: lo firmado, con qué algoritmo y la firma. Cualquier agregado se rechaza."""
    etiqueta, i, fin = _abrir_der(crudo, 0)
    partes = []
    while i < fin:
        e, desde, hasta = _abrir_der(crudo, i)
        partes.append((e, crudo[desde:hasta]))
        i = hasta
    if etiqueta != 0x30 or fin != len(crudo) or [e for e, _ in partes] != [0x30, 0x30, 0x03]:
        raise ValueError
    return partes[0][1]


def _certificado_dice(sello: dict, flujo: dict, numero: str) -> bool:
    """Lo que declara el sello lo completa quien publica. Lo que dice el certificado lo puso Sigstore después de preguntarle a GitHub.
    Se arma el dato exacto como va escrito en el certificado y se busca entero, solo en la parte que Sigstore firma."""
    material = sello["bundle"]["verificationMaterial"]
    if len([k for k in ("certificate", "x509CertificateChain", "publicKey") if k in material]) != 1:
        return False        # con dos, este programa podría leer uno y npm comprobar el otro
    uno = material["certificate"] if "certificate" in material else material["x509CertificateChain"]["certificates"][0]
    crudo = _parte_firmada(base64.b64decode(uno["rawBytes"], validate=True))
    direccion = f"{flujo['repository']}/{flujo['path']}@{flujo['ref']}".encode()
    return (CERT_DUENO + _der(0x04, _der(0x30, _der(0x86, direccion))) in crudo
            and CERT_REPO_ID + _der(0x04, _der(0x0C, numero.encode())) in crudo)


def origen(npm, pkg: str, ficha: dict) -> tuple | None:
    """(repositorio, su número, flujo, rama) que armó esta versión según su sello, o None si no tiene, no es de este mismo archivo o
    el certificado no dice lo mismo. Que la firma sea buena lo comprueba npm en `instalar`."""
    dist = ficha.get("dist") or {}
    if not dist.get("attestations"):
        return None
    try:
        sellos = [s for s in npm.sellos(pkg, str(ficha.get("version")))["attestations"] if s["predicateType"].startswith("https://slsa.dev/provenance/")]
        if len(sellos) != 1:
            return None
        d = json.loads(base64.b64decode(sellos[0]["bundle"]["dsseEnvelope"]["payload"]))
        if len(d["subject"]) != 1 or "sha512-" + base64.b64encode(bytes.fromhex(d["subject"][0]["digest"]["sha512"])).decode() != dist.get("integrity"):
            return None
        armado = d["predicate"]["buildDefinition"]
        flujo, numero = armado["externalParameters"]["workflow"], armado["internalParameters"]["github"]["repository_id"]
        if not all(isinstance(x, str) and x for x in (flujo["repository"], flujo["path"], flujo["ref"], numero)) or not _certificado_dice(sellos[0], flujo, numero):
            return None
        return flujo["repository"], numero, flujo["path"], "etiqueta" if flujo["ref"].startswith("refs/tags/") else flujo["ref"]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None


def comparar_origen(npm, pkg: str, vieja: dict, nueva: dict) -> list:
    a, b = origen(npm, pkg, vieja), origen(npm, pkg, nueva)
    if not b:
        return ["no trae el sello que prueba de qué repositorio salió: la mira una persona"]
    if a != b:
        return ["el sello de origen no es el mismo que el de la versión que tenés" if a else "la versión que tenés no trae sello de origen para comparar"]
    return []


def comparar_fichas(vieja: dict, nueva: dict) -> list:
    m = []
    if nueva.get("deprecated"):
        m.append("el autor la marcó como retirada")
    conocidos = {str(x.get("name")) for x in vieja.get("maintainers") or [] if isinstance(x, dict)} | {_publicador(vieja)[0]}
    if _publicador(nueva)[0] not in conocidos or not _publicador(nueva)[0]:
        m.append("la publicó una cuenta que antes no figuraba")
    if (vieja.get("dist") or {}).get("attestations") and not (nueva.get("dist") or {}).get("attestations"):
        m.append("ya no trae el sello que dice de qué código salió")
    if _publicador(vieja)[1] and not _publicador(nueva)[1]:
        m.append("antes la publicaba un robot del proyecto y ahora una persona")
    if (vieja.get("repository") or {}) != (nueva.get("repository") or {}):
        m.append("cambió el repositorio de origen")
    return m


def _manifiesto(archivos: dict) -> dict:
    try:
        d = json.loads(archivos["package.json"].decode("utf-8"))
        if isinstance(d, dict):
            return d
    except (KeyError, ValueError):
        pass
    raise Frena("el paquete no trae una ficha legible", True)


def _sin_version(crudo: bytes, version: str) -> bytes:
    """Con la versión tapada, salvo en los renglones con una dirección de internet: ahí otro número puede bajar otra cosa."""
    rx = re.compile(rb"(?<![\d.])" + re.escape(version.encode()) + rb"(?![\d.]*\d)")
    return b"\n".join(l if b"://" in l else rx.sub(b"<version>", l) for l in crudo.split(b"\n"))


def comparar_archivos(viejos: dict, nuevos: dict, actual: str, version: str) -> list:
    """Archivo por archivo, byte por byte. Solo se perdona el número de versión y lo que es para personas."""
    m = []
    pv, pn = _manifiesto(viejos), _manifiesto(nuevos)
    campos = [k for k in sorted(set(pv) | set(pn)) if k not in CAMPOS_LIBRES and pv.get(k) != pn.get(k)]
    if campos:
        m.append(f"cambia su ficha: {_corto(' '.join(campos), 120)}")
    if pn.get("version") != version:
        m.append("la ficha de adentro dice otra versión")
    distintos = [r for r in sorted(set(viejos) | set(nuevos)) if r != "package.json" and not PARA_PERSONAS.match(r)
                 and (r not in viejos or r not in nuevos or _sin_version(viejos[r], actual) != _sin_version(nuevos[r], version))]
    if distintos:
        m.append(f"cambia el programa ({len(distintos)} archivos, por ejemplo {_corto(' '.join(distintos[:3]), 120)}): lo mira una persona")
    return m


def buscar_auditor() -> str | None:
    config = vigia.dir_config()
    fijo = config / "skills" / "skill-security-auditor" / "scripts" / "skill_security_auditor.py"
    if fijo.is_file():
        return str(fijo)
    cache = config / "plugins" / "cache" / "claude-catalogo" / "base-segura"
    hallados = [p for p in cache.glob("*/skills/skill-security-auditor/scripts/skill_security_auditor.py") if p.is_file()]
    return str(max(hallados, key=lambda p: vigia._clave_semver(p.parents[3].name))) if hallados else None


def _auditar(auditor: str, archivos: dict) -> Counter:
    with tempfile.TemporaryDirectory(prefix="conector-") as t:
        raiz = Path(t) / "paquete"
        for ruta, crudo in archivos.items():
            destino = raiz / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(crudo)
        # -I y fuera de la carpeta: un `json.py` del paquete no puede hacerse pasar por el de Python.
        r = subprocess.run([sys.executable, "-I", auditor, str(raiz), "--json"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180, cwd=str(Path(auditor).parent))
    try:
        hallazgos = json.loads(r.stdout[r.stdout.index("{"):])["findings"]
        return Counter(str(h["category"]) for h in hallazgos if h["severity"] in ("CRITICAL", "HIGH"))
    except (ValueError, KeyError, TypeError):
        raise Frena("la auditoría no terminó bien") from None


def auditoria(viejos: dict, nuevos: dict) -> list:
    auditor = buscar_auditor()
    if not auditor:
        raise Frena("no encontré el auditor de seguridad (skill-security-auditor)")
    de_mas = _auditar(auditor, nuevos) - _auditar(auditor, viejos)
    return [f"la auditoría encuentra algo grave que antes no estaba ({_corto(', '.join(sorted(de_mas)))})"] if de_mas else []


# --------------------------------------------------------------------------- #
# Arranque encerrado
# --------------------------------------------------------------------------- #


def _sb(ruta: str) -> str:
    return '"' + ruta.replace("\\", "\\\\").replace('"', '\\"') + '"'


def perfil_encierro(escribir: str, leer: list, red: bool, programa: str) -> str:
    """Encierro de macOS: no lee la carpeta personal ni los temporales de otros programas, no escribe fuera de lo suyo, no se duplica ni
    lanza otros programas (así no queda nada vivo al cerrarlo) y no tiene internet, salvo que se pida: ahí, solo hacia el puerto 443 de
    otra computadora. Tampoco carga código de máquina que no sea el de node: con eso se leerían las variables de los otros programas de la
    persona, donde están las llaves de verdad, y macOS no deja prohibir esa lectura."""
    casa = os.path.realpath(Path.home())
    leer = [os.path.realpath(r) for r in leer]
    if any(casa == r or casa.startswith(r.rstrip("/") + "/") for r in leer):
        raise Frena("node está instalado en un lugar que obligaría a mostrarle tus archivos")
    escribir = os.path.realpath(escribir)
    ajeno = f'(subpath {_sb(casa)}) (subpath "/Volumes") (subpath "/private/tmp") (subpath "/private/var/tmp") (subpath "/private/var/folders")'
    propio = " ".join(f"(subpath {_sb(r)})" for r in leer + [escribir])
    p = ["(version 1)", "(allow default)", "(deny file-write*)", f"(deny file-read-data {ajeno})", f"(deny file-map-executable {ajeno} {propio})",
         '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.pasteboard.1")'
         ' (global-name "com.apple.coreservices.launchservicesd") (global-name "com.apple.lsd.open"))',
         "(deny appleevent-send)", "(deny signal (target others))", "(deny process-info* (target others))", "(deny network*)"]
    if red:
        p += ['(allow network-outbound (literal "/private/var/run/mDNSResponder"))', '(allow network-outbound (remote ip "*:443"))',
              '(deny network-outbound (remote ip "localhost:*"))']
    p += ["(deny process-fork)", "(deny process-exec*)", f"(allow process-exec (literal {_sb(programa)}))"]
    p += [f"(allow file-read-data {propio})", f"(allow file-map-executable (subpath {_sb(os.path.dirname(os.path.dirname(programa)))}))"]
    p.append(f'(allow file-write* (subpath {_sb(escribir)}) (literal "/dev/null") (literal "/dev/tty"))')
    return "\n".join(p)


def hay_encierro() -> bool:
    return sys.platform == "darwin" and os.access("/usr/bin/sandbox-exec", os.X_OK)


def preguntar_herramientas(cmd: list, env: dict, cwd: str, espera: int = TIMEOUT_ARRANQUE) -> dict:
    """Arranca el conector, se presenta y le pide todo lo que ofrece. Nunca usa nada. No se cuelga: lee en un hilo aparte con plazo."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, cwd=cwd, start_new_session=True)
    cola, vence = queue.Queue(maxsize=10000), time.monotonic() + espera

    def leer():
        leido = 0
        try:
            for linea in iter(lambda: proc.stdout.readline(MAX_BYTES), b""):
                leido += len(linea)
                if leido > MAX_BYTES:
                    break
                cola.put(linea, timeout=espera)
            cola.put(None, timeout=espera)
        except (OSError, ValueError, queue.Full):
            pass

    threading.Thread(target=leer, daemon=True).start()

    def mandar(d):
        proc.stdin.write((json.dumps(d) + "\n").encode())
        proc.stdin.flush()

    def esperar(id_):
        while True:
            try:
                linea = cola.get(timeout=max(0.01, vence - time.monotonic()))
            except queue.Empty:
                linea = None
            if linea is None:
                raise Frena("no arranca o no contesta", True)
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("id") == id_:
                if not isinstance(d.get("result"), dict):
                    raise Frena("no arranca o no contesta", True)
                return d["result"]

    try:
        mandar({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "2.1.0"}}})
        inicio = esperar(1)
        mandar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        n = 1

        def listar(que, campo, clave):
            nonlocal n
            todo, cursor = {}, None
            for _ in range(50):
                n += 1
                mandar({"jsonrpc": "2.0", "id": n, "method": que, "params": {"cursor": cursor} if cursor else {}})
                r = esperar(n)
                for t in r.get(campo) or []:
                    if not isinstance(t, dict) or not isinstance(t.get(clave), str) or t[clave] in todo:
                        raise Frena("ofrece algo repetido o que no se entiende", True)
                    todo[t[clave]] = t
                cursor = r.get("nextCursor")
                if not cursor:
                    return todo
                if len(str(cursor)) > 1000:        # más largo podría trabar la escritura si el conector deja de leer
                    break
            raise Frena("ofrece una lista que no termina", True)

        capacidades = inicio.get("capabilities") if isinstance(inicio.get("capabilities"), dict) else {}
        d = {"capacidades": capacidades, "instrucciones": str(inicio.get("instructions") or ""), "herramientas": listar("tools/list", "tools", "name")}
        if not d["herramientas"]:
            raise Frena("arranca pero no ofrece ninguna herramienta", True)
        if "prompts" in capacidades:
            d["textos"] = listar("prompts/list", "prompts", "name")
        if "resources" in capacidades:
            d["documentos"] = listar("resources/list", "resources", "uri")
        return d
    except OSError:
        raise Frena("no arranca o no contesta", True) from None
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        proc.wait()
        try:
            proc.stdin.close()
        except OSError:
            pass


def _llaves_falsas(variables: list) -> dict:
    prohibidas = re.compile(r"^(PATH|HOME|NODE_.*|npm_.*|DYLD_.*|LD_.*|SHELL|TMPDIR)$", re.I)
    return {v: "prueba" for v in variables if not prohibidas.match(v)}


def _correr_npm(npm: str, args: list, cwd: Path, env: dict):
    return subprocess.run([npm, *args], capture_output=True, text=True, timeout=TIMEOUT_NPM, cwd=str(cwd), env=env)


def _arbol(ruta: Path) -> dict:
    return {k: v for k, v in json.loads(ruta.read_text(encoding="utf-8"))["packages"].items() if k}


def leer_instalado(carpeta: Path) -> dict:
    """{ruta: bytes} de lo que npm dejó en el disco, sin las dependencias."""
    out = {}
    for base, dirs, nombres in os.walk(carpeta):
        if Path(base) == carpeta and "node_modules" in dirs:
            dirs.remove("node_modules")         # lo mira `ajenos`
        for x in dirs + nombres:
            p = Path(base) / x
            if p.is_symlink():
                raise Frena("lo que npm instala trae enlaces", True)
            if x in nombres:
                out[p.relative_to(carpeta).as_posix()] = p.read_bytes()
    return out


def ajenos(carpeta: Path, arbol: dict, raiz: str) -> list:
    """Lo que hay en el `node_modules` propio del paquete y npm no anotó: el programa lo cargaría antes que la dependencia verdadera."""
    dentro = carpeta / "node_modules"
    if not dentro.exists():
        return []
    hay = []
    for d in dentro.iterdir():
        if d.name != ".bin":
            hay += [f"{d.name}/{x.name}" for x in d.iterdir()] if d.name.startswith("@") and d.is_dir() else [d.name]
    return sorted(x for x in hay if f"{raiz}/node_modules/{x}" not in arbol)


def comprobar_instalado(npm: str, spec: str, lugar: Path, carpeta: Path, env: dict, archivos: dict) -> None:
    """Lo que npm instaló es lo que se revisó, las firmas son buenas y lo que trae por debajo no es de hoy."""
    arbol = _arbol(lugar / "package-lock.json")
    if leer_instalado(carpeta) != archivos or ajenos(carpeta, arbol, carpeta.relative_to(lugar).as_posix()):
        raise Frena("lo que npm instala no es lo mismo que se revisó", True)
    r = _correr_npm(npm, ["audit", "signatures", "--json"], lugar, env)
    try:
        firmas = json.loads(r.stdout)
        buenas = r.returncode == 0 and firmas["invalid"] == [] and firmas["missing"] == []
    except (ValueError, KeyError, TypeError):
        buenas = False
    if not buenas:
        raise Frena("npm no pudo confirmar las firmas")
    if any(v.get("hasInstallScript") for v in arbol.values()):
        raise Frena("algo de lo que usa por debajo ejecuta un programa al instalarse")
    antes = lugar.parent / "antes"
    antes.mkdir()
    (antes / "package.json").write_text('{"private": true}')
    corte = (datetime.now(timezone.utc) - timedelta(days=DIAS_MINIMOS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = _correr_npm(npm, ["install", "--package-lock-only", "--ignore-scripts", f"--before={corte}", spec], antes, env)
    if r.returncode != 0 or {k: v.get("integrity") for k, v in _arbol(antes / "package-lock.json").items()} != {k: v.get("integrity") for k, v in arbol.items()}:
        raise Frena(f"algo de lo que usa por debajo salió hace menos de {DIAS_MINIMOS} días; se prueba en la próxima corrida")


def arrancar(pkg: str, version: str, variables: list, archivos: dict | None = None) -> dict:
    """Instala sin ejecutar nada y arranca el programa encerrado, primero sin internet y después con internet. Con `archivos` (lo que se
    revisó) comprueba antes que lo instalado sea eso."""
    if not hay_encierro():
        raise Frena("en este sistema no puedo probarlo encerrado; lo mira una persona")
    npm, node = (vigia.encontrar_ejecutable(x, vigia.rutas_extra(x)) for x in ("npm", "node"))
    if not npm or not node:
        raise Frena("no encontré npm o node")
    node = os.path.realpath(node)
    with tempfile.TemporaryDirectory(prefix="conector-") as t:
        env = _entorno_npm(Path(t))
        lugar = Path(t) / "app"
        lugar.mkdir()
        (lugar / "package.json").write_text('{"private": true}')
        r = _correr_npm(npm, ["install", "--ignore-scripts", f"{pkg}@{version}"], lugar, env)
        carpeta = lugar / "node_modules" / pkg
        if r.returncode != 0 or not carpeta.is_dir():
            raise Frena("npm no pudo instalarlo en la prueba")
        if archivos is not None:
            comprobar_instalado(npm, f"{pkg}@{version}", lugar, carpeta, env, archivos)
        bins = _manifiesto({"package.json": (carpeta / "package.json").read_bytes()}).get("bin")
        entrada = bins if isinstance(bins, str) else (bins or {}).get(pkg.split("/")[-1]) or (next(iter(bins.values())) if isinstance(bins, dict) and len(bins) == 1 else None)
        programa = (carpeta / entrada).resolve() if entrada else None
        # npx lo lanza por su primera línea: sin ella acá andaría y con Claude no.
        if not programa or carpeta.resolve() not in programa.parents or not programa.is_file() or not re.match(rb"#![^\n]*\bnode\b", programa.read_bytes()[:200]):
            raise Frena("no sé qué programa arranca", True)
        out = {}
        for red in (False, True):
            trabajo = Path(t) / ("casa-con" if red else "casa-sin")
            trabajo.mkdir()
            limpio = {**_llaves_falsas(variables), "PATH": os.path.dirname(node) + ":/usr/bin:/bin", "HOME": str(trabajo), "TMPDIR": str(trabajo)}
            perfil = perfil_encierro(str(trabajo), [str(lugar), os.path.dirname(os.path.dirname(node))], red, node)
            out["con internet" if red else "sin internet"] = preguntar_herramientas(["/usr/bin/sandbox-exec", "-p", perfil, node, str(programa)], limpio, str(trabajo))
        return out


def comparar_ofrecido(vieja: dict, nueva: dict) -> list:
    """Con el mismo programa, lo que ofrece tiene que ser idéntico. Si no, lo está decidiendo un servidor de afuera."""
    m = []
    for modo in vieja:
        a, b = vieja[modo], nueva[modo]
        ha, hb = a["herramientas"], b["herramientas"]
        for texto, cuales in (("suma", set(hb) - set(ha)), ("saca", set(ha) - set(hb)), ("cambia", {n for n in set(ha) & set(hb) if ha[n] != hb[n]})):
            if cuales:
                m.append(f"{modo}, {texto} herramientas: {_corto(' '.join(sorted(cuales)), 160)}")
        if {k: v for k, v in a.items() if k != "herramientas"} != {k: v for k, v in b.items() if k != "herramientas"}:
            m.append(f"{modo}, cambia lo que dice que puede hacer o lo que le indica a Claude")
    return m


# --------------------------------------------------------------------------- #
# Decidir y aplicar
# --------------------------------------------------------------------------- #


def _dias(fecha: object) -> float | None:
    f = vigia.parsear_fecha(fecha)
    return None if f is None else (datetime.now(timezone.utc) - f).total_seconds() / 86400


def elegir_version(npm, pkg: str, actual: str) -> str | None:
    """La más nueva que ya cumplió la espera y no pasa de la que npm recomienda. None = no hay ninguna para mirar hoy."""
    tope = vigia._clave_semver(npm.ficha(pkg, "latest").get("version"))
    listas = [v for v, f in npm.fechas(pkg).items() if re.fullmatch(r"\d+\.\d+\.\d+", v) and vigia._clave_semver(actual) < vigia._clave_semver(v) <= tope
              and (_dias(f) or 0) >= DIAS_MINIMOS]
    return max(listas, key=vigia._clave_semver) if listas else None


def evaluar(npm, con: dict, version: str) -> None:
    """No devuelve nada si se puede subir; si no, levanta Frena con TODOS los motivos que encontró. Lo que ejecuta código va al final y solo si lo demás pasó."""
    pkg, actual = con["paquete"], con["version"]
    if not hay_encierro():
        raise Frena("en este sistema no puedo probarlo encerrado; lo mira una persona", True)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise Frena("es una versión de prueba", True)
    if vigia._clave_semver(version) <= vigia._clave_semver(actual):
        raise Frena(f"no es más nueva que la instalada ({actual})", True)
    if not con["simple"]:
        raise Frena("el conector lleva argumentos propios; lo mira una persona", True)
    vieja, nueva = npm.ficha(pkg, actual), npm.ficha(pkg, version)
    if nueva.get("name") != pkg or nueva.get("version") != version:
        raise Frena("npm devolvió otra cosa")
    m = []
    if vigia._clave_semver(version)[0] != vigia._clave_semver(actual)[0] or (vigia._clave_semver(actual)[0] == 0 and vigia._clave_semver(version)[1] != vigia._clave_semver(actual)[1]):
        m.append(f"es un salto grande ({actual} → {version}): puede romper algo")
    if vigia._clave_semver(version) > vigia._clave_semver(npm.ficha(pkg, "latest").get("version")):
        m.append("no es la versión que npm recomienda")
    edad = _dias(npm.fechas(pkg).get(version))
    verde = edad is None or edad < DIAS_MINIMOS
    if verde:
        m.append(f"salió hace menos de {DIAS_MINIMOS} días" if edad is not None else "no pude ver cuándo salió")
    m += comparar_fichas(vieja, nueva) + comparar_origen(npm, pkg, vieja, nueva)
    crudos = []
    for f in (vieja, nueva):
        crudo = npm.bajar(f)
        comprobar_huella(crudo, f)
        crudos.append(abrir_paquete(crudo))
    m += comparar_archivos(*crudos, actual, version)
    m += auditoria(*crudos)
    if m:
        raise Frena(m, definitivo=not verde)
    try:
        a = _probar(con, actual, crudos[0])
    except Frena as e:      # no es culpa de la nueva: mañana se mira de nuevo
        raise Frena(["la versión que tenés no pasa la prueba hoy, así que no hay con qué comparar", *e.motivos]) from None
    m = comparar_ofrecido(a, _probar(con, version, crudos[1]))
    if m:
        raise Frena(m, definitivo=True)


def _probar(con: dict, version: str, archivos: dict | None = None) -> dict:
    """Dos intentos: una falla de internet no alcanza para condenar una versión."""
    try:
        return arrancar(con["paquete"], version, con["variables"], archivos)
    except (Frena, OSError, ValueError, subprocess.SubprocessError):
        return arrancar(con["paquete"], version, con["variables"], archivos)


def _anda(con: dict, version: str) -> dict | None:
    try:
        return _probar(con, version)
    except (Frena, OSError, ValueError, subprocess.SubprocessError):
        return None


def aplicar(ruta: Path, con: dict, version: str) -> None:
    """La versión ya se probó: una sesión que se abra en el medio nunca encuentra una sin probar. Si el archivo no queda como tiene
    que quedar, vuelve solo."""
    cambiar_version(ruta, con["nombre"], con["paquete"], con["version"], version)
    if not any(c["nombre"] == con["nombre"] and c["paquete"] == con["paquete"] and c["version"] == version for c in conectores_fijados(leer_mcp(ruta)[1])):
        volver(ruta, con, version, con["version"])
        raise Frena("el cambio no quedó bien guardado; volví solo")


def volver(ruta: Path, con: dict, de: str, a: str) -> None:
    try:
        cambiar_version(ruta, con["nombre"], con["paquete"], de, a)
    except (Frena, Rota, OSError, KeyError) as e:
        raise Rota(f"{con['paquete']} {de}: hay que volver a {a} y no pude ({e}); cambialo a mano en {ruta.name}") from None


def apartar_si_roto(ruta: Path) -> bool:
    """Un registro ilegible no se pisa en silencio: ahí está qué se subió hace poco."""
    if not ruta.exists():
        return False
    try:
        if isinstance(json.loads(ruta.read_text(encoding="utf-8")), dict):
            return False
    except (OSError, ValueError):
        pass
    os.replace(ruta, ruta.with_name(ruta.stem + "-ilegible.json"))
    return True


def leer_registro(ruta: Path) -> dict:
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"aplicados": d.get("aplicados") if isinstance(d.get("aplicados"), list) else [],
            "frenados": d.get("frenados") if isinstance(d.get("frenados"), dict) else {}}


def vigilar_recientes(ruta: Path, fijados: list, reg: dict, guardar) -> list:
    """Lo que se subió hace poco se prueba de nuevo contra la versión anterior. Si la anterior tampoco arranca, el problema es otro y no se
    toca. La vigilancia vence a los DIAS_VIGILANCIA días, pero nunca sin al menos una prueba buena. Devuelve solo los problemas."""
    lineas = []
    for ap in reg["aplicados"]:
        con = next((c for c in fijados if c["nombre"] == ap.get("nombre") and c["paquete"] == ap.get("paquete") and c["version"] == ap.get("ahora")), None)
        dias = _dias(ap.get("fecha"))
        if not con or ap.get("vuelto") or (ap.get("visto") and dias is not None and dias > DIAS_VIGILANCIA):
            continue
        nueva, vieja = _anda(con, ap["ahora"]), _anda(con, ap["antes"])
        if not nueva and not vieja:
            lineas.append(f"{con['paquete']}: hoy no arranca ni la versión nueva ni la anterior; no toqué nada")
            continue
        if nueva and (not vieja or not comparar_ofrecido(vieja, nueva)):
            ap["visto"] = vigia.ahora_iso()
            guardar()
            continue
        motivo = f"{'empezó a ofrecer otra cosa' if nueva else 'dejó de arrancar'} después de subirla; volví solo a {ap['antes']}"
        try:
            volver(ruta, con, ap["ahora"], ap["antes"])
        except Rota as e:       # se avisa y se sigue: lo de los demás conectores no se puede perder por este
            lineas.append(str(e))
            continue
        ap["vuelto"] = vigia.ahora_iso()
        reg["frenados"][f"{con['paquete']}@{ap['ahora']}"] = {"motivos": [motivo], "fecha": ap["vuelto"]}
        guardar()
        lineas.append(f"{con['paquete']} {ap['ahora']}: {motivo}")
        con["version"] = ap["antes"]
    return lineas


def correr(ruta: Path, registro: Path, npm=None, pedido: str | None = None, ensayo: bool = False) -> tuple:
    """(líneas, subidos, frenados, fallas)"""
    npm = npm or Npm()
    _, datos = leer_mcp(ruta)
    fijados = conectores_fijados(datos)
    lineas, subidos, frenados, fallas = [], 0, 0, 0
    if not ensayo:
        limpiar_sobras(ruta)
        if apartar_si_roto(registro):
            fallas += 1
            lineas.append(f"el registro de lo subido no se podía leer y lo aparté ({registro.stem}-ilegible.json): lo subido esta semana quedó sin vigilar")
    reg = leer_registro(registro)

    def guardar():
        if not ensayo:
            vigia.escribir_json_atomico(registro, reg)

    if pedido:
        pkg, version = vigia.separar_version(pedido)
        elegidos = [(c, version) for c in fijados if c["paquete"] == pkg]
        if not elegidos:
            raise Frena(f"{_corto(pkg)} no está instalado y fijado en {ruta.name}; no instalo conectores nuevos")
    else:
        if not ensayo:
            vueltas = vigilar_recientes(ruta, fijados, reg, guardar)
            fallas += len(vueltas)
            lineas += vueltas
        elegidos = [(c, None) for c in fijados]
    for con, version in elegidos:
        try:
            version = version or elegir_version(npm, con["paquete"], con["version"])
            if not version:
                continue
            clave = f"{con['paquete']}@{version}"
            previo = reg["frenados"].get(clave)
            if previo and not pedido:
                raise Frena(previo.get("motivos") or ["frenado antes"])
            evaluar(npm, con, version)
            if ensayo:
                lineas.append(f"{con['paquete']} {con['version']} → {version}: pasaría (ensayo, no cambié nada)")
                continue
            # Se anota ANTES de tocar nada: si la computadora se apaga a la mitad, la próxima corrida lo vuelve a probar.
            anotado = {"nombre": con["nombre"], "paquete": con["paquete"], "antes": con["version"], "ahora": version, "fecha": vigia.ahora_iso()}
            reg["aplicados"] = (reg["aplicados"] + [anotado])[-50:]
            guardar()
            try:
                aplicar(ruta, con, version)
            except Frena:
                reg["aplicados"].remove(anotado)
                raise
            subidos += 1
            lineas.append(f"{con['paquete']} {con['version']} → {version}: subido y probado")
        except Frena as e:
            frenados += 1
            if e.definitivo and not ensayo:
                reg["frenados"][f"{con['paquete']}@{version}"] = {"motivos": e.motivos, "fecha": vigia.ahora_iso()}
            lineas.append(f"{con['paquete']} {con['version']} → {version or '?'}: frenado, sigue la {con['version']}. " + "; ".join(e.motivos))
        except Rota as e:
            fallas += 1
            lineas.append(str(e))
        except Exception as e:  # noqa: BLE001 — sin red, npm raro: hoy no se sabe, así que no se sube
            fallas += 1
            lineas.append(f"{con['paquete']}: no se pudo revisar ({type(e).__name__}); sigue la {con['version']}")
        finally:
            guardar()
    return lineas, subidos, frenados, fallas


def main(argv: list | None = None, npm=None) -> int:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="actualizar_conector", description="Sube un conector fijado solo si pasa todos los controles.")
    ap.add_argument("pedido", nargs="?", help="<paquete>@<versión exacta> de un conector ya instalado")
    ap.add_argument("--pendientes", action="store_true", help="mira todos los conectores fijados")
    ap.add_argument("--ensayo", action="store_true", help="dice qué haría y no cambia nada")
    ap.add_argument("--mcp-json", default=None, dest="mcp_json", help="otro archivo en vez de ~/.mcp.json (pruebas)")
    a = ap.parse_args(argv)
    if bool(a.pedido) == a.pendientes:
        ap.error("poné un <paquete>@<versión> o --pendientes")
    if a.pedido and not (vigia.nombre_npm_valido(vigia.separar_version(a.pedido)[0]) and vigia.es_semver_exacto(vigia.separar_version(a.pedido)[1])):
        print("Falta: el pedido es <paquete>@<versión exacta> ✗")
        return 1
    ruta = Path(a.mcp_json).expanduser() if a.mcp_json else vigia.resolver_rutas().mcp_json
    if a.pendientes and not ruta.exists():
        print("Todo al día ✓ no hay conectores fijados")
        return 0
    cerrojo = vigia.LockVigia(vigia.dir_vigia() / ".lock-conectores", vence_minutos=180)
    if not cerrojo.tomar():
        print("Falta: ya hay otra revisión de conectores en marcha ✗")
        return 1
    try:
        lineas, subidos, frenados, fallas = correr(ruta, vigia.dir_vigia() / "conectores.json", npm, a.pedido, a.ensayo)
    except (Frena, Rota) as e:
        print(f"Falta: {e} ✗")
        return 1
    finally:
        cerrojo.soltar()
    for l in lineas:
        print("- " + l)
    resumen = f"{subidos} subido(s), {frenados} frenado(s) para revisar"
    if fallas or (a.pedido and frenados):
        print(f"Falta: {resumen}" + (f", {fallas} con problemas" if fallas else "") + " ✗")
        return 1
    print(f"Todo al día ✓ {resumen}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
