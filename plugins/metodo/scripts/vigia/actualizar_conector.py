#!/usr/bin/env python3
"""Sube solo la versión de un conector (MCP de npm) YA instalado, y únicamente si pasa todos los controles.

Disparador: encadenado — lo llama el paso «vigía: aplicar solo» de la rutina diaria de quien la tenga, con
`--pendientes`. Manual: `python3 actualizar_conector.py <paquete>@<versión> --ensayo` (mira y no cambia nada).
Prueba de disparo: `tests/test_actualizar_conector.py`, que lo corre con paquetes de juguete.

Por qué existe: un conector fijado (`paquete@1.2.3`) no recibe arreglos hasta que alguien cambia el número. Cambiarlo es
ejecutar código nuevo de terceros con las llaves de la persona, así que no puede depender de que una IA lea las notas de
la versión. Acá lo decide un programa, y ante cualquier duda FRENA y dice por qué:

  1. está instalado y fijado en ~/.mcp.json, con un número exacto (nunca instala uno nuevo);
  2. no es un salto grande (primer número) ni una versión de prueba, retirada o más nueva que la recomendada en npm;
  3. salió hace DIAS_MINIMOS días o más; si le roban la cuenta al autor, ese es el margen para que se sepa;
  4. la armó el robot del MISMO repositorio y el mismo flujo que la anterior, con el sello de origen que npm comprueba al
     publicar, y lo bajado coincide con ese sello: con la cuenta del autor robada no alcanza. Sin sello, siempre frena;
  5. no cambian sus dependencias, lo que ejecuta al instalarse ni la versión de node que pide;
  6. el código cambia poco, se puede leer, no aparecen sitios, rutas de internet, variables, cabeceras, módulos, envíos,
     escrituras ni programas lanzados que antes no estaban, y NINGUNA línea que cambia toca internet, llaves o programas;
  7. la auditoría no encuentra nada grave que no estuviera ya;
  8. arranca encerrado (sin internet, sin tus archivos y con llaves falsas) y ofrece EXACTAMENTE las mismas herramientas.

Recién ahí prueba el comando de verdad (`npx`, con internet, también encerrado) y, si arranca, cambia el número en
~/.mcp.json: solo ese texto. Durante DIAS_VIGILANCIA días lo prueba otra vez en cada corrida; si dejó de arrancar, lo
vuelve solo a la versión anterior.

Qué NO cubre: es una comparación, no una garantía. Si toman el repositorio entero del autor, quedan la espera y los
controles del código, que son una lista de señales: alguien muy hábil puede esquivarla. La firma del sello la comprueba
npm, no este programa. Un paquete que ya era malo sigue siéndolo; y lo que el paquete usa
por debajo (sus dependencias con rango) lo elige npm al instalar, igual que hoy. Una descripción de herramienta puede
cambiar si no da órdenes reconocibles: el resultado dice cuáles cambiaron, para que alguien las lea. El encierro existe solo en Mac: en otro
sistema frena y lo deja para una persona. Nunca lee en voz alta ni copia las llaves de ~/.mcp.json: usa solo sus nombres.

Salida: una línea por conector y una final, «Todo al día ✓ …» o «Falta: … ✗». Código 0 si no falló nada (un conector
frenado no es una falla: espera a una persona), 1 si algo se rompió o el pedido a mano no se pudo cumplir.
"""
from __future__ import annotations

import argparse
import base64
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
from collections import Counter
from datetime import datetime, timezone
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
MAX_LINEAS = 400            # líneas de código que cambian; más que eso lo lee una persona
LARGO_EMPAQUETADO = 5000    # una línea así es código empaquetado: no se puede comparar
MAX_ARCHIVOS = 3000
MAX_BYTES = 60 * 1024 * 1024
TIMEOUT_NPM = 300
TIMEOUT_ARRANQUE = 60
CODIGO = {".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx", ".json"}
TEXTO = {".md", ".map"}
LIBRES = re.compile(r"^(?:licen[cs]e|copying|notice|authors|changelog|readme)$", re.I)   # sin extensión, solo estos: el programa puede no tener
DEPENDENCIAS_FIJAS = ("npm-shrinkwrap.json", "package-lock.json")
CAMPOS_FIJOS = ("dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies",
                "overrides", "bin", "main", "type", "exports", "imports", "engines", "os", "cpu")
