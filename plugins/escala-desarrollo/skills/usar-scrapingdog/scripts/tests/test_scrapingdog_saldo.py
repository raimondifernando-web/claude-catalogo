#!/usr/bin/env python3
"""Pruebas del saldo real y los frenos de scrapingdog: API falsa en 127.0.0.1, carpeta temporal, sin llavero ni red.
Correr: python3 test_scrapingdog_saldo.py (desde esta carpeta).
Disparador: encadenado — lo corre quien toca scrapingdog; prueba de disparo: este archivo."""
import datetime, importlib.machinery, importlib.util, json, os, re, socket, subprocess, sys, tempfile, threading, time
import unittest, urllib.error, urllib.parse
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if sys.platform != "darwin":
    raise unittest.SkipTest("el programa es solo para Mac")
import pwd

AQUI = os.path.dirname(os.path.abspath(__file__))
SD = os.path.normpath(os.path.join(AQUI, "..", "scrapingdog"))
LLAVE = "llave-falsa-NO-debe-verse-123456"
CUENTA = {"requestLimit": 1000, "requestUsed": 400, "validity": 14, "pack": "lite", "pack_type": "monthly",
          "email": "persona@ejemplo.com", "username": "persona", "apiKey": LLAVE}


class Falso(BaseHTTPRequestHandler):
    cuenta, codigo, demora, location = CUENTA, 200, 0.0, None
    cuentas, pedidos = 0, 0
    modo = None          # qué hacer con un pedido que no es /account
    destino = None       # a dónde redirige en modo «redir»

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/account":
            Falso.cuentas += 1
            codigo, cuerpo = Falso.codigo, Falso.cuenta
            if not isinstance(cuerpo, bytes):
                cuerpo = json.dumps(cuerpo).encode()
        else:
            Falso.pedidos += 1
            if self.averia():
                return
            time.sleep(Falso.demora)
            codigo, cuerpo = 200, b"<html>hola</html>"
            if Falso.modo == "repite":        # respuesta correcta que repite la dirección con la llave, cruda y codificada
                q = urllib.parse.parse_qs(u.query)["api_key"][0]
                cuerpo = ("%s | %s | api_key=%s" % (q, urllib.parse.quote_plus(q), urllib.parse.quote(q, safe=""))).encode()
        self.send_response(codigo)
        if Falso.location and u.path == "/account":
            self.send_header("location", Falso.location)
        self.end_headers()
        self.wfile.write(cuerpo)

    def averia(self):
        if Falso.modo == "cortar":            # recibe el pedido y cierra sin contestar
            self.close_connection = True
        elif Falso.modo == "basura":          # http.client.BadStatusLine
            self.wfile.write(b"esto no es HTTP\r\n\r\n")
            self.close_connection = True
        elif Falso.modo == "incompleto":      # http.client.IncompleteRead
            self.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\ncorto")
            self.close_connection = True
        elif Falso.modo == "redir":
            self.send_response(302)
            self.send_header("location", Falso.destino + self.path)
            self.end_headers()
        elif Falso.modo == "eco":             # error que repite la llave justo donde se recorta
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"x" * 285 + LLAVE.encode())
        else:
            return False
        return True

    def log_message(self, *a):
        pass


class Ajeno(BaseHTTPRequestHandler):
    vistos = []

    def do_GET(self):
        Ajeno.vistos.append(self.path)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


