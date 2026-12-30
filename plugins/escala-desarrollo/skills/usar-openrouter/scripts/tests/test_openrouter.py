#!/usr/bin/env python3
"""Pruebas de openrouter con API de OpenRouter, llavero y carpeta personal FALSOS. Nunca llama a OpenRouter real ni toca la llave real.
Correr: python3 test_openrouter.py (desde esta carpeta)."""
import datetime, json, os, re, shlex, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
OR = os.path.join(AQUI, "..", "openrouter")
SKILL = os.path.join(AQUI, "..", "..", "SKILL.md")

# Valores de mentira armados por partes para que ninguna herramienta los confunda con claves reales.
LLAVE = "sk-or-" + "falsa-" + "PRUEBA" * 6
LLAVE_REAL_FORMA = "sk-or-" + "v1-" + "REALFORMA" * 4
CLAVE_AJENA = "sk-or-" + "v1-OTRA" + "AJENA" * 6
CANARIO = "CANARIO_NO_DEBE_SALIR"
URL_A = "https://ejemplo.com/informe-mercado"

MODELOS = [
    {"id": "perplexity/sonar", "name": "Perplexity: Sonar", "context_length": 127072,
     "pricing": {"prompt": "0.000001", "completion": "0.000001", "web_search": "0.005"}},
    {"id": "perplexity/sonar-deep-research", "name": "Perplexity: Sonar Deep Research", "context_length": 128000,
     "pricing": {"prompt": "0.000002", "completion": "0.000008", "web_search": "0.005", "internal_reasoning": "0.000003"}},
    {"id": "acme/sin-zdr", "name": "Acme sin ZDR", "context_length": 8000, "pricing": {"prompt": "0.000001", "completion": "0.000001"}},
    {"id": "caro/modelo", "name": "Caro", "context_length": 100000, "pricing": {"prompt": "0.0001", "completion": "0.0001"}},
    {"id": "acme/gpt-Search-preview", "name": "Buscador", "context_length": 8000, "pricing": {"prompt": "0.000001", "completion": "0.000001"}},
    {"id": "acme/o9-deep-research", "name": "Investigador", "context_length": 8000, "pricing": {"prompt": "0.000001", "completion": "0.000001"}},
    {"id": "openrouter/auto", "name": "Auto", "context_length": 100000, "pricing": {"prompt": "-1", "completion": "-1"}},
]
EN_ZDR = ["acme/gpt-Search-preview", "acme/o9-deep-research", "perplexity/sonar", "perplexity/sonar-deep-research", "caro/modelo"]


