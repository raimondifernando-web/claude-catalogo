#!/usr/bin/env python3
"""bloquear-secretos.py — freno PreToolUse de Bash, Read y Grep, y PreSkillShellCommand (lo que una skill ejecuta al cargarse): frena lo que MUESTRA el valor de un secreto
(contraseña, llave, token) en pantalla, donde quedaría guardado en el historial de la sesión, y los comandos que
MANDAN un archivo de secretos a otra máquina (curl -d @.env).

Contrato del hook: stdin = JSON {tool_name, tool_input, cwd}; exit 0 = deja pasar; exit 2 + stderr = frena.
Ante cualquier error NO frena (exit 0): nunca rompe nada; en PreSkillShellCommand (lo que una skill corre al cargarse) sí frena (exit 2). Es un guardarraíl, no un muro: el muro son las reglas
`deny` de permisos y el sandbox (docs oficiales de permisos y sandbox; un paquete no puede traer reglas `deny`).

Read: frena si `file_path` (o el archivo al que apunta, si es un enlace) es un archivo de secretos. Grep: solo en
modo «content» (el único que muestra líneas) sobre un archivo o un glob de secretos; «files_with_matches» y «count»
pasan, igual que `grep -l` y `grep -c` en Bash.

Cómo decide: parte el comando en comandos simples (respetando comillas, sin mirar comentarios) y mira, para cada
uno, el programa que corre y sus argumentos. Frena solo si un programa que IMPRIME contenido (cat, sed, awk, jq,
grep sin contar, python que abre el archivo…) recibe un archivo de secretos (.env, llaves, .npmrc…), si se imprime
una variable que parece secreta (SECRET, TOKEN, KEY…), o si se vuelca todo el entorno. Mencionar ".env" o
process.env.X en un texto o en un programa que no lo imprime NO frena. El cuerpo de un heredoc se mira solo si lo
recibe una shell (bash <<X) o un intérprete (python - <<X); si lo recibe cat o un archivo, es texto.

Write / Edit / MultiEdit: NO bloquean. Si el archivo es de secretos (no una plantilla .example) y lo que se va a
escribir tiene forma de clave REAL (prefijos conocidos como ghp_, sk-, AKIA…, bloques de llave privada, o una variable
que parece secreta con un valor largo y variado), el freno PREGUNTA (permissionDecision «ask»): la persona decide en
el momento. Valores vacíos, de relleno (changeme, your_key, <token>, ${VAR}) o locales pasan. El valor nunca aparece
en el mensaje: solo el nombre de la variable y el número de línea.

Almacenes de claves de la persona (2026-12-04): las mismas rutas que el `deny` recomendado de lectura y edición
(~/.ssh, ~/.aws, ~/.config/gh*, ~/.kube, ~/.config/gcloud, ~/.notebooklm, ~/Library/Keychains, ~/.claude.json y sus
copias, ~/.claude/backups…). La doc oficial de permisos dice que el `deny` alcanza a Bash solo en los comandos que
Claude Code puede analizar: por eso acá se frenan también por su cuenta, y más fuerte que un .env del proyecto:
guardarlas en una variable (`x=$(cat ~/.ssh/…)`), copiarlas, empaquetarlas, pasárselas a un programa, buscar adentro
con grep -r o find, pararse adentro (`cd ~/.ssh && …`), buscar con grep -r en toda la carpeta personal, o nombrarlas
escondidas en base64 (`base64 -d`).

Límites conocidos (no se cubren): escribir el archivo con redirecciones de Bash (echo X=… > archivo), buscar con grep -r
o la herramienta Grep sobre una carpeta del proyecto sin nombrar el .env, ssh a otra máquina, una copia de un .env con
otro nombre, rutas armadas dentro de un programa (`'.s'+'sh'` en python) o con variables que vienen de otro comando,
un script escrito antes y corrido después (eso solo lo cubre el `deny`), buscar con grep -r dentro de ~/.claude (se
deja a propósito: es trabajo de todos los días; sus copias de ~/.claude.json las cuida el `deny`), y
en Windows, lo que corre fuera de la herramienta PowerShell o de Bash (un .bat ya escrito, un programa con interfaz).
"""
import base64
import binascii
import glob
import itertools
import json
import os
import posixpath
import re
import sys

# Windows: la consola usa cp1252 y los ✓/✗ y acentos hacían caer el script; se fuerza UTF-8 en entrada y salida.
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

I = re.IGNORECASE
SECRETISH = (r"(?:SECRET|TOKEN|PASSWORD|PASSWD|API_?KEY|APIKEY|CREDENTIAL|PRIVATE_?KEY|CLIENT_SECRET|ACCESS_KEY"
             r"|AUTH_?TOKEN|BEARER|[A-Z0-9]_KEY\b|\bPASS\b|_PASS\b|_PWD\b)")
SUFIJO_NO_SECRETO = re.compile(r"_(?:FILE|PATH|DIR|NAME|URL|ID|LEN|COUNT)$", I)
LECTORES = {"cat", "bat", "less", "more", "head", "tail", "nl", "tac", "xxd", "od", "strings", "view", "fold", "pr",
            "fmt", "awk", "gawk", "sed", "jq", "yq", "sort", "uniq", "cut", "paste", "column", "expand", "unexpand",
            "rev", "tr", "dd", "xargs", "base64", "hexdump", "diff", "comm", "join", "tee"}
GREPS = {"grep", "egrep", "fgrep", "rg", "ag", "ack", "zgrep"}
INTERPRETES = {"python", "python2", "python3", "ruby", "perl", "node", "deno", "bun", "php"}
SHELLS = {"bash", "sh", "zsh", "dash"}
ECHOS = {"echo", "printf", "print"}
ENVOLTURAS = {"sudo", "command", "builtin", "time", "nohup", "nice", "exec", "stdbuf", "env", "timeout", "xcrun"}
PALABRAS = {"then", "do", "else", "elif", "if", "while", "until", "fi", "!", "{", "}", "case", "esac", "function"}
SUMIDEROS = {"wc", "sha1sum", "sha256sum", "sha512sum", "shasum", "md5", "md5sum", "cksum"}
SUBIDAS = {"curl", "wget", "http", "https", "xh"}  # programas que pueden mandar un archivo a otra máquina
# $( … ) cuya salida se guarda (VAR=$(…), export VAR=$(…)) o se carga (export $(…), eval "$(…)", source <(…)): no se muestra
SIN_SALIDA = re.compile(r"^\s*(?:(?:export|declare|local|readonly|typeset)\s+(?:-\w+\s+)*)?[A-Za-z_]\w*=[\"']?$"
                        r"|^\s*(?:export|eval|source|\.)\s+[\"']?<?$")
SIN_VALOR = r"(?:example|sample|template|dist|defaults?|md)"
LOGIN_STDIN = ("--with-token", "--password-stdin")
DESTINOS_PANTALLA = ("/dev/stderr", "/dev/stdout", "/dev/tty", "/dev/fd/1", "/dev/fd/2")


# Almacenes de claves de la persona: las mismas rutas que el `deny` de Read/Edit recomendado (receta arneses, A1).
_ALMACENES = (r"\.ssh|\.aws|\.kube|\.notebooklm|\.config/gh(?:-[\w.]+)?|\.config/gcloud|Library/Keychains|\.claude/backups"
              r"|\.gnupg")
_ARCHIVOS_ALMACEN = (r"\.claude\.json(?:\.backup[^/]*)?|\.claude/\.credentials\.json|\.config/git/credentials"
                     r"|\.git-credentials|\.netrc|\.npmrc|\.pypirc|\.modal\.toml|\.docker/config\.json")
RUTA_PROTEGIDA = re.compile(r"(?:^|[/=@])(?:(?:" + _ALMACENES + r")(?:/.*)?|(?:" + _ARCHIVOS_ALMACEN + r"))/?$", I)
# lo mismo, dentro de un texto libre (programas de una línea, textos decodificados de base64)
MENCION_PROTEGIDA = re.compile(r"""(?:^|[\s'"=:@/~(,`])(?:""" + _ALMACENES + "|" + _ARCHIVOS_ALMACEN
                               + r""")(?=$|[/\s'"),;`\]])""", I)
# carpetas de la persona donde vive cada almacén (para saber si una búsqueda recursiva o un find los alcanza).
# ~/.claude queda afuera a propósito: buscar ahí es trabajo de todos los días; sus copias de ~/.claude.json
# (~/.claude/backups) las cuida la regla `deny` y este freno cuando se las nombra.
ALMACENES_EN_CASA = (".ssh", ".aws", ".kube", ".notebooklm", ".config/gh", ".config/gh-claude", ".config/gcloud",
                     ".config/git/credentials", "Library/Keychains", ".gnupg", ".docker/config.json", ".claude.json",
                     ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".modal.toml")
CASA = os.path.expanduser("~").replace("\\", "/")
COPIADORES = {"cp", "mv", "ln", "rsync", "scp", "sftp", "install", "ditto", "tar", "zip", "7z", "7za", "cpio", "gzip",
              "gunzip", "bzip2", "xz", "zstd", "openssl", "gpg", "pbcopy", "split", "zcat"}
FIND_EJECUTA = re.compile(r"^-(?:exec|execdir|ok|okdir|fprint0?|fprintf|fls)$")
# programas que leen un archivo aunque no estén en LECTORES (solo cuentan para los almacenes de claves)
LECTORES_ALMACEN = {"sqlite3", "plutil", "iconv", "vi", "vim", "nvim", "view", "nano", "ed", "ex", "emacs", "mapfile",
                    "readarray", "read", "source", ".", "zcat"}
# opciones cuyo valor es una llave que el programa USA (no la muestra): scp -i, rsync -e "ssh -i …", gpg --homedir
# por programa: en cp, mv, ln, rsync o zip, `-i`/`-e` no llevan valor (pedir confirmación, cifrar), así que no se saltean
OPCIONES_DE_USO = {"scp": {"-i", "-F", "-o", "-S"}, "sftp": {"-i", "-F", "-o", "-S"},
                   "rsync": {"-e", "--rsh"}, "gpg": {"--homedir"}}
OPCIONES_DE_USO_PEGADAS = {"scp": r"^-[iFS]\S|^-oIdentity|^IdentityFile=", "sftp": r"^-[iFS]\S|^-oIdentity|^IdentityFile=",
                           "rsync": r"^--rsh=", "gpg": r"^--homedir="}
