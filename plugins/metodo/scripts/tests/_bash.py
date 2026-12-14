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
    ruta = Path(ruta)
    ruta.write_bytes(texto.encode("utf-8"))
    ruta.chmod(0o755)


def python3_de_prueba(carpeta):
    """En Windows no hay «python3»: deja en `carpeta` uno que llama al Python que corre las pruebas."""
    if os.name == "nt":
        import sys
        escribir_ejecutable(Path(carpeta) / "python3", '#!/bin/sh\nexec "%s" "$@"\n' % ruta_bash(sys.executable))
