#!/usr/bin/env python3
"""skills-cli-tranca — hook PreToolUse(Bash) (regla 19 del método).
Frena `npx skills add|update|check|remove|...` (el instalador de Vercel) contra tu carpeta de skills: lo que se trae de afuera entra por
la cuarentena (cuarentena-skills.sh), no por el instalador directo. `find`, `list`, `--help` y `--version` pasan (no instalan nada).
Disparador: A (hook PreToolUse sobre Bash; lo registra solo el plugin, o el instalador de quien mantiene el ecosistema).
Falla conocida: también frena el texto de un comando que nombre esa instrucción (por ejemplo un mensaje de commit); se rodea escribiéndolo
distinto o pasando el mensaje por archivo. No ve un alias ni un script que llame al instalador por dentro: es un cinturón, no un sandbox.
Salida: código 2 + mensaje por stderr = bloquear (convención de hooks de Claude Code)."""
import json, re, sys
# Windows: la consola usa cp1252 y los acentos / ⛔ hacían caer el script (UnicodeEncodeError); se fuerza UTF-8 en entrada y salida.
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

INSTALA = re.compile(r"(?:^|[\s;&|(`])(?:npx|pnpx|bunx|pnpm dlx|yarn dlx)\s+(?:-y\s+|--yes\s+)?skills(?:@[\w.\-]+)?\s+(add|a|install|i|update|upgrade|check|remove|rm|r|experimental_install|experimental_sync)\b"
                     r"|(?:^|[\s;&|(`])skills\s+(add|install|update|upgrade|remove|experimental_install|experimental_sync)\b"
                     r"|add-skill\s+\S")
try:
    cmd = (json.loads((sys.stdin.buffer.read().decode("utf-8", "replace") if hasattr(sys.stdin, "buffer") else sys.stdin.read())).get("tool_input") or {}).get("command", "")
except Exception:
    sys.exit(0)
# F7: se exime solo el tramo que ES el programa de cuarentena (primera palabra), no cualquier comando que nombre «cuarentena-skills» en un comentario o argumento
ES_CUARENTENA = re.compile(r"^\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:(?:bash|sh|zsh)\s+)?(?:\S*/)?cuarentena-skills(?:\.sh)?(?=\s|$)")


# L-2 (2.ª revisión): un tramo que trae otro comando adentro ($(…), `…`, <(…), >(…)) no se exime aunque empiece por la cuarentena.
OTRO_COMANDO_ADENTRO = re.compile(r"\$\(|`|<\(|>\(")


def instala_sin_cuarentena(texto):
    return any(INSTALA.search(tramo) and not (ES_CUARENTENA.match(tramo) and not OTRO_COMANDO_ADENTRO.search(tramo))
               for tramo in re.split(r"[;&|\n]", texto))


if instala_sin_cuarentena(cmd):
    sys.stderr.write("BLOQUEADO (skills-cli-tranca): el instalador `skills` no se usa contra tu carpeta de skills. "
                     "Para traer una skill de afuera: /metodo:buscar-skill-externa (cuarentena + auditoría), y recién con tu OK se copia. "
                     "Buscar sí se puede: `skills-buscar` o `npx skills find`.\n")
    sys.exit(2)
sys.exit(0)
