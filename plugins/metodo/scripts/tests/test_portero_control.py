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
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent
CONTROL = SCRIPTS / "portero_control.py"
FALSO = r'''
import json, os, sys
q = sys.stdin.buffer.read().decode("utf-8")
if open(sys.argv[sys.argv.index("--system-prompt-file") + 1], encoding="utf-8").read().startswith("Repartís trabajo"):
    open(os.environ["FALSO_LOG"] + ".reparto", "a").write("x\n")
    print(json.dumps({"is_error": False, "result": json.dumps({"trabajo": "gracias" not in q, "ayudante": "planner", "fila": "planear"})})); sys.exit(0)
open(os.environ["FALSO_LOG"], "a").write(json.dumps(sys.argv) + "\n")
print(json.dumps({"is_error": False, "result": json.dumps({"trabajo": True, "partes": [{"pide": "x", "pieza": "xlsx"}]})}))
'''


class TestControl(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="portero-"))
        self.estado = self.tmp / "cfg" / "state" / "portero"
        self.estado.mkdir(parents=True)
        (self.tmp / "cfg" / "mapa").mkdir()
        (self.tmp / "falso.py").write_text(FALSO, encoding="utf-8")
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
        self.assertIn("6 de 10", self.correr("auto"), "avisa aunque elegir haya dado bien")

    def con_ayudantes(self):
        f = self.tmp / "cfg" / "mapa" / "mapa.json"
        m = json.loads(f.read_text())
        m["agentes"] = [{"nombre": n, "descripcion": n} for n in ("planner", "critic", "code-reviewer", "python-pro", "sql-pro", "data-analyst", "technical-writer")]
        f.write_text(json.dumps(m))

    def test_mide_el_ayudante_y_la_clase_de_trabajo_y_avisa_si_baja(self):
        self.con_ayudantes()
        hoy = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        filas = [{"evento": "reparto-delegado", "motivo": "el-elegido", "quien": "a", "con_modelo": "si", "con_esfuerzo": "no-medido"}] * 3 + [
            {"evento": "reparto-delegado", "motivo": "otra-ia", "ruteo": "Codex/x/medium", "con_modelo": "si"}, {"evento": "reparto-delegado", "motivo": "generico", "quien": "a"}, {"evento": "reparto-delegado", "motivo": "otro"},
            {"evento": "reparto-delegado", "motivo": "sin-confirmar"}, {"evento": "reparto-en-sesion", "motivo": ""}] + [
            {"evento": "reparto-en-sesion", "motivo": m, "quien": "a", "con_modelo": "no-medido"} for m in ["sin-motivo"] * 5 + ["sigue-a-medias"] * 2 + ["chico"]] + [
            {"evento": "reparto", "motivo": m} for m in ["sigue-a-medias"] * 3 + ["", "chico", "charla"]] + [
            {"evento": "ayudante-no-va", "motivo": m} for m in ["no-contesto"] * 2 + ["sin-herramientas"]]
        (self.estado / "elegidor.jsonl").write_text("".join(json.dumps(dict(f, piezas=[], fecha=hoy)) + "\n" for f in filas))
        out = self.correr("correr")
        self.assertRegex(out, r"acertó el ayudante en 1 de \d+ y la clase de trabajo en \d de \d+, por debajo del 80 %")
        self.assertIn("De 14 trabajos nuevos de esa semana: 4 los hizo el ayudante elegido, 1 otro, 1 uno cualquiera porque no había del oficio y 5 esta sesión sin decir por qué; con motivo, 1 porque eran uno o dos pasos, 2 porque seguía algo a medias. "
                      "Lo elegido se usó en: ayudante 4 de 10, modelo 4 de 4, esfuerzo no medido; ayudante por debajo del 50 %. Otros 3 pedidos seguían algo ya empezado. "
                      "En 2 pedidos no se exigió el ayudante porque el reparto no contestó antes de terminar.", out)
        self.assertFalse(list((self.estado / "elegidor").glob("reparto-2*")), "no gasta el tope de las sesiones")
        d = json.loads((self.estado / "control.json").read_text())
        (self.estado / "control.json").write_text(json.dumps(dict(d, bien=8, medidos=8, mal=[])))
        self.assertIn("acertó el ayudante", self.correr("auto"))
        (self.estado / "elegidor" / "control-aviso").unlink()
        (self.estado / "control.json").write_text(json.dumps(dict(d, bien=8, medidos=8, mal=[], reparto={"de": 10, "ayudante": 10, "fila": 10, "mal": []})))
        self.assertIn("ayudante por debajo del 50 %", self.correr("auto"), "elegir bien no alcanza: avisa si después no se usa")
        (self.estado / "elegidor" / "control-aviso").unlink()
        (self.estado / "control.json").write_text(json.dumps(dict(d, bien=8, medidos=8, mal=[], reparto={}, trabajos={})))
        self.assertIn("no se midió", self.correr("ver"))

    def test_apagado_el_reparto_no_se_mide(self):
        self.con_ayudantes()
        self.assertNotIn("ayudante", self.correr("correr", PORTERO_REPARTO_OFF="1"))
        self.assertFalse((self.tmp / "log.reparto").exists())

    def test_la_medida_completa(self):
        self.con_ayudantes()
        ped = self.tmp / "ped.json"
        ped.write_text(json.dumps([{"pedido": "armá el plan", "ayudantes": ["planner"], "filas": ["planear"]}, {"pedido": "muchas gracias", "ayudantes": [""], "filas": [""], "charla": True},
                                   {"pedido": "escribí el programa", "ayudantes": ["python-pro"], "filas": ["implementar"]}]), encoding="utf-8")
        out = self.correr("medir", str(ped))
        self.assertIn("ayudante correcto 2 de 3 · clase de trabajo correcta 2 de 3 · skill correcta no medida · la elección de la skill contestó en 3 de 3", out)
        self.assertFalse(list((self.estado / "pendientes").glob("medida-*")), "no deja nada atrás")
        self.assertIn("todavía no se corrió", self.correr("ver"))

    def test_la_medida_con_charla_previa(self):
        self.con_ayudantes()
        ped, comunes = self.tmp / "seguir.json", self.tmp / "ped.json"
        antes = [["Persona", "armame la web"], ["Claude", "Hice la mitad."]]
        ped.write_text(json.dumps([{"previa": antes, "pedido": "dale", "sigue": True, "ayudantes": [], "necesita": []},
                                   {"previa": antes, "pedido": "armá el plan de ventas", "sigue": False, "ayudantes": ["planner"], "necesita": []}]), encoding="utf-8")
        comunes.write_text(json.dumps([{"pedido": "armá el plan", "ayudantes": ["planner"], "filas": ["planear"]}]), encoding="utf-8")
        out = self.correr("medir", str(ped), str(comunes))
        self.assertIn("seguir lo empezado, bien 0 de 1 · trabajo nuevo, bien 1 de 1 (en esos, ayudante correcto 1 y el elegido tiene lo que hace falta en 0 de 0 que necesitan una herramienta) · sin respuesta 0", out)
        self.assertIn("ayudante correcto 1 de 1", out, "las dos medidas salen de la misma corrida")

    def test_la_medida_dice_si_el_elegido_puede_hacerlo(self):
        self.con_ayudantes()
        ped = self.tmp / "ped.json"
        ped.write_text(json.dumps([{"pedido": "armá el plan", "grupo": "a", "_del_paquete": True, "ayudantes": ["planner"], "filas": ["planear"], "puede": []},
                                   {"pedido": "escribí el programa", "grupo": "b", "ayudantes": ["python-pro"], "filas": ["implementar"], "puede": ["editar"]}]), encoding="utf-8")
        out = self.correr("medir", str(ped))
        self.assertIn("ayudante correcto ", out)
        casos = json.loads((self.estado / "medida-casos.json").read_text(encoding="utf-8"))
        self.assertEqual([c["pide"] for c in casos], [[], ["editar"]])
        self.assertEqual([(c["pedido"], c["grupo"], c["esperaba"]) for c in casos], [(1, "", []), (2, "", [])], "un archivo de afuera no deja su texto, aunque diga que es del paquete")
        self.assertIn("de 1 que necesitan una herramienta", out)
        self.assertTrue(all(k in c for c in casos for k in ("esperaba", "eligio", "declaro", "quedo", "puede", "sin_deducir")), casos)

    def test_un_caso_de_la_medida(self):
        sys.path.insert(0, str(SCRIPTS))
        import portero_control as K
        fichas = {"lee": (["Read"], []), "todo": ([], [])}
        r = lambda **k: dict({"ayudante": "", "fila": "implementar", "declara": [], "necesita": ["editar"], "duda": []}, **k)
        p = {"pedido": "x", "ayudantes": ["a"], "puede": ["editar"], "_n": 7}
        self.assertEqual(K._caso(p, r(), fichas)["pedido"], 7)
        self.assertEqual(K._caso(dict(p, _del_paquete=True), r(), fichas)["pedido"], "x")
        self.assertEqual(K._caso(dict(p, puede=[]), r(ayudante="lee"), fichas)["puede"], "nada-que-mirar")
        for resp, puede, antes in ((r(ayudante="todo"), "si", "si"), (r(descartado="lee"), "general", "no"), (r(ayudante="lee"), "no", "no"), (r(ayudante="lee", duda=["editar"]), "avisado", "no"),
                                   (r(ayudante="otro"), "no-se-sabe", "no-se-sabe"), (r(descartado="lee", declara=["editar"]), "general", "general")):
            d = K._caso(p, resp, fichas)
            self.assertEqual((d["puede"], d["sin_deducir"]), (puede, antes), resp)

    def test_los_pedidos_con_charla_estan_bien_armados(self):
        sys.path.insert(0, str(SCRIPTS))
        import portero_reparto as R
        ped = json.loads((SCRIPTS / "tests" / "pedidos-seguir.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(p["sigue"] for p in ped), [False] * 15 + [True] * 15)
        for p in ped:
            self.assertTrue(p["previa"][-1][0] == "Claude" and set(p["necesita"]) <= set(R.NECESITA) and bool(p["ayudantes"]) != p["sigue"], p["pedido"])

    def test_los_pedidos_de_quien_puede_estan_bien_armados(self):
        sys.path.insert(0, str(SCRIPTS))
        import portero_reparto as R
        ped = json.loads((SCRIPTS / "tests" / "pedidos-quien-puede.json").read_text(encoding="utf-8"))
        self.assertEqual({g: sum(p["grupo"] == g for p in ped) for g in ("herramientas", "ninguno", "especialista")}, {"herramientas": 12, "ninguno": 6, "especialista": 6})
        for p in ped:
            self.assertTrue(p["ayudantes"] and set(p["puede"]) <= set(R.NECESITA) and set(p["filas"]) <= set(R.FILAS), p["pedido"])

    def test_los_pedidos_del_reparto_estan_bien_armados(self):
        ped = json.loads((SCRIPTS / "portero-pedidos-reparto.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str(SCRIPTS))
        import portero_reparto as R
        self.assertGreaterEqual(len(ped), 30)
        self.assertEqual(sum(bool(p.get("semanal")) for p in ped), 12)
        for p in ped:
            self.assertTrue(p["ayudantes"] and set(p["filas"]) <= set(R.FILAS) | {""}, p["pedido"])

    def test_apagado_no_hace_nada(self):
        for a in ("control-semanal-apagado", "elegidor-apagado", "apagado"):
            (self.estado / a).write_text("")
            self.assertEqual(self.correr("auto"), "")
            (self.estado / a).unlink()
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_avisa_si_dio_mal_y_no_se_relanza_antes_de_7_dias(self):
        r = {"ts": time.time(), "bien": 7, "medidos": 10, "alcanza": True, "mal": [{"esperaba": "xlsx"}]}
        (self.estado / "control.json").write_text(json.dumps(r))
        self.assertEqual(self.correr("auto", CLAUDE_CODE_ENTRYPOINT="sdk-cli"), "", "a una sesión sin persona no se le gasta el aviso")
        self.assertIn("7 de 10 pedidos de prueba (70 %), por debajo", json.loads(self.correr("auto"))["systemMessage"], "va a la pantalla")
        self.assertEqual(self.correr("auto"), "", "avisa una vez por día, no en cada sesión")
        (self.estado / "elegidor" / "control-aviso").unlink()
        (self.estado / "control.json").write_text(json.dumps(dict(r, bien=8)))
        self.assertEqual(self.correr("auto"), "")
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_nace_prendido_y_se_lanza_suelto_una_sola_vez(self):
        self.assertEqual(self.correr("auto"), "")
        self.assertEqual(self.correr("auto"), "")
        fin = time.time() + 40
        while not (self.estado / "control.json").exists() and time.time() < fin:
            time.sleep(0.2)
        self.assertEqual(self.correr("ver").count("de 8"), 1)

    def test_avisa_de_lo_instalado_que_no_aparece_hasta_que_se_arregla(self):
        self.correr("correr")
        r = {"ts": time.time(), "bien": 8, "medidos": 8, "alcanza": True, "mal": []}
        (self.estado / "control.json").write_text(json.dumps(r))
        eleg = self.estado / "elegidor"
        h = json.loads((eleg / "piezas.json").read_text())["huellas"]
        fila = {"estado": "no-aparece", "visto": h["planear"]}
        otras = {"xlsx": {"estado": "encontrada", "visto": h["xlsx"]}, "la-sacaron": {"estado": "no-aparece", "visto": "z"}}
        (eleg / "cobertura.json").write_text(json.dumps(dict(otras, planear=fila)))
        self.assertIn("no aparecen cuando hacen falta: planear. Pedile", self.correr("auto"))
        (eleg / "control-aviso").unlink()
        (eleg / "cobertura.json").write_text(json.dumps(dict(otras, planear=dict(fila, visto="la explicación de antes"))))
        self.assertEqual(self.correr("auto"), "")

    def test_una_sesion_de_prueba_no_lanza_otro_control(self):
        self.correr("auto", PORTERO_CONTROL="1")
        self.correr("auto", PORTERO_OFF="1")
        time.sleep(0.5)
        self.assertEqual(self.llamadas(), [])

    def test_si_nadie_contesta_dice_que_no_se_pudo_medir_y_no_pisa_lo_anterior(self):
        self.correr("correr")
        antes = (self.estado / "control.json").read_text()
        self.assertIn("no se pudo medir", self.correr("correr", PORTERO_CLAUDE=str(self.tmp / "no-existe")))
        self.assertEqual((self.estado / "control.json").read_text(), antes)

    def test_si_no_pudo_medir_no_insiste_en_cada_sesion(self):
        nadie = {"PORTERO_CLAUDE": str(self.tmp / "no-existe")}
        self.correr("auto", **nadie)
        marca = self.estado / "elegidor" / "control-intento"
        antes = marca.stat().st_mtime
        fin = time.time() + 30
        while (self.estado / "control-corriendo").exists() and time.time() < fin:
            time.sleep(0.2)
        self.assertEqual(self.correr("auto", **nadie), "")
        self.assertEqual(marca.stat().st_mtime, antes)
        self.assertFalse((self.estado / "control-corriendo").exists(), "no lo relanzó")

    def test_con_pocas_piezas_no_gasta_ni_avisa(self):
        (self.tmp / "cfg" / "mapa" / "mapa.json").write_text(json.dumps({"skills_personales": [{"nombre": "xlsx", "descripcion": "x"}]}))
        self.assertIn("casi ninguna", self.correr("correr"))
        self.assertEqual(self.llamadas(), [])
        self.assertEqual(self.correr("auto"), "")

    def test_lleva_su_propia_cuenta(self):
        self.correr("correr")
        self.assertTrue(list((self.estado / "elegidor").glob("control-2*")))
        self.assertFalse(list((self.estado / "elegidor").glob("fondo-*")), "la prueba de piezas nuevas y el control no se sacan consultas")


class TestUso(unittest.TestCase):
    def test_el_uso_real_se_resume_sin_consultar_a_nadie(self):
        sys.path.insert(0, str(SCRIPTS))
        import portero_control as C
        fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
        bien = {"evento": "reparto-delegado", "con_ayudante": "si", "con_modelo": "si"}
        filas = [dict(bien, con="haiku")] * 2 + [bien] + [dict(bien, con_modelo="no"), dict(bien, con_modelo="no-medido"), {"evento": "reparto-en-sesion", "motivo": "lo-pidio", "modelo_sesion": "opus"},
                 {"evento": "tamano", "previsto": "chico", "motivo": "como-se-dijo"}, {"evento": "tamano", "previsto": "chico", "motivo": "se-cambio"}, {"evento": "tamano", "previsto": "sigue", "motivo": "siguio-igual"},
                 {"evento": "tamano", "previsto": "normal", "motivo": "ya-corresponde"}, {"evento": "tamano", "previsto": "chico", "motivo": "cortado"}, {"evento": "tamano", "previsto": "chico", "motivo": "raro"},
                 {"evento": "reparto-en-sesion", "motivo": "sin-motivo", "dijo": "chico", "modelo_sesion": "opus"}, {"evento": "reparto-en-sesion", "motivo": "sin-motivo"},
                 {"evento": "reparto-en-sesion", "motivo": "no-comprobado", "dijo": "sigue-a-medias"}, {"evento": "reparto", "ruteo": "texto raro/x/y", "sin_otras": ["texto raro"]},
                 {"evento": "reparto", "motivo": "chico"}, {"evento": "reparto", "motivo": "charla"}, {"evento": "reparto", "ruteo": "Claude Code/opus/high", "sin_otras": ["charla-muy-larga"]}]
        filas = [dict(x, fecha=fecha, medida=2) for x in filas] + [{"evento": "reparto-en-sesion", "motivo": "", "fecha": fecha}, {"evento": "reparto", "motivo": "chico", "fecha": fecha},
                                                                  dict(bien, fecha="2020-01-01T00:00:00+00:00", medida=2)]
        with tempfile.TemporaryDirectory() as t, mock.patch.object(C.P, "ESTADO", t), mock.patch.object(C.E, "preguntar", side_effect=AssertionError("no gasta")):
            self.assertIn("ningún trabajo para contar", C.uso())
            (Path(t) / "elegidor.jsonl").write_text("roto\n" + "".join(json.dumps(x) + "\n" for x in filas), encoding="utf-8")
            (Path(t) / "elegidor.jsonl.1").write_text(json.dumps(dict(bien, fecha=fecha, medida=2)) + "\n", encoding="utf-8")
            out = C.uso()
            semana = C.trabajos_reales("2026-01-01")
        self.assertNotIn("texto raro", out)
        self.assertEqual(semana["modelo"], [3, 4], "una excepción válida no cuenta en contra; lo no medido, tampoco")
        for si in ("Trabajos nuevos: 10. Salieron con lo elegido: 4.", "- 4 con lo elegido", "- 1 los hizo la sesión por una excepción válida: 1 así lo dice el pedido", "Aparte, 1 que no había que mandar a otro: 0 seguían algo empezado y 1 eran de uno o dos pasos", "Modelo elegido: Opus 1.", "Modelo con que se hizo lo nuevo: sin dato 6, Haiku 2, Opus 2.",
                   "De 4 que empezaron como algo chico o seguir algo empezado, 2 resultaron más grandes: 1 siguieron con otro ayudante o modelo, 1 los siguió el mismo, sin decir que faltara algo.",
                   "- 2 los hizo la sesión sin una razón válida", "- 1 los hizo la sesión y no se pudo comprobar si correspondía", "- 1 salieron con otro", "- 1 salieron, pero no se sabe", "charla-muy-larga 1", "Aparte, 2 trabajos"):
            self.assertIn(si, out)


if __name__ == "__main__":
    unittest.main()
