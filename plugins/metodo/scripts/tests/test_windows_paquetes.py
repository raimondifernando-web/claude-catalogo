"""Los programas de los otros paquetes (no metodo) que tienen que andar igual en Windows (plan de paridad, paso 6).

Disparador: automático — corre en la matriz Mac/Linux/Windows de controles.yml en cada cambio. Vive acá porque es la
única carpeta de pruebas que corre en la matriz.
"""
import importlib.util
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGINS = Path(__file__).resolve().parents[3]
HANDOFF = PLUGINS / "base-segura" / "skills" / "session-handoff" / "scripts"
AUDITOR = PLUGINS / "base-segura" / "skills" / "skill-security-auditor" / "scripts" / "skill_security_auditor.py"

DESARROLLO = PLUGINS / "escala-desarrollo" / "skills"
HUASHU = PLUGINS / "escala-diseno-video" / "skills" / "huashu-design" / "scripts"
MARKETING = PLUGINS / "rubro-marketing" / "skills"
EN_WINDOWS = os.name == "nt"


def correr(script, *args, cwd):
    # consola vieja de Windows en todos los sistemas: si el programa no fija UTF-8, «✓» o un emoji lo tiran
    env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
    return subprocess.run([sys.executable, str(script), *map(str, args)], cwd=str(cwd), env=env, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=60)


class Handoff(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.proy = Path(self.t.name) / "proyecto"
        self.proy.mkdir()

    def tearDown(self):
        self.t.cleanup()

    def test_un_traspaso_con_acentos_y_emojis_se_crea_se_lista_y_se_revisa(self):
        r = correr(HANDOFF / "create_handoff.py", "mañana", cwd=self.proy)
        self.assertEqual(r.returncode, 0, r.stderr)
        hechos = list((self.proy / ".claude" / "handoffs").glob("*.md"))
        self.assertEqual(len(hechos), 1, r.stdout)
        texto = hechos[0].read_text(encoding="utf-8")
        hechos[0].write_text("# Handoff: Diseño del año → «listo» ✅\n\n" + texto, encoding="utf-8")
        r = correr(HANDOFF / "list_handoffs.py", self.proy, cwd=self.proy)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Diseño del año → «listo» ✅", r.stdout)
        for nombre in ("validate_handoff.py", "check_staleness.py"):
            with self.subTest(nombre):
                r = correr(HANDOFF / nombre, hechos[0], cwd=self.proy)
                self.assertNotIn("Traceback", r.stderr)
                self.assertTrue(r.stdout.strip())


class Auditor(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("auditor_prueba", AUDITOR)
        self.mod = importlib.util.module_from_spec(spec)
        sys.modules["auditor_prueba"] = self.mod   # lo piden las dataclasses
        self.addCleanup(sys.modules.pop, "auditor_prueba", None)
        spec.loader.exec_module(self.mod)

    def test_borra_la_copia_temporal_aunque_git_la_deje_de_solo_lectura(self):
        t = Path(tempfile.mkdtemp(prefix="auditor-prueba-"))
        self.addCleanup(shutil.rmtree, str(t), True)
        objeto = t / ".git" / "objects" / "ab" / "cd"
        objeto.parent.mkdir(parents=True)
        objeto.write_bytes(b"x")
        objeto.chmod(stat.S_IREAD)
        self.mod.borrar_temporal(str(t))
        self.assertFalse(t.exists())

    def test_audita_una_skill_con_acentos(self):
        with tempfile.TemporaryDirectory() as t:
            skill = Path(t) / "diseño"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: diseno\ndescription: año ✓\n---\nHola ñandú 🐦\n", encoding="utf-8")
            (skill / "requirements.txt").write_text("# librería de diseño ✓\nrequests==2.0.0\n", encoding="utf-8")
            r = correr(AUDITOR, skill, cwd=t)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn(r.returncode, (0, 1, 2))
            self.assertTrue(r.stdout.strip())


class ServidorDePrueba(unittest.TestCase):
    # Un servidor mínimo y no http.server: ese busca el nombre de la máquina en la red al abrir, y ahí puede tardar más que la espera.
    SERVIDOR = ("import socketserver, sys\nsocketserver.TCPServer(('127.0.0.1', int(sys.argv[1])), socketserver.BaseRequestHandler)"
                ".serve_forever()\n")

    def orden(self, carpeta, puerto):
        guion = Path(carpeta) / "servidor.py"
        guion.write_text(self.SERVIDOR, encoding="ascii")
        return f'"{sys.executable}" "{guion}" {puerto}'

    def test_al_terminar_el_servidor_se_corta_y_suelta_el_puerto(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as t:
            # «&&» como en la ayuda del programa: lo que arranca es el intérprete de comandos, no el servidor
            servidor = "echo listo && " + self.orden(t, puerto)
            if not EN_WINDOWS:
                servidor = "exec " + self.orden(t, puerto)
            r = correr(DESARROLLO / "webapp-testing" / "scripts" / "with_server.py", "--server", servidor, "--port", puerto,
                       "--", sys.executable, "-c", "print('corrió')", cwd=t)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with socket.socket() as s:
                s.settimeout(2)
                self.assertNotEqual(s.connect_ex(("127.0.0.1", puerto)), 0, "el servidor quedó corriendo")


    @unittest.skipUnless(EN_WINDOWS, "en Windows, los programas se buscan primero en la carpeta actual")
    def test_no_corre_un_programa_que_este_en_la_carpeta_del_proyecto(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as buena:
            for carpeta, texto in ((t, "INTRUSO"), (buena, "BUENO")):
                (Path(carpeta) / "mi-programa.cmd").write_text("@echo " + texto + "\r\n", encoding="ascii")
            with mock.patch.dict(os.environ, {"PATH": buena + os.pathsep + os.environ["PATH"]}):
                r = correr(DESARROLLO / "webapp-testing" / "scripts" / "with_server.py",
                           "--server", self.orden(buena, puerto), "--port", puerto, "--", "mi-programa", cwd=t)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("BUENO", r.stdout)
        self.assertNotIn("INTRUSO", r.stdout)


class ClavesEnElHistorial(unittest.TestCase):
    def test_encuentra_una_clave_en_un_archivo_con_acentos_y_no_la_muestra(self):
        falsa = "AKIA" + "ABCDEFGHIJKLMNOP"
        with tempfile.TemporaryDirectory() as t:
            git = ["git", "-C", t, "-c", "user.name=Prueba", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "-q"], check=True)
            for nombre in ("contraseñas 木.txt", "con espacio.txt"):
                (Path(t) / nombre).write_text(f"año ✓ 🐦 {falsa}\n", encoding="utf-8")
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "año ✓"], check=True)
            r = correr(DESARROLLO / "revision-seguridad" / "scripts" / "claves-en-historial.py", t, cwd=t)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.count("tipo=clave-aws"), 2, r.stdout)
        self.assertIn("archivo=contraseñas 木.txt", r.stdout)
        self.assertIn("línea=1", r.stdout)
        self.assertNotIn(falsa, r.stdout)