# con topes ({0,300}): sin ellos, un comando larguísimo tardaba de más y el freno, al pasarse de tiempo, dejaba pasar
B64_DECODIFICA = re.compile(r"\bbase64\b[^|;&\n]{0,300}?\s(?:-[A-Za-z]*[dD][A-Za-z]*|--decode)\b|b64decode|\batob\s*\("
                            r"|['\"]base64['\"]|\bopenssl\s+(?:base64|enc)\b[^|;&\n]{0,300}?\s-d\b|decode64", I)


def _sin_comillas(tok):
    return str(tok).strip("'\"<>").replace("\\", "/")


def es_ruta_protegida(tok):
    """¿el argumento nombra un almacén de claves de la persona (o algo adentro)? ~/.ssh, ~/.aws, ~/.claude.json…"""
    t = _sin_comillas(tok)
    return bool(t) and not t.startswith("-") and bool(RUTA_PROTEGIDA.search(t.rstrip("/") or t))


def menciona_protegida(texto):
    return bool(MENCION_PROTEGIDA.search(str(texto).replace("\\", "/")))


def ruta_completa(tok, cwd=""):
    """La ruta con ~ / $HOME resueltos y, si es relativa, pegada a la carpeta actual (sin tocar el disco)."""
    t = _sin_comillas(tok)
    t = re.sub(r"^(?:~|\$\{HOME\}|\$HOME)(?=/|$)", lambda _m: CASA, t)
    t = _sin_casa_ni_usuario(t)
    if os.name == "nt":
        t = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", t)   # Git Bash: /c/Users/... es C:/Users/...
    else:
        t = re.sub(r"^/{2,}", "/", t)   # en Mac y Linux «//Users» es «/Users» (normpath deja las dos barras)
    if not _es_absoluta(t) and cwd:
        base = ruta_completa(cwd)
        if _es_absoluta(base):
            t = base.rstrip("/") + "/" + t
    if not _es_absoluta(t):
        return t
    unidad, resto = (t[:2], t[2:]) if re.match(r"^[A-Za-z]:", t) else ("", t)   # Windows: C:/Users/…
    return unidad + posixpath.normpath(resto)


def _sin_casa_ni_usuario(t):
    """$HOME y $USER en cualquier lugar de la ruta (/$HOME/..., /Users/$USER/...), no solo al principio."""
    t = re.sub(r"\$\{HOME\}|\$HOME\b", lambda _m: CASA, t)
    return re.sub(r"\$\{USER\}|\$USER\b", lambda _m: os.path.basename(CASA.rstrip("/\\")), t)


def _es_absoluta(t):
    return t.startswith("/") or bool(re.match(r"^[A-Za-z]:/", t))


def contiene_almacen(tok, cwd=""):
    """¿la carpeta es la personal, una de más arriba, o una de la que cuelga un almacén (~/.config, ~/Library…)?
    Buscar ahí con grep -r o abrir lo que encuentra find entra también en los almacenes."""
    ruta = re.sub(r"^[A-Za-z]:", "", ruta_completa(tok, cwd))   # en Windows la casa es C:/Users/<persona>
    if ruta in ("/", "/Users", "/home", "/private", "/private/var"):
        return True
    m = re.match(r"^(/Users/[^/]+|/home/[^/]+|/root|/private/var/root)(/.*)?$", ruta)
    if not m:
        return False
    rel = (m.group(2) or "").strip("/")
    return not rel or any(a == rel or a.startswith(rel + "/") for a in ALMACENES_EN_CASA)


def _variantes(tok, ctx):
    """El argumento como lo vería bash: variables del mismo comando (d=.ssh; cat ~/$d/x), escapes ($'\x2essh'),
    llaves ({a,b}) y comodines (~/.s*h/*, buscados en el disco: solo nombres, nunca contenido)."""
    t = _sin_comillas(tok)
    out = [t]
    for nombre, valor in (ctx or {}).get("vars", {}).items():
        t = re.sub(r"\$\{" + nombre + r"\}|\$" + nombre + r"\b", lambda _m, v=valor: v, t)
    t = _sin_casa_ni_usuario(t)
    crudo = str(tok).strip("'\"")
    if re.search(r"\\x[0-9a-fA-F]{2}|\\[0-7]{3}", crudo):   # se mira el texto crudo: _sin_comillas cambia \ por /
        try:
            out.append(re.sub(r"^\$", "", crudo.encode("latin-1", "ignore").decode("unicode_escape")))
        except (UnicodeDecodeError, ValueError):
            pass
    out.append(t)
    m = re.search(r"\{([^{}]*,[^{}]*)\}", t)
    if m:
        out += [t[:m.start()] + parte + t[m.end():] for parte in m.group(1).split(",")[:20]]
    # En Mac y Linux «//» es lo mismo que «/»: se junta y el comodín se busca igual. Solo en Windows «//» es un
    # disco de red (\\\\servidor\\...) y no se recorre (sería lento y saldría de la máquina).
    win = os.name == "nt"
    if not win:
        out = [re.sub(r"^/{2,}", "/", x) for x in out]
        t = re.sub(r"^/{2,}", "/", t)
    if re.search(r"[*?\[]", t) and len(re.findall(r"[*?\[]", t)) <= 4 and not re.match(r"^(?:/|[A-Za-z]:/|//)[*?\[]", t) \
            and not (win and t.startswith("//")):
        try:   # tope: un comodín amplísimo (/*/*/*) recorrería medio disco y el freno se pasaría de tiempo
            for x in out[:]:
                out += list(itertools.islice(glob.iglob(os.path.expanduser(re.sub(r"^\$\{?HOME\}?", "~", x))), 100))
        except (OSError, ValueError, re.error):
            pass
    return out


def protegida_en(tok, cwd="", ctx=None):
    """¿el argumento nombra un almacén de claves, contando la carpeta actual, variables, escapes, llaves y comodines?"""
    if not tok or str(tok).startswith("-"):
        return False
    for v in _variantes(tok, ctx):
        if es_ruta_protegida(v) or es_ruta_protegida(ruta_completa(v, cwd)):
            return True
    return False


def entradas_redir(toks):
    """Archivos que entran por cualquier redirección de lectura: `< x`, `<x`, `3< x`, `0<x`, `<> x` (no heredocs)."""
    out = []
    for k, t in enumerate(toks):
        m = re.fullmatch(r"\d*<>?(\S*)", t)
        if m and not t.startswith(("<<", "<(")) and "<<" not in t:
            out.append(m.group(1) or (toks[k + 1] if k + 1 < len(toks) else ""))
    return [x for x in out if x]


def textos_base64(cmd):
    """Si el comando decodifica base64, los textos legibles que salen de decodificar cada pedazo con forma de base64."""
    if not B64_DECODIFICA.search(cmd):
        return []
    out = []
    for tok in set(re.findall(r"[A-Za-z0-9+/_-]{6,}={0,2}", cmd)):
        for alt in (tok, tok.replace("-", "+").replace("_", "/")):
            try:
                limpio = alt.rstrip("=")
                dec = base64.b64decode(limpio + "=" * (-len(limpio) % 4), validate=True).decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if dec and all(c.isprintable() or c in "\n\t" for c in dec):
                out.append(dec)
                break
    return out


def es_archivo_secreto(tok):
    """¿el argumento es (la ruta de) un archivo de secretos? Compara el nombre completo, no un pedazo de texto."""
    t = tok.strip("'\"<>")
    if not t or t.startswith("-"):
        return False
    if es_ruta_protegida(t):
        return True
    base = t.rstrip("/").split("/")[-1]
    if re.fullmatch(r"\.env(?:\.[^/]*)?|.*\.env|\.env[*?\[].*", base, I):
        # plantillas sin valores: .env.example, .env.local.example, sample.env, example.env
        return not (re.fullmatch(r"\.env\." + SIN_VALOR, base, I) or re.search(r"\." + SIN_VALOR + r"$", base, I)
                    or re.fullmatch(SIN_VALOR + r"\.env", base, I))
    if re.fullmatch(r"\.modal\.toml|.+\.(?:pem|key|p12|pfx)|id_rsa|id_ed25519|id_ecdsa|\.npmrc|\.netrc|\.pypirc|"
                    r"\.envrc|\.git-credentials|\.?credentials\.json|\.pgpass|\.htpasswd|secrets?\.(?:json|ya?ml|toml|env)",
                    base, I):
        return True
    # almacenes de credenciales conocidos (lista basada en el ejemplo oficial settings-hipaa.json de Anthropic)
    return bool(re.search(r"(?:^|/)gh(?:-claude)?/hosts\.yml$|(?:^|/)\.aws/credentials$|(?:^|/)\.docker/config\.json$"
                          r"|(?:^|/)\.config/git/credentials$|(?:^|/)\.notebooklm/.|(?:^|/)Library/Keychains/."
                          r"|(?:^|/)\.config/gcloud/(?:credentials\.db|access_tokens\.db|"
                          r"application_default_credentials\.json|legacy_credentials/)", t, I))


def es_ruta_secreta(ruta, cwd=""):
    """Read/Grep: ¿la ruta, o el archivo al que apunta si es un enlace, es un archivo de secretos?
    Acepta rutas relativas (se resuelven contra `cwd`) y separadores de Windows."""
    if not isinstance(ruta, str) or not ruta.strip():
        return False
    ruta = ruta.strip().replace("\\", "/")
    if es_archivo_secreto(ruta):
        return True
    try:
        completa = os.path.expanduser(ruta)
        if not os.path.isabs(completa):
            completa = os.path.join(cwd or os.getcwd(), completa)
        real = os.path.realpath(completa).replace("\\", "/")
    except (OSError, ValueError):
        return False
    return es_archivo_secreto(real)


def glob_secreto(patron):
    """Grep: ¿el glob apunta a archivos de secretos? (`.env*`, `**/.env`, `*.pem`, `{.env,.env.local}`…)"""
    if not isinstance(patron, str) or not patron.strip():
        return False
    return any(p and es_archivo_secreto(p) for p in re.split(r"[/{},]", patron.replace("\\", "/")))


