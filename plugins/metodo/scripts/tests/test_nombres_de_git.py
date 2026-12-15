"""Los programas que le piden a git una lista de archivos leen bien cualquier nombre (acentos, eñes, espacios, comillas).
Todo en repos de juguete, con git aislado de la configuración de la computadora."""
import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
METODO = AQUI.parent
PLUGINS = METODO.parents[1]
CLAVES = PLUGINS / "escala-desarrollo/skills/revision-seguridad/scripts/claves-en-historial.py"
TRASPASOS = PLUGINS / "base-segura/skills/session-handoff/scripts"
FALSA = "AKIA" + "ABCDEFGHIJKLMNOP"      # armada acá: el repo no guarda ningún texto con forma de clave
NOMBRE = "reunión de mañana.md"


def cargar(nombre, ruta):
    with mock.patch.object(sys, "path", [str(Path(ruta).parent)] + sys.path):
        loader = importlib.machinery.SourceFileLoader(nombre, str(ruta))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(nombre, loader))
        loader.exec_module(mod)
    return mod


class ConRepo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        entorno = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        entorno.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", CLAUDE_CONFIG_DIR=str(self.base / "config"))
        p = mock.patch.dict(os.environ, entorno, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.git("init", "-q", "-b", "main")

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", "-C", str(cwd or self.repo), *args], capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def guardar(self, *archivos):
        for nombre, texto in archivos:
            p = self.repo / nombre
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(texto.encode("utf-8"))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")


class ClavesEnElHistorial(ConRepo):
    def correr(self, carpeta=None):
        r = subprocess.run([sys.executable, str(CLAVES), str(carpeta or self.repo)], capture_output=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertNotIn(FALSA, r.stdout + r.stderr)
        return r

    def test_nombres_con_acentos_espacios_y_comillas(self):
        nombres = ["contraseñas.txt", "año 木.txt", "con espacio.txt"] + ([] if os.name == "nt" else ['con"comilla.txt', "con\ttab.txt"])
        self.guardar(*[(n, f"x {FALSA}\n") for n in nombres])
        out = self.correr().stdout
        self.assertEqual(out.count("tipo=clave-aws"), len(nombres), out)
        self.assertIn("archivo=contraseñas.txt ", out)

    def test_la_configuracion_de_git_de_la_persona_no_la_ciega(self):
        self.guardar(("año.txt", f"x {FALSA}\n"), ("sub/b.txt", "nada\n"))
        for clave, valor in (("diff.noprefix", "true"), ("core.quotePath", "true"), ("log.showRoot", "false"), ("diff.relative", "true"),
                             ("color.ui", "always")):
            self.git("config", clave, valor)
            self.assertIn("archivo=año.txt ", self.correr(self.repo / "sub").stdout, clave)
            self.git("config", "--unset", clave)

    def test_una_linea_que_parece_encabezado_no_corta_la_busqueda(self):
        self.guardar(("a.txt", f"++ x\n{FALSA}\n"), ("b.txt", f"uno\rdos {FALSA}\n"))
        self.assertEqual(self.correr().stdout.count("tipo=clave-aws"), 2)

    def test_lo_que_git_trata_como_binario(self):
        self.guardar((".gitattributes", "*.txt -diff\n"), ("a.txt", f"x {FALSA}\n"))
        (self.repo / "b.env").write_bytes(f"X={FALSA}\r\n".encode("utf-16"))   # así guarda el PowerShell de Windows con «>»
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "y")
        self.assertEqual(self.correr().stdout.count("tipo=clave-aws"), 2)

    def test_lo_agregado_al_unir_dos_ramas(self):
        self.guardar(("a.txt", "uno\n"))
        self.git("checkout", "-q", "-b", "otra")
        self.guardar(("b.txt", "dos\n"))
        self.git("checkout", "-q", "main")
        self.guardar(("c.txt", "tres\n"))
        self.git("merge", "-q", "--no-ff", "--no-commit", "otra")
        self.guardar(("d.txt", f"x {FALSA}\n"))
        self.assertIn("archivo=d.txt ", self.correr().stdout)

    def test_una_copia_parcial_o_el_tope_no_son_todo_el_historial(self):
        self.guardar(("a.txt", "uno\n"))
        self.guardar(("a.txt", "dos\n"))
        self.git("clone", "-q", "--depth", "1", self.repo.as_uri(), str(self.base / "parcial"))
        r = self.correr(self.base / "parcial")
        self.assertEqual((r.returncode, "INCOMPLETO" in r.stdout), (2, True), r.stdout)
        mod = cargar("claves", CLAVES)
        mod.MAX_COMMITS = 1
        with mock.patch.object(sys, "argv", ["x", str(self.repo)]), mock.patch("builtins.print") as salida:
            self.assertEqual(mod.main(), 2)
        self.assertIn("INCOMPLETO", str(salida.call_args))

    def test_sigue_en_el_codigo_se_mira_en_todo_el_repo(self):
        self.guardar(("a.txt", f"x {FALSA}\n"), ("sub/b.txt", "nada\n"))
        self.assertIn("sigue_en_el_commit_actual=sí", self.correr(self.repo / "sub").stdout)

    def test_si_git_falla_no_dice_cero(self):
        self.guardar(("a.txt", "uno\n"), ("b.txt", "dos\n"))
        objeto = self.git("rev-parse", "HEAD:b.txt").strip()
        ruta = self.repo / ".git/objects" / objeto[:2] / objeto[2:]
        ruta.chmod(0o644)
        ruta.unlink()
        r = self.correr()
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertNotIn("RESUMEN", r.stdout)


class NombresProhibidos(ConRepo):
    def test_un_nombre_con_eñe_en_el_archivo_se_ve(self):
        mod = cargar("nombres_prohibidos", METODO / "nombres-prohibidos")
        self.guardar(("peñaflor.md", "nada\n"))
        mod.LISTA_ACTUAL[:] = ["peñaflor"]
        rx = mod.patron(["peñaflor"])
        self.assertTrue(mod.revisar_arbol(self.repo, "HEAD", rx))
        self.assertTrue(mod.revisar_cambios(self.repo, ["HEAD"], rx))


    def test_un_retorno_de_carro_o_el_color_no_lo_esconden(self):
        mod = cargar("nombres_prohibidos", METODO / "nombres-prohibidos")
        self.guardar(("a.md", "hola\racme corp\n"))
        self.git("config", "color.ui", "always")
        self.git("config", "color.grep", "always")
        mod.LISTA_ACTUAL[:] = ["acme"]
        rx = mod.patron(["acme"])
        self.assertTrue(mod.revisar_arbol(self.repo, "HEAD", rx))
        self.assertTrue(mod.revisar_cambios(self.repo, ["HEAD"], rx))


class OtrosProgramas(ConRepo):
    def test_estructura(self):
        E = cargar("estructura", METODO / "estructura.py")
        self.guardar((NOMBRE, "x\n"))
        self.assertEqual(E.ejecutar_git("ls-files", cwd=self.repo), (0, NOMBRE))

    def test_buzon_cuenta_el_mensaje(self):
        B = cargar("buzon", METODO / "buzon.py")
        self.guardar(("para-cliente/" + NOMBRE, "x\n"))
        remoto = self.base / "remoto.git"
        self.git("init", "-q", "--bare", str(remoto))
        self.git("remote", "add", "origin", str(remoto))
        self.git("push", "-q", "-u", "origin", "main")
        self.assertEqual(B.contar_pendientes(self.repo, "cliente", True), 1)

    def test_traspasos(self):
        C = cargar("create_handoff", TRASPASOS / "create_handoff.py")
        self.guardar((NOMBRE, "x\n"))
        (self.repo / NOMBRE).write_text("y\n", encoding="utf-8")
        self.assertEqual(C.get_git_info(str(self.repo))["modified_files"], [NOMBRE])
        from datetime import datetime
        S = cargar("check_staleness", TRASPASOS / "check_staleness.py")
        self.assertIn(NOMBRE, S.get_changed_files_since(datetime(2020, 1, 1), str(self.repo)))


if __name__ == "__main__":
    unittest.main()
