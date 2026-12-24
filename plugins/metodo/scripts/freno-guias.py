#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freno-guias — ninguna sesión de Claude puede prender la vigilancia de guías de modelos: gasta el saldo de la persona.

La vigilancia (guias_modelo.py) viene apagada. La prende solo la persona, en su terminal, viendo el costo. Este freno corta los
caminos por los que una sesión podría prenderla sola:
  - correr `guias_modelo.py --activar` (o llamar desde Python a las funciones que la prenden o gastan), con Bash, PowerShell, una terminal de la app u otro
    conector que ejecute comandos;
  - escribir, copiar o editar a mano el archivo que la deja prendida (metodo/guias-modelo.json) o el que lleva la cuenta de lo
    gastado (guias-modelo-estado.json).
Deja pasar todo lo demás: leerlos, buscarlos, `--lista`, `--ensayo`, `--apagar` y borrar el archivo (eso la apaga).

Es una de tres trabas. Las otras dos viven en guias_modelo.py: no se prende desde adentro de una sesión, y sin la aceptación del
costo de hoy no gasta aunque la llamen desde otro programa con su configuración de siempre. Es guardarraíl, no muro: un comando disfrazado a propósito, o un programa escrito en
un archivo y corrido después, puede pasar.

Disparador: automático (hook PreToolUse del plugin metodo, hooks/hooks.json). Prueba: scripts/tests/test_freno_guias.py.
No tiene interruptor a propósito: si se pudiera apagar con una variable, la sesión también podría.
Si algo falla adentro, deja pasar (nunca traba una sesión). Solo lee el JSON del hook. Sin red.
"""
import json
import re
import sys

PROGRAMA = re.compile(r"guias[_-]modelo", re.I)
ACTIVA = re.compile(r"--activ|\bactivar\b|archivo_activado|lo_que_acepta|cfg_metodo|\bcorrer\s*\(|\bprocesar\s*\(", re.I)
A_INTERPRETE = re.compile(r"\|\s*(?:(?:sudo|env|command|exec|nohup)\s+)*(?:\S*/)?(?:ba|z|da|k|fi)?sh\b|\|\s*(?:\S*/)?(?:python[\d.]*|py|node|osascript|pwsh|powershell|xargs|iex|invoke-expression|at|batch)\b", re.I)
ARCHIVO = re.compile(r"guias-modelo(?:-estado)?\.json", re.I)
SEPARADORES = re.compile(r"&&|\|\||[;|\n]|\$\(|`")
# Programas que solo miran. Con una redirección a un archivo (>) dejan de ser inocentes.
MIRAN = {"cat", "head", "tail", "less", "more", "grep", "egrep", "rg", "ls", "wc", "stat", "file", "diff", "git", "gh", "echo", "printf", "jq",
         "test", "[", "[[", "cd", "select-string", "get-content", "get-childitem", "test-path"}
BORRAN = {"rm", "unlink", "del", "remove-item", "trash"}
ESCAPE = re.compile(r"(?:\d|&)?>{1,2}\s*(?:&\d|/dev/null|\$null)")
CLAVES_COMANDO = ("command", "cmd", "input", "script", "code", "args", "arguments", "argv")
TECLEA = re.compile(r"terminal|process|repl|osascript|type|computer", re.I)     # ahí «text» es algo que se ejecuta; en un mensaje, no
CLAVES_RUTA = ("file_path", "path", "destination", "notebook_path", "filename")

MOTIVO = ("Frené esto: prende la vigilancia de guías de modelos, que gasta el saldo de la persona (hasta US$0,50 por guía, 6 guías cada "
          "30 días). Solo la prende ella, viendo el costo. No busques otra forma: decile para qué sirve y cuánto cuesta y, si quiere, pasale "
          "el comando para que lo corra en la app Terminal: python3 <carpeta del plugin metodo>/scripts/guias_modelo.py --activar")


def _primero(tramo):
    pal = tramo.strip().lstrip("({ ").split()
    while pal and (re.match(r"^\w+=", pal[0]) or pal[0] in ("sudo", "command", "time", "then", "do", "else", "if", "elif", "while", "until", "!")):
        pal = pal[1:]
    return re.sub(r"\.exe$", "", re.split(r"[\\/]", pal[0].strip("\"'"))[-1].lower()) if pal else ""


def comando_prende(comando):
    """True si el comando podría prenderla. Se mira por tramos: uno que solo lee o borra no cuenta."""
    comando = re.sub(r"\\\r?\n", " ", comando or "")
    # Las comillas y barras metidas en el medio (guias_mo""delo) no cambian lo que corre: se comparan sin ellas.
    entero = re.sub(r"[\"'\\]", "", comando)
    toca_archivo, prende = ARCHIVO.search(entero), PROGRAMA.search(entero) and ACTIVA.search(entero)
    if not (toca_archivo or prende):
        return False
    alimenta = A_INTERPRETE.search(entero)
    for tramo in SEPARADORES.split(comando):
        limpio = re.sub(r"[\"'\\]", "", tramo)
        if not (ARCHIVO.search(limpio) or (prende and (PROGRAMA.search(limpio) or ACTIVA.search(limpio)))):
            continue
        quien, escribe = _primero(tramo), ">" in ESCAPE.sub("", tramo)
        if quien in BORRAN or (quien in MIRAN and not escribe and not (alimenta and quien in ("echo", "printf"))):
            continue
        if quien in ("sed", "awk", "find") and not escribe and not re.search(r"\s-i|-exec|-delete|inplace", tramo):
            continue
        return True
    return False


def _texto(v):
    return v if isinstance(v, str) else " ".join(_texto(x) for x in v) if isinstance(v, (list, tuple)) else ""


def frena(herramienta, entrada):
    if not isinstance(entrada, dict):
        return False
    if herramienta in ("Read", "Grep", "Glob") or re.search(r"^(?:read|list|get|search|view|find)_|_search$", herramienta.split("__")[-1]):
        return False
    for k in CLAVES_RUTA:
        if isinstance(entrada.get(k), str) and ARCHIVO.search(entrada[k]):
            return True
    if herramienta in ("Write", "Edit", "MultiEdit", "NotebookEdit") or re.search(r"write_file|edit_block|create_file", herramienta):
        return False        # el contenido no se mira: editar el programa o su documentación es trabajo normal
    claves = CLAVES_COMANDO + (("text",) if TECLEA.search(herramienta) else ())
    return comando_prende(" ".join(filter(None, (_texto(entrada.get(k)) for k in claves))))


def main():
    crudo = sys.stdin.buffer.read().decode("utf-8", "replace")
    datos = json.loads(crudo or "{}")
    if frena(datos.get("tool_name") or "", datos.get("tool_input")):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": MOTIVO}}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)      # un fallo del freno nunca traba la sesión