def subida_secreta(args):
    """curl/wget/httpie: ¿manda el contenido de un archivo de secretos? (-d @.env, -F f=@.env, -T .env…)"""
    for k, a in enumerate(args):
        if "@" in a and es_archivo_secreto(a.split("@", 1)[1].split(";")[0]):
            return True
        if a in ("-T", "--upload-file", "--post-file", "--body-file") and k + 1 < len(args) \
                and es_archivo_secreto(args[k + 1]):
            return True
        m = re.match(r"^--(?:upload-file|post-file|body-file)=(.+)$", a)
        if m and es_archivo_secreto(m.group(1)):
            return True
    return False


def extraer_heredocs(cmd):
    """→ (texto sin cuerpos de heredoc, lista de cuerpos). Cada `<<X` pasa a `<<__HDn__`. Respeta comillas,
    comentarios, `<<<` y la aritmética `$((1<<B))`."""
    out, cuerpos, pend, q, i, n = [], [], [], "", 0, len(cmd)
    while i < n:
        ch = cmd[i]
        sig = cmd[i + 1] if i + 1 < n else ""
        if q:
            out.append(ch)
            if ch == q:
                q = ""
            elif ch == "\\" and q == '"' and sig:
                out.append(sig)
                i += 1
        elif ch in "'\"":
            q = ch
            out.append(ch)
        elif ch == "\\" and sig:
            out.append(ch + sig)
            i += 2
            continue
        elif ch == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        elif ch == "<" and sig == "<" and cmd[i + 2:i + 3] != "<" and (i == 0 or cmd[i - 1] != "<"):
            reciente = "".join(out[-40:])
            aritmetica = "((" in reciente and "))" not in reciente.split("((")[-1]
            m = None if aritmetica else re.match(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2", cmd[i:])
            if m:
                cuerpos.append("")
                pend.append((len(cuerpos) - 1, m.group(3), bool(m.group(1))))
                out.append(f"<<__HD{len(cuerpos) - 1}__")
                i += m.end()
                continue
            out.append(ch)
        elif ch == "\n" and pend:
            out.append(ch)
            i += 1
            for idx, delim, quita in pend:
                lineas = []
                while i < n:
                    j = cmd.find("\n", i)
                    j = n if j < 0 else j
                    linea = cmd[i:j]
                    i = j + 1
                    if (linea.strip() if quita else linea) == delim:
                        break
                    lineas.append(linea)
                cuerpos[idx] = "\n".join(lineas)
            pend = []
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out), cuerpos


def partir(cmd):
    """→ lista de pipelines; cada pipeline = lista de etapas; cada etapa = lista de palabras.
    Respeta comillas; descarta comentarios; ( ) { } if/then/do separan o se saltean."""
    pipes, etapas, toks = [], [], []
    st = {"cur": "", "hay": False, "sub": 0}

    def cerrar_tok():
        if st["hay"] or st["cur"]:
            toks.append(st["cur"])
        st["cur"], st["hay"] = "", False

    def cerrar_etapa():
        nonlocal toks
        cerrar_tok()
        if toks:
            etapas.append(toks)
        toks = []

    def cerrar_pipe():
        nonlocal etapas
        cerrar_etapa()
        if etapas:
            pipes.append(etapas)
        etapas = []

    q, i, n = "", 0, len(cmd)
    while i < n:
        ch = cmd[i]
        sig = cmd[i + 1] if i + 1 < n else ""
        if q:
            if ch == q:
                q = ""
            elif ch == "\\" and q == '"' and sig:
                st["cur"] += sig
                i += 1
            else:
                st["cur"] += ch
        elif ch in "'\"":
            q, st["hay"] = ch, True
        elif ch == "\\" and sig:
            st["cur"] += sig
            i += 1
        elif ch == "#" and not st["cur"] and not st["hay"]:
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        elif ch in " \t":
            cerrar_tok()
        elif ch in "\n;":
            cerrar_pipe()
        elif ch == "(":
            if st["cur"].endswith("$") or st["sub"] > 0:
                st["cur"] += ch
                st["sub"] += 1
            else:
                cerrar_pipe()
        elif ch == ")":
            if st["sub"] > 0:
                st["cur"] += ch
                st["sub"] -= 1
            else:
                cerrar_pipe()
        elif ch == "&" and sig == "&":
            cerrar_pipe()
            i += 1
        elif ch == "&" and (sig == ">" or st["cur"][-1:] in (">", "<")):
            st["cur"] += ch
        elif ch == "&":
            cerrar_pipe()
        elif ch == "|" and sig == "|":
            cerrar_pipe()
            i += 1
        elif ch == "|":
            cerrar_etapa()
        elif ch in "<>" and st["sub"] == 0 and st["cur"] and not st["cur"].isdigit() and st["cur"][-1] not in "<>&" \
                and sig not in ("<", "(", "&"):
            cerrar_tok()   # `cat<.env` y `cat .env>/dev/stderr` (sin espacios) se leen como `cat < .env` y `cat .env > /dev/stderr`
            st["cur"] = ch
        else:
            st["cur"] += ch
        i += 1
    cerrar_pipe()
    return pipes


def programa(toks):
    """→ (nombre en minúscula, argumentos) saltando VAR=x, redirecciones iniciales, palabras de control y envolturas."""
    j = 0
    while j < len(toks):
        t = toks[j]
        previo = toks[j - 1] if j else ""
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t) or (t in ENVOLTURAS and j + 1 < len(toks)) or t in PALABRAS:
            j += 1
        elif t in ("<", ">", ">>") or re.match(r"^\d*[<>]", t) and not re.match(r"^[<>]\S", t):
            j += 2 if t in ("<", ">", ">>") else 1
        elif re.match(r"^<[^<]\S*$", t):
            j += 1
        elif j > 0 and previo in ENVOLTURAS and (t.startswith("-") or re.fullmatch(r"\d+[smhd]?", t)):
            j += 2 if (previo in ("sudo", "env") and t in ("-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-S")) or (previo == "env" and t == "-P") else 1
        else:
            break
    if j >= len(toks):
        # `env -0`, `env -u NOMBRE`, `env FOO=1`: env sin programa (solo opciones o asignaciones) también vuelca el
        # entorno; con -i arranca vacío y no muestra nada
        k = next((i for i, t in enumerate(toks) if t.split("/")[-1] == "env"), None)
        resto = toks[k + 1:] if k is not None else []
        sueltos = [t for i, t in enumerate(resto) if t.startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t)
                   or (i and resto[i - 1] in ("-u", "--unset", "-C", "--chdir", "-P"))]
        if resto and len(sueltos) == len(resto) and not any(t in ("-i", "--ignore-environment", "-") for t in resto):
            return "env", [t for t in resto if t.startswith("-")]
        return "", []
    return toks[j].split("/")[-1].lower(), toks[j + 1:]


def entradas_stdin(toks):
    """Archivos que entran por `< archivo` / `<archivo` en cualquier lugar de la etapa."""
    out = []
    for k, t in enumerate(toks):
        if t == "<" and k + 1 < len(toks):
            out.append(toks[k + 1])
        elif re.match(r"^<[^<]\S*$", t):
            out.append(t[1:])
    return out


def stdout_fuera_de_pantalla(toks):
    """¿la salida de la etapa va a un archivo (y no a /dev/stderr, /dev/tty…)?"""
    for k, a in enumerate(toks):
        m = re.match(r"^(?:1?>>?|&>>?)(.*)$", a)
        if m and not a.startswith(("1>&", ">&")):
            destino = m.group(1) or (toks[k + 1] if k + 1 < len(toks) else "")
            if destino and destino not in DESTINOS_PANTALLA and not destino.startswith("&"):
                return True
    return False


def grep_solo_cuenta(args):
    for a in args:
        if a in ("--count", "--files-with-matches", "--files-without-match", "--quiet", "--silent"):
            return True
        if re.fullmatch(r"-[A-Za-z]+", a) and re.search(r"[clLq]", a):
            return True
    return False


VARIABLES_INOFENSIVAS = {"path", "home", "user", "logname", "shell", "lang", "language", "pwd", "oldpwd", "term", "editor", "visual",
                         "tmpdir", "hostname", "node_env", "shlvl", "display", "tz", "pythonpath", "node_path", "virtual_env",
                         "claude_config_dir", "claude_plugin_root", "claude_project_dir"}


def patron_inofensivo(p):
    """¿el patrón de un grep sobre el entorno solo puede traer una variable que no es secreta? Solo vale un nombre EXACTO anclado y con
    «=» (`^NOMBRE=`) de la lista cerrada (PATH, HOME…) o que no parezca secreto. Sin ancla o sin «=» trae otras: `HOME` también trae
    HOMEBREW_GITHUB_API_TOKEN=… y `AWS`, AWS_SECRET_ACCESS_KEY=… (F5 del check 0.35.0 y M-1 de la 2.ª revisión de la rama)."""
    m = re.fullmatch(r"\^([A-Za-z_][A-Za-z0-9_]*)=", p or "")
    if not m:
        return False
    return m.group(1).lower() in VARIABLES_INOFENSIVAS or not re.search(SECRETISH, m.group(1), I)


GREP_CORTAS_CON_VALOR = set("ABCDdm")   # opciones cortas de grep que llevan un valor (-A 3, -m1…)
GREP_LARGAS_CON_VALOR = {"--after-context", "--before-context", "--context", "--max-count", "--devices", "--directories",
                         "--label", "--include", "--exclude", "--exclude-dir", "--binary-files", "--color", "--colour"}


def patrones_grep(args):
    """Todos los patrones de un grep: los de cada -e/--regexp (todos, no solo el primero) o, si no hay ninguno, el primer argumento
    que no es opción. None si alguno viene de un archivo (-f/--file): no se puede saber qué trae (M-1)."""
    pats, sueltos, k = [], [], 0
    while k < len(args):
        a = args[k]
        if a == "--":
            sueltos += args[k + 1:]
            break
        if a.startswith("--"):
            nombre = a.split("=", 1)[0]
            if nombre == "--file":
                return None
            if nombre == "--regexp":
                if "=" in a:
                    pats.append(a.split("=", 1)[1])
                else:
                    pats.append(args[k + 1] if k + 1 < len(args) else "")
                    k += 1
            elif nombre in GREP_LARGAS_CON_VALOR and "=" not in a:
                k += 1
        elif a.startswith("-") and len(a) > 1:
            for i, letra in enumerate(a[1:], 1):
                if letra == "f":
                    return None
                if letra == "e" or letra in GREP_CORTAS_CON_VALOR:
                    valor = a[i + 1:]
                    if not valor:
                        k += 1
                        valor = args[k] if k < len(args) else ""
                    if letra == "e":
                        pats.append(valor)
                    break
        else:
            sueltos.append(a)
        k += 1
    if pats:
        return pats
    return sueltos[:1] or [""]


