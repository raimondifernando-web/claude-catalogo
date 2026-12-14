"""Pruebas de las ayudas de _bash.py (las usan las pruebas de scripts de bash). Solo biblioteca estándar."""
import os
import tempfile
import unittest
from pathlib import Path

from _bash import escribir_ejecutable, ruta_bash


class EscribirEjecutableTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    @unittest.skipIf(os.name == "nt", "crear enlaces simbólicos en Windows pide permisos de administrador")
    def test_no_escribe_a_traves_de_un_enlace(self):
        # el caso del 2026-12-14: un «python» de prueba que era un enlace al Python real
        real = self.d / "real" / "python3.12"
        real.parent.mkdir()
        real.write_bytes(b"PROGRAMA REAL")
        falso = self.d / "bin" / "python"
        falso.parent.mkdir()
        falso.symlink_to(real)
        escribir_ejecutable(falso, "#!/bin/sh\nexit 9\n")
        self.assertEqual(real.read_bytes(), b"PROGRAMA REAL")
        self.assertFalse(falso.is_symlink())
        self.assertEqual(falso.read_bytes(), b"#!/bin/sh\nexit 9\n")

    def test_fin_de_linea_lf_y_ejecutable(self):
        g = self.d / "graphify"
        escribir_ejecutable(g, "#!/bin/bash\necho hola\n")
        escribir_ejecutable(g, "#!/bin/bash\necho otra\n")   # se puede reescribir
        self.assertEqual(g.read_bytes(), b"#!/bin/bash\necho otra\n")
        if os.name != "nt":
            self.assertTrue(os.access(str(g), os.X_OK))

    def test_no_pisa_una_carpeta(self):
        (self.d / "c").mkdir()
        with self.assertRaises(IsADirectoryError):
            escribir_ejecutable(self.d / "c", "x")


    def test_fuera_de_la_carpeta_temporal_no_escribe(self):
        with self.assertRaises(ValueError):
            escribir_ejecutable(Path(__file__).resolve().parent / "no-deberia-existir", "x")
        self.assertFalse((Path(__file__).resolve().parent / "no-deberia-existir").exists())

class RutaBashTest(unittest.TestCase):
    def test_ruta(self):
        if os.name == "nt":
            self.assertEqual(ruta_bash("D:\\a\\b c"), "/d/a/b c")
        else:
            self.assertEqual(ruta_bash("/tmp/x"), "/tmp/x")


if __name__ == "__main__":
    unittest.main()
