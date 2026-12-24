"""El freno de claves también corre para los comandos que una skill ejecuta al cargarse (evento PreSkillShellCommand).

Usa el comando REAL de hooks/hooks.json, también en Windows (Git Bash). Sin red ni claves reales.

Correr desde la raíz del repo:
    python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_freno_al_cargar_skill.py" -v
"""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from _bash import BASH, SIN_BASH

PLUGIN = Path(__file__).resolve().parents[2]
HOOKS = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
ARCHIVO = "." + "env"   # el nombre de un archivo de claves, armado por partes


class FrenoAlCargarSkill(unittest.TestCase):
    def setUp(self):
        self.entradas = HOOKS.get("PreSkillShellCommand", [])

    def test_esta_enganchado_como_pide_la_documentacion(self):
        self.assertEqual(len(self.entradas), 1)
        self.assertEqual(self.entradas[0]["matcher"], "Bash|PowerShell")
        h = self.entradas[0]["hooks"][0]
        self.assertEqual(h["type"], "command")
        self.assertEqual(h["onFailure"], "block")
        self.assertFalse(h.get("async"))

    def test_es_el_mismo_programa_que_frena_a_claude(self):
        de_claude = [h["command"] for e in HOOKS["PreToolUse"] for h in e["hooks"]]
        self.assertIn(self.entradas[0]["hooks"][0]["command"], de_claude)

    def correr(self, herramienta, comando, **extra):
        entrada = {"session_id": "prueba", "hook_event_name": "PreSkillShellCommand", "tool_name": herramienta,
                   "tool_input": {"command": comando}, "command_name": "una-skill", "command_source": "userSettings", "invoked_by": "user", **extra}
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN), TMPDIR=tmp)
            return subprocess.run([BASH, "-c", self.entradas[0]["hooks"][0]["command"]], input=json.dumps(entrada), env=env,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)

    @unittest.skipUnless(BASH, SIN_BASH)
    def test_frena_lo_que_muestra_claves(self):
        for herramienta, comando in (("Bash", f"cat {ARCHIVO}"), ("PowerShell", f"Get-Content {ARCHIVO}")):
            with self.subTest(comando=comando):
                r = self.correr(herramienta, comando)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    @unittest.skipUnless(BASH, SIN_BASH)
    def test_deja_pasar_lo_comun(self):
        for comando in ("git status", "git diff --stat HEAD", "ls -la"):
            with self.subTest(comando=comando):
                r = self.correr("Bash", comando)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), r.stderr)

    @unittest.skipUnless(BASH, SIN_BASH)
    def test_si_el_freno_se_rompe_el_comando_de_la_skill_no_corre(self):
        malo = {"command": ["no", "es", "texto"]}
        self.assertEqual(self.correr("Bash", "", tool_input=malo).returncode, 2)
        # con los comandos de Claude sigue como siempre: un error del freno no traba el trabajo
        self.assertEqual(self.correr("Bash", "", tool_input=malo, hook_event_name="PreToolUse").returncode, 0)

    @unittest.skipUnless(BASH, SIN_BASH)
    def test_un_comando_largo_no_se_pasa_del_tiempo(self):
        t0 = time.monotonic()
        self.assertEqual(self.correr("Bash", "echo " + "a " * 50000).returncode, 0)
        self.assertLess(time.monotonic() - t0, self.entradas[0]["hooks"][0]["timeout"])


if __name__ == "__main__":
    unittest.main()