def archivos_grep(args):
    """Archivos de secretos que un grep recibe como archivo y no como patrón (`grep -r "PATRON" docs/` busca el texto)."""
    pats = patrones_grep(args) or []
    sueltos = [a for a in args if not a.startswith("-")]
    return [a for a in sueltos if es_archivo_secreto(a) and not (a in pats and sueltos.count(a) == 1 and a == sueltos[0])]


def solo_filtra(despues):
    """¿la salida pasa por un grep que solo cuenta o cuyos patrones (TODOS) buscan una variable exacta que no es secreta?"""
    for n, a in despues:
        if n in GREPS:
            pats = patrones_grep(a)
            invierte = any(re.fullmatch(r"-[A-Za-z]*v[A-Za-z]*|--invert-match", x) for x in a)
            if grep_solo_cuenta(a) or (pats and all(patron_inofensivo(p) for p in pats) and not invierte):
                return True
    return False


def razones_interprete(texto, args):
    out = []
    abre = re.search(r"""['"][^'"\s]*(?:\.env(?:\.[A-Za-z]+)?|[\w.-]+\.(?:pem|key|p12|pfx)|id_rsa|id_ed25519|"""
                     r"""\.npmrc|\.netrc|credentials\.json|\.pgpass|\.htpasswd|secrets?\.(?:json|ya?ml|toml|env)|"""
                     r"""\.modal\.toml)['"]""", texto, I)
    imprime = re.search(r"print|puts|echo|console|log|write|dump|say|stdout", texto, I)
    lee = re.search(r"open|read|File|IO\.|slurp|get_contents", texto, I)
    if abre and ((lee and imprime) or any(a in ("-p", "-pe") for a in args)):
        out.append("un programa de una línea (python, node…) que abre un archivo de secretos y lo imprime muestra su valor.")
    elif any(re.fullmatch(r"-[a-z]*[np][a-z]*", a) for a in args) and any(es_archivo_secreto(a) for a in args):
        out.append("este programa lee e imprime línea por línea un archivo de secretos.")
    if lee and menciona_protegida(texto) and not out:
        out.append("ese programa abre un almacén de claves de la persona (llaves SSH, credenciales de la nube, de GitHub o de "
                   "Claude): nadie debe leerlo, ni para guardarlo en una variable.")
    if re.search(r"(?:print|puts|echo|console\.\w+|printf|write|say)[^;\n]*"
                 r"(?:process\.env\.|os\.environ\W{0,3}|ENV\W{0,3}|getenv\W{0,3}|Deno\.env\.get\W{0,3})\w*" + SECRETISH,
                 texto, I):
        out.append("ese programa imprime una variable de entorno que parece secreta (clave, token o contraseña).")
    return out


