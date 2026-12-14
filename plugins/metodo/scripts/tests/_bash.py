"""El bash con el que corren las pruebas de los scripts y hooks de bash.

En Mac y Linux es «bash». En Windows NO sirve el «bash» del PATH (es el de WSL, que sin distribuciones no corre nada):
se usa el de Git for Windows, que es el que usa Claude Code para los hooks. Si no está, BASH queda en None y las
pruebas que lo necesitan se saltean diciendo por qué (paridad Windows, metodo 0.86.x).
"""
import os
import shutil
from pathlib import Path

SIN_BASH = "no se encontró el bash de Git for Windows"


def _bash_de_git():
    if os.name != "nt":
        return "bash"
    git = shutil.which("git")
    if not git:
        return None
    raiz = Path(git).resolve().parent.parent   # …\Git\cmd\git.exe → …\Git
    for c in (raiz / "bin" / "bash.exe", raiz / "usr" / "bin" / "bash.exe"):
        if c.exists():
            return str(c)
    return None


BASH = _bash_de_git()


def ruta_bash(p):
    """D:\\a\\b → /d/a/b en Windows (el PATH de bash se separa con «:» y no entiende «D:»); en Mac y Linux, igual."""
    p = str(p)
    if os.name == "nt" and len(p) > 1 and p[1] == ":":
        p = "/" + p[0].lower() + p[2:].replace("\\", "/")
    return p


# PATH mínimo para correr un script de bash: en Windows, las herramientas de Git for Windows (git está en /mingw64/bin)
PATH_SISTEMA = "/mingw64/bin:/usr/bin:/bin" if os.name == "nt" else "/usr/bin:/bin"


def escribir_ejecutable(ruta, texto):
    """Script con fin de línea LF (en Windows, write_text pondría \\r\\n y «#!/bin/bash\\r» no arranca)."""
    # Nunca se escribe A TRAVÉS de un enlace: un programa falso escrito sobre un enlace al Python real lo pisó
    # (2026-12-14, /opt/anaconda3/bin/python3.12 quedó en «exit 9»). Si hay un enlace, se borra el enlace (no lo
    # apuntado) y el archivo se crea nuevo con O_EXCL: si aparece otro en el medio, falla en vez de pisar.
    ruta = Path(ruta)
    # y solo dentro de la carpeta temporal: nunca borra ni reemplaza algo del sistema
    import tempfile
    base = Path(tempfile.gettempdir()).resolve()
    padre = ruta.parent.resolve()
    if padre != base and base not in padre.parents:
        raise ValueError("fuera de la carpeta temporal: %s" % ruta)
    if ruta.is_symlink() or ruta.exists():
        if ruta.is_dir() and not ruta.is_symlink():
            raise IsADirectoryError(str(ruta))
        ruta.unlink()
    banderas = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(str(ruta), banderas, 0o755)
    with os.fdopen(fd, "wb") as f:
        f.write(texto.encode("utf-8"))
        if hasattr(os, "fchmod"):
            os.fchmod(f.fileno(), 0o755)


def python3_de_prueba(carpeta):
    """En Windows no hay «python3»: deja en `carpeta` uno que llama al Python que corre las pruebas."""
    if os.name == "nt":
        import sys
        escribir_ejecutable(Path(carpeta) / "python3", '#!/bin/sh\nexec "%s" "$@"\n' % ruta_bash(sys.executable))
