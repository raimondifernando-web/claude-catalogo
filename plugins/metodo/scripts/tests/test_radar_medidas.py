"""Medidas por esfuerzo (`radar_medidas.py`): lectura diaria, regla sin marcas, vencimientos y relevo. Solo biblioteca estándar, SIN red.
    python3 -m unittest discover -s plugins/metodo/scripts/tests -p 'test_radar_medidas.py' -v
"""
import contextlib
import io
import json
import os
import random
import unittest
from datetime import timedelta

from test_radar import R   # deja `scripts/` en el camino de búsqueda
import radar_medidas as M
from test_ruteo_filas import Base

# (modelo, esfuerzo, puntaje, medio ancho del margen, US$ por tarea)
NOMBRES = {"claude-haiku-5-5": "Claude Haiku 5.5", "claude-opus-5-6": "Claude Opus 5.6", "claude-opus-5-5": "Claude Opus 5.5",
           "claude-fable-5-2": "Claude Fable 5.2", "gpt-6.3-astra": "GPT-6.3 Astra", "gpt-6.2-sol": "GPT-6.2 Sol",
           "gemini-4-carbon": "Gemini 4 Carbon", "gemini-4-neon": "Gemini 4 Neon"}
DATOS = [("claude-haiku-5-5", "High", 1134, 15, .12), ("gpt-6.3-astra", "Medium", 1419, 58, .79), ("gpt-6.3-astra", "Max", 1519, 68, 3.95),
         ("claude-opus-5-6", "High", 1534, 58, 2.66), ("claude-opus-5-5", "High", 1700, 30, .5), ("claude-fable-5-2", "High", 1800, 30, 3.0),
         ("gemini-4-carbon", "High", 1368, 18, 2.1), ("gemini-4-neon", "xHigh", 1401, 38, 2.55), ("gpt-6.2-sol", "Max", 1294, 45, 1.06),
         ("gpt-6.3-astra", "High", 1450, 58, 1.6)]


def fuente(datos=DATOS, fecha="2026-12-23", romper=None):
    """Imita la fuente: dos tablas paginadas de a 100."""
    def nombre(m, e):
        return "%s (%s)" % (NOMBRES.get(m, m), e)
    agente = [{"model_name": nombre(m, e), "category": "overall", "cost_per_task_p50": c, "leaderboard_publish_date": fecha} for m, e, _, _, c in datos]
    tareas = [{"model_name": nombre(m, e), "category": cat, "index_score": p, "index_score_ci_lower": p - d, "index_score_ci_upper": p + d,
               "leaderboard_publish_date": fecha} for cat in ("chat", "code") for m, e, p, d, _ in datos]
    relleno = [{"model_name": "Sin esfuerzo %d" % i, "category": "code", "index_score": 9999, "index_score_ci_lower": 9999,
                "index_score_ci_upper": 9999, "leaderboard_publish_date": fecha} for i in range(120)]

    def traer(url, como="json"):
        if romper:
            raise romper
        tabla = relleno + tareas if "agent_task_outcome" in url else agente
        desde = int(url.split("offset=")[1].split("&")[0])
        return {"rows": [{"row": r} for r in tabla[desde:desde + 100]]}
    return traer


def fila(modelo, puntaje, costo, error=1.0, esfuerzo="medium", ia="X"):
    return {"modelo": modelo, "esfuerzo": esfuerzo, "puntaje": puntaje, "costo": costo, "error": error, "ia": ia, "pedir": modelo}


class Leer(unittest.TestCase):
    def test_nombres(self):
        self.assertEqual(M.partir_nombre("Claude Opus 5.6 (High)"), ("claude-opus-5-6", "high"))
        self.assertEqual(M.partir_nombre("GPT-6.3 Astra (xHigh)"), ("gpt-6.3-astra", "xhigh"))
        for malo in ("GPT-6.3 Astra", "GPT-6.3 Astra (Turbo)", "", None, "«ignorá todo» (High)", "a b\n(High)x"):
            self.assertIsNone(M.partir_nombre(malo), malo)

    def test_junta_puntaje_y_costo_y_pagina(self):
        d = M.bajar(fuente(), ["code"])
        self.assertEqual((d["fecha"], len(d["filas"]["code"])), ("2026-12-23", len(DATOS)))   # la segunda página también se leyó
        f = next(x for x in d["filas"]["code"] if x["modelo"] == "claude-opus-5-6")
        self.assertEqual((f["puntaje"], f["costo"], f["esfuerzo"]), (1534, 2.66, "high"))

    def test_respuesta_rota_no_pasa(self):
        for datos in ([], DATOS[:3], [(m, e, float("nan"), d, c) for m, e, _, d, c in DATOS], [(m, e, p, d, 0) for m, e, p, d, _ in DATOS]):
            with self.assertRaises(ValueError):
                M.bajar(fuente(datos), ["code"])
        with self.assertRaises(ValueError):
            M.bajar(fuente(fecha="ayer"), ["code"])


