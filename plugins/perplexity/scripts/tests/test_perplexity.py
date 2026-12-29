#!/usr/bin/env python3
"""Pruebas de la puerta `perplexity` con API de Perplexity, llavero y carpetas FALSOS. Nunca llama a Perplexity real ni toca la llave real.
Correr: python3 plugins/perplexity/scripts/tests/test_perplexity.py"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

socket.getfqdn = lambda nombre="": nombre or "localhost"      # el servidor de mentira pregunta el nombre de la máquina al abrirse: en las Mac de GitHub tarda 35 segundos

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


TEXTO_CITAS = ("El mercado de indumentaria deportiva ronda US$ 100 millones en 2026 según la cámara del sector [1]. "
               "Las ventas online del rubro crecieron 30% en el último año según el informe anual [2].\n\n"
               "La marca líder del país tiene el 40% del mercado nacional según consultoras privadas [2].")


def respuesta_citas(cuerpo, rid="resp_citas-1", costo=0.002):
    pedido = json.dumps(cuerpo.get("input", "")) if cuerpo else ""
    if "Sus fuentes no respaldan" in pedido:          # una búsqueda nueva de --verificar-fuentes
        texto = ("La marca líder tiene una porción grande del mercado según la prensa [1]." if "40%" in pedido else
                 "Las ventas online del rubro crecieron 25% en el último año, confirmado por la cámara [1].")
        res = [{"id": 1, "url": "https://ejemplo.com/nueva", "title": "Nueva", "snippet": "Las ventas online crecieron 25% (cámara)."}]
    else:
        texto = TEXTO_CITAS
        res = [{"id": 1, "url": URL_A, "title": "Informe A", "snippet": "El mercado ronda US$ 100 millones en 2026."},
               {"id": 2, "url": "https://ejemplo.com/b", "title": "B", "snippet": "La marca líder tiene el 25% del mercado."}]
    return {"id": rid, "status": "completed", "effort": (cuerpo or {}).get("effort", "high@2026-11-11.0"),
            "output": [{"type": "search_results", "results": res},
                       {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": texto}]}],
            "usage": {"input_tokens": 300, "output_tokens": 50, "cost": {"currency": "USD", "total_cost": costo}}}


def decision(cuerpo, tokens=1000):
    """Decide como un decisor de juguete según la frase: respaldada, sin respaldo o contradicha."""
    frase = cuerpo["state"]["claim"]
    if "confirmado" in frase or "100 millones" in frase:
        sup, con = 0.92, 0.02
    elif "40%" in frase:
        sup, con = 0.10, 0.85
    else:
        sup, con = 0.20, 0.05
    resp = {"checkable": {"noul": 0.97}}
    for n in cuerpo["state"]["passages"]:
        resp["supports_" + n], resp["contradicts_" + n] = {"noul": sup}, {"noul": con}
    return {"model": cuerpo["model"], "answers": resp, "usage": {"input_tokens": tokens, "output_tokens": 0}}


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
        if self.path.endswith("/files"):
            if Falso.modo == "sin_archivos":
                return self._json(200, {"object": "list", "data": []})
            return self._json(200, {"object": "list", "data": [{"id": "file-1", "filename": "../../informe mercado.xlsx", "bytes": 9, "object": "file"},
                                                               {"id": "../malo", "filename": "x.xlsx", "bytes": 1, "object": "file"},
                                                               {"id": "file-3", "filename": "abrime.terminal", "bytes": 1, "object": "file"}]})
        if "/files/" in self.path and self.path.endswith("/content"):
            datos = b"PK\x03\x04xlsx"
            self.send_response(200); self.send_header("content-type", "application/octet-stream")
            self.send_header("content-length", str(len(datos))); self.end_headers(); self.wfile.write(datos)
            return
        if self.path.startswith("/v1/agent/"):
            if Falso.modo == "citas":
                Falso.consultas += 1
                return self._json(200, respuesta_citas({"effort": "high@2026-11-11.0"}, rid=self.path.rsplit("/", 1)[1], costo=0.2))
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
        if self.path == "/v1/decisions":
            return self._json(200, decision(cuerpo, tokens=1000000 if Falso.modo == "citas_caro" else 1000))
        if cuerpo.get("background"):
            return self._json(200, {"id": "resp_fondo-1", "status": "queued"})
        if Falso.modo in ("citas", "citas_caro"):
            return self._json(200, respuesta_citas(cuerpo))
        if Falso.modo == "enlaces":                  # como contestó Perplexity real el 2026-12-04: enlaces markdown y negritas, sin [n]
            r = respuesta_citas(cuerpo)
            r["output"][1]["content"][0]["text"] = ("El mercado de indumentaria deportiva ronda **US$ 100 millones** en 2026 según la "
                                                    "[cámara del sector](%s/). Ver también [otra nota](https://otro.com/x)." % URL_A)
            return self._json(200, r)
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



class TestVerificarFuentes(Base):
    def decisiones(self):
        return [c for ruta, c, _h in Falso.posts if ruta == "/v1/decisions"]

    def test_marca_reescribe_y_anota(self):
        Falso.modo = "citas"
        cod, out, err = self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes")
        self.assertEqual(cod, 3, err)                                   # queda una frase contradicha sin confirmar → aviso
        dec = self.decisiones()
        self.assertTrue(dec and all(c["model"] == "pplx-decider-v1.3" for c in dec))
        self.assertEqual(set(dec[0]["questions"]), {"checkable", "supports_1", "contradicts_1"})
        self.assertIn("US$ 100 millones", dec[0]["state"]["claim"])
        self.assertNotIn("[1]", dec[0]["state"]["claim"])                # la marca de cita no va en la frase
        self.assertIn("ronda US$ 100 millones en 2026", dec[0]["state"]["passages"]["1"])
        self.assertIn("crecieron 25% en el último año, confirmado por la cámara", out)
        self.assertIn("[✓ reescrita tras buscar de nuevo]", out)
        self.assertNotIn("crecieron 30%", out.split("Verificación de fuentes")[0])
        self.assertIn("[⚠ contradicha]", out)
        self.assertIn("Verificación de fuentes", out)
        self.assertIn("respaldada: 1", out)
        rebus = [c for ruta, c, _h in Falso.posts if ruta == "/v1/agent" and "Sus fuentes no respaldan" in json.dumps(c["input"])]
        self.assertEqual(len(rebus), 2)
        self.assertTrue(all(c["effort"].startswith("fast@") and c["store"] is False for c in rebus))
        g = self.gasto()
        dec_reg = [r for r in g if r["herramienta"] == "decisions"]
        self.assertEqual(len(dec_reg), 1)
        self.assertEqual(dec_reg[0]["origen"], "puerta")
        self.assertAlmostEqual(dec_reg[0]["costo_usd"], len(dec) * 1000 * 0.02 / 1e6, places=6)
        self.assertTrue(any(r.get("nota") == "verificar fuentes: búsquedas nuevas" for r in g))
        self.assertIn("frase(s) quedaron sin respaldo claro", err)
        self.assertIn("Con verificación de fuentes", err)

    def test_respeta_su_tope(self):
        Falso.modo = "citas_caro"                                       # cada pedido a Decisions cuesta US$0,02
        cod, out, err = self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes")
        self.assertEqual(len(self.decisiones()), 2)
        self.assertIn("quedaron sin revisar por el tope", out)
        extra = sum(r["costo_usd"] for r in self.gasto() if r["herramienta"] in ("decisions",) or "verificar" in str(r.get("nota")))
        self.assertLessEqual(extra, 0.05 + 1e-9)

    def test_entra_en_el_peor_caso_y_el_ensayo(self):
        cod, _o, err = self.correr(self.pedido, "--nivel", "high", "--verificar-fuentes", "--ensayo")
        self.assertEqual(cod, 0, err)
        self.assertIn("US$0,55", err.replace(".", ","))                 # 0,50 del nivel + 0,05 de la verificación
        self.assertIn("pasa del tope", err)
        self.assertEqual(Falso.posts, [])

    def test_con_esquema_no(self):
        esq = os.path.join(self.tmp, "e.json"); self.escribir(esq, "{}")
        cod, _o, err = self.correr(self.pedido, "--verificar-fuentes", "--esquema", esq)
        self.assertEqual(cod, 64)
        self.assertEqual(Falso.posts, [])

    def test_en_segundo_plano_verifica_al_traer(self):
        Falso.modo = "citas"
        cod, out, err = self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes", "--segundo-plano")
        self.assertEqual(cod, 2, err)
        self.assertEqual(self.decisiones(), [])
        cuerpo = Falso.posts[0][1]
        self.assertNotIn("store", cuerpo)                               # store false no se puede traer después (404)
        cod, out, err = self.correr("--resultado", "resp_fondo-1")
        self.assertEqual(cod, 3, err)
        self.assertTrue(self.decisiones())
        self.assertIn("Verificación de fuentes", out)

    def test_enlaces_markdown_cuentan_como_cita(self):
        Falso.modo = "enlaces"
        cod, out, err = self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes")
        dec = self.decisiones()
        self.assertTrue(dec)
        self.assertEqual(set(dec[0]["state"]["passages"]), {"1"})        # el enlace a la fuente 1 (con o sin barra final) cuenta como [1]
        self.assertNotIn("**", dec[0]["state"]["claim"])
        self.assertIn("según la cámara del sector [1].", out)
        self.assertIn("otra nota (https://otro.com/x)", out)
        self.assertIn("[1] " + URL_A, out)                              # la lista de fuentes usa el mismo número que las marcas
        self.assertIn("respaldada: 1", out)
        self.assertIn("sin cita: 1", out)
        rebus = [c for ruta, c, _h in Falso.posts if ruta == "/v1/agent" and "Sus fuentes no respaldan" in json.dumps(c["input"])]
        self.assertEqual(len(rebus), 1)
        principal = Falso.posts[0][1]
        self.assertIn("número del resultado de búsqueda", principal["instructions"])

    def test_sin_resultados_numerados_avisa(self):
        cod, out, err = self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes")
        self.assertEqual(cod, 3)
        self.assertIn("no trajo resultados de búsqueda numerados", err)
        self.assertEqual(self.decisiones(), [])


class TestOffice(Base):
    def test_lanza_en_fondo_con_la_skill_y_baja_el_archivo(self):
        cod, out, err = self.correr(self.pedido, "--office", "xlsx")
        self.assertEqual(cod, 2, err)
        ruta, cuerpo, _h = Falso.posts[0]
        self.assertEqual(cuerpo["skills"], [{"type": "builtin", "name": "office/xlsx"}])
        self.assertIn({"type": "sandbox"}, cuerpo["tools"])
        self.assertIs(cuerpo["background"], True)
        self.assertNotIn("store", cuerpo)
        self.assertTrue(cuerpo["effort"].startswith("medium@"))         # sin --nivel, office corre en medium (entra en el tope de US$0,50)
        self.assertIn("UN archivo XLSX", json.dumps(cuerpo["input"], ensure_ascii=False))
        carpeta = os.path.join(self.tmp, "entregas")
        os.makedirs(carpeta)
        self.escribir(os.path.join(carpeta, "informe mercado.xlsx"), "ya estaba")
        cod, out, err = self.correr("--resultado", "resp_fondo-1", "--salida", os.path.join(carpeta, "resumen.md"))
        self.assertEqual(cod, 3, err)                                   # un archivo vino con id raro → aviso
        nuevo = os.path.join(carpeta, "informe mercado-2.xlsx")         # no pisa lo que ya estaba, no sale de la carpeta
        with open(nuevo, "rb") as f:
            self.assertEqual(f.read(), b"PK\x03\x04xlsx")
        self.assertEqual(os.stat(nuevo).st_mode & 0o777, 0o600)
        with open(os.path.join(carpeta, "informe mercado.xlsx"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "ya estaba")
        self.assertIn("Archivo: " + nuevo, err)
        self.assertIn("id inválido", err)
        self.assertIn("no se aceptan otros tipos", err)
        self.assertFalse(any("file-3" in g[0] for g in Falso.gets))
        self.assertFalse(any("malo" in g[0] and "content" in g[0] for g in Falso.gets))
        self.assertEqual(sorted(os.listdir(carpeta)), ["informe mercado-2.xlsx", "informe mercado.xlsx", "resumen.md"])

    def test_sin_archivos_avisa(self):
        self.correr(self.pedido, "--office", "pdf")
        Falso.modo = "sin_archivos"
        cod, out, err = self.correr("--resultado", "resp_fondo-1")
        self.assertEqual(cod, 3)
        self.assertIn("no entregó ningún archivo", err)

    def test_formato_y_combinaciones_invalidas(self):
        esq = os.path.join(self.tmp, "e.json"); self.escribir(esq, "{}")
        for extra in (["--office", "zip"], ["--office", "pdf", "--verificar-fuentes"], ["--office", "pdf", "--esquema", esq]):
            cod, _o, err = self.correr(self.pedido, *extra)
            self.assertEqual(cod, 64, (extra, err))
        self.assertEqual(Falso.posts, [])

    def test_en_high_pide_tope_explicito(self):
        cod, _o, err = self.correr(self.pedido, "--office", "pdf", "--nivel", "high")
        self.assertEqual(cod, 65)                                       # 0,50 + 0,09 de la zona de código > 0,50
        self.assertEqual(Falso.posts, [])
        cod, _o, err = self.correr(self.pedido, "--office", "pdf", "--nivel", "high", "--tope-usd", "0.6")
        self.assertEqual(cod, 2, err)


class TestRevisionSeguridad2(Base):
    def test_tope_agotado_al_traer_entrega_igual_y_anota(self):
        Falso.modo = "citas"
        self.correr(self.pedido, "--nivel", "fast", "--verificar-fuentes", "--segundo-plano")
        os.makedirs(os.path.dirname(self.registro), exist_ok=True)
        with open(self.registro, "a", encoding="utf-8") as f:      # el día ya va casi en el tope
            f.write(json.dumps({"ts": int(time.time()), "herramienta": "research", "costo_usd": 2.97, "ok": True, "origen": "puerta"}) + "\n")
        cod, out, err = self.correr("--resultado", "resp_fondo-1")
        self.assertEqual(cod, 3, err)
        self.assertIn("no se verificaron las fuentes", err)
        self.assertIn("100 millones", out)                               # la respuesta pagada se entrega
        self.assertEqual([c for ruta, c, _h in Falso.posts if ruta == "/v1/decisions"], [])
        self.assertTrue(any(r.get("id") == "resp_fondo-1" for r in self.gasto()))   # y su costo queda anotado

    def test_linea_hostil_no_cuelga(self):
        import importlib.machinery, importlib.util
        os.environ.setdefault("PERPLEXITY_URL", "http://127.0.0.1:%d" % self.puerto)
        cargador = importlib.machinery.SourceFileLoader("pp_mod", PP)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("pp_mod", cargador))
        cargador.exec_module(mod)
        t0 = time.time()
        mod.partir_frases("dato " + "[1]" * 30000 + "\n\nfrase normal con un dato verificable del mercado [1].")
        mod.normalizar_citas("[a](https://x.com/" + "a" * 50000, {})
        self.assertLess(time.time() - t0, 5)


@unittest.skipIf(os.name == "nt", "usa un uname falso de bash")
class AvisoFueraDeMac(unittest.TestCase):
    def test_se_dice_una_sola_vez_y_no_en_cada_apertura(self):
        with tempfile.TemporaryDirectory() as d:
            u = os.path.join(d, "uname")
            with open(u, "w") as f:
                f.write("#!/bin/sh\necho MINGW64_NT\n")
            os.chmod(u, 0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], CLAUDE_CONFIG_DIR=os.path.join(d, "cfg"))
            clave = os.path.join(AQUI, "..", "perplexity-clave")
            sal = [subprocess.run(["bash", clave, "--aviso"], env=env, capture_output=True, text=True, encoding="utf-8") for _ in range(2)]
            self.assertIn("Falta: una Mac", sal[0].stdout)
            self.assertEqual([sal[1].stdout, sal[0].returncode, sal[1].returncode], ["", 0, 0])
            a_mano = subprocess.run(["bash", clave], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(a_mano.returncode, 1)
            self.assertIn("Falta: una Mac", a_mano.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