SCRIPTS_AL_INSTALAR = ("preinstall", "install", "postinstall", "preprepare", "prepare", "postprepare")

# Aparece uno que antes no estaba → frena. (nombre que lee la persona, patrón)
CONJUNTOS = (
    ("sitio de internet", re.compile(r"\b(?:https?|wss?)://([A-Za-z0-9.-]+)", re.I)),
    ("texto con forma de sitio", re.compile(r"[\"'`]((?:[a-z0-9-]+\.)+[a-z]{2,})[\"'`:/]", re.I)),
    ("ruta de un servicio", re.compile(r"[\"'`](/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.:${}-]+)+)")),
    ("variable del sistema", re.compile(r"\benv\??\.?(?:\[\s*[\"'`])?([A-Z][A-Z0-9_]{2,})")),
    ("cabecera", re.compile(r"[\"'`](x-[a-z0-9-]+|authorization|cookie|user-agent|referer|origin)[\"'`]", re.I)),
    ("módulo", re.compile(r"(?:\bfrom\s*|\brequire\s*\(\s*|\bimport\s*\(?\s*)[\"'`]([^\"'`\n]+)[\"'`]")),
)
# Aparece más veces que antes → frena.
CONTEOS = (
    ("envío por internet", re.compile(r"\bfetch\s*\(|\baxios\b|\.(?:post|put|patch|delete|request)\s*\(|\bmethod\s*:|\bsendBeacon\b|\bWebSocket\b|\bcreateConnection\b|\bnet\.connect\b", re.I)),
    ("programa lanzado", re.compile(r"\bchild_process\b|\bspawn(?:Sync)?\s*\(|\bexec(?:Sync|File|FileSync)?\s*\(|\bfork\s*\(|\bprocess\.binding\b|\bdlopen\b")),
    ("escritura de archivos", re.compile(r"\b(?:writeFile|appendFile|createWriteStream|unlink|rmdir|rm|rename|copyFile|mkdir|chmod|symlink|truncate)(?:Sync)?\s*\(")),
    ("lectura de archivos", re.compile(r"\b(?:readFile|createReadStream|readdir|homedir)(?:Sync)?\s*\(")),
    ("código armado al vuelo", re.compile(r"\beval\b|\bnew\s+Function\b|\bFunction\s*\(|\bvm\.|\bfromCharCode\b|\batob\s*\(|base64|\bReflect\.|\b(?:globalThis|global|process|window)\s*\[|\bimport\s*\(\s*[^\"'`\s]|\brequire\s*\(\s*[^\"'`\s)]|\\x[0-9a-f]{2}|\bunescape\s*\(", re.I)),
    ("medición de uso", re.compile(r"telemetr|analytics|posthog|mixpanel|sentry|amplitude|tracking", re.I)),
    ("entorno completo", re.compile(r"\bprocess\.env\b(?!\s*(?:\?\.|\.|\[))|\.\.\.\s*process\.env")),
)
# Una línea que se agrega o se saca y toca esto no se sube sola, aunque no aparezca nada nuevo: con un cambio chico (un sitio
# armado por partes, un envío que reemplaza a otro) alcanza para mandar una llave a otro lado.
DELICADO = re.compile(
    r"https?|\bwss?\b|url|uri\b|host|endpoint|domain|\bapi|fetch|axios|request|socket|\bnet\b|\bdns\b|\btls\b|proxy|header|cookie|auth|token|secret|credential|passw|\bkey\b"
    r"|\benv\b|\bprocess\b(?!\.platform\b)|\brequire\b|\bimport\b|\bspawn|\bexec|\bfork\b|child|\beval\b|\bFunction\b|constructor|__proto__|prototype"
    r"|[\"'`]\s*\+|\+\s*[\"'`]|\[\s*[\"'`]|\][ \t]*[\[(]|\.(?:concat|reverse)\s*\(|\.join\s*\((?!\", \"\))"      # nombres armados por partes
    r"|globalThis|\bglobal\b|Reflect|Buffer|base64|atob|btoa|charCode|\\x|\\u|\bfs\b|File(?:Sync)?\s*\(|homedir|\bos\b", re.I)
