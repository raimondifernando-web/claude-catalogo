#!/usr/bin/env python3
"""Busca claves y contraseñas escritas alguna vez en el historial de git, SIN imprimir nunca el valor completo.

Solo lee (corre `git log -p` y `git grep`); no modifica el repo ni la carpeta. Cada hallazgo muestra commit, fecha,
archivo, línea, tipo, el valor enmascarado (4 primeros caracteres + largo) y si el valor sigue en el commit actual.

Uso:  python3 claves-en-historial.py [carpeta]   (por defecto la carpeta actual)
Salida: una línea por hallazgo + un resumen. Sale 0 si pudo mirar todo; 2 si no es un repo de git o si la revisión
quedó INCOMPLETA (git falló, la copia es parcial o se llegó al tope de commits). Busca formatos conocidos: «0» no prueba que no haya.
"""
import hashlib
import os
import re
import subprocess
import sys

for _salida in (sys.stdout, sys.stderr):   # Windows: la consola y los pipes usan cp1252
    try:
        _salida.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

MAX_COMMITS = 2000      # tope para repos enormes; el resumen avisa si se alcanzó
MAX_HALLAZGOS = 60      # tope de líneas de salida

PATRONES = [
    ("clave-aws", re.compile(r"\b(AKIA[0-9A-Z]{16})\b")),
    ("clave-privada", re.compile(r"(-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----)")),
    ("token-github", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,})\b")),
    ("token-slack", re.compile(r"\b(xox[baprs]-[A-Za-z0-9-]{10,})\b")),
    ("clave-stripe-o-similar", re.compile(r"\b(sk_(?:live|test)_[A-Za-z0-9_]{10,}|sk-[A-Za-z0-9]{20,})\b")),
    ("clave-google", re.compile(r"\b(AIza[0-9A-Za-z_\-]{35})\b")),
    ("asignacion-secreta", re.compile(
        r"""(?i)\b[\w.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|contrase\w+|clave)[\w.-]*\s*[:=]\s*['"]([^'"\s]{8,})['"]""")),
]


def enmascarar(valor):
    return f"{valor[:4]}… ({len(valor)} caracteres)"


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)


def nombre_de(encabezado):
    """El archivo de una línea «+++ b/…» de git, o None si el commit lo borró."""
    n = encabezado[4:].rstrip("\t")   # git agrega un tabulador si el nombre tiene espacios
    if n == "/dev/null":
        return None
    if n.startswith('"') and n.endswith('"'):   # comillas, barras o tabuladores en el nombre: git lo pone entre comillas
        n = n[1:-1]
    return n[2:] if n.startswith("b/") else n


def sigue_en_head(cwd, valor):
    """«sí», «no» o «no se sabe» (si git falla). «:/» = todo el repo, aunque se corra desde una subcarpeta."""
    r = subprocess.run(["git", "-C", cwd, "grep", "-q", "-F", "-e", valor, "HEAD", "--", ":/"], capture_output=True)
    return {0: "sí", 1: "no"}.get(r.returncode, "no se sabe")


def main():
    carpeta = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    if git(carpeta, "rev-parse", "--git-dir").returncode != 0:
        print("SIN-HISTORIAL: esta carpeta no es un repositorio de git; no hay historial que revisar.")
        return 2
    # Opciones fijas: lo que la persona tenga en su configuración de git no puede cambiar el formato que se lee acá.
    cmd = ["git", "-c", "core.quotepath=false", "-c", "log.showRoot=true", "-c", "diff.relative=false", "-C", carpeta,
           "log", "--all", "--no-color", "-p", "-U0", "--reverse",
           "--diff-merges=first-parent",   # también lo que se agregó al unir dos ramas
           "--text",                       # también lo que git cree binario (UTF-16 de Windows, atributo -diff)
           "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/",
           f"--max-count={MAX_COMMITS}", "--format=@@C %h %ad", "--date=short"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    commit = fecha = archivo = None
    encabezado = False   # entre «diff --git» y el primer «@@»: solo ahí «+++ » es un nombre y no una línea agregada
    linea = 0
    vistos = {}          # (archivo, huella) -> índice en hallazgos
    hallazgos = []       # dicts
    commits = 0
    for crudo in proc.stdout:
        t = crudo.decode("utf-8", "replace").replace("\0", "").rstrip("\n")   # se corta solo en \n: un \r suelto es parte de la línea; sin \0, UTF-16 se lee
        if t.startswith("@@C "):
            _, commit, fecha = t.split(" ", 2)
            commits += 1
            continue
        if t.startswith("diff --git "):
            encabezado = True
            continue
        if encabezado and t.startswith("+++ "):
            archivo = nombre_de(t)
            continue
        if t.startswith("@@ "):
            encabezado = False
            m = re.search(r"\+(\d+)", t)
            linea = int(m.group(1)) - 1 if m else 0
            continue
        if t.startswith("+") and not encabezado:
            linea += 1
            for tipo, rx in PATRONES:
                for m in rx.finditer(t):
                    valor = m.group(1)
                    huella = hashlib.sha256(valor.encode()).hexdigest()[:12]
                    clave = (archivo, huella)
                    if clave in vistos:
                        hallazgos[vistos[clave]]["veces"] += 1
                        continue
                    vistos[clave] = len(hallazgos)
                    hallazgos.append({"commit": commit, "fecha": fecha, "archivo": archivo, "linea": linea,
                                      "tipo": tipo, "valor": valor, "veces": 1})
    proc.stdout.close()
    falta = []
    if proc.wait() != 0:
        falta.append("git no pudo leer todo (probá «git fsck»)")
    if git(carpeta, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        falta.append("esta copia no trae todo el historial (corré «git fetch --unshallow»)")
    if commits >= MAX_COMMITS:
        falta.append(f"se llegó al tope de {MAX_COMMITS} commits y lo más viejo no se miró")
    mostrados = 0
    for h in hallazgos:
        if mostrados >= MAX_HALLAZGOS:
            break
        sigue = sigue_en_head(carpeta, h["valor"])
        extra = f" (también en {h['veces'] - 1} commit(s) posteriores)" if h["veces"] > 1 else ""
        print(f"HALLAZGO commit={h['commit']} fecha={h['fecha']} archivo={h['archivo']} línea={h['linea']} "
              f"tipo={h['tipo']} valor={enmascarar(h['valor'])} sigue_en_el_commit_actual={sigue}{extra}")
        mostrados += 1
    if falta:
        print(f"INCOMPLETO: {'; '.join(falta)}. {len(hallazgos)} valor(es) con forma de clave en {commits} commit(s) revisados: "
              "NO quiere decir que no haya más.")
        return 2
    resto = f" · {len(hallazgos) - mostrados} más sin mostrar" if len(hallazgos) > mostrados else ""
    print(f"RESUMEN: {len(hallazgos)} valor(es) con forma de clave en {commits} commit(s) revisados{resto}. "
          "Se buscan formatos conocidos. Valores enmascarados; una clave que alguna vez estuvo en el historial hay que rotarla aunque ya no esté en el código.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
