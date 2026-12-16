#!/usr/bin/env python3
"""Revisa en qué sitios existe un nombre de usuario (Maigret 0.6.7, local) y prepara la tabla para verificar.

Uso:
  python3 revisar.py <usuario> [--nombre "Nombre Apellido" | --marca "Nombre de la marca"] [--caso <carpeta>]
  python3 revisar.py --borrar <carpeta-del-caso>

Qué hace:
  1. Corre Maigret aislado (env -i, HOME propio, sin actualizar su base desde internet) con el usuario
     pedido y un usuario de control inventado al azar. Lo que «existe» también para el control es ruido.
  2. Lee lo que Maigret extrajo de cada página (nombre visible, bio, enlaces, foto) y deja una
     PRE-clasificación: confirmada / posible / de otro / sin dato. Es una pista, no el veredicto:
     Claude abre cada cuenta y decide.
  3. Deja todo en la carpeta del caso (local, fuera de repos y de carpetas sincronizadas) y escribe
     tabla.md + cuentas.json. Nada sale a otra IA.
"""
import argparse, json, os, random, re, shutil, string, subprocess, sys, time, unicodedata
from pathlib import Path

VENV = Path(os.environ.get("MAIGRET_VENV") or Path.home() / ".cache/revisar-perfiles/venv")
CASOS = Path.home() / ".cache/revisar-perfiles/casos"
AQUI = Path(__file__).resolve().parent
EN_WINDOWS = os.name == "nt"
MARCA = ".instalado-0.6.7"   # la pone instalar.sh al terminar: sin ella la instalación quedó a medias