def cargar():
    c = importlib.machinery.SourceFileLoader("scrapingdog_mod", SD)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("scrapingdog_mod", c))
    c.exec_module(m)
    return m


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = "http://127.0.0.1:%d" % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        Falso.cuenta, Falso.codigo, Falso.demora, Falso.location = dict(CUENTA), 200, 0.0, None
        Falso.cuentas = Falso.pedidos = 0
        Falso.modo = Falso.destino = None
        self.dir = tempfile.mkdtemp()
        self.registro = os.path.join(self.dir, "gasto.jsonl")
        self.saldo = os.path.join(self.dir, "scrapingdog-saldo.json")
        self.env = {**os.environ, "SCRAPINGDOG_LLAVE": LLAVE, "SCRAPINGDOG_REGISTRO": self.registro,
                    "SCRAPINGDOG_SALDO": self.saldo, "SCRAPINGDOG_API_BASE": self.url,
                    "SCRAPINGDOG_URL_BASE": self.url + "/scrape"}
        self.env.pop("SCRAPINGDOG_CREDITO", None)

    def correr(self, *a, **env):
        p = subprocess.run([sys.executable, SD, *a], capture_output=True, text=True, timeout=60, env={**self.env, **env})
        texto = p.stdout + p.stderr
        for n in os.listdir(self.dir):
            with open(os.path.join(self.dir, n), errors="replace") as f:
                texto += f.read()
        self.assertNotIn(LLAVE, texto)
        self.assertNotIn("persona@ejemplo.com", texto)
        self.assertNotIn("Traceback", texto)
        return p.returncode, p.stdout, p.stderr

    def anotar(self, creditos, fecha=None):
        fecha = fecha or datetime.datetime.now() - datetime.timedelta(seconds=5)
        with open(self.registro, "a") as f:
            f.write(json.dumps({"fecha": fecha.isoformat(timespec="seconds"), "url": "x", "creditos": creditos}) + "\n")

    def pedir(self, *a, **env):
        return self.correr("https://ejemplo.com/a", *a, **env)


class Saldo(Base):
    def test_plan_activo(self):
        rc, out, _ = self.correr("--saldo")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIn("quedan 600 de 1000 créditos", out)
        self.assertIn("plan «lite» activo, le quedan 14 días", out)
        self.assertIn("leído " + datetime.date.today().isoformat(), out)
        with open(self.saldo) as f:
            d = json.load(f)
        self.assertEqual((d["saldo_creditos"], d["sonda"]["resultado"]), (600, "ok"))
        self.assertEqual(os.stat(self.saldo).st_mode & 0o777, 0o600)

    def test_json(self):
        Falso.cuenta = {**CUENTA, "remainingApiCredits": 33}
        rc, out, _ = self.correr("--saldo", "--json")
        d = json.loads(out)
        self.assertEqual((rc, d["sabe"], d["restantes"], d["limite"], d["plan_activo"]), (0, True, 33, 1000, True))

    def test_cuenta_gratis_dice_cuando_vence(self):
        Falso.cuenta = {**CUENTA, "pack": "free", "validity": 23}
        self.assertIn("cuenta gratis), el saldo vence en 23 días", self.correr("--saldo")[1])

    def test_sin_saldo(self):
        Falso.cuenta = {**CUENTA, "requestUsed": 1000}
        self.assertIn("habría que volver a contratar", self.correr("--saldo")[1])
        rc, _, err = self.pedir()
        self.assertEqual((rc, Falso.pedidos), (65, 0))
        self.assertIn("volver a contratar", err)

    def test_plan_vencido(self):
        Falso.cuenta = {**CUENTA, "validity": 0}
        self.assertIn("vencido", self.correr("--saldo")[1])
        self.assertEqual((self.pedir()[0], Falso.pedidos), (65, 0))

    def test_campos_faltantes_o_basura(self):
        for cuerpo in ({}, {"requestLimit": "mucho", "requestUsed": None}, [1, 2], b"<html>no</html>",
                       {"remainingApiCredits": "NaN"}, {"remainingApiCredits": "x", "requestLimit": 9, "requestUsed": 0},
                       {"requestLimit": True, "requestUsed": 0}):
            with self.subTest(cuerpo=cuerpo):
                Falso.cuenta = cuerpo
                rc, out, _ = self.correr("--saldo")
                self.assertEqual(rc, 67, out)
                self.assertIn("no sé cuánto queda", out)
        Falso.cuenta = {"remainingApiCredits": 7, "validity": "x", "pack": LLAVE + "<>"}
        rc, out, _ = self.correr("--saldo")
        self.assertEqual(rc, 0)
        self.assertIn("quedan 7 créditos (no informa el total)", out)
        self.assertIn("no informa si el plan está activo", out)

    def test_error_http_y_redireccion_no_filtran_la_llave(self):
        Falso.codigo, Falso.cuenta = 401, {"message": "bad key " + LLAVE}
        rc, out, _ = self.correr("--saldo")
        self.assertEqual(rc, 67)
        self.assertIn("HTTP 401", out)
        Falso.codigo, Falso.location = 302, "https://otro.ejemplo.com/?api_key=" + LLAVE
        self.assertIn("HTTP 302", self.correr("--saldo")[1])

    def test_red_caida_usa_tope_del_mes(self):
        caida = "http://127.0.0.1:1"
        rc, out, _ = self.correr("--saldo", SCRAPINGDOG_API_BASE=caida)
        self.assertEqual(rc, 67)
        self.assertIn("sin conexión", out)
        self.anotar(100)
        rc, _, err = self.pedir(SCRAPINGDOG_API_BASE=caida)
        self.assertEqual((rc, Falso.pedidos), (65, 0))
        self.assertIn("no sé cuánto saldo queda", err)
        self.assertIn("tope local de 100 por mes", err)

    def test_cambio_de_mes(self):
        Falso.codigo = 500
        self.anotar(99956, datetime.datetime.now().replace(day=1) - datetime.timedelta(days=3))
        rc, _, err = self.pedir()
        self.assertEqual((rc, Falso.pedidos), (0, 1), err)
        self.assertIn("quedan 99 (tope local", err)

    def test_con_saldo_no_importa_lo_gastado_antes(self):
        self.anotar(99956, datetime.datetime.now() - datetime.timedelta(days=40))
        rc, _, err = self.pedir()
        self.assertEqual(rc, 0, err)
        self.assertIn("quedan 599 (saldo real)", err)

    def test_lectura_guardada_no_reconsulta_y_descuenta(self):
        Falso.cuenta = {"remainingApiCredits": 6}
        self.assertEqual(self.pedir("--dinamico")[0], 0)
        self.assertEqual(self.pedir()[0], 0)
        self.assertEqual(Falso.cuentas, 1)
        rc = self.pedir("--dinamico")[0]        # según lo guardado no alcanza: vuelve a preguntar antes de frenar
        self.assertEqual((rc, Falso.cuentas), (0, 2))

    def test_lectura_vencida_se_renueva(self):
        self.pedir()
        with open(self.saldo) as f:
            d = json.load(f)
        d["leido_ts"] -= 3600
        with open(self.saldo, "w") as f:
            json.dump(d, f)
        self.pedir()
        self.assertEqual(Falso.cuentas, 2)


