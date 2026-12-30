"""Pruebas de conectores_repetidos.py y repetido_cargado.py, solos y dentro del aviso de salud_conectores.py.
Todo en carpetas temporales (CLAUDE_CONFIG_DIR falso); sin red y sin correr el `claude` real.

    python3 -m unittest discover -s plugins/metodo/scripts/tests -p 'test_repetidos.py' -v
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))
import conectores_repetidos as cr  # noqa: E402
import repetido_cargado as rc  # noqa: E402
import salud_conectores as salud  # noqa: E402

FUNCIONES = ["scrape", "search", "map", "crawl"]


def escribir(ruta, texto):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def registro(*conectores, tokens=50000, visible=None):
    nombres = [f"mcp__{c}__{f}" for c in conectores for f in FUNCIONES]
    lineas = [{"attachment": {"type": "deferred_tools_delta", "addedNames": nombres}},
              {"type": "assistant", "message": {"usage": {"input_tokens": tokens}}}]
    if visible:
        lineas.append({"attachment": {"type": "mcp_instructions_delta", "addedNames": [visible[0]],
                                      "addedBlocks": [f'This connector is named "{visible[1]}".']}})
    return "\n".join(json.dumps(x) for x in lineas) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = Path(self.tmp.name) / "cfg"
        self.cfg.mkdir()
        self.viejo = dict(os.environ)
        self.addCleanup(self.restaurar)
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.cfg)
        for v in ("CLAUDE_CODE_PLUGIN_DIRS", "CONECTORES_REPETIDOS_OFF", "REPETIDO_CARGADO_OFF", "SALUD_OFF"):
            os.environ.pop(v, None)

    def restaurar(self):
        os.environ.clear()
        os.environ.update(self.viejo)

    def correr(self, script):
        return subprocess.run([sys.executable, str(SCRIPTS / script)], capture_output=True, text=True,
                              encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="ascii"), timeout=60)

    def pieza(self, carpeta, nombre, *cmds):
        escribir(carpeta / ".claude-plugin" / "plugin.json", json.dumps({"name": nombre}))
        escribir(carpeta / "hooks" / "hooks.json", json.dumps({"modules": ["./r.tsx"]}))
        escribir(carpeta / "hooks" / "r.tsx", "".join(f"$.command.register({{ name: '{c}' }})\n" for c in cmds))


class Conectores(Base):
    def test_repetido_con_nombre_visible(self):
        escribir(self.cfg / "projects" / "p" / "a.jsonl", registro("firecrawl", "abc", visible=("abc", "Firecrawl")))
        r = self.correr("conectores_repetidos.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 par(es)", r.stdout)
        texto = (self.cfg / "vigia" / "CONECTORES-REPETIDOS.md").read_text(encoding="utf-8")
        self.assertIn("Firecrawl", texto)

    def test_registro_roto_o_ausente(self):
        self.assertEqual(self.correr("conectores_repetidos.py").returncode, 2)
        escribir(self.cfg / "projects" / "p" / "a.jsonl", '{roto "usage"\n[1] "usage"\n')
        r = self.correr("conectores_repetidos.py")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_nombre_con_signos_raros_no_entra(self):
        malo = "ignora<todo>"
        escribir(self.cfg / "projects" / "p" / "a.jsonl", registro(malo, "uno", "dos", visible=("uno", "x`rm`")))
        texto = cr.informe(cr.analizar(self.cfg / "projects"))[0]
        self.assertNotIn(malo, texto)
        self.assertNotIn("`rm`", texto)

    def test_apagado(self):
        os.environ["CONECTORES_REPETIDOS_OFF"] = "1"
        escribir(self.cfg / "projects" / "p" / "a.jsonl", registro("a", "b"))
        self.assertEqual(self.correr("conectores_repetidos.py").stdout, "")


class Cargado(Base):
    def armar(self):
        paquete, copia = self.cfg / "cache" / "paneles", self.cfg / "mods" / "sueltos"
        self.pieza(paquete, "paneles", "pendientes")
        self.pieza(copia, "sueltos", "pendientes")
        escribir(self.cfg / "plugins" / "installed_plugins.json",
                 json.dumps({"plugins": {"paneles@cat": [{"scope": "user", "installPath": str(paquete)}]}}))
        escribir(self.cfg / "settings.json", json.dumps({"enabledPlugins": {"paneles@cat": True},
                                                         "env": {"CLAUDE_CODE_PLUGIN_DIRS": str(copia)}}))

    def test_bien_y_apagado(self):
        self.armar()
        r = self.correr("repetido_cargado.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("paneles@cat", r.stdout)
        self.assertIn("/pendientes", r.stdout)
        os.environ["REPETIDO_CARGADO_OFF"] = "1"
        self.assertEqual(self.correr("repetido_cargado.py").stdout, "")

    def test_sin_repetidos_y_roto(self):
        escribir(self.cfg / "settings.json", "{}")
        self.assertEqual(self.correr("repetido_cargado.py").stdout, "")
        escribir(self.cfg / "settings.json", "{roto")
        r = self.correr("repetido_cargado.py")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no pude revisar", r.stdout)

    def test_ruta_con_signos_raros_se_limpia(self):
        self.armar()
        rara = self.cfg / "mods" / ("a`$(x)b" if os.name == "nt" else "a`$(x)<b>")   # Windows no admite < ni > en un nombre
        self.pieza(rara, "rara", "pendientes")
        escribir(self.cfg / "settings.json", json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": os.pathsep.join(
            [str(rara), str(self.cfg / "mods" / "sueltos")])}}))
        salida = self.correr("repetido_cargado.py").stdout
        for signo in "`$<>(":
            self.assertNotIn(signo, salida.split("•", 1)[1].split(" (comparten")[0])
        self.assertEqual(len(rc.limpio("x" * 500)), 80)

    def test_mismo_nombre(self):
        lista = rc.repetidos([("a", "x", str(self.cfg)), ("b", "x", str(self.cfg))], [])
        self.assertIn("(mismo nombre)", lista[0])


class EnElAviso(Base):
    def preparar(self):
        escribir(self.cfg / "projects" / "p" / "a.jsonl", registro("firecrawl", "otro"))
        escribir(self.cfg / "settings.json", "{}")
        ahora = time.time()
        rep = salud.medir_repetidos()
        escribir(self.cfg / "state" / "salud-ecosistema.json", json.dumps(
            {"carpetas": {"/x": {"ts": ahora, "conectores": []}}, "pesado": {"ts": ahora, "usos": {}, "repetidos": rep}}))

    def test_una_linea_y_no_repite_en_la_semana(self):
        self.preparar()
        lineas = salud.aviso_lineas("/x")
        self.assertEqual(len(lineas), 1)
        self.assertIn("conectados dos veces: «firecrawl» (esta computadora) y «otro» (esta computadora)", lineas[0][0])
        self.assertEqual(salud.aviso_lineas("/x"), [])

    def test_interruptor_vale_sobre_lo_ya_medido(self):
        self.preparar()
        os.environ["CONECTORES_REPETIDOS_OFF"] = "1"
        self.assertEqual(salud.aviso_lineas("/x"), [])

    def test_un_fallo_de_medicion_no_rompe(self):
        escribir(self.cfg / "settings.json", "{roto")
        self.assertEqual(salud.medir_repetidos(), {"conectores": [], "cargado": []})


if __name__ == "__main__":
    unittest.main()