class Falso(BaseHTTPRequestHandler):
    posts, gets, modo, fallos = [], [], "ok", 0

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
        if self.path == "/api/v1/models":
            return self._json(200, {"data": MODELOS})
        if self.path == "/api/v1/endpoints/zdr":
            return self._json(200, {"data": [{"model_id": m} for m in EN_ZDR]})
        if self.path == "/api/v1/key":
            data = {"label": "claude-uso", "limit": None if Falso.modo == "sin_limite" else 10, "limit_reset": "monthly", "limit_remaining": 9.9}
            return self._json(200, {"data": data})
        self._json(404, {})

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        cuerpo = json.loads(self.rfile.read(n))
        Falso.posts.append((cuerpo, {k.lower(): v for k, v in self.headers.items()}))
        if Falso.modo == "redir":
            self.send_response(302); self.send_header("location", "http://127.0.0.1:%d/otro" % self.server.server_address[1])
            self.send_header("content-length", "0"); self.end_headers(); return
        if Falso.modo in ("500", "502", "503"):
            return self._json(int(Falso.modo), {"error": {"message": "roto"}})
        if Falso.modo in ("basura", "incompleto"):
            self.wfile.write(b"esto no es HTTP\r\n\r\n" if Falso.modo == "basura" else
                             b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\ncorto")
            self.close_connection = True
            return
        if Falso.modo == "402":
            return self._json(402, {"error": {"code": 402, "message": "creditos insuficientes"}})
        if Falso.modo == "eco":
            return self._json(400, {"error": {"code": 400, "message": "la llave %s no sirve" % self.headers.get("authorization", "")}})
        if Falso.modo == "429dos" and Falso.fallos < 2:
            Falso.fallos += 1
            return self._json(429, {"error": {"code": 429, "message": "ocupado"}}, {"Retry-After": "1"})
        msg = {"role": "assistant", "content": "El mercado ronda US$ 100 millones [1].",
               "annotations": [{"type": "url_citation", "url_citation": {"url": URL_A, "title": "Informe A"}}]}
        resp = {"id": "gen-1", "provider": "Perplexity", "model": cuerpo.get("model"), "citations": [URL_A, "https://ejemplo.com/b"],
                "choices": [{"index": 0, "finish_reason": "stop", "message": msg}],
                "usage": {"prompt_tokens": 500, "completion_tokens": 60, "total_tokens": 560, "cost": 0.0123}}
        if Falso.modo == "probar":
            msg["content"] = "OK"; msg["annotations"] = []; resp["citations"] = []
        if Falso.modo == "sin_costo":
            del resp["usage"]["cost"]
        if Falso.modo == "largo":
            resp["choices"][0]["finish_reason"] = "length"
        if Falso.modo == "vacio":
            msg["content"] = ""
        self._json(200, resp)


@unittest.skipUnless(sys.platform == "darwin", "el programa es solo para Mac")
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
        Falso.posts, Falso.gets, Falso.modo, Falso.fallos = [], [], "ok", 0
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.cfg = os.path.join(self.home, ".claude")
        os.makedirs(os.path.join(self.cfg, "metodo"))
        self.casa = os.path.join(self.tmp, "casa-or")
        self.llamadas = os.path.join(self.tmp, "llamadas-llavero.txt")
        self.sec = os.path.join(self.tmp, "security-falso")
        self.escribir(self.sec, '#!/bin/sh\necho "$*" >> "%s"\n'
                      'case "$1" in\n'
                      '  find-generic-password) [ "$FAKE_SEC" = "falta" ] && exit 44; case "$*" in *" -w") printf "%%s\\n" "%s";; esac;;\n'
                      '  add-generic-password) [ "$FAKE_SEC" = "add-falla" ] && exit 1; exit 0;;\n'
                      'esac\nexit 0\n' % (self.llamadas, LLAVE), modo=0o755)
        self.pedido = os.path.join(self.tmp, "pedido.txt")
        self.escribir(self.pedido, "¿Cuál es el tamaño del mercado de indumentaria deportiva en Argentina en 2026? Cifras con fuente.")

    def escribir(self, ruta, contenido, modo=None):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        if modo:
            os.chmod(ruta, modo)

    def env(self, **extra):
        e = {"PATH": os.environ.get("PATH", ""), "HOME": self.home, "CLAUDE_CONFIG_DIR": self.cfg, "OPENROUTER_HOME": self.casa,
             "OPENROUTER_URL": "http://127.0.0.1:%d" % self.puerto, "OPENROUTER_SECURITY": self.sec}
        e.update(extra)
        return e

    def correr(self, *args, env=None):
        p = subprocess.run([sys.executable, "-I", OR, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env or self.env(), timeout=120,
                           input=b"")
        return p.returncode, p.stdout.decode(), p.stderr.decode()

    def correr_real(self, *args, **extra):
        """Fuera del modo prueba: la «carpeta de la persona» es la falsa (pwd), y red y llavero están cortados."""
        codigo = ("import os,pwd,runpy,socket,subprocess,sys,types\n"
                  "pwd.getpwuid=lambda u: types.SimpleNamespace(pw_dir=%r)\n"
                  "def no(*a,**k): raise AssertionError('red o llavero')\n"
                  "socket.getaddrinfo=socket.socket.connect=subprocess.run=no\n"
                  "sys.argv=%r\n"
                  "try:\n    runpy.run_path(%r, run_name='__main__')\n"
                  "finally:\n    print('HOME=%%s TZ=%%s' %% (os.environ.get('HOME'), os.environ.get('TZ')), file=sys.stderr)\n") % (self.home, [OR, *args], OR)
        e = {"PATH": os.environ.get("PATH", ""), "HOME": os.path.join(self.tmp, "otro-home"), "TZ": "Pacific/Kiritimati"}
        e.update(extra)
        p = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, env=e, timeout=60, input=b"")
        return p.returncode, p.stdout.decode(), p.stderr.decode()

    def gasto(self):
        try:
            with open(os.path.join(self.casa, "gasto.jsonl"), encoding="utf-8") as f:
                return [json.loads(l) for l in f if l.strip()]
        except FileNotFoundError:
            return []

    def llavero(self):
        try:
            with open(self.llamadas, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def assertSinLlave(self, *textos):
        for t in textos:
            self.assertNotIn(LLAVE, t)
            self.assertNotIn(LLAVE[:12] + LLAVE[12:30], t)


class Corrida(Base):
    def test_corrida_ok_privacidad_gasto_y_fuentes(self):
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 0, err)
        self.assertEqual(len(Falso.posts), 1)
        cuerpo, cab = Falso.posts[0]
        self.assertEqual(cuerpo["model"], "perplexity/sonar")
        self.assertEqual(cuerpo["provider"], {"data_collection": "deny", "zdr": True})
        self.assertEqual(cab["authorization"], "Bearer " + LLAVE)
        self.assertEqual([m["role"] for m in cuerpo["messages"]], ["system", "user"])
        self.assertIn("US$ 100 millones", out)
        self.assertIn("Fuentes (leídas el %s)" % datetime.date.today().isoformat(), out)
        self.assertIn(URL_A, out)
        self.assertEqual(out.count(URL_A), 1)       # la cita no se repite
        g = self.gasto()
        self.assertEqual(len(g), 1)
        self.assertAlmostEqual(g[0]["usd"], 0.0123)
        self.assertFalse(g[0]["peor_anotado"])
        self.assertIn("listo ✓", err)
        self.assertSinLlave(out, err, json.dumps(g))

    def test_sin_modelo_no_llama(self):
        c, out, err = self.correr(self.pedido)
        self.assertEqual(c, 64)
        self.assertIn("--modelo", err)
        self.assertEqual(Falso.posts, [])

    def test_modelos_no_validos_no_llaman(self):
        for m, codigo in (("perplexity/inventado", 69), ("perplexity/sonar:online", 64), ("openrouter/auto", 64), ("sin-barra", 64), ("../x/y", 64)):
            c, out, err = self.correr(self.pedido, "--modelo", m)
            self.assertEqual(c, codigo, (m, err))
        self.assertEqual(Falso.posts, [])

    def test_sin_llave_termina_con_una_linea_y_el_comando(self):
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", env=self.env(FAKE_SEC="falta"))
        self.assertEqual(c, 66)
        self.assertIn("Falta la clave de uso", err)
        self.assertIn("python3 -I %s --cargar-clave" % shlex.quote(os.path.realpath(OR)), err)
        self.assertNotIn(".claude/scripts", err)
        self.assertEqual(Falso.posts, [])

    def test_ensayo_no_llama_ni_lee_la_llave(self):
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--ensayo")
        self.assertEqual(c, 0, err)
        self.assertEqual(Falso.posts, [])
        self.assertNotIn(" -w", self.llavero())
        self.assertEqual(self.gasto(), [])

    def test_zdr_obligatorio_y_sin_zdr_solo_sin_entrada(self):
        c, out, err = self.correr(self.pedido, "--modelo", "acme/sin-zdr")
        self.assertEqual(c, 65)
        self.assertIn("retención cero", err)
        self.assertEqual(Falso.posts, [])
        c, out, err = self.correr(self.pedido, "--modelo", "acme/sin-zdr", "--sin-zdr")
        self.assertEqual(c, 0, err)
        self.assertEqual(Falso.posts[0][0]["provider"], {"data_collection": "deny"})
        arch = os.path.join(self.tmp, "datos.txt")
        self.escribir(arch, "hola")
        c, out, err = self.correr(self.pedido, "--modelo", "acme/sin-zdr", "--sin-zdr", "--entrada", arch)
        self.assertEqual(c, 65)
        self.assertEqual(len(Falso.posts), 1)

    def test_topes_corrida_dia_y_mes_frenan_antes_de_llamar(self):
        c, out, err = self.correr(self.pedido, "--modelo", "caro/modelo", "--max-salida", "8000")
        self.assertEqual(c, 65)
        self.assertIn("tope de la corrida", err)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--tope-usd", "5")
        self.assertEqual(c, 64)
        ahora = datetime.datetime.now().isoformat(timespec="seconds")
        self.escribir(os.path.join(self.casa, "gasto.jsonl"), json.dumps({"fecha": ahora, "usd": 4.995}) + "\n")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 68)
        self.assertIn("tope diario", err)
        mes_pasado_en_el_mes = datetime.date.today().replace(day=1).isoformat() + "T00:00:01"
        self.escribir(os.path.join(self.casa, "gasto.jsonl"), json.dumps({"fecha": "2026-01-01T00:00:00", "usd": 50}) + "\n" +
                      json.dumps({"fecha": mes_pasado_en_el_mes, "usd": 19.995}) + "\n")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 68)
        self.assertEqual(Falso.posts, [])

    def test_entrada_filtra_claves_y_entornos(self):
        carpeta = os.path.join(self.tmp, "proy")
        self.escribir(os.path.join(carpeta, "notas.md"), "nota normal visible")
        self.escribir(os.path.join(carpeta, ".env"), "X=" + CANARIO)
        self.escribir(os.path.join(carpeta, "config.txt"), "clave = " + CLAVE_AJENA + " " + CANARIO)
        self.escribir(os.path.join(carpeta, "credenciales.json"), '{"a": "%s"}' % CANARIO)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", carpeta)
        self.assertEqual(c, 0, err)
        enviado = json.dumps(Falso.posts[0][0])
        self.assertIn("nota normal visible", enviado)
        self.assertNotIn(CANARIO, enviado)
        self.assertNotIn(CLAVE_AJENA, enviado)
        self.assertIn("busca en internet", err)
        self.assertIn("Ojo: esta corrida junta archivos", err)

    def test_solo_secretos_no_manda_nada(self):
        carpeta = os.path.join(self.tmp, "solo")
        self.escribir(os.path.join(carpeta, ".env"), "X=" + CANARIO)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", carpeta)
        self.assertEqual(c, 64)
        self.assertEqual(Falso.posts, [])

    def test_pedido_con_clave_se_rechaza(self):
        self.escribir(self.pedido, "usá esta clave " + CLAVE_AJENA)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 64)
        self.assertEqual(Falso.posts, [])
        self.assertNotIn(CLAVE_AJENA, err)

    def test_carpeta_sensible_solo_si_openrouter_esta_registrado(self):
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        self.escribir(os.path.join(sens, "doc.md"), "dato del cliente")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato de confidencialidad\n" % sens)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", sens)
        self.assertEqual(c, 65)
        self.assertIn("carpeta sensible", err)
        self.assertEqual(Falso.posts, [])
        # Claude registrado NO habilita OpenRouter
        self.escribir(os.path.join(self.cfg, "metodo", "no-entrena.txt"), "Claude (API de pago) | 2026-11-12 | producto comercial\n")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", sens)
        self.assertEqual(c, 65)
        self.escribir(os.path.join(self.cfg, "metodo", "no-entrena.txt"), "OpenRouter | 2026-11-17 | data_collection=deny + zdr\n")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", sens)
        self.assertEqual(c, 0, err)

    def test_sonar_con_entrada_exige_bandera_explicita(self):
        arch = os.path.join(self.tmp, "publico.txt")
        self.escribir(arch, "texto publico")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--entrada", arch)
        self.assertEqual(c, 65)
        self.assertIn("--archivos-con-busqueda", err)
        self.assertEqual(Falso.posts, [])
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", arch)
        self.assertEqual(c, 0, err)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda")
        self.assertEqual(c, 64)

    def test_pedido_y_sistema_dentro_de_carpeta_sensible_no_viajan(self):
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato\n" % sens)
        ped = os.path.join(sens, "pedido.txt")
        self.escribir(ped, "algo del cliente")
        c, out, err = self.correr(ped, "--modelo", "sonar")
        self.assertEqual(c, 65)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--sistema", ped)
        self.assertEqual(c, 65)
        self.assertEqual(Falso.posts, [])

    def test_no_entrena_necesita_el_formato_completo(self):
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        self.escribir(os.path.join(sens, "doc.md"), "dato")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato\n" % sens)
        self.escribir(os.path.join(self.cfg, "metodo", "no-entrena.txt"), "OpenRouter | pendiente\n")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--entrada", sens)
        self.assertEqual(c, 65)

    def test_variables_de_prueba_se_ignoran_fuera_del_modo_prueba(self):
        """Sin OPENROUTER_URL, METODO_NO_ENTRENA / METODO_SENSIBLES / CLAUDE_CONFIG_DIR NO apagan el freno: manda la lista real (HOME/.claude/metodo)."""
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        self.escribir(os.path.join(sens, "doc.md"), "dato")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato\n" % sens)          # la lista REAL
        self.escribir(os.path.join(self.tmp, "ne.txt"), "OpenRouter | 2026-11-17 | cualquiera\n")
        self.escribir(os.path.join(self.tmp, "vacia.txt"), "# nada\n")
        c, out, err = self.correr_real(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--ensayo", "--entrada", sens,
                                       METODO_SENSIBLES=os.path.join(self.tmp, "vacia.txt"), METODO_NO_ENTRENA=os.path.join(self.tmp, "ne.txt"),
                                       CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "otro"), OPENROUTER_SECURITY=self.sec, OPENROUTER_HOME=self.casa)
        self.assertEqual(c, 65, err)
        self.assertIn("carpeta sensible", err)
        self.assertEqual(Falso.posts, [])

    def test_home_y_zona_horaria_ajenos_no_saltean_los_frenos(self):
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        self.escribir(os.path.join(sens, "doc.md"), "dato")
        self.escribir(os.path.join(self.cfg, "metodo", "sensibles.txt"), "%s | contrato\n" % sens)
        c, out, err = self.correr_real(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--ensayo", "--entrada", sens)
        self.assertEqual(c, 65, err)
        self.assertIn("HOME=%s TZ=None" % self.home, err)
        self.escribir(os.path.join(self.cfg, "openrouter", "gasto.jsonl"), json.dumps({"fecha": datetime.date.today().isoformat(), "usd": 4.5}) + "\n")
        c, out, err = self.correr_real("--estado")
        self.assertIn("hoy US$4.5000", err)

    def test_llave_con_forma_real_nunca_viaja_a_un_servidor_local(self):
        sec2 = os.path.join(self.tmp, "security-real-forma")
        self.escribir(sec2, '#!/bin/sh\nprintf "%%s\\n" "%s"\n' % LLAVE_REAL_FORMA, modo=0o755)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", env=self.env(OPENROUTER_SECURITY=sec2))
        self.assertEqual(c, 64)
        self.assertEqual(Falso.posts, [])
        self.assertNotIn(LLAVE_REAL_FORMA, err + out)

    def test_reservas_de_otras_corridas_cuentan_para_el_tope_y_las_viejas_no(self):
        os.makedirs(self.casa, exist_ok=True)
        import time
        self.escribir(os.path.join(self.casa, "reservas.json"), json.dumps({"x": [time.time(), 4.995]}))
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 68)
        self.assertIn("en vuelo", err)
        self.escribir(os.path.join(self.casa, "reservas.json"), json.dumps({"x": [time.time() - 3600, 4.995]}))
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 0, err)
        self.assertEqual(json.load(open(os.path.join(self.casa, "reservas.json"))), {})     # la reserva propia se libera

    def test_error_http_no_cobra_y_no_filtra_la_llave(self):
        Falso.modo = "402"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 67)
        self.assertEqual(self.gasto(), [])
        Falso.modo = "eco"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 67)
        self.assertIn("[clave]", err)
        self.assertSinLlave(out, err)

    def test_redireccion_no_se_sigue(self):
        Falso.modo = "redir"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 67)
        self.assertEqual(len(Falso.posts), 1)

    def test_429_reintenta_y_sale(self):
        Falso.modo = "429dos"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 0, err)
        self.assertEqual(len(Falso.posts), 3)
        self.assertEqual(len(self.gasto()), 1)

    def test_sin_costo_en_la_respuesta_anota_peor_caso_y_avisa(self):
        Falso.modo = "sin_costo"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 3)
        g = self.gasto()
        self.assertTrue(g[0]["peor_anotado"])
        self.assertGreater(g[0]["usd"], 0)

    def test_respuesta_cortada_o_vacia_avisa(self):
        Falso.modo = "largo"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 3)
        self.assertIn("quedó cortada", err)
        Falso.modo = "vacio"
        c, out, err = self.correr(self.pedido, "--modelo", "sonar")
        self.assertEqual(c, 3)
        self.assertIn("VACÍA", err)

    def test_salida_a_archivo_no_sobrescribe(self):
        destino = os.path.join(self.tmp, "out.md")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--salida", destino)
        self.assertEqual(c, 0, err)
        self.assertIn("US$ 100 millones", open(destino, encoding="utf-8").read())
        self.assertEqual(out, "")
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", "--salida", destino)
        self.assertEqual(c, 64)
        self.assertEqual(len(Falso.posts), 1)

    def test_deep_research_entra_en_el_tope_por_defecto_pero_se_estima_con_busquedas(self):
        c, out, err = self.correr(self.pedido, "--modelo", "sonar-deep-research", "--ensayo")
        self.assertEqual(c, 0, err)
        peor = float(re.search(r"peor caso US\$([0-9.]+)", err).group(1))
        self.assertGreater(peor, 0.15)      # 30 búsquedas × US$0,005 + razonamiento: no es un pedido de centavos
        self.assertEqual(Falso.posts, [])


