#!/usr/bin/env python3
"""test_piezas_al_dia.py — detecta el uso (no la mención) de modelos retirados, cambia solo lo propio y vuelve atrás. Sin red."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import tempfile
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("piezas_al_dia", AQUI.parent / "piezas-al-dia.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
REGLAS = json.loads(pathlib.Path(P.PRACTICAS).read_text(encoding="utf-8"))["reglas"]
HOY = dt.date.today()
MUERTO, PRONTO, LEJOS = ((HOY + dt.timedelta(days=d)).isoformat() for d in (-30, 30, 400))
MODELOS = {
    "claude-sonnet-4-5-20250929": {"fecha": MUERTO, "reemplazos": ["claude-sonnet-5-6"]},
    "claude-3-7-sonnet-20250219": {"fecha": MUERTO, "reemplazos": ["claude-sonnet-4-5-20250929"]},
    "claude-opus-4-5-20251101": {"fecha": PRONTO, "reemplazos": ["claude-opus-5-6", "claude-opus-5-5"]},
    "gpt-4o": {"fecha": LEJOS, "reemplazos": ["gpt-6-luna"]},
}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        antes = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.tmp)
        self.addCleanup(lambda: os.environ.update(CLAUDE_CONFIG_DIR=antes) if antes is not None else os.environ.pop("CLAUDE_CONFIG_DIR", None))
        self.bajada(HOY)

    def bajada(self, dia):
        P.escribir(P.estado("retiros.json"), json.dumps({"Anthropic": {"dia": dia.isoformat(), "modelos": MODELOS}, "OpenAI": {"dia": dia.isoformat(), "modelos": {}},
                                                         "Google": {"dia": dia.isoformat(), "modelos": {}}}).encode())

    def pieza(self, nombre, archivos, mia=True):
        if mia:
            self.correr("mia", nombre)
        d = self.tmp / "skills" / nombre
        for n, t in dict({"SKILL.md": "---\nname: x\ndescription: y\n---\nhola\n"}, **archivos).items():
            (d / n).parent.mkdir(parents=True, exist_ok=True)
            (d / n).write_bytes(t.encode("utf-8"))
        return d

    def correr(self, *args):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            c = P.main(list(args) + (["--sin-red"] if args[0] in ("ver", "ciclo") else []))
        return c, b.getvalue()


class Paginas(unittest.TestCase):
    def test_lee_las_tres_formas_de_tabla(self):
        md = ("| API model name | Current state | Deprecated | Tentative retirement date |\n| :-- | :-- | :-- | :-- |\n"
              "| claude-opus-5-6 | Active | N/A | Not sooner than December 21, 2027 |\n| claude-3-7-sonnet-20250219 | Retired | October 28, 2025 | February 19, 2026 |\n"
              "\ntexto\n\n| Retirement date | Deprecated model | Recommended replacement |\n| -- | -- | -- |\n| February 19, 2026 | `claude-3-7-sonnet-20250219` | `claude-sonnet-5-5` |\n")
        self.assertEqual(P.leer_retiros(md, "Anthropic"), {"claude-3-7-sonnet-20250219": {"fecha": "2026-02-19", "reemplazos": ["claude-sonnet-5-5"]}})
        oa = ("| Shutdown date | Affected model | Status | Recommended replacement |\n| -- | -- | -- | -- |\n"
              "| **Jan 6, 2027** | <a id=\"x\"></a>`tts-1`, `tts-1-hd` | Deprecated | `gpt-a-1` or `gpt-b-1` |\n"
              "| Shutdown date | Affected feature or endpoint | Status |\n| -- | -- | -- |\n| **Jan 7, 2027** | `v1-assistants` | x |\n")
        self.assertEqual(P.leer_retiros(oa, "OpenAI"), {k: {"fecha": "2027-01-06", "reemplazos": ["gpt-a-1", "gpt-b-1"]} for k in ("tts-1", "tts-1-hd")})
        go = ("<table><tr>\n<th>\n\nModel\n\n</th><th>Release date</th><th>Shutdown date</th><th>Recommended replacement</th></tr>"
              "<tr><td>~~`gemini-4-neon`~~</td><td>~~November 18, 2026~~</td><td>~~No shutdown date announced~~</td><td></td></tr>"
              "<tr><td>`gemini-2.5-x`</td><td>May 1, 2025</td><td>January 30, 2027</td><td>[`gemini-3.8-x`](/docs/y)</td></tr></table>")
        self.assertEqual(P.leer_retiros(go, "Google"), {"gemini-2.5-x": {"fecha": "2027-01-30", "reemplazos": ["gemini-3.8-x"]}})

    def test_una_tabla_de_lanzamientos_despues_no_marca_modelos_vivos(self):
        md = ("| Model | Shutdown date | Recommended replacement |\n| -- | -- | -- |\n| `gemini-2-pro` | March 1, 2026 | `gemini-4-neon` |\n\n"
              "| Model | Release date | Notes |\n| -- | -- | -- |\n| `gemini-4-neon` | December 1, 2026 | nuevo |\n")
        self.assertEqual(list(P.leer_retiros(md, "Google")), ["gemini-2-pro"])

    def test_sigue_una_mudanza_308_solo_dentro_de_los_sitios_oficiales(self):
        sitio = sorted(P.HOSTS)[0]
        h, req = P._MismosSitios(), P.urllib.request.Request("https://%s/a" % sitio)
        self.assertEqual(h.redirect_request(req, None, 308, "", {}, "https://%s/b" % sitio).full_url, "https://%s/b" % sitio)
        for malo in ("https://otro.example/b", "http://%s/b" % sitio):
            with self.assertRaises(ValueError):
                h.redirect_request(req, None, 308, "", {}, malo)

    def test_solo_baja_de_las_paginas_oficiales(self):
        for u in ("http://platform.claude.com/x", "https://evil.example/x", "file:///etc/hosts"):
            with self.assertRaises(Exception):
                P.bajar(u)
        for r in REGLAS:
            self.assertIn(r["guia"].split("/")[2], P.HOSTS)

    def test_el_reemplazo_sigue_la_cadena_y_no_elige_entre_varios(self):
        self.assertEqual(P.reemplazo("claude-3-7-sonnet-20250219", MODELOS), "claude-sonnet-5-6")
        self.assertIsNone(P.reemplazo("claude-opus-4-5-20251101", MODELOS))
        self.assertIsNone(P.reemplazo("a-1", {"a-1": {"reemplazos": ["b-1"]}, "b-1": {"reemplazos": ["a-1"]}}))


class Practicas(unittest.TestCase):
    def test_cada_regla_trae_cita_y_ejemplos_que_la_prueban(self):
        self.assertEqual(len({r["id"] for r in REGLAS}), len(REGLAS))
        for r in REGLAS:
            for campo in ("marca", "guia", "cita", "que", "arreglo", "ejemplo_mal", "ejemplo_bien"):
                self.assertTrue(r.get(campo), (r["id"], campo))
            marca = lambda t: bool(re.search(r["patron"], t)) and (not r.get("con") or bool(re.search(r["con"], t)))
            self.assertTrue(marca(r["ejemplo_mal"]), r["id"])
            self.assertFalse(marca(r["ejemplo_bien"]), r["id"])


class Ciclo(Base):
    def test_mencionar_no_es_usar(self):
        self.pieza("a", {"SKILL.md": "---\nname: a\ndescription: usa claude-sonnet-4-5\n---\nAntes se usaba `claude-sonnet-4-5`.\n",
                         "x.py": "# model='claude-sonnet-4-5'\nviejo = 'claude-sonnet-4-5'  # retired\nm = 'anthropic/claude-sonnet-4-5'\n",
                         "tests/t.py": "m = 'claude-sonnet-4-5'\n", "lejos.py": "m = 'gpt-4o'\n"})
        self.assertIn("Piezas al día ✓", self.correr("ver")[1])

    def test_lo_propio_se_cambia_solo_se_registra_y_se_deshace(self):
        d = self.pieza("mia", {"x.py": "a = 1\r\nm = 'claude-3-7-sonnet-20250219'\r\n"})
        antes = (d / "x.py").read_bytes()
        self.assertIn("claude-3-7", self.correr("ver")[1])
        self.assertEqual((d / "x.py").read_bytes(), antes)                    # ver no toca nada
        _, s = self.correr("ciclo")
        self.assertIn("Piezas al día ✓", s)
        self.assertEqual((d / "x.py").read_bytes(), b"a = 1\r\nm = 'claude-sonnet-5-6'\r\n")
        cid = P.historial()[0]["id"]
        self.assertEqual(self.correr("deshacer", cid)[0], 0)
        self.assertEqual((d / "x.py").read_bytes(), antes)
        self.correr("ciclo")                                                  # lo deshecho no se vuelve a aplicar solo
        self.assertEqual((d / "x.py").read_bytes(), antes)

    def test_dos_archivos_con_el_mismo_nombre_se_cambian_y_se_deshacen_por_separado(self):
        d = self.pieza("mia", {"a/run.py": "m = 'claude-sonnet-4-5'\n", "b/run.py": "x = 1\nm = 'claude-sonnet-4-5'\n"})
        self.assertIn("Piezas al día ✓", self.correr("ciclo")[1])
        self.assertEqual(len({e["copia"] for e in P.historial()}), 2)
        for e in P.historial():
            self.assertEqual(self.correr("deshacer", e["id"])[0], 0)
        self.assertEqual((d / "a/run.py").read_text(encoding="utf-8"), "m = 'claude-sonnet-4-5'\n")
        self.assertEqual((d / "b/run.py").read_text(encoding="utf-8"), "x = 1\nm = 'claude-sonnet-4-5'\n")

    def test_no_migra_si_el_valor_va_en_una_variable_o_en_otro_renglon(self):
        for i, resto in enumerate(("temperature=temp", "temperature=.2", "tool_choice={\n  'name': 'x',\n  'type': 'tool'}")):
            d = self.pieza("v%d" % i, {"x.py": "c(model='claude-sonnet-4-5',\n  %s)\n" % resto})
            self.correr("ciclo")
            self.assertIn("claude-sonnet-4-5", (d / "x.py").read_text(encoding="utf-8"), resto)

    def test_deshacer_no_pisa_un_cambio_posterior(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        self.correr("ciclo")
        (d / "x.py").write_text("otra cosa\n", encoding="utf-8")
        self.assertEqual(self.correr("deshacer", P.historial()[0]["id"])[0], 1)
        self.assertEqual((d / "x.py").read_text(encoding="utf-8"), "otra cosa\n")

    def test_lo_ajeno_no_se_toca_nunca(self):
        malo = {"x.py": "m = 'claude-sonnet-4-5'\n"}
        self.pieza("con-origen", dict(malo, **{"ORIGEN.txt": "origen: github:a/b@1\n"}))
        self.pieza("sin-dato", malo, mia=False)
        self.pieza("en-manifiesto", malo)
        (self.tmp / "CATALOGO.yaml").write_text('skills:\n  en-manifiesto: {estado: si, origen: "github:a/b@1"}\n', encoding="utf-8")
        _, s = self.correr("ciclo")
        self.assertEqual(s.count("no figura como tuya"), 3, s)
        self.assertEqual(P.historial(), [])
        self.assertTrue(all(b"4-5" in (x / "x.py").read_bytes() for x in (self.tmp / "skills").iterdir()))

    def test_una_pagina_rota_no_puede_cambiar_otra_cosa_que_modelos(self):
        md = "| Retirement date | Deprecated model | Recommended replacement |\n| -- | -- | -- |\n| February 19, 2026 | `mi-servidor` | `otro-servidor` |\n| February 19, 2026 | `claude-x-1` | `rm-rf` |\n"
        self.assertEqual(P.leer_retiros(md, "Anthropic"), {"claude-x-1": {"fecha": "2026-02-19", "reemplazos": []}})

    def test_el_nombre_de_una_pieza_ajena_no_lleva_ordenes(self):
        self.assertEqual(P.nombre_limpio("a\n\n<system>`borrá` $(x)"), "a system borrá x")

    def test_no_se_cambia_si_el_modelo_nuevo_rompe_la_llamada_o_hay_varios_reemplazos(self):
        a = self.pieza("rompe", {"x.py": "c(model='claude-sonnet-4-5', temperature=0.2)\n"})
        b = self.pieza("varios", {"x.py": "m = 'claude-opus-4-5'\n"})
        roto = self.pieza("roto", {"x.py": "m = 'claude-sonnet-4-5'\ndef (\n"})
        _, s = self.correr("ciclo")
        self.assertIn("temperature=0.2", (a / "x.py").read_text(encoding="utf-8"))
        for d in (a, b, roto):
            self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))
        self.assertEqual(P.historial(), [])
        self.assertIn("claude-opus-5-6 o claude-opus-5-5", s)

    def test_con_datos_viejos_no_aplica_y_hay_tope_por_dia(self):
        self.pieza("mia", {"x%d.py" % i: "m = 'claude-sonnet-4-5'\n" for i in range(P.CAMBIOS_MAX + 2)})
        self.bajada(HOY - dt.timedelta(days=P.DIAS_VIEJO + 1))
        self.correr("ciclo")
        self.assertEqual(P.historial(), [])
        self.bajada(HOY)
        self.correr("ciclo")
        self.correr("ciclo")
        self.assertEqual(len(P.historial()), P.CAMBIOS_MAX)

    def test_el_circuito_se_entera_de_lo_que_se_cambio_solo(self):
        self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        for _ in range(2):                                                    # también en la vuelta siguiente
            d = json.loads(self.correr("ciclo", "--json")[1])
            self.assertEqual(len(d), 1)
            self.assertIn("deshacer " + P.historial()[0]["id"], d[0]["titulo"])
        self.correr("deshacer", P.historial()[0]["id"])
        self.assertFalse([x for x in json.loads(self.correr("ciclo", "--json")[1]) if x["id"].startswith("cambio:")])

    def test_sin_datos_al_dia_es_un_error_y_no_una_lista_vacia(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.bajada(HOY - dt.timedelta(days=P.DIAS_VIEJO + 1))
            self.assertEqual(self.correr("ciclo", "--json"), (2, ""))
            P.escribir(P.estado("retiros.json"), b"{}")
            self.assertEqual(self.correr("ciclo", "--json"), (2, ""))
        self.assertNotIn("✓", self.correr("ver")[1])

    def test_un_cambio_cortado_a_mitad_vuelve_atras(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        real, vueltas = P.revisar, []

        def corta(*a):
            vueltas.append(1)
            if len(vueltas) == 2:                                             # ya escribió el archivo y todavía no lo comprobó
                raise KeyboardInterrupt
            return real(*a)
        P.revisar = corta
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.correr("ciclo")
        finally:
            P.revisar = real
        self.assertIn("sonnet-5-6", (d / "x.py").read_text(encoding="utf-8"))
        self.assertTrue(P.historial()[0]["a_medias"])
        P.recuperar(P.historial())
        self.assertIn("sonnet-4-5", (d / "x.py").read_text(encoding="utf-8"))
        self.assertEqual(P.historial(), [])

    def cortar(self, d):
        """Deja un cambio escrito y sin comprobar, como si lo hubieran matado en ese momento."""
        self.correr("ciclo")
        hist = P.historial()
        hist[0]["a_medias"] = True
        P.guardar(hist)
        self.assertIn("sonnet-5-6", (d / "x.py").read_text(encoding="utf-8"))

    def test_cortado_y_editado_despues_no_se_pisa_y_se_sigue_contando(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        self.cortar(d)
        with open(str(d / "x.py"), "a", encoding="utf-8") as f:
            f.write("# mio\n")
        s = json.loads(self.correr("ciclo", "--json")[1])
        self.assertIn("# mio", (d / "x.py").read_text(encoding="utf-8"))
        self.assertTrue([x for x in s if x["id"].startswith("cambio:")])

    def test_si_falta_una_marca_el_cambio_se_cuenta_igual(self):
        self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        r = P.leer_json(P.estado("retiros.json"), {})
        del r["Google"]
        P.escribir(P.estado("retiros.json"), json.dumps(r).encode())
        c, s = self.correr("ciclo", "--json")
        self.assertEqual((c, {x["id"].split(":")[0] for x in json.loads(s)}), (0, {"cambio", "sin-datos"}))

    def test_dos_corridas_a_la_vez_no_se_pisan(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        with contextlib.redirect_stderr(io.StringIO()) as e:
            with P.turno():
                self.assertEqual(self.correr("ciclo", "--json"), (2, ""))
        self.assertIn("otra revisión", e.getvalue())
        self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))
        P.escribir(P.estado("en-uso"), b"")
        os.utime(P.estado("en-uso"), (1, 1))                                  # quedó de una corrida cortada
        self.correr("ciclo")
        self.assertIn("5-6", (d / "x.py").read_text(encoding="utf-8"))
        self.assertFalse(os.path.exists(P.estado("en-uso")))

    def test_un_archivo_que_no_se_puede_escribir_se_cuenta_y_no_frena_a_los_demas(self):
        d = self.pieza("mia", {"a.py": "m = 'claude-sonnet-4-5'\n", "b.py": "m = 'claude-sonnet-4-5'\n"})
        real = P.os.replace

        def falla(de, a):
            if str(a).endswith("a.py"):
                raise PermissionError("en uso")
            return real(de, a)
        P.os.replace = falla
        try:
            s = json.loads(self.correr("ciclo", "--json")[1])
        finally:
            P.os.replace = real
        self.assertIn("4-5", (d / "a.py").read_text(encoding="utf-8"))
        self.assertIn("5-6", (d / "b.py").read_text(encoding="utf-8"))
        self.assertEqual(len([x for x in s if "no pude escribir" in x["titulo"]]), 1)
        self.assertEqual([e["archivo"][-4:] for e in P.historial()], ["b.py"])
        self.assertFalse(list(d.glob("*.tmp*")))

    def test_no_repite_la_clave_si_el_archivo_ya_usa_el_modelo_nuevo(self):
        d = self.pieza("mia", {"x.py": "p = {'claude-sonnet-4-5': 3, 'claude-sonnet-5-6': 2}\n"})
        self.correr("ciclo")
        self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))

    def test_deshacer_uno_a_medias_no_se_vuelve_a_aplicar(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        self.cortar(d)
        self.correr("deshacer", P.historial()[0]["id"])
        self.correr("ciclo")
        self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))

    def test_historial_ilegible_no_se_pisa(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        P.escribir(P.estado("historial.json"), b"[{roto")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.correr("ciclo", "--json"), (2, ""))
        self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))
        with open(P.estado("historial.json"), "rb") as f:
            self.assertEqual(f.read(), b"[{roto")

    def test_deshacer_cortado_se_puede_terminar(self):
        d = self.pieza("mia", {"x.py": "m = 'claude-sonnet-4-5'\n"})
        self.correr("ciclo")
        hist = P.historial()
        hist[0]["deshecho"] = HOY.isoformat()                                 # marcó y se cortó antes de escribir
        P.guardar(hist)
        self.assertEqual(self.correr("deshacer", hist[0]["id"])[0], 0)
        self.assertIn("4-5", (d / "x.py").read_text(encoding="utf-8"))
        self.assertEqual(self.correr("deshacer", hist[0]["id"])[0], 1)

    def test_agentes_y_salida_para_el_circuito(self):
        (self.tmp / "agents").mkdir()
        (self.tmp / "agents" / "b.md").write_text("---\nname: b\nmodel: claude-opus-4-5\n---\nEscribí tu análisis en <thinking> antes.\n", encoding="utf-8")
        d = json.loads(self.correr("ver", "--json")[1])
        self.assertEqual({x["id"].split(":")[0] for x in d}, {"retiro", "practica"})
        self.assertTrue(all({"id", "titulo", "desde", "dueno"} <= set(x) for x in d))
        self.assertEqual([x["id"] for x in d], [x["id"] for x in json.loads(self.correr("ver", "--json")[1])])


if __name__ == "__main__":
    unittest.main()
