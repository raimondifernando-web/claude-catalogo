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