class ConfigPropia(Base):
    def test_la_lista_sensible_de_otra_carpeta_de_configuracion_tambien_frena(self):
        """Fuera del modo prueba, CLAUDE_CONFIG_DIR solo SUMA carpetas sensibles; no sirve para habilitar el envío."""
        sens = os.path.join(self.home, "Proyectos", "Cliente")
        otra = os.path.join(self.tmp, "otra-config")
        self.escribir(os.path.join(sens, "doc.md"), "dato")
        self.escribir(os.path.join(otra, "metodo", "sensibles.txt"), "%s | contrato\n" % sens)
        self.escribir(os.path.join(otra, "metodo", "no-entrena.txt"), "OpenRouter | 2026-11-17 | cualquiera\n")
        c, out, err = self.correr_real(self.pedido, "--modelo", "sonar", "--archivos-con-busqueda", "--ensayo", "--entrada", sens,
                                       CLAUDE_CONFIG_DIR=otra)
        self.assertEqual(c, 65, err)
        self.assertEqual(Falso.posts, [])


class Hallazgos(Base):
    def test_todo_modelo_que_busca_exige_la_bandera(self):
        arch = os.path.join(self.tmp, "publico.txt")
        self.escribir(arch, "texto publico")
        for m in ("sonar", "sonar-pro", "sonar-deep-research", "acme/gpt-Search-preview", "acme/o9-deep-research"):
            c, out, err = self.correr(self.pedido, "--modelo", m, "--entrada", arch)
            self.assertEqual(c, 65, (m, err))
            self.assertIn("--archivos-con-busqueda", err)
        self.assertEqual(Falso.posts, [])
        c, out, err = self.correr(self.pedido, "--modelo", "acme/gpt-Search-preview")
        self.assertIn("busca en internet", err)

    def test_5xx_y_respuesta_rota_anotan_el_peor_caso_sin_traza(self):
        for i, modo in enumerate(("500", "502", "503", "basura", "incompleto"), 1):
            Falso.modo = modo
            c, out, err = self.correr(self.pedido, "--modelo", "sonar")
            self.assertEqual(c, 67, (modo, err))
            self.assertNotIn("Traceback", err)
            self.assertEqual((len(self.gasto()), len(Falso.posts)), (i, i), modo)     # anotado y sin reintento
            self.assertGreater(self.gasto()[-1]["usd"], 0)

    def test_probar_anota_si_se_envio_y_no_si_fue_4xx(self):
        for modo, lineas in (("402", 0), ("500", 1), ("basura", 2)):
            Falso.modo = modo
            c, out, err = self.correr("--probar")
            self.assertEqual(c, 67, (modo, err))
            self.assertNotIn("Traceback", err)
            self.assertEqual(len(self.gasto()), lineas, modo)

    def test_la_skill_entrecomilla_lo_que_viene_de_afuera(self):
        revisar_comillas(self, SKILL)