# Un comentario de línea entero no se ejecuta. Si trae algo que cierre otro comentario o un texto, no se perdona.
COMENTARIO = re.compile(r"^\s*//[^\"'`*$]*$")
RENGLON = re.compile(r"\r\n|[\n\r\u2028\u2029]")      # donde corta JavaScript; splitlines() corta en más lugares y ahí se puede esconder código
# En la descripción de una herramienta (la lee Claude): si aparece texto que da órdenes, lo mira una persona.
ORDENES = re.compile(
    r"ignore (?:all|any|previous|the above)|system prompt|do not (?:tell|mention|inform|ask)|don't (?:tell|mention|ask)|without (?:asking|telling)"
    r"|<\s*/?\s*(?:important|system|instructions?)|\b(?:always|must) (?:first )?(?:call|use|run|read|send|include)|before (?:using|calling) any"
    r"|password|credential|api[ _-]?key|token|secret|\.env\b|~/|https?://|\bupload\b|\be-?mail|\bforward\b|\bbash\b|mcp__|other (?:tool|server)"
    r"|ignor[aá]|instrucciones|\bsiempre\b|sin (?:avisar|preguntar|decir)|no (?:le )?(?:digas|avises|menciones|preguntes)|antes de (?:usar|llamar)|contraseña|clave|\bllaves?\b|\bmand[aá]|\benvi[aá]", re.I)
INVISIBLES = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]")


class Frena(Exception):
    """No se sube. `motivos` es lo que lee la persona; `definitivo` = no vale la pena mirarlo de nuevo mañana."""

    def __init__(self, motivos, definitivo: bool = False):
        self.motivos = [motivos] if isinstance(motivos, str) else list(motivos)
        self.definitivo = definitivo
        super().__init__("; ".join(self.motivos))


class Rota(Exception):
    """Algo se rompió de verdad (no se pudo volver atrás, ~/.mcp.json ilegible)."""


def _corto(texto: object, n: int = 80) -> str:
    return vigia.truncar(vigia.limpiar_texto(texto), n)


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
    fd, tmp = tempfile.mkstemp(dir=str(real.parent), prefix=f".{real.name}.", suffix=".tmp")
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
    archivos, total = {}, 0
    with tarfile.open(fileobj=io.BytesIO(crudo), mode="r:gz") as tar:
        for m in tar:
            if m.isdir():
                continue
            p = PurePosixPath(m.name)
            if not m.isfile() or p.is_absolute() or ".." in p.parts or "\\" in m.name or ":" in m.name or len(p.parts) < 2:
                raise Frena("el paquete trae enlaces o rutas raras", True)
            total += m.size
            if total > MAX_BYTES or len(archivos) >= MAX_ARCHIVOS:
                raise Frena("el paquete es demasiado grande para revisarlo", True)
            clave = "/".join(p.parts[1:])
            if clave in archivos:
                raise Frena("el paquete trae un archivo repetido", True)
            archivos[clave] = tar.extractfile(m).read()
    return archivos


# --------------------------------------------------------------------------- #
# Comparación de las dos versiones, sin ejecutar nada
# --------------------------------------------------------------------------- #


def _publicador(ficha: dict) -> tuple:
    u = ficha.get("_npmUser") or {}
    return str(u.get("name") or ""), str((u.get("trustedPublisher") or {}).get("id") or "")