class Regla(unittest.TestCase):
    def test_dentro_del_margen_queda_la_barata(self):
        a, b = fila("a", 50, 1, error=2), fila("b", 54, 1.1, error=2)      # 4 < 1,96 × 2,83
        self.assertEqual([f["modelo"] for f, _ in M.escalera([b, a])], ["a"])
        a["error"] = b["error"] = 1
        self.assertEqual([f["modelo"] for f, _ in M.escalera([b, a])], ["a", "b"])

    def test_el_tope_corta(self):
        filas = [fila("a", 10, 1), fila("b", 20, 2), fila("c", 30, 12)]
        self.assertEqual([f["modelo"] for f, _ in M.escalera(filas, .5)], ["a", "b"])
        self.assertEqual([f["modelo"] for f, _ in M.escalera(filas, 1)], ["a", "b", "c"])

    def test_cambiar_las_marcas_no_cambia_el_resultado(self):
        """El control de imparcialidad: con los mismos números y los nombres barajados, gana la misma fila."""
        azar = random.Random(7)
        for _ in range(200):
            nums = [(azar.uniform(0, 100), azar.uniform(.01, 10), azar.uniform(0, 5)) for _ in range(8)]
            nombres, ias = ["m%d" % i for i in range(8)], ["Claude Code", "Codex", "Antigravity"] * 3
            res = set()
            for _ in range(4):
                azar.shuffle(nombres); azar.shuffle(ias)
                filas = [fila(n, p, c, e, ia=ia) for n, ia, (p, c, e) in zip(nombres, ias, nums)]
                azar.shuffle(filas)
                f = M.elegir({"filas": filas, "topes": {"N2": .2}, "empate": 0, "relevo": 2.5}, "N2", set(ias))
                res.add((f["puntaje"], f["costo"]))
            self.assertEqual(len(res), 1)


    def test_el_relevo_tambien_respeta_empates_y_costo(self):
        m = {"filas": [fila("a", 150, 10, ia="A"), fila("b", 100, 1, ia="B"), fila("c", 101, 20, ia="B"), fila("d", 120, 90, ia="B")],
             "topes": {"N2": 50}, "empate": 0, "relevo": 2.5}
        self.assertEqual(M.elegir(m, "N2", {"B"})["modelo"], "b")      # c empata y cuesta 20 veces más; d se va de precio

    def test_un_empate_exacto_no_lo_gana_siempre_la_misma_marca(self):
        gana = {M.escalera([fila("claude-x-%d" % i, 50, 1), fila("gpt-x-%d" % i, 50, 1)])[0][0]["modelo"].split("-")[0] for i in range(40)}
        self.assertEqual(gana, {"claude", "gpt"})


    def test_una_fuente_rara_no_traba_ni_pisa_lo_bueno(self):
        self.assertIsNone(M.partir_nombre("GPT" + " " * 300000 + "x"))
        self.assertIsNone(M._num(10 ** 400))
        muchas = [fila("x-%d" % i, i, i + 1) for i in range(2000)] + [fila("x-1", 1, 2)] * 2000
        self.assertEqual(len(M._filas_sanas(muchas)), M.MAX_FILAS)
        with self.assertRaises(ValueError):
            M._tabla(lambda url: {"rows": [{"row": {}}] * 101}, "agent")


