#!/usr/bin/env python3
"""Pruebas del contador de gasto de Perplexity contra un servidor FALSO (nunca llama a la API real ni usa una clave real).
Disparador: encadenado — lo corre scripts/tests/probar.sh (sección [7]). Manual: python3 -I test_gasto_proxy.py
"""
import json, os, socket, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

socket.getfqdn = lambda nombre="": nombre or "localhost"      # el servidor de mentira pregunta el nombre de la máquina al abrirse: en las Mac de GitHub tarda 35 segundos
# el programa se abre igual que siempre, con esa sola pregunta contestada de antemano
ABRIR = "import runpy, socket, sys; socket.getfqdn = lambda n='': n or 'localhost'; runpy.run_path(sys.argv.pop(1), run_name='__main__')"

AQUI = os.path.dirname(os.path.abspath(__file__))
PROXY = os.path.join(AQUI, "..", "perplexity-gasto-proxy.py")


class Falso(BaseHTTPRequestHandler):
    visto = {}
    sin_costo = False

    def log_message(self, *a):
        pass

    def _json(self, out):
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

    def do_GET(self):
        if self.path.endswith("/v1/agent/resp_123"):
            Falso.consultas = getattr(Falso, "consultas", 0) + 1
            if Falso.consultas == 1:
                self._json(b'{"id":"resp_123","status":"in_progress"}')
            else:
                self._json(b'{"id":"resp_123","status":"completed","usage":{"cost":{"total_cost":0.25}}}')
        else:
            self._json(b'{"status":"completed","usage":{"cost":{"total_cost":9.9}}}')

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        cuerpo = self.rfile.read(n)
        Falso.visto["auth"] = self.headers.get("Authorization")
        if self.path.endswith("/search"):
            self._json(b'{"results":[]}' if Falso.sin_costo else b'{"results":[],"usage":{"cost":{"total_cost":0.005}}}')
        elif self.path.endswith("/v1/context"):
            self._json(b'{"pages":[],"usage":{"cost":{"total_cost":0.001}}}')
        elif json.loads(cuerpo or b"{}").get("background"):
            self._json(b'{"id":"resp_123","status":"queued"}')
        else:
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            self.wfile.write(b'data: {"type":"delta","text":"hola"}\n\n'); self.wfile.flush(); time.sleep(0.2)
            self.wfile.write(b'data: {"type":"response.completed","response":{"usage":{"cost":{"total_cost":0.0123}}}}\n\n'); self.wfile.flush()


