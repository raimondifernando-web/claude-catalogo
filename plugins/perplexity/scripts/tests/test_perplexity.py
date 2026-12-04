#!/usr/bin/env python3
"""Pruebas de la puerta `perplexity` con API de Perplexity, llavero y carpetas FALSOS. Nunca llama a Perplexity real ni toca la llave real.
Correr: python3 plugins/perplexity/scripts/tests/test_perplexity.py"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
PP = os.path.join(AQUI, "..", "perplexity")
SKILL = os.path.join(AQUI, "..", "..", "skills", "perplexity", "SKILL.md")

LLAVE = "pplx-" + "falsa-" + "PRUEBA" * 6          # armada por partes: ninguna herramienta la confunde con una real
LLAVE_REAL_FORMA = "pplx-" + "REALFORMA" * 4
URL_A = "https://ejemplo.com/informe-mercado"


def respuesta(cuerpo, estado="completed", texto="El mercado ronda US$ 100 millones [web:1].", costo=0.0123, rid="resp_abc-123"):
    r = {"id": rid, "status": estado, "effort": cuerpo.get("effort") if cuerpo else "high@2026-11-11.0", "model": "openai/gpt-6.1-terra",
         "output": [{"type": "search_results", "results": [{"url": URL_A, "title": "Informe A"}, {"url": "https://ejemplo.com/b", "title": ""}]},
                    {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": texto, "annotations": []}]}],
         "usage": {"input_tokens": 500, "output_tokens": 60, "cost": {"currency": "USD", "total_cost": costo}}}
    if costo is None:
        del r["usage"]["cost"]
    return r


class Falso(BaseHTTPRequestHandler):
    posts, gets, modo, fallos, consultas = [], [], "ok", 0, 0

    def log_message(self, *a):
        pass

    def _json(self, codigo, obj, extra=None):
        out = json.dumps(obj).encode()
        self.send_response(codigo); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(out)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(out)

    def do_GET(self):
        Falso.gets.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
        if self.path.startswith("/v1/agent/"):
            Falso.consultas += 1
            if Falso.modo == "fondo_lento":
                return self._json(200, {"id": self.path.rsplit("/", 1)[1], "status": "in_progress"})
            return self._json(200, respuesta({"effort": "high@2026-11-11.0"}, costo=0.2, rid=self.path.rsplit("/", 1)[1]))
        self._json(404, {})

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        cuerpo = json.loads(self.rfile.read(n))
        Falso.posts.append((self.path, cuerpo, {k.lower(): v for k, v in self.headers.items()}))
        if Falso.modo == "402":
            return self._json(402, {"error": {"message": "saldo insuficiente"}})
        if Falso.modo == "eco":
            return self._json(400, {"error": {"message": "la llave %s no sirve" % self.headers.get("authorization", "")}})
        if Falso.modo == "503":
            Falso.fallos += 1
            return self._json(503, {"error": {"message": "caído"}})
        if Falso.modo == "429dos" and Falso.fallos < 2:
            Falso.fallos += 1
            return self._json(429, {"error": {"message": "ocupado"}}, {"Retry-After": "1"})
        if cuerpo.get("background"):
            return self._json(200, {"id": "resp_fondo-1", "status": "queued"})
        if Falso.modo == "probar":
            return self._json(200, respuesta(cuerpo, texto="OK", costo=0.00125))
        if Falso.modo == "json":
            return self._json(200, respuesta(cuerpo, texto=json.dumps({"empresas": [{"nombre": "A", "precio": 1}]})))
        if Falso.modo == "json_malo":
            return self._json(200, respuesta(cuerpo, texto="esto no es json"))
        if Falso.modo == "sin_costo":
            return self._json(200, respuesta(cuerpo, costo=None))
        if Falso.modo == "caro":
            return self._json(200, respuesta(cuerpo, costo=0.9))
        if Falso.modo == "vacio":
            return self._json(200, respuesta(cuerpo, texto=""))
        self._json(200, respuesta(cuerpo, costo=0.002 if str(cuerpo.get("effort", "")).startswith("fast") else 0.0123))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.puerto = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Falso.posts, Falso.gets, Falso.modo, Falso.fallos, Falso.consultas = [], [], "ok", 0, 0
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cfg = os.path.join(self.home, ".claude")
        os.makedirs(os.path.join(self.cfg, "metodo"))
        self.casa = os.path.join(self.tmp, "casa-pp")
        self.registro = os.path.join(self.tmp, "cerebro", "perplexity-gasto.jsonl")
        self.llamadas = os.path.join(self.tmp, "llamadas-llavero.txt")
        self.sec = os.path.join(self.tmp, "security-falso")
        self.escribir(self.sec, '#!/bin/sh\necho "$*" >> "%s"\n'
                      'case "$1" in\n'
                      '  find-generic-password) [ "$FAKE_SEC" = "falta" ] && exit 44; case "$*" in *" -w") '
                      '[ "$FAKE_SEC" = "real" ] && printf "%%s\\n" "%s" || printf "%%s\\n" "%s";; esac;;\n'
                      'esac\nexit 0\n' % (self.llamadas, LLAVE_REAL_FORMA, LLAVE), modo=0o755)
        self.pedido = os.path.join(self.tmp, "pedido.txt")
        self.escribir(self.pedido, "¿Cuál es el tamaño del mercado de indumentaria deportiva en Argentina en 2026? Cifras con fuente.")

    def escribir(self, ruta, contenido, modo=None):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        if modo:
            os.chmod(ruta, modo)

    def env(self, **extra):
        e = {"PATH": os.environ.get("PATH", ""), "HOME": self.home, "CLAUDE_CONFIG_DIR": self.cfg, "PERPLEXITY_HOME": self.casa,
             "PERPLEXITY_GASTO": self.registro, "PERPLEXITY_URL": "http://127.0.0.1:%d" % self.puerto, "PERPLEXITY_SECURITY": self.sec}
        e.update(extra)
        return e

    def correr(self, *args, env=None):
        p = subprocess.run([sys.executable, "-I", PP, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or self.env(),
                           timeout=120, input=b"")
        return p.returncode, p.stdout.decode(), p.stderr.decode()

    def gasto(self):
        try:
            with open(self.registro, encoding="utf-8") as f:
                return [json.loads(l) for l in f if l.strip()]
        except FileNotFoundError:
            return []

    def leyo_llave(self):
        try:
            with open(self.llamadas, encoding="utf-8") as f:
                return any(l.strip().endswith("-w") for l in f)
        except FileNotFoundError:
            return False


class TestCorrida(Base):
    def test_corrida_normal_anota_y_cita(self):
        rc, out, er = self.correr(self.pedido)
        self.assertEqual(rc, 0, er)
        self.assertIn("US$ 100 millones", out)
        self.assertIn("Fuentes (leídas el", out)
        self.assertIn(URL_A, out)
        self.assertIn("listo ✓", er)
        path, cuerpo, cab = Falso.posts[0]
        self.assertEqual(path, "/v1/agent")
        self.assertEqual(cuerpo["effort"], "high@2026-11-11.0")       # nivel fijado por versión
        self.assertIs(cuerpo["store"], False)
        self.assertNotIn("tools", cuerpo)
        self.assertEqual(cab["authorization"], "Bearer " + LLAVE)
        g = self.gasto()
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["origen"], "puerta")
        self.assertEqual(g[0]["herramienta"], "research")
        self.assertAlmostEqual(g[0]["costo_usd"], 0.0123)
        self.assertNotIn("mercado", json.dumps(g))                     # nunca la pregunta ni la respuesta
        self.assertNotIn(LLAVE, json.dumps(g))

    def test_version_propia_y_niveles(self):
        rc, _o, er = self.correr(self.pedido, "--nivel", "fast", "--version", "2026-10-16.0")
        self.assertEqual(rc, 0, er)
        self.assertEqual(Falso.posts[0][1]["effort"], "fast@2026-10-16.0")
        self.assertEqual(self.gasto()[0]["herramienta"], "ask")
        rc, _o, er = self.correr(self.pedido, "--nivel", "enorme")
        self.assertEqual(rc, 64)
        rc, _o, er = self.correr(self.pedido, "--version", "ayer")
        self.assertEqual(rc, 64)

    def test_herramientas_extra_y_pasos(self):
        rc, _o, er = self.correr(self.pedido, "--nivel", "xhigh", "--finanzas", "--leer-url", "--sandbox", "--tope-usd", "3")
        self.assertEqual(rc, 0, er)
        cuerpo = Falso.posts[0][1]
        self.assertEqual([t["type"] for t in cuerpo["tools"]], ["finance_search", "fetch_url", "sandbox"])
        self.assertEqual(cuerpo["max_steps"], 60)                       # xhigh se corta en 60 pasos salvo --max-pasos
        rc, _o, er = self.correr(self.pedido, "--nivel", "medium", "--max-pasos", "5")
        self.assertEqual(Falso.posts[1][1]["max_steps"], 5)

    def test_salida_json_con_esquema(self):
        esq = os.path.join(self.tmp, "empresas.json")
        self.escribir(esq, json.dumps({"type": "object", "properties": {"empresas": {"type": "array"}}, "required": ["empresas"]}))
        Falso.modo = "json"
        rc, out, er = self.correr(self.pedido, "--esquema", esq)
        self.assertEqual(rc, 0, er)
        self.assertEqual(json.loads(out)["empresas"][0]["nombre"], "A")       # sin «Fuentes» pegadas: JSON limpio
        rf = Falso.posts[0][1]["response_format"]
        self.assertEqual(rf["type"], "json_schema")
        self.assertEqual(rf["json_schema"]["name"], "empresas")
        Falso.modo = "json_malo"
        rc, _o, er = self.correr(self.pedido, "--esquema", esq)
        self.assertEqual(rc, 3)
        self.assertIn("no es JSON válido", er)
        malo = os.path.join(self.tmp, "malo.json")
        self.escribir(malo, "{roto")
        rc, _o, er = self.correr(self.pedido, "--esquema", malo)
        self.assertEqual(rc, 64)

    def test_salida_a_archivo_no_pisa(self):
        dest = os.path.join(self.tmp, "sal.md")
        rc, out, er = self.correr(self.pedido, "--salida", dest)
        self.assertEqual(rc, 0, er)
        self.assertEqual(out, "")
        self.assertIn("100 millones", open(dest).read())
        rc, _o, er = self.correr(self.pedido, "--salida", dest)
        self.assertEqual(rc, 64)
        self.assertEqual(len(Falso.posts), 1)                           # no se llamó la segunda vez


class TestSegundoPlano(Base):
    def test_lanza_trae_y_anota_una_vez(self):
        rc, out, er = self.correr(self.pedido, "--segundo-plano")
        self.assertEqual(rc, 2, er)
        self.assertEqual(out.strip(), "resp_fondo-1")
        self.assertTrue(Falso.posts[0][1]["background"])
        self.assertEqual(self.gasto(), [])                              # todavía no se sabe el costo
        rc, er2 = self.correr("--estado")[0], self.correr("--estado")[2]
        self.assertIn("resp_fondo-1", er2)
        rc, out, er = self.correr("--resultado", "resp_fondo-1")
        self.assertEqual(rc, 0, er)
        self.assertIn("100 millones", out)
        g = self.gasto()
        self.assertEqual(len(g), 1)
        self.assertAlmostEqual(g[0]["costo_usd"], 0.2)
        rc, _o, er = self.correr("--resultado", "resp_fondo-1")           # ya traído: no se anota dos veces
        self.assertEqual(rc, 64)
        self.assertEqual(len(self.gasto()), 1)

    def test_todavia_corriendo(self):
        self.correr(self.pedido, "--segundo-plano")
        Falso.modo = "fondo_lento"
        rc, _o, er = self.correr("--resultado", "resp_fondo-1")
        self.assertEqual(rc, 2)
        self.assertIn("Todavía corriendo", er)
        self.assertEqual(self.gasto(), [])

    def test_id_ajeno_o_raro(self):
        rc, _o, er = self.correr("--resultado", "resp_otro")
        self.assertEqual(rc, 64)
        rc, _o, er = self.correr("--resultado", "../../etc")
        self.assertEqual(rc, 64)
        self.assertEqual(Falso.gets, [])

    def test_reserva_de_fondo_cuenta_para_el_tope(self):
        self.correr(self.pedido, "--segundo-plano", "--nivel", "xhigh", "--tope-usd", "2")     # reserva US$2 en vuelo
        rc, _o, er = self.correr(self.pedido, "--nivel", "xhigh", "--tope-usd", "2")
        self.assertEqual(rc, 68)
        self.assertIn("tope diario", er)


class TestTopes(Base):
    def test_ultra_exige_tope_explicito(self):
        rc, _o, er = self.correr(self.pedido, "--nivel", "ultra")
        self.assertEqual(rc, 65)
        self.assertEqual(Falso.posts, [])
        self.assertFalse(self.leyo_llave())
        rc, _o, er = self.correr(self.pedido, "--nivel", "ultra", "--tope-usd", "3")
        self.assertEqual(rc, 0, er)

    def test_peor_caso_sobre_tope_frena_sin_llamar(self):
        rc, _o, er = self.correr(self.pedido, "--nivel", "xhigh")
        self.assertEqual(rc, 65)
        self.assertIn("peor caso", er)
        self.assertEqual(Falso.posts, [])
        self.assertFalse(self.leyo_llave())
        rc, _o, er = self.correr(self.pedido, "--tope-usd", "5")
        self.assertEqual(rc, 64)

    def test_tope_diario_y_mensual(self):
        os.makedirs(os.path.dirname(self.registro))
        with open(self.registro, "w") as f:
            f.write(json.dumps({"ts": int(time.time()), "herramienta": "research", "costo_usd": 2.8, "ok": True, "origen": "puerta"}) + "\n")
            f.write(json.dumps({"ts": int(time.time()), "herramienta": "search", "costo_usd": 50, "ok": True}) + "\n")   # del conector: no cuenta
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 68)
        self.assertIn("diario", er)
        with open(self.registro, "w") as f:
            for d in range(1, 9):
                ts = int(time.time()) - d * 86400 * 2
                if time.strftime("%Y-%m", time.localtime(ts)) == time.strftime("%Y-%m"):
                    f.write(json.dumps({"ts": ts, "herramienta": "research", "costo_usd": 2.9, "ok": True, "origen": "puerta"}) + "\n")
        mes = sum(r["costo_usd"] for r in self.gasto())
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 68 if mes + 0.5 > 15 else 0, er)

    def test_costo_real_mayor_al_peor_avisa(self):
        Falso.modo = "caro"
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 3)
        self.assertIn("más que el peor caso", er)
        self.assertAlmostEqual(self.gasto()[0]["costo_usd"], 0.9)

    def test_sin_costo_anota_peor_caso(self):
        Falso.modo = "sin_costo"
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 3)
        g = self.gasto()[0]
        self.assertAlmostEqual(g["costo_usd"], 0.5)
        self.assertTrue(g["estimado"])

    def test_error_http_no_anota(self):
        Falso.modo = "402"
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 67)
        self.assertIn("saldo insuficiente", er)
        self.assertEqual(self.gasto(), [])

    def test_429_reintenta(self):
        Falso.modo = "429dos"
        rc, _o, er = self.correr(self.pedido, "--nivel", "fast")
        self.assertEqual(rc, 0, er)
        self.assertEqual(len(Falso.posts), 3)


class TestPrivacidad(Base):
    def test_entrada_privada_con_busqueda_frena(self):
        arch = os.path.join(self.tmp, "datos.txt")
        self.escribir(arch, "lista de precios")
        rc, _o, er = self.correr(self.pedido, "--entrada", arch)
        self.assertEqual(rc, 65)
        self.assertIn("nunca van en el mismo pedido que una búsqueda", er)
        self.assertEqual(Falso.posts, [])
        rc, _o, er = self.correr(self.pedido, "--entrada", arch, "--archivos-publicos")
        self.assertEqual(rc, 0, er)
        self.assertIn("lista de precios", Falso.posts[0][1]["input"])
        rc, _o, er = self.correr(self.pedido, "--archivos-publicos")
        self.assertEqual(rc, 64)

    def test_carpeta_sensible_frena(self):
        sens = os.path.join(self.tmp, "Clientes")
        self.escribir(os.path.join(sens, "x.txt"), "contrato")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato de cliente\n" % sens)
        ped = os.path.join(sens, "pedido.txt")
        self.escribir(ped, "Resumí")
        rc, _o, er = self.correr(ped)
        self.assertEqual(rc, 65, er)
        self.assertIn("sensible", er)
        rc, _o, er = self.correr(self.pedido, "--entrada", sens, "--archivos-publicos")
        self.assertEqual(rc, 65, er)
        self.assertEqual(Falso.posts, [])
        self.escribir(os.path.join(self.cfg, "metodo", "no-entrena.txt"), "Perplexity | 2026-12-04 | contrato leído\n")
        rc, _o, er = self.correr(ped)
        self.assertEqual(rc, 0, er)

    def test_pedido_con_clave_no_sale(self):
        self.escribir(self.pedido, "usá esta: " + "sk-ant-" + "api03-" + "X" * 40)
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 64)
        self.assertEqual(Falso.posts, [])

    def test_llave_nunca_aparece(self):
        Falso.modo = "eco"
        rc, out, er = self.correr(self.pedido)
        self.assertEqual(rc, 67)
        self.assertNotIn(LLAVE, out + er)
        self.assertIn("[clave]", er)

    def test_modo_prueba_no_saca_llave_real(self):
        rc, _o, er = self.correr(self.pedido, env=self.env(FAKE_SEC="real"))
        self.assertEqual(rc, 64)
        self.assertNotIn(LLAVE_REAL_FORMA, er)
        self.assertEqual(Falso.posts, [])

    def test_url_no_local_rechazada(self):
        rc, _o, er = self.correr(self.pedido, env=self.env(PERPLEXITY_URL="http://ejemplo.com"))
        self.assertEqual(rc, 64)

    def test_sin_llave(self):
        rc, _o, er = self.correr(self.pedido, env=self.env(FAKE_SEC="falta"))
        self.assertEqual(rc, 66)
        self.assertIn("perplexity-clave", er)

    def test_ensayo_no_llama_ni_lee_llave(self):
        rc, _o, er = self.correr(self.pedido, "--ensayo")
        self.assertEqual(rc, 0, er)
        self.assertEqual(Falso.posts, [])
        self.assertFalse(self.leyo_llave())


class TestOtros(Base):
    def test_probar(self):
        Falso.modo = "probar"
        rc, _o, er = self.correr("--probar")
        self.assertEqual(rc, 0, er)
        self.assertEqual(Falso.posts[0][1]["effort"], "fast@2026-11-11.0")
        self.assertEqual(self.gasto()[0]["herramienta"], "ask")

    def test_estado_sin_red(self):
        rc, _o, er = self.correr("--estado")
        self.assertEqual(rc, 0, er)
        self.assertIn("listo ✓", er)
        self.assertEqual(Falso.posts + Falso.gets, [])
        self.assertFalse(self.leyo_llave())

    def test_respuesta_vacia_avisa(self):
        Falso.modo = "vacio"
        rc, _o, er = self.correr(self.pedido)
        self.assertEqual(rc, 3)
        self.assertIn("VACÍA", er)

    def test_disparador(self):
        """Mand. XXIX: el programa y su skill declaran Disparador y prueba; la skill nombra las frases y la puerta."""
        with open(PP, encoding="utf-8") as f:
            self.assertIn("Disparador:", f.read())
        with open(SKILL, encoding="utf-8") as f:
            s = f.read()
        self.assertIn("Disparador:", s)
        self.assertIn("scripts/perplexity", s)
        for frase in ("investigá con fuentes", "preguntale a Perplexity"):
            self.assertIn(frase.lower(), s.lower())


class TestRevisionSeguridad(Base):
    """Hallazgos de la revisión de seguridad del 2026-12-04 (versión para clientes)."""

    def test_mas_pasos_sin_tope_frena(self):
        rc, _o, er = self.correr(self.pedido, "--nivel", "xhigh", "--max-pasos", "100")
        self.assertEqual(rc, 65, er)
        self.assertIn("--tope-usd", er)
        self.assertEqual(Falso.posts, [])

    def test_mas_pasos_escala_el_peor_caso(self):
        rc, out, er = self.correr(self.pedido, "--nivel", "xhigh", "--max-pasos", "120", "--tope-usd", "3", "--ensayo")
        self.assertIn("4.0", out + er)          # 2,00 x 120/60 = US$4: pasa el tope y el ensayo lo avisa

    def test_reserva_de_fondo_vencida_se_anota_una_vez(self):
        os.makedirs(self.casa, exist_ok=True)
        with open(os.path.join(self.casa, "reservas.json"), "w") as f:
            json.dump({"fondo:resp_viejo": [time.time() - 7 * 3600, 0.5, 6 * 3600]}, f)
        for _ in range(2):
            rc, _o, er = self.correr(self.pedido, "--nivel", "fast")
            self.assertEqual(rc, 0, er)
        vencidas = [r for r in self.gasto() if r.get("id") == "resp_viejo"]
        self.assertEqual(len(vencidas), 1)
        self.assertTrue(vencidas[0]["estimado"])
        self.assertEqual(vencidas[0]["costo_usd"], 0.5)

    def test_503_no_se_reintenta(self):
        Falso.modo = "503"
        rc, _o, er = self.correr(self.pedido, "--nivel", "fast")
        self.assertEqual(rc, 67, er)
        self.assertEqual(Falso.fallos, 1)       # un solo envío: si Perplexity lo aceptó, no se cobra dos veces

    def test_se_llama_con_python_aislado(self):
        with open(PP, encoding="utf-8") as f:
            self.assertIn("python3 -I", f.read())
        with open(SKILL, encoding="utf-8") as f:
            self.assertIn("python3 -I", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
