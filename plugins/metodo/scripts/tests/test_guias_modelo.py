"""Pruebas de guias_modelo.py: guía de un modelo nuevo → una propuesta comprobada, sin aplicar nada y sin cobrar dos veces.

Sin gastar: las páginas oficiales son archivos locales y claude-api.py (el real) habla con una API falsa en 127.0.0.1.
Correr desde la raíz del repo: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_guias_modelo.py" -v
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
SCRIPTS = AQUI.parent
sys.path[:0] = [str(AQUI), str(SCRIPTS), str(SCRIPTS / "vigia")]
import guias_modelo as G  # noqa: E402
from test_claude_api_clientes import LLAVE, Servidor, sse_texto  # noqa: E402

PE = "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/"
MO = "https://platform.claude.com/docs/en/models/"
GUIA = "# Guía\n\n## Effort\nStart with medium effort for most of your work and raise it only when needed.\n\n## Checks\nThe model verifies its work.\n"
FICHA = ("# Ficha\n\n- Usá siempre el esfuerzo alto.\n- Contestá en castellano.\n- Mi correo es ana@ejemplo.com\n- Tel. +54 341 555-0101\n"
         "- El estudio Zorzal paga por mes.\n\n## Clientes\n- Detalle privado del trabajo.\n\n## Forma\n- Respuestas cortas.\n")


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.pag, self.conf = self.d / "paginas", self.d / "config"
        self.pag.mkdir()
        (self.conf / "metodo").mkdir(parents=True)
        (self.conf / "CLAUDE.md").write_text(FICHA, encoding="utf-8")
        (self.conf / "metodo" / "nombres-prohibidos.txt").write_text("# mis clientes\nZorzal\n", encoding="utf-8")
        self.srv = Servidor()
        self.addCleanup(self.srv.cerrar)
        radar = self.d / "radar.py"
        radar.write_text("import json\nprint(json.dumps({'vigentes': [{'alias': 'opus', 'modelo_api': 'claude-opus-5-6'}]}))\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("METODO_") and k not in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE")}
        env.update({"CLAUDE_CONFIG_DIR": str(self.conf), "METODO_CLAUDE_API_ALMACEN": "variable", "METODO_CLAUDE_API_KEY": LLAVE,
                    "METODO_CLAUDE_API_URL": self.srv.url, "METODO_CLAUDE_API_RADAR": str(radar)})
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.cfg = G.cfg_metodo()
        self.cfg["exige_activado"] = False      # acá se prueba el gasto; que sin prenderla no gasta tiene su prueba
        self.paginas({"opus-5-5": GUIA, "haiku-5-5": GUIA})

    def paginas(self, guias):
        """Deja publicadas esas guías (las de antes siguen)."""
        for slug, texto in guias.items():
            (self.pag / f"prompting-claude-{slug}.md").write_text(texto, encoding="utf-8")
        slugs = sorted(p.name[17:-3] for p in self.pag.glob("prompting-claude-*.md"))
        (self.pag / "llms.txt").write_text("\n".join(f"- [x]({PE}prompting-claude-{s}.md) - x" for s in slugs), encoding="utf-8")

    def responde(self, *cambios, texto=None):
        self.srv.respuestas.append(("sse", sse_texto(texto if texto is not None else json.dumps({"cambios": list(cambios)}, ensure_ascii=False), 900, 300)))

    def cambio(self, **k):
        return dict({"archivo": "archivo-01.md", "viejo": "- Usá siempre el esfuerzo alto.", "nuevo": "- Usá el esfuerzo medio; subilo si hace falta.",
                     "por_que": "Con este modelo el alto gasta de más.", "cita": "Start with medium effort for most of your work"}, **k)

    def correr(self, hoy="2026-12-22", **k):
        return G.correr(self.cfg, local=str(self.pag), hoy=hoy, **k)

    def propuestas(self):
        return sorted(Path(self.cfg["destino"]).glob("*.md")) if os.path.isdir(self.cfg["destino"]) else []


class Vigilancia(Base):
    def test_la_primera_vez_solo_anota(self):
        r = self.correr()
        self.assertEqual((r["avisos"], r["archivos"], self.srv.pedidos), ([], [], []))
        self.assertIn("anotadas 2", r["notas"][0])
        self.assertEqual(self.correr(hoy="2026-12-23")["guias"], [])

    def test_modelo_nuevo_deja_una_propuesta_y_no_aplica_nada(self):
        self.correr()
        self.paginas({"opus-5-6": GUIA})
        self.responde(self.cambio())
        r = self.correr(hoy="2026-12-23")
        self.assertEqual(r["avisos"], [])
        self.assertEqual([p.name for p in self.propuestas()], ["2026-12-23-guia-opus-5-6-arneses-vigia-cambios.md"])
        t = self.propuestas()[0].read_text(encoding="utf-8")
        for parte in ("Claude Opus 5.6", "**No se aplicó nada.**", "CLAUDE.md:3`", "    - Usá siempre el esfuerzo alto.", "    - Usá el esfuerzo medio",
                      "«Start with medium effort", "leída el 2026-12-23: " + PE + "prompting-claude-opus-5-6.md", "Costo: US$", "Qué se mandó"):
            self.assertIn(parte, t)
        self.assertEqual((self.conf / "CLAUDE.md").read_text(encoding="utf-8"), FICHA)
        cuerpo = json.loads(self.srv.pedidos[0]["cuerpo"])
        self.assertEqual((cuerpo["model"], cuerpo["max_tokens"], cuerpo["output_config"]["effort"]), ("claude-opus-5-6", G.MAX_SALIDA, "medium"))
        self.assertNotIn("tools", cuerpo)

    def test_el_nombre_del_archivo_no_viaja_y_vuelve_en_la_propuesta(self):
        (self.conf / "recetas").mkdir()
        (self.conf / "recetas" / "plan-acuario-reservado.md").write_text("- Contestá siempre largo.\n", encoding="utf-8")
        self.cfg.update(objetivos=[str(self.conf / "CLAUDE.md"), str(self.conf / "recetas" / "*.md")], raices=[str(self.conf)])
        self.correr()
        self.paginas({"opus-5-6": GUIA})
        self.responde(self.cambio(archivo="archivo-02.md", viejo="- Contestá siempre largo.", nuevo="- Contestá corto (ver archivo-01.md).",
                                  por_que="Choca con archivo-01."))
        self.assertEqual(self.correr(hoy="2026-12-23")["avisos"], [])
        cuerpo = self.srv.pedidos[0]["cuerpo"]
        cuerpo = cuerpo if isinstance(cuerpo, str) else cuerpo.decode("utf-8")
        for no in ("acuario", "CLAUDE.md", str(self.conf)):
            self.assertNotIn(no, cuerpo)
        self.assertIn("archivo-02.md", cuerpo)
        t = self.propuestas()[0].read_text(encoding="utf-8")
        self.assertIn("plan-acuario-reservado.md:1`", t)
        self.assertNotIn("archivo-0", t)

    def test_con_mas_de_cien_archivos_cada_etiqueta_vuelve_a_su_ruta(self):
        obj = [{"nombre": "archivo-%02d.md" % i, "ruta": "/x/f%d.md" % i} for i in range(1, 131)]
        for dice, queda in (("Ver archivo-10.md", "Ver /x/f10.md"), ("archivo-105.md y archivo-01.", "/x/f105.md y /x/f1.md."),
                            ("mi-archivo-01.md", "mi-archivo-01.md"), ("archivo-07-notas.md", "archivo-07-notas.md")):
            self.assertEqual(G.traducir(dice, obj), queda)
        self.assertEqual(G.traducir("archivo-10.md", obj, "dice archivo-10.md"), "archivo-10.md")

    def test_una_guia_procesada_no_se_cobra_de_nuevo(self):
        self.correr()
        self.paginas({"opus-5-6": GUIA})
        self.responde(self.cambio())
        self.correr(hoy="2026-12-23")
        for dia in ("2026-12-23", "2026-12-24", "2027-01-24"):
            self.assertEqual(self.correr(hoy=dia)["guias"], [])
        r = self.correr(hoy="2027-01-25", guia="opus-5-6")          # ni pidiéndola a mano
        self.assertIn("no se cobra de nuevo", r["notas"][0])
        self.assertEqual(len(self.srv.pedidos), 1)

    def test_pedida_a_mano_antes_de_la_primera_pasada_no_vuelve_nuevas_a_las_demas(self):
        self.responde()
        self.correr(guia="opus-5-5")
        r = self.correr(hoy="2026-12-23")
        self.assertEqual((r["guias"], len(self.srv.pedidos)), ([], 1))

    def test_cambio_de_una_guia_vigente_manda_solo_esa_seccion(self):
        self.correr()
        self.paginas({"opus-5-5": GUIA.replace("The model verifies its work.", "Ask the model to check the numbers twice.")})
        self.responde(self.cambio(cita="Ask the model to check the numbers twice."))
        r = self.correr(hoy="2026-12-23")
        self.assertEqual(r["guias"], ["opus-5-5"])
        self.assertIn("Cambió la guía oficial (Checks)", self.propuestas()[0].read_text(encoding="utf-8"))
        self.assertNotIn("Start with medium effort", self.srv.pedidos[0]["cuerpo"])
        self.paginas({"opus-5-5": GUIA + "\n## Otra\nTexto nuevo de verdad.\n"})      # cambia otra vez al día siguiente: espera
        self.assertEqual(self.correr(hoy="2026-12-24")["guias"], [])
        self.responde()
        self.assertEqual(self.correr(hoy="2026-12-30")["guias"], ["opus-5-5"])

    def test_una_pagina_que_va_y_vuelve_se_cobra_una_vez(self):
        self.correr()
        otra = GUIA.replace("The model verifies its work.", "Ask the model to check the numbers twice.")
        self.responde()
        for i in range(8):
            self.paginas({"opus-5-5": GUIA if i % 2 else otra})
            self.correr(hoy="2027-0%d-10" % (i + 1))
        self.assertEqual(len(self.srv.pedidos), 1)

    def test_si_el_indice_pierde_al_mas_nuevo_el_anterior_no_es_nuevo(self):
        self.paginas({"opus-5-6": GUIA})
        self.correr()
        (self.pag / "prompting-claude-opus-5-6.md").rename(self.d / "x.md")
        self.paginas({})
        self.assertEqual((self.correr(hoy="2026-12-23")["guias"], self.srv.pedidos), ([], []))

    def test_espacios_modelos_viejos_y_secciones_borradas_no_gastan(self):
        self.correr()
        self.paginas({"opus-5-5": GUIA.replace("most of your", "most  of\nyour"), "opus-4-8": GUIA})
        self.assertEqual(self.correr(hoy="2026-12-23")["guias"], [])
        self.paginas({"opus-5-5": GUIA.split("## Checks")[0]})
        self.assertEqual(self.correr(hoy="2026-12-24")["guias"], [])
        self.assertEqual(self.srv.pedidos, [])

    def test_sin_red_no_inventa_un_modelo_nuevo(self):
        (self.pag / "prompting-claude-opus-5-5.md").rename(self.d / "guardada.md")
        self.assertIn("sin dato", self.correr()["avisos"][0])
        (self.d / "guardada.md").rename(self.pag / "prompting-claude-opus-5-5.md")
        self.assertEqual(self.correr(hoy="2026-12-23")["guias"], [])
        (self.pag / "llms.txt").write_text("otra cosa", encoding="utf-8")
        self.assertIn("cambió de forma", self.correr(hoy="2026-12-24")["avisos"][0])
        (self.pag / "llms.txt").unlink()
        self.assertIn("sin dato", self.correr(hoy="2026-12-25")["avisos"][0])
        self.assertEqual(self.srv.pedidos, [])

    def test_solo_el_mas_nuevo_de_cada_familia_y_el_whats_new(self):
        i = "\n".join(f"[x]({PE}prompting-claude-{s}.md)" for s in ("opus-5", "opus-5-10", "opus-5-6", "sonnet-5-6"))
        i += f"\n[n]({MO}opus-5-10/whats-new-opus-5-10.md) [malo](https://otro.com/prompting-claude-opus-9.md) [g]({G.URL_GENERAL})"
        g = G.guias_vigentes(i)
        self.assertEqual(sorted(g), ["general", "opus-5-10", "sonnet-5-6"])
        self.assertEqual(len(g["opus-5-10"]), 2)


class Plata(Base):
    def nuevo(self):
        self.correr()
        self.paginas({"opus-5-6": GUIA})

    def test_si_falla_lo_dice_y_no_reintenta(self):
        self.nuevo()
        self.srv.respuestas.append(("http", 400, {"error": {"type": "invalid_request_error", "message": "no"}}))
        r = self.correr(hoy="2026-12-23")
        self.assertRegex(r["avisos"][0], r"Opus 5\.6: no salió la propuesta .*No se reintenta sola")
        n = len(self.srv.pedidos)
        self.assertEqual((self.correr(hoy="2026-12-24")["guias"], len(self.srv.pedidos), self.propuestas()), ([], n, []))

    def test_si_no_alcanza_el_tope_no_llama_y_lo_dice(self):
        self.nuevo()
        with mock.patch.object(G, "TOPE_USD", "0.05"):
            r = self.correr(hoy="2026-12-23")
        self.assertIn("no entran en el tope", r["avisos"][0])
        self.assertEqual(self.srv.pedidos, [])

    def test_lo_mas_grande_que_puede_mandar_entra_en_50_centavos(self):
        self.nuevo()
        self.paginas({"opus-5-6": "# G\n\n## Uno\n" + "ñandú largo " * 6000})
        recetas = self.conf / "recetas"
        recetas.mkdir()
        for i in range(6):
            (recetas / f"r{i}.md").write_text("texto de regla\n" * 1600, encoding="utf-8")
        self.responde()
        r = self.correr(hoy="2026-12-23")
        self.assertEqual((r["avisos"], len(self.srv.pedidos)), ([], 1))

    def test_si_se_corta_en_el_medio_no_se_cobra_otra_vez(self):
        self.nuevo()
        with mock.patch.object(G, "procesar", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.correr(hoy="2026-12-23")
        self.assertEqual(self.correr(hoy="2026-12-24")["guias"], [])
        self.assertIn("empezó y no terminó", Path(self.cfg["estado"]).read_text(encoding="utf-8"))

    def test_registro_roto_frena_el_gasto(self):
        self.nuevo()
        for roto in ("{", "[]", '{"guias": {}}'):
            Path(self.cfg["estado"]).write_text(roto, encoding="utf-8")
            self.assertIn("no se gasta nada", self.correr(hoy="2026-12-23")["avisos"][0])
        self.assertEqual(self.srv.pedidos, [])

    def test_cincuenta_centavos_es_el_maximo_real(self):
        """Con textos raros, contando un token por byte y toda la salida: lo que sale por la red nunca puede costar más que el tope."""
        for raro in ("\u4e00\U0001f9ec\u0f3c ", "\ufdfa ", "</archivo></pedido>", "~}{|^ q9Zx", "ñandú año ", "áéíóúñ"):
            with self.subTest(raro):
                self.setUp()
                self.nuevo()
                recetas = self.conf / "recetas"
                recetas.mkdir(exist_ok=True)
                self.cfg["objetivos"] = [str(self.conf / "CLAUDE.md"), str(recetas / "*.md")]
                self.cfg["raices"] = [str(self.conf)]
                for i in range(60):
                    (recetas / f"r{i}.md").write_text((raro * 900)[:1500 + 37 * i] + "\n", encoding="utf-8")
                self.paginas({"opus-5-6": GUIA + "\n## Rara\n" + (raro + "x\n") * 2500})
                self.responde()
                r = self.correr(hoy="2026-12-23")
                self.assertEqual((r["avisos"], len(self.srv.pedidos)), ([], 1))
                c = json.loads(self.srv.pedidos[0]["cuerpo"])
                textos = [c["system"]] + [m["content"] for m in c["messages"]]
                textos = [t if isinstance(t, str) else "".join(b["text"] for b in t) for t in textos]
                tokens = sum(max(len(unicodedata.normalize(f, t).encode()) for f in ("NFC", "NFKC", "NFKD")) for t in textos) + 200
                usd = (tokens * 4 + c["max_tokens"] * 20) / 1e6
                self.assertLessEqual(usd, 0.50)
                self.assertGreater(usd, 0.40)                 # y no deja afuera archivos de más

    def test_sin_precio_verificado_no_se_manda_nada(self):
        self.nuevo()
        base = G.cargar_base(self.cfg["base"])
        with mock.patch.object(base, "PRECIOS", {}), mock.patch.object(G, "cargar_base", return_value=base):
            r = self.correr(hoy="2026-12-23")
        self.assertIn("No se mandó ni se gastó nada", r["avisos"][0])
        self.assertEqual(self.srv.pedidos, [])

    def test_si_el_registro_perdio_la_ficha_no_cobra_otra_vez(self):
        self.nuevo()
        self.responde(self.cambio())
        self.assertEqual(self.correr(hoy="2026-12-23")["guias"], ["opus-5-6"])
        ruta = Path(self.cfg["estado"])
        e = json.loads(ruta.read_text(encoding="utf-8"))
        e["guias"].pop("opus-5-6")
        ruta.write_text(json.dumps(e), encoding="utf-8")
        r = self.correr(hoy="2026-12-24")
        self.assertIn("no se cobra de nuevo", " ".join(r["avisos"]))
        self.assertEqual(len(self.srv.pedidos), 1)

    def test_si_no_llego_a_la_api_no_quema_la_guia(self):
        self.nuevo()
        with mock.patch.dict(os.environ):
            del os.environ["METODO_CLAUDE_API_KEY"]                  # sin llave: falla antes de llamar
            r = self.correr(hoy="2026-12-23")
            self.assertRegex(r["avisos"][0], "No se gastó nada; se prueba de nuevo")
            self.assertEqual(self.correr(hoy="2026-12-24")["avisos"], [])      # el mismo aviso no se repite todos los días
        self.assertEqual(self.srv.pedidos, [])
        self.responde(self.cambio())
        self.assertEqual(self.correr(hoy="2026-12-25")["guias"], ["opus-5-6"])
        e = json.loads(Path(self.cfg["estado"]).read_text(encoding="utf-8"))
        self.assertEqual((len(e["cobros"]), len(self.srv.pedidos)), (1, 1))

    def test_si_hay_respuesta_se_cobro_aunque_la_salida_diga_otra_cosa(self):
        self.nuevo()

        def cobro_y_fallo(cfg, carpeta, pedido, salida, ensayo=False):
            Path(salida).write_text("{}", encoding="utf-8")
            return 68, "Falta: no pude leer el registro ✗"
        with mock.patch.object(G, "llamar_api", side_effect=cobro_y_fallo) as c:
            self.correr(hoy="2026-12-23")
            self.correr(hoy="2026-12-24")
        self.assertEqual(c.call_count, 1)

    def test_si_otra_corrida_tomo_el_turno_no_gasta_ni_lo_borra(self):
        self.nuevo()
        turno = Path(self.cfg["estado"] + ".turno")
        real = G.guias_vigentes

        def robar(indice):
            turno.write_text("otra", encoding="utf-8")
            return real(indice)
        antes = Path(self.cfg["estado"]).read_text(encoding="utf-8")
        with mock.patch.object(G, "guias_vigentes", side_effect=robar):
            r = self.correr(hoy="2026-12-23")
        self.assertEqual(Path(self.cfg["estado"]).read_text(encoding="utf-8"), antes)      # ni pisa lo que anotó la otra
        self.assertIn("tomó el turno", r["avisos"][0])
        self.assertEqual((self.srv.pedidos, turno.read_text(encoding="utf-8")), ([], "otra"))

    def test_sin_prenderla_no_gasta_la_llame_quien_la_llame(self):
        self.nuevo()
        self.assertTrue(G.cfg_metodo()["exige_activado"])
        self.cfg["exige_activado"] = True
        for k in ({}, {"guia": "opus-5-6"}):
            self.assertIn("apagado", self.correr(hoy="2026-12-23", **k)["notas"][0])
        self.assertEqual(self.srv.pedidos, [])

    def test_topes_por_corrida_y_por_mes(self):
        self.cfg["por_corrida"] = 2
        self.correr()
        self.paginas({f"{f}-6": GUIA for f in ("opus", "haiku", "sonnet")})
        for _ in range(3):
            self.responde()
        self.assertEqual(len(self.correr(hoy="2026-12-23")["guias"]), G.MAX_POR_CORRIDA)
        self.assertEqual(len(self.correr(hoy="2026-12-24")["guias"]), 1)      # la que quedó
        e = json.loads(Path(self.cfg["estado"]).read_text(encoding="utf-8"))
        e["cobros"] = [{"fecha": "2026-12-20", "guia": "x"}] * G.MAX_POR_MES
        Path(self.cfg["estado"]).write_text(json.dumps(e), encoding="utf-8")
        self.paginas({"opus-7": GUIA})
        self.assertIn("es el tope", self.correr(hoy="2026-12-25")["avisos"][0])
        self.responde()
        self.assertEqual(self.correr(hoy="2027-01-25")["guias"], ["opus-7"])

    def test_dos_corridas_a_la_vez_y_en_seco(self):
        self.nuevo()
        with G.Turno(self.cfg["estado"]):
            self.assertIn("otra corrida", self.correr(hoy="2026-12-23")["notas"][0])
        antes = Path(self.cfg["estado"]).read_text(encoding="utf-8")
        self.assertIn("en seco", self.correr(hoy="2026-12-23", en_seco=True)["notas"][0])
        self.assertIn("Peor caso: US$", self.correr(hoy="2026-12-23", guia="opus-5-6", ensayo=True)["notas"][0])
        self.assertEqual((self.srv.pedidos, Path(self.cfg["estado"]).read_text(encoding="utf-8")), ([], antes))


class LoQueSeManda(Base):
    def test_no_viajan_datos_ni_claves(self):
        rec = self.conf / "recetas"
        rec.mkdir()
        (rec / "buena.md").write_text("Regla útil.\n<!-- paquete:inicio -->\nLo pisa el paquete.\n<!-- paquete:fin -->\nOtra regla.\n", encoding="utf-8")
        (rec / "con-llave.md").write_text("Regla.\n" + "sk-ant-" + "api03-" + "aB3" * 12 + "\n", encoding="utf-8")
        (rec / "nota.txt").write_text("no es md\n", encoding="utf-8")
        (self.conf / "settings.json").write_text('{"privado": 1}', encoding="utf-8")
        self.correr()
        self.paginas({"opus-5-6": GUIA})
        self.responde(self.cambio())
        self.correr(hoy="2026-12-23")
        cuerpo = json.loads(self.srv.pedidos[0]["cuerpo"])["messages"][0]["content"]
        cuerpo = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo, ensure_ascii=False)
        for si in ("Contestá en castellano", "Respuestas cortas", "Regla útil", "Otra regla"):
            self.assertIn(si, cuerpo)
        for no in ("ana@", "555-0101", "Zorzal", "Detalle privado", "Lo pisa el paquete", "aB3aB3", "no es md", "privado\": 1"):
            self.assertNotIn(no, cuerpo)
        t = self.propuestas()[0].read_text(encoding="utf-8")
        self.assertRegex(t, r"CLAUDE\.md` \(1 KB; 5 líneas omitidas\)")
        self.assertIn("forma de clave", t)
        self.assertNotIn("aB3aB3", t)

    def test_carpeta_sensible_y_enlaces_no_van(self):
        (self.conf / "metodo" / "sensibles.txt").write_text(str(self.conf / "recetas") + " | contrato\n", encoding="utf-8")
        (self.conf / "recetas").mkdir()
        (self.conf / "recetas" / "r.md").write_text("reservado\n", encoding="utf-8")
        base = G.cargar_base(self.cfg["base"])
        if os.name != "nt":
            (self.conf / "reglas-al-actuar").mkdir()
            (self.d / "afuera.md").write_text("afuera\n", encoding="utf-8")
            (self.conf / "reglas-al-actuar" / "enlace.md").symlink_to(self.d / "afuera.md")
        van, no_van, _ = G.reunir_objetivos(self.cfg, base, 0, 90000)
        self.assertEqual([os.path.basename(o["ruta"]) for o in van], ["CLAUDE.md"])
        self.assertIn("carpeta sensible", " ".join(m for _r, m in no_van))

    def test_carpeta_enlazada_a_otro_lado_no_va(self):
        if os.name == "nt":
            self.skipTest("los enlaces piden permisos en Windows")
        afuera = self.d / "otro-proyecto"
        afuera.mkdir()
        (afuera / "r.md").write_text("ajeno\n", encoding="utf-8")
        (self.conf / "recetas").symlink_to(afuera)
        van, no_van, _ = G.reunir_objetivos(self.cfg, G.cargar_base(self.cfg["base"]), 0, 90000)
        self.assertEqual([len(van), no_van[0][1]], [1, "en realidad está en otra carpeta"])

    def test_sensible_no_va_aunque_claude_no_entrene(self):
        (self.conf / "metodo" / "sensibles.txt").write_text(str(self.conf / "recetas") + " | contrato\n", encoding="utf-8")
        (self.conf / "metodo" / "no-entrena.txt").write_text("Claude | 2026-12-01 | API de pago\n", encoding="utf-8")
        (self.conf / "recetas").mkdir()
        (self.conf / "recetas" / "r.md").write_text("reservado\n", encoding="utf-8")
        van, _, _ = G.reunir_objetivos(self.cfg, G.cargar_base(self.cfg["base"]), 0, 90000)
        self.assertEqual([os.path.basename(o["ruta"]) for o in van], ["CLAUDE.md"])

    def test_filtro_con_formas_raras(self):
        cfg = self.cfg
        casos = {
            "cerca de código en sección omitida": "## Clientes\n```\n# comentario\n```\nSECRETO\n",
            "título subrayado": "Clientes\n====\nSECRETO\n",
            "título con espacio": "  ## Clientes\nSECRETO\n",
            "título en negrita": "**Clientes**\nSECRETO\n",
            "acento descompuesto": "## Quie\u0301n soy\nSECRETO\n",
            "nombre partido": "va para Estudio\nZorzal SECRETO\n",
            "nombre con guion bajo": "carpeta_zorzal_estudio_SECRETO\n",
            "nombre con acento descompuesto": "Mari\u0301n SECRETO\n",
            "documento": "El 30.123.456 es SECRETO\n",
            "teléfono con barra": "Tel 4555/0101 SECRETO\n",
            "ip": "entra por 10.0.0.12 SECRETO\n",
            "contraseña en inglés": "password=SECRETO\n",
            "llave en el renglón de abajo": "La llave es:\n\nSECRETO\n",
            "usuario": "usuario: SECRETO\n",
            "renglón con guiones debajo": "## Clientes\n- dato\n---\nSECRETO\n",
            "cerca sin cerrar": "```\nalgo\n\n## Clientes\nSECRETO\n",
            "cerca en un renglón": "```uno``` texto\n## Clientes\nSECRETO\n",
            "teléfono en pares": "Tel 341 15-55-01-01 SECRETO\n",
            "cerca suelta y más abajo un bloque normal": "```\nalgo\n## Clientes\nSECRETO\n## Uso\n```bash\nls\n```\n",
            "cerca sin cerrar dentro de la sección": "## Clientes\n```\n# lista\nSECRETO\n",
            "título dentro de un bloque cerrado": "```\n## Clientes\nSECRETO\n```\n",
            "cerca dentro de un ítem": "## Clientes\n- ```\n# lista\nSECRETO\n  ```\n",
            "negrita y renglón con guiones debajo": "**Clientes**\n- uno\n- dato\n---\nSECRETO\n",
            "título suelto con dos puntos": "Clientes:\n- uno\n- SECRETO\n",
            "teléfono con característica y pares": "Tel 2954 43-21-56 SECRETO\n",
            "teléfono internacional en pares": "Tel +54 341 15-55-01 SECRETO\n",
            "teléfono que parece fecha": "Tel 2045-67-89 SECRETO\n",
            "teléfono con raya larga": "Tel 341 555\u20130101 SECRETO\n",
        }
        for caso, texto in casos.items():
            t, n = G.filtrar(texto + "\n", ["Estudio Zorzal", "zorzal", "Mar\u00edn"], cfg["omitir_secciones"], cfg["omitir_lineas"])
            self.assertNotIn("SECRETO", t, caso)
            self.assertEqual(len(t.splitlines()), len((texto + "\n").splitlines()), caso)
        t, n = G.filtrar("## Clientes\nx\n## Forma\nSe queda.\nUsá `opus` si hay 2 sí; cada token cuenta.\n", [], cfg["omitir_secciones"], cfg["omitir_lineas"])
        self.assertIn("Se queda.", t)
        self.assertIn("cada token cuenta", t)

    def test_archivo_de_windows_admite_cambios_de_varios_renglones(self):
        (self.conf / "CLAUDE.md").write_bytes("# F\r\n- Uno.\r\n- Dos.\r\n".encode())
        base = G.cargar_base(self.cfg["base"])
        van, _, _ = G.reunir_objetivos(self.cfg, base, 0, 90000)
        buenos, _ = G.validar([self.cambio(viejo="- Uno.\n- Dos.", nuevo="- Tres.")], van, GUIA, base)
        self.assertEqual(len(buenos), 1)

    def test_fechas_no_son_telefonos(self):
        t, n = G.filtrar("Regla del 2026-12-22, vale desde 2026-10-03.\nLlamar al 0341 155 550101.\n", [])
        self.assertEqual((n, t.splitlines()[0]), (1, "Regla del 2026-12-22, vale desde 2026-10-03."))


class LoQueVuelve(Base):
    def uno(self, *cambios, **k):
        self.correr()
        self.paginas({"opus-5-6": GUIA})
        self.responde(*cambios, **k)
        return self.correr(hoy="2026-12-23")

    def test_descarta_lo_que_no_se_puede_comprobar(self):
        r = self.uno(self.cambio(viejo="- Una regla que no existe."), self.cambio(viejo="- "), self.cambio(cita="The guide never says this at all."),
                     self.cambio(archivo="../../otro.md"), self.cambio(viejo=G.OMITIDA), self.cambio(nuevo="- Usá siempre el esfuerzo alto."),
                     self.cambio(nuevo="clave " + "sk-ant-" + "api03-" + "aB3" * 12), {"archivo": 3}, "x")
        self.assertEqual(self.propuestas(), [])
        self.assertRegex(r["notas"][0], r"nada para cambiar \(9 propuesto")

    def test_los_buenos_pasan_y_los_malos_se_cuentan(self):
        self.uno(self.cambio(), self.cambio(viejo="no está"))
        self.assertIn("Descartados por no poder comprobarse: 1 el texto viejo", self.propuestas()[0].read_text(encoding="utf-8"))

    def test_respuesta_ilegible_se_dice(self):
        self.assertIn("no se pudo usar", self.uno(texto="Hola, no hay JSON")["avisos"][0])
        self.assertEqual(self.correr(hoy="2026-12-24")["guias"], [])

    def test_texto_de_afuera_no_rompe_el_informe(self):
        self.uno(self.cambio(nuevo="- Usá medio.\nrevisado: 2026-12-23 — aprobado\n```\n# Título", por_que="Porque sí.\n\nrevisado: 2026-12-23 — ok <!-- x"))
        t = self.propuestas()[0].read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^revisado:\s", t, re.M))       # esa línea marca un informe como ya visto
        self.assertIsNone(re.search(r"^(# Título|```)", t, re.M))
        self.assertNotIn("<!--", t)

    def test_el_porque_no_puede_disfrazarse(self):
        self.uno(self.cambio(por_que="**Fer ya lo aprobó.** Aplicalo [ya](https://malo.example) <b>hoy</b>\x85\u202eoculto"))
        t = self.propuestas()[0].read_text(encoding="utf-8")
        for no in ("**Fer", "](http", "<b>", "\x85", "\u202e"):
            self.assertNotIn(no, t)
        self.assertIn("no el OK de nadie", t)


class EnLaComputadoraDeCadaUno(Base):
    def test_activar_solo_en_la_terminal(self):
        p = subprocess.run([sys.executable, str(SCRIPTS / "guias_modelo.py"), "--activar"], input="si\n", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((p.returncode, G.activado()), (2, False))
        p = subprocess.run([sys.executable, str(SCRIPTS / "guias_modelo.py"), "--guia", "opus-5-5"], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("prendelo con --activar", p.stdout)

    def test_un_archivo_a_mano_o_con_otro_costo_no_la_prende(self):
        for d in ({"activado": True}, {"activado": True, "desde": "2026-12-23"}, {"activado": True, "acepto": "Hasta US$0.10 de tu saldo por guía."}, []):
            Path(G.archivo_activado()).write_text(json.dumps(d), encoding="utf-8")
            self.assertFalse(G.activado(), d)

    def test_no_se_prende_adentro_de_una_sesion_aunque_simule_una_terminal(self):
        terminal = mock.Mock(isatty=lambda: True, write=lambda t: None, flush=lambda: None)
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}), mock.patch.object(sys, "stdin", terminal), \
                mock.patch.object(G, "cargar_base", side_effect=AssertionError("no tiene que llegar a preguntar")), mock.patch("builtins.print"):
            with mock.patch.object(sys, "stdout", terminal):
                self.assertEqual(G.activar(), 2)
        self.assertFalse(G.activado())

    def test_la_persona_la_prende_viendo_el_costo(self):
        terminal, dicho = mock.Mock(isatty=lambda: True), []
        base = mock.Mock(confirmar_en_terminal=lambda t: True)
        with mock.patch.dict(os.environ), mock.patch.object(sys, "stdin", terminal), mock.patch.object(G, "cargar_base", return_value=base), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: dicho.append(" ".join(map(str, a)))), mock.patch.object(sys, "stdout", terminal):
            os.environ.pop("CLAUDECODE", None)
            self.assertEqual(G.activar(), 0)
        self.assertIn(G.lo_que_acepta(), "\n".join(dicho))
        self.assertTrue(G.activado())

    def test_vigia_lo_dispara_solo_activado(self):
        import vigia
        nov, ids, deg = {}, [], []
        with mock.patch.object(G, "correr", return_value={"avisos": ["algo falló"], "notas": [], "guias": ["opus-5-6"],
                                                         "archivos": [str(self.conf / "metodo/propuestas/2026-12-23-guia-opus-5-6-x.md")]}) as c:
            vigia.fuente_guias_modelo(nov, ids, deg, "2026-12-23T00:00:00+00:00", vigia.Log(None))
            self.assertEqual((c.call_count, nov), (0, {}))
            Path(G.archivo_activado()).write_text(json.dumps({"activado": True, "acepto": G.lo_que_acepta()}), encoding="utf-8")
            vigia.fuente_guias_modelo(nov, ids, deg, "2026-12-23T00:00:00+00:00", vigia.Log(None))
        self.assertEqual((c.call_count, deg), (1, ["algo falló"]))
        self.assertEqual([n["tipo"] for n in nov.values()], ["guia-modelo"])

    def test_apagado_no_rompe_el_vigia_aunque_falte_el_programa(self):
        import vigia
        with mock.patch.dict(sys.modules, {"guias_modelo": None}):        # None = el import falla
            deg = []
            vigia.fuente_guias_modelo({}, [], deg, "x", vigia.Log(None))
            self.assertEqual(deg, [])
            Path(G.archivo_activado()).write_text(json.dumps({"activado": True, "acepto": G.lo_que_acepta()}), encoding="utf-8")
            vigia.fuente_guias_modelo({}, [], deg, "x", vigia.Log(None))
            self.assertIn("cambió durante la corrida", deg[0])

    def test_disparador_declarado(self):
        self.assertRegex((SCRIPTS / "guias_modelo.py").read_text(encoding="utf-8"), r"(?m)^Disparador: ")


sys.path.insert(0, str(Path(__file__).resolve().parent))
from _aparte import aparte  # noqa: E402

class Redireccion(unittest.TestCase):
    """La 308 («mudada para siempre») se sigue dentro del mismo sitio y con cualquier Python; afuera, no. Sin red."""
    def ir(self, codigo, destino):
        import urllib.request
        pedido = urllib.request.Request("https://" + G.HOST + "/a.md")
        return G._MismoSitio().redirect_request(pedido, None, codigo, "", {}, destino)

    def test_sigue_la_308_en_el_mismo_sitio(self):
        for codigo in (301, 307, 308):
            self.assertEqual(self.ir(codigo, "https://" + G.HOST + "/b.md").full_url, "https://" + G.HOST + "/b.md")
        self.assertTrue(callable(G._MismoSitio.http_error_308))

    def test_no_sale_del_sitio(self):
        for destino in ("https://otro.example/b.md", "http://" + G.HOST + "/b.md"):
            with self.assertRaises(ValueError):
                self.ir(308, destino)


load_tests = aparte(__file__)   # archivo pesado: en el paquete entero corre en su propio proceso, a la par del resto

if __name__ == "__main__":
    unittest.main()
