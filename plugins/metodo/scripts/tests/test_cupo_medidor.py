"""Medidor de cupo (C327/C328): dato vigente, vencido y ausente. Sin red. Correr:
    python3 -m unittest discover -s plugins/metodo/scripts/tests -p 'test_cupo_medidor.py' -v
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from test_radar import R
import radar_ruteo as RR


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.antes = os.environ.get("CEREBRO_HOME")
        os.environ["CEREBRO_HOME"] = str(self.tmp)

    def tearDown(self):
        if self.antes is None:
            os.environ.pop("CEREBRO_HOME", None)
        else:
            os.environ["CEREBRO_HOME"] = self.antes

    def poner(self, nombre, **d):
        d.setdefault("ts", time.time())
        (self.tmp / nombre).write_text(json.dumps(d), encoding="utf-8")


class LectorRapido(Base):
    def test_ventana_vigente_cuenta(self):
        self.poner("cupo-codex.json", pct=40, resets_at=time.time() + 3600)
        self.assertEqual(R.cupos_rapidos()["codex"], ("ok", 40))

    def test_ventana_vencida_nunca_es_agotado(self):
        # el caso del 17/12: 100 % con la renovación ya pasada decía «agotado»
        self.poner("cupo-codex.json", pct=100, resets_at=time.time() - 60, agotado=True)
        self.assertEqual(R.cupos_rapidos()["codex"], ("sin_dato", None))

    def test_una_ventana_vencida_y_otra_vigente_solo_cuenta_la_vigente(self):
        self.poner("cupo.json", five_hour={"pct": 100, "resets_at": time.time() - 5},
                   seven_day={"pct": 10, "resets_at": time.time() + 9999})
        self.assertEqual(R.cupos_rapidos()["claude"], ("ok", 10))

    def test_ausente_es_sin_dato_no_libre(self):
        self.assertEqual(R.cupos_rapidos()["claude"], ("sin_dato", None))
        self.assertEqual(R._cupo_de_cache("claude"), (None, None))

    def test_sin_hora_no_inventa_antiguedad(self):
        (self.tmp / "cupo.json").write_text(json.dumps({"seven_day": {"pct": 3, "resets_at": time.time() + 99}}), encoding="utf-8")
        self.assertEqual(R._cupo_de_cache("claude"), (None, None))
        (self.tmp / "cupo.json").write_text("{no es json", encoding="utf-8")
        self.assertEqual(R._cupo_de_cache("claude"), (None, None))

    def test_dato_viejo_dice_su_antiguedad(self):
        self.poner("cupo.json", seven_day={"pct": 3, "resets_at": time.time() + 9999}, ts=time.time() - 30 * 3600)
        pct, edad = R._cupo_de_cache("claude")
        self.assertIsNone(pct)
        self.assertGreater(edad, 29 * 3600)
        self.assertIn("hace 30 h", R._texto_cupo("Claude", "sin_dato", None, edad=edad))
        self.assertEqual(R._texto_cupo("Claude", "sin_dato", None), "Claude sin dato")


class Ruteo(Base):
    def test_ritmo_vencido_ausente_y_vigente(self):
        ahora = time.time()
        self.poner("cupo-codex.json", pct=16, resets_at=ahora + 3 * 86400)
        self.assertNotEqual(RR.cupo_ritmo("codex")["estado"], "sin_dato")
        self.poner("cupo-codex.json", pct=100, resets_at=ahora - 10)
        self.assertEqual(RR.cupo_ritmo("codex")["estado"], "sin_dato")     # vencida: ni agotada ni libre
        self.assertEqual(RR.cupo_ritmo("claude")["estado"], "sin_dato")    # ausente

    def test_sin_dato_no_gana_a_quien_tiene_dato(self):
        ahora = time.time()
        self.poner("cupo-codex.json", pct=10, resets_at=ahora + 6 * 86400)
        cands = [{"herramienta": "Claude Code"}, {"herramienta": "Codex"}]
        est = {p["herramienta"]: RR.cupo_ritmo(RR.CLAVE_CUPO[p["herramienta"]])["estado"] for p in cands}
        self.assertEqual(est["Claude Code"], "sin_dato")
        orden = [p for p in cands if est[p["herramienta"]] not in ("escasea", "sin_dato")] + \
                [p for p in cands if est[p["herramienta"]] == "sin_dato"]
        self.assertEqual(orden[0]["herramienta"], "Codex")


if __name__ == "__main__":
    unittest.main()