class Presentaciones(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "hace falta Node")
    def test_la_ruta_de_una_imagen_con_espacios_y_acentos_es_la_del_disco(self):
        with tempfile.TemporaryDirectory() as t:
            foto = Path(t).resolve() / "Mis cosas" / "año #1.png"
            foto.parent.mkdir()
            foto.write_bytes(b"x")
            fuente = (HUASHU / "html2pptx.js").read_text(encoding="utf-8")
            funcion = re.search(r"function stripFileProtocol\(p\) \{.*?\n\}", fuente, re.S).group(0)
            js = ("const { fileURLToPath } = require('url');\n" + funcion +
                  "\nprocess.stdout.write(String(require('fs').existsSync(stripFileProtocol(process.argv[1]))) + stripFileProtocol('a.png'));")
            r = subprocess.run(["node", "-e", js, foto.as_uri()], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.stdout, "truea.png", r.stderr)


class ChequeoDelEquipo(unittest.TestCase):
    CHEQUEO = PLUGINS.parent / "scripts" / "chequeo.sh"

    def revisar(self, bash, env):
        r = subprocess.run([bash, str(self.CHEQUEO)], env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"OK +python3 +Python 3")
        for de_mac in ("xcode-select", "brew install", "python3 -m pip"):
            self.assertNotIn(de_mac, r.stdout)
        return r.stdout

    @unittest.skipIf(EN_WINDOWS, "simula Windows desde Mac o Linux")
    def test_simulado_encuentra_py_y_da_los_comandos_de_windows(self):
        with tempfile.TemporaryDirectory() as t:
            for nombre, texto in (("uname", "echo MINGW64_NT-10.0"), ("python3", "exit 9"), ("python", "exit 9"),
                                  ("py", f'shift; exec "{sys.executable}" "$@"')):
                (Path(t) / nombre).write_text("#!/bin/bash\n" + texto + "\n", encoding="utf-8")
                (Path(t) / nombre).chmod(0o755)
            self.assertIn("winget install", self.revisar("/bin/bash", {"PATH": f"{t}:/usr/bin:/bin", "HOME": t}))

    @unittest.skipUnless(EN_WINDOWS, "en una Windows de verdad, con el bash de Git")
    def test_en_windows(self):
        bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
        self.assertTrue(bash.exists(), bash)
        self.revisar(str(bash), dict(os.environ))