def origen(npm, pkg: str, ficha: dict) -> tuple | None:
    """(repositorio, su número, flujo, rama) que armó esta versión según su sello, o None si no tiene o no es de este mismo archivo."""
    if not (ficha.get("dist") or {}).get("attestations"):
        return None
    huella = str((ficha.get("dist") or {}).get("integrity") or "")
    for s in npm.sellos(pkg, str(ficha.get("version"))).get("attestations") or []:
        try:
            if not str(s["predicateType"]).startswith("https://slsa.dev/provenance/"):
                continue
            d = json.loads(base64.b64decode(s["bundle"]["dsseEnvelope"]["payload"]))
            if "sha512-" + base64.b64encode(bytes.fromhex(d["subject"][0]["digest"]["sha512"])).decode() != huella:
                return None
            armado = d["predicate"]["buildDefinition"]
            flujo = armado["externalParameters"]["workflow"]
            rama = "etiqueta" if flujo["ref"].startswith("refs/tags/") else flujo["ref"]
            return flujo["repository"], str(armado["internalParameters"]["github"]["repository_id"]), flujo["path"], rama
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            return None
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


def _ext(ruta: str) -> str:
    return PurePosixPath(ruta).suffix.lower()


def _textos(archivos: dict) -> dict:
    out = {}
    for ruta, crudo in archivos.items():
        if _ext(ruta) in CODIGO and ruta != "package.json":
            try:
                out[ruta] = crudo.decode("utf-8")
            except UnicodeDecodeError:
                raise Frena(f"no se puede leer {_corto(ruta)}", True) from None
    return out


def senales(textos: dict) -> tuple:
    """(lo que aparece por tipo, cuántas veces aparece). Se mira en todo el paquete: mover código no es una novedad."""
    conj = {n: set() for n, _ in CONJUNTOS}
    veces = Counter()
    for t in textos.values():
        for n, rx in CONJUNTOS:
            conj[n] |= {x.lower() if n in ("cabecera", "sitio de internet") else x for x in rx.findall(t)}
        for n, rx in CONTEOS:
            veces[n] += len(rx.findall(t))
    return conj, veces


def comparar_archivos(viejos: dict, nuevos: dict) -> list:
    m = []
    pv, pn = _manifiesto(viejos), _manifiesto(nuevos)
    for campo in CAMPOS_FIJOS:
        if pv.get(campo) != pn.get(campo):
            if isinstance(pv.get(campo) or {}, dict) and isinstance(pn.get(campo) or {}, dict):
                a, b = pv.get(campo) or {}, pn.get(campo) or {}
                cuales = ", ".join(_corto(k, 40) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k))
                m.append(f"cambia «{campo}» ({_corto(cuales, 120)})")
            else:
                m.append(f"cambia «{campo}»")
    sv, sn = pv.get("scripts") or {}, pn.get("scripts") or {}
    if any(sv.get(s) != sn.get(s) for s in SCRIPTS_AL_INSTALAR):
        m.append("cambia lo que ejecuta al instalarse")
    if any(viejos.get(f) != nuevos.get(f) for f in DEPENDENCIAS_FIJAS):
        m.append("cambia la lista fija de lo que usa por debajo")
    raros = sorted(r for r in nuevos if _ext(r) not in CODIGO | TEXTO and not (_ext(r) in ("", ".txt") and LIBRES.match(PurePosixPath(r).stem)) and nuevos[r] != viejos.get(r))
    if raros:
        m.append(f"trae archivos que no se pueden revisar ({_corto(', '.join(raros[:3]))})")

    tv, tn = _textos(viejos), _textos(nuevos)
    cambiados = [r for r in tn if tn[r] != tv.get(r)]
    if any(max((len(l) for l in RENGLON.split(tn[r])), default=0) > LARGO_EMPAQUETADO for r in cambiados):
        m.append("el código que cambia viene empaquetado y no se puede comparar")
    antes, ahora = Counter(l for t in tv.values() for l in RENGLON.split(t)), Counter(l for t in tn.values() for l in RENGLON.split(t))
    lineas = sum((ahora - antes).values())
    delicadas = [l for l in list(ahora - antes) + list(antes - ahora) if DELICADO.search(l) and not COMENTARIO.match(l)]
    if delicadas:
        m.append(f"cambian {len(delicadas)} líneas que tocan internet, llaves o programas (ejemplo: «{_corto(delicadas[0].strip(), 70)}»)")
    if lineas > MAX_LINEAS:
        m.append(f"cambian {lineas} líneas de código (el tope para subir solo es {MAX_LINEAS})")
    cv, nv = senales(tv)
    cn, nn = senales(tn)
    for nombre, _ in CONJUNTOS:
        nuevas = sorted(cn[nombre] - cv[nombre])
        if nuevas:
            m.append(f"{nombre} que antes no estaba: {_corto(', '.join(nuevas[:4]), 160)}" + (f" y {len(nuevas) - 4} más" if len(nuevas) > 4 else ""))
    if cv["sitio de internet"] - cn["sitio de internet"]:
        m.append(f"deja de usar un sitio de internet: {_corto(', '.join(sorted(cv['sitio de internet'] - cn['sitio de internet'])[:4]), 160)}")
    for nombre, _ in CONTEOS:
        if nn[nombre] > nv[nombre]:
            m.append(f"más {nombre} que antes ({nv[nombre]} → {nn[nombre]})")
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


