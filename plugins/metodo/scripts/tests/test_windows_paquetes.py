"""Los programas de los otros paquetes (no metodo) que tienen que andar igual en Windows (plan de paridad, paso 6).

Disparador: automático — corre en la matriz Mac/Linux/Windows de controles.yml en cada cambio. Vive acá porque es la
única carpeta de pruebas que corre en la matriz.
"""
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[3]
HANDOFF = PLUGINS / "base-segura" / "skills" / "session-handoff" / "scripts"
AUDITOR = PLUGINS / "base-segura" / "skills" / "skill-security-auditor" / "scripts" / "skill_security_auditor.py"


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


if __name__ == "__main__":
    unittest.main()