def nombres_secretos(texto):
    """Variables $X / ${X} del texto cuyo nombre parece secreto (y no termina en _FILE, _PATH…)."""
    hallados = []
    for m in re.finditer(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", texto):
        nombre = m.group(1)
        if re.search(SECRETISH, nombre, I) and not SUFIJO_NO_SECRETO.search(nombre):
            hallados.append(nombre)
    return hallados


def git_muestra_secreto(args):
    """git show / cat-file / diff / log -p / blame / grep / annotate sobre un archivo de secretos (`HEAD:.env`, `-- .env`, `.env`)."""
    sub = next((x for x in args if not x.startswith("-")), "")
    if sub not in ("show", "cat-file", "diff", "log", "blame", "annotate", "grep", "diff-tree", "whatchanged", "format-patch"):
        return False
    if any(re.fullmatch(r"--(?:stat|name-only|name-status|numstat|shortstat|summary|quiet|check|exit-code)|-q|-s", x) for x in args):
        return False
    if sub == "log" and not any(x in ("-p", "-u", "--patch", "--cc", "-c") or re.fullmatch(r"-[A-Za-z]*p[A-Za-z]*", x) for x in args):
        return False
    return any(es_archivo_secreto(x.split(":")[-1].lstrip("/")) or es_archivo_secreto(x) for x in args[1:] if not x.startswith("-"))


def todos_env(archivos):
    """Los nombres-de-variable (cut/awk) solo son seguros en archivos de variables: en una llave .pem las líneas no tienen «=» y se mostrarían enteras."""
    return all(re.fullmatch(r"\.env(?:\.[^/]*)?|.*\.env", a.strip("'\"").rstrip("/").split("/")[-1], I) for a in archivos)


def solo_nombres(nom, args):
    """cut/awk que muestran SOLO el nombre de cada variable: exigen el delimitador «=» (sin él, cut usa TAB y awk espacios, y la línea KEY=valor sale entera)."""
    if nom == "cut":
        delim = any(a in ("-d=", "--delimiter==") for a in args) or any(a == "-d" and args[k + 1:k + 2] == ["="] for k, a in enumerate(args))
        campo = any(a == "-f1" for a in args) or any(a == "-f" and args[k + 1:k + 2] == ["1"] for k, a in enumerate(args))
        return delim and campo
    delim = any(a == "-F=" for a in args) or any(a == "-F" and args[k + 1:k + 2] == ["="] for k, a in enumerate(args))
    return delim and any(re.fullmatch(r"\{\s*print\s+\$1\s*\}", a) for a in args)


def analizar_pipeline(etapas, razones, profundidad, cuerpos, adentro=False, cwd="", ctx=None):
    progs = [programa(e) for e in etapas]
    for k, (nom, args) in enumerate(progs):
        toks = etapas[k]
        despues = progs[k + 1:]
        stdin = entradas_stdin(toks)
        redir = [f for f in entradas_redir(toks) if protegida_en(f, cwd, ctx)]
        if redir:   # `read k < ~/.claude.json`, `mapfile a < …`, `exec 3< …`: cualquier programa que la reciba la lee
            razones.append(f"una redirección lee «{redir[0]}», un almacén de claves de la persona (llaves SSH, "
                           "credenciales de la nube, de GitHub o de Claude), que nadie debe leer ni guardar en una variable.")
            continue
        if nom == "done":  # bucle que lee un archivo de secretos: while read l; do …; done < archivo
            if any(es_archivo_secreto(f) for f in stdin):
                razones.append("un bucle que lee línea por línea un archivo de secretos puede mostrar sus valores.")
            continue
        if not nom:
            continue
        razon = razon_almacen(nom, args, stdin, despues, adentro, cwd, ctx)
        if razon:
            razones.append(razon)
            continue
        # mandar un archivo de secretos a otra máquina: se frena aunque la salida vaya a un archivo
        if nom in SUBIDAS and subida_secreta(args):
            razones.append(f"`{nom}` manda a otra máquina el contenido de un archivo de secretos.")
            continue
        # lo que se imprime no llega a la pantalla si va a un archivo, a un contador/hash o a un inicio de sesión por stdin
        if stdout_fuera_de_pantalla(toks) or any(n in SUMIDEROS for n, _a in despues) \
                or any(n in ("gh", "docker") and any(x in a for x in LOGIN_STDIN) for n, a in despues):
            continue
        heredocs = [int(m.group(1)) for a in args for m in [re.fullmatch(r"<<__HD(\d+)__", a)] if m]
        cuerpo = "\n".join(cuerpos[h] for h in heredocs if h < len(cuerpos))
        # bash -c "…" / eval "…" / bash <<X: se mira el texto de adentro
        if nom in SHELLS:
            if profundidad < 3:
                for idx, a in enumerate(args):
                    if re.fullmatch(r"-[a-z]*c[a-z]*", a) and idx + 1 < len(args):
                        razones.extend(analizar(args[idx + 1], profundidad + 1, cwd, ctx))
                if cuerpo:
                    razones.extend(analizar(cuerpo, profundidad + 1, cwd, ctx))
            continue
        if nom == "eval":
            if profundidad < 3:
                texto_eval = " ".join(args)
                if not re.fullmatch(r"\s*(?:\$\([^()]*\)|`[^`]*`)\s*", texto_eval):  # eval "$(cmd)" solo carga lo que imprime cmd
                    razones.extend(analizar(texto_eval, profundidad + 1, cwd, ctx))
            continue
        archivos = [a for a in args if es_archivo_secreto(a)] + [f for f in stdin if es_archivo_secreto(f)]
        if nom in LECTORES and archivos:
            inofensivo = (nom == "sed" and any(re.fullmatch(r"-[A-Za-z]*i.*|--in-place.*", a) for a in args)) \
                or (nom in ("cut", "awk") and solo_nombres(nom, args) and todos_env(archivos))
            if not inofensivo:
                razones.append(f"`{nom}` sobre «{archivos[0]}» muestra en pantalla el contenido de un archivo de secretos.")
        elif nom in GREPS and not grep_solo_cuenta(args) and (archivos_grep(args) or any(es_archivo_secreto(f) for f in stdin)):
            razones.append("buscar con grep dentro de un archivo de secretos muestra la línea con el valor. "
                           "Para saber si existe, usá `grep -c '^NOMBRE=' archivo` (cuenta, no muestra).")
        elif nom == "git" and git_muestra_secreto(args):
            razones.append("este comando de git muestra el contenido de un archivo de secretos (show, cat-file, diff, log -p, blame…).")
        elif nom == "cp" and archivos and any(a in DESTINOS_PANTALLA for a in args):
            razones.append("`cp` de un archivo de secretos a la pantalla (/dev/stdout, /dev/stderr…) muestra su contenido.")
        elif nom in INTERPRETES:
            razones.extend(razones_interprete(" ".join(args) + "\n" + cuerpo, args))
        elif nom in ECHOS:
            texto = " ".join(args)
            texto = re.sub(r"\$\{#[A-Za-z0-9_]+\}", "", texto)                                        # largo: seguro
            texto = re.sub(r"\$\{[A-Za-z0-9_]+:\s*-[1-4]\}|\$\{[A-Za-z0-9_]+:0:[1-4]\}", "", texto)  # 4 letras: seguro
            va_a_otro_programa = any(n in ("pbcopy", "vercel", "wrangler") or (n == "gh" and "secret" in a) for n, a in despues)
            if nombres_secretos(texto) and not va_a_otro_programa:
                razones.append(f"`{nom}` de una variable que parece secreta (clave, token o contraseña) la muestra en pantalla.")
        elif nom in ("printenv", "env", "set", "declare", "typeset", "export"):
            opciones = [a for a in args if a.startswith("-")]
            nombres = [a for a in args if not a.startswith("-")]
            volcado = (nom in ("printenv", "env", "set") and not nombres and not any(re.match(r"^[A-Za-z_]+=", a) for a in args)) \
                or (nom == "export" and "-p" in args) or (nom in ("declare", "typeset") and not nombres and ("-p" in opciones or "-x" in opciones))
            if volcado:
                if not solo_filtra(despues):
                    razones.append(f"`{nom}` sin nombre muestra TODAS las variables del entorno, con sus claves.")
            elif nom == "printenv" and any(re.search(SECRETISH, a, I) for a in nombres):
                razones.append("`printenv` de una variable que parece secreta la muestra en pantalla.")
        elif nom in ("docker", "docker-compose"):
            a = [x for x in args if not x.startswith("-")]
            if (nom == "docker-compose" and a[:1] == ["config"]) or (nom == "docker" and a[:2] == ["compose", "config"]):
                if not any(re.fullmatch(r"--(?:services|images|volumes|profiles|hash|quiet|help|format)(?:=.*)?", x) for x in args):
                    razones.append("`docker compose config` escribe todo el entorno ya resuelto, con las claves. Usá `--services`.")
            if nom == "docker" and a[:1] == ["exec"] and "env" in a[1:]:
                razones.append("`docker exec … env` muestra el entorno del contenedor, con sus claves.")
        elif nom == "git" and [x for x in args if not x.startswith("-")][:2] == ["credential", "fill"]:
            razones.append("`git credential fill` muestra credenciales en claro.")
        elif nom == "gh" and [x for x in args if not x.startswith("-")][:2] == ["auth", "token"]:
            razones.append("`gh auth token` muestra el token de GitHub en claro.")
        elif nom == "gh" and [x for x in args if not x.startswith("-")][:1] == ["auth"] \
                and "status" in [x for x in args if not x.startswith("-")][1:3] \
                and any(re.fullmatch(r"-a*t\w*|--show-token(?:=(?!false$).*)?", x) for x in args):
            razones.append("`gh auth status -t` muestra el token de GitHub en claro. Sin `-t` dice lo mismo sin mostrarlo.")
        elif nom == "security" and any(x in ("find-generic-password", "find-internet-password") for x in args) \
                and any(re.fullmatch(r"-[A-Za-z]*[wg][A-Za-z]*", x)
                        for x in args[next(k for k, x in enumerate(args) if x in ("find-generic-password", "find-internet-password")) + 1:]):
            razones.append("`security find-…-password -w` (o `-g`) muestra la contraseña guardada en el llavero. "
                           "Sin `-w` ni `-g` solo confirma que existe.")


def _grep_recursivo(nom, args):
    if nom in ("rg", "ag", "ack"):   # recorren carpetas solos, pero saltean las ocultas salvo que se les pida
        return any(a in ("--hidden", "--unrestricted", "-.") or re.fullmatch(r"-u+", a) for a in args)
    return any(a in ("--recursive", "--dereference-recursive") or re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", a)
               for a in args)


def razon_almacen(nom, args, stdin, despues, adentro, cwd, ctx=None):
    """Almacenes de claves de la persona (~/.ssh, ~/.aws, ~/.claude.json…): más estricto que un .env del proyecto.
    Frena leerlos aunque la salida vaya a un archivo o a una variable, copiarlos, empaquetarlos, buscar adentro (o en
    una carpeta de la que cuelgan) y usar estos programas parado dentro de la carpeta."""
    pats = (patrones_grep(args) or []) if nom in GREPS else []
    if nom in OPCIONES_DE_USO:   # scp -i ~/.ssh/x, rsync -e "ssh -i …", gpg --homedir ~/.gnupg: la llave se USA, no se muestra
        sueltos = [a for k, a in enumerate(args) if not (k and args[k - 1] in OPCIONES_DE_USO[nom])
                   and not re.match(OPCIONES_DE_USO_PEGADAS[nom], a)]
    elif nom in GREPS:
        sueltos = [a for a in args if a not in pats]
    else:
        sueltos = args
    prot = [a for a in sueltos + stdin if protegida_en(a, cwd, ctx)]
    motivo = "toca un almacén de claves de la persona (llaves SSH, credenciales de la nube, de GitHub o de Claude), " \
             "que nadie debe leer, copiar ni guardar en una variable."
    if nom in GREPS:
        if grep_solo_cuenta(args):
            return ""
        if prot:
            return f"`{nom}` sobre «{prot[0]}» {motivo}"
        objetivos = [a for a in sueltos if not a.startswith("-")]
        if _grep_recursivo(nom, args) and any(contiene_almacen(a, cwd) for a in (objetivos or ["."])):
            return (f"`{nom}` recursivo sobre una carpeta que contiene almacenes de claves (la personal, ~/.config, "
                    "~/Library…) entra también en ~/.ssh, ~/.aws o ~/.claude.json. Buscá en la carpeta del proyecto.")
    elif nom == "find":
        objetivos = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            objetivos.append(a)
        ejecuta = any(FIND_EJECUTA.match(a) for a in args) or any(
            n in LECTORES or n in GREPS or n in INTERPRETES or n in COPIADORES for n, _a in despues)
        if ejecuta and any(protegida_en(a, cwd, ctx) or contiene_almacen(a, cwd) for a in (objetivos or ["."])):
            return f"`find` que abre lo que encuentra en una carpeta con almacenes de claves {motivo}"
    elif prot and (nom in LECTORES or nom in LECTORES_ALMACEN or nom in COPIADORES or nom in INTERPRETES
                   or nom in SUBIDAS):
        return f"`{nom}` sobre «{prot[0]}» {motivo}"
    if adentro and (nom in LECTORES or nom in LECTORES_ALMACEN or nom in GREPS or nom in INTERPRETES
                    or nom in COPIADORES or nom in SUBIDAS or nom == "find"):
        return f"`{nom}` parado dentro de un almacén de claves ({cwd}) {motivo}"
    return ""


def _destino_cd(args):
    sueltos = [a for a in args if not a.startswith("-") or a == "-"]
    return sueltos[0] if sueltos else "~"


def analizar(cmd, profundidad=0, cwd="", ctx=None):
    razones = []
    base, cuerpos = extraer_heredocs(cmd)
    cwd = cwd or ""
    pipelines = partir(base)
    if ctx is None:   # variables simples del mismo comando (d=.ssh; cat ~/$d/x): para ver la ruta como bash
        ctx = {"vars": {}}
        for pl in pipelines:
            for etapa in pl:
                for t in etapa:
                    m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=([^\s$`]*)", t)
                    if m:
                        ctx["vars"][m.group(1)] = m.group(2)
                    elif not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t) and t not in ENVOLTURAS and t not in PALABRAS \
                            and t not in ("export", "local", "declare", "readonly", "typeset"):
                        break
    adentro = protegida_en(cwd, "", ctx) if cwd else False
    anterior = ""
    for pipeline in pipelines:
        for etapa in pipeline:
            nom, args = programa(etapa)
            if nom in ("cd", "pushd", "chdir"):
                destino = _destino_cd(args)
                if destino == "-":   # vuelve a la carpeta anterior (que puede ser un almacén)
                    cwd, anterior = anterior, cwd
                    adentro = protegida_en(cwd, "", ctx) if cwd else False
                else:
                    anterior = cwd
                    cwd = ruta_completa(destino, cwd)
                    adentro = protegida_en(cwd, "", ctx)
        analizar_pipeline(pipeline, razones, profundidad, cuerpos, adentro, cwd, ctx)
    if profundidad == 0:   # rutas o comandos escondidos en base64 (`cat "$(echo fi5zc2gv… | base64 -d)"`)
        for texto in textos_base64(cmd + "\n" + " ".join(t for p in partir(base) for e in p for t in e)):
            if menciona_protegida(texto) or any(es_archivo_secreto(w) for w in texto.split()) \
                    or analizar(texto, profundidad + 1, cwd, ctx):
                razones.append("el comando decodifica de base64 una ruta o un comando que nombra un archivo de claves: "
                               "esconder la ruta no la hace segura.")
                break
    if profundidad < 3:  # $( … ) y `…`: el comando de adentro también corre, salvo que su salida se guarde o se cargue
        for m in re.finditer(r"\$\(([^()]*)\)|`([^`]*)`", base):
            inicio = max(base.rfind(";", 0, m.start()), base.rfind("\n", 0, m.start()), base.rfind("&", 0, m.start()),
                         base.rfind("|", 0, m.start()), base.rfind("(", 0, m.start() - 1))
            interior = m.group(1) or m.group(2) or ""
            # guardar en una variable no muestra el valor; salvo que sea un almacén de claves de la persona (C308)
            if SIN_SALIDA.match(base[inicio + 1:m.start()]) and not menciona_protegida(interior) \
                    and not any(protegida_en(t, cwd, ctx) for p in partir(interior) for e in p for t in e):
                continue
            lee = re.fullmatch(r"\s*<\s*(\S+)\s*(?:#.*)?", interior, re.S)  # $(<archivo): bash pone el contenido del archivo en el comando
            if lee and es_archivo_secreto(re.sub(r"[\"'\\]", "", lee.group(1))):  # bash quita comillas y barras: ."env" = .env
                razones.append("`$(<archivo)` pone el contenido de un archivo de secretos en el comando y lo muestra.")
            razones.extend(analizar(interior, profundidad + 1, cwd, ctx))
    out = []
    for r in razones:
        if r not in out:
            out.append(r)
    return out


# ---------- PowerShell (F4 del security check 0.35.0): la herramienta PowerShell de Windows no pasaba por ningún freno ----------
LECTORES_PS = {"get-content", "gc", "type", "cat", "more", "select-string", "sls"}
ECHOS_PS = {"echo", "write-host", "write-output", "write", "out-host", "out-string", "write-information", "write-warning", "write-verbose"}
SUMIDEROS_PS = {"measure-object", "measure", "out-null", "out-file", "set-content", "sc", "add-content", "ac"}
LISTAR_PS = {"get-childitem", "gci", "ls", "dir", "get-item", "gi"}
SOLO_NOMBRES_PS = {"select-object", "select", "format-table", "ft", "format-list", "fl", "foreach-object", "%"}
POWERSHELLS = {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}
# 0.85.0 (piloto Windows): lectores de cmd y de PowerShell que faltaban, copiadores y la frontera con Bash
LECTORES_PS |= {"findstr", "findstr.exe", "format-hex", "fhx"}
COPIADORES_PS = {"copy-item", "copy", "cpi", "cp", "move-item", "move", "mi", "mv", "compress-archive", "set-clipboard", "scb",
                 "clip", "clip.exe", "robocopy", "robocopy.exe", "xcopy", "xcopy.exe", "tar", "tar.exe", "scp", "scp.exe",
                 "rename-item", "ren", "rni", "out-file", "set-content", "add-content", "export-clixml"}
EVALUADORES_PS = {"invoke-expression", "iex"}
SHELLS_BASH_PS = {"bash", "bash.exe", "sh", "sh.exe", "zsh", "git-bash", "git-bash.exe"}
WSL_PS = {"wsl", "wsl.exe"}
# lo que ya mira el freno de PowerShell (cmdlets, alias y palabras del lenguaje): el resto de los programas son de afuera
# (git, python, node…) y pasan también por el freno de Bash
CONOCIDOS_PS = (LECTORES_PS | ECHOS_PS | SUMIDEROS_PS | LISTAR_PS | SOLO_NOMBRES_PS | POWERSHELLS | COPIADORES_PS
                | EVALUADORES_PS | {"cmd", "cmd.exe", "curl", "curl.exe", "wget", "wget.exe", "iwr", "irm", "invoke-webrequest",
                                    "invoke-restmethod", "if", "elseif", "else", "foreach", "for", "while", "do", "switch",
                                    "function", "filter", "param", "return", "try", "catch", "finally", "throw", "begin",
                                    "process", "end", "where", "?", "sort", "set", "start-process", "saps", "start"})
# variables de Windows que no son secretas: `set PATH` en cmd muestra solo esas
CMD_SET_INOFENSIVOS = re.compile(r"^(?:PATH|PATHEXT|HOME|HOMEDRIVE|HOMEPATH|USERPROFILE|USERNAME|USERDOMAIN|COMPUTERNAME|OS"
                                 r"|TEMP|TMP|APPDATA|LOCALAPPDATA|PROGRAM\w*|SYSTEM\w*|WINDIR|COMSPEC|PROCESSOR\w*"
                                 r"|NUMBER_OF_PROCESSORS|PUBLIC|ALLUSERSPROFILE|NODE_ENV|PYTHON\w*|JAVA_HOME|LANG)$", I)
# credenciales guardadas de Windows pasadas a texto plano
PLANO_PS = re.compile(r"GetNetworkCredential\s*\(\s*\)\s*\.\s*Password|NetworkCredential\]::new\s*\([^)]*\)\s*\.\s*Password|PtrToString(?:Auto|BSTR|Uni|Ansi)\s*\("
                      r"|(?:Get-Secret|ConvertFrom-SecureString)\b[^|;]*-AsPlainText", I)


def palabras_ps(etapa):
    """Parte una etapa de PowerShell en palabras respetando comillas simples y dobles (sin las comillas). Quita el acento
    grave de escape (g`c = gc) y el operador de llamada suelto (`& git …`, `. ./x.ps1`)."""
    out = _palabras_ps(etapa)
    out = [w.replace("`", "") if not w.startswith("`") else w for w in out]
    while out and out[0] in ("&", "."):
        out = out[1:]
    return out


def _palabras_ps(etapa):
    out, cur, q, hay = [], "", "", False
    for ch in etapa:
        if q:
            if ch == q:
                q = ""
            else:
                cur += ch
        elif ch in "'\"":
            q, hay = ch, True
        elif ch in " \t\r":
            if cur or hay:
                out.append(cur)
            cur, hay = "", False
        else:
            cur += ch
    if cur or hay:
        out.append(cur)
    return out


def partir_ps(texto):
    """→ lista de sentencias; cada una = lista de etapas (texto). Separa por ; salto de línea && || y |, fuera de comillas y paréntesis."""
    sentencias, etapas, cur, q, prof, i, n = [], [], "", "", 0, 0, len(texto)
    while i < n:
        ch, sig = texto[i], texto[i + 1] if i + 1 < n else ""
        if q:
            cur += ch
            if ch == q:
                q = ""
        elif ch in "'\"":
            q = ch
            cur += ch
        elif ch in "({[":
            prof += 1
            cur += ch
        elif ch in ")}]":
            prof = max(0, prof - 1)
            cur += ch
        elif prof == 0 and ch in ";\n":
            etapas.append(cur)
            sentencias.append(etapas)
            etapas, cur = [], ""
        elif prof == 0 and ch in "&|" and sig == ch:
            etapas.append(cur)
            sentencias.append(etapas)
            etapas, cur = [], ""
            i += 1
        elif prof == 0 and ch == "|":
            etapas.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    etapas.append(cur)
    sentencias.append(etapas)
    return [[e for e in s if e.strip()] for s in sentencias if any(e.strip() for e in s)]


def _arg_ps(w):
    """Un argumento de PowerShell como ruta: `-Path:.env` → `.env`, barras de Windows → `/`."""
    w = re.sub(r"^-\w+:(?=.)", "", w)
    return w.replace("\\", "/").split("=", 1)[-1]


def _env_secreta_ps(w):
    """`env:API_TOKEN`, `Env:\\GITHUB_TOKEN` (la unidad Env: de PowerShell) con nombre de secreto; `env:` y `env:*` = todas."""
    m = re.fullmatch(r"env:[\\/]?(\*?)([A-Za-z_]\w*)?", re.sub(r"^-\w+:(?=.)", "", w.strip()), re.I)
    if not m:
        return False
    nombre = m.group(2) or ""
    return not nombre or (re.search(SECRETISH, nombre, I) is not None and not SUFIJO_NO_SECRETO.search(nombre))


def analizar_cmd(texto):
    """Lo propio de cmd.exe (`cmd /c …`): `set` sin nombre vuelca las variables y `%CLAVE%` se expande en el comando."""
    razones = []
    for parte in re.split(r"&&|\|\||&|\|", texto):
        w = parte.strip().strip("\"'").split()
        if not w:
            continue
        if w[0].lower() == "set" and (len(w) == 1 or ("=" not in w[1] and not w[1].startswith("/")
                                                      and not CMD_SET_INOFENSIVOS.match(w[1]))):
            razones.append("`set` en cmd muestra las variables de entorno con sus valores (claves incluidas).")
        for m in re.finditer(r"%([A-Za-z_]\w*)(?::[^%]*)?%", parte):
            if re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1)):
                razones.append("`%NOMBRE%` en cmd pone el valor de una variable que parece secreta en el comando y lo muestra.")
    return razones


def _bash_desde_ps(nom, ps, cwd):
    """Un programa de afuera (git, python, node, bash -c, wsl …) llamado desde PowerShell: lo mira también el freno de Bash,
    que ya conoce esos casos (git show HEAD:.env, un programa de una línea que abre un .env, bash -c 'cat .env')."""
    palabras = list(ps)
    if nom in WSL_PS:   # wsl [-d distro] [-e|--exec|--] comando …: el comando corre en el Linux de Windows
        j = 1
        while j < len(palabras) and palabras[j].startswith("-"):
            j += 2 if palabras[j].lower() in ("-d", "--distribution", "-u", "--user", "--cd") else 1
        palabras = palabras[j:]
        if not palabras:
            return []
    else:
        palabras[0] = re.sub(r"\.exe$", "", palabras[0].lstrip("&.").replace("\\", "/").split("/")[-1], flags=re.I)
        if palabras[0].lower() == "py":   # el lanzador de Python de Windows: py [-3[.x]] -c …
            palabras = ["python"] + [w for w in palabras[1:] if not re.fullmatch(r"-[23](?:\.\d+)?(?:-\d+)?", w)]
    texto = " ".join("'" + w.replace("'", "'\\''") + "'" for w in palabras)
    try:
        return analizar(texto, 1, cwd)
    except Exception:
        return []


def _es_programa_de_afuera(nom):
    return bool(nom) and nom not in CONOCIDOS_PS and not re.search(r"^[$\[(@{'\"]|::|^-|\w-\w", nom)


def _guarda_secreto(derecha, profundidad, cwd):
    """¿lo que se guarda en `$k = …` es un secreto? (leer un .env, `$env:CLAVE`, una credencial en texto plano)"""
    if PLANO_PS.search(derecha) or analizar_powershell(derecha, profundidad + 1, cwd):
        return True
    m = re.fullmatch(r"\s*\$\{?env:([A-Za-z_]\w*)\}?\s*", derecha, I)
    if m and re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1)):
        return True
    m = re.search(r"""GetEnvironmentVariable\s*\(\s*['"]([^'"]+)['"]""", derecha, I)
    return bool(m and re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1)))


