#!/usr/bin/env python3
"""Pruebas de «¿Claude encuentra cada pieza?», con un Claude de mentira y una carpeta personal temporal."""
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
# El elegidor de mentira solo encuentra «rara» si su explicación dice «guitarra»; a «planilla» siempre; por «gemela» elige «planilla»; «perdida», nunca.
FALSO = r'''
import json, os, re, sys
q = sys.stdin.buffer.read().decode("utf-8"); a = sys.argv
sis = open(a[a.index("--system-prompt-file") + 1], encoding="utf-8").read()
open(os.environ["FALSO_LOG"], "a").write("x")
if "escribí UN pedido" in sis:
    r = {n: "" if n == "interna" else "necesito algo de " + n for n in re.findall(r"(?m)^(\S+) \[", q)}
elif "Para cada caso hay un pedido" in sis:
    r = {i: "igual" if e == "gemela" else "peor" for i, e in re.findall(r"(?s)(\d+)\. Pedido.*?Esperada: (\S+)", q)}
elif "no se encuentra cuando hace falta" in sis:
    r = {"cuando": "lo de todas" if q.startswith("ladrona") else "afinar la guitarra" if q.startswith("rara") else "cualquier cosa"}
else:
    p = q.split("algo de ")[-1].split()[0]
    if os.environ.get("FALSO_CAIDO"):
        sys.exit(1)
    r = {"trabajo": True, "partes": [{"pide": "x", "pieza": "ladrona" if "lo de todas" in sis else "rara" if p == "rara" and "guitarra" in sis else "planilla"}]}
print(json.dumps({"is_error": False, "result": json.dumps(r)}))
'''