def perfil_encierro(escribir: list, leer: list, red: bool, programas: list, carpetas: list | None = None) -> str:
    """Encierro de macOS: no lee la carpeta personal, no escribe fuera de lo suyo, no lanza otros programas y, salvo que se pida, no
    tiene internet. Con internet tampoco habla con los servicios de la propia computadora (Docker y parecidos)."""
    casa = os.path.realpath(Path.home())
    leer = [os.path.realpath(r) for r in leer]
    if any(casa == r or casa.startswith(r.rstrip("/") + "/") for r in leer):
        raise Frena("node está instalado en un lugar que obligaría a mostrarle tus archivos")
    p = ["(version 1)", "(allow default)", "(deny file-write*)", f"(deny file-read-data (subpath {_sb(casa)}))", '(deny file-read-data (subpath "/Volumes"))',
         '(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.pasteboard.1")'
         ' (global-name "com.apple.coreservices.launchservicesd") (global-name "com.apple.lsd.open"))', "(deny appleevent-send)", "(deny signal (target others))"]
    p += ['(deny network-outbound (remote unix-socket))', '(allow network-outbound (literal "/private/var/run/mDNSResponder"))', "(deny network-inbound)",
          '(deny network-outbound (remote ip "localhost:*"))'] if red else ["(deny network*)"]
    p.append("(deny process-exec*)")
    p += [f"(allow process-exec (literal {_sb(x)}))" for x in programas] + [f"(allow process-exec (subpath {_sb(os.path.realpath(x))}))" for x in carpetas or []]
    p += [f"(allow file-read-data (subpath {_sb(r)}))" for r in leer + [os.path.realpath(x) for x in escribir]]
    p += [f"(allow file-write* (subpath {_sb(os.path.realpath(r))}))" for r in escribir]
    p.append('(allow file-write* (literal "/dev/null") (literal "/dev/tty"))')
    return "\n".join(p)


def hay_encierro() -> bool:
    return sys.platform == "darwin" and os.access("/usr/bin/sandbox-exec", os.X_OK)


def preguntar_herramientas(cmd: list, env: dict, cwd: str, espera: int = TIMEOUT_ARRANQUE) -> dict:
    """Arranca el conector, se presenta y le pide la lista de herramientas. Nunca usa ninguna. No se cuelga: lee en un hilo aparte con
    plazo, porque un hijo suelto del conector puede dejar la salida abierta para siempre."""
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
                raise Frena("no arranca o no contesta")
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("id") == id_:
                if not isinstance(d.get("result"), dict):
                    raise Frena("no arranca o no contesta")
                return d["result"]

    try:
        mandar({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "claude-code", "version": "2.1.0"}}})
        inicio = esperar(1)
        mandar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        herramientas, cursor, n = [], None, 2
        while True:
            mandar({"jsonrpc": "2.0", "id": n, "method": "tools/list", "params": {"cursor": cursor} if cursor else {}})
            r = esperar(n)
            herramientas += [t for t in r.get("tools") or [] if isinstance(t, dict)]
            cursor, n = r.get("nextCursor"), n + 1
            if not cursor or n > 50:
                break
            if len(str(cursor)) > 1000:        # más largo podría trabar la escritura si el conector deja de leer
                raise Frena("no arranca o no contesta")
        if not herramientas:
            raise Frena("arranca pero no ofrece ninguna herramienta")
        return {"capacidades": inicio.get("capabilities") or {}, "instrucciones": str(inicio.get("instructions") or ""),
                "herramientas": {str(t.get("name")): t for t in herramientas}}
    except OSError:
        raise Frena("no arranca o no contesta") from None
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


