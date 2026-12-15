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
    def test_al_terminar_el_servidor_se_corta_y_suelta_el_puerto(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as t:
            # «&&» como en la ayuda del programa: lo que arranca es el intérprete de comandos, no el servidor
            servidor = f'echo listo && "{sys.executable}" -m http.server {puerto} --bind 127.0.0.1'
            if not EN_WINDOWS:
                servidor = f'exec "{sys.executable}" -m http.server {puerto} --bind 127.0.0.1'
            r = correr(DESARROLLO / "webapp-testing" / "scripts" / "with_server.py", "--server", servidor, "--port", puerto,
                       "--", sys.executable, "-c", "print('corrió')", cwd=t)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with socket.socket() as s:
                s.settimeout(2)
                self.assertNotEqual(s.connect_ex(("127.0.0.1", puerto)), 0, "el servidor quedó corriendo")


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
        ejecutable("py", '[ "$1" = "-3.12" ] && exit 1\n[ "$2" = "-c" ] && exit 0\nshift\nmkdir -p "$4/Scripts"\n'
                         f'printf \'#!/bin/bash\\necho "$@" >> "{registro}"\\n\' > "$4/Scripts/python.exe"\nchmod +x "$4/Scripts/python.exe"\n')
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