class TestCobertura(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="portero-"))
        self.cfg = self.tmp / "cfg"
        self.estado = self.cfg / "state" / "portero" / "elegidor"
        (self.cfg / "mapa").mkdir(parents=True)
        (self.tmp / "falso.py").write_text(FALSO, encoding="utf-8")
        limpio = {k: v for k, v in os.environ.items() if not k.startswith(("PORTERO_", "FALSO_"))}
        self.env = dict(limpio, HOME=str(self.tmp), USERPROFILE=str(self.tmp), CLAUDE_CONFIG_DIR=str(self.cfg), PORTERO_CLAUDE=str(self.tmp / "falso.py"),
                        FALSO_LOG=str(self.tmp / "log"), PYTHONUTF8="1")
        self.mapa("planilla")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def mapa(self, *nombres):
        (self.cfg / "mapa" / "mapa.json").write_text(json.dumps({"skills_personales": [{"nombre": n, "descripcion": "hace " + n} for n in nombres]}), encoding="utf-8")

    def correr(self, *args, script="portero_cobertura.py"):
        return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, encoding="utf-8", env=self.env, timeout=120)

    def cobertura(self):
        return json.loads((self.estado / "cobertura.json").read_text(encoding="utf-8"))

    def test_dice_cuales_aparecen_y_mejora_la_que_se_puede(self):
        self.mapa("planilla", "rara", "gemela", "perdida", "interna")
        r = self.correr("todo")
        c = self.cobertura()
        self.assertEqual({n: c[n]["estado"] for n in c}, {"planilla": "encontrada", "rara": "encontrada", "gemela": "cubierta", "perdida": "no-aparece", "interna": "interna"})
        self.assertTrue(c["rara"]["mejorada"])
        self.assertEqual(list(json.loads((self.estado / "ayudas.json").read_text(encoding="utf-8"))), ["rara"], "la ayuda que no sirvió no queda")
        self.assertIn("no aparece: perdida", r.stdout)
        self.assertNotIn("necesito algo", (self.estado / "cobertura.json").read_text(encoding="utf-8"))

    def test_una_explicacion_que_le_saca_pedidos_a_otra_no_queda(self):
        self.mapa("planilla", "ladrona")
        self.correr("todo")
        self.assertEqual(self.cobertura()["ladrona"]["estado"], "no-aparece")
        self.assertFalse((self.estado / "ayudas.json").exists())

    def test_con_el_servicio_caido_no_dice_que_estan_bien_y_reintenta_con_tope(self):
        self.correr("--armar-lista", script="portero.py")
        self.mapa("planilla", "rara")
        self.correr("ver")
        self.env["FALSO_CAIDO"] = "1"
        for i in range(3):
            self.correr("nuevas")
            self.assertEqual(self.cobertura()["rara"]["intentos"], i + 1)
        gasto = (self.tmp / "log").stat().st_size
        self.correr("nuevas")
        self.assertEqual((self.tmp / "log").stat().st_size, gasto, "a la tercera deja de insistir")
        self.assertFalse((self.estado / "aviso-cobertura").exists())

    def test_una_corrida_por_vez_y_su_gasto_va_aparte(self):
        self.correr("--armar-lista", script="portero.py")
        self.mapa("planilla", "rara")
        (self.estado / "cobertura.corriendo").write_text("")
        self.correr("nuevas")
        self.assertFalse((self.tmp / "log").exists())
        (self.estado / "cobertura.corriendo").unlink()
        self.correr("nuevas")
        self.assertTrue(list(self.estado.glob("fondo-*")))
        self.assertFalse(list(self.estado.glob("consultas-*")))
        self.assertFalse((self.estado / "cobertura.corriendo").exists())

    def test_sin_cupo_del_dia_no_prueba_ni_cuenta_el_intento(self):
        self.correr("--armar-lista", script="portero.py")
        self.mapa("planilla", "rara")
        self.env["PORTERO_COBERTURA_TOPE"] = "3"
        self.correr("nuevas")
        self.assertNotIn("rara", self.cobertura())
        self.env["PORTERO_COBERTURA_TOPE"] = "250"
        self.correr("nuevas")
        self.assertEqual(self.cobertura()["rara"]["estado"], "encontrada")

    def test_la_ayuda_no_le_llega_a_otra_pieza_con_el_mismo_nombre(self):
        self.estado.mkdir(parents=True)
        (self.estado / "ayudas.json").write_text(json.dumps({"planilla": {"ayuda": "AYUDA AJENA", "huella": "0000000000"}}))
        self.correr("--armar-lista", script="portero.py")
        self.assertNotIn("AYUDA AJENA", (self.estado / "piezas.json").read_text(encoding="utf-8"))

    def esperar(self, archivo):
        for _ in range(150):
            if (self.estado / archivo).exists():
                return (self.estado / archivo).read_text(encoding="utf-8")
            time.sleep(0.2)
        self.fail("no apareció " + archivo)

    def test_al_instalar_una_pieza_se_prueba_sola_y_avisa_una_vez(self):
        self.correr("--armar-lista", script="portero.py")           # la primera vez: lo instalado se da por visto, sin gastar
        self.assertEqual(self.cobertura()["planilla"]["estado"], "ya-estaba")
        self.assertFalse((self.tmp / "log").exists())
        self.mapa("planilla", "rara", "perdida")
        self.correr("--armar-lista", script="portero.py")
        self.assertIn("perdida", self.esperar("aviso-cobertura"))
        c = self.cobertura()
        self.assertEqual((c["planilla"]["estado"], c["rara"]["estado"], c["perdida"]["estado"]), ("ya-estaba", "encontrada", "no-aparece"))
        yo = lambda: subprocess.run([sys.executable, str(SCRIPTS / "portero.py")], capture_output=True, text=True, encoding="utf-8", env=self.env, timeout=60, input=json.dumps(
            {"hook_event_name": "UserPromptSubmit", "session_id": "s", "cwd": str(self.tmp), "prompt": "armame la planilla de gastos del mes"})).stdout
        self.assertIn("perdida", json.loads(yo())["systemMessage"])
        self.assertNotIn("Skills nuevas", yo())
        gasto = (self.tmp / "log").stat().st_size
        os.utime(self.estado / "cobertura-nuevas", (1, 1))
        self.correr("--armar-lista", script="portero.py")
        time.sleep(1)
        self.assertEqual((self.tmp / "log").stat().st_size, gasto, "sin nada nuevo no se prueba de nuevo")


if __name__ == "__main__":
    unittest.main()
