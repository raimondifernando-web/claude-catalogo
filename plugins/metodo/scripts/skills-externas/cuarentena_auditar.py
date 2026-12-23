#!/usr/bin/env python3
"""cuarentena_auditar.py <carpeta-work-de-la-cuarentena> — PROTOTIPO. Solo lectura sobre la cuarentena y sobre ~/.claude.
Para cada skill traída a <work>/.claude/skills/<n>: auditor oficial nuestro + controles extra + comparación con lo que ya tenemos
+ auditorías públicas de skills.sh. Escribe un informe en Markdown por stdout. No instala nada ni toca el ecosistema.
Disparador: lo corre cuarentena-skills justo después de traer los candidatos (paso 3 del flujo)."""
import glob, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request
from pathlib import Path

# Windows: la consola usa cp1252 y los acentos / ⛔ rompían o ensuciaban la salida; se fuerza UTF-8 (como en los demás scripts).
for _flujo in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HOME = Path.home()
CFG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude")


def _version(ruta):
    """(0, 88, 10) para …/cache/<catálogo>/<plugin>/0.88.10/skills/…: se compara por número, no por orden alfabético."""
    for parte in reversed(Path(ruta).parts):
        if re.match(r"[0-9]+(\.[0-9]+)+", parte):
            return tuple(int(n) for n in re.findall(r"[0-9]+", parte))
    return ()


def _primero(*candidatos):
    """El primer candidato que exista; si un candidato tiene varias versiones guardadas, la más nueva."""
    for c in candidatos:
        for x in sorted(glob.glob(str(c)), key=_version, reverse=True):
            if Path(x).is_file():
                return Path(x)
    return None


# El auditor oficial (skill skill-security-auditor) vive en ~/.claude/skills o, en un cliente, en la caché de un plugin.
AUDITOR = _primero(CFG / "skills/skill-security-auditor/scripts/skill_security_auditor.py",
                   CFG / "plugins/cache/*/*/*/skills/skill-security-auditor/scripts/skill_security_auditor.py")
# repetidos.py (comparación por descripción) es opcional: se indica con REPETIDOS_PY; si no está, se compara por nombre.
REPETIDOS = _primero(os.environ.get("REPETIDOS_PY") or "/no-existe", Path(__file__).resolve().parent / "repetidos.py")
CODE = {".py", ".sh", ".bash", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".rb", ".pl", ".ps1", ".bat", ".swift", ".go", ".rs"}
TEXT = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".xml", ".html", ".css", ".svg", ".toml", ""}
AUDITADO = {".py", ".sh", ".bash", ".js", ".ts", ".mjs", ".cjs", ".md"}   # los que abre el auditor de base-segura; el resto lo lee la persona


def es_codigo(p):
    """Por la extensión, o porque el sistema lo correría igual: empieza con «#!» o tiene permiso de ejecución (en Windows ese permiso no existe)."""
    if p.suffix.lower() in CODE:
        return True
    try:
        with open(p, "rb") as f:
            inicio = f.read(5)
        return inicio.startswith((b"#!", b"\xef\xbb\xbf#!")) or (os.name != "nt" and bool(p.stat().st_mode & 0o111))
    except OSError:
        return True   # no se pudo mirar: se lee


# Archivos que un test runner / gestor de paquetes ejecutaría solo (vector Gecko). Los que corren código bloquean siempre;
# `package.json` y `*.config.<json|yaml|toml>` solo bloquean si pueden ejecutar algo (ver peligroso_por_contenido).
TESTISH = re.compile(r"(\.test\.|\.spec\.|^conftest\.py$|^__tests__$|^tests?$|\.config\.(js|cjs|mjs|ts|py)$|^pyproject\.toml$|^Makefile$|^setup\.py$|^tox\.ini$)", re.I)   # en Mac y Windows «Package.json» y «package.json» son el mismo archivo


def peligroso_por_contenido(p):
    """package.json solo es un riesgo si declara scripts/bin/dependencias (npm podría ejecutarlos); como dato puro no."""
    if p.name.lower() != "package.json":
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return "package.json ilegible o inválido"
    claves = [k for k in ("scripts", "bin", "dependencies", "devDependencies", "optionalDependencies", "peerDependencies") if d.get(k)]
    return f"package.json con {', '.join(claves)} (npm podría ejecutarlo)" if claves else None