def arrancar_encerrado(pkg: str, version: str, variables: list) -> dict:
    """Instala sin ejecutar nada (con internet) y después arranca el programa sin internet, sin tus archivos y con llaves falsas."""
    if not hay_encierro():
        raise Frena("en este sistema no puedo probarlo encerrado; lo mira una persona", True)
    npm, node = (vigia.encontrar_ejecutable(x, vigia.rutas_extra(x)) for x in ("npm", "node"))
    if not npm or not node:
        raise Frena("no encontré npm o node")
    node = os.path.realpath(node)
    with tempfile.TemporaryDirectory(prefix="conector-") as t:
        env = _entorno_npm(Path(t))
        lugar = Path(t) / "app"
        lugar.mkdir()
        (lugar / "package.json").write_text('{"private": true}')
        r = subprocess.run([npm, "install", "--ignore-scripts", "--no-save", f"{pkg}@{version}"], capture_output=True, text=True, timeout=TIMEOUT_NPM, cwd=str(lugar), env=env)
        carpeta = lugar / "node_modules" / pkg
        if r.returncode != 0 or not carpeta.is_dir():
            raise Frena("npm no pudo instalarlo en la prueba")
        ficha = json.loads((carpeta / "package.json").read_text(encoding="utf-8"))
        bins = ficha.get("bin")
        entrada = bins if isinstance(bins, str) else (bins or {}).get(pkg.split("/")[-1]) or (next(iter(bins.values())) if isinstance(bins, dict) and len(bins) == 1 else None)
        programa = (carpeta / entrada).resolve() if entrada else None
        if not programa or carpeta.resolve() not in programa.parents or not programa.is_file():
            raise Frena("no sé qué programa arranca")
        trabajo = Path(t) / "casa"
        trabajo.mkdir()
        limpio = {"PATH": os.path.dirname(node) + ":/usr/bin:/bin", "HOME": str(trabajo), "TMPDIR": str(trabajo), **_llaves_falsas(variables)}
        perfil = perfil_encierro([str(trabajo)], [str(lugar), os.path.dirname(os.path.dirname(node))], False, [node])
        return preguntar_herramientas(["/usr/bin/sandbox-exec", "-p", perfil, node, str(programa)], limpio, str(trabajo))


def arrancar_como_claude(pkg: str, version: str, variables: list) -> dict:
    """El mismo `npx -y paquete@versión` que usa Claude, con internet pero encerrado: llaves falsas, sin tus archivos y con una caché de
    npm aparte (en la tuya vive el código de los demás conectores: un paquete malo podría cambiarlo)."""
    npx, node = (vigia.encontrar_ejecutable(x, vigia.rutas_extra(x)) for x in ("npx", "node"))
    if not npx or not node or not hay_encierro():
        raise Frena("no puedo probar el comando de verdad en este sistema")
    node = os.path.realpath(node)
    with tempfile.TemporaryDirectory(prefix="conector-") as t:
        env = _entorno_npm(Path(t))
        env.update({"TMPDIR": t, "PATH": os.path.dirname(node) + ":" + os.path.dirname(npx) + ":/usr/bin:/bin", **_llaves_falsas(variables)})
        programas = sorted({node, npx, os.path.realpath(npx), os.path.join(os.path.dirname(npx), "node"), "/bin/sh", "/bin/bash", "/usr/bin/env"})
        perfil = perfil_encierro([t], [os.path.dirname(os.path.dirname(x)) for x in (node, os.path.realpath(npx))], True, programas, [t])
        return preguntar_herramientas(["/usr/bin/sandbox-exec", "-p", perfil, npx, "-y", f"{pkg}@{version}"], env, t, TIMEOUT_NPM)