class Frenos(Base):
    def test_freno_diario(self):
        Falso.cuenta = {"remainingApiCredits": 100000}
        self.anotar(500)
        rc, _, err = self.pedir()
        self.assertEqual((rc, Falso.pedidos, Falso.cuentas), (65, 0, 0))
        self.assertIn("--ok-gasto 501", err)
        self.assertEqual(self.pedir("--ok-gasto", "501")[0], 0)
        self.assertEqual(self.pedir("--ok-gasto", "501")[0], 65)     # el permiso es un tope, no un pase libre
        self.assertEqual(self.correr("--mapas", "x")[0], 65)
        self.assertEqual(self.correr("--probar")[0], 65)

    def test_ayer_no_cuenta_para_el_dia(self):
        self.anotar(5000, datetime.datetime.now() - datetime.timedelta(days=1))
        self.assertEqual(self.pedir()[0], 0)

    def _en_paralelo(self, n):
        Falso.demora = 1.0
        ps = [subprocess.Popen([sys.executable, SD, "https://ejemplo.com/%d" % i], env=self.env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(n)]
        return sorted(p.wait(timeout=60) for p in ps)

    def test_paralelo_no_saltea_el_freno_diario(self):
        self.anotar(498)
        self.assertEqual(self._en_paralelo(6), [0, 0, 65, 65, 65, 65])
        self.assertEqual(Falso.pedidos, 2)

    def test_paralelo_no_saltea_el_saldo(self):
        Falso.cuenta = {"remainingApiCredits": 3}
        self.correr("--saldo")
        self.assertEqual(self._en_paralelo(6), [0, 0, 0, 65, 65, 65])

    def test_pedido_muerto_a_mitad_cuenta_como_gastado(self):
        with open(os.path.join(self.dir, "reservas.json"), "w") as f:
            json.dump({"x": {"pid": 99999999, "creditos": 500, "etiqueta": "x",
                             "fecha": datetime.datetime.now().isoformat(timespec="seconds")}}, f)
        self.assertEqual(self.pedir()[0], 65)
        with open(self.registro) as f:
            self.assertIn("sin cierre", f.read())

    def test_base_ajena_no_recibe_la_llave(self):
        rc, _, err = self.correr("--saldo", SCRAPINGDOG_API_BASE="http://ejemplo.com")
        self.assertEqual(rc, 64, err)
        self.assertEqual(self.pedir(SCRAPINGDOG_URL_BASE="http://ejemplo.com/scrape")[0], 64)


PEDIDOS = ((("https://ejemplo.com/a",), 1), (("--probar",), 1), (("--mapas", "x"), 5), (("--instagram-perfil", "negocio"), 15))


class Hallazgos(Base):
    def test_la_respuesta_correcta_no_entrega_la_llave(self):
        llave = "llave falsa+con/signos=1234"
        Falso.modo = "repite"
        for i, args in enumerate(a for a, _ in PEDIDOS if a != ("--probar",)):
            for salida in (None, os.path.join(self.dir, "s%d.txt" % i)):
                with self.subTest(args=args, salida=salida):
                    extra = ("--salida", salida) if salida else ()
                    rc, out, err = self.correr(*args, *extra, SCRAPINGDOG_LLAVE=llave)
                    self.assertEqual(rc, 0, err)
                    if salida:
                        with open(salida) as f:
                            out = f.read()
                    self.assertIn("[LLAVE_OCULTA]", out)
                    for forma in (llave, urllib.parse.quote_plus(llave), urllib.parse.quote(llave, safe="")):
                        self.assertNotIn(forma, out + err)

    def test_direcciones_internas_disimuladas(self):
        m = cargar()
        for url in ("http://localhost./a", "http://algo.local/a", "http://algo.internal./a", "http://a.localhost/", "http://0177.0.0.1/",
                    "http://127.1/", "http://0x7f.0.0.1/", "http://127.0.0.1./", "http://100.64.0.1/", "http://224.0.0.1/", "http://0.0.0.0/"):
            with self.subTest(url=url), self.assertRaises(m.Salida):
                m.validar_url(url)
        for url in ("https://ejemplo.com./a", "http://8.8.8.8/", "https://1.ejemplo.com/"):
            m.validar_url(url)

    def test_sin_proxies_del_entorno(self):
        proxy = "http://127.0.0.1:1"
        rc, out, err = self.pedir(http_proxy=proxy, HTTP_PROXY=proxy, no_proxy="", NO_PROXY="")
        self.assertEqual(rc, 0, err)

    def test_certificados_ajenos_frenan_antes_de_leer_la_llave(self):
        for nombre in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE"):
            with self.subTest(nombre=nombre), mock.patch.dict(os.environ, {nombre: "/tmp/x"}, clear=True):
                m = cargar()
                with mock.patch.object(m.subprocess, "run", side_effect=AssertionError("llavero real")), mock.patch.object(m, "err") as e:
                    self.assertEqual(m.main(["--saldo"]), 64)
                self.assertIn(nombre, e.call_args[0][0])

    def test_ok_gasto_tiene_tope_duro(self):
        Falso.cuenta = {"remainingApiCredits": 100000}
        rc, _, err = self.pedir("--ok-gasto", "2001")
        self.assertEqual((rc, Falso.pedidos), (64, 0), err)
        self.anotar(2000)
        rc, _, err = self.pedir("--ok-gasto", "2000")
        self.assertEqual((rc, Falso.pedidos), (65, 0), err)
        self.assertIn("tope duro es 2000", err)
        rc, _, err = self.pedir()
        self.assertNotIn("--ok-gasto", err)

    def test_la_skill_entrecomilla_lo_que_viene_de_afuera(self):
        with open(os.path.join(AQUI, "..", "..", "SKILL.md"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("%27", txt)
        ordenes = re.findall(r"`(python3 -I PROG [^`]*)`", txt)
        self.assertTrue(ordenes)
        for orden in ordenes:
            sin = re.sub(r"--(max-bytes|ok-gasto) N", "", re.sub(r"'[^']*'", "", orden))
            self.assertNotRegex(sin, r'[<>"]', orden)


class Revision(Base):
    def gastado(self):
        if not os.path.exists(self.registro):
            return 0
        with open(self.registro) as f:
            return sum(json.loads(l)["creditos"] for l in f)

    def test_cortado_despues_de_enviar_se_anota(self):
        for modo in ("cortar", "basura", "incompleto"):
            for args, costo in PEDIDOS:
                with self.subTest(modo=modo, args=args):
                    Falso.modo = modo
                    antes = self.gastado()
                    rc, _, err = self.correr(*args)
                    self.assertEqual((rc, self.gastado() - antes), (67, costo), err)

    def test_conexion_rechazada_no_se_cobra(self):
        rc, _, err = self.pedir(SCRAPINGDOG_URL_BASE="http://127.0.0.1:1/scrape")
        self.assertEqual((rc, self.gastado()), (67, 0), err)
        with open(os.path.join(self.dir, "reservas.json")) as f:
            self.assertEqual(json.load(f), {})

    def test_solo_dns_y_rechazo_se_dan_por_no_enviados(self):
        m = cargar()
        self.assertTrue(m.no_salio(urllib.error.URLError(socket.gaierror(8, "x"))))
        self.assertTrue(m.no_salio(urllib.error.URLError(ConnectionRefusedError())))
        for e in (urllib.error.URLError(BrokenPipeError()), urllib.error.URLError(TimeoutError()),
                  ConnectionResetError(), ConnectionRefusedError()):
            self.assertFalse(m.no_salio(e), repr(e))

    def test_registro_que_no_se_puede_escribir_conserva_la_reserva(self):
        self.anotar(1)
        os.chmod(self.registro, 0o400)
        rc, _, err = self.pedir()
        self.assertEqual(rc, 0, err)
        with open(os.path.join(self.dir, "reservas.json")) as f:
            self.assertEqual([r["creditos"] for r in json.load(f).values()], [1])
        os.chmod(self.registro, 0o600)
        self.assertEqual(self.pedir()[0], 0)
        self.assertEqual(self.gastado(), 3)

    def test_variables_de_prueba_no_valen_con_la_llave_real(self):
        casa = pwd.getpwuid(os.getuid()).pw_dir
        m = cargar()
        trampas = {"SCRAPINGDOG_REGISTRO": "/tmp/otro/gasto.jsonl", "SCRAPINGDOG_SALDO": "/tmp/otro/saldo.json",
                   "SCRAPINGDOG_CREDITO": "999999", "HOME": "/tmp/otro"}
        for extra in ({}, {"SCRAPINGDOG_LLAVE": "falsa"}, {"SCRAPINGDOG_API_BASE": "http://127.0.0.1:1"}):
            with self.subTest(extra=extra), mock.patch.dict(os.environ, {**trampas, **extra}, clear=True):
                self.assertEqual(m.ruta_registro(), os.path.join(casa, ".claude/scrapingdog/gasto.jsonl"))
                self.assertEqual(m.ruta_saldo(), os.path.join(casa, ".claude/scrapingdog/saldo.json"))
                self.assertEqual(m.obtener_credito_plan(), 100)

    def test_la_zona_horaria_ajena_no_corre_el_dia(self):
        with mock.patch.dict(os.environ, {"TZ": "Pacific/Kiritimati"}, clear=True):
            m = cargar()
            m.fijar_hora_local()
            self.assertNotIn("TZ", os.environ)

    def test_base_local_sin_llave_falsa_se_rechaza(self):
        env = {k: v for k, v in self.env.items() if k != "SCRAPINGDOG_LLAVE"}
        with mock.patch.dict(os.environ, env, clear=True):
            m = cargar()
            with self.assertRaises(m.Salida):
                m.url_api("/account")

    def _lectura(self, saldo, hace=3600, **extra):
        with open(self.saldo, "w") as f:
            json.dump({"saldo_creditos": saldo, "leido_ts": int(time.time()) - hace, "registro_al_leer": 0, **extra}, f)

    def test_sin_consulta_la_ultima_lectura_agotada_o_vencida_frena(self):
        Falso.codigo = 500
        for saldo, hace, extra in ((0, 3600, {}), (900, 3600, {"vigencia_dias": 0}), (900, 3 * 86400, {"vigencia_dias": 2}), (3, 3600, {})):
            with self.subTest(saldo=saldo, extra=extra):
                self._lectura(saldo, hace, **extra)
                rc, _, err = self.pedir("--dinamico")
                self.assertEqual((rc, Falso.pedidos), (65, 0), err)

    def test_saldo_negativo_es_cero(self):
        Falso.cuenta = {**CUENTA, "remainingApiCredits": -5}
        rc, out, _ = self.correr("--saldo", "--json")
        self.assertEqual((rc, json.loads(out)["restantes"]), (0, 0), out)

    def test_redireccion_no_sale_a_otro_servidor(self):
        ajeno = ThreadingHTTPServer(("127.0.0.1", 0), Ajeno)
        threading.Thread(target=ajeno.serve_forever, daemon=True).start()
        self.addCleanup(ajeno.server_close)
        self.addCleanup(ajeno.shutdown)
        Falso.modo, Falso.destino, Ajeno.vistos = "redir", "http://127.0.0.1:%d" % ajeno.server_port, []
        for args, _ in PEDIDOS:
            with self.subTest(args=args):
                self.assertEqual(self.correr(*args)[0], 67)
                self.assertEqual(Ajeno.vistos, [])

    def test_error_recortado_no_deja_pedazos_de_la_llave(self):
        Falso.modo = "eco"
        rc, out, err = self.correr("--mapas", "x")
        self.assertEqual(rc, 67)
        self.assertNotIn(LLAVE[:8], out + err)

    def test_fuera_de_prueba_se_ignoran_llave_y_llavero_del_entorno(self):
        trampas = {"SCRAPINGDOG_LLAVE": "llave-del-entorno", "SCRAPINGDOG_SECURITY_BIN": "/tmp/no-existe"}
        with mock.patch.dict(os.environ, trampas, clear=True):
            m = cargar()
            falso = subprocess.CompletedProcess([], 0, stdout="del-llavero\n", stderr="")
            with mock.patch.object(m.subprocess, "run", return_value=falso) as run:
                self.assertEqual(m.leer_llave(), "del-llavero")
            self.assertEqual(run.call_args[0][0][0], "/usr/bin/security")

    def test_modo_prueba_nunca_abre_el_llavero_real(self):
        for binario in ("/usr/bin/security", "security", "/usr/bin/./security"):
            env = {"SCRAPINGDOG_SECURITY_BIN": binario, "SCRAPINGDOG_API_BASE": "http://127.0.0.1:1", "PATH": "/usr/bin"}
            with self.subTest(binario=binario), mock.patch.dict(os.environ, env, clear=True):
                m = cargar()
                with mock.patch.object(m.subprocess, "run", side_effect=AssertionError("llavero real")):
                    with self.assertRaises(m.Salida) as c:
                        m.leer_llave()
                self.assertEqual(c.exception.codigo, 64)

    def test_en_windows_y_linux_frena_sin_traza(self):
        for sistema in ("win32", "linux"):
            codigo = ("import runpy,sys; sys.platform=%r; sys.modules['fcntl']=None; sys.modules['pwd']=None; "
                      "runpy.run_path(%r, run_name='__main__')" % (sistema, SD))
            r = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, timeout=60)
            txt = r.stderr.decode("utf-8", "replace")
            self.assertEqual(r.returncode, 64, txt)
            self.assertIn("solo en Mac", txt)
            self.assertNotIn("Traceback", txt)

    def test_los_mensajes_muestran_la_ruta_real_y_la_skill_la_nombra(self):
        self.anotar(500)
        _, _, err = self.pedir()
        self.assertIn(os.path.realpath(SD), err)
        with open(os.path.join(AQUI, "..", "..", "SKILL.md"), encoding="utf-8") as f:
            txt = f.read()
        self.assertTrue(txt.startswith("---\nname: usar-scrapingdog\n"))
        self.assertIn("**Disparador:**", txt)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/skills/usar-scrapingdog/scripts/scrapingdog", txt)
        self.assertNotIn(".claude/scripts", txt)


if __name__ == "__main__":
    unittest.main()
