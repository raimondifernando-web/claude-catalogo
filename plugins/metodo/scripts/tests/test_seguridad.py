"""Pruebas de seguridad.py y seguridad-auto.sh. Todo bajo carpetas temporales (CLAUDE_CONFIG_DIR y HOME):
nunca toca la configuración real. `gh` queda fuera del PATH, así que GitHub nunca se consulta."""
import contextlib
import importlib.util
import io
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
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from _bash import BASH, SIN_BASH, escribir_ejecutable  # noqa: E402

SCRIPT = AQUI.parent / "seguridad.py"
AUTO = AQUI.parent / "seguridad-auto.sh"
VALOR = "valor-super-secreto-que-nunca-debe-aparecer-123"
URL_CON_CLAVE = "https://usuario:otro-secreto-de-la-url@github.com/alguien/mi-repo.git"


def cargar(ruta):
    spec = importlib.util.spec_from_file_location(ruta.stem.replace("-", "_") + "_prueba", str(ruta))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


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

    def estados(self):
        resumen = next((self.metodo / "seguridad").glob("*/resumen.json"))
        return {i["id"]: i["estado"] for i in json.loads(resumen.read_text(encoding="utf-8"))["repos"][0]["items"]}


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
        estados = self.estados()
        for cid in ("REPO-001", "ENV-001", "ENV-002", "GIT-001", "GIT-002"):
            self.assertEqual(estados[cid], "PASS", cid)

    def test_lo_que_no_se_pudo_mirar_no_da_ok_ni_tapa_lo_demas(self):
        self.repo_sucio("otro-repo")
        self.lista([{"ruta": "~/otro-repo"}])
        m = cargar(SCRIPT)

        def se_cae(*_):
            raise PermissionError("no se puede leer")
        m.permisos_env = se_cae
        cfg, salida, res = self.metodo / "seguridad.json", self.metodo / "seguridad", self.metodo / "seguridad.resultado"
        with mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(io.StringIO()):
            m.correr(cfg, salida)
            con_fallas = res.read_text(encoding="utf-8")
            for control in ("gitignore_env", "guardados_sensibles", "github", "flujos"):
                setattr(m, control, lambda *_: m.item("X", "PASS", ""))
            m.correr(cfg, salida)
            solo_duda = res.read_text(encoding="utf-8")
        self.assertRegex(con_fallas, r"^\d+ ✗ \(otro-repo: ")      # lo que encontraron los otros controles sigue
        self.assertIn("1 sin poder comprobar (otro-repo: ENV-001)", con_fallas)
        self.assertTrue(solo_duda.startswith("1 sin poder comprobar"), solo_duda)

    def test_una_carpeta_que_no_se_puede_leer_no_da_ok(self):
        self.repo_limpio("mi-repo")
        m = cargar(SCRIPT)
        real = os.walk

        def con_una_cerrada(raiz, onerror=None, **kw):
            if onerror:
                onerror(PermissionError(13, "cerrada", str(Path(raiz) / "fotos" / "cerrada")))
            return real(raiz, onerror=onerror, **kw)
        spec = {"ruta": "~/mi-repo", "claves": ["NO_ESTA"], "distribucion": True}
        with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(m.os, "walk", con_una_cerrada):
            items = m.revisar_repo(spec)["items"]
        estados = {i["id"]: i["estado"] for i in items}
        self.assertIn("cerrada", next(i for i in items if i["id"] == "ENV-001")["evidencia"])   # dice cuál, para poder arreglarla
        self.assertEqual((estados["ENV-001"], estados["ENV-002"]), ("REVISAR", "REVISAR"))
        self.assertEqual(estados["DIST-001"], "FLAG")   # lo encontrado vale aunque falte mirar una carpeta
        sin = m.con_carpetas_sin_leer(m.item("DIST-001", "PASS", "0 archivo(s) .env"), [OSError("x")])
        self.assertEqual(sin["estado"], "REVISAR")

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "permisos de Mac y Linux, sin ser root")
    def test_carpeta_cerrada_de_verdad(self):
        r = self.repo_limpio("mi-repo")
        cerrada = r / "cerrada"
        cerrada.mkdir()
        cerrada.chmod(0)
        sin_leer = []
        try:
            cargar(SCRIPT).archivos_env(r, sin_leer=sin_leer)
        finally:
            cerrada.chmod(0o700)
        self.assertEqual(len(sin_leer), 1)

    def test_a_mano_tampoco_usa_un_git_de_la_carpeta_actual(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
            cargar(SCRIPT)
            self.assertEqual(os.environ.get("NoDefaultCurrentDirectoryInExePath"), "1")

    def test_el_nombre_de_una_carpeta_ajena_llega_corto_y_en_una_linea(self):
        m = cargar(SCRIPT)
        e = m.con_carpetas_sin_leer(m.item("ENV-001", "PASS", "ok"), [OSError(13, "x", "/r/a\nb" + "c" * 300)])["evidencia"]
        self.assertNotIn("\n", e)
        self.assertLess(len(e), 150)

    def test_se_corta_solo_si_nadie_lo_corta(self):
        codigo = "import importlib.util as u, time; s = u.spec_from_file_location('s', {!r}); m = u.module_from_spec(s); " \
                 "s.loader.exec_module(m); m.tope_propio(0.5); time.sleep(60)".format(str(SCRIPT))
        self.assertEqual(subprocess.run([sys.executable, "-c", codigo], timeout=40).returncode, 3)

    @unittest.skipUnless(os.name == "nt", "las junctions son de Windows")
    def test_no_sale_del_repo_por_una_junction(self):
        r = self.repo_limpio("mi-repo")
        afuera = self.home / "afuera"
        afuera.mkdir()
        (afuera / ".env").write_text("X=1\n")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(r / "enlace"), str(afuera)], check=True, stdout=subprocess.DEVNULL)
        self.assertEqual([p.parent.name for p in cargar(SCRIPT).archivos_env(r)], ["mi-repo"])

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
    YO = "S-1-5-21-1-2-3-1001"

    def abierto(self, sddl, usuario=YO):
        return cargar(SCRIPT).sddl_abierto(sddl, usuario)

    def test_solo_el_usuario_sistema_y_administradores_es_cerrado(self):
        for d in ("D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;%s)" % self.YO, "D:P(A;;FA;;;OW)",
                  "D:(D;;FA;;;WD)(A;;FA;;;SY)", "D:(A;;FA;;;SY)S:AI"):   # negarle a «Todos» no abre nada
            self.assertIs(self.abierto(d), False, d)

    def test_un_grupo_general_es_abierto(self):
        for quien in ("WD", "AU", "BU", "BG", "LG", "PU", "S-1-1-0", "S-1-5-113", "S-1-5-21-1-2-3-513", "S-1-5-21-1-2-3-501"):
            self.assertIs(self.abierto("D:AI(A;ID;FA;;;SY)(A;ID;0x1200a9;;;%s)" % quien), True, quien)
        self.assertIs(self.abierto('D:(XA;;FR;;;WD;(@User.x == "a"))'), True)
        self.assertIs(self.abierto("D:(XA;;FR;;;SY;((@User.a == 1) && (@User.b == 2)))(A;;FA;;;WD)"), True)
        self.assertIs(self.abierto("D:NO_ACCESS_CONTROL"), True)

    def test_otra_persona_o_lo_que_no_se_entiende_no_cuenta_como_cerrado(self):
        for d in ("", "O:SYG:SY", "cualquier cosa", "D:", "D:P", "D:(A;;FA;;;SY", "D:(A;;FA;;;SY)basura",
                  "D:(??;;FA;;;SY)", "D:(A;;FA;;;SY)(A;;FA;;;S-1-5-21-1-2-3-1002)"):
            self.assertIsNone(self.abierto(d), d)
        self.assertIsNone(self.abierto("D:(A;;FA;;;%s)" % self.YO, None))   # sin saber quién es el usuario actual