def revisar_comillas(caso, ruta):
    with open(ruta, encoding="utf-8") as f:
        ordenes = re.findall(r"`(python3 -I PROG [^`]*)`", f.read())
    caso.assertTrue(ordenes)
    for orden in ordenes:
        sin_comillas = re.sub(r"'[^']*'", "", orden)
        sin_numeros = re.sub(r"--(tope-usd|max-salida|max-bytes|ok-gasto) N", "", sin_comillas)
        caso.assertNotRegex(sin_numeros, r'[<>"]', orden)


class Comandos(Base):
    def test_estado_no_lee_la_llave_y_dice_si_esta_cargada(self):
        c, out, err = self.correr("--estado")
        self.assertEqual(c, 0)
        self.assertIn("cargada", err)
        self.assertNotIn(" -w", self.llavero())
        self.assertSinLlave(out, err)
        c, out, err = self.correr("--estado", env=self.env(FAKE_SEC="falta"))
        self.assertIn("Falta la clave de uso", err)

    def test_modelos_lista_con_precio_y_zdr(self):
        c, out, err = self.correr("--modelos", "sonar")
        self.assertEqual(c, 0, err)
        self.assertIn("perplexity/sonar ", out)
        self.assertIn("ZDR sí", out)
        c, out, err = self.correr("--modelos", "acme")
        self.assertIn("ZDR NO", out)
        c, out, err = self.correr("--modelos", "nada-que-coincida")
        self.assertEqual(c, 69)
        self.assertNotIn("openrouter/auto", self.correr("--modelos")[1])     # un router de precio variable no se ofrece

    def test_probar_y_aviso_de_llave_sin_limite(self):
        Falso.modo = "probar"
        c, out, err = self.correr("--probar")
        self.assertEqual(c, 0, err)
        self.assertIn("listo ✓", err)
        self.assertEqual(Falso.posts[0][0]["provider"], {"data_collection": "deny", "zdr": True})
        self.assertTrue(any(p == "/api/v1/key" and h["authorization"] == "Bearer " + LLAVE for p, h in Falso.gets))
        self.assertEqual(len(self.gasto()), 1)
        self.assertSinLlave(out, err)
        Falso.modo = "sin_limite"
        c, out, err = self.correr("--probar")
        self.assertIn("NO tiene límite de crédito", err)

    def test_cargar_clave_carga_con_entrada_oculta_y_prueba(self):
        Falso.modo = "probar"
        c, out, err = self.correr("--cargar-clave")
        self.assertEqual(c, 0, err)
        self.assertTrue(err.rstrip().endswith("Todo al día ✓"), err)
        add = [l for l in self.llavero().splitlines() if l.startswith("add-generic-password")]
        self.assertEqual(len(add), 1)
        self.assertEqual(add[0], "add-generic-password -s local.claude.openrouter -a openrouter-uso -U -w")     # sin valor: el llavero lo pide oculto
        self.assertNotIn("openrouter-gestion", self.llavero())
        c, out, err = self.correr("--cargar-clave", env=self.env(FAKE_SEC="add-falla"))
        self.assertEqual(c, 66)
        self.assertIn("Falta:", err)
        self.assertNotIn("Todo al día", err)

    def test_nunca_se_toca_la_llave_de_gestion(self):
        self.correr(self.pedido, "--modelo", "sonar")
        self.correr("--probar")
        self.correr("--estado")
        self.assertNotIn("openrouter-gestion", self.llavero())
        self.assertIn("openrouter-uso", self.llavero())

    def test_url_real_o_llavero_real_con_servidor_local_se_rechazan(self):
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", env=self.env(OPENROUTER_URL="http://example.com"))
        self.assertEqual(c, 64)
        c, out, err = self.correr(self.pedido, "--modelo", "sonar", env=self.env(OPENROUTER_SECURITY="/usr/bin/security"))
        self.assertEqual(c, 64)
        self.assertEqual(Falso.posts, [])