class ProgramasDeOtrosAutores(unittest.TestCase):
    """No se tocan uno por uno: andan con el ajuste PYTHONUTF8=1 que pone metodo (ajustes-windows.py)."""
    def con_el_ajuste(self, script, *args, cwd):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
        r = subprocess.run([sys.executable, str(script), *args], cwd=str(cwd), env=dict(env, PYTHONUTF8="1"),
                           capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_todos_los_programas_de_python_compilan(self):
        for f in sorted(PLUGINS.glob("*/skills/**/*.py")):
            with self.subTest(str(f.relative_to(PLUGINS))):
                compile(f.read_bytes(), str(f), "exec", dont_inherit=True)

    def test_el_generador_de_colores_corre(self):
        with tempfile.TemporaryDirectory() as t:
            guion = PLUGINS / "escala-diseno-video" / "skills" / "ui-design-system" / "scripts" / "design_token_generator.py"
            self.assertIn("#FBBF24", self.con_el_ajuste(guion, "#0066CC", "modern", "json", cwd=t))

    def test_el_analisis_de_campanas_lee_nombres_con_acentos(self):
        skill = MARKETING / "campaign-analytics"
        datos = json.loads((skill / "assets" / "sample_campaign_data.json").read_text(encoding="utf-8"))
        datos["campaigns"][0]["name"] = "Campaña de otoño ✓"
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "campañas.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
            for nombre in ("attribution_analyzer", "funnel_analyzer", "campaign_roi_calculator"):
                with self.subTest(nombre):
                    salida = self.con_el_ajuste(skill / "scripts" / (nombre + ".py"), "campañas.json", cwd=t)
                    self.assertTrue(salida.strip())
                    if nombre == "campaign_roi_calculator":   # es el que muestra el nombre de cada campaña
                        self.assertIn("Campaña de otoño ✓", salida)


class Marketing(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)
        spec = importlib.util.spec_from_file_location("revisar_prueba", MARKETING / "revisar-perfiles" / "scripts" / "revisar.py")
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def test_el_entorno_minimo_alcanza_para_abrir_una_conexion_y_no_lleva_nada_de_la_sesion(self):
        os.environ["CLAVE_DE_PRUEBA"] = "x"
        self.addCleanup(os.environ.pop, "CLAVE_DE_PRUEBA", None)
        env = self.mod.entorno(self.d)
        self.assertNotIn("CLAVE_DE_PRUEBA", env)
        r = subprocess.run([sys.executable, "-c", "import socket, asyncio; socket.socket().close(); asyncio.new_event_loop().close()"],
                           env=env, capture_output=True, text=True, errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)

    @unittest.skipUnless(EN_WINDOWS, "en una Windows de verdad")
    def test_la_instalacion_usa_el_bash_de_git_y_encuentra_su_carpeta(self):
        bash = self.mod.bash_de_verdad()
        self.assertTrue(Path(bash).is_file(), bash)
        r = subprocess.run([bash, "-c", 'cd "$(dirname "$0")" && ls requisitos.txt', (self.mod.AQUI / "instalar.sh").as_posix()],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "requisitos.txt", r.stderr)

    def test_sin_el_bash_de_git_avisa_y_no_ejecuta_nada(self):
        actual = self.d / "proyecto" / "cmd"           # un «git» puesto en la carpeta actual no cuenta, aunque tenga su bash al lado
        for f in (actual / "git.exe", self.d / "proyecto" / "bin" / "bash.exe"):
            f.parent.mkdir(parents=True)
            f.write_bytes(b"")
        antes = os.getcwd()
        self.addCleanup(os.chdir, antes)
        os.chdir(str(actual))
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", str(actual)]), "ProgramFiles": str(self.d / "nada")}), \
                mock.patch.object(self.mod, "EN_WINDOWS", True), mock.patch.object(self.mod, "VENV", self.d / "venv"), \
                mock.patch.object(self.mod.subprocess, "run") as corrida:
            os.environ.pop("CLAUDE_CODE_GIT_BASH_PATH", None)
            self.assertIsNone(self.mod.bash_de_verdad())
            with self.assertRaises(SystemExit) as salida:
                self.mod.correr(["ana"], self.d / "caso", 1)
        self.assertIn("Git for Windows", str(salida.exception))
        corrida.assert_not_called()

    def test_una_instalacion_cortada_no_se_usa(self):
        carpeta = "Scripts" if EN_WINDOWS else "bin"
        punto_exe = ".exe" if EN_WINDOWS else ""
        venv = self.d / "venv"
        (venv / carpeta).mkdir(parents=True)
        (venv / carpeta / ("maigret" + punto_exe)).write_bytes(b"")
        with mock.patch.object(self.mod, "VENV", venv), mock.patch.object(self.mod, "bash_de_verdad", return_value="bash"), \
                mock.patch.object(self.mod.subprocess, "run", return_value=mock.Mock(returncode=0)) as corrida:
            with self.assertRaises(SystemExit):   # sigue sin la marca: no se usa
                self.mod.correr(["ana"], self.d / "caso", 1)
        self.assertEqual(corrida.call_count, 1)
        self.assertIn("instalar.sh", corrida.call_args[0][0][1])

        casa = self.d / "casa"
        (casa / ".cache/headroom/venv" / carpeta).mkdir(parents=True)
        (casa / ".cache/headroom/venv" / carpeta / ("python" + punto_exe)).write_bytes(b"")
        r = subprocess.run([sys.executable, str(MARKETING / "achicar-datos-grandes" / "scripts" / "achicar.py"), "x.json"], capture_output=True,
                           encoding="utf-8", errors="replace", env=dict(os.environ, HOME=str(casa), USERPROFILE=str(casa)))
        self.assertIn("instalar.sh", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_las_versiones_de_la_marca_son_las_que_se_instalan(self):
        for skill, programa in (("revisar-perfiles", "revisar.py"), ("achicar-datos-grandes", "achicar.py")):
            s = MARKETING / skill / "scripts"
            version = re.search(r'^VER="(.+)"', (s / "instalar.sh").read_text(encoding="utf-8"), re.M).group(1)
            self.assertIn(".instalado-" + version, (s / programa).read_text(encoding="utf-8"))

    @unittest.skipIf(EN_WINDOWS, "el instalador se prueba con el bash de Mac o Linux")
    def test_el_instalador_solo_vacia_lo_que_creo_el_mismo(self):
        falso = self.d / "uvfalso"
        falso.mkdir()
        # un «uv» como el real: con --clear vacía, y sin eso se niega si hay algo. Solo actúa dentro de la carpeta temporal de esta prueba.
        (falso / "uv").write_text("""#!/bin/bash
[ "$1" = venv ] || exit 0
for v; do :; done
mkdir -p "$(dirname "$v")"; v="$(cd "$(dirname "$v")" && pwd -P)/$(basename "$v")"
case "$v" in *..*) exit 9;; "PERMITIDA"/?*) ;; *) exit 9;; esac
case " $* " in *" --clear "*) [ -d "$v" ] && find "$v/" -mindepth 1 -delete;; *) [ -z "$(ls -A "$v" 2>/dev/null)" ] || exit 2;; esac
mkdir -p "$v/bin" && echo home > "$v/pyvenv.cfg"
printf '#!/bin/bash\\nexit 1\\n' > "$v/bin/python" && chmod +x "$v/bin/python"
""".replace("PERMITIDA", os.path.realpath(str(self.d))), encoding="utf-8")
        (falso / "uv").chmod(0o755)

        def todo(carpeta):
            return {str(p.relative_to(carpeta)): p.read_text(encoding="utf-8") if p.is_file() else None for p in carpeta.rglob("*")}

        for skill, var, cache in (("revisar-perfiles", "MAIGRET_VENV", "revisar-perfiles"), ("achicar-datos-grandes", "HEADROOM_VENV", "headroom")):
            casa = self.d / skill

            def instalar(carpeta=None):
                env = {"PATH": f"{falso}:/usr/bin:/bin", "HOME": str(casa)}
                if carpeta is not None:
                    env[var] = str(carpeta)
                return subprocess.run(["/bin/bash", str(MARKETING / skill / "scripts" / "instalar.sh")], capture_output=True, text=True, env=env)

            def crear(carpeta, *archivos):
                for a in archivos:
                    (carpeta / a).parent.mkdir(parents=True, exist_ok=True)
                    (carpeta / a).write_text("mío " + a, encoding="utf-8")
                return carpeta

            propia = casa / ".cache" / cache / "venv"
            enlace = casa / "enlace"
            fotos, entorno = crear(casa / "fotos", "mio.txt"), crear(casa / "mi entorno", "pyvenv.cfg", "bin/python", "lib/mi_paquete.py")
            enlace.symlink_to(fotos)
            (casa / "arriba").symlink_to(casa)
            casos = {"con archivos": fotos, "un entorno de Python de la persona": entorno, "un archivo": crear(casa, "archivo") / "archivo",
                     "un entorno con archivos sueltos": crear(casa / "mezcla", "pyvenv.cfg", "notas.txt"),
                     "un nombre con salto de línea": crear(casa / "raro", "\n"),
                     "un enlace": enlace, "un enlace con barra al final": f"{enlace}/", "detrás de un enlace": casa / "arriba" / "mi entorno", "varias barras al final": f"{casa}/fotos///",
                     "«..» por una carpeta que no existe": f"{casa}/noexiste/../fotos", "«..» con barra invertida": f"{casa}\\noexiste\\..\\fotos",
                     "termina en punto": f"{casa}/fotos.", "termina en espacio": f"{casa}/fotos ", "la carpeta de arriba": f"{casa}/fotos/.."}
            if var == "HEADROOM_VENV":
                casos = {}   # usa siempre la misma carpeta: se comprueba abajo
                self.assertEqual(instalar(fotos).returncode, 0)
                self.assertEqual(todo(fotos), {"mio.txt": "mío mio.txt"})
                shutil.rmtree(casa / ".cache")
            for caso, carpeta in casos.items():
                with self.subTest(skill=skill, caso=caso):
                    antes = todo(casa)
                    r = instalar(carpeta)
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertIn("No toqué nada", r.stdout)
                    self.assertEqual(todo(casa), antes)
            with self.subTest(skill=skill, caso="la de siempre es un enlace a un entorno de la persona"):
                propia.parent.mkdir(parents=True)
                propia.symlink_to(entorno)
                antes = todo(casa)
                for carpeta in (None,) if var == "HEADROOM_VENV" else (None, entorno):
                    self.assertEqual(instalar(carpeta).returncode, 1)
                self.assertEqual(todo(casa), antes)
                propia.unlink()
            with self.subTest(skill=skill, caso="la que contiene a la de siempre es un enlace a una carpeta de la persona"):
                crear(casa / "proyecto/venv", "pyvenv.cfg", "lib/mi_paquete.py")
                propia.parent.rmdir()
                propia.parent.symlink_to(casa / "proyecto")
                antes = todo(casa)
                self.assertEqual(instalar().returncode, 1)
                self.assertEqual(todo(casa), antes)
                propia.parent.unlink()
            with self.subTest(skill=skill, caso="la de siempre, cortada al empezar y escrita de otra forma"):   # en Windows llega como C:/…
                (propia / "bin").mkdir(parents=True)
                self.assertEqual(instalar(f"{propia.parent}/./venv").returncode, 0)
                self.assertEqual(instalar().returncode, 0)
            with self.subTest(skill=skill, caso="la de siempre, completa y de una versión anterior (sin la marca)"):
                (propia / (".creada-por-" + skill)).unlink()
                crear(propia, "lib/x.py", "share/man", ".gitignore", ".lock", "CACHEDIR.TAG", *(["LICENSE"] if cache == "revisar-perfiles" else []))
                self.assertEqual(instalar().returncode, 0)
            with self.subTest(skill=skill, caso="la de siempre, con algo de la persona adentro"):
                crear(propia, "mio.txt")
                self.assertEqual(instalar().returncode, 1)
                self.assertTrue((propia / "mio.txt").is_file())
            with self.subTest(skill=skill, caso="elegida a mano: nueva, vacía, y otra vez la misma"):
                if var == "HEADROOM_VENV":
                    continue
                (casa / "vacia").mkdir()
                for carpeta in ("nueva", "vacia", "nueva", "vacia"):
                    r = instalar(casa / carpeta)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    @unittest.skipUnless(EN_WINDOWS, "con el bash de Git de verdad")
    def test_el_instalador_en_windows_respeta_lo_ajeno_y_usa_rutas_que_windows_entiende(self):
        bash = self.mod.bash_de_verdad()
        self.assertTrue(bash)
        falso, registro = self.d / "uvfalso", self.d / "registro.txt"
        falso.mkdir()
        (falso / "uv").write_bytes(("#!/bin/bash\necho \"$@\" >> '%s'\n[ \"$1\" = venv ] || exit 0\nfor v; do :; done\nmkdir -p \"$v/Scripts\"\n"
                                    % registro.as_posix()).encode())   # este «uv» nunca borra
        ajena = self.d / "mi entorno"
        (ajena / "Lib").mkdir(parents=True)
        (ajena / "pyvenv.cfg").write_text("mío", encoding="utf-8")
        enlace = self.d / "enlace"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(ajena)], check=True, capture_output=True)

        def instalar(carpeta):
            registro.write_text("", encoding="utf-8")
            return subprocess.run([bash, (MARKETING / "revisar-perfiles/scripts/instalar.sh").as_posix()], capture_output=True, encoding="utf-8", errors="replace",
                                  env=dict(os.environ, PATH=str(falso) + os.pathsep + os.environ["PATH"], HOME=str(self.d), MAIGRET_VENV=str(carpeta), MSYS_NO_PATHCONV="1"))
        for carpeta in (ajena, enlace, f"{self.d}\\no existe\\..\\mi entorno", f"{ajena}."):
            with self.subTest(str(carpeta)):
                r = instalar(carpeta)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("No toqué nada", r.stdout)
                self.assertEqual(registro.read_text(encoding="utf-8"), "")
        self.assertEqual((ajena / "pyvenv.cfg").read_text(encoding="utf-8"), "mío")
        nueva = self.d / "nueva"
        for permiso in (False, True):   # la segunda vez es suya y quedó cortada
            r = instalar(nueva)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            pedido = registro.read_text(encoding="utf-8").splitlines()
            self.assertEqual("--clear" in pedido[0].split(), permiso, pedido)
            self.assertRegex(pedido[0], r" [A-Za-z]:/\S.*/nueva$")
            self.assertRegex(pedido[1], r"-r [A-Za-z]:/")
            next(nueva.glob(".instalado-*")).unlink()

    def test_lee_un_perfil_con_acentos_y_emojis(self):
        (self.d / "report_ana_simple.json").write_text('{"Sitio": {"bio": "Diseño ✓ 🐦"}}', encoding="utf-8")
        self.assertEqual(self.mod.leer(self.d, "ana")["Sitio"]["bio"], "Diseño ✓ 🐦")

    @unittest.skipIf(EN_WINDOWS or Path("/opt/homebrew/bin/uv").exists(), "simula Windows desde Mac o Linux, sin uv")
    def test_en_windows_sin_uv_instala_con_el_python_de_la_compu_y_verificando_huellas(self):
        falso = self.d / "bin"
        falso.mkdir()
        registro = self.d / "registro.txt"

        def ejecutable(nombre, texto):
            (falso / nombre).write_text("#!/bin/bash\n" + texto, encoding="utf-8")
            (falso / nombre).chmod(0o755)
        ejecutable("uname", "echo MINGW64_NT-10.0\n")
        ejecutable("py", '[ "$1" = "-3.12" ] && exit 1\n[ "$2" = "-c" ] && exit 0\nfor v; do :; done\n'
                         f'case "$v" in "{os.path.realpath(str(self.d))}"/?*) ;; *) exit 9;; esac\nmkdir -p "$v/Scripts"\n'
                         f'printf \'#!/bin/bash\\necho "$@" >> "{registro}"\\n\' > "$v/Scripts/python.exe"\nchmod +x "$v/Scripts/python.exe"\n')
        for skill in ("revisar-perfiles", "achicar-datos-grandes"):
            with self.subTest(skill):
                registro.write_text("", encoding="utf-8")
                r = subprocess.run(["/bin/bash", str(MARKETING / skill / "scripts" / "instalar.sh")], capture_output=True, text=True,
                                   env={"PATH": f"{falso}:/usr/bin:/bin", "HOME": str(self.d)})
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("--only-binary :all: --require-hashes", registro.read_text(encoding="utf-8"))
                marca = list(self.d.glob(".cache/*/venv/.instalado-*"))
                self.assertTrue(marca)
                marca[-1].unlink()   # como si se hubiera cortado a la mitad: tiene que instalar de nuevo
                registro.write_text("", encoding="utf-8")
                subprocess.run(["/bin/bash", str(MARKETING / skill / "scripts" / "instalar.sh")], capture_output=True, check=True,
                               env={"PATH": f"{falso}:/usr/bin:/bin", "HOME": str(self.d)})
                self.assertIn("--require-hashes", registro.read_text(encoding="utf-8"))
                shutil.rmtree(self.d / ".cache")


if __name__ == "__main__":
    unittest.main()
