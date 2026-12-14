"""Los programas de Python sin extensión arrancan aunque no exista «python3» (paridad Windows, metodo 0.86.0).

Disparador: automático — corre en la matriz Mac/Linux/Windows de controles.yml en cada cambio de metodo.
En Windows se usa el bash de Git for Windows (no el de WSL); si no está, la prueba se saltea diciendo por qué.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
PROGRAMAS = ["unir-a-main", "unir-pr", "copias-de-trabajo", "ramas-que-pisan", "nombres-prohibidos", "skill-externa"]
CON_I = {"unir-a-main", "unir-pr", "copias-de-trabajo", "ramas-que-pisan"}


def _bash_de_git():
    if os.name != "nt":
        return "/bin/sh"
    git = shutil.which("git")
    if not git:
        return None
    raiz = Path(git).resolve().parent.parent   # …/Git/cmd/git.exe → …/Git
    for c in (raiz / "bin" / "bash.exe", raiz / "usr" / "bin" / "bash.exe"):
        if c.exists():
            return str(c)
    return None


SH = _bash_de_git()


def _ejecutable(p, texto):
    p.write_text(texto, encoding="utf-8", newline="\n")
    p.chmod(0o755)


@unittest.skipUnless(SH, "no se encontró el bash de Git for Windows")
class LanzadorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.falso = Path(self.tmp.name)
        self.registro = self.falso / "registro.txt"
        py = sys.executable.replace("\\", "/")
        # python3 «de la Microsoft Store»: existe pero sale con error. No hay «python». Solo «py -3» anda.
        _ejecutable(self.falso / "python3", "#!/bin/sh\nexit 9\n")
        _ejecutable(self.falso / "py", f'#!/bin/sh\n[ "$1" = "-3" ] && shift\necho "$@" >> "{self.registro.as_posix()}"\n'
                                       f'exec "{py}" "$@"\n')
        # solo las herramientas del sistema que usa el lanzador (sh, command); sin ningún otro python
        sistema = [d for d in os.environ.get("PATH", "").split(os.pathsep)
                   if d and not any((Path(d) / n).exists() for n in ("python3", "python", "python.exe", "python3.exe", "py.exe"))]
        self.env = dict(os.environ, PATH=os.pathsep.join([str(self.falso)] + sistema))

    def tearDown(self):
        self.tmp.cleanup()

    def correr(self, nombre, *args):
        return subprocess.run([SH, str(SCRIPTS / nombre), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=self.env, timeout=60)

    def test_arrancan_sin_python3_con_py_3_y_conservan_sus_banderas(self):
        for nombre in PROGRAMAS:
            with self.subTest(programa=nombre):
                self.registro.write_text("", encoding="utf-8")
                r = self.correr(nombre, "--help")
                self.assertNotIn("Falta: Python 3", r.stderr)
                self.assertNotIn("command not found", r.stderr)
                usado = self.registro.read_text(encoding="utf-8").strip().splitlines()[-1]   # la primera es la prueba «-c import sys»
                self.assertIn(nombre, usado, "no arrancó con py -3")
                self.assertEqual(usado.split()[0] == "-I", nombre in CON_I, usado)

    def test_sin_ningun_python_lo_dice_en_una_linea(self):
        (self.falso / "py").unlink()
        r = self.correr("ramas-que-pisan", "--help")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Falta: Python 3", r.stderr)

    def test_python_lee_el_lanzador_como_texto_y_conserva_la_ayuda(self):
        for nombre in PROGRAMAS:
            with self.subTest(programa=nombre):
                fuente = (SCRIPTS / nombre).read_text(encoding="utf-8")
                self.assertTrue(fuente.startswith("#!/bin/sh\n''':'\n"))
                ns = {"__name__": "no_main"}
                compile(fuente, nombre, "exec")   # sintaxis válida de Python
                self.assertIn('__doc__ = """', fuente)
                del ns


class FinDeLineaTest(unittest.TestCase):
    def test_gitattributes_fija_lf_en_los_programas(self):
        attrs = (SCRIPTS.parent.parent.parent / ".gitattributes").read_text(encoding="utf-8")
        for nombre in PROGRAMAS + ["*.sh", "*.py"]:
            with self.subTest(patron=nombre):
                self.assertTrue(any(l.split()[:1] and nombre in l and "eol=lf" in l for l in attrs.splitlines()), nombre)


if __name__ == "__main__":
    unittest.main()