class Prueba(unittest.TestCase):
    def setUp(self):
        Falso.consultas = 0
        self.srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = tempfile.mkdtemp()
        env = dict(os.environ, PERPLEXITY_PRUEBA="1", CEREBRO_HOME=self.tmp, PERPLEXITY_UPSTREAM="127.0.0.1:%d" % self.srv.server_address[1], PERPLEXITY_UPSTREAM_PLANO="1")
        self.p = subprocess.Popen([sys.executable, "-I", "-c", ABRIR, PROXY, "--pid", str(os.getpid())], stdout=subprocess.PIPE, text=True, env=env)
        self.puerto = int(self.p.stdout.readline().split()[1])

    def tearDown(self):
        self.p.kill(); self.p.wait(); self.p.stdout.close(); self.srv.shutdown(); self.srv.server_close()

    def llamar(self, path, cuerpo=None):
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        r = urllib.request.Request("http://127.0.0.1:%d/%s" % (self.puerto, path), data=datos,
                                   headers={"Authorization": "Bearer CLAVE-FALSA", "Content-Type": "application/json"})
        return urllib.request.urlopen(r, timeout=10).read()

    def ruta(self):
        return os.path.join(self.tmp, "perplexity-gasto.jsonl")

    def registro(self):
        time.sleep(0.4)
        if not os.path.exists(self.ruta()):
            return []
        with open(self.ruta()) as f:
            return [json.loads(l) for l in f]

    def test_agente_en_flujo_anota_costo_y_reenvia(self):
        out = self.llamar("v1/agent", {"preset": "fast", "input": "PREGUNTA-SECRETA", "stream": True})
        self.assertIn(b"hola", out); self.assertIn(b"0.0123", out)
        self.assertEqual(Falso.visto["auth"], "Bearer CLAVE-FALSA")
        r = self.registro()
        self.assertEqual(r[-1]["herramienta"], "ask"); self.assertAlmostEqual(r[-1]["costo_usd"], 0.0123); self.assertTrue(r[-1]["ok"])

    def test_niveles_por_preset_y_por_effort_con_version(self):
        self.llamar("v1/agent", {"preset": "high"}); self.llamar("v1/agent", {"preset": "medium"})
        self.llamar("v1/agent", {"effort": "xhigh@2026-11-11.0"}); self.llamar("v1/responses", {"effort": "low"})
        self.llamar("v1/agent", {"model": "perplexity/sonar"})
        self.assertEqual([x["herramienta"] for x in self.registro()], ["research", "reason", "xhigh", "low", "otra"])

    def test_context_y_busqueda(self):
        self.llamar("v1/context", {"urls": ["https://example.com"]}); self.llamar("search", {"query": "x"})
        r = self.registro()
        self.assertEqual([(x["herramienta"], x["costo_usd"]) for x in r], [("context", 0.001), ("search", 0.005)])
        self.assertNotIn("estimado", r[1])

    def test_busqueda_sin_costo_se_estima(self):
        Falso.sin_costo = True
        try:
            self.llamar("search", {"query": "x"}); self.llamar("search", {"query": "x", "search_type": "fast"})
        finally:
            Falso.sin_costo = False
        self.assertEqual([(x["costo_usd"], x.get("estimado")) for x in self.registro()], [(0.005, True), (0.001, True)])

    def test_segundo_plano_anota_una_vez_al_terminar(self):
        self.llamar("v1/agent", {"effort": "high", "background": True})
        self.assertEqual(self.registro(), [])  # el POST no trae costo: no se anota un null
        self.llamar("v1/agent/resp_123")  # todavía corriendo
        self.assertEqual(self.registro(), [])
        self.llamar("v1/agent/resp_123")  # terminado: trae el costo
        self.llamar("v1/agent/resp_123")  # una consulta repetida no se cuenta dos veces
        self.assertEqual([(x["herramienta"], x["costo_usd"]) for x in self.registro()], [("research", 0.25)])

    def test_get_ajeno_y_cancelar_no_se_anotan(self):
        self.llamar("v1/agent/otro_id"); self.llamar("v1/agent/abc/cancel", {})
        self.assertEqual(self.registro(), [])

    def test_el_registro_no_guarda_texto_ni_clave_y_es_0600(self):
        self.llamar("v1/agent", {"preset": "fast", "input": "PREGUNTA-SECRETA"})
        self.registro(); crudo = open(self.ruta()).read()
        self.assertNotIn("PREGUNTA-SECRETA", crudo); self.assertNotIn("CLAVE-FALSA", crudo)
        self.assertEqual(oct(os.stat(self.ruta()).st_mode & 0o777), "0o600")


class Destino(unittest.TestCase):
    def test_fuera_de_prueba_el_destino_es_fijo(self):
        cod = "import importlib.util as u;s=u.spec_from_file_location('p','%s');m=u.module_from_spec(s);s.loader.exec_module(m);print(m.UPSTREAM)" % PROXY
        env = dict(os.environ, PERPLEXITY_UPSTREAM="malo.example:80", PERPLEXITY_UPSTREAM_PLANO="1"); env.pop("PERPLEXITY_PRUEBA", None)
        self.assertEqual(subprocess.run([sys.executable, "-I", "-c", cod], env=env, capture_output=True, text=True).stdout.strip(), "api.perplexity.ai")


class Ruta(unittest.TestCase):
    def correr(self, env):
        cod = "import importlib.util as u;s=u.spec_from_file_location('p','%s');m=u.module_from_spec(s);s.loader.exec_module(m);print(m.ruta_registro())" % PROXY
        return subprocess.run([sys.executable, "-I", "-c", cod], env=env, capture_output=True, text=True).stdout.strip()

    def test_sin_cerebro_va_a_la_carpeta_de_claude(self):
        h = tempfile.mkdtemp()
        self.assertEqual(self.correr({"HOME": h, "CLAUDE_CONFIG_DIR": h + "/c"}), h + "/c/metodo/perplexity-gasto.jsonl")

    def test_con_cerebro_va_ahi(self):
        h = tempfile.mkdtemp(); os.mkdir(h + "/.cerebro")
        self.assertEqual(self.correr({"HOME": h}), h + "/.cerebro/perplexity-gasto.jsonl")


if __name__ == "__main__":
    unittest.main()
