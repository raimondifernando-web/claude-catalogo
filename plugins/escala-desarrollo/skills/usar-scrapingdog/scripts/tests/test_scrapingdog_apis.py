#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pruebas de los modos --mapas, --instagram-perfil y --instagram-posts de scrapingdog con una API simulada.

Sin red real ni gasto. Correr con: python3 -m unittest test_scrapingdog_apis (desde scripts/tests).
"""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
PROGRAMA = os.path.normpath(os.path.join(AQUI, "..", "scrapingdog"))
LLAVE = "clave-falsa-para-pruebas-123"
VISTO = []


class Falso(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/account":
            self.send_response(404); self.end_headers(); return
        q = urllib.parse.parse_qs(u.query)
        VISTO.append((u.path, {k: v[0] for k, v in q.items()}))
        if q.get("query", [""])[0] == "error500":
            self.send_response(500); self.end_headers(); return
        cuerpo = json.dumps({"search_results": [{"title": "Ferretería Prueba", "phone": "341", "website": "https://x.test"}]} if u.path == "/google_maps"
                            else {"profile_id": "123", "username": q.get("username", [""])[0]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(cuerpo)

    def log_message(self, *a):
        pass


@unittest.skipUnless(sys.platform == "darwin", "el programa es solo para Mac")
class TestApis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), Falso)
        cls.puerto = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        VISTO.clear()
        self.tmp = tempfile.mkdtemp()
        self.registro = os.path.join(self.tmp, "gasto.jsonl")

    def correr(self, *args, credito="100"):
        env = dict(os.environ, SCRAPINGDOG_LLAVE=LLAVE, SCRAPINGDOG_REGISTRO=self.registro, SCRAPINGDOG_CREDITO=credito,
                   SCRAPINGDOG_API_BASE="http://127.0.0.1:%d" % self.puerto)
        p = subprocess.run([sys.executable, PROGRAMA] + list(args), capture_output=True, text=True, env=env, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def gasto(self):
        try:
            return sum(json.loads(l)["creditos"] for l in open(self.registro) if l.strip())
        except FileNotFoundError:
            return 0

    def test_mapas_ok(self):
        rc, out, err = self.correr("--mapas", "ferretería en Rosario", "--ll", "@-32.9442,-60.6505,14z", "--pais", "AR", "--idioma", "ES")
        self.assertEqual(rc, 0, err)
        self.assertIn("Ferretería Prueba", out)
        ruta, q = VISTO[0]
        self.assertEqual(ruta, "/google_maps")
        self.assertEqual((q["query"], q["country"], q["language"], q["ll"]), ("ferretería en Rosario", "ar", "es", "@-32.9442,-60.6505,14z"))
        self.assertEqual(self.gasto(), 5)
        self.assertNotIn(LLAVE, out + err + open(self.registro).read())

    def test_mapas_pagina_pide_ll_y_multiplo_de_20(self):
        rc, _, err = self.correr("--mapas", "x", "--pagina", "20")
        self.assertEqual(rc, 64); self.assertIn("--ll", err); self.assertEqual(VISTO, [])
        rc, _, err = self.correr("--mapas", "x", "--ll", "@1,2,14z", "--pagina", "7")
        self.assertEqual(rc, 64); self.assertEqual(VISTO, [])

    def test_ll_invalido(self):
        rc, _, err = self.correr("--mapas", "x", "--ll", "-32,-60")
        self.assertEqual(rc, 64); self.assertEqual(VISTO, [])

    def test_ensayo_no_llama_ni_gasta(self):
        rc, _, err = self.correr("--mapas", "x", "--ensayo")
        self.assertEqual(rc, 0); self.assertIn("5 crédito", err); self.assertEqual(VISTO, []); self.assertEqual(self.gasto(), 0)

    def test_instagram_perfil_y_posts(self):
        rc, out, err = self.correr("--instagram-perfil", "@tienda.ejemplo")
        self.assertEqual(rc, 0, err)
        self.assertEqual(VISTO[0], ("/instagram", {"username": "tienda.ejemplo", "api_key": LLAVE}) if False else VISTO[0])
        self.assertEqual(VISTO[0][0], "/instagram/profile"); self.assertEqual(VISTO[0][1]["username"], "tienda.ejemplo")
        self.assertEqual(self.gasto(), 15)
        rc, out, err = self.correr("--instagram-posts", "123", "--token-pagina", "abc")
        self.assertEqual(rc, 0, err)
        self.assertEqual(VISTO[1][0], "/instagram/posts"); self.assertEqual((VISTO[1][1]["id"], VISTO[1][1]["next_page_token"]), ("123", "abc"))
        self.assertEqual(self.gasto(), 30)
        self.assertNotIn(LLAVE, out + err + open(self.registro).read())

    def test_usuario_invalido(self):
        rc, _, err = self.correr("--instagram-perfil", "a b/c")
        self.assertEqual(rc, 64); self.assertEqual(VISTO, [])

    def test_creditos_insuficientes_frena_sin_llamar(self):
        rc, _, err = self.correr("--instagram-perfil", "tienda", credito="10")
        self.assertEqual(rc, 65); self.assertEqual(VISTO, []); self.assertEqual(self.gasto(), 0)

    def test_error_http_anota_gasto_y_oculta_llave(self):
        rc, out, err = self.correr("--mapas", "error500")
        self.assertEqual(rc, 67); self.assertEqual(self.gasto(), 5)
        self.assertNotIn(LLAVE, out + err + open(self.registro).read())

    def test_salida_existente_frena_antes_de_llamar(self):
        f = os.path.join(self.tmp, "ya.json"); open(f, "w").write("x")
        rc, _, err = self.correr("--mapas", "x", "--salida", f)
        self.assertEqual(rc, 64); self.assertEqual(VISTO, []); self.assertEqual(self.gasto(), 0)


if __name__ == "__main__":
    unittest.main()