for _flujo in (sys.stdout, sys.stderr):   # Windows: la consola va en cp1252 y un acento o un emoji la tira
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def bash_de_verdad():
    """En Windows, el bash de Git: «bash» a secas puede ser el de WSL, que es otra máquina. None si no está."""
    if not EN_WINDOWS:
        return "bash"
    # A mano y no con shutil.which, que en Windows mira primero la carpeta actual: ahí «git» puede ser cualquier cosa.
    actual = os.path.realpath(os.getcwd())
    carpetas = [c.strip('"') for c in os.environ.get("PATH", "").split(os.pathsep)]
    git = next((Path(c) / "git.exe" for c in carpetas
                if os.path.isabs(c) and os.path.realpath(c) != actual and (Path(c) / "git.exe").is_file()), None)
    candidatos = [os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"),
                  git.resolve().parents[1] / "bin/bash.exe" if git else None,
                  Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git/bin/bash.exe"]
    return next((str(c) for c in candidatos if c and Path(c).is_file()), None)


def entorno(home):
    """Lo mínimo para que Maigret corra, sin claves ni variables de la sesión."""
    if not EN_WINDOWS:
        return {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8"}
    raiz = os.environ.get("SystemRoot", r"C:\Windows")   # sin esto Windows no puede abrir conexiones
    return {"PATH": raiz + r"\System32", "SystemRoot": raiz, "USERPROFILE": str(home), "HOME": str(home),
            "TEMP": str(home), "TMP": str(home), "PYTHONUTF8": "1"}


def plano(t):
    return re.sub(r"\s+", " ", str(t)).replace("|", "/")


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).split()


def correr(usuarios, caso, timeout):
    exe = VENV / ("Scripts/maigret.exe" if EN_WINDOWS else "bin/maigret")
    lista = lambda: exe.exists() and (VENV / MARCA).exists()
    if not lista():
        bash = bash_de_verdad()
        if not bash:
            sys.exit("Falta Git for Windows (trae el bash que usa la instalación) ✗")
        # la carpeta va explícita y con «/»: el bash de Git puede tener otra idea de cuál es la carpeta personal
        env_inst = dict(os.environ, MAIGRET_VENV=VENV.as_posix())
        r = subprocess.run([bash, (AQUI / "instalar.sh").as_posix()], env=env_inst)
        if r.returncode or not lista():
            sys.exit("No se pudo instalar Maigret ✗")
    home = caso / ".home"
    home.mkdir(parents=True, exist_ok=True)
    env = entorno(home)
    # «--» antes de los usuarios: un usuario nunca se lee como opción de Maigret.
    cmd = [str(exe), "--no-autoupdate", "--no-recursion", "--enrich",
           "--timeout", str(timeout), "-J", "simple", "-fo", str(caso),
           "--no-color", "--no-progressbar", "--", *usuarios]
    t0 = time.time()
    with open(caso / "maigret.log", "w") as log:
        subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
    return time.time() - t0


def leer(caso, usuario):
    f = caso / f"report_{usuario}_simple.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


GENERICOS = ("discover", "profile and see what items", "default_", "avatar-other", "logos/marketplaces")


def preclasificar(usuario, ids, ref, es_marca):
    """Pista inicial. ref = tokens del nombre de la persona o marca (puede ser vacío)."""
    nombre = ids.get("fullname") or ids.get("name") or ""
    bio = ids.get("bio") or ""
    tn = norm(nombre)
    # Un «nombre» igual al usuario o un texto plantilla del sitio no es evidencia.
    if nombre.strip().lower() == usuario.lower():
        tn = []
    if any(g in bio.lower() for g in GENERICOS):
        bio = ""
    texto = set(tn) | set(norm(bio))
    if not ref:
        return ("sin dato" if not (tn or bio) else "posible", nombre, bio)
    # Un apodo cuenta («Ale» = «Alejandro»): coincide si uno empieza con el otro (3+ letras).
    comunes = {r for r in ref for t in texto if len(t) >= 3 and (r.startswith(t) or t.startswith(r))}
    if comunes and (len(comunes) >= min(2, len(ref)) or es_marca):
        return ("confirmada?", nombre, bio)
    if comunes:
        return ("posible", nombre, bio)
    if tn:
        return ("de otro?", nombre, bio)
    return ("sin dato", nombre, bio)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("usuario", nargs="?")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--nombre", help="nombre y apellido de la persona (para la pre-clasificación)")
    g.add_argument("--marca", help="nombre de la marca (para la pre-clasificación)")
    ap.add_argument("--caso", help="nombre de la carpeta del caso, dentro de ~/.cache/revisar-perfiles/casos (por defecto <fecha>-<usuario>)")
    ap.add_argument("--timeout", type=int, default=15)
    ap.add_argument("--borrar", metavar="CARPETA", help="borra la carpeta de un caso terminado")
    a = ap.parse_args()

    if a.borrar:
        p = Path(a.borrar).expanduser().resolve()
        if CASOS.resolve() not in p.parents:
            sys.exit(f"Solo borro casos dentro de {CASOS} ✗")
        shutil.rmtree(p)
        print(f"Caso borrado: {p} ✓")
        return
    if not a.usuario or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}", a.usuario):
        sys.exit("Pasá un nombre de usuario (letras, números, . _ -) ✗")

    caso = (CASOS / a.caso) if a.caso else CASOS / f"{time.strftime('%Y-%m-%d')}-{a.usuario}"
    caso = caso.resolve()
    if CASOS.resolve() not in caso.parents:
        sys.exit(f"El caso va siempre dentro de {CASOS} ✗")
    caso.mkdir(parents=True, exist_ok=True)
    os.chmod(caso, 0o700)
    control = "zq" + "".join(random.choices(string.ascii_lowercase + string.digits, k=12))
    seg = correr([a.usuario, control], caso, a.timeout)

    datos, ruido = leer(caso, a.usuario), set(leer(caso, control))
    ref = norm(a.nombre or a.marca or "")
    filas = []
    for sitio, v in sorted(datos.items(), key=lambda kv: kv[0].lower()):
        ids = (v.get("status") or {}).get("ids") or {}
        if sitio in ruido:
            clase, nombre, bio = "ruido (también existe para un usuario inventado)", "", ""
        else:
            clase, nombre, bio = preclasificar(a.usuario, ids, ref, bool(a.marca))
        links = ids.get("links") or v.get("ids_links") or []
        filas.append({"sitio": sitio, "url": v.get("url_user"), "pista": clase,
                      "nombre_visible": nombre, "bio": bio[:160],
                      "links": links if isinstance(links, list) else [links],
                      "foto": bool(ids.get("image")) and not any(x in str(ids.get("image")) for x in GENERICOS)})

    (caso / "cuentas.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")
    lineas = [f"# {a.usuario} — {len(filas)} cuentas ({sum(1 for f in filas if f['pista'].startswith('ruido'))} ruido) · {seg:.0f} s · control {control}",
              "", "| Sitio | Dirección | Pista | Nombre visible | Bio | Links | Foto |", "|---|---|---|---|---|---|---|"]
    for f in filas:
        lineas.append(f"| {f['sitio']} | {f['url']} | {f['pista']} | {f['nombre_visible']} | "
                      f"{plano(f['bio'])} | {plano(', '.join(map(str, f['links'])))[:120]} | {'sí' if f['foto'] else ''} |")
    (caso / "tabla.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print("\n".join(lineas))
    print(f"\nCaso: {caso}  (borralo al terminar: python3 {Path(__file__)} --borrar {caso})")


if __name__ == "__main__":
    main()
