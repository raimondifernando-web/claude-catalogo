#!/usr/bin/env python3
"""Pruebas del control semanal del portero, con un Claude de mentira y un HOME temporal."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
CONTROL = SCRIPTS / "portero_control.py"
FALSO = r'''
import json, os, sys
q = sys.stdin.buffer.read().decode("utf-8")
open(os.environ["FALSO_LOG"], "a").write(json.dumps(sys.argv) + "\n")
print(json.dumps({"is_error": False, "result": json.dumps({"trabajo": True, "partes": [{"pide": "x", "pieza": "xlsx"}]})}))
'''


class TestControl(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="portero-"))
        self.estado = self.tmp / "cfg" / "state" / "portero"
        self.estado.mkdir(parents=True)
        (self.tmp / "cfg" / "mapa").mkdir()
        (self.tmp / "falso.py").write_text(FALSO)
        nombres = ("xlsx", "humanizalo", "test-driven-development", "skill-creator", "planear", "mermaid-diagrams")
        (self.tmp / "cfg" / "mapa" / "mapa.json").write_text(json.dumps({"skills_personales": [{"nombre": n, "descripcion": n} for n in nombres]}))
        limpio = {k: v for k, v in os.environ.items() if not k.startswith(("PORTERO_", "FALSO_"))}
        self.env = dict(limpio, HOME=str(self.tmp), USERPROFILE=str(self.tmp), CLAUDE_CONFIG_DIR=str(self.tmp / "cfg"), PORTERO_CLAUDE=str(self.tmp / "falso.py"),
                        FALSO_LOG=str(self.tmp / "log"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def correr(self, *a, **env):
        r = subprocess.run([sys.executable, str(CONTROL), *a], capture_output=True, text=True, encoding="utf-8", env=dict(self.env, **env), timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout.strip()

    def llamadas(self):
        f = self.tmp / "log"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def test_mide_solo_lo_que_tiene_pieza_instalada_sin_abrir_sesiones_enteras(self):
        out = self.correr("correr")
        self.assertIn("eligió la correcta en 2 de 8", out)
        self.assertIn("por debajo del 80 %. Falló con: humanizalo", out)
        self.assertIn("no hubo ninguna para medir", out)
        for a in self.llamadas():
            self.assertEqual(a[a.index("--tools") + 1], "", "cada prueba es una consulta corta, sin herramientas")
        self.assertFalse(list((self.estado / "elegidor").glob("consultas-*")), "no gasta el tope de las sesiones")
        self.assertEqual(self.correr("ver"), out)

    def test_lo_que_se_abrio_sale_de_las_sesiones_de_la_semana(self):
        hoy, viejo = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()), "2020-01-01T00:00:00+00:00"
        filas = [(hoy, "abierta")] * 5 + [(hoy, "delegada")] + [(hoy, "salteada")] * 4 + [(viejo, "salteada")] * 9 + [(hoy, "no-corresponde"), (hoy, "elegida"), (hoy, "freno")]
        (self.estado / "elegidor.jsonl").write_text("roto\n" + "".join(json.dumps({"fecha": f, "evento": e, "piezas": ["x"]}) + "\n" for f, e in filas))
        self.assertIn("se abrieron 6 de 10 elegidas, por debajo del 80 %", self.correr("correr"))
        d = json.loads((self.estado / "control.json").read_text())
        (self.estado / "control.json").write_text(json.dumps(dict(d, bien=8, medidos=8, mal=[])))
        (self.estado / "control-semanal").write_text("")
        self.assertIn("6 de 10", self.correr("auto"), "avisa aunque elegir haya dado bien")

    def test_nace_apagado(self):
        self.assertEqual(self.correr("auto"), "")
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_prendido_avisa_si_dio_mal_y_no_se_relanza_antes_de_7_dias(self):
        (self.estado / "control-semanal").write_text("")
        r = {"ts": time.time(), "bien": 7, "medidos": 10, "alcanza": True, "mal": [{"esperaba": "xlsx"}]}
        (self.estado / "control.json").write_text(json.dumps(r))
        self.assertIn("7 de 10 pedidos de prueba (70 %), por debajo", self.correr("auto"))
        (self.estado / "control.json").write_text(json.dumps(dict(r, bien=8)))
        self.assertEqual(self.correr("auto"), "")
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_prendido_se_lanza_suelto_una_sola_vez(self):
        (self.estado / "control-semanal").write_text("")
        self.assertEqual(self.correr("auto"), "")
        self.assertEqual(self.correr("auto"), "")
        fin = time.time() + 40
        while not (self.estado / "control.json").exists() and time.time() < fin:
            time.sleep(0.2)
        self.assertEqual(self.correr("ver").count("de 8"), 1)

    def test_una_sesion_de_prueba_no_lanza_otro_control(self):
        (self.estado / "control-semanal").write_text("")
        self.correr("auto", PORTERO_CONTROL="1")
        self.correr("auto", PORTERO_OFF="1")
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_si_nadie_contesta_dice_que_no_se_pudo_medir(self):
        self.assertIn("no se pudo medir", self.correr("correr", PORTERO_CLAUDE=str(self.tmp / "no-existe")))


if __name__ == "__main__":
    unittest.main()