def analizar_powershell(cmd, profundidad=0, cwd=""):
    razones = []
    guardadas = set()   # variables ($k) que recibieron un secreto en este mismo comando: mostrarlas después lo muestra
    for etapas in partir_ps(cmd):
        # `$k = <algo>`: guardar no muestra nada, salvo que sea un almacén de claves de la persona (como en Bash, C308)
        asig = re.match(r"^\s*\$\{?([A-Za-z_][\w:]*)\}?\s*=(?!=)\s*(.*)$", etapas[0], re.S)
        if asig and not asig.group(1).lower().startswith("env:") and profundidad < 3:
            derecha = " | ".join([asig.group(2)] + etapas[1:])
            if menciona_protegida(derecha.replace("\\", "/")) and re.search(
                    r"Get-Content|\bgc\b|\btype\b|\bcat\b|ReadAll|OpenText|ReadLines|Copy-Item|Import-Clixml", derecha, I):
                razones.append("guardar en una variable un almacén de claves de la persona (llaves SSH, credenciales de la "
                               "nube, de GitHub o de Claude) lo lee: nadie debe leerlo, ni para guardarlo.")
            else:
                dentro = analizar_powershell(derecha, profundidad + 1, cwd)
                graves = [r for r in dentro if "almacén" in r or "otra máquina" in r]
                if graves or (dentro and re.search(r"\b(?:Out-Host|oh|Write-Host|Write-Output|Out-String)\b", derecha, I)):
                    razones.extend(graves or dentro)
                elif _guarda_secreto(derecha, profundidad, cwd):
                    guardadas.add(asig.group(1).lower())
            continue
        if guardadas:
            sola = re.sub(r"\$\{?(\w+)\}?\.(?:Length|Count)\b", "", etapas[0], flags=I)
            usadas = {m.group(1).lower() for m in re.finditer(r"\$\{?([A-Za-z_]\w*)\}?", sola)} & guardadas
            pal0 = palabras_ps(etapas[0])
            nom0 = pal0[0].lower() if pal0 else ""
            desnuda = re.fullmatch(r"""\s*(?:\$\{?\w+\}?|"[^"]*\$\{?\w+\}?[^"]*")\s*""", sola) is not None
            tapada = any((palabras_ps(x) or [""])[0].lower() in SUMIDEROS_PS | {"set-clipboard", "scb", "clip", "clip.exe"}
                         for x in etapas[1:])
            if usadas and not tapada and (desnuda or nom0 in ECHOS_PS or not re.search(r"-Headers\b", " ".join(etapas), I)):
                razones.append("mostrar la variable donde se guardó una clave la imprime en pantalla.")
        pal = [palabras_ps(e) for e in etapas]
        nombres = [(p[0].lstrip("&.").lower() if p else "") for p in pal]
        for k, (e, ps) in enumerate(zip(etapas, pal)):
            if not ps:
                continue
            nom = nombres[k]
            rest = ps[1:]
            despues = nombres[k + 1:]
            # copiar, empaquetar o leer un almacén de claves (~/.ssh, ~/.aws…): se frena aunque no se vea (como en Bash)
            if (nom in COPIADORES_PS or nom in LECTORES_PS) and any(es_ruta_protegida(_arg_ps(w)) for w in rest):
                razones.append(f"`{ps[0]}` lee o copia un almacén de claves de la persona (llaves SSH, credenciales de la "
                               "nube, de GitHub o de Claude): nadie debe leerlo ni moverlo.")
            a_archivo = any(re.match(r"^[1*]?>{1,2}(?!&)", w) for w in ps)
            if a_archivo or any(d in SUMIDEROS_PS for d in despues):
                continue
            if PLANO_PS.search(e):
                razones.append("eso pasa a texto plano una contraseña o un secreto guardado y lo muestra en pantalla.")
            if nom in EVALUADORES_PS and profundidad < 3:
                razones.extend(analizar_powershell(" ".join(rest), profundidad + 1, cwd))
            if nom in SHELLS_BASH_PS or nom in WSL_PS or _es_programa_de_afuera(nom):
                razones.extend(_bash_desde_ps(nom, ps, cwd))
            archivos = [w for w in rest if es_archivo_secreto(_arg_ps(w))]
            # `Get-Content .env | ForEach-Object { ($_ -split '=')[0] }`: solo los nombres, como `cut -d= -f1`
            solo_nombres_archivo = k + 1 < len(etapas) and re.fullmatch(
                r"""\s*(?:ForEach-Object|%)\s*\{\s*(?:\(\s*\$_\s*-split\s*['"]=['"]\s*(?:,\s*\d+\s*)?\)|\$_\.Split\(\s*['"]=['"]\s*\))"""
                r"""\s*\[0\]\s*\}\s*""", etapas[k + 1], I) is not None
            if nom in LECTORES_PS and archivos and not solo_nombres_archivo \
                    and not (nom in ("select-string", "sls") and any(w.lower() in ("-quiet", "-q") for w in rest)) \
                    and not (nom in ("findstr", "findstr.exe") and any(w.lower() == "/m" for w in rest)):
                razones.append(f"`{ps[0]}` sobre «{archivos[0]}» muestra en pantalla el contenido de un archivo de secretos.")
            elif nom in LECTORES_PS and any(_env_secreta_ps(w) for w in rest):
                razones.append(f"`{ps[0]} env:` muestra el valor de variables de entorno que parecen secretas.")
            elif nom in ("invoke-webrequest", "iwr", "invoke-restmethod", "irm", "curl.exe", "curl", "wget", "wget.exe") \
                    and (subida_secreta(rest) or any(rest[j].lower() in ("-infile", "-inputfile") and j + 1 < len(rest)
                                                      and es_archivo_secreto(rest[j + 1].replace("\\", "/")) for j in range(len(rest)))):
                razones.append(f"`{ps[0]}` manda a otra máquina el contenido de un archivo de secretos.")
            elif nom in POWERSHELLS or nom in ("cmd", "cmd.exe"):
                if profundidad < 3:
                    for j, w in enumerate(rest):
                        if re.fullmatch(r"-e(?:nc(?:odedcommand)?|c)?", w, re.I) and j + 1 < len(rest) and nom in POWERSHELLS:
                            try:
                                razones.extend(analizar_powershell(base64.b64decode(rest[j + 1]).decode("utf-16-le", "replace"),
                                                                   profundidad + 1, cwd))
                            except (binascii.Error, ValueError):
                                razones.append("un comando de PowerShell escondido en base64 que no se puede leer: se frena por las dudas.")
                            break
                        if w.lower() in ("-c", "-command", "/c", "/k") and j + 1 < len(rest):
                            interior = " ".join(rest[j + 1:])
                            razones.extend(analizar_powershell(interior, profundidad + 1, cwd))
                            if nom in ("cmd", "cmd.exe"):
                                razones.extend(analizar_cmd(interior))
                            break
            if nom in LISTAR_PS:
                volcado = any(re.fullmatch(r"(?:-path\s*)?(?:env|variable):[\\/]?\*?", w, re.I) for w in rest)
                puntual = [w for w in rest if re.fullmatch(r"env:[\\/]?([A-Za-z_]\w*)", w, re.I)
                           and re.search(SECRETISH, w, I) and not SUFIJO_NO_SECRETO.search(w)]
                solo_nombres = any(d in SOLO_NOMBRES_PS for d in despues) and any(
                    "name" in " ".join(pal[j + 1]).lower() and "value" not in " ".join(pal[j + 1]).lower()
                    for j in range(k, len(pal) - 1) if nombres[j + 1] in SOLO_NOMBRES_PS)
                if volcado and not solo_nombres:
                    razones.append(f"`{ps[0]} Env:` muestra TODAS las variables del entorno, con sus claves.")
                elif puntual:
                    razones.append("leer una variable de entorno que parece secreta la muestra en pantalla.")
            texto = e
            if re.search(r"GetEnvironmentVariables\s*\(", texto, I):
                razones.append("`GetEnvironmentVariables()` muestra TODAS las variables del entorno, con sus claves.")
            for m in re.finditer(r"""GetEnvironmentVariable\s*\(\s*['"]([^'"]+)['"]""", texto, I):
                if re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1)) and nom not in SUMIDEROS_PS:
                    razones.append("leer una variable de entorno que parece secreta la muestra en pantalla.")
            if re.search(r"File\]::(?:ReadAll\w+|OpenText|ReadLines)\s*\(", texto, I) \
                    and any(es_archivo_secreto(w.replace("\\", "/")) for w in re.findall(r"""['"]([^'"]+)['"]""", texto)):
                razones.append("leer con .NET un archivo de secretos muestra su contenido.")
            for m in re.finditer(r"\$\{?env:([A-Za-z_]\w*)\}?\.(?!Length\b|Count\b|Substring\b)(\w+)\s*\(", texto, I):
                if re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1)) and nom not in SUMIDEROS_PS \
                        and not re.match(r"^\s*\$\w+\s*=", texto):
                    razones.append("mostrar una variable de entorno que parece secreta (clave, token o contraseña) la imprime en pantalla.")
            limpio = re.sub(r"\$\{?env:\w+\}?\.Length", "", texto, flags=I)
            if ".Substring(" not in limpio:
                nombres_env = [m.group(1) for m in re.finditer(r"\$\{?env:([A-Za-z_]\w*)\}?", limpio, I)
                               if re.search(SECRETISH, m.group(1), I) and not SUFIJO_NO_SECRETO.search(m.group(1))]
                # Suelta o dentro de una cadena con comillas DOBLES que es la instrucción entera ("$env:X", "token: $env:X"): PowerShell
                # la imprime igual (L-3 de la 2.ª revisión). Con comillas simples no se expande.
                pelado = re.fullmatch(r"""\s*(?:\$\{?env:\w+\}?|"[^"]*\$\{?env:\w+\}?[^"]*")\s*""", limpio, I) is not None
                if nombres_env and (nom in ECHOS_PS or pelado) and not any(d in ("set-clipboard", "scb", "clip", "clip.exe") for d in despues):
                    razones.append("mostrar una variable de entorno que parece secreta (clave, token o contraseña) la imprime en pantalla.")
            if profundidad < 3:   # $( … ) y ( … ) que no se guardan en una variable: el comando de adentro también corre
                for m in re.finditer(r"\$?\(([^()]*)\)", e):
                    if re.match(r"^\s*\$\w+\s*=\s*$", e[:m.start()]):
                        continue
                    if re.match(r"\s*\.\s*(?:Count|Length)\b", e[m.end():], I):   # (Get-Content .env).Count solo cuenta
                        continue
                    razones.extend(analizar_powershell(m.group(1), profundidad + 1, cwd))
                for m in re.finditer(r"(?<!@)\{([^{}]*)\}", e):   # & { gc .env }, if (…) { … }, % { … }: también corren
                    if not (k > 0 and re.fullmatch(r"\s*(?:ForEach-Object|%)\s*\{[^{}]*\}\s*", e, I)
                            and "$_" in m.group(1) and not re.search(r"Get-Content|\bgc\b|\btype\b|\bcat\b", m.group(1), I)):
                        razones.extend(analizar_powershell(m.group(1), profundidad + 1, cwd))
            if nom in ("start-process", "saps", "start") and profundidad < 3:
                lanzado = [w for j, w in enumerate(rest) if not w.startswith("-")
                           and not (j and rest[j - 1].lower() in ("-workingdirectory", "-redirectstandardoutput",
                                                                   "-redirectstandarderror", "-redirectstandardinput",
                                                                   "-windowstyle", "-verb", "-credential"))]
                if lanzado:
                    palabras = [lanzado[0]] + " ".join(lanzado[1:]).replace(",", " ").split()
                    n0 = palabras[0].lower().replace("\\", "/").split("/")[-1]
                    if n0 in LECTORES_PS or n0 in POWERSHELLS or n0 in ("cmd", "cmd.exe"):
                        razones.extend(analizar_powershell(" ".join(palabras), profundidad + 1, cwd))
                    else:
                        razones.extend(_bash_desde_ps(n0, palabras, cwd))
    salida = []
    for r in razones:
        if r not in salida:
            salida.append(r)
    return salida


