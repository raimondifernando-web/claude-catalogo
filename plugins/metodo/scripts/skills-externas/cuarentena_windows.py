#!/usr/bin/env python3
"""cuarentena_windows.py — el aislamiento de cuarentena-skills.sh en Windows. En Mac y Linux no se usa: ahí lo hace `env -i`.

Disparador: encadenado (lo llama cuarentena-skills.sh, solo en Windows). Prueba: tests/test_cuarentena_windows.py.
Por qué no alcanza `env -i`: Windows guarda la carpeta personal y los temporales en otras variables (USERPROFILE, APPDATA,
LOCALAPPDATA, HOMEDRIVE/HOMEPATH, TEMP/TMP), y si faltan el sistema devuelve las REALES. Acá se arma el entorno entero, con todas
apuntando a la cuarentena, y `comprobar` lo verifica desde adentro ANTES de bajar nada: si una sola variable sobra, falta o apunta
afuera, sale con error y la cuarentena no trae nada.
Límite: NO es una caja cerrada. Un programa que se ejecutara ahí podría averiguar dónde está tu carpeta (la cuarentena vive adentro, y
el sistema se lo dice a quien pregunta) y abrirla, igual que en Mac. Por eso la cuarentena nunca ejecuta lo que trae: lo copia y lo lee.

Uso: comprobar <Q> <node> <git>              · sale 0 si el aislamiento está completo
     git <Q> <node> <git> <argumentos…>      · corre git aislado
     node <Q> <node> <git> <argumentos…>     · corre node aislado
     copiar <carpeta> <Q> <node> <git>       · copia una fuente local a <Q>/src sin seguir enlaces ni junctions
     enlaces <Q> <node> <git>                · anota y saca de <Q>/src los enlaces que trae el repo (git los deja como archivos de texto)
     revisar <Q> <node> <git>                · sale 0 si los revisores van a poder ver todo lo que quedó en <Q>/work"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

for _flujo in (sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SONDA = ("const os=require('os');process.stdout.write(JSON.stringify({env:process.env,home:os.homedir(),tmp:os.tmpdir()}))")
NOMBRE_SUSTITUTO = 0x20000000   # bit de Windows: el punto de reanálisis apunta a OTRO lugar (enlaces y junctions; no OneDrive)


def entorno(q, node, git):
    """El entorno completo del programa aislado. Nada se hereda, salvo dónde está Windows."""
    q = Path(q)
    home, tmp = q / "home", q / "tmp"
    windows = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    vacio = str(home / "git-sin-configuracion")
    unidad, resto = os.path.splitdrive(str(home))
    return {
        "PATH": os.pathsep.join([str(Path(node).parent), str(Path(git).parent), str(windows / "System32")]),
        "PATHEXT": ".COM;.EXE;.BAT;.CMD", "NoDefaultCurrentDirectoryInExePath": "1",
        "SystemRoot": str(windows), "windir": str(windows), "SystemDrive": os.path.splitdrive(str(windows))[0],
        "ComSpec": str(windows / "System32" / "cmd.exe"),
        "HOME": str(home), "USERPROFILE": str(home), "HOMEDRIVE": unidad, "HOMEPATH": resto,
        "APPDATA": str(home / "AppData" / "Roaming"), "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "ProgramData": str(home / "ProgramData"), "ALLUSERSPROFILE": str(home / "ProgramData"),
        "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp),
        "DISABLE_TELEMETRY": "1", "NO_COLOR": "1", "CI": "1",
        "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_CEILING_DIRECTORIES": str(q.parent),   # si tu carpeta personal es un repo de git, que no lea su configuración
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": vacio, "GIT_CONFIG_SYSTEM": vacio,
    }


def preparar(q):
    for d in ("home/AppData/Roaming", "home/AppData/Local", "home/ProgramData", "tmp", "work"):
        (Path(q) / d).mkdir(parents=True, exist_ok=True)
    (Path(q) / "home" / "git-sin-configuracion").write_bytes(b"")


def correr(q, node, git, cmd, cwd=None, **kw):
    return subprocess.run([str(c) for c in cmd], env=entorno(q, node, git), cwd=str(cwd or Path(q) / "work"), stdin=subprocess.DEVNULL, **kw)


def faltas(visto, esperado):
    """Nombres (nunca valores) de lo que el programa aislado ve distinto de lo esperado."""
    igual = lambda a, b: os.path.normcase(str(a)) == os.path.normcase(str(b))
    real = {k.upper(): v for k, v in (visto.get("env") or {}).items()}
    quiero = {k.upper(): v for k, v in esperado.items()}
    mal = ["sobra " + k for k in real if k not in quiero]
    mal += ["{} no quedó apuntando a la cuarentena".format(k) for k, v in quiero.items() if not igual(real.get(k), v)]
    if not igual(visto.get("home"), quiero["USERPROFILE"]):
        mal.append("la carpeta personal")
    if not igual(visto.get("tmp"), quiero["TEMP"]):
        mal.append("la carpeta de temporales")
    return sorted(mal)


def comprobar(q, node, git):
    """Lista de problemas; vacía = el aislamiento está completo. Ante cualquier duda, hay problema."""
    try:
        preparar(q)
        r = correr(q, node, git, [node, "-e", SONDA], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        mal = faltas(json.loads(r.stdout), entorno(q, node, git)) if r.returncode == 0 else ["node no arranca aislado"]
        g = correr(q, node, git, [git, "config", "--list"], capture_output=True, encoding="utf-8", errors="replace", timeout=60)
        if g.returncode != 0 or g.stdout.strip():
            mal.append("git ve una configuración de afuera")
        return mal
    except Exception as e:   # falla cerrado
        return ["no se pudo comprobar ({})".format(type(e).__name__)]


def es_enlace(ruta):
    """Enlace simbólico o junction de Windows. Una que no se puede mirar cuenta como enlace."""
    try:
        s = os.lstat(str(ruta))
    except OSError:
        return True
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_reparse_tag", 0) & NOMBRE_SUSTITUTO)


def anotar(q, enlaces):
    """Mismo formato que cuarentena-skills.sh: una línea JSON por enlace."""
    with open(str(Path(q) / "enlaces.txt"), "a", encoding="utf-8") as f:
        for ruta, destino in enlaces:
            f.write(json.dumps({"ruta": ruta, "destino": destino}, ensure_ascii=True) + "\n")


def destino_de(ruta):
    try:
        return os.readlink(str(ruta))
    except (OSError, ValueError):
        return "?"


def copiar(fuente, q):
    fuente, src, enlaces = Path(fuente), Path(q) / "src", []
    if es_enlace(fuente) or not fuente.is_dir():
        raise ValueError("la fuente tiene que ser una carpeta real, no un enlace")
    pendientes = [(fuente, src)]
    while pendientes:
        de, a = pendientes.pop()
        a.mkdir(parents=True)
        for n in sorted(os.listdir(str(de))):
            p = de / n
            if es_enlace(p):
                enlaces.append((p.relative_to(fuente).as_posix(), destino_de(p)))
            elif p.is_dir():
                if n.lower() != ".git":
                    pendientes.append((p, a / n))
            else:
                shutil.copyfile(str(p), str(a / n))
    anotar(q, enlaces)


def sacar_enlaces(q, node, git):
    """Con core.symlinks=false un enlace del repo llega como un texto con la ruta: se reconoce por su modo (120000) y se saca."""
    src, enlaces = Path(q) / "src", []
    r = correr(q, node, git, [git, "-C", src, "ls-files", "-s", "-z"], capture_output=True, timeout=300, check=True)
    for linea in r.stdout.split(b"\0"):
        if not linea.startswith(b"120000 "):
            continue
        ruta = linea.split(b"\t", 1)[1].decode("utf-8", "replace")
        p = src / ruta
        destino = "?"
        if not es_enlace(p) and p.is_file():
            destino = p.read_bytes()[:500].decode("utf-8", "replace")
        if os.path.lexists(str(p)):
            os.unlink(str(p))
        enlaces.append((ruta, destino))
    for d, dirs, files in os.walk(str(src)):   # por si algo llegó igual como enlace de verdad
        for n in list(dirs) + files:
            p = Path(d) / n
            if es_enlace(p):
                enlaces.append((p.relative_to(src).as_posix(), destino_de(p)))
                os.unlink(str(p))   # en Windows también saca la junction, sin tocar lo que hay del otro lado
                if n in dirs:
                    dirs.remove(n)
    anotar(q, enlaces)


LARGO_MAXIMO = 240   # Windows corta en 260: más allá, Python dice «no existe» sin dar error y el archivo no saldría en el informe
RESERVADO = re.compile(r"(con|prn|aux|nul|conin\$|conout\$|com[\d¹²³]|lpt[\d¹²³])(\..*)?", re.IGNORECASE)


def no_se_ven(raiz, recorrer=None):
    """Lo que hay en la carpeta que un revisor podría no ver o ver distinto. Vacía = se ve todo."""
    raiz, mal = str(raiz), []
    pendientes = [raiz]
    while pendientes:
        actual = pendientes.pop()
        with os.scandir(recorrer(actual) if recorrer else actual) as hijos:
            for h in hijos:
                ruta = actual + os.sep + h.name
                modo = os.lstat(recorrer(ruta) if recorrer else ruta).st_mode
                if len(ruta) >= LARGO_MAXIMO:
                    mal.append("una ruta demasiado larga")
                if RESERVADO.fullmatch(h.name) or h.name[-1] in ". " or ":" in h.name:
                    mal.append("un nombre que Windows no abre bien")
                if stat.S_ISDIR(modo) and not es_enlace(recorrer(ruta) if recorrer else ruta):
                    pendientes.append(ruta)
                elif not stat.S_ISREG(modo):
                    mal.append("algo que no es archivo ni carpeta")
    return sorted(set(mal))


def sin_tope(ruta):
    """La misma ruta (completa), escrita de la forma en que Windows no aplica el tope de 260 ni «corrige» los nombres raros.
    Sin os.path.abspath: esa función saca el punto final y cambia «aux», que es justo lo que hay que ver."""
    return "\\\\?\\" + str(ruta).replace("/", "\\")


def main(a):
    orden, a = a[0], a[1:]
    fuente = a.pop(0) if orden == "copiar" else None
    q, node, git = a[:3]
    if orden == "comprobar":
        mal = comprobar(q, node, git)
        if mal:
            print("Falta: el aislamiento no quedó completo ({}) ✗ No bajé nada.".format("; ".join(mal[:5])))
        return 1 if mal else 0
    if orden == "copiar":
        copiar(fuente, q)
        return 0
    if orden == "enlaces":
        sacar_enlaces(q, node, git)
        return 0
    if orden == "revisar":
        raiz = os.path.abspath(str(Path(q) / "work"))
        mal = no_se_ven(raiz, sin_tope if os.name == "nt" else None)
        if mal:
            print("La skill trae {} y los revisores podrían no verlo: no sigo ✗".format(" y ".join(mal)))
        return 1 if mal else 0
    if orden in ("git", "node"):
        return correr(q, node, git, [git if orden == "git" else node] + a[3:]).returncode
    raise SystemExit(__doc__)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print("{} ✗".format(e if isinstance(e, ValueError) else type(e).__name__), file=sys.stderr)
        sys.exit(1)
