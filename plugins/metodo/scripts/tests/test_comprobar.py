#!/usr/bin/env python3
"""Pruebas de comprobar.py. En carpetas temporales: no se llama a ninguna IA ni se toca nada real.
Correr desde la raíz del repo: python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_comprobar.py" -v"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
SID = "sesion-prueba"
NT = os.name == "nt"


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


class Charla:
    """Arma un transcript como el de Claude Code."""

    def __init__(self, ruta):
        self.ruta, self.t, self.n = Path(ruta), time.time() - 3000, 0
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text("", encoding="utf-8")

    def renglon(self, d):
        self.t += 1
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(d, timestamp=iso(self.t)), ensure_ascii=False) + "\n")

    def accion(self, nombre, ti, salida="ok", error=False):
        self.n += 1
        i = "t%d" % self.n
        self.renglon({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": nombre, "input": ti}]}})
        self.renglon({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": salida, "is_error": error}]}})

    def bash(self, cmd, salida="ok", error=False):
        self.accion("Bash", {"command": cmd}, salida, error)

    def editar(self, ruta, error=False):
        self.accion("Edit", {"file_path": ruta}, error=error)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="comprobar-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.d), True)
        self.cfg = self.d / "cfg"
        self.estado = self.cfg / "state" / "comprobar"
        self.repo = self.d / "repo"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / "a.py").write_text("x = 1\n", encoding="utf-8")
        self.scripts = SCRIPTS
        self.env = dict(os.environ, HOME=str(self.d), USERPROFILE=str(self.d), CLAUDE_CONFIG_DIR=str(self.cfg),
                        PORTERO_ESTADO=str(self.cfg / "state" / "portero"), CLAUDE_CODE_SESSION_ID=SID, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                        PORTERO_ELEGIDOR_OFF="1", CLAUDE_CODE_ENTRYPOINT="cli")       # sin pregunta: decide el contador
        self.charla = Charla(self.cfg / "projects" / "p" / (SID + ".jsonl"))

    def correr(self, args, entrada="", **env):
        r = subprocess.run([sys.executable, str(self.scripts / "comprobar.py")] + args, input=entrada.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(self.env, **env), timeout=90)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def prender(self):
        self.estado.mkdir(parents=True, exist_ok=True)
        (self.estado / "modo").write_text("mirar\n", encoding="utf-8")

    def registro(self):
        ruta = self.estado / "registro.jsonl"
        return [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


class Cierre(Base):
    def cerrar(self, ultimo="Listo, quedó hecho.", fondo=(), **env):
        datos = {"session_id": SID, "transcript_path": str(self.charla.ruta), "cwd": str(self.repo), "hook_event_name": "Stop",
                 "last_assistant_message": ultimo, "background_tasks": list(fondo)}
        self.assertEqual(self.correr(["cierre"], json.dumps(datos), **env), (0, "", ""))
        r = self.registro()
        return r[-1] if r else None

    def trabajo(self, n):
        for i in range(n):
            self.charla.bash("git mv a%d b%d" % (i, i))

    def test_apagado_no_hace_nada(self):
        self.trabajo(12)
        self.assertIsNone(self.cerrar())
        self.assertFalse(self.estado.exists())

    def test_ocho_acciones_activan_y_siete_no(self):
        self.prender()
        self.trabajo(7)
        r = self.cerrar()
        self.assertEqual((r["activa"], r["motivo"], r["acciones"]), (False, "chico", 7))
        self.trabajo(1)
        r = self.cerrar()
        self.assertEqual((r["activa"], r["motivo"], r["tipo"]), (True, "acciones", "sistema"))

    def test_lo_ya_contado_no_se_vuelve_a_contar(self):
        self.prender()
        self.trabajo(8)
        self.assertTrue(self.cerrar()["activa"])
        self.trabajo(1)
        r = self.cerrar()
        self.assertEqual((r["activa"], r["acciones"]), (False, 1))

    def test_tres_archivos(self):
        self.prender()
        for n in ("a.md", "b.md", "c.md"):
            self.charla.editar(str(self.repo / n))
        r = self.cerrar()
        self.assertEqual((r["motivo"], r["tipo"], r["archivos"]), ("archivos", "documento", 3))

    def test_archivos_que_edito_un_ayudante(self):
        self.prender()
        self.charla.accion("Agent", {"subagent_type": "python-pro", "prompt": "x"})
        reg = self.cfg / "state" / "ediciones"
        reg.mkdir(parents=True)
        (reg / (SID + ".jsonl")).write_text("".join(json.dumps({"t": time.time(), "p": str(self.repo / n), "h": "Edit"}) + "\n" for n in "xyz"), encoding="utf-8")
        self.assertEqual(self.cerrar()["motivo"], "archivos")

    def test_solo_leer_y_fallidas_no_cuentan(self):
        self.prender()
        for _ in range(12):
            self.charla.bash("cat a.py")
        self.charla.editar(str(self.repo / "a.py"), error=True)
        self.assertEqual(self.cerrar()["motivo"], "solo-lectura")

    def test_pregunta(self):
        self.prender()
        self.trabajo(9)
        self.assertEqual(self.cerrar(ultimo="¿Querés que lo publique ahora?")["motivo"], "pregunta")

    def test_servidor_prendido_no_apaga_y_ayudante_si(self):
        self.prender()
        self.trabajo(9)
        self.assertEqual(self.cerrar(fondo=[{"type": "subagent", "status": "running"}])["motivo"], "ayudante-trabajando")
        self.assertTrue(self.cerrar(fondo=[{"type": "shell", "status": "running"}, {"type": "monitor", "status": "running"}])["activa"])

    def codigo(self):
        for n in ("a.py", "b.py", "c.py"):
            self.charla.editar(str(self.repo / n))

    def test_pruebas_en_verde_cuentan(self):
        self.prender()
        self.codigo()
        self.charla.bash("python3 -m unittest discover -s tests", "Ran 4 tests\nOK")
        self.charla.bash("git commit -am listo")
        self.assertEqual(self.cerrar()["motivo"], "pruebas-en-verde")

    def test_pruebas_que_no_alcanzan(self):
        for cmd, salida, error, extra in (("pytest", "1 failed", True, ""), ("pytest | tail -1", "1 failed, 3 passed", False, ""),
                                          ("pytest", "OK", False, "cambio"), ("pytest", "OK", False, "documento")):
            with self.subTest(cmd=cmd, salida=salida, extra=extra):
                shutil.rmtree(str(self.estado), True)
                self.prender()
                self.charla = Charla(self.charla.ruta)
                self.codigo()
                if extra == "documento":
                    self.charla.editar(str(self.repo / "LEEME.md"))
                self.charla.bash(cmd, salida, error)
                if extra == "cambio":
                    self.charla.editar(str(self.repo / "a.py"))
                self.assertTrue(self.cerrar()["activa"])

    def test_pruebas_no_tapan_otras_acciones(self):
        for antes, prueba in ((("mcp__x__send_message", {}), "pytest"), (("Bash", {"command": "git push"}), "pytest"),
                              (None, "pytest && sed -i s/a/b/ a.py"), (None, "pytest; mv a.py b.py")):
            with self.subTest(prueba=prueba, antes=antes):
                shutil.rmtree(str(self.estado), True)
                self.prender()
                self.charla = Charla(self.charla.ruta)
                self.codigo()
                if antes:
                    self.charla.accion(*antes)
                self.charla.bash(prueba, "OK")
                self.assertTrue(self.cerrar()["activa"])
        shutil.rmtree(str(self.estado), True)
        self.prender()
        self.charla = Charla(self.charla.ruta)
        self.codigo()
        self.charla.bash("cd /r && pytest -q 2>&1 | tail -5", "3 passed")
        self.assertEqual(self.cerrar()["motivo"], "pruebas-en-verde")

    def test_unir_a_main_cuenta_y_mirarlo_no(self):
        self.prender()
        self.trabajo(9)
        self.charla.bash("cat plugins/unir-a-main")
        self.assertTrue(self.cerrar()["activa"])
        self.trabajo(9)
        self.charla.bash("cd /x && ~/.claude/scripts/unir-a-main", "Unido ✓")
        self.assertEqual(self.cerrar()["motivo"], "unido")

    def test_veredicto_propio_y_despues_vence(self):
        self.prender()
        self.trabajo(9)
        sesion = self.estado / "sesiones"
        sesion.mkdir(parents=True)
        (sesion / (SID + ".json")).write_text(json.dumps({"veredicto_ts": self.charla.t + 1}), encoding="utf-8")
        self.assertEqual(self.cerrar()["motivo"], "ya-comprobado")
        self.charla.t += 100
        self.trabajo(8)
        r = self.cerrar()
        self.assertEqual((r["activa"], r["acciones"]), (True, 8))

    def test_la_revision_no_es_trabajo(self):
        self.prender()
        self.trabajo(7)
        self.charla.bash('python3 "/p/comprobar.py" revisar --carpeta . --pedido p.txt')
        self.charla.accion("Agent", {"subagent_type": "metodo:comprobador", "prompt": "x"})
        self.assertEqual(self.cerrar()["acciones"], 7)

    def test_grave_activa_aunque_sea_chico(self):
        self.prender()
        pend = self.cfg / "state" / "portero" / "pendientes"
        pend.mkdir(parents=True)
        (pend / (SID + "--reparto.json")).write_text(json.dumps({"grave": True, "fila": "calcular"}), encoding="utf-8")
        self.charla.editar(str(self.repo / "gastos.csv"))
        r = self.cerrar()
        self.assertEqual((r["activa"], r["motivo"], r["tipo"]), (True, "delicado", "cuentas"))

    def test_charla_grande_dentro_del_tope(self):
        self.prender()
        self.trabajo(3)
        for _ in range(30):
            self.charla.renglon({"type": "assistant", "message": {"content": [{"type": "text", "text": "z" * 1000000}]}})
        self.trabajo(8)
        t0 = time.time()
        r = self.cerrar()
        self.assertLess(time.time() - t0, 15)
        self.assertTrue(r["activa"])

    def test_sin_tiempo_es_no_medido(self):
        self.prender()
        self.trabajo(3)
        r = self.cerrar(COMPROBAR_TOPE_LECTURA="0")
        self.assertEqual((r["activa"], r["motivo"]), (False, "no-medido"))

    def test_el_registro_no_guarda_texto_ni_rutas(self):
        self.prender()
        for n in ("secreto-uno.md", "secreto-dos.md", "secreto-tres.md"):
            self.charla.editar(str(self.repo / n))
        self.cerrar(ultimo="frase privada")
        crudo = (self.estado / "registro.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("secreto", crudo)
        self.assertNotIn("frase", crudo)
        if not NT:
            self.assertEqual((self.estado / "registro.jsonl").stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.estado.joinpath("sesiones").stat().st_mode & 0o777, 0o700)

    def test_entrada_rota_no_frena(self):
        self.prender()
        self.assertEqual(self.correr(["cierre"], "esto no es json"), (0, "", ""))
        self.assertEqual(self.registro()[-1]["evento"], "error")

    # La limpieza de lo viejo solo toca lo propio, y un archivo de sesión dañado no deja a la sesión sin medir.
    def viejo(self, ruta):
        ruta.write_text("{}", encoding="utf-8")
        os.utime(str(ruta), (time.time() - 30 * 86400,) * 2)
        return ruta

    def test_borra_solo_sus_archivos_viejos(self):
        self.prender()
        self.trabajo(9)
        d = self.estado / "sesiones"
        d.mkdir()
        propio, ajeno = self.viejo(d / "otra.json"), self.viejo(d / "notas.txt")
        self.assertTrue(self.cerrar()["activa"])
        self.assertEqual((propio.exists(), ajeno.exists()), (False, True))

    @unittest.skipIf(NT, "enlaces simbólicos")
    def test_no_sigue_un_enlace(self):
        self.prender()
        self.trabajo(9)
        otra = self.d / "otra-carpeta"
        otra.mkdir()
        ajeno = self.viejo(otra / "ajeno.json")
        os.symlink(str(otra), str(self.estado / "sesiones"))
        self.cerrar()
        self.assertEqual([x.name for x in otra.iterdir()], [ajeno.name])

    def test_sesion_danada_se_mide_igual(self):
        self.prender()
        self.trabajo(9)
        d = self.estado / "sesiones"
        d.mkdir()
        (d / (SID + ".json")).write_text('{"contado_ts": "x", "veredicto_ts": []}', encoding="utf-8")
        self.assertTrue(self.cerrar()["activa"])


class Importa(Base):
    """Al cerrar se le pregunta a Claude (acá, uno de mentira que anota lo que le llegó) si el trabajo vale una revisión."""

    def setUp(self):
        super().setUp()
        self.visto = self.d / "visto.json"
        self.falso = self.d / "claude.py"
        self.falso.write_text("import json, os, sys\n"
                              "json.dump({'args': sys.argv[1:], 'ficha': sys.stdin.buffer.read().decode('utf-8')}, open(%r, 'w'))\n"
                              "r = os.environ['FALSO_RESPUESTA']\n"
                              "sys.exit(3) if r == 'ROTO' else print(json.dumps({'result': r}))\n" % str(self.visto), encoding="utf-8")
        self.env.update(PORTERO_ELEGIDOR_OFF="", PORTERO_CLAUDE=str(self.falso))
        self.prender()
        self.pedir("Armá la propuesta para el cliente")

    def pedir(self, texto):
        self.charla.renglon({"type": "user", "message": {"content": texto}})

    def preguntar(self, respuesta, ultimo="Listo, quedó hecho.", **env):
        n = len(self.registro())
        self.correr(["cierre"], json.dumps({"session_id": SID, "transcript_path": str(self.charla.ruta), "cwd": str(self.repo), "hook_event_name": "Stop",
                                            "last_assistant_message": ultimo}), FALSO_RESPUESTA=respuesta, **env)
        fin = time.time() + 30
        while len(self.registro()) == n and time.time() < fin:
            time.sleep(0.1)
        self.assertGreater(len(self.registro()), n, "el cierre no quedó anotado")
        return self.registro()[-1]

    def test_una_sola_accion_importante(self):
        self.charla.bash("mover-datos --todo")
        r = self.preguntar("SI")
        self.assertEqual((r["activa"], r["motivo"], r["contador"], r["acciones"]), (True, "importa", False, 1))
        d = json.loads(self.visto.read_text(encoding="utf-8"))
        self.assertIn("PEDIDO: Armá la propuesta para el cliente", d["ficha"])
        self.assertIn("- Bash: mover-datos --todo", d["ficha"])
        self.assertIn("MENSAJE FINAL: Listo, quedó hecho.", d["ficha"])
        self.assertEqual(d["args"][d["args"].index("--tools") + 1], "")
        for x in ("--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(x, d["args"])

    def test_muchas_acciones_sin_importancia(self):
        for n in range(9):
            self.charla.bash("mover-cosa %d" % n)
        r = self.preguntar("No.")
        self.assertEqual((r["activa"], r["motivo"], r["contador"]), (False, "no-importa", True))

    def test_sin_respuesta_decide_el_contador(self):
        for respuesta in ("ROTO", "depende", ""):
            with self.subTest(respuesta=respuesta):
                for n in range(9):
                    self.charla.bash("mover-cosa %d" % n)
                r = self.preguntar(respuesta)
                self.assertEqual((r["activa"], r["motivo"]), (True, "acciones"))
                self.assertTrue(r["sin_respuesta"])

    def test_lo_que_sale_hacia_afuera_va_sin_preguntar(self):
        self.charla.accion("mcp__x__outlook_send_mail", {"to": "a"})
        self.assertEqual(self.preguntar("NO")["motivo"], "envio")
        self.assertFalse(self.visto.exists())
        sys.path.insert(0, str(SCRIPTS))
        import comprobar_cierre as M
        for nombre, ti, que in (("mcp__x__send_message", {}, "envio"), ("mcp__x__reply", {}, "envio"), ("mcp__x__create_draft", {}, ""), ("mcp__x__get_sent", {}, ""),
                                ("mcp__ccd_session_mgmt__send_message", {}, ""), ("SendMessage", {}, ""), ("mcp__v__request_promote", {}, "publicacion"),
                                ("Bash", {"command": "cd web && npx vercel --prod"}, "publicacion"), ("Bash", {"command": "vercel ls"}, ""), ("Bash", {"command": "A=1 B=2 vercel --prod"}, "publicacion"),
                                ("Bash", {"command": "echo 'npm publish'"}, ""),
                                ("Bash", {"command": "git commit -m \"x; npm publish\""}, ""), ("Bash", {"command": "  vercel --prod"}, "publicacion")):
            self.assertEqual(M.sale_afuera(nombre, ti), que, (nombre, ti))
        t = time.time()
        M.sale_afuera("mcp__x__publish" + "_a" * 20000 + "-!", {})
        self.assertLess(time.time() - t, 1)

    def test_un_envio_cuenta_aunque_cierre_preguntando_o_unido(self):
        self.charla.accion("mcp__x__send_message", {"to": "a"})
        self.assertEqual(self.preguntar("NO", ultimo="¿Algo más?")["motivo"], "envio")
        self.charla.accion("mcp__x__send_message", {"to": "a"})
        self.charla.bash("unir-a-main --revisado-por x")
        self.assertEqual(self.preguntar("NO")["motivo"], "envio")

    def test_lo_mismo_dos_veces_se_pregunta_una(self):
        self.charla.bash("mover-cosa")
        self.assertEqual(self.preguntar("NO")["motivo"], "no-importa")
        self.visto.unlink()
        entrada = json.dumps({"session_id": SID, "transcript_path": str(self.charla.ruta), "hook_event_name": "Stop", "last_assistant_message": "Listo, quedó hecho."})
        self.correr(["cierre"], entrada, FALSO_RESPUESTA="SI")
        time.sleep(1)
        self.assertFalse(self.visto.exists())
        self.assertEqual(len(self.registro()), 1)
        self.assertEqual(self.preguntar("SI", ultimo="Ahora sí, entregado.")["motivo"], "importa")

    def test_la_consulta_no_se_mira_a_si_misma(self):
        self.charla.bash("mover-cosa")
        self.correr(["cierre"], json.dumps({"session_id": SID, "transcript_path": str(self.charla.ruta), "hook_event_name": "Stop"}), FALSO_RESPUESTA="SI", COMPROBAR_OFF="1")
        time.sleep(0.5)
        self.assertEqual((self.registro(), self.visto.exists()), ([], False))

    def test_sin_charla_queda_anotado(self):
        self.charla.ruta.unlink()
        self.assertEqual(self.preguntar("SI")["motivo"], "no-medido")

    def test_claves_partidas_o_dichas(self):
        sys.path.insert(0, str(SCRIPTS))
        import comprobar_importa as I
        for texto, charla in (("x" * 80 + " gh" + "p_" + "A1b2" * 9, False), ("PGPASS" + "WORD=abc12345 psql", False), ("curl https://ana:" + "clavesecreta@x.com", False),
                              ("mysql --pass" + "word hola1234", False), ("la clave es " + "hola1234", True),
                              ('{"pass' + 'word":"hola1234"}', False), ("curl -s -u ana:" + "hola https://x.com", False), ("mysql -u ana -p" + "hola1234", False)):
            self.assertTrue(I.con_clave(texto, charla), texto[:20])
        for texto in ("python3 pruebas.py --tope 3", "curl -s https://x.com:8080/a", "mkdir -p carpeta", "https://x.com/a?b=1", "echo $TOKEN", "export TOKEN=$OTRO"):
            self.assertFalse(I.con_clave(texto), texto)
        self.charla.accion("Bash", {"command": "y" * 80 + " gh" + "p_" + "A1b2" * 9})
        self.assertEqual(self.preguntar("SI")["motivo"], "chico")
        self.assertFalse(self.visto.exists())

    def test_una_clave_no_se_pregunta(self):
        self.charla.bash("mover-cosa")
        r = self.preguntar("SI", ultimo="quedó -----BEGIN " + "PRIVATE KEY-----")
        self.assertEqual((r["activa"], r["motivo"]), (False, "chico"))
        self.assertFalse(self.visto.exists())

    def test_termina_preguntando_o_ya_contado_no_gasta(self):
        self.charla.bash("mover-cosa")
        self.assertEqual(self.preguntar("SI", ultimo="¿Lo publico?")["motivo"], "pregunta")
        self.assertFalse(self.visto.exists())
        self.assertEqual(self.preguntar("SI")["motivo"], "importa")
        self.visto.unlink()
        self.assertEqual(self.preguntar("SI")["motivo"], "solo-lectura")
        self.assertFalse(self.visto.exists(), "lo mismo no se pregunta dos veces")
        self.pedir("Ahora mandá el resumen")
        self.charla.bash("otra-cosa")
        self.assertEqual(self.preguntar("SI")["motivo"], "importa")
        texto = json.loads(self.visto.read_text(encoding="utf-8"))["ficha"]
        self.assertIn("otra-cosa", texto)
        self.assertNotIn("mover-cosa", texto)

    def test_los_avisos_no_son_el_pedido(self):
        self.charla.bash("mover-cosa")
        for aviso in ("<task-notification>terminó</task-notification>", "[SYSTEM NOTIFICATION] x", "Another Claude session sent a message: y"):
            self.pedir(aviso)
        self.preguntar("SI")
        self.assertIn("PEDIDO: Armá la propuesta", json.loads(self.visto.read_text(encoding="utf-8"))["ficha"])

    def test_nada_de_la_ficha_queda_escrito(self):
        self.pedir("PEDIDO-PRIVADO de Ana")
        self.charla.bash("accion-privada")
        self.preguntar("SI", ultimo="FINAL-PRIVADO")
        for raiz, _, archivos in os.walk(str(self.cfg / "state")):
            for a in archivos:
                texto = Path(raiz, a).read_text(encoding="utf-8", errors="replace")
                for x in ("PEDIDO-PRIVADO", "accion-privada", "FINAL-PRIVADO"):
                    self.assertNotIn(x, texto, a)


class Piezas(unittest.TestCase):
    def test_es_revision(self):
        sys.path.insert(0, str(SCRIPTS))
        import comprobar as C
        si = [("Agent", {"subagent_type": "metodo:comprobador"}), ("Bash", {"command": 'python3 "/p/comprobar.py" revisar --carpeta . --pedido p'}),
              ("Bash", {"command": "cd /r && python3 /p/comprobar.py veredicto --quien claude <<'F'\nCOMPROBADO: sí — a; b\nF"})]
        no = [("Agent", {"subagent_type": "python-pro"}), ("Bash", {"command": "python3 /p/comprobar.py revisar --carpeta . && rm -rf x"}),
              ("Bash", {"command": "cat comprobar.py"}), ("Write", {"file_path": "comprobar.py"})]
        self.assertEqual([C.es_revision(*x) for x in si + no], [True] * 3 + [False] * 4)

    def test_informe_cuenta_y_no_inventa(self):
        d = Path(tempfile.mkdtemp(prefix="comprobar-"))
        self.addCleanup(shutil.rmtree, str(d), True)
        (d / "state" / "comprobar").mkdir(parents=True)
        filas = [{"fecha": time.time(), "evento": "cierre", "activa": True, "motivo": "acciones", "tipo": "codigo"},
                 {"fecha": time.time(), "evento": "cierre", "activa": False, "motivo": "pregunta", "tipo": "codigo"},
                 {"fecha": time.time() - 30 * 86400, "evento": "cierre", "activa": True, "motivo": "acciones", "tipo": "codigo"}]
        (d / "state" / "comprobar" / "registro.jsonl").write_text("\n".join(map(json.dumps, filas)) + "\nroto\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPTS / "comprobar.py"), "informe"], stdout=subprocess.PIPE, env=dict(os.environ, CLAUDE_CONFIG_DIR=str(d), PYTHONUTF8="1"), timeout=30)
        sal = r.stdout.decode("utf-8")
        self.assertIn("Se habría activado: 1 de 2 cierres", sal)
        self.assertIn("pregunta 1", sal)


if __name__ == "__main__":
    unittest.main()