def analizar_lectura(herramienta, ti, cwd):
    """Read y Grep: las herramientas de archivos de Claude, que el análisis de comandos de Bash no ve."""
    if herramienta == "Read":
        ruta = ti.get("file_path") or ""
        if es_ruta_secreta(ruta, cwd):
            nombre = str(ruta).replace("\\", "/").rstrip("/").split("/")[-1] or ruta
            return [f"leer «{nombre}» muestra el contenido de un archivo de secretos."]
        return []
    # Grep: solo «content» muestra líneas; «files_with_matches» (el de siempre) y «count» no muestran valores
    if (ti.get("output_mode") or "files_with_matches") != "content":
        return []
    if es_ruta_secreta(ti.get("path") or "", cwd) or glob_secreto(ti.get("glob") or "") \
            or contiene_almacen(ti.get("path") or cwd or "", cwd):
        return ["buscar en modo «content» dentro de un archivo de secretos muestra la línea con el valor. "
                "Para saber si existe, buscá en modo «count» o «files_with_matches»."]
    return []


CLAVE_CONOCIDA = (
    (r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----", "un bloque de llave privada"),
    (r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}", "una clave de GitHub"),
    (r"\bglpat-[A-Za-z0-9_-]{16,}", "una clave de GitLab"),
    (r"\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-(?:proj-|live-)?[A-Za-z0-9_-]{32,}", "una clave de API (sk-…)"),
    (r"\b(?:sk|rk|pk)_live_[A-Za-z0-9]{16,}", "una clave live de Stripe"),
    (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", "una clave de acceso de AWS"),
    (r"\bxox[abprs]-[A-Za-z0-9-]{10,}", "un token de Slack"),
    (r"\bAIza[0-9A-Za-z_-]{35}\b", "una clave de Google"),
    (r"\bshp(?:at|ca|pa|ss)_[A-Za-z0-9]{24,}", "un token de Shopify"),
    (r"\bEAA[A-Za-z0-9]{60,}", "un token de Meta"),
    (r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", "un token JWT"),
)
ASIGNACION = re.compile(r"""^\s*(?:export\s+)?["']?([A-Za-z_][\w.-]*)["']?\s*[:=]\s*(.*?)\s*,?\s*$""")
RELLENO = re.compile(r"""^(?:|x+|\*+|\.+|-+|_+|0+|changeme|change[-_]?me|todo|tbd|null|none|nil|undefined|true|false
    |dummy|test|secret|password|pass|token|key|replace[-_ ]?me|<[^>]*>|\$\{?[^}]*\}?|\{\{.*\}\}|%[^%]*%)$""", I | re.X)
RELLENO_EN_MEDIO = re.compile(r"example|placeholder|change[-_]?me|your[-_ ]|my[-_ ]?(?:key|token|secret)|dummy|fake|sample"
                              r"|xxxx|\.\.\.|localhost|127\.0\.0\.1|insert|replace|ejemplo|reemplaz|pon[-_ ]?aca|tu[-_ ]?(?:clave|token)|complet", I)
URL_CON_CLAVE = re.compile(r"\b[a-z][a-z0-9+.-]*://([^:/@\s]+):([^@\s]+)@([^/\s:?#]+)", I)


def entropia(v):
    from math import log2
    return -sum(v.count(c) / len(v) * log2(v.count(c) / len(v)) for c in set(v)) if v else 0.0


def es_valor_real(valor):
    """¿el valor de una variable que parece secreta tiene pinta de ser real y no de relleno? (heurística)"""
    v = valor.strip().strip("'\"").strip()
    if not v or RELLENO.match(v) or RELLENO_EN_MEDIO.search(v) or re.search(r"\s", v):
        return False
    clases = sum(bool(re.search(r, v)) for r in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    return (len(v) >= 16 and clases >= 2 and entropia(v) >= 3.0) or (len(v) >= 10 and clases >= 3 and entropia(v) >= 3.0)


def claves_reales(texto):
    """→ lista de (n.º de línea, descripción SIN el valor) de lo que parece una clave real dentro del texto."""
    hallazgos = []
    for n, linea in enumerate(str(texto).splitlines(), 1):
        motivo = ""
        for patron, nombre in CLAVE_CONOCIDA:
            m = re.search(patron, linea)
            if m and not RELLENO_EN_MEDIO.search(m.group(0)):
                motivo = f"algo con forma de {nombre}"
                break
        if not motivo:
            u = URL_CON_CLAVE.search(linea)
            if u and not re.search(r"localhost|127\.0\.0\.1|\[::1\]|\.local$|\.test$", u.group(3), I) \
                    and es_valor_real(u.group(2)) and not RELLENO_EN_MEDIO.search(u.group(0)):
                motivo = "una dirección con usuario y contraseña de un servidor que no es local"
        if not motivo:
            a = ASIGNACION.match(linea)
            if a and re.search(SECRETISH, a.group(1), I) and not SUFIJO_NO_SECRETO.search(a.group(1)):
                valor = a.group(2)
                if valor[:1] not in ("'", '"'):
                    valor = re.split(r"\s+#", valor)[0]
                if es_valor_real(valor):
                    motivo = f"un valor que parece real en la variable {a.group(1)}"
        if motivo:
            hallazgos.append((n, motivo))
    return hallazgos


def textos_escritos(herramienta, ti):
    """Lo que Write / Edit / MultiEdit van a dejar en el archivo (solo lo nuevo)."""
    if herramienta == "Write":
        return [ti.get("content")]
    if herramienta == "Edit":
        return [ti.get("new_string")]
    return [e.get("new_string") for e in (ti.get("edits") or []) if isinstance(e, dict)]


def analizar_escritura(herramienta, ti, cwd):
    """Write / Edit / MultiEdit sobre un archivo de secretos: solo si lo escrito parece una clave real. → motivos.
    Las plantillas (.example, .sample…) no son archivos de secretos para es_ruta_secreta: pasan sin mirar nada."""
    if not es_ruta_secreta(ti.get("file_path") or "", cwd):
        return []
    motivos = []
    for t in textos_escritos(herramienta, ti):
        if isinstance(t, str):
            motivos += [f"línea {n}: {m}" for n, m in claves_reales(t)]
    return motivos[:10]


def preguntar(ti, motivos):
    nombre = str(ti.get("file_path") or "").replace("\\", "/").rstrip("/").split("/")[-1]
    texto = [f"Estás por escribir en «{nombre}» (un archivo de secretos) algo que parece una clave real:"]
    texto += ["  · " + m for m in motivos]
    texto += ["", "Si es un valor de relleno, dejalo vacío o poné `changeme` / `<tu-clave>`. Si es una clave de verdad, "
              "la carga la persona dueña de la cuenta, directamente en el archivo: Claude no la escribe "
              "(el texto de esta acción queda guardado en el historial de la conversación). ¿Seguimos igual?"]
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": "\n".join(texto)}}))


def main():
    data = None
    try:
        data = json.loads((sys.stdin.buffer.read().decode("utf-8", "replace") if hasattr(sys.stdin, "buffer") else sys.stdin.read()))
        herramienta = data.get("tool_name")
        ti = data.get("tool_input") or {}
        if herramienta == "Bash":
            cmd = ti.get("command") or ""
            if not cmd.strip():
                return 0
            razones = analizar(cmd, 0, data.get("cwd") or "")
        elif herramienta == "PowerShell":
            cmd = ti.get("command") or ""
            if not cmd.strip():
                return 0
            razones = analizar_powershell(cmd, 0, data.get("cwd") or "")
        elif herramienta in ("Read", "Grep"):
            razones = analizar_lectura(herramienta, ti, data.get("cwd") or "")
        elif herramienta in ("Write", "Edit", "MultiEdit"):
            motivos = analizar_escritura(herramienta, ti, data.get("cwd") or "")
            if motivos:
                preguntar(ti, motivos)
            return 0
        else:
            return 0
    except Exception:
        # Lo que una skill ejecuta al cargarse nadie lo vio antes: si el freno se rompe, ese comando no corre.
        if isinstance(data, dict) and data.get("hook_event_name") == "PreSkillShellCommand":
            sys.stderr.write("El freno de contraseñas falló al revisar este comando de la skill, así que no se ejecutó.\n")
            return 2
        return 0
    if not razones:
        return 0
    texto = ["Frené esta acción porque puede mostrar una contraseña, una llave o un token en pantalla "
             "(y quedaría guardado en el historial de la conversación) o mandarlo a otra máquina:"]
    texto += ["  · " + r for r in razones]
    texto += ["",
              "Formas seguras:",
              "  · ¿existe la variable? → grep -c '^NOMBRE=' archivo   (cuenta, no muestra el valor)",
              "  · ¿qué variables tiene? → cut -d= -f1 archivo   (solo los nombres)",
              "  · ¿anda la llave? → probala con un pedido que solo devuelva el estado (curl -s -o /dev/null -w '%{http_code}' …)",
              "  · ¿cuál es? → mostrá solo el largo o las últimas 4 letras: echo \"largo=${#NOMBRE} …${NOMBRE: -4}\"",
              "Las claves las carga la persona dueña de la cuenta; Claude no las lee ni las escribe. "
              "Si de verdad hace falta verlas, pedíselo a ella."]
    motivo = "\n".join(texto)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": motivo}}))
    sys.stderr.write(motivo + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
