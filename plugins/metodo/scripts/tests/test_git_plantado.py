"""Los programas de ramas y copias no usan un «git» dejado en la carpeta del proyecto (en Windows se busca ahí primero)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


class GitPlantado(unittest.TestCase):
    def test_se_apaga_la_busqueda_en_la_carpeta_actual(self):
        for nombre in ("copias-de-trabajo", "ramas-que-pisan"):
            codigo = ("import os, runpy, sys; sys.argv = ['x', '--help']\n"
                      "try: runpy.run_path({!r}, run_name='__main__')\n"
                      "except SystemExit: pass\n"
                      "print('valor=' + str(os.environ.get('NoDefaultCurrentDirectoryInExePath')))").format(str(SCRIPTS / nombre))
            env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
            r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, encoding="utf-8", errors="replace", env=env)
            self.assertIn("valor=1", r.stdout, nombre + r.stderr)

    @unittest.skipUnless(os.name == "nt", "solo Windows busca programas en la carpeta actual")
    def test_en_windows_usa_el_git_de_verdad(self):
        with tempfile.TemporaryDirectory() as t:
            for c in (["init", "-q", "-b", "main"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"]):
                subprocess.run([shutil.which("git"), "-C", t, *c], check=True)
            shutil.copyfile(os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe"), os.path.join(t, "git.exe"))
            env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
            r = subprocess.run([sys.executable, str(SCRIPTS / "copias-de-trabajo"), "listar"], cwd=t, env=env,
                               capture_output=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
