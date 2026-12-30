"""Pruebas de saldos-ia.py (saldos de las IA de pago por uso de CADA persona, para el panel y el radar).

Sin gastar ni tocar llaves reales: servidor falso en 127.0.0.1 y llaves de prueba por variable (el programa solo las acepta
hacia 127.0.0.1). Carpetas temporales para todo.

Correr desde la raíz del repo:
    python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_saldos_ia.py" -v
"""
import importlib.util
import json
import os
import stat
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

socket.getfqdn = lambda nombre="": nombre or "localhost"      # el servidor de mentira pregunta el nombre de la máquina al abrirse: en las Mac de GitHub tarda 35 segundos

SCRIPTS = Path(__file__).resolve().parent.parent
PROGRAMA = SCRIPTS / "saldos-ia.py"
LLAVE_PX = "pplx-" + "Prueba1234" * 3
LLAVE_OR = "sk-or-v1-" + "prueba" * 6


class Servidor:
    """Responde lo que diga `respuestas[ruta]` = (código, cuerpo, cabeceras) y anota cada pedido."""

    def __init__(self):
        self.respuestas = {}
        self.pedidos = []
        dueño = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _responder(self):
                n = int(self.headers.get("content-length") or 0)
                cuerpo = self.rfile.read(n) if n else b""
                ruta = self.path.split("?")[0]
                dueño.pedidos.append((self.command, ruta, dict(self.headers), cuerpo))
                codigo, texto, cab = dueño.respuestas.get(ruta, (404, "{}", {}))
                self.send_response(codigo)
                for k, v in cab.items():
                    self.send_header(k, v)
                self.send_header("content-type", "application/json")
                self.end_headers()
                self.wfile.write(texto.encode())

            do_GET = do_POST = _responder

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def cerrar(self):
        self.srv.shutdown()
        self.srv.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="saldos-ia-"))
        self.casa = self.tmp / "casa"
        self.casa.mkdir()
        self.cerebro = self.casa / ".cerebro"
        self.config = self.casa / ".claude"
        self.srv = Servidor()
        self.env = {"HOME": str(self.casa), "USERPROFILE": str(self.casa), "CEREBRO_HOME": str(self.cerebro),
                    "CLAUDE_CONFIG_DIR": str(self.config), "SALDOS_IA_PRUEBA_URL": self.srv.url,
                    "SALDOS_IA_CODEX_DIR": str(self.casa / ".codex" / "sessions")}
        for k in ("SALDOS_IA_CLAVE_PERPLEXITY", "SALDOS_IA_CLAVE_OPENROUTER"):
            os.environ.pop(k, None)
        self.p = mock.patch.dict(os.environ, self.env)
        self.p.start()
        self.m = self.cargar()

    def tearDown(self):
        self.p.stop()
        self.srv.cerrar()

    def cargar(self):
        spec = importlib.util.spec_from_file_location("saldos_ia_prueba", str(PROGRAMA))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def resumen(self):
        return json.loads((self.cerebro / "saldos-ia.json").read_text(encoding="utf-8"))

    def todo_el_texto(self):
        return "".join(p.read_text(encoding="utf-8", errors="replace") for p in self.cerebro.rglob("*") if p.is_file())


