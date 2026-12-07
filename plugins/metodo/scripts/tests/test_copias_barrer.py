"""copias-de-trabajo barrer: limpia las copias unidas en todos los repos propios, con repos de juguete (nada real se toca).
Disparador: encadenado — python3 -m unittest discover -s scripts/tests."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "copias-de-trabajo"
VIEJO = str(int(time.time()) - 2 * 86400)   # commits de hace 2 días: pasan el mínimo de 6 h


def sh(cwd, *args):
    env = dict(os.environ, GIT_AUTHOR_DATE=VIEJO, GIT_COMMITTER_DATE=VIEJO,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, env=env)


@unittest.skipIf(os.name == "nt", "herramienta de Mac/Linux (git, rutas y bash propios); en Windows no se usa")
class Barrer(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-copias-"))
        self.remoto = self.tmp / "remoto.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remoto)], check=True)
        self.proy = self.tmp / "Proyectos" / "uno"
        self.proy.mkdir(parents=True)
        sh(self.proy, "init", "-q", "-b", "main")
        sh(self.proy, "remote", "add", "origin", str(self.remoto))
        (self.proy / "a.txt").write_text("a\n")
        sh(self.proy, "add", "a.txt"); sh(self.proy, "commit", "-qm", "base"); sh(self.proy, "push", "-q", "origin", "main")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def copia(self, tema, unir):
        ruta = self.proy / ".worktrees" / tema
        sh(self.proy, "worktree", "add", "-q", "-b", f"uno/{tema}", str(ruta), "origin/main")
        (ruta / f"{tema}.txt").write_text(tema)
        sh(ruta, "add", f"{tema}.txt"); sh(ruta, "commit", "-qm", tema)
        if unir:
            sh(ruta, "push", "-q", "origin", "HEAD:main")
        return ruta

    def correr(self, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), "barrer", "--raiz", str(self.tmp / "Proyectos"), *extra],
                              capture_output=True, text=True, cwd=str(self.tmp))

    def test_saca_unida_y_deja_la_que_tiene_trabajo(self):
        unida = self.copia("lista", unir=True)
        pendiente = self.copia("a-medias", unir=False)
        seco = self.correr()
        self.assertTrue(unida.exists(), "sin --aplicar no se toca nada")
        r = self.correr("--aplicar")
        self.assertFalse(unida.exists(), r.stdout)
        self.assertTrue(pendiente.exists(), r.stdout)
        self.assertIn("1 con trabajo sin unir", r.stdout)
        self.assertIn("Falta:", r.stdout)
        self.assertEqual(r.returncode, 0, "quedar copias es informe, no error")
        self.assertIn("uno/lista", sh(self.proy, "branch").stdout, "la rama queda")
        self.assertIn("se podrían sacar", seco.stdout)

    def test_no_toca_copia_con_cambios_sin_guardar(self):
        unida = self.copia("sucia", unir=True)
        (unida / "a.txt").write_text("cambio sin guardar\n")
        r = self.correr("--aplicar")
        self.assertTrue(unida.exists(), r.stdout)
        self.assertIn("sin guardar", r.stdout)

    def test_omc_estado_se_saca_pero_plan_frena(self):
        info = self.proy / ".git" / "info"; info.mkdir(exist_ok=True)
        (info / "exclude").write_text(".omc/\n")
        a = self.copia("con-estado", unir=True); (a / ".omc" / "state").mkdir(parents=True)
        (a / ".omc" / "state" / "x.json").write_text("{}")
        b = self.copia("con-plan", unir=True); (b / ".omc" / "plans").mkdir(parents=True)
        (b / ".omc" / "plans" / "plan.md").write_text("trabajo")
        r = self.correr("--aplicar")
        self.assertFalse(a.exists(), r.stdout)
        self.assertTrue(b.exists(), r.stdout)

    def test_todo_al_dia(self):
        self.copia("lista", unir=True)
        r = self.correr("--aplicar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Todo al día ✓", r.stdout)

    def test_candado_puesto_a_mano_no_se_toca(self):
        trabada = self.copia("trabada", unir=True)
        sh(self.proy, "worktree", "lock", "--reason", "la estoy usando", str(trabada))
        r = self.correr("--aplicar")
        self.assertTrue(trabada.exists(), r.stdout)
        self.assertIn("0 copias sacadas", r.stdout)
        solo = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.proy), "limpiar", "--aplicar"],
                              capture_output=True, text=True, cwd=str(self.tmp))
        self.assertIn("candado puesto a mano", solo.stdout)

    def test_no_corre_fsmonitor_de_un_repo_ajeno(self):
        marca = self.tmp / "se-ejecuto"
        self.copia("lista", unir=True)
        sh(self.proy, "config", "core.fsmonitor", f"touch {marca}; false")   # después de armar: el git de la prueba no la dispara
        self.correr("--aplicar")
        self.assertFalse(marca.exists(), "barrer no debe ejecutar programas configurados en el repo")

    def test_no_entra_a_plugins_ajenos(self):
        ajeno = self.tmp / "Proyectos" / "plugins" / "marketplaces" / "otro"
        ajeno.mkdir(parents=True)
        sh(ajeno, "init", "-q", "-b", "main")
        r = self.correr()
        self.assertNotIn("otro", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