PIPE_SH = re.compile(r"(curl|wget)[^\n|]*\|\s*(sudo\s+)?(ba|z)?sh|base64\s+(-d|--decode)[^\n]*\|\s*(ba|z)?sh|\beval\s*\$\(", re.I)
INSTALL = re.compile(r"\b(npm (i|install)|pip3? install|brew install|npx [@\w/.-]+|curl [^\n]*-o|apt(-get)? install|gem install|go install|cargo install)\b")
SECRETISH = re.compile(r"\b([A-Z][A-Z0-9_]*(API_KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*)\b")
# M2: lo que corre solo al cargar la skill. `!` + orden entre comillas invertidas (no el signo «`!`» nombrado en un texto) o bloque ```!
ORDEN_AL_CARGAR = re.compile(r"(?<!`)!`[^`]{1,2000}`|(?:`{3,}|~{3,})[ \t]*!")
# Permiso que en la práctica es «cualquier comando»: Bash/PowerShell sin límite, o limitado a un programa que corre otros.
BASH_LIBRE = re.compile(r"\b(?:Bash|PowerShell)\b(?!\()|\b(?:Bash|PowerShell)\([:*\s]*\)|\b(?:Bash|PowerShell)\(\s*(?:[^\s():]*/)?"
                        r"(?:sh|bash|zsh|dash|fish|python[\d.]*|node|deno|bun|perl|ruby|php|osascript|env|sudo|xargs|eval|exec|command|npx|uvx?|pwsh|powershell)\b")
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def correr_auditor(skill_dir):
    """(veredicto, hallazgos CRITICAL y HIGH, motivo). Lee el JSON del auditor, no su texto. Falla cerrado: si algo falta o no cierra
    (veredicto, cuentas, código de salida), el veredicto es None y el motivo dice por qué."""
    try:
        r = subprocess.run([sys.executable, "-I", str(AUDITOR), "--json", str(skill_dir)], capture_output=True, encoding="utf-8", errors="replace", timeout=300)
        d = json.loads(r.stdout)
        veredicto, cuenta = d["verdict"], d["summary"]
        hall = [(h["severity"], h["category"], h["file"], h["line"]) for h in d["findings"] if h["severity"] != "INFO"]
        if r.returncode != {"PASS": 0, "FAIL": 1, "WARN": 2}[veredicto] or cuenta["critical"] + cuenta["high"] != len(hall) or (veredicto == "PASS" and hall):
            return None, [], "su resultado no cierra"
        return veredicto, hall, None
    except Exception as e:
        return None, [], type(e).__name__


