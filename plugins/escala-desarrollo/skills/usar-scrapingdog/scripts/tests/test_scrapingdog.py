#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pruebas unitarias para el programa scrapingdog con API y llavero simulados.

No realiza llamadas a la red real ni genera gasto.
Correr con: python3 -m unittest test_scrapingdog (desde esta carpeta).
"""

import http.server
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRAPINGDOG = os.path.normpath(os.path.join(AQUI, "..", "scrapingdog"))


class FalsoServidorScrapingdog(http.server.BaseHTTPRequestHandler):
    """Servidor HTTP falso que simula el endpoint /scrape de Scrapingdog."""
    modo = "ok"          # "ok", "error500", "grande"
    pedidos = []         # lista de rutas recibidas
    ultimo_pedido = None # última ruta recibida

    def log_message(self, format, *args):
        # Silenciar mensajes de log del servidor durante las pruebas
        pass

    def do_GET(self):
        if self.path.startswith("/account"):   # sin lectura de saldo: rige el tope local del mes
            self.send_response(404)
            self.end_headers()
            return
        FalsoServidorScrapingdog.pedidos.append(self.path)
        FalsoServidorScrapingdog.ultimo_pedido = self.path

        if FalsoServidorScrapingdog.modo == "error500":
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Error interno de Scrapingdog")
            return

        if FalsoServidorScrapingdog.modo == "grande":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            # Respuesta grande (> 20 KB) para superar límites chicos de --max-bytes
            self.wfile.write(b"<html><body>" + (b"A" * 25000) + b"</body></html>")
            return

        # Modo ok normal
        html = "<html><head><title>Prueba</title></head><body><h1>Hola mundo</h1></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))


@unittest.skipUnless(sys.platform == "darwin", "el programa es solo para Mac")
class TestScrapingdog(unittest.TestCase):
    srv = None
    puerto = None

    @classmethod
    def setUpClass(cls):
        # Asegurar permisos de ejecución en scrapingdog si fuera necesario
        if os.path.exists(SCRAPINGDOG) and not os.access(SCRAPINGDOG, os.X_OK):
            try:
                os.chmod(SCRAPINGDOG, 0o755)
            except OSError:
                pass
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), FalsoServidorScrapingdog)
        cls.puerto = cls.srv.server_address[1]
        t = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        t.start()

    @classmethod
    def tearDownClass(cls):
        if cls.srv:
            cls.srv.shutdown()
            cls.srv.server_close()

    def setUp(self):
        FalsoServidorScrapingdog.modo = "ok"
        FalsoServidorScrapingdog.pedidos = []
        FalsoServidorScrapingdog.ultimo_pedido = None

        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp = self.tmp_dir.name
        self.ruta_registro = os.path.join(self.tmp, "gasto.jsonl")
        self.url_base = f"http://127.0.0.1:{self.puerto}/scrape"
        self.llave_prueba = "clave-secreta-prueba-scrapingdog-12345"

    def tearDown(self):
        try:
            self.tmp_dir.cleanup()
        except OSError:
            pass

    def env(self, **kwargs):
        e = os.environ.copy()
        e["SCRAPINGDOG_URL_BASE"] = self.url_base
        e["SCRAPINGDOG_REGISTRO"] = self.ruta_registro
        e["SCRAPINGDOG_LLAVE"] = self.llave_prueba
        e.update(kwargs)
        return e

    def ejecutar(self, *args, env=None):
        if env is None:
            env = self.env()
        p = subprocess.run(
            [sys.executable, SCRAPINGDOG, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env
        )
        return p.returncode, p.stdout, p.stderr

    def leer_registros(self):
        if not os.path.exists(self.ruta_registro):
            return []
        regs = []
        with open(self.ruta_registro, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea:
                    regs.append(json.loads(linea))
        return regs

    # ------------------------------------------------------------------ Casos de prueba
    def test_ok_simple(self):
        """Llamada simple exitosa (1 crédito): imprime HTML en stdout y anota gasto."""
        url_objetivo = "https://ejemplo.com/pagina"
        rc, out, err = self.ejecutar(url_objetivo)
        self.assertEqual(rc, 0, f"Fallo con error: {err}")
        self.assertIn("<h1>Hola mundo</h1>", out)
        self.assertIn("Estado HTTP 200 · costo 1 crédito(s)", err)
        self.assertIn("listo ✓", err)

        # Verificar parámetros recibidos por la API
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 1)
        parsed = urllib.parse.urlsplit(FalsoServidorScrapingdog.ultimo_pedido)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        self.assertEqual(params.get("api_key"), self.llave_prueba)
        self.assertEqual(params.get("url"), url_objetivo)
        self.assertEqual(params.get("dynamic"), "false")

        # Verificar registro local de gasto y permisos 600
        regs = self.leer_registros()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["creditos"], 1)
        self.assertEqual(regs[0]["estado_http"], 200)
        self.assertEqual(regs[0]["url"], url_objetivo)

        st = os.stat(self.ruta_registro)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)

    def test_ok_dinamico(self):
        """Llamada dinámica exitosa con --dinamico (5 créditos)."""
        url_objetivo = "https://ejemplo.com/dinamico"
        rc, out, err = self.ejecutar(url_objetivo, "--dinamico")
        self.assertEqual(rc, 0, f"Fallo con error: {err}")
        self.assertIn("<h1>Hola mundo</h1>", out)
        self.assertIn("costo 5 crédito(s)", err)
        self.assertIn("listo ✓", err)

        parsed = urllib.parse.urlsplit(FalsoServidorScrapingdog.ultimo_pedido)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        self.assertEqual(params.get("dynamic"), "true")

        regs = self.leer_registros()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["creditos"], 5)
        self.assertEqual(regs[0]["estado_http"], 200)

    def test_ensayo_sin_llamar(self):
        """--ensayo muestra qué haría y cuánto costaría, sin llamar ni leer la llave."""
        url_objetivo = "https://ejemplo.com/ensayo"
        # Desactivamos la llave y apuntamos security a comando fallido para verificar que no la lee
        e = self.env(SCRAPINGDOG_SECURITY_BIN="/usr/bin/false")
        e.pop("SCRAPINGDOG_LLAVE", None)

        rc, out, err = self.ejecutar(url_objetivo, "--ensayo", env=e)
        self.assertEqual(rc, 0, f"Fallo con error: {err}")
        self.assertEqual(out, "")  # stdout limpio
        self.assertIn("Ensayo: scraping simple de «https://ejemplo.com/ensayo»", err)
        self.assertIn("Costo estimado: 1 crédito(s)", err)
        self.assertIn("Ensayo: no se llamó a la API ni se leyó la llave. listo ✓", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)
        self.assertFalse(os.path.exists(self.ruta_registro))

    def test_falta_de_llave_66(self):
        """Falta de llave en el llavero sale con código 66 y explica cómo guardarla."""
        url_objetivo = "https://ejemplo.com/art"
        sec_falso = os.path.join(self.tmp, "sec_falso")
        with open(sec_falso, "w") as f:
            f.write("#!/bin/sh\nexit 44\n")
        os.chmod(sec_falso, 0o755)

        e = self.env(SCRAPINGDOG_SECURITY_BIN=sec_falso)
        e.pop("SCRAPINGDOG_LLAVE", None)

        rc, out, err = self.ejecutar(url_objetivo, env=e)
        self.assertEqual(rc, 66)
        self.assertIn("Falta:", err)
        self.assertIn("security add-generic-password -s local.claude.scrapingdog -a api -U -w", err)
        self.assertNotIn(".claude/scripts", err)
        self.assertIn("✗", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)

    def test_creditos_insuficientes_65(self):
        """Créditos restantes insuficientes frenan con código 65 antes de llamar."""
        url_objetivo = "https://ejemplo.com/art"
        # Con plan de 4 créditos, pedido dinámico cuesta 5
        e = self.env(SCRAPINGDOG_CREDITO="4")
        rc, out, err = self.ejecutar(url_objetivo, "--dinamico", env=e)
        self.assertEqual(rc, 65)
        self.assertIn("Falta: créditos insuficientes", err)
        self.assertIn("✗", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)

        # Con registro acumulado agotado
        with open(self.ruta_registro, "w", encoding="utf-8") as f:
            f.write(json.dumps({"fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "url": "https://ejemplo.com", "creditos": 100, "estado_http": 200}) + "\n")
        rc, out, err = self.ejecutar(url_objetivo, env=self.env())
        self.assertEqual(rc, 65)
        self.assertIn("Falta: créditos insuficientes", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)

    def test_salida_existente_frena_sin_llamar(self):
        """Si --salida ya existe, frena con código 64 sin llamar ni gastar."""
        url_objetivo = "https://ejemplo.com/art"
        archivo_salida = os.path.join(self.tmp, "ya_existe.html")
        with open(archivo_salida, "w", encoding="utf-8") as f:
            f.write("contenido original intacto")

        rc, out, err = self.ejecutar(url_objetivo, "--salida", archivo_salida)
        self.assertEqual(rc, 64)
        self.assertIn("Falta: --salida", err)
        self.assertIn("ya existe y no se sobrescribe", err)
        self.assertIn("no se llamó a la API, no se gastó nada", err)
        self.assertIn("✗", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)

        with open(archivo_salida, "r", encoding="utf-8") as f:
            self.assertEqual(f.read(), "contenido original intacto")
        self.assertFalse(os.path.exists(self.ruta_registro))

    def test_url_privada_rechazada(self):
        """URLs privadas, locales, sin punto o con credenciales se rechazan con código 64."""
        urls_prohibidas = [
            "http://localhost/secreto",
            "http://localhost:8080/test",
            "http://127.0.0.1/admin",
            "http://127.0.1.1:3000/",
            "http://10.0.0.1/",
            "http://10.1.2.3:8080/privado",
            "http://172.16.0.1/",
            "http://172.25.1.1/datos",
            "http://172.31.255.254/",
            "http://192.168.0.1/router",
            "http://192.168.1.100:80/",
            "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/",
            "http://[::1]:8080/test",
            "http://servidorlocal/pagina",
            "http://intranet/",
            "http://admin:secreto@ejemplo.com/ruta",
            "http://usuario@ejemplo.com/ruta",
            "ftp://ejemplo.com/archivo.txt",
        ]
        for url in urls_prohibidas:
            with self.subTest(url=url):
                rc, out, err = self.ejecutar(url)
                self.assertEqual(rc, 64, f"Se esperaba rc=64 para {url}, se obtuvo {rc}. Err: {err}")
                self.assertIn("Falta:", err)
                self.assertIn("✗", err)
        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 0)
        self.assertFalse(os.path.exists(self.ruta_registro))

    def test_la_llave_nunca_aparece(self):
        """La llave jamás aparece en stdout, stderr ni en el archivo de registro."""
        llave_secreta = "LLAVE_SUPER_SECRETA_XYZ_98765"
        e = self.env(SCRAPINGDOG_LLAVE=llave_secreta)

        # 1. Petición exitosa
        rc, out, err = self.ejecutar("https://ejemplo.com/ok", env=e)
        self.assertEqual(rc, 0)
        self.assertNotIn(llave_secreta, out)
        self.assertNotIn(llave_secreta, err)
        with open(self.ruta_registro, "r", encoding="utf-8") as f:
            self.assertNotIn(llave_secreta, f.read())

        # 2. Petición con error HTTP 500
        FalsoServidorScrapingdog.modo = "error500"
        rc, out, err = self.ejecutar("https://ejemplo.com/falla", env=e)
        self.assertEqual(rc, 67)
        self.assertNotIn(llave_secreta, out)
        self.assertNotIn(llave_secreta, err)
        with open(self.ruta_registro, "r", encoding="utf-8") as f:
            self.assertNotIn(llave_secreta, f.read())

        # 3. Salida en archivo
        FalsoServidorScrapingdog.modo = "ok"
        salida_archivo = os.path.join(self.tmp, "salida_segura.html")
        rc, out, err = self.ejecutar("https://ejemplo.com/archivo", "--salida", salida_archivo, env=e)
        self.assertEqual(rc, 0)
        with open(salida_archivo, "r", encoding="utf-8") as f:
            self.assertNotIn(llave_secreta, f.read())

    def test_estado_http_500(self):
        """Respuesta HTTP 500 sale con código 67, avisa y anota el costo por prudencia."""
        FalsoServidorScrapingdog.modo = "error500"
        url_objetivo = "https://ejemplo.com/falla500"

        rc, out, err = self.ejecutar(url_objetivo)
        self.assertEqual(rc, 67)
        self.assertIn("Aviso: el servidor devolvió HTTP 500", err)
        self.assertIn("Falta: la API devolvió HTTP 500", err)
        self.assertIn("✗", err)

        regs = self.leer_registros()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["creditos"], 1)
        self.assertEqual(regs[0]["estado_http"], 500)
        self.assertEqual(regs[0]["url"], url_objetivo)

    def test_respuesta_que_pasa_de_max_bytes(self):
        """Si la respuesta supera --max-bytes, frena con código 67 y anota por prudencia."""
        FalsoServidorScrapingdog.modo = "grande"  # Devuelve > 25000 bytes
        url_objetivo = "https://ejemplo.com/gigante"

        rc, out, err = self.ejecutar(url_objetivo, "--max-bytes", "1000")
        self.assertEqual(rc, 67)
        self.assertIn("Aviso: la respuesta superó el máximo de 1000 bytes", err)
        self.assertIn("Falta: la respuesta superó el máximo permitido de 1000 bytes", err)
        self.assertIn("✗", err)

        regs = self.leer_registros()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["creditos"], 1)

    def test_salida_a_archivo_ok(self):
        """--salida escribe el archivo con permisos 600 y stdout queda limpio."""
        url_objetivo = "https://ejemplo.com/a_archivo"
        salida = os.path.join(self.tmp, "subcarpeta", "resultado.html")

        rc, out, err = self.ejecutar(url_objetivo, "--salida", salida)
        self.assertEqual(rc, 0, f"Error: {err}")
        self.assertEqual(out, "")  # stdout limpio
        self.assertIn("salida: " + salida, err)
        self.assertIn("listo ✓", err)

        self.assertTrue(os.path.exists(salida))
        with open(salida, "r", encoding="utf-8") as f:
            contenido = f.read()
        self.assertIn("<h1>Hola mundo</h1>", contenido)
        st = os.stat(salida)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)

    def test_estado(self):
        """--estado muestra créditos gastados, restantes y último uso."""
        rc, out, err = self.ejecutar("--estado")
        self.assertEqual(rc, 0)
        self.assertIn("hoy 0 · este mes 0 · desde que hay registro 0 créditos", err)
        self.assertIn("no sé cuánto queda", err)
        self.assertIn("Último uso: (ninguno)", err)
        self.assertIn("listo ✓", err)

        rc1, _, _ = self.ejecutar("https://ejemplo.com/articulo")
        self.assertEqual(rc1, 0)

        rc, out, err = self.ejecutar("--estado")
        self.assertEqual(rc, 0)
        self.assertIn("hoy 1 · este mes 1 · desde que hay registro 1 créditos", err)
        self.assertIn("quedan 99", err)
        self.assertIn("https://ejemplo.com/articulo · 1 crédito(s) · HTTP 200", err)
        self.assertIn("listo ✓", err)

    def test_probar(self):
        """--probar realiza una sola llamada barata de 1 crédito a una página de prueba."""
        rc, out, err = self.ejecutar("--probar")
        self.assertEqual(rc, 0, f"Error: {err}")
        self.assertIn("Estado HTTP 200 · prueba exitosa · costo 1 crédito", err)
        self.assertIn("listo ✓", err)

        self.assertEqual(len(FalsoServidorScrapingdog.pedidos), 1)
        parsed = urllib.parse.urlsplit(FalsoServidorScrapingdog.ultimo_pedido)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        self.assertEqual(params.get("url"), "https://example.com")
        self.assertEqual(params.get("dynamic"), "false")

        regs = self.leer_registros()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["creditos"], 1)

    def test_help_aviso_datos_privados(self):
        """--help advierte no mandar URLs con datos privados ni de clientes."""
        rc, out, err = self.ejecutar("--help")
        self.assertEqual(rc, 0)
        self.assertIn("no mandes URLs con datos privados ni de clientes", re.sub(r"\s+", " ", out + err))

    def test_disparador_y_shebang(self):
        """Verifica la existencia y encabezado ejecutable del programa."""
        self.assertTrue(os.path.exists(SCRAPINGDOG))
        with open(SCRAPINGDOG, "r", encoding="utf-8") as f:
            primera_linea = f.readline()
        self.assertTrue(primera_linea.startswith("#!/usr/bin/env"), f"Shebang incorrecto: {primera_linea}")
        self.assertIn("python", primera_linea)


if __name__ == "__main__":
    unittest.main(verbosity=2, argv=[sys.argv[0]] + [a for a in sys.argv[1:]])
