#!/usr/bin/env python3
"""registro_no_entrena.py — que el registro de IA con «no entrenar» exista, vacío y explicado.

Disparador: encadenado — lo llama reglas.py (hook SessionStart del paquete `metodo`) al abrir cada sesión.

La regla 18 manda lo sensible y los datos de personas solo a una IA anotada en <config de Claude>/metodo/no-entrena.txt.
Si ese archivo falta, se crea con la explicación y SIN ninguna IA: anotar una es una decisión de la persona y ningún
programa la toma. Si ya existe, no se toca nunca. No escribe a través de enlaces. Solo biblioteca estándar.
"""
import os
from pathlib import Path

NOMBRE = "no-entrena.txt"
TEXTO = """\
# Registro de IA con «no entrenar» (regla 18 del método)
#
# Para qué sirve: lo sensible por contrato y los datos de personas o clientes solo van a una IA anotada acá.
# Mientras esté vacío, esos datos no se mandan a ninguna IA de afuera por los programas del método.
#
# Quién anota: vos, después de comprobar en tu cuenta o en tu contrato que esa IA no entrena con lo que le mandás.
# Ningún programa ni sesión de Claude agrega una IA por su cuenta.
#
# Cómo: una línea por IA, sin el # de adelante, con este formato:
#   nombre de la IA | AAAA-MM-DD | cómo lo comprobaste
# Sacar una IA: borrá su línea.
"""


def asegurar(base) -> str:
    """Crea el registro vacío si falta. Devuelve una línea para mostrar, o '' si no hizo nada."""
    carpeta = Path(base) / "metodo"
    destino = carpeta / NOMBRE
    try:
        if carpeta.is_symlink() or os.path.lexists(str(destino)):
            return ""
        carpeta.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(destino), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # O_EXCL: nunca pisa ni sigue un enlace
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(TEXTO)
    except OSError:
        return ""
    return ("Registro de IA con «no entrenar» creado, vacío, en {}: lo completás vos si mandás datos de clientes a otra IA "
            "(regla 18) ✓").format(destino)