def una_linea(texto):
    """Un nombre de archivo o un texto de la skill no puede agregar renglones al informe ni esconder caracteres."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape", "replace").decode("ascii") for c in str(texto))


# --- SkillSpector (NVIDIA, Apache-2.0): SEGUNDO escáner, opcional. Suma una opinión; nunca baja un hallazgo del auditor.
# Disparador: encadenado (lo corre esta cuarentena, que a su vez dispara la skill buscar-skill-externa). Lo instala
# skillspector-instalar.sh la primera vez que se trae una skill, solo si hay `uv`; si no está, se saltea y el informe lo dice.
# Siempre --no-llm (sin eso manda el texto de la skill a NVIDIA), solo sobre la carpeta local, con entorno vacío y HOME temporal.
# Se lee el JSON, nunca el código de salida: CAUTION sale con 0 y, en la v2.13.9, un hallazgo HIGH puede venir con «SAFE».
SS_VERSION = "2.13.9"
SS_COMMIT = "9af01233e8f77a83c230829787e243e56d5c24e7"
SS_LOCK_SHA256 = "ca01669235640b076e85c32cfbc0960fcb85af51807ef52f382d9a39267602d3"
SS_DIR = CFG / "metodo" / "cuarentena-skillspector"
SS_SEV = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def skillspector():
    """(ruta del ejecutable, None) si está instalado y coincide con lo fijado; (None, motivo) si no."""
    if os.environ.get("METODO_SKILLSPECTOR") == "0" or (CFG / "metodo" / "cuarentena-skillspector.apagado").exists():
        return None, "apagado a propósito"
    if os.name == "nt" or sys.platform.startswith(("win", "cygwin", "msys")):
        return None, "no se usa en Windows (solo está probado en Mac y Linux)"
    exe, src = SS_DIR / "src/.venv/bin/skillspector", SS_DIR / "src"
    if not ((SS_DIR / "ORIGEN.txt").is_file() and exe.is_file()):
        return None, "no instalado"
    try:
        lock = hashlib.sha256((src / "uv.lock").read_bytes()).hexdigest()
    except OSError:
        return None, "instalación incompleta (borrá la carpeta y se reinstala sola)"
    head, limpio = _estado_src(src)
    if head != SS_COMMIT or lock != SS_LOCK_SHA256:
        return None, f"la instalación no coincide con la versión fijada {SS_VERSION} ({SS_COMMIT[:7]}): NO se usó"
    if not limpio:
        return None, "el código de SkillSpector instalado cambió desde que se instaló (git status no está limpio): NO se usó"
    # Límite conocido: el entorno .venv (dependencias) no se vuelve a verificar en cada corrida; se verificó al instalar con uv.lock.
    # Quien puede escribir en la carpeta de configuración de Claude ya puede cambiar mucho más que esto.
    return exe, None


def _estado_src(src):
    """(commit del código instalado, True si no tiene cambios). Con git si está; sin git, solo se lee .git/HEAD (sin chequeo de cambios)."""
    git = shutil.which("git", path="/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin")
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "HOME": str(src)}
    if git:
        try:
            h = subprocess.run([git, "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True, env=env, timeout=30)
            st = subprocess.run([git, "-C", str(src), "status", "--porcelain"], capture_output=True, text=True, env=env, timeout=60)
            if h.returncode == 0 and st.returncode == 0:
                return h.stdout.strip(), st.stdout.strip() == ""
        except (OSError, subprocess.TimeoutExpired):
            pass
        return None, False
    try:
        return (src / ".git/HEAD").read_text(encoding="utf-8").strip(), True
    except OSError:
        return None, False


def correr_skillspector(exe, skill_dir, salida):
    """Corre el escaneo estático y devuelve (dict del JSON, None) o (None, error). Nunca lanza excepción."""
    tmp = Path(tempfile.mkdtemp(prefix="ss-home-"))
    try:
        r = subprocess.run([str(exe), "scan", str(skill_dir), "--no-llm", "--format", "json", "--output", str(salida)],
                           env={"PATH": "/usr/bin:/bin", "HOME": str(tmp), "TMPDIR": str(tmp), "NO_COLOR": "1"},
                           capture_output=True, text=True, timeout=600, cwd=str(tmp))
        if not Path(salida).is_file():
            return None, f"no dejó informe (código {r.returncode}): {(r.stderr or r.stdout).strip()[-200:]}"
        return json.loads(Path(salida).read_text(encoding="utf-8")), None
    except subprocess.TimeoutExpired:
        return None, "tardó más de 10 minutos"
    except (OSError, ValueError) as e:
        return None, f"falló: {str(e)[:120]}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def resumen_skillspector(d):
    """(línea de veredicto, lo que pide lectura, lo informativo). HIGH/CRITICAL piden lectura (diseño: si cualquiera de los dos escáneres
    marca HIGH o más, no pasa sin lectura); MEDIUM y LOW se informan agrupados: sobre las 165 skills del catálogo (2026-12-07) MEDIUM o
    más marcaba 77 y HIGH o más 50, contra 22 del auditor. Falla cerrado: lo que no se entiende pide lectura."""
    leer, info = [], []
    if not isinstance(d, dict):
        return "SkillSpector: informe ilegible", ["el informe de SkillSpector no se pudo leer"], []
    meta, ra, comp = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("metadata", "risk_assessment", "analysis_completeness"))
    if not isinstance(d.get("issues") or [], list):
        leer.append("SkillSpector trajo la lista de hallazgos con forma inesperada"); d = dict(d, issues=[])
    if meta.get("llm_requested") or meta.get("inference_usage"):
        leer.append("SkillSpector dice que usó un modelo de IA: no debería (se corre con --no-llm); revisar")
    if meta.get("skillspector_version") not in (None, SS_VERSION):
        leer.append(f"SkillSpector informó la versión {meta.get('skillspector_version')}, la fijada es {SS_VERSION}")
    if not d.get("execution_successful", False):
        leer.append("SkillSpector no terminó bien su revisión")
    # «incompleto» sale siempre que el análisis con IA está apagado (a propósito): solo se informa lo que la parte estática no leyó.
    parciales = [e for e in comp.get("ledger_exceptions") or [] if isinstance(e, dict) and e.get("phase") != "llm"]
    if parciales:
        info.append(f"cobertura parcial de la parte estática ({len(parciales)} aviso(s), p. ej. {parciales[0].get('reason_code', '?')}): "
                    "esos archivos los cubre solo el auditor y la lectura")
    resto, n_ver = {}, 0
    for i in d.get("issues") or []:
        if not isinstance(i, dict):
            leer.append("SkillSpector trajo un hallazgo con forma inesperada"); continue
        loc = i.get("location") if isinstance(i.get("location"), dict) else {}
        sev = str(i.get("severity", "?")).upper()
        donde = f"{loc.get('file', '?')}:{loc.get('start_line', '?')}"
        if SS_SEV.get(sev, 4) >= SS_SEV["HIGH"]:
            n_ver += 1
            leer.append(f"{sev} {i.get('id', '?')} {i.get('pattern') or i.get('category') or ''} en {donde}")
        else:
            resto.setdefault((sev, i.get("id", "?")), []).append(donde)
    if n_ver > 12:
        leer = leer[:len(leer) - n_ver + 12] + [f"… y {n_ver - 12} hallazgo(s) HIGH/CRITICAL más en ss-<skill>.json de la cuarentena"]
    for (sev, id_), donde in sorted(resto.items(), key=lambda x: (-SS_SEV.get(x[0][0], 0), -len(x[1]))):
        info.append(f"{sev} {id_} ×{len(donde)} ({', '.join(donde[:3])}{' …' if len(donde) > 3 else ''})")
    linea = (f"SkillSpector {SS_VERSION} (estático, sin IA): {len(d.get('issues') or [])} hallazgo(s), peor {ra.get('max_issue_severity') or 'ninguno'}"
             f" · su recomendación «{ra.get('recommendation', '?')}» no se usa para decidir (puede decir SAFE con un HIGH): cuenta cada hallazgo")
    return linea, leer, info


def frontmatter(texto):
    m = re.match(r"---\n(.*?)\n---", texto, re.S)
    if not m:
        return None, "sin encabezado"
    try:
        try:
            import yaml
        except ImportError:   # «-I» no mira los paquetes que instalaste solo para tu usuario
            import site
            sys.path.append(site.getusersitepackages())
            import yaml
        d = yaml.safe_load(m.group(1))
        return (d if isinstance(d, dict) else None), (None if isinstance(d, dict) else "encabezado no es un mapa")
    except Exception as e:
        return None, f"YAML inválido: {str(e)[:80]}"


def cargar_repetidos():
    if REPETIDOS is None:
        return None
    spec = importlib.util.spec_from_file_location("repetidos_mod", REPETIDOS)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['repetidos_mod'] = mod
    spec.loader.exec_module(mod)
    return mod


class _Pz:
    def __init__(self, name, origin):
        self.name, self.origin, self.description = name, origin, ""


def locales(rep):
    if rep is None:  # sin repetidos.py: solo nombres de skills ya instaladas
        out = [_Pz(p.parent.name, "personal") for p in CFG.glob("skills/*/SKILL.md")]
        out += [_Pz(p.parent.name, "plugin") for p in CFG.glob("plugins/cache/*/*/*/skills/*/SKILL.md")]
        return out
    piezas = list(rep.recolectar_skills_personales(set()))
    try:
        piezas += rep.recolectar_piezas_de_plugins(rep.leer_settings())
    except Exception:
        pass
    return piezas


def parecidas(rep, cand, piezas, n=3):
    if rep is None or cand is None:
        return []
    textos = [rep.tokenizar(p.name + " " + p.description) for p in piezas] + [rep.tokenizar(cand.name + " " + cand.description)]
    vec = rep.construir_vectores_tfidf(textos)
    c = vec[-1]
    out = sorted(((rep.similitud_coseno(c, vec[i]), piezas[i]) for i in range(len(piezas))), key=lambda x: -x[0])[:n]
    return [(round(s, 2), p.name, p.origin) for s, p in out]


def publicas(source, skill):
    try:
        u = "https://www.skills.sh/tele/audit?" + urllib.parse.urlencode({"source": source, "skills": skill})
        d = json.load(urllib.request.urlopen(u, timeout=15)).get(skill, {})
        return " ".join(f"{k}:{v.get('risk')}" for k, v in d.items()) or "sin datos"
    except Exception:
        return "n/d"


def enlaces_borrados():
    """[(ruta, destino)] de los enlaces simbólicos que cuarentena-skills.sh borró ANTES de copiar (CUARENTENA_ENLACES: una línea JSON por
    enlace). Una línea que no se entiende cuenta igual como enlace (falla cerrado)."""
    f = os.environ.get("CUARENTENA_ENLACES")
    if not f or not Path(f).is_file():
        return []
    out = []
    for l in Path(f).read_text(encoding="utf-8", errors="replace").splitlines():
        if not l.strip():
            continue
        try:
            d = json.loads(l)
            out.append((str(d.get("ruta", "?")), str(d.get("destino", "?"))))
        except (ValueError, AttributeError):
            out.append((l, "?"))
    return out


def escapar(texto):
    """Un nombre que viene de la fuente, mostrado sin que pueda armar markdown ni órdenes: entre comillas JSON (saltos de línea,
    caracteres invisibles y no ASCII escapados) y entre backticks, sin backticks adentro."""
    return "`" + json.dumps(texto, ensure_ascii=True).replace("`", "\\u0060") + "`"


def auditar(skill_dir, lock, rep, piezas):
    nombre = skill_dir.name
    bloquea, leer, info, ejecuta = [], [], [], []
    # F6: una carpeta de skill que ES un enlace simbólico se bloquea sin entrar (rglob leería archivos de afuera)
    if skill_dir.is_symlink():
        return (f"### {una_linea(nombre)}  ·  fuente `{una_linea(lock.get(nombre, {}).get('source', '?'))}`\n**Decisión del filtro:** NO ENTRA (bloqueo automático)\n"
                f"- ⛔ la carpeta de la skill es un enlace simbólico -> {una_linea(os.readlink(skill_dir))} (no se la recorrió)")
    # F1 / L-5: si la fuente traía CUALQUIER enlace simbólico, se bloquean todas las skills: no se puede saber con certeza a cuál
    # pertenecía cada uno (la carpeta instalada puede llamarse distinto que en el repo). La lista va escapada al final del informe.
    enl = enlaces_borrados()
    if enl:
        bloquea.append(f"la fuente traía {len(enl)} enlace(s) simbólico(s) (se borraron antes de copiar; ver la lista al final): "
                       "se bloquea toda la traída")
    archivos = [p for p in skill_dir.rglob("*") if p.is_file() or p.is_symlink()]
    # 1) controles estructurales
    for p in archivos:
        rel = p.relative_to(skill_dir)
        if p.is_symlink():
            bloquea.append(f"symlink: {rel} -> {os.readlink(p)}")
        elif any(TESTISH.search(part) for part in rel.parts):
            bloquea.append(f"archivo de pruebas/config que un test runner ejecutaría solo (vector Gecko): {rel}")
        elif peligroso_por_contenido(p):
            bloquea.append(f"{peligroso_por_contenido(p)} (vector Gecko): {rel}")
        elif p.suffix.lower() in CODE:
            leer.append(f"código ejecutable: {rel} ({p.stat().st_size} B)")
        elif p.suffix.lower() not in TEXT:
            bloquea.append(f"archivo no-texto: {rel}")
        elif es_codigo(p):
            leer.append(f"código ejecutable aunque el nombre no lo diga: {rel} ({p.stat().st_size} B)")
        if p.name.startswith(".") and p.name != ".gitkeep":
            leer.append(f"archivo oculto: {rel}")
        if p.name.lower() in ("claude.md", "claude.local.md", "agents.md", "gemini.md", ".cursorrules"):
            leer.append(f"archivo de instrucciones para agentes dentro de la skill: {rel}")
        if p.name.lower() in ("hooks.json", "settings.json", "settings.local.json", ".mcp.json"):
            bloquea.append(f"configuración que cambiaría el comportamiento del agente: {rel}")
    sin_auditar = sorted(str(p.relative_to(skill_dir)) for p in archivos if not p.is_symlink() and p.suffix.lower() not in AUDITADO)
    if sin_auditar:
        leer.append(f"{len(sin_auditar)} archivo(s) que el auditor no abre: " + ", ".join(sin_auditar))
    skill_md = skill_dir / "SKILL.md"
    texto = skill_md.read_text(encoding="utf-8", errors="replace") if skill_md.is_file() else ""
    fm, err = frontmatter(texto)
    if not skill_md.is_file():
        bloquea.append("no tiene SKILL.md")
    elif err:
        bloquea.append(f"encabezado de SKILL.md: {err} (rompe el marketplace: catalogo-check lo frenaría)")
    else:
        desc = str(fm.get("description", ""))
        if len(desc) > 1024:
            bloquea.append(f"description de {len(desc)} caracteres (>1024)")
        if fm.get("name") and fm["name"] != nombre:
            leer.append(f"name del encabezado ({fm['name']}) ≠ carpeta ({nombre})")
        for clave in fm:
            if str(clave).strip().lower() == "hooks":
                ejecuta.append("el encabezado trae `hooks`: comandos que corren solos")
        at = " ".join(str(v) for k, v in fm.items() if str(k).strip().lower().replace("_", "-") == "allowed-tools")
        if BASH_LIBRE.search(at) or re.search(r"(?<![^\s\[',\"])\*(?![^\s\]',\"])", at):
            ejecuta.append(f"allowed-tools con Bash sin restringir: {at}")
    # 2) texto completo: patrones peligrosos, instalaciones, hosts, secretos
    corpus = ""
    for p in archivos:
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in TEXT | CODE:
            corpus += f"\n#### {p.relative_to(skill_dir)}\n" + p.read_text(encoding="utf-8", errors="replace")
    ordenes = sorted(set(m.group(0).strip()[:60] for m in ORDEN_AL_CARGAR.finditer(corpus)))
    if ordenes:
        ejecuta.append("órdenes que corren al cargar la skill: " + "; ".join(ordenes[:4]))
    leer.extend(ejecuta)
    for m in PIPE_SH.finditer(corpus):
        bloquea.append(f"descarga-y-ejecuta / eval: «{m.group(0)[:70]}»")
    inst = sorted(set(m.group(0) for m in INSTALL.finditer(corpus)))
    if inst:
        leer.append("instrucciones de instalar cosas: " + "; ".join(inst[:6]))
    hosts = sorted(set(h.lower().rstrip(".") for h in URL.findall(corpus)))
    if hosts:
        info.append(f"{len(hosts)} dominios mencionados: " + ", ".join(hosts[:12]) + (" …" if len(hosts) > 12 else ""))
    sec = sorted(set(m.group(1) for m in SECRETISH.finditer(corpus)))
    if sec:
        leer.append("pide/menciona credenciales (por nombre): " + ", ".join(sec[:6]))
    # 3) auditor oficial nuestro (lee cada hallazgo contra el propósito: acá solo se listan)
    veredicto, hall, motivo_aud = correr_auditor(skill_dir) if AUDITOR else (None, [], None)
    hall_txt = [f"{sev} {cat} en {Path(f).name}{':' + str(l) if l else ''}" for sev, cat, f, l in hall]
    if not AUDITOR:
        leer.append("no encontré el auditor de seguridad: leela entera antes de decidir")
    elif veredicto is None:
        leer.append(f"no pude leer todo el resultado del auditor ({motivo_aud}): leela entera antes de decidir")
    elif veredicto != "PASS":
        leer.append("el auditor no la aprobó: leé cada hallazgo antes de decidir")
    # 3a) barrido de texto (órdenes escondidas, caracteres invisibles…): lo que marque, en cualquier tipo de archivo, pide lectura. El detalle va al final del informe
    try:
        b = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parent / "barrido.py"), str(skill_dir)], capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        limpio = b.returncode == 0 and b.stdout.splitlines()[-1:] == ["  sin hallazgos"]
    except Exception:
        limpio = False
    if not limpio:
        leer.append("el barrido de texto marcó algo o no terminó: está al final del informe")
    # 3b) SkillSpector (segundo escáner, opcional): sus hallazgos HIGH o CRITICAL piden lectura; nunca quita nada de lo anterior
    exe, motivo = skillspector()
    if exe:
        salida_ss = skill_dir.parents[2] / f"ss-{nombre}.json"
        salida_ss.unlink(missing_ok=True)
        d, err = correr_skillspector(exe, skill_dir, salida_ss)
        if not err:
            try:
                ss_linea, ss_leer, ss_info = resumen_skillspector(d)
            except Exception as e:   # falla cerrado: un informe que no se entiende pide lectura y no tira el resto
                err = f"informe con forma inesperada ({type(e).__name__})"
        if err:
            ss_linea = f"SkillSpector: no pudo revisar ({err}) — solo vale el auditor + controles propios"
            leer.append(f"SkillSpector no pudo revisar esta skill: {err}")
        else:
            leer.extend(f"SkillSpector: {x}" for x in ss_leer)
            info.extend(f"SkillSpector: {x}" for x in ss_info)
    else:
        ss_linea = f"SkillSpector: {motivo} (solo auditor + controles propios)"
    # 4) repetidos
    pieza = rep.construir_pieza_skill(skill_md, "cuarentena") if (rep and skill_md.is_file()) else None
    par = parecidas(rep, pieza, piezas) if pieza else []
    mismo_nombre = [p.origin for p in piezas if p.name == nombre]
    # 5) tamaño
    tot = sum(p.stat().st_size for p in archivos if p.is_file() and not p.is_symlink())
    src = os.environ.get("CUARENTENA_FUENTE") or lock.get(nombre, {}).get("source", "?")
    # solo con un repo de GitHub: si la fuente es una carpeta o un git privado, su nombre no sale de la computadora
    pub = publicas(src, nombre) if os.environ.get("CUARENTENA_FUENTE") else "n/d"
    solo_texto = not ejecuta and not any(es_codigo(p) for p in archivos if p.is_file() and not p.is_symlink())
    if bloquea:
        dec = "NO ENTRA (bloqueo automático)"
    elif leer or hall_txt:
        dec = "ENTRA SOLO TRAS LECTURA HUMANA de lo marcado"
    else:
        dec = "LIMPIA para el siguiente paso (lectura + OK de la persona)"
    r = [f"### {nombre}  ·  fuente `{src}`", f"**Decisión del filtro:** {dec}",
         f"- Tipo: {'puro texto (puede ir por camino 3 de XVI si se lee entero)' if solo_texto else 'CON CÓDIGO (necesita camino 1 o 2 de XVI)'} · {len(archivos)} archivos · {tot/1024:.0f} KB ≈ {tot//4//1000} K tokens para leerla entera",
         f"- Auditor `skill-security-auditor`: { {'PASS': '✅ PASS', 'WARN': '⚠️ WARN', 'FAIL': '❌ FAIL'}[veredicto] if veredicto else ('NO ENCONTRADO: solo valen los controles de esta cuarentena' if not AUDITOR else 'SIN VEREDICTO')}" + (" — hallazgos: " + "; ".join(hall_txt[:6]) if hall_txt else ""),
         f"- {ss_linea}",
         f"- Auditorías públicas skills.sh (orientativas, discrepan): {pub}"]
    for b in bloquea:
        r.append(f"- ⛔ {b}")
    for l in leer:
        r.append(f"- 👁 leer: {l}")
    for i in info:
        r.append(f"- ℹ {i}")
    r.append(f"- Ya tenemos con el mismo nombre: {', '.join(mismo_nombre) if mismo_nombre else 'no'}")
    r.append("- Más parecidas (coseno de descripción): " + "; ".join(f"{n} ({o}) {s}" for s, n, o in par))
    return "\n".join(una_linea(x) for x in r)


def main():
    work = Path(sys.argv[1])
    lock = json.loads((work / "skills-lock.json").read_text(encoding="utf-8")).get("skills", {}) if (work / "skills-lock.json").is_file() else {}
    rep = cargar_repetidos()
    piezas = locales(rep)
    dirs = sorted(p for p in (work / ".claude/skills").iterdir() if p.is_dir() or p.is_symlink())
    print(f"# Informe de cuarentena — {len(dirs)} skill(s) · comparadas contra {len(piezas)} piezas locales" + ("" if rep else " (solo por nombre)") + "\n")
    for d in dirs:
        print(auditar(d, lock, rep, piezas) + "\n")
    enl = enlaces_borrados()
    base = os.environ.get("CUARENTENA_GITHUB_BASE")
    if base:
        print(f"### ⚠ Origen cambiado\n- CUARENTENA_GITHUB_BASE está puesta (es solo para pruebas): «owner/repo» no se bajó de GitHub sino de {escapar(base)}\n")
    if enl:
        print("### ⛔ Enlaces simbólicos que traía la fuente (borrados antes de copiar; el CLI los habría desreferenciado)")
        for ruta, destino in enl:
            print(f"- {escapar(ruta)} -> {escapar(destino)}")


if __name__ == "__main__":
    main()