class SinLlaves(Base):
    def test_computadora_nueva_sin_llaves_no_falla_y_deja_solo_claude(self):
        prov = self.m.leer()
        self.assertEqual(set(prov), {"claude"})
        d = self.resumen()
        self.assertEqual(d["escritor"], "metodo/saldos-ia")
        self.assertEqual(d["proveedores"]["claude"]["texto"], "sin uso de claude-api en esta computadora")
        self.assertEqual(self.srv.pedidos, [], "sin llaves no se llama a nadie")
        linea = self.m.linea(prov)
        for n in ("Gemini API sin dato", "OpenRouter sin dato", "Perplexity sin dato"):
            self.assertIn(n, linea)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE((self.cerebro / "saldos-ia.json").stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.cerebro.stat().st_mode), 0o700)

    def test_no_crea_el_archivo_de_limites_de_claude_api(self):
        self.m.leer()
        self.assertFalse((self.config / "metodo" / "claude-api.json").exists())

    def test_modo_prueba_solo_hacia_127(self):
        env = dict(os.environ, SALDOS_IA_PRUEBA_URL="http://ejemplo.com")
        r = subprocess.run([sys.executable, "-I", str(PROGRAMA), "estado"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("127.0.0.1", r.stdout)

    def test_consola_de_windows_cp1252_no_lo_hace_caer(self):
        # En Windows la salida es cp1252: sin forzar UTF-8, el «✗» tiraba UnicodeEncodeError y no se veía nada.
        env = dict(os.environ, SALDOS_IA_PRUEBA_URL="http://ejemplo.com", PYTHONIOENCODING="cp1252")
        r = subprocess.run([sys.executable, str(PROGRAMA), "estado"], env=env, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn(b"UnicodeEncodeError", r.stderr)
        self.assertIn("127.0.0.1", r.stdout.decode("utf-8"))


class ConLlaves(Base):
    def test_perplexity_con_credito_openrouter_con_saldo_y_la_llave_nunca_queda_escrita(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        os.environ["SALDOS_IA_CLAVE_OPENROUTER"] = LLAVE_OR
        self.srv.respuestas["/v1/responses"] = (400, json.dumps({"error": {"message": "validation failed: model is required"}}), {})
        self.srv.respuestas["/api/v1/credits"] = (200, json.dumps({"data": {"total_credits": 25, "total_usage": 6.03}}), {})
        prov = self.m.leer()
        self.assertEqual(prov["perplexity"]["estado"], "ok")
        self.assertEqual(prov["openrouter"]["estado"], "ok")
        self.assertAlmostEqual(prov["openrouter"]["saldo"], 18.97)
        self.assertEqual(prov["openrouter"]["base_usd"], 25.0)
        # El pedido a Perplexity es el inválido a propósito (cuerpo vacío): no se cobra.
        px = [p for p in self.srv.pedidos if p[1] == "/v1/responses"][0]
        self.assertEqual(px[0], "POST")
        self.assertEqual(json.loads(px[3]), {})
        texto = self.todo_el_texto()
        self.assertNotIn(LLAVE_PX, texto)
        self.assertNotIn(LLAVE_OR, texto)

    def test_perplexity_agotado_y_el_mensaje_del_servidor_no_trae_la_llave(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        cuerpo = {"error": {"message": "insufficient_quota for key %s, add credits" % LLAVE_PX, "type": "insufficient_quota"}}
        self.srv.respuestas["/v1/responses"] = (401, json.dumps(cuerpo), {})
        prov = self.m.leer()
        self.assertEqual(prov["perplexity"]["estado"], "agotado")
        self.assertNotIn(LLAVE_PX, self.todo_el_texto())

    def test_llave_rechazada_queda_sin_dato(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        self.srv.respuestas["/v1/responses"] = (401, json.dumps({"error": {"message": "invalid_api_key"}}), {})
        prov = self.m.leer()
        self.assertEqual(prov["perplexity"]["estado"], "sin dato")

    def test_no_sigue_redirecciones_para_no_reenviar_la_llave(self):
        os.environ["SALDOS_IA_CLAVE_OPENROUTER"] = LLAVE_OR
        self.srv.respuestas["/api/v1/credits"] = (302, "{}", {"location": self.srv.url + "/robado"})
        prov = self.m.leer()
        self.assertEqual(prov["openrouter"]["estado"], "sin dato")
        self.assertNotIn("/robado", [p[1] for p in self.srv.pedidos])

    def test_sin_conexion_queda_sin_dato_sin_error(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        self.srv.cerrar()
        prov = self.m.leer()
        self.assertEqual(prov["perplexity"]["estado"], "sin dato")
        self.srv = Servidor()   # tearDown cierra uno vivo

    def test_barra_compara_contra_lo_cargado(self):
        # Antes la base era el saldo mismo: la barra daba siempre 100 %.
        est = lambda: json.loads(self.m.estado_ruta().read_text() if hasattr(self.m.estado_ruta(), "read_text") else open(self.m.estado_ruta()).read())["perplexity"]
        self.assertEqual(self.m.anotar_saldo("perplexity", "20", "2026-11-01"), 0)
        self.assertEqual(self.m.anotar_saldo("perplexity", "19,49"), 0)
        self.assertEqual(est()["cargado_usd"], 20.0)
        self.assertEqual(self.m.main(["saldo", "perplexity", "10", "--cargado", "25"]), 0)
        self.assertEqual(est()["cargado_usd"], 25.0)
        self.m.anotar_saldo("perplexity", "40")   # lectura más alta = recarga
        self.assertEqual(est()["cargado_usd"], 40.0)
        for malo in ("inf", "nan", "-5", "0", "9999999", "abc"):
            self.assertEqual(self.m.anotar_saldo("perplexity", "10", None, malo), 1, malo)
        self.assertEqual(est()["cargado_usd"], 40.0)   # lo malo no pisó lo guardado
        self.m.anotar_saldo("perplexity", "10", None, "50")
        prov = self.m.resumir()
        self.assertEqual(prov["perplexity"]["base_usd"], 50.0)

    def test_saldo_de_perplexity_anotado_a_mano_y_gasto_de_30_dias(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        self.srv.respuestas["/v1/responses"] = (400, "{}", {})
        ahora = time.time()
        g = self.config / "metodo" / "perplexity-gasto.jsonl"
        g.parent.mkdir(parents=True)
        g.write_text("\n".join(json.dumps({"ts": ahora - i * 3600, "costo_usd": 0.25, "ok": True}) for i in range(4)) + "\nroto\n")
        self.assertEqual(self.m.anotar_saldo("perplexity", "17,50"), 0)
        prov = self.m.leer()
        self.assertEqual(prov["perplexity"]["saldo"], 17.5)
        self.assertEqual(prov["perplexity"]["base_usd"], 17.5)
        self.assertEqual(prov["perplexity"]["base_fuente"], "cargados")
        self.assertIn("gastó ~US$1.00 en 30 días · 4 consultas", prov["perplexity"]["detalle"])
        self.assertEqual(self.m.anotar_saldo("openrouter", "3"), 1)
        self.assertEqual(self.m.anotar_saldo("perplexity", "abc"), 1)


class Revision(Base):
    def test_si_perplexity_acepta_el_pedido_vacio_se_suspende_y_no_se_repite(self):
        os.environ["SALDOS_IA_CLAVE_PERPLEXITY"] = LLAVE_PX
        self.srv.respuestas["/v1/responses"] = (200, "{}", {})
        self.assertEqual(self.m.leer()["perplexity"]["estado"], "sin dato")
        self.m.leer()
        self.assertEqual(len([p for p in self.srv.pedidos if p[1] == "/v1/responses"]), 1, "suspendida: no se vuelve a pedir")
        self.assertEqual(self.m.main(["reactivar", "perplexity"]), 0)
        self.m.leer()
        self.assertEqual(len([p for p in self.srv.pedidos if p[1] == "/v1/responses"]), 2)

    def test_cerebro_home_relativo_no_escribe_en_la_carpeta_del_proyecto(self):
        os.environ["CEREBRO_HOME"] = "relativa"
        self.assertEqual(self.m.cerebro(), self.casa / ".cerebro")

    def test_el_candado_ajeno_no_se_borra(self):
        self.cerebro.mkdir()
        (self.cerebro / "saldos-ia.candado").write_text("otro.123")
        self.m.soltar_candado(self.m.MARCA_CANDADO)
        self.assertTrue((self.cerebro / "saldos-ia.candado").exists())
        self.m.soltar_candado("otro.123")
        self.assertFalse((self.cerebro / "saldos-ia.candado").exists())


class ClaudeApi(Base):
    def test_gastado_hoy_y_en_el_mes_y_estimado_del_credito_anotado(self):
        base = self.config / "metodo"
        (base / "claude-api").mkdir(parents=True)
        (base / "claude-api.json").write_text(json.dumps({"credito_usd": 20, "tope_corrida_usd": 5, "tope_diario_usd": 20}))
        hoy = time.strftime("%Y-%m-%dT10:00:00")
        regs = [
            {"fecha": hoy, "usd": 1.25, "modelo": "claude-haiku-5-5"},
            {"fecha": "2001-01-15T10:00:00", "usd": 2.0},
            {"tipo": "reserva", "id": "r1", "fecha": hoy, "usd": 3.0},           # cerrada: no cuenta
            {"fecha": hoy, "usd": 0.5, "reserva": "r1"},
            {"tipo": "reserva", "id": "r2", "fecha": hoy, "usd": 0.75},          # abierta: cuenta su peor caso
        ]
        (base / "claude-api" / "gasto.jsonl").write_text("\n".join(json.dumps(r) for r in regs) + "\n{roto\n")
        c = self.m.leer()["claude"]
        self.assertEqual(c["local_hoy_usd"], 2.5)
        self.assertEqual(c["local_mes_usd"], 2.5)
        self.assertEqual(c["saldo_estimado_usd"], 15.5)
        self.assertEqual(c["base_usd"], 20.0)
        self.assertGreater(c["valido_hasta_epoch"], time.time())


class Codex(Base):
    def escribir_registro(self, lineas):
        d = self.casa / ".codex" / "sessions" / "2026" / "12" / "04"
        d.mkdir(parents=True)
        (d / "r.jsonl").write_text("\n".join(lineas) + "\n")

    def test_cupo_de_codex_desde_sus_registros(self):
        ahora = int(time.time())
        rl = {"primary": {"used_percent": 91.0, "window_minutes": 300, "resets_at": ahora + 3600},
              "secondary": {"used_percent": 20.0, "window_minutes": 10080, "resets_at": ahora + 86400}}
        self.escribir_registro([json.dumps({"timestamp": "2026-12-04T10:00:00.000Z", "payload": {"rate_limits": rl}})])
        self.m.leer()
        c = json.loads((self.cerebro / "cupo-codex.json").read_text())
        self.assertEqual(c["five_hour"]["pct"], 91)
        self.assertEqual(c["seven_day"]["pct"], 20)
        self.assertEqual(c["escritor"], "metodo/saldos-ia")

    def test_ventana_ya_renovada_no_cuenta(self):
        ahora = int(time.time())
        rl = {"primary": {"used_percent": 99.0, "window_minutes": 300, "resets_at": ahora - 60}}
        self.escribir_registro([json.dumps({"payload": {"rate_limits": rl}})])
        self.m.leer()
        self.assertFalse((self.cerebro / "cupo-codex.json").exists())


class NoPisaLoAjeno(Base):
    def test_saldos_y_cupo_de_otro_programa_no_se_tocan(self):
        self.cerebro.mkdir()
        ajeno = json.dumps({"generado_epoch": 1, "proveedores": {"gemini": {"estado": "ok"}}})
        (self.cerebro / "saldos-ia.json").write_text(ajeno)
        (self.cerebro / "cupo-codex.json").write_text('{"ts": 1, "pct": 5}')
        self.assertIsNone(self.m.leer())
        self.assertEqual((self.cerebro / "saldos-ia.json").read_text(), ajeno)
        self.assertEqual((self.cerebro / "cupo-codex.json").read_text(), '{"ts": 1, "pct": 5}')
        self.assertIn("otro programa", self.m.linea(None))
        self.assertEqual(self.m.auto(), 0)
        self.assertFalse((self.cerebro / "saldos-ia.candado").exists(), "con archivo ajeno, auto no lanza nada")


class Auto(Base):
    def test_auto_lanza_una_vez_en_segundo_plano_y_despues_espera_30_min(self):
        with mock.patch.object(self.m.subprocess, "Popen") as popen:
            self.assertEqual(self.m.auto(), 0)
            self.assertEqual(self.m.auto(), 0)      # el candado frena la segunda sesión que abre a la vez
            self.assertEqual(popen.call_count, 1)
            args, kw = popen.call_args
            self.assertIn("leer", args[0])
            self.assertIn("--silencioso", args[0])
            self.assertEqual(kw["stdout"], subprocess.DEVNULL)
        (self.cerebro / "saldos-ia.candado").unlink()
        self.m.leer()
        with mock.patch.object(self.m.subprocess, "Popen") as popen:
            self.m.auto()
            self.assertEqual(popen.call_count, 0, "recién leído: no vuelve a consultar")

    def test_auto_de_verdad_no_imprime_nada_y_deja_el_archivo(self):
        r = subprocess.run([sys.executable, "-I", str(PROGRAMA), "auto"], env=dict(os.environ), capture_output=True,
                           text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.cerebro.stat().st_mode), 0o700, "la carpeta nace cerrada aunque la cree el candado")
        for _ in range(100):
            if (self.cerebro / "saldos-ia.json").exists() and not (self.cerebro / "saldos-ia.candado").exists():
                break
            time.sleep(0.1)
        self.assertTrue((self.cerebro / "saldos-ia.json").exists())
        self.assertFalse((self.cerebro / "saldos-ia.candado").exists())


class Disparador(unittest.TestCase):
    def test_hooks_de_apertura_y_de_fin_de_turno(self):
        hooks = json.loads((SCRIPTS.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        for evento in ("SessionStart", "Stop"):
            cmds = [h["command"] for g in hooks[evento] for h in g["hooks"]]
            self.assertTrue(any("saldos-ia.py\" auto" in c for c in cmds), evento)


if __name__ == "__main__":
    unittest.main()
