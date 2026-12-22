"""Pruebas de reglas.py: el bloque de reglas se pone al día solo y no toca lo propio del usuario.

Corre con CLAUDE_CONFIG_DIR apuntando a una carpeta temporal: nunca toca la ficha real.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI.parent / "reglas.py"
PLANTILLA = AQUI.parent.parent / "templates" / "REGLAS-DEL-METODO.md"

sys.path.insert(0, str(AQUI.parent))
ES_WINDOWS = os.name == "nt"
import excepciones  # noqa: E402
import reglas  # noqa: E402  (desde 0.85.0 también corre en Windows: candado con msvcrt)


def correr(config_dir):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(config_dir))
    env.pop("CLAUDE_PLUGIN_ROOT", None)
    return subprocess.run([sys.executable, str(SCRIPT), "sincronizar"], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=30)


def sin_guia(lineas):
    """Quita el bloque de la guía de modelos (con su línea en blanco de antes): estas pruebas miran solo las reglas."""
    if reglas.GINI in lineas and reglas.GFIN in lineas:
        a, b = lineas.index(reglas.GINI), lineas.index(reglas.GFIN)
        if a > 0 and lineas[a - 1] == "":
            a -= 1
        return lineas[:a] + lineas[b + 1:]
    return lineas


def bloque_de_un_cliente():
    """La plantilla más la línea que dice quién manda (antes de la regla 1), y nada más."""
    b = reglas.bloque_nuevo(PLANTILLA)
    i = next(k for k, l in enumerate(b) if l.startswith("1. **"))
    return b[:i] + [excepciones.MANDA, ""] + b[i:]


class ReglasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self.tmp.name) / "config"
        self.cfg.mkdir()
        self.ficha = self.cfg / "CLAUDE.md"

    def tearDown(self):
        self.tmp.cleanup()

    def test_plantilla_tiene_24_reglas(self):
        primera = PLANTILLA.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(primera, "# Las 26 reglas del método")
        self.assertIn("\n19. **Una pieza por función; buscar antes de crear.**", PLANTILLA.read_text(encoding="utf-8"))

    def test_version_corta_tiene_las_mismas_reglas_que_la_completa(self):
        import re
        completa = PLANTILLA.with_name("REGLAS-DEL-METODO-COMPLETO.md").read_text(encoding="utf-8")
        corta = PLANTILLA.read_text(encoding="utf-8")
        numeros = lambda t: [int(n) for n in re.findall(r"^(\d+)\.\s", t, re.M)]
        self.assertEqual(numeros(corta), list(range(1, 27)))
        self.assertEqual(numeros(completa), list(range(1, 27)))
        self.assertIn("REGLAS-DEL-METODO-COMPLETO.md", corta)   # el puntero al texto completo
        for umbral in ("70 %", "90 %", "85 %", "2 vueltas", "60/80/90 %", "`git add -A`", "aviso-<tema>.md", "security-checks"):
            self.assertIn(umbral, corta)

    def test_bloque_viejo_entre_marcas_se_actualiza_sin_tocar_lo_propio(self):
        viejo = [reglas.INI, "# Las 18 reglas del método", "", "1. regla vieja", reglas.FIN]
        propio_arriba = ["# Mi ficha", "Lo mío de arriba: no se toca.", ""]
        propio_abajo = ["", "## Lo mío de abajo", "- tampoco se toca"]
        self.ficha.write_text("\n".join(propio_arriba + viejo + propio_abajo) + "\n", encoding="utf-8")

        r = correr(self.cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Reglas del método actualizadas a 26 ✓", r.stdout)

        texto = sin_guia(self.ficha.read_text(encoding="utf-8").splitlines())
        self.assertEqual(texto[:3], propio_arriba)
        self.assertEqual(texto[-3:], propio_abajo)
        a, b = texto.index(reglas.INI), texto.index(reglas.FIN)
        self.assertEqual(texto[a:b + 1], bloque_de_un_cliente())
        self.assertIn("# Las 26 reglas del método", texto)
        self.assertTrue(any(l.startswith("19. **Una pieza por función") for l in texto))
        self.assertEqual(len(list(self.cfg.glob("CLAUDE.md.antes-reglas-*"))), 1)

        # segunda vez: no cambia nada y no dice nada
        r2 = correr(self.cfg)
        self.assertNotIn("Reglas del método", r2.stdout)   # ya al día: no repite el aviso (la línea del nombre sí sale en cada arranque)
        self.assertEqual(len(list(self.cfg.glob("CLAUDE.md.antes-reglas-*"))), 1)

    def test_bloque_largo_sin_marcas_se_migra_a_la_version_corta(self):
        completa = PLANTILLA.with_name("REGLAS-DEL-METODO-COMPLETO.md").read_text(encoding="utf-8").splitlines()
        hasta = next(i for i, l in enumerate(completa) if reglas.FIN_LEGADO in l)
        largo = [completa[0]] + completa[4:hasta + 1]          # copiado a mano, sin marcas, hasta la regla 15
        self.ficha.write_text("\n".join(["Lo mío.", ""] + largo + ["", "Lo mío de abajo."]) + "\n", encoding="utf-8")
        r = correr(self.cfg)
        self.assertIn("Reglas del método actualizadas a 26 ✓", r.stdout)
        texto = sin_guia(self.ficha.read_text(encoding="utf-8").splitlines())
        self.assertEqual(texto[texto.index(reglas.INI):texto.index(reglas.FIN) + 1], bloque_de_un_cliente())
        self.assertEqual(texto[0], "Lo mío.")
        self.assertEqual(texto[-1], "Lo mío de abajo.")

    def test_ficha_sin_reglas_las_agrega_al_final(self):
        self.ficha.write_text("Lo mío.\n", encoding="utf-8")
        r = correr(self.cfg)
        self.assertIn("Reglas del método agregadas (26) ✓", r.stdout)
        texto = self.ficha.read_text(encoding="utf-8")
        self.assertTrue(texto.startswith("Lo mío.\n"))
        self.assertIn(reglas.INI, texto)

    def test_marcas_incompletas_no_toca(self):
        original = "Lo mío.\n" + reglas.INI + "\n# Las 18 reglas del método\n"
        self.ficha.write_text(original, encoding="utf-8")
        r = correr(self.cfg)
        self.assertIn("✗", r.stdout)
        self.assertEqual(self.ficha.read_text(encoding="utf-8"), original)


class NombreTest(unittest.TestCase):
    def ficha(self, texto):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        f = Path(d.name) / "CLAUDE.md"
        if texto is not None:
            f.write_text(texto, encoding="utf-8")
        return f

    def test_campo_presente(self):
        self.assertIn("Quién habla: Ana.", reglas.aviso_nombre(self.ficha("# Yo\nLlamame: Ana\n")))

    def test_campo_con_negritas_y_vineta(self):
        self.assertIn("Quién habla: Fer.", reglas.aviso_nombre(self.ficha("- **Llamame:** Fer\n")))

    def test_nombre_formal_distinto_usa_el_preferido(self):
        s = reglas.aviso_nombre(self.ficha("- **Nombre:** Fernando Raimondi\n- **Llamame:** Fer\n"))
        self.assertIn("Quién habla: Fer.", s)
        self.assertNotIn("Fernando", s)

    def test_solo_nombre_formal_no_alcanza_pregunta(self):
        s = reglas.aviso_nombre(self.ficha("- **Nombre:** Fernando Raimondi\nMe llamo: Fernando\n"))
        self.assertIn("Falta cómo querés que te llame", s)
        self.assertIn("¿cómo querés que te llame?", s)

    def test_campo_ausente_pregunta_una_vez_y_guarda(self):
        f = self.ficha("# Mi ficha\n")
        self.assertIn("Falta cómo querés que te llame", reglas.aviso_nombre(f))
        with open(f, "a", encoding="utf-8") as fh:      # lo que hace Claude después de preguntar
            fh.write("Llamame: Lu\n")
        reglas.sincronizar(PLANTILLA, f)                # el bloque de reglas se reescribe: la línea sobrevive
        self.assertIn("Quién habla: Lu.", reglas.aviso_nombre(f))
        self.assertNotIn("Falta", reglas.aviso_nombre(f))

    def test_varias_personas_pregunta_quien_es(self):
        s = reglas.aviso_nombre(self.ficha("Personas en esta computadora: Ana, Luis y Marta\n"))
        self.assertIn("trabajan 3 (Ana, Luis, Marta)", s)
        self.assertIn("Preguntá quién es ANTES", s)

    def test_sin_ficha_avisa_que_falta(self):
        self.assertIn("Falta cómo querés que te llame", reglas.aviso_nombre(self.ficha(None)))

    def test_el_ejemplo_dentro_del_bloque_no_cuenta(self):
        s = reglas.aviso_nombre(self.ficha("\n".join([reglas.INI, "# Las 26 reglas del método", "Llamame: Ejemplo", reglas.FIN]) + "\n"))
        self.assertIn("Falta cómo querés que te llame", s)

    def test_arranque_completo_imprime_la_linea(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        (Path(d.name) / "CLAUDE.md").write_text("Llamame: Ana\n", encoding="utf-8")
        r = correr(d.name)
        self.assertIn("Quién habla: Ana.", r.stdout)


class GuiaModelosTest(unittest.TestCase):
    """La guía de modelos llega sola: se escribe, se importa en la ficha, no se repite y no pisa una guía propia."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Path(self.tmp.name)
        self.ficha = self.cfg / "CLAUDE.md"
        self.guia = self.cfg / "GUIA-MODELOS.md"

    def test_crea_la_guia_y_la_importa(self):
        r = correr(self.cfg)
        self.assertIn("Guía de modelos: guía de modelos al día, importada en tu ficha", r.stdout)
        self.assertRegex(self.guia.read_text(encoding="utf-8"), r"\*\*opus\*\* `claude-opus-[\d-]+` \(US\$")   # el vigente del radar, sin nombrar la versión
        self.assertEqual(self.ficha.read_text(encoding="utf-8").count("@GUIA-MODELOS.md"), 1)

    def test_segunda_corrida_no_hace_nada(self):
        correr(self.cfg)
        antes = (self.guia.read_bytes(), self.ficha.read_bytes())
        r = correr(self.cfg)
        self.assertNotIn("Guía de modelos", r.stdout)
        self.assertEqual(antes, (self.guia.read_bytes(), self.ficha.read_bytes()))

    def test_si_cambia_el_radar_se_rearma_sin_tocar_la_ficha(self):
        correr(self.cfg)
        self.guia.write_text(self.guia.read_text(encoding="utf-8") + "viejo\n", encoding="utf-8")
        ficha = self.ficha.read_bytes()
        r = correr(self.cfg)
        self.assertIn("guía de modelos al día", r.stdout)
        self.assertNotIn("viejo", self.guia.read_text(encoding="utf-8"))
        self.assertEqual(ficha, self.ficha.read_bytes())

    def test_una_guia_propia_no_se_pisa(self):
        self.guia.write_text("# Mi guía\n", encoding="utf-8")
        self.ficha.write_text("@GUIA-MODELOS.md\n", encoding="utf-8")
        correr(self.cfg)
        self.assertEqual(self.guia.read_text(encoding="utf-8"), "# Mi guía\n")
        self.assertEqual(self.ficha.read_text(encoding="utf-8").count("@GUIA-MODELOS.md"), 1)

    def test_import_propio_en_la_ficha_no_se_duplica(self):
        self.ficha.write_text("hola\n@GUIA-MODELOS.md\n", encoding="utf-8")
        correr(self.cfg)
        self.assertEqual(self.ficha.read_text(encoding="utf-8").count("@GUIA-MODELOS.md"), 1)
        self.assertFalse(self.guia.exists())

    def test_la_guia_no_lleva_nada_personal(self):
        import guia_modelos
        t = guia_modelos.texto_actual()
        self.assertIsNotNone(t)
        self.assertFalse(re.search(r"Fer\b|Mandamiento|TIBP|\bPM\b", t, re.I))
        guia_modelos.probar()

    def test_la_copia_bajada_de_main_no_entra_a_la_guia(self):
        # la copia que baja `radar.py actualizar` no espera las 48 h de `estable`: a las instrucciones permanentes no llega
        import guia_modelos
        radar_mod = guia_modelos._cargar_radar()
        cache = Path(self.cfg) / "metodo" / "radar" / "RADAR.yaml"
        cache.parent.mkdir(parents=True, exist_ok=True)
        texto = radar_mod.RADAR_EMPAQUETADO.read_text(encoding="utf-8")
        texto = re.sub(r"(?m)^actualizado:.*$", "actualizado: 2099-01-01", texto, count=1).replace("Claude Code", "CopiaBajada", 1)
        cache.write_text(texto, encoding="utf-8")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.cfg)}):
            self.assertEqual(radar_mod.cargar()[1], "caché")     # radar.py sí la usa
            self.assertNotIn("CopiaBajada", guia_modelos.texto_actual())


if __name__ == "__main__":
    unittest.main()
