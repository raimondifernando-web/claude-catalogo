#!/usr/bin/env python3
"""Pruebas de la elección que sigue sola cuando tarda: ningún pedido queda sin segunda oportunidad ni en silencio. Con un Claude de mentira.
Correr: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_portero_suelta.py" -v"""
import json
import os
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_portero_elegidor import Base

REPARTO = json.dumps({"trabajo": True, "ayudante": "analista", "fila": "calcular", "veredicto": False, "grave": False, "mucho": False, "chico": False,
                      "edita": True, "personas": False, "claves": False, "oficio_de_claude": False})


class TestSuelta(Base):
    def descansa(self):
        (self.estado / "elegidor").mkdir(parents=True, exist_ok=True)
        (self.estado / "elegidor" / "salud.json").write_text(json.dumps({"fallas": 2, "hasta": time.time() + 60}), encoding="utf-8")

    def esperar_llamadas(self, n, segundos=15):
        fin = time.time() + segundos
        while len(self.llamadas()) < n and time.time() < fin:
            time.sleep(0.1)
        return len(self.llamadas())

    def test_la_que_tarda_no_se_pierde_ni_se_paga_dos_veces(self):
        r = self.pedir(env={"FALSO_TARDA": "10"})
        self.assertLess(self.demora, 9.5)
        self.assertIn("tardó", r["systemMessage"])
        self.assertIn("corresponde a este pedido: skill xlsx", self.accion())
        self.assertEqual(len(self.llamadas()), 1, "se usa la respuesta que venía en camino")
        self.assertEqual(self.eventos(), ["caido", "elegida", "freno"])
        self.assertEqual(self.registro()[1].get("intento"), 2)

    def test_la_que_tarda_tambien_llega_si_contesta_sin_acciones(self):
        self.pedir(env={"FALSO_TARDA": "9"})
        self.assertIn("xlsx", self.hook("Stop", last_assistant_message="Acá va la planilla: rubro, monto.")["reason"])

    def test_en_descanso_se_consulta_igual_sin_que_la_persona_espere(self):
        self.descansa()
        r = self.pedir(env={"FALSO_TARDA": "2"})
        self.assertLess(self.demora, 2)
        self.assertIn("systemMessage", r, "se dice")
        self.assertIn("skill xlsx", self.accion())
        self.assertEqual(len(self.llamadas()), 1)

    def test_una_demora_sola_no_manda_a_descansar(self):
        for i in range(2):
            self.pedir("armame la planilla número %d de gastos del mes" % i, env={"FALSO_TARDA": "8.5"})
        self.esperar_llamadas(2)
        time.sleep(3)
        self.pedir("armame una tercera planilla con los totales del mes")
        self.assertEqual(self.eventos()[-1], "elegida")

    def test_el_pedido_nuevo_no_recibe_la_respuesta_del_anterior(self):
        self.pedir(env={"FALSO_TARDA": "9"})
        self.pedir("ahora sacale el tono de robot a este texto", env={"FALSO_PIEZAS": '["humanizalo"]'})
        time.sleep(3)
        self.assertIn("humanizalo", self.accion())

    def test_el_archivo_no_guarda_el_texto_del_pedido(self):
        self.pedir("armame la planilla de gastos de la quinta con totales", env={"FALSO_TARDA": "8"})
        self.accion()
        for f in self.estado.rglob("*"):
            if f.is_file():
                self.assertNotIn("quinta", f.read_text(encoding="utf-8", errors="replace"), f.name)

    def test_el_registro_dice_cuanto_tardo_y_con_que_carga(self):
        self.pedir(env={"FALSO_TARDA": "9"})
        f = self.registro()[0]
        self.assertGreaterEqual(f["ms"], 7000)
        if hasattr(os, "getloadavg"):
            self.assertIn("carga", f)


class TestAyudante(Base):
    TI = {"subagent_type": "analista", "prompt": "armá el tablero de ventas del mes con los totales por rubro"}

    def test_si_otra_consulta_gasto_el_reloj_la_del_ayudante_ya_venia_en_camino(self):
        self.pedir("dale")
        self.accion("Agent", self.TI, env={"FALSO_TARDA": "3.5", "FALSO_PIEZAS": "[]"})
        self.assertLess(self.demora, 9)
        self.assertNotIn("caido", self.eventos())

    def test_la_que_llega_tarde_se_le_da_al_ayudante_antes_de_trabajar(self):
        self.accion("Agent", self.TI, env={"FALSO_TARDA": "9"})
        r = self.hook("SubagentStart", agent_type="analista", agent_id="a1")
        self.assertIn("mirá tu lista de skills", self.contexto(r))
        self.assertIn("skill xlsx", self.accion(agent_id="a1", agent_type="analista"))
        self.assertEqual(len(self.llamadas()), 1)
        self.assertFalse(json.loads((self.estado / "s1.json").read_text()).get("resuelto") if (self.estado / "s1.json").exists() else False)

    def test_si_tampoco_llega_el_ayudante_sigue(self):
        self.accion("Agent", self.TI, env={"FALSO_MODO": "basura"})
        self.hook("SubagentStart", agent_type="analista", agent_id="a1")
        self.assertEqual(self.accion(agent_id="a1", agent_type="analista"), "")


