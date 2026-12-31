#!/usr/bin/env python3
"""Pruebas de «¿esto ya estaba empezado?»: lo que Claude hizo de verdad en la charla. HOME temporal, Claude y radar de mentira. Los pedidos son inventados.
Correr desde la raíz del repo: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_portero_marcha.py" -v"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_portero_reparto as TR                      # noqa: E402
from _bash import BASH, SIN_BASH, ruta_bash            # noqa: E402

import portero_control as C                            # noqa: E402
import portero_marcha as M                             # noqa: E402

setUpModule, tearDownModule, dice = TR.setUpModule, TR.tearDownModule, TR.dice
EDITA = ("Edit", {"file_path": "/casa/huerta.md", "old_string": "a", "new_string": "b"})
CREA = {"file_path": "/casa/riego.md", "content": "x\n" * 60}


class Base(TR.Base):
    def setUp(self):
        super().setUp()
        self.t = self.tmp / "charla.jsonl"
        self.t.write_text("", encoding="utf-8")

    def de_cero(self):
        """Otro caso en la misma prueba: sin charla ni estado del anterior."""
        self.quieto()
        self.t.write_text("", encoding="utf-8")
        shutil.rmtree(self.estado, ignore_errors=True)

    def sumar(self, *turnos):
        """P: la persona. C: Claude habla. Una herramienta con sus datos: Claude la usa; con un tercer dato, se la frenaron."""
        with open(self.t, "a", encoding="utf-8") as f:
            for i, x in enumerate(turnos):
                if x[0] in ("P", "C"):
                    m = {"content": x[1]} if x[0] == "P" else {"content": x[1], "model": "claude-opus-5-6"}
                    f.write(json.dumps({"type": "user" if x[0] == "P" else "assistant", "message": m}, ensure_ascii=False, separators=(",", ":")) + "\n")
                    continue
                k = "u%d-%d" % (f.tell(), i)
                f.write(json.dumps({"type": "assistant", "message": {"model": "claude-opus-5-6", "content": [{"type": "tool_use", "id": k, "name": x[0], "input": x[1]}]}}, separators=(",", ":")) + "\n")
                if len(x) > 2:
                    f.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": k, "is_error": True, "content": x[2]}]}}, separators=(",", ":")) + "\n")

    def mandar(self, texto, **reparto):
        r = self.pedir_y_esperar(texto, transcript_path=str(self.t), env={"FALSO_REPARTO": dice(**reparto)})
        self.sumar(("P", texto))
        return r

    def hacer(self, nombre="Write", ti=None):
        return self.accion(nombre, ti or CREA, transcript_path=str(self.t))

    def repartos(self):
        return [x["motivo"] for x in self.registro() if x["evento"] == "reparto"]

    def propuesta(self, *hizo, fila="planear"):
        """La persona pregunta, Claude propone (y, si se dice, hace algo)."""
        self.mandar("qué le cambiarías a la guía de la huerta para que se entienda mejor", fila=fila, edita=False)
        dijo = "Pondría un calendario de riego arriba y sacaría el texto largo del principio."
        self.sumar(*hizo, ("C", dijo + " ¿Lo hago?"))
        self.hook("Stop", last_assistant_message=dijo, transcript_path=str(self.t))


class TestAceptarEsNuevo(Base):
    def test_un_si_a_algo_solo_propuesto_es_nuevo_aunque_el_elector_diga_que_sigue(self):
        self.propuesta()
        self.mandar("sí, hacelo con el calendario arriba de todo y en dos partes", sigue=True)
        self.assertIn("analista", self.hacer())
        self.assertEqual(self.repartos()[-1], "")
        self.assertTrue([x for x in self.registro() if x.get("corregido")])

    def test_lo_que_frenaron_o_leyeron_no_es_haber_empezado(self):
        self.propuesta(("Bash", {"command": "cat huerta.md"}), EDITA + ("PreToolUse:Edit hook error: leé la regla",), fila="implementar")
        self.mandar("dale, armalo con el calendario arriba y en dos partes", sigue=True)
        self.assertIn("analista", self.hacer())

    def test_si_ya_habia_algo_hecho_sigue_siendo_seguir(self):
        for hizo in (EDITA, ("Bash", {"command": "sed -i '' 's/a/b/' huerta.md"}), ("Agent", {"subagent_type": "analista", "prompt": "x"})):
            self.de_cero()
            self.propuesta(hizo, fila="implementar")
            self.mandar("sí, publicalo así como está y avisame cuando se vea", sigue=True)
            self.assertEqual((self.hacer(), self.repartos()[-1]), ("", "sigue-a-medias"), hizo[0])

    def test_contestar_un_dato_o_pedir_que_siga_no_se_toca(self):
        for texto in ("son catorce canteros y el riego es a las siete de la mañana", "dale, seguí con el resto de los canteros del fondo"):
            self.de_cero()
            self.propuesta()
            self.mandar(texto, sigue=True)
            self.assertEqual((self.hacer(), self.repartos()[-1]), ("", "sigue-a-medias"), texto)

    def test_algo_chico_en_el_medio_no_corta_lo_que_se_venia_haciendo(self):
        self.mandar("armame la guía de la huerta con las fotos y los horarios")
        self.sumar(EDITA, ("C", "Hice la mitad."))
        self.mandar("cuántas fotos entraron en la guía hasta ahora", chico=True, aca=True)
        self.sumar(("C", "Doce. ¿Pongo las que faltan?"))
        self.mandar("sí, poné esas también al final de la guía", sigue=True)
        self.assertEqual((self.hacer(), self.repartos()[-1]), ("", "sigue-a-medias"))

    def test_un_dale_solo_tambien_reparte_si_no_se_habia_empezado(self):
        self.mandar("arreglá el índice de la guía de la huerta, que está mal")
        dijo = "Está mal un título. Lo cambio si te parece."
        self.sumar(("Bash", {"command": "cat huerta.md"}), ("C", dijo))
        self.hook("Stop", last_assistant_message=dijo, transcript_path=str(self.t))
        self.pedir("dale", transcript_path=str(self.t))
        self.assertEqual((self.leer() or {}).get("estado"), "por-elegir")
        self.sumar(("P", "dale"))
        self.env["FALSO_REPARTO"] = dice(sigue=True)
        self.assertIn("analista", self.hacer())

    def test_un_dale_con_algo_hecho_no_vuelve_a_repartir(self):
        self.mandar("arreglá el índice de la guía de la huerta, que está mal")
        encargo = ("Agent", {"subagent_type": "analista", "model": "sonnet", "prompt": "x"})
        self.hacer(*encargo)
        self.sumar(encargo, ("C", "Quedó. ¿Lo publico?"))
        self.pedir("dale", transcript_path=str(self.t))
        self.assertIsNone(self.leer())

    def test_al_que_elige_le_llega_lo_hecho_y_al_registro_no(self):
        self.propuesta(EDITA)
        self.mandar("sí, hacelo con el calendario arriba de todo y en dos partes", sigue=True)
        self.assertIn("En su último turno: 1 acciones (huerta.md). Antes: nada.", json.dumps(self.consultas()[-1], ensure_ascii=False))
        self.assertNotIn("huerta", (self.estado / "elegidor.jsonl").read_text(encoding="utf-8"))
        self.assertNotIn("huerta", "".join(x.read_text(encoding="utf-8") for x in (self.estado / "pendientes").glob("s1--reparto*")))

    def test_que_es_aceptar(self):
        for t in ("sí", "Sí, hacelo", "dale con la primera", "ok, armalo", "me gusta, avanzá", "sí dale", "go ahead"):
            self.assertTrue(M.acepta(t), t)
        for t in ("si falla avisame", "sigue sin andar", "dale, seguí", "ok, terminá los que faltan", "no, dejalo", "son 14", "okapi", "necesito otra guía"):
            self.assertFalse(M.acepta(t), t)

    def test_si_no_se_puede_leer_la_charla_no_se_corrige_nada(self):
        self.assertIsNone(M.mirar(str(self.tmp / "no-esta"), {"ini": 0, "pos": 9}))
        self.assertIsNone(M.mirar(str(self.t), {"ini": "x", "pos": None}))
        self.assertIsNone(M.empezado(None, "", "implementar"))
        self.assertIsNone(M.empezado({"trabajo": [], "cortada": True}, "", "implementar"), "si quedó charla sin leer, no se sabe")


class TestLaExcusa(Base):
    def quedarse(self, dijo, *previa, accion=("Write", None), **reparto):
        self.sumar(*previa)
        self.mandar("armame una guía nueva con el calendario de riego del vivero", **reparto)
        self.sumar(("C", dijo))
        self.assertTrue(self.hacer(*accion), "el primero")
        self.viejo()
        return self.hacer(*accion)

    def test_sigue_algo_a_medias_sin_nada_empezado_no_alcanza_y_nunca_hay_un_tercero(self):
        otra = self.quedarse("Lo hago yo: sigue algo a medias.", ("P", "hola, contame del vivero"), ("C", "Vende plantas."))
        self.assertIn("Último aviso por este pedido: en la charla no se ve que esto ya estuviera empezado", otra)
        self.viejo()
        self.sumar(("C", "Lo pidió la persona. " * 300))
        r = self.crudo("Write", CREA, transcript_path=str(self.t))
        self.assertNotIn("hookSpecificOutput", r)
        self.assertIn("sin una razón válida", r["systemMessage"], "otra razón que tampoco se comprueba no la arregla")
        self.assertEqual(self.registro()[-1]["motivo"], "sin-motivo")
        self.assertEqual(self.eventos().count("reparto-freno"), 2)

    def test_haber_trabajado_en_otra_cosa_no_la_respalda(self):
        self.assertIn("Último aviso", self.quedarse("Sigue algo a medias.", ("P", "arreglá la guía de la huerta"), EDITA, ("C", "Listo.")))

    def test_si_toca_lo_mismo_que_ya_habia_tocado_vale(self):
        self.assertEqual(self.quedarse("Sigue algo a medias.", ("P", "arreglá la guía de la huerta"), EDITA, ("C", "Falta el final."), accion=("Edit", dict(EDITA[1], new_string="c\n" * 40))), "")
        self.assertEqual(self.registro()[-1]["motivo"], "sigue-a-medias")

    def test_depende_de_lo_charlado(self):
        ida = (("P", "hola, contame qué plantas tiene el vivero"), ("C", "Aromáticas."))
        self.assertIn("lo charlado sobre esto es poco", self.quedarse("Depende de lo charlado.", *ida))
        self.de_cero()
        varias = ida + (("P", "el calendario tiene que separar sombra y sol"), ("C", "Bien."), ("P", "y el riego del vivero es distinto en verano"), ("C", "Anotado."))
        self.assertEqual(self.quedarse("Depende de lo charlado.", *varias), "")
        self.assertEqual(self.registro()[-1]["motivo"], "charlado")

    def test_con_el_modelo_que_corresponde_o_algo_chico_no_hay_segundo_freno(self):
        self.assertEqual(self.quedarse("Sigue algo a medias.", ("P", "hola"), chico=True, aca=False), "")
        self.de_cero()
        self.env["FALSO_RADAR"] = json.dumps({"ia": "Claude Code", "modelo": "opus", "esfuerzo": "high", "como": "sesion", "linea": "Ruteo: Claude Code/opus/high porque es lo que toca"})
        self.assertEqual(self.quedarse("Sigue algo a medias.", ("P", "hola")), "")


class TestOtraSesion(Base):
    ABRE = ("mcp__ccd_session__start_session", {"prompt": "x", "model": "claude-sonnet-5-6", "effort": "medium"})
    PREPARA = ("Bash", {"command": "mkdir copia"})

    def uso(self):
        with TR.mock.patch.object(C.P, "ESTADO", str(self.estado)):
            return C.uso()

    def test_si_despues_de_empezar_se_lo_pasa_a_otra_sesion_cuenta_como_salido(self):
        self.sumar(("P", "hola"))
        self.mandar("armame una guía nueva con el calendario de riego del vivero")
        self.sumar(("C", "Voy."))
        for _ in range(2):
            self.assertTrue(self.hacer(*self.PREPARA))
            self.viejo()
        self.assertEqual(self.hacer(*self.PREPARA), "")
        self.assertIn("Trabajos nuevos: 1. Salieron con lo elegido: 0.", self.uso())
        self.hacer(*self.ABRE)
        self.hacer(*self.ABRE)
        self.assertIn("Trabajos nuevos: 1. Salieron con lo elegido: 1.\n- 1 con lo elegido (ayudante y modelo), 1 en otra sesión\n- 0 los hizo la sesión por una excepción válida\n- 0 los hizo la sesión sin", self.uso())
        self.assertEqual(self.eventos().count("reparto-despues"), 1)

    def test_lo_que_seguia_algo_y_paso_a_otra_sesion_va_aparte(self):
        self.propuesta(EDITA)
        self.mandar("son catorce canteros y el riego es a las siete de la mañana", sigue=True)
        self.hacer(*self.ABRE)
        out = self.uso()
        self.assertIn("Trabajos nuevos: 0.", out)
        self.assertIn("1 seguían algo empezado y 0 eran de uno o dos pasos. Con qué modelo: Opus 1; después, 1 siguieron en otra sesión, 1 con el modelo que correspondía.", out)

    @unittest.skipIf(BASH is None, SIN_BASH)
    def test_el_filtro_solo_despierta_al_abrir_otra_sesion(self):
        self.propuesta(EDITA)
        self.mandar("son catorce canteros y el riego es a las siete de la mañana", sigue=True)
        for f in (self.estado / "pendientes").glob("s1*.json"):
            f.unlink()
        for (nombre, ti), n in ((("Write", CREA), 0), (self.ABRE, 1)):
            d = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(self.cwd), "tool_name": nombre, "tool_input": ti, "transcript_path": str(self.t)}
            subprocess.run([BASH, ruta_bash(TR.FALSOS / "portero-freno.sh")], input=json.dumps(d), capture_output=True, text=True, encoding="utf-8",
                           env=dict(self.env, PORTERO_ESTADO=ruta_bash(self.estado)), timeout=60)
            self.assertEqual(self.eventos().count("reparto-despues"), n, nombre)


from _aparte import aparte  # noqa: E402

load_tests = aparte(__file__)   # casi todo es esperar: en el paquete entero corre en su propio proceso

if __name__ == "__main__":
    unittest.main()