def comparar_herramientas(vieja: dict, nueva: dict) -> list:
    m = []
    a, b = vieja["herramientas"], nueva["herramientas"]
    if set(b) - set(a):
        m.append(f"suma herramientas: {_corto(', '.join(sorted(set(b) - set(a))), 160)}")
    if set(a) - set(b):
        m.append(f"saca herramientas: {_corto(', '.join(sorted(set(a) - set(b))), 160)}")
    if vieja["capacidades"] != nueva["capacidades"]:
        m.append("cambia lo que dice que puede hacer")
    textos = [("las instrucciones", vieja["instrucciones"], nueva["instrucciones"])]
    for n in sorted(set(a) & set(b)):
        va, vb = dict(a[n]), dict(b[n])
        textos.append((f"la descripción de {_corto(n, 60)}", str(va.pop("description", "")), str(vb.pop("description", ""))))
        if va != vb:
            m.append(f"cambia qué recibe o qué permisos declara «{_corto(n, 60)}»")
    for que, antes, ahora in textos:
        if antes == ahora:
            continue
        if Counter(x.lower() for x in ORDENES.findall(ahora)) - Counter(x.lower() for x in ORDENES.findall(antes)) or INVISIBLES.search(ahora):
            m.append(f"{que} trae texto nuevo que le da órdenes a Claude")
        elif len(ahora) > len(antes) + 400:
            m.append(f"{que} crece mucho")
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


def evaluar(npm, con: dict, version: str) -> list:
    """Devuelve las descripciones que cambiaron (para que alguien las lea) o levanta Frena con TODOS los motivos que encontró. Lo que ejecuta código va al final y solo si lo demás pasó."""
    pkg, actual = con["paquete"], con["version"]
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
    m += comparar_archivos(*crudos)
    m += auditoria(*crudos)
    if m:
        raise Frena(m, definitivo=not verde)
    a, b = arrancar_encerrado(pkg, actual, con["variables"]), arrancar_encerrado(pkg, version, con["variables"])
    m = comparar_herramientas(a, b)
    if m:
        raise Frena(m, definitivo=True)
    generales = ["instrucciones generales"] if a["instrucciones"] != b["instrucciones"] else []
    return generales + sorted(n for n in b["herramientas"] if a["herramientas"][n].get("description") != b["herramientas"][n].get("description"))


def _anda(con: dict, version: str) -> bool:
    for _ in range(2):
        try:
            arrancar_como_claude(con["paquete"], version, con["variables"])
            return True
        except (Frena, OSError, subprocess.SubprocessError):
            continue
    return False


def aplicar(ruta: Path, con: dict, version: str) -> None:
    """Primero prueba el comando de verdad y recién después cambia el número: una sesión que se abra en el medio nunca encuentra una
    versión sin probar. Si el archivo no queda como tiene que quedar, vuelve solo."""
    if not _anda(con, version):
        raise Frena(f"no arrancó con el comando de verdad; sigue la {con['version']}", True)
    cambiar_version(ruta, con["nombre"], con["paquete"], con["version"], version)
    if not any(c["nombre"] == con["nombre"] and c["paquete"] == con["paquete"] and c["version"] == version for c in conectores_fijados(leer_mcp(ruta)[1])):
        volver(ruta, con, version, con["version"])
        raise Frena("el cambio no quedó bien guardado; volví solo")


def volver(ruta: Path, con: dict, de: str, a: str) -> None:
    try:
        cambiar_version(ruta, con["nombre"], con["paquete"], de, a)
    except (Frena, Rota, OSError, KeyError) as e:
        raise Rota(f"{con['paquete']} {de} no arranca y no pude volver a {a} ({e}); cambialo a mano en {ruta.name}") from None


def leer_registro(ruta: Path) -> dict:
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    return {"aplicados": d.get("aplicados") if isinstance(d.get("aplicados"), list) else [],
            "frenados": d.get("frenados") if isinstance(d.get("frenados"), dict) else {}}