class SupervisorWindowsTest(unittest.TestCase):
    def test_al_vencer_el_tope_corta_tambien_lo_que_lanzo(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "metodo"
            d.mkdir()
            (d / "seguridad.corriendo").mkdir()
            marca, listo = d / "sigo-vivo", d / "listo"
            nieto = ("import pathlib, time; pathlib.Path({!r}).touch(); time.sleep(25); pathlib.Path({!r}).touch()"
                     .format(str(listo), str(marca)))
            (Path(t) / "seguridad.py").write_text(
                "import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {!r}])\ntime.sleep(60)\n".format(nieto),
                encoding="utf-8")
            m = cargar(AQUI.parent / "seguridad-windows.py")
            m.AQUI, m.TOPE = Path(t), 5
            self.addCleanup(os.chdir, os.getcwd())   # supervisar sale de la carpeta donde está parado
            m.supervisar(d)
            self.assertTrue(listo.exists(), "el proceso de prueba no llegó a arrancar")
            self.assertIn("no terminó ✗", (d / "seguridad.resultado").read_text(encoding="utf-8"))
            self.assertFalse((d / "seguridad.corriendo").exists())
            # margen ancho: con la máquina cargada, el corte llegaba después de los 8 s y la prueba fallaba sin que nada estuviera roto
            time.sleep(max(0, listo.stat().st_mtime + 27 - time.time()))
            self.assertFalse(marca.exists())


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
        self.segundo_plano()

    def segundo_plano(self):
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

    def test_corre_en_segundo_plano_y_avisa_una_sola_vez(self):   # sin skip: simulada, corre también en Linux
        self.segundo_plano()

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

    def test_corrida_cortada_se_reintenta_al_otro_dia_y_no_espera_el_mes(self):
        self.repo_limpio("mi-repo")
        self.lista([{"ruta": "~/mi-repo"}])
        ultimo, res = self.metodo / "seguridad.ultimo", self.metodo / "seguridad.resultado"

        def hace(horas):
            for p in (self.candado, ultimo):
                os.utime(str(p), (time.time() - horas * 3600,) * 2)
        self.candado.mkdir()
        ultimo.write_text("")
        hace(2)
        self.auto()
        self.assertTrue(self.candado.exists())       # hoy ya se probó: espera a mañana
        self.assertFalse(res.exists())
        hace(25)
        self.auto()
        self.assertTrue(self.esperar(lambda: self.termino() and res.read_text(encoding="utf-8").startswith("ok ")))

    def test_con_un_contador_que_no_se_puede_escribir_espera_al_mes(self):
        """Sin contador no hay forma de saber cuántas van: insistir todos los días para siempre es peor que esperar."""
        m = cargar(AQUI.parent / "seguridad-windows.py")
        (self.metodo / "seguridad.cortes").mkdir()
        candado = self.metodo / "seguridad.corriendo"
        candado.mkdir()
        hace_dos_dias = time.time() - 2 * 24 * 3600
        os.utime(str(candado), (hace_dos_dias, hace_dos_dias))
        with mock.patch.object(m.subprocess, "Popen", side_effect=AssertionError("no tenía que reintentar")):
            m.lanzar(self.metodo)
            m.lanzar(self.metodo)
        self.assertIn("no insiste", (self.metodo / "seguridad.resultado").read_text(encoding="utf-8"))

    def test_tras_tres_cortes_seguidos_espera_al_mes(self):
        m = cargar(AQUI.parent / "seguridad-windows.py")
        ultimo, res = self.metodo / "seguridad.ultimo", self.metodo / "seguridad.resultado"
        lanzados = []
        with mock.patch.object(m.subprocess, "Popen", lambda *a, **k: lanzados.append(a)):   # nunca llega a correr: se corta
            for _ in range(4):
                m.lanzar(self.metodo)
                for p in (self.candado, ultimo):
                    if p.exists():
                        os.utime(str(p), (time.time() - 25 * 3600,) * 2)
        self.assertEqual(len(lanzados), 3)
        self.assertFalse(self.candado.exists())
        self.assertIn("no insiste", res.read_text(encoding="utf-8"))
        with mock.patch.object(m.subprocess, "Popen", lambda *a, **k: lanzados.append(a)):
            m.lanzar(self.metodo)
            self.assertEqual(len(lanzados), 3)
            os.utime(str(ultimo), (time.time() - 31 * 24 * 3600,) * 2)
            m.lanzar(self.metodo)
        self.assertEqual(len(lanzados), 4)

    def test_si_el_reintento_tambien_falla_lo_dice(self):
        self.lista([{"ruta": "~/no-importa"}])
        (self.metodo / "seguridad").write_text("")   # no puede escribir los informes
        self.candado.mkdir()
        (self.metodo / "seguridad.ultimo").write_text("")
        for p in (self.candado, self.metodo / "seguridad.ultimo"):
            os.utime(str(p), (time.time() - 25 * 3600,) * 2)
        self.auto()
        self.assertTrue(self.esperar(self.termino))
        self.assertIn("no terminó ✗", (self.metodo / "seguridad.resultado").read_text(encoding="utf-8"))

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
        if os.name == "nt":   # un programa válido que no es git: si lo usara, REPO-001 no daría PASS
            shutil.copyfile(os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe"), str(proyecto / "git.exe"))
        antes = os.getcwd()
        os.chdir(str(proyecto))
        try:
            self.auto()
        finally:
            os.chdir(antes)
        self.assertTrue(self.esperar(self.termino))
        self.assertEqual(self.estados()["REPO-001"], "PASS")
        self.assertTrue((self.metodo / "seguridad.resultado").read_text(encoding="utf-8").startswith("ok "))


sys.path.insert(0, str(Path(__file__).resolve().parent))
from _aparte import aparte  # noqa: E402

load_tests = aparte(__file__)   # archivo pesado: en el paquete entero corre en su propio proceso, a la par del resto

if __name__ == "__main__":
    unittest.main()
