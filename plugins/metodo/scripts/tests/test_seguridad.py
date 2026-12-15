"""Pruebas de seguridad.py y seguridad-auto.sh. Todo bajo carpetas temporales (CLAUDE_CONFIG_DIR y HOME):
nunca toca la configuración real. `gh` queda fuera del PATH, así que GitHub nunca se consulta."""
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from _bash import BASH, SIN_BASH, escribir_ejecutable  # noqa: E402

SCRIPT = AQUI.parent / "seguridad.py"
AUTO = AQUI.parent / "seguridad-auto.sh"
VALOR = "valor-super-secreto-que-nunca-debe-aparecer-123"
URL_CON_CLAVE = "https://usuario:otro-secreto-de-la-url@github.com/alguien/mi-repo.git"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        b = Path(self.tmp.name)
        self.home = b / "home"
        self.home.mkdir()
        self.cfgdir = b / "config"
        self.metodo = self.cfgdir / "metodo"
        self.metodo.mkdir(parents=True)
        self.gitcfg = b / "gitconfig"
        self.gitcfg.write_text("")
        self.env = {"HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.cfgdir), "PATH": "/usr/bin:/bin",
                    "GIT_CONFIG_GLOBAL": str(self.gitcfg), "GIT_CONFIG_NOSYSTEM": "1", "LANG": "en_US.UTF-8",
                    "GIT_AUTHOR_NAME": "P", "GIT_AUTHOR_EMAIL": "p@example.com",
                    "GIT_COMMITTER_NAME": "P", "GIT_COMMITTER_EMAIL": "p@example.com"}
        if os.name == "nt":   # sin gh: solo las herramientas de Windows, git y el Python que corre las pruebas
            raiz = os.environ["SystemRoot"]
            self.env.update({k: os.environ[k] for k in ("SystemRoot", "SystemDrive", "TEMP", "TMP", "PATHEXT", "COMSPEC")
                             if k in os.environ})
            self.env["USERPROFILE"] = str(self.home)
            self.env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), str(Path(shutil.which("git")).parent),
                                                os.path.join(raiz, "System32"), raiz])

    def tearDown(self):
        self.tmp.cleanup()

    def py(self, *args):
        r = subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=self.env, text=True, encoding="utf-8", errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def git(self, repo, *args):
        subprocess.run(["git", "-C", str(repo)] + list(args), env=self.env, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def repo_limpio(self, nombre):
        r = self.home / nombre
        r.mkdir()
        self.git(r, "init", "-q", "-b", "main")
        (r / ".gitignore").write_text(".env\n")
        (r / "app.py").write_text("x = 1\n")
        e = r / ".env"
        e.write_text("API_KEY={}\n".format(VALOR))
        e.chmod(0o600)
        self.git(r, "add", ".gitignore", "app.py")
        self.git(r, "commit", "-q", "-m", "inicio")
        return r

    def repo_sucio(self, nombre):
        r = self.home / nombre
        r.mkdir()
        self.git(r, "init", "-q", "-b", "main")
        (r / "app.py").write_text("x = 1\n")
        e = r / ".env"
        e.write_text("export API_KEY={}\nOTRA=1\n".format(VALOR))
        e.chmod(0o644)
        if os.name == "nt":   # el equivalente de 644: «Todos» puede leerlo
            subprocess.run(["icacls", str(e), "/grant", "*S-1-1-0:R"], check=True, stdout=subprocess.DEVNULL)
        wf = r / ".github" / "workflows"
        wf.mkdir(parents=True)
        (wf / "ci.yml").write_text("on: [pull_request_target]\njobs:\n  a:\n    steps:\n"
                                   "      - uses: actions/checkout@v4\n"
                                   "      - uses: actions/setup-node@0123456789abcdef0123456789abcdef01234567\n"
                                   "      - uses: ./local-action\n")
        self.git(r, "add", "-f", "app.py", ".env", ".github")
        self.git(r, "commit", "-q", "-m", "inicio")
        self.git(r, "remote", "add", "origin", URL_CON_CLAVE)
        return r

    def lista(self, repos):
        (self.metodo / "seguridad.json").write_text(json.dumps({"repos": repos}), encoding="utf-8")


class SeguridadPyTest(Base):
    def test_sin_lista_no_hace_nada_y_lo_dice(self):
        rc, out = self.py("correr")
        self.assertEqual(rc, 0)
        self.assertIn("no hay lista de repositorios", out)
        self.assertFalse((self.metodo / "seguridad.resultado").exists())
        self.assertFalse((self.metodo / "seguridad").exists())

    def test_repo_limpio_da_ok(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo", "claves": ["API_KEY"]}])
        rc, out = self.py("correr")
        self.assertEqual(rc, 0, out)
        self.assertIn("todo bien ✓", out)
        self.assertTrue((self.metodo / "seguridad.resultado").read_text(encoding="utf-8").startswith("ok "))

    def test_repo_con_problemas_los_marca_sin_mostrar_valores(self):
        self.repo_sucio("otro-repo")
        self.lista([{"ruta": "~/otro-repo", "claves": ["API_KEY", "FALTANTE"], "distribucion": True}])
        rc, out = self.py("correr")
        self.assertEqual(rc, 0, out)
        res = (self.metodo / "seguridad.resultado").read_text(encoding="utf-8")
        self.assertRegex(res, r"^\d+ ✗ \(otro-repo: ")
        resumen = next((self.metodo / "seguridad").glob("*/resumen.json"))
        estados = {i["id"]: i["estado"] for i in json.loads(resumen.read_text(encoding="utf-8"))["repos"][0]["items"]}
        for cid in ("ENV-001", "ENV-002", "GIT-001", "GIT-002", "GH-001", "ACT-001", "ACT-002", "ACT-003", "DIST-001"):
            self.assertEqual(estados[cid], "FLAG", cid)
        evid = {i["id"]: i["evidencia"] for i in json.loads(resumen.read_text(encoding="utf-8"))["repos"][0]["items"]}
        self.assertIn("están 1/2", evid["ENV-002"])          # export API_KEY= cuenta; FALTANTE no
        self.assertIn("1 acción(es) sin fijar", evid["ACT-001"])  # la fijada y la local no cuentan
        # ni el valor de la clave ni la dirección con clave aparecen en ningún lado
        todo = out + res + "".join(p.read_text(encoding="utf-8") for p in (self.metodo / "seguridad").rglob("*") if p.is_file())
        self.assertNotIn(VALOR, todo)
        self.assertNotIn("otro-secreto-de-la-url", todo)
        # informes solo para el usuario
        for p in (self.metodo / "seguridad").rglob("*") if os.name != "nt" else ():   # Windows: los hereda del perfil
            modo = stat.S_IMODE(p.stat().st_mode)
            self.assertEqual(modo & 0o077, 0, p)

    def test_solo_lectura_no_cambia_el_repo(self):
        r = self.repo_sucio("otro-repo")
        antes = {str(p): (p.stat().st_mtime_ns, p.stat().st_mode) for p in r.rglob("*") if ".git" not in p.parts}
        estado_antes = subprocess.run(["git", "-C", str(r), "status", "--porcelain"], env=self.env,
                                      stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace").stdout
        self.lista([{"ruta": str(r)}])
        self.py("correr")
        despues = {str(p): (p.stat().st_mtime_ns, p.stat().st_mode) for p in r.rglob("*") if ".git" not in p.parts}
        self.assertEqual(antes, despues)
        self.assertEqual(estado_antes, subprocess.run(["git", "-C", str(r), "status", "--porcelain"], env=self.env,
                                                      stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace").stdout)

    def test_carpeta_inexistente_falla_sin_frenar_a_los_demas(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/no-existe"}, {"ruta": "~/mi-repo"}])
        rc, out = self.py("correr")
        self.assertEqual(rc, 0, out)
        res = (self.metodo / "seguridad.resultado").read_text(encoding="utf-8")
        self.assertIn("1 ✗ (no-existe: no encontré la carpeta", res)

    def test_negacion_en_gitignore_y_env_dentro_de_dist(self):
        r = self.repo_limpio("mi-repo")
        (r / ".gitignore").write_text(".env\n!.env\n")
        (r / "dist").mkdir()
        (r / "dist" / ".env").write_text("X=1\n")
        self.lista([{"ruta": "~/mi-repo", "distribucion": True}])
        self.py("correr")
        resumen = next((self.metodo / "seguridad").glob("*/resumen.json"))
        estados = {i["id"]: i["estado"] for i in json.loads(resumen.read_text(encoding="utf-8"))["repos"][0]["items"]}
        self.assertEqual(estados["GIT-001"], "FLAG")
        self.assertEqual(estados["DIST-001"], "FLAG")

    def test_lista_rota_deja_aviso(self):
        (self.metodo / "seguridad.json").write_text("{ esto no es json")
        rc, out = self.py("correr")
        self.assertEqual(rc, 1)
        self.assertIn("tiene un error ✗", (self.metodo / "seguridad.resultado").read_text(encoding="utf-8"))

    def test_agregar_arma_y_actualiza_la_lista(self):
        self.repo_limpio("mi-repo")
        rc, out = self.py("agregar", str(self.home / "mi-repo"), "--claves", "API_KEY")
        self.assertEqual(rc, 0, out)
        self.assertIn("Listo ✓", out)
        d = json.loads((self.metodo / "seguridad.json").read_text(encoding="utf-8"))
        self.assertEqual(d["repos"], [{"ruta": "~/mi-repo", "claves": ["API_KEY"]}])
        rc, out = self.py("agregar", "~/mi-repo", "--publico")   # el mismo repo no se duplica
        d = json.loads((self.metodo / "seguridad.json").read_text(encoding="utf-8"))
        self.assertEqual(d["repos"], [{"ruta": "~/mi-repo", "publico": True}])
        rc, out = self.py("agregar", "~/mi-repo", "--claves", "API_KEY=algo")
        self.assertEqual(rc, 1)
        self.assertIn("sin valor", out)
        rc, out = self.py("agregar", "~/no-existe")
        self.assertEqual(rc, 1)


class PermisosWindowsTest(unittest.TestCase):
    """La lectura de los permisos de Windows (SDDL); corre en todos los sistemas."""
    def setUp(self):
        spec = importlib.util.spec_from_file_location("seguridad_prueba", str(SCRIPT))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def test_solo_el_usuario_sistema_y_administradores_es_cerrado(self):
        yo = "S-1-5-21-1-2-3-1001"
        for d in ("D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;%s)" % yo, "D:P(A;;FA;;;OW)", "D:P",
                  "D:(D;;FA;;;WD)(A;;FA;;;SY)"):   # negarle a «Todos» no abre nada
            self.assertIs(self.m.sddl_abierto(d), False, d)

    def test_un_grupo_general_es_abierto(self):
        for quien in ("WD", "AU", "BU", "BG", "S-1-1-0", "S-1-5-21-1-2-3-513"):
            self.assertIs(self.m.sddl_abierto("D:AI(A;ID;FA;;;SY)(A;ID;0x1200a9;;;%s)" % quien), True, quien)
        self.assertIs(self.m.sddl_abierto('D:(XA;;FR;;;WD;(@User.x == "a"))'), True)
        self.assertIs(self.m.sddl_abierto("D:NO_ACCESS_CONTROL"), True)

    def test_lo_que_no_se_entiende_no_cuenta_como_cerrado(self):
        for d in ("", "O:SYG:SY", "cualquier cosa"):
            self.assertIsNone(self.m.sddl_abierto(d), d)


@unittest.skipUnless(BASH, SIN_BASH)
class SeguridadAutoTest(Base):
    def auto(self, **extra):
        r = subprocess.run([BASH, str(AUTO)], env=dict(self.env, **extra), text=True, encoding="utf-8", errors="replace", stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=20)
        return r.stdout.strip().splitlines()

    def esperar(self, condicion, segundos=30):
        fin = time.time() + segundos
        while time.time() < fin:
            if condicion():
                return True
            time.sleep(0.2)
        return False

    def test_sin_lista_no_hace_nada(self):
        self.assertEqual(self.auto(), [])
        self.assertEqual(sorted(p.name for p in self.metodo.iterdir()), [])

    def test_apagado_no_corre(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        (self.metodo / "seguridad.apagado").write_text("")
        self.assertEqual(self.auto(), [])
        self.assertFalse((self.metodo / "seguridad.ultimo").exists())

    @unittest.skipUnless(sys.platform == "darwin" or os.name == "nt", "el lanzador es para Mac y Windows")
    def test_corre_en_segundo_plano_y_avisa_una_sola_vez(self):
        self.repo_sucio("otro-repo")
        self.lista([{"ruta": "~/otro-repo"}])
        self.assertEqual(self.auto(), [])           # lanza y no espera: no dice nada
        res = self.metodo / "seguridad.resultado"
        self.assertTrue(self.esperar(lambda: res.exists() and not (self.metodo / "seguridad.corriendo").exists()))
        self.assertTrue((self.metodo / "seguridad.ultimo").exists())
        lineas = self.auto()                         # próxima apertura: una línea
        self.assertEqual(len(lineas), 1)
        self.assertTrue(lineas[0].startswith("Chequeo de seguridad: "), lineas)
        self.assertTrue(lineas[0].endswith("Avisale a quien te acompaña."), lineas)
        self.assertIn("✗", lineas[0])
        self.assertEqual(self.auto(), [])            # ya visto: no repite
        # dentro del mes no vuelve a correr
        mtime = res.stat().st_mtime
        time.sleep(1.1)
        self.auto()
        time.sleep(1)
        self.assertEqual(res.stat().st_mtime, mtime)

    def test_ok_no_avisa(self):
        (self.metodo / "seguridad.resultado").write_text("ok 2026-10-03\n")
        self.assertEqual(self.auto(), [])

    @unittest.skipUnless(sys.platform == "darwin", "el candado con número de proceso es el de Mac")
    def test_candado_de_un_proceso_muerto_se_libera(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        (self.metodo / "seguridad.corriendo").mkdir()
        (self.metodo / "seguridad.corriendo" / "pid").write_text("999999")
        self.auto()
        self.assertTrue((self.metodo / "seguridad.ultimo").exists())
        self.assertTrue(self.esperar(lambda: not (self.metodo / "seguridad.corriendo").exists()))

    def test_candado_vivo_no_lanza_otra(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        (self.metodo / "seguridad.corriendo").mkdir()
        (self.metodo / "seguridad.corriendo" / "pid").write_text(str(os.getpid()))
        self.auto()
        self.assertFalse((self.metodo / "seguridad.ultimo").exists())


class SeguridadWindowsTest(SeguridadAutoTest):
    """La rama de Windows. En la matriz corre en Windows de verdad; en Mac y Linux, simulada con METODO_SO_PRUEBA."""
    def auto(self, **extra):
        return super().auto(**dict({"METODO_SO_PRUEBA": "MINGW64_NT-10.0",
                                    "PATH": self.env["PATH"] if os.name == "nt" else self.bin + ":/usr/bin:/bin"}, **extra))

    def setUp(self):
        super().setUp()
        self.bin = str(Path(self.tmp.name) / "bin")
        os.mkdir(self.bin)
        if os.name != "nt":
            escribir_ejecutable(Path(self.bin) / "python3", '#!/bin/sh\nexec "%s" "$@"\n' % sys.executable)
        self.candado = self.metodo / "seguridad.corriendo"

    def termino(self):
        return (self.metodo / "seguridad.resultado").exists() and not self.candado.exists()

    test_corre_en_segundo_plano_y_avisa_una_sola_vez = (
        SeguridadAutoTest.__dict__["test_corre_en_segundo_plano_y_avisa_una_sola_vez"])
    test_candado_de_un_proceso_muerto_se_libera = None   # acá el candado se libera por antigüedad (prueba de abajo)

    def test_candado_viejo_se_libera_y_el_nuevo_no(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        self.candado.mkdir()
        self.auto()
        self.assertFalse((self.metodo / "seguridad.ultimo").exists())
        hace = time.time() - 3600
        os.utime(str(self.candado), (hace, hace))
        self.auto()
        self.assertTrue(self.esperar(self.termino))
        self.assertTrue((self.metodo / "seguridad.resultado").read_text(encoding="utf-8").startswith("ok "))

    def test_si_el_chequeo_se_cae_queda_un_aviso(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        (self.metodo / "seguridad").write_text("")   # un archivo donde va la carpeta de informes: no puede escribir
        self.auto()
        self.assertTrue(self.esperar(self.termino))
        self.assertEqual(len([x for x in self.auto() if "no terminó ✗" in x]), 1)
        self.assertEqual(self.auto(), [])

    def test_no_usa_un_git_plantado_en_la_carpeta_del_proyecto(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        proyecto = Path(self.tmp.name) / "proyecto"
        proyecto.mkdir()
        (proyecto / "subprocess.py").write_text("raise SystemExit(9)\n")
        (proyecto / "git.exe").write_bytes(b"no es un programa")
        antes = os.getcwd()
        os.chdir(str(proyecto))
        try:
            self.auto()
        finally:
            os.chdir(antes)
        self.assertTrue(self.esperar(self.termino))
        self.assertTrue((self.metodo / "seguridad.resultado").read_text(encoding="utf-8").startswith("ok "))


if __name__ == "__main__":
    unittest.main()