class TestReparto(Base):
    def setUp(self):
        super().setUp()
        self.env.pop("PORTERO_REPARTO_OFF")
        self.env.update(FALSO_PIEZAS="[]", FALSO_REPARTO=REPARTO)
        self.charla = self.tmp / "charla.jsonl"
        self.charla.write_text(json.dumps({"type": "user", "message": {"content": "armame la planilla de gastos del mes con totales"}}), encoding="utf-8")

    def consultas(self):
        f = Path(str(self.log) + ".reparto")
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def test_en_descanso_tambien_se_consulta(self):
        (self.estado / "elegidor").mkdir(parents=True)
        (self.estado / "elegidor" / "salud.json").write_text(json.dumps({"fallas": 2, "hasta": time.time() + 60}), encoding="utf-8")
        self.pedir()
        self.assertIn("analista", self.accion())

    def test_si_fallo_se_pregunta_otra_vez_antes_de_trabajar(self):
        self.pedir(env={"FALSO_R_MODO": "roto"})
        self.assertIn("analista", self.accion(transcript_path=str(self.charla)))
        self.assertIn("planilla de gastos", self.consultas()[-1]["pedido"])

    def test_si_falla_dos_veces_se_dice_y_se_sigue(self):
        mal = {"FALSO_R_MODO": "roto"}
        self.assertIn("vuelve a preguntar", self.pedir(env=mal)["systemMessage"])
        r = self.hook("PreToolUse", tool_name="Write", tool_input={"file_path": "a"}, transcript_path=str(self.charla), env=mal)
        self.assertIn("No se pudo elegir qué ayudante", r["systemMessage"])
        n = len(self.consultas())
        self.assertEqual(self.accion(transcript_path=str(self.charla), env=mal), "")
        self.assertEqual(len(self.consultas()), n, "no se insiste en cada acción")
        self.assertIn("reparto-caido", self.eventos())

    def test_la_que_tarda_se_usa_en_la_accion_que_sigue(self):
        self.pedir(env={"FALSO_R_TARDA": "13"})
        r = self.hook("PreToolUse", tool_name="Write", tool_input={"file_path": "a"})
        self.assertIn("todavía", r["systemMessage"])
        time.sleep(7)
        self.assertIn("analista", self.accion())
        self.assertEqual(len(self.consultas()), 1)


class TestControl(unittest.TestCase):
    def setUp(self):
        import portero_control as C
        self.C = C

    def con(self, *filas):
        import tempfile
        d = tempfile.mkdtemp(prefix="portero-")
        ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(os.path.join(d, "elegidor.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(dict({"fecha": ahora, "sesion": "s", "piezas": [], "motivo": ""}, **x)) + "\n" for x in filas)
        return mock.patch.object(self.C.P, "ESTADO", d)

    def test_cuenta_los_que_quedaron_sin_respuesta_y_los_que_se_recuperaron(self):
        with self.con({"evento": "elegida"}, {"evento": "ninguna"}, {"evento": "caido"}, {"evento": "elegida", "intento": 2},
                      {"evento": "caido"}, {"evento": "caido", "intento": 2}):
            self.assertEqual(self.C.sin_respuesta("2000"), {"pedidos": 4, "a_tiempo": 2, "despues": 1, "nunca": 1})

    def test_sin_trabajos_dice_no_medido(self):
        self.assertIn("no medido", self.C._del_reparto({"reparto": {}, "trabajos": {"trabajos": 0}}))

    def test_los_sin_respuesta_se_cuentan_en_el_informe(self):
        t = self.C._sin_respuesta_en_criollo({"pedidos": 40, "a_tiempo": 30, "despues": 7, "nunca": 3})
        self.assertIn("40", t); self.assertIn("7", t); self.assertIn("3", t)


if __name__ == "__main__":
    unittest.main()
