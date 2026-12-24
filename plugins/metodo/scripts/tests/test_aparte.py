#!/usr/bin/env python3
"""test_aparte.py — lo que corre en un proceso aparte no se pierde ni sale verde por error (ver _aparte.py).
Correr: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_aparte.py" -v"""
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _aparte as A  # noqa: E402

AQUI = Path(__file__).resolve().parent


class EnUnProcesoAparte(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reparto = A.Reparto()

    @classmethod
    def tearDownClass(cls):
        cls.reparto.cerrar()

    def correr(self, cuerpo, tope=60):
        """Corre un archivo de prueba de juguete por el camino del paquete entero y devuelve {nombre: resultado} y el detalle."""
        with tempfile.TemporaryDirectory() as td:
            nombre = f"test_juguete_{os.path.basename(td)}"
            f = Path(td).resolve() / f"{nombre}.py"
            f.write_text("import os, sys, time, unittest\n" + textwrap.dedent(cuerpo), encoding="utf-8")
            sys.path.insert(0, str(f.parent))
            try:
                pruebas = unittest.defaultTestLoader.loadTestsFromName(nombre)
            finally:
                sys.path.remove(str(f.parent))
                sys.modules.pop(nombre, None)
            sueltas = list(A.una_por_una(pruebas))
            pedido = A.Archivo(self.reparto, f, sueltas, tope)
            r = unittest.TestResult()
            unittest.TestSuite(A.Eco(t, pedido) for t in sueltas).run(r)
        self.assertEqual(r.errors, [])
        salida = {t.id().rpartition(".")[2]: ("falla", d) for t, d in r.failures}
        salida.update({t.id().rpartition(".")[2]: ("salteada", d) for t, d in r.skipped})
        self.assertEqual(r.testsRun, pruebas.countTestCases())
        return salida, r

    def test_cada_resultado_llega_con_su_nombre(self):
        s, r = self.correr("""
            class C(unittest.TestCase):
                def test_bien(self): pass
                def test_mal(self): self.assertEqual(1, 2)
                def test_error(self): raise KeyError("roto")
                @unittest.skip("motivo del salteo")
                def test_salteada(self): pass
                def test_sub(self):
                    for i in range(3):
                        with self.subTest(i=i): self.assertNotEqual(i, 1)
                @unittest.expectedFailure
                def test_se_esperaba_la_falla(self): self.fail()
                @unittest.expectedFailure
                def test_se_esperaba_y_paso(self): pass
        """)
        self.assertEqual(r.testsRun, 7)
        self.assertEqual({k: v[0] for k, v in s.items()},
                         {"test_mal": "falla", "test_error": "falla", "test_salteada": "salteada", "test_sub": "falla", "test_se_esperaba_y_paso": "falla"})
        self.assertIn("1 != 2", s["test_mal"][1])
        self.assertIn("roto", s["test_error"][1])
        self.assertIn("motivo del salteo", s["test_salteada"][1])

    def test_si_el_proceso_se_corta_lo_que_falta_es_falla(self):
        s, _ = self.correr("""
            class C(unittest.TestCase):
                def test_1(self): pass
                def test_2(self): os._exit(0)
                def test_3(self): pass
        """)
        self.assertEqual(sorted(s), ["test_1", "test_2", "test_3"])
        self.assertIn("C.test_2", s["test_3"][1])   # dice cuál fue la última que arrancó

    def test_si_se_cuelga_se_corta_y_dice_donde(self):
        s, _ = self.correr("""
            class C(unittest.TestCase):
                def test_1(self): time.sleep(120)
        """, tope=5)
        self.assertIn("cortado a los 5 segundos", s["test_1"][1])
        self.assertIn("C.test_1", s["test_1"][1])

    def test_lo_que_vale_para_toda_la_clase(self):
        s, _ = self.correr("""
            class NoArma(unittest.TestCase):
                @classmethod
                def setUpClass(cls): raise RuntimeError("no arma")
                def test_a(self): pass
            class NoDesarma(unittest.TestCase):
                @classmethod
                def tearDownClass(cls): raise RuntimeError("no desarma")
                def test_b(self): pass
            class Salteada(unittest.TestCase):
                @classmethod
                def setUpClass(cls): raise unittest.SkipTest("acá no va")
                def test_c(self): pass
            class Bien(unittest.TestCase):
                def test_d(self): pass
        """)
        self.assertEqual({k: v[0] for k, v in s.items()}, {"test_a": "falla", "test_b": "falla", "test_c": "salteada"})

    def test_una_falla_no_se_pisa(self):
        s, _ = self.correr("""
            class C(unittest.TestCase):
                def tearDown(self): self.skipTest("salteo tardío")
                def test_a(self): self.fail("primero falló")
            class Sub(unittest.TestCase):
                def test_b(self):
                    with self.subTest(1): self.fail("falló el sub")
                    self.skipTest("y después se salteó")
                def test_c(self):
                    with self.subTest(1): self.skipTest("solo el sub")
            class Repetida(unittest.TestCase):
                veces = 0
                def test_d(self):
                    type(self).veces += 1
                    self.assertGreater(type(self).veces, 1)
            Otra = Repetida
            class Salteada(unittest.TestCase):
                @classmethod
                def setUpClass(cls): raise unittest.SkipTest("acá no va")
                def test_e(self): pass
        """)
        self.assertEqual({k: v[0] for k, v in s.items()},
                         {"test_a": "falla", "test_b": "falla", "test_c": "salteada", "test_d": "falla", "test_e": "salteada"})

    def test_si_el_proceso_no_termina_sano_fallan_todas_aunque_hayan_pasado(self):
        for final in ("os._exit(3)", "os._exit(0)", "raise RuntimeError('módulo')", "time.sleep(60)"):
            with self.subTest(final):
                s, _ = self.correr(f"""
                    def tearDownModule(): {final}
                    class C(unittest.TestCase):
                        def test_1(self): pass
                    class Salteada(unittest.TestCase):
                        @classmethod
                        def setUpClass(cls): raise unittest.SkipTest("acá no va")
                        def test_2(self): pass
                """, tope=5)
                self.assertEqual({k: v[0] for k, v in s.items()}, {"test_1": "falla", "test_2": "falla"})

    def test_una_falla_que_nadie_mostraria_hace_fallar_el_archivo(self):
        de_la_clase = """
            def armar():
                class C(unittest.TestCase):
                    @classmethod
                    def tearDownClass(cls): raise RuntimeError("no desarma")
                    def test_1(self): pass
                return C
            C = armar()
        """
        solo_en_la_hija = """
            class C(unittest.TestCase):
                def test_1(self): pass
                if "METODO_PRUEBAS_APARTE" in os.environ:
                    def test_2(self): self.fail()
        """
        for cuerpo in (de_la_clase, solo_en_la_hija):
            with self.subTest(cuerpo):
                s, _ = self.correr(cuerpo)
                self.assertEqual({k: v[0] for k, v in s.items()}, {"test_1": "falla"})

    def test_lo_que_cambian_las_demas_pruebas_no_le_llega(self):
        with mock.patch.dict(os.environ, {"DE_OTRA_PRUEBA": "1"}), mock.patch.object(subprocess, "Popen", side_effect=OSError):
            s, _ = self.correr("""
                class C(unittest.TestCase):
                    def test_1(self): self.assertNotIn("DE_OTRA_PRUEBA", os.environ)
                    def test_2(self): self.assertNotIn("METODO_PRUEBAS_APARTE", os.environ)
            """)
        self.assertEqual(s, {})

    def test_no_creen_que_hay_una_persona_en_la_terminal(self):
        s, _ = self.correr("""
            class C(unittest.TestCase):
                def test_1(self):
                    self.assertFalse(sys.stdin.isatty())
                    self.assertEqual(sys.stdin.read(), "")
        """)
        self.assertEqual(s, {})

    def test_si_el_archivo_no_arranca_todas_fallan(self):
        s, _ = self.correr("""
            if os.environ.get("METODO_PRUEBAS_APARTE"): raise RuntimeError("solo se rompe en la hija")
            class C(unittest.TestCase):
                def test_1(self): pass
        """)
        self.assertIn("solo se rompe en la hija", s["test_1"][1])


class CuandoSeUsa(unittest.TestCase):
    def test_con_un_solo_archivo_corre_como_siempre(self):
        lt, suite = A.aparte("no-existe.py"), unittest.TestSuite()
        for patron in ("test_buzon.py", None):
            self.assertIs(lt(unittest.defaultTestLoader, suite, patron), suite)

    def test_adentro_de_la_hija_no_abre_otra(self):
        lt, suite = A.aparte("no-existe.py"), unittest.TestSuite()
        with mock.patch.dict(os.environ, {A.EN_LA_HIJA: "1"}):
            self.assertIs(lt(unittest.defaultTestLoader, suite, "test*.py"), suite)

    def test_los_archivos_que_lo_usan_se_nombran_a_si_mismos(self):
        usan = [f for f in AQUI.glob("test_*.py") if re.search(r"^load_tests\b", f.read_text(encoding="utf-8"), re.M)]
        self.assertGreater(len(usan), 5)
        for f in usan:
            self.assertRegex(f.read_text(encoding="utf-8"), r"(?m)^load_tests = aparte\(__file__\)", f.name)

    def test_se_pueden_pedir_por_su_nombre_completo(self):
        raiz = AQUI.parents[3]
        r = subprocess.run([sys.executable, "-c", "import unittest; print(unittest.defaultTestLoader.loadTestsFromName("
                            "'plugins.metodo.scripts.tests.test_buzon').countTestCases())"], cwd=raiz, capture_output=True, text=True)
        self.assertGreater(int(r.stdout or 0), 10, r.stderr[-500:])

    def test_si_cortan_el_paquete_no_queda_nada_corriendo(self):
        with tempfile.TemporaryDirectory() as td:
            f, marca = Path(td) / "test_juguete_largo.py", Path(td) / "marca.txt"
            f.write_text("import subprocess, sys, unittest\nclass C(unittest.TestCase):\n    def test_1(self):\n"
                         "        subprocess.run([sys.executable, '-c', \"import time\\nwhile True:\\n    open(%r, 'a').write('x')\\n    "
                         "time.sleep(0.1)\" % " + repr(str(marca)) + "])\n", encoding="utf-8")
            reparto = A.Reparto()
            try:
                A.Archivo(reparto, f, [])
                limite = time.monotonic() + 30
                while not marca.exists() and time.monotonic() < limite:
                    time.sleep(0.1)
                self.assertTrue(marca.exists(), "el proceso no arrancó")
            finally:
                reparto.cerrar()
            antes = marca.stat().st_size
            time.sleep(1)
            self.assertEqual(marca.stat().st_size, antes)
            self.assertFalse(reparto.carpeta.exists())


if __name__ == "__main__":
    unittest.main()
