"""humanizalo respeta la preferencia escrita de la persona y, sin ella, sigue igual que siempre."""
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[3] / "base-segura" / "skills" / "humanizalo"


class PreferenciasTest(unittest.TestCase):
    def setUp(self):
        self.skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.espanol = (SKILL / "references" / "espanol.md").read_text(encoding="utf-8")

    def test_la_preferencia_escrita_gana_sobre_las_listas(self):
        seccion = self.skill.split("### Preferencias escritas de la persona", 1)[1].split("\n---", 1)[0]
        self.assertIn("gana sobre cualquier lista", seccion)
        self.assertIn("sin signos de apertura", seccion)
        self.assertIn("No la deduzcas", seccion)          # sin preferencia escrita no cambia nada

    def test_la_preferencia_esta_en_los_pasos_y_no_solo_como_nota(self):
        # Prueba real del 2026-12-15: con la regla solo en su sección, el modelo entregó igual un «¿».
        pasos = self.skill.split("## Your process", 1)[1].split("\n---", 1)[0]
        self.assertLess(pasos.index("WRITTEN style preferences"), pasos.index("2. Scan"))
        self.assertIn("Check the final text against the list", pasos.split("6. ", 1)[1])
        self.assertIn("no puede quedar ni un", self.skill.split("Control final (obligatorio", 1)[1])

    def test_los_signos_de_apertura_son_el_defecto_no_una_obligacion(self):
        linea = self.espanol.split("- Signos de apertura", 1)[1].split("\n- ", 1)[0]
        self.assertIn("van por defecto", linea)
        self.assertNotIn("van siempre", linea)
        self.assertIn("Preferencias escritas de la persona", linea)


if __name__ == "__main__":
    unittest.main()