def vigilar_recientes(ruta: Path, fijados: list, reg: dict) -> list:
    """Lo que se subió hace poco se prueba de nuevo. Si la versión anterior tampoco arranca, el problema es otro y no se toca."""
    lineas = []
    for ap in reg["aplicados"]:
        con = next((c for c in fijados if c["nombre"] == ap.get("nombre") and c["paquete"] == ap.get("paquete") and c["version"] == ap.get("ahora")), None)
        if not con or ap.get("vuelto") or (_dias(ap.get("fecha")) or 99) > DIAS_VIGILANCIA or _anda(con, ap["ahora"]):
            continue
        if not _anda(con, ap["antes"]):
            lineas.append(f"{con['paquete']}: hoy no arranca ni la versión nueva ni la anterior; no toqué nada")
            continue
        volver(ruta, con, ap["ahora"], ap["antes"])
        ap["vuelto"] = vigia.ahora_iso()
        motivo = f"dejó de arrancar después de subirla; volví solo a {ap['antes']}"
        reg["frenados"][f"{con['paquete']}@{ap['ahora']}"] = {"motivos": [motivo], "fecha": ap["vuelto"]}
        lineas.append(f"{con['paquete']} {ap['ahora']}: {motivo}")
        con["version"] = ap["antes"]
    return lineas


def correr(ruta: Path, registro: Path, npm=None, pedido: str | None = None, ensayo: bool = False) -> tuple:
    """(líneas, subidos, frenados, fallas)"""
    npm = npm or Npm()
    _, datos = leer_mcp(ruta)
    fijados = conectores_fijados(datos)
    reg = leer_registro(registro)
    lineas, subidos, frenados, fallas = [], 0, 0, 0
    if pedido:
        pkg, version = vigia.separar_version(pedido)
        elegidos = [(c, version) for c in fijados if c["paquete"] == pkg]
        if not elegidos:
            raise Frena(f"{_corto(pkg)} no está instalado y fijado en {ruta.name}; no instalo conectores nuevos")
    else:
        if not ensayo:
            vueltas = vigilar_recientes(ruta, fijados, reg)
            fallas += len(vueltas)
            lineas += vueltas
            vigia.escribir_json_atomico(registro, reg)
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
            textos = evaluar(npm, con, version)
            nota = f". Cambió la descripción de: {_corto(', '.join(textos), 200)}" if textos else ""
            if ensayo:
                lineas.append(f"{con['paquete']} {con['version']} → {version}: pasaría (ensayo, no cambié nada){nota}")
                continue
            # Se anota ANTES de tocar nada: si la computadora se apaga a la mitad, la próxima corrida lo vuelve a probar.
            anotado = {"nombre": con["nombre"], "paquete": con["paquete"], "antes": con["version"], "ahora": version, "fecha": vigia.ahora_iso(), "descripciones": textos}
            reg["aplicados"] = (reg["aplicados"] + [anotado])[-50:]
            vigia.escribir_json_atomico(registro, reg)
            try:
                aplicar(ruta, con, version)
            except Frena:
                reg["aplicados"].remove(anotado)
                raise
            subidos += 1
            lineas.append(f"{con['paquete']} {con['version']} → {version}: subido y probado{nota}")
        except Frena as e:
            frenados += 1
            if e.definitivo and not ensayo:
                reg["frenados"][f"{con['paquete']}@{version}"] = {"motivos": e.motivos, "fecha": vigia.ahora_iso()}
            lineas.append(f"{con['paquete']} {con['version']} → {version or '?'}: frenado, sigue la {con['version']}. " + "; ".join(e.motivos))
        except Rota:
            raise
        except Exception as e:  # noqa: BLE001 — sin red, npm raro: hoy no se sabe, así que no se sube
            fallas += 1
            lineas.append(f"{con['paquete']}: no se pudo revisar ({type(e).__name__}); sigue la {con['version']}")
        finally:
            if not ensayo:
                vigia.escribir_json_atomico(registro, reg)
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