class Disparador(unittest.TestCase):
    def test_disparador(self):
        """regla del método: el script y la skill declaran su Disparador y la skill existe con el encabezado válido."""
        self.assertRegex(open(OR, encoding="utf-8").read(), r"(?m)^Disparador:")
        self.assertTrue(os.path.exists(SKILL), "falta la skill usar-openrouter")
        txt = open(SKILL, encoding="utf-8").read()
        self.assertTrue(txt.startswith("---\nname: usar-openrouter\n"))
        self.assertRegex(txt, r"\*\*Disparador:\*\*")
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/skills/usar-openrouter/scripts/openrouter", txt)
        self.assertNotIn(".claude/scripts", txt)
        self.assertNotRegex(txt, r"sk-or-[A-Za-z0-9]")

    def test_en_windows_y_linux_frena_sin_traza(self):
        for sistema in ("win32", "linux"):
            codigo = "import runpy,sys; sys.platform=%r; sys.modules['fcntl']=None; runpy.run_path(%r, run_name='__main__')" % (sistema, OR)
            r = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, timeout=60)
            txt = r.stderr.decode("utf-8", "replace")
            self.assertEqual(r.returncode, 64, txt)
            self.assertIn("solo en Mac", txt)
            self.assertNotIn("Traceback", txt)


if __name__ == "__main__":
    unittest.main(verbosity=1)
