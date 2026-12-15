"""El registro de IA con «no entrenar» existe siempre, nace vacío y nadie lo llena ni lo pisa."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))
import radar_ruteo  # noqa: E402
import registro_no_entrena as reg  # noqa: E402


class RegistroTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Path(self.tmp.name) / "config con espacios y ñ"
        self.cfg.mkdir()
        self.archivo = self.cfg / "metodo" / "no-entrena.txt"

    def abrir_sesion(self):
        """Lo mismo que corre el hook al abrir una sesión, con todo el HOME en la carpeta temporal."""
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.cfg), HOME=self.tmp.name, USERPROFILE=self.tmp.name)
        env.pop("CLAUDE_PLUGIN_ROOT", None)
        r = subprocess.run([sys.executable, str(SCRIPTS / "reglas.py"), "sincronizar"], env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_al_abrir_una_sesion_se_crea_solo_y_se_avisa_una_vez(self):
        self.assertFalse(self.archivo.exists())
        self.assertIn("no-entrena.txt", self.abrir_sesion())
        self.assertTrue(self.archivo.is_file())
        self.assertNotIn("no-entrena.txt", self.abrir_sesion())

    def test_nace_sin_ninguna_ia_para_el_ruteo(self):
        reg.asegurar(self.cfg)
        self.assertEqual(radar_ruteo.leer_registro(self.cfg / "metodo", str.lower), set())
        lineas = self.archivo.read_text(encoding="utf-8").splitlines()
        self.assertTrue(lineas)
        self.assertTrue(all(l.startswith("#") for l in lineas))

    def test_lo_que_anoto_la_persona_no_se_toca(self):
        self.archivo.parent.mkdir()
        propio = "Una IA | 2026-12-01 | contrato leído\r\n".encode("utf-8")
        self.archivo.write_bytes(propio)
        self.abrir_sesion()
        self.assertEqual(self.archivo.read_bytes(), propio)

    def test_un_archivo_vacio_de_la_persona_tampoco_se_toca(self):
        self.archivo.parent.mkdir()
        self.archivo.write_bytes(b"")
        self.assertEqual(reg.asegurar(self.cfg), "")
        self.assertEqual(self.archivo.read_bytes(), b"")

    def test_no_escribe_a_traves_de_enlaces(self):
        afuera = Path(self.tmp.name) / "afuera"
        afuera.mkdir()
        try:
            os.symlink(str(afuera), str(self.cfg / "metodo"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("este sistema no deja crear enlaces")
        self.assertEqual(reg.asegurar(self.cfg), "")
        self.assertEqual(list(afuera.iterdir()), [])
        os.unlink(str(self.cfg / "metodo"))
        (self.cfg / "metodo").mkdir()
        os.symlink(str(afuera / "x.txt"), str(self.archivo))      # enlace a algo que no existe
        self.assertEqual(reg.asegurar(self.cfg), "")
        self.assertFalse((afuera / "x.txt").exists())


if __name__ == "__main__":
    unittest.main()