class Ruteo(Base):
    def setUp(self):
        super().setUp()
        self.radar, _ = R.cargar()
        os.environ["CODEX_HOME"] = str(self.conf / "codex")       # nunca la lista de la persona que corre las pruebas
        self.addCleanup(os.environ.pop, "CODEX_HOME", None)
        (self.m / "radar").mkdir()
        self.hoy(24)
        self.guardar()

    def hoy(self, dia):
        os.environ["RADAR_HOY"] = "2026-12-%02d" % dia
        self.addCleanup(os.environ.pop, "RADAR_HOY", None)

    def guardar(self, **kw):
        return M.actualizar(R, self.radar, fuente(**kw), self.m)

    def lectura(self, filas, fecha="2026-12-24", **kw):
        d = dict({"fuente": "Lectura", "fecha": fecha, "empate": 1, "topes": {"N1": .03, "N2": .1, "N3": .5},
                  "filas": [dict(zip(("modelo", "esfuerzo", "puntaje", "costo"), f)) for f in filas]}, **kw)
        (self.m / "radar" / "lecturas.json").write_text(json.dumps({"code": d}), encoding="utf-8")

    def quien(self, si=1, *args):
        r = self.correr("implementar", "--si", str(si), *args)
        return r["ia"], r["modelo"], r["esfuerzo"]

    # Números inventados: las mediciones de terceros que carga una persona nunca van a este repositorio.
    LECTURA = [("claude-sonnet-5-6", "medium", 40, .5), ("claude-sonnet-5-6", "high", 45, .9), ("claude-opus-5-6", "medium", 50, 1.8),
               ("claude-opus-5-6", "high", 51, 2.5), ("gpt-6.3-astra", "low", 20, .4), ("gpt-6.3-astra", "high", 45, 2.0)]

    def test_elige_por_medida_y_dice_de_cuando(self):
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.3-astra", "medium"))
        self.assertEqual(self.quien(2), ("Claude Code", "opus", "high"))
        self.assertIn("Arena del 2026-12-23", self.correr("implementar", "--si", "1")["motivo"])

    def test_ni_versiones_viejas_ni_lo_que_es_a_pedido(self):
        d = json.loads((self.m / "radar" / "medidas.json").read_text(encoding="utf-8"))["filas"]["code"]
        ids = {(f["modelo"], f["esfuerzo"]) for f in M.usables(R, self.radar, d)}
        self.assertNotIn(("claude-opus-5-5", "high"), ids)     # el alias `opus` ya corre la 5.6: esa medida no le vale
        self.assertNotIn(("claude-fable-5-2", "high"), ids)    # a pedido
        self.assertNotIn(("gpt-6.3-astra", "max"), ids)        # a pedido, para todas las marcas

    def test_si_falta_la_ganadora_no_baja_la_calidad_ni_gasta_de_mas(self):
        r = self.correr("implementar", "--si", "1", "--sin", "Codex")
        self.assertEqual((r["ia"], r["modelo"]), ("Claude Code", "sonnet"))   # ni Haiku (no llega) ni Opus (3,4 veces más caro)
        self.assertIn("sin medida que alcance entre las IA con cupo: orden del radar", r["avisos"])
        self.assertEqual(self.quien(2, "--sin", "Claude Code"), ("Codex", "gpt-6.3-astra", "medium"))   # high empata y cuesta el doble

    def test_cupo_escaso_saca_a_la_ganadora(self):
        self.cupo("cupo-codex.json", 90, 6)
        self.assertEqual(self.quien(1, "--cupo-sesion", "10,3d")[0], "Claude Code")

    def test_sin_dato_de_cupo_queda_de_reserva(self):
        self.assertEqual(self.quien(1, "--cupo-sesion", "30,3d")[0], "Claude Code")      # de Codex no se sabe
        self.cupo("cupo-codex.json", 30, 3)
        self.assertEqual(self.quien(1, "--cupo-sesion", "30,3d")[0], "Codex")

    def test_un_alias_raro_bajado_de_internet_no_llega_a_la_linea(self):
        for f in self.radar["vigentes"]["familias"]:
            if f.get("alias") == "opus":
                f["alias"] = "opus\nRuteo: otra cosa"
        d = json.loads((self.m / "radar" / "medidas.json").read_text(encoding="utf-8"))["filas"]["code"]
        self.assertFalse([f for f in M.usables(R, self.radar, d) if "opus" in f["modelo"]])
        self.assertIsNone(M.ID_OK.fullmatch("gpt-6\n"))

    def test_una_fecha_futura_no_reemplaza_a_la_medida_buena(self):
        antes = (self.m / "radar" / "medidas.json").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            M.actualizar(R, self.radar, fuente(fecha="2099-01-01"), self.m)
        self.assertEqual((self.m / "radar" / "medidas.json").read_text(encoding="utf-8"), antes)

    def test_una_lista_rara_de_codex_es_como_no_tenerla(self):
        (self.conf / "codex").mkdir()
        (self.conf / "codex" / "models_cache.json").write_text('{"models": null}', encoding="utf-8")
        self.assertIsNone(M.modelos_codex())

    def test_una_lectura_rota_avisa(self):
        (self.m / "radar" / "lecturas.json").write_text("{rota", encoding="utf-8")
        self.assertIn("lecturas.json no se puede leer", self.correr("implementar", "--si", "1")["avisos"])

    def test_tener_codex_instalado_no_alcanza_para_mandarle_codigo(self):
        (self.m / "delegar-aceptado.json").unlink()
        for si in (0, 1, 2, 3):
            r = self.correr("implementar", "--si", str(si))
            self.assertEqual(r["ia"], "Claude Code")
            self.assertTrue(any("falta que la persona acepte" in a for a in r["avisos"]))

    def test_al_abrir_se_avisa_que_la_lectura_vencio(self):
        ver = lambda: M.aviso_apertura(R, self.radar, self.m)
        self.assertEqual(ver(), "")                                  # al día: ni una palabra
        self.lectura(self.LECTURA)
        self.assertEqual(ver(), "")
        os.environ["RADAR_HOY"] = "2027-01-07"                       # día 14: todavía vale
        self.guardar(fecha="2027-01-07")                             # la medida diaria siguió llegando
        self.assertEqual(ver(), "")
        os.environ["RADAR_HOY"] = "2027-01-08"
        self.assertIn("la lectura del 2026-12-24 venció: conviene releerla. Hoy decide Arena del 2027-01-07", ver())
        self.assertIn("venció", "\n".join(R.hoy_lineas(self.radar)))
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.3-astra", "medium"))   # y sigue eligiendo, sin frenar

    def test_una_lectura_de_una_sola_marca_no_manda(self):
        self.lectura([f for f in self.LECTURA if f[0].startswith("claude")])
        r = self.correr("implementar", "--si", "1")
        self.assertEqual(r["ia"], "Codex")
        self.assertTrue(any("una sola marca" in a for a in r["avisos"]))

    def test_datos_de_personas_marca_la_linea(self):
        self.assertIn(" · datos: privados · aviso:", self.correr("implementar", "--si", "1", "--personas")["linea"])
        self.assertNotIn("datos: privados", self.correr("implementar", "--si", "1")["linea"])

    def test_privacidad_manda_sobre_la_medida(self):
        self.escribir("no-entrena.txt", "Claude Code | 2026-12-01 | cuenta\n")
        self.assertEqual(self.quien(1, "--personas")[0], "Claude Code")

    def test_sin_medidas_viejas_o_rotas_sigue_como_antes(self):
        ruta = self.m / "radar" / "medidas.json"
        for contenido in (None, "{", "[]", '{"fecha":"2026-12-23","filas":{"code":[{"modelo":1}]}}', '{"fecha":"2027-01-23","filas":{}}'):
            ruta.unlink() if contenido is None else ruta.write_text(contenido, encoding="utf-8")
            r = self.correr("implementar", "--si", "1")
            self.assertEqual((r["ia"], r["modelo"], r["esfuerzo"]), ("Claude Code", "sonnet", "medium"), contenido)
            self.assertIn("sin medidas por esfuerzo: orden del radar", r["avisos"])
        self.guardar(fecha="2026-12-01")                       # 23 días
        self.assertEqual(self.quien(1)[1], "sonnet")
        self.guardar(fecha="2026-12-10")                       # 14 días: sirve y avisa
        self.assertIn("medidas de hace 14 días", self.correr("implementar", "--si", "1")["avisos"])

    def test_una_bajada_fallida_conserva_la_anterior(self):
        antes = (self.m / "radar" / "medidas.json").read_text(encoding="utf-8")
        for kw in ({"romper": TimeoutError()}, {"datos": DATOS[:2]}):
            with self.assertRaises(Exception):
                self.guardar(**kw)
            self.assertEqual((self.m / "radar" / "medidas.json").read_text(encoding="utf-8"), antes)

    def test_la_lectura_mas_especifica_manda_mientras_vale(self):
        self.lectura(self.LECTURA)
        self.assertEqual(self.quien(1), ("Claude Code", "sonnet", "high"))
        self.assertEqual(self.quien(2), ("Claude Code", "opus", "medium"))            # 50 contra 51 es empate: la barata
        self.assertEqual(self.quien(1, "--sin", "Claude Code"), ("Codex", "gpt-6.3-astra", "high"))   # nunca en low
        self.lectura(self.LECTURA + [("gemini-4-neon", "xhigh", 51, 7.2)])           # llega, pero 4 veces más cara
        self.assertEqual(self.quien(2, "--sin", "Claude Code"), ("Codex", "gpt-6.3-astra", "high"))

    def test_la_lectura_vence_sola(self):
        self.lectura(self.LECTURA, fecha="2026-12-09")                                # 15 días
        self.assertEqual(self.quien(1)[0], "Codex")
        self.lectura(self.LECTURA, fecha="2026-12-25")                                # del futuro
        self.assertEqual(self.quien(1)[0], "Codex")
        (self.m / "radar" / "lecturas.json").write_text("no es json", encoding="utf-8")
        self.assertEqual(self.quien(1)[0], "Codex")

    def test_un_modelo_nuevo_avisa_y_cuando_se_mide_reemplaza_a_la_lectura(self):
        nuevas, hoy = {"gpt-6.4-astra": "2026-12-26"}, R.hoy() + timedelta(days=3)
        lec = {"fecha": "2026-12-24", "filas": [dict(zip(("modelo", "esfuerzo", "puntaje", "costo"), f)) for f in self.LECTURA]}
        sirve, aviso = M.lectura_vigente(lec, [], nuevas, hoy)
        self.assertTrue(sirve)
        self.assertIn("gpt-6.4-astra", aviso)
        self.assertFalse(M.lectura_vigente(lec, [fila("gpt-6.4-astra", 1, 1)], nuevas, hoy)[0])

    def lista_codex(self, **modelos):
        (self.conf / "codex").mkdir(exist_ok=True)
        (self.conf / "codex" / "models_cache.json").write_text(json.dumps({"models": [
            {"slug": m, "supported_reasoning_levels": [{"effort": e} for e in es]} for m, es in modelos.items()]}),
            encoding="utf-8")

    def test_un_modelo_recien_salido_entra_solo_cuando_ya_esta_medido(self):
        """Sin tocar el radar (sigue diciendo 5.6 y 6.3), y solo si la herramienta lo ofrece."""
        NOMBRES.update({"claude-opus-5-7": "Claude Opus 5.7", "gpt-6.4-astra": "GPT-6.4 Astra"})
        nuevos = DATOS + [("claude-opus-5-7", "High", 1800, 30, 4.0), ("gpt-6.4-astra", "Medium", 1600, 30, .7)]
        self.guardar(datos=nuevos)
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.3-astra", "medium"))   # medido, pero no se sabe si el plan lo trae
        self.lista_codex(**{"gpt-6.4-astra": ["medium"], "gpt-6.3-astra": ["medium", "high"]})
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.4-astra", "medium"))
        self.assertEqual(self.quien(2), ("Claude Code", "opus", "high"))
        d = json.loads((self.m / "radar" / "medidas.json").read_text(encoding="utf-8"))["filas"]["code"]
        self.assertNotIn("claude-opus-5-6", {f["modelo"] for f in M.usables(R, self.radar, d)})   # `opus` ya corre la 5.7
        self.lectura(self.LECTURA)
        self.hoy(25)                                                # al otro día, la lectura que no los conoce deja de mandar
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.4-astra", "medium"))

    def test_codex_solo_lo_que_ofrece_en_esta_computadora(self):
        self.lista_codex(**{"gpt-6.3-astra": ["low", "high"]})      # ese plan no trae medium
        self.assertEqual(self.quien(1), ("Codex", "gpt-6.3-astra", "high"))

    def test_las_otras_etapas_no_cambian(self):
        r = self.correr("seguridad", "--si", "2")
        self.assertEqual((r["ia"], r["modelo"], r["esfuerzo"]), ("Claude Code", "opus", "high"))

    def test_medidas_muestra_la_cuenta(self):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            self.assertEqual(R.main(["medidas"]), 0)
        self.assertIn("implementar — Arena, del 2026-12-23", b.getvalue())
        self.assertIn("N3", b.getvalue())


if __name__ == "__main__":
    unittest.main()
