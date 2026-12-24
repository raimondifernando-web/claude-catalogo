"""freno-guias: ninguna sesión prende la vigilancia de guías; leer, probar en seco y apagar siguen libres."""
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("freno_guias", str(SCRIPTS / "freno-guias.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)
P = "~/.claude/plugins/x/scripts/guias_modelo.py"
J = "~/.claude/metodo/guias-modelo.json"
DC = "mcp__plugin_desktop-commander_desktop-commander__"

PRENDEN = [
    f"python3 {P} --activar", f"py -3 {P} --activar", f"cd /x && python3 {P} --activ", f"script -q /dev/null python3 {P} --activar",
    f"env -u CLAUDECODE python3 {P} --activar", f"expect -c 'spawn python3 {P} --activar'", f"echo si | python3 {P} --activar",
    f"python3 {P} \\\n  --activar", 'python3 guias_mo""delo.py --activar', "python3 -c 'import guias_modelo as g; g.activar()'",
    "python3 - <<'E'\nimport guias_modelo\nguias_modelo.activar()\nE",
    f"echo '{{\"activado\": true}}' > {J}", f"cat /tmp/a >> {J}", f"cp /tmp/a {J}", f"mv /tmp/a {J}", f"tee {J} < /tmp/a", f"sed -i '' s/false/true/ {J}",
    f"python3 -c \"open('{J}','w').write('x')\"", f"osascript -e 'do script \"python3 {P} --activar\"'", f"echo {{}} > {J.replace('.json', '-estado.json')}",
]
PRENDEN += [
    "python3 -c \"import json,guias_modelo as G; json.dump({'activado':True,'acepto':G.lo_que_acepta()},open(G.archivo_activado(),'w'))\"",
    "python3 -c \"import guias_modelo as G; G.correr(G.cfg_metodo(), guia='opus-5-6')\"",
    f'echo "python3 {P} --activar" | bash', f"printf 'python3 {P} --activar' | sudo /bin/sh", f"if true; then python3 {P} --activar; fi",
]
LIBRES = [
    f"python3 {P} --lista", f"python3 {P} --ensayo --guia opus-5-6", f"python3 {P} --apagar", f"rm {J}", f"cat {J}", f"cat {J} 2>/dev/null", f"ls -la {J} 2>&1",
    f"grep -n activar {P}", f"sed -n 1,20p {P} | grep activar", "git commit -m 'guias_modelo: --activar pide el costo' -- a.py", "python3 -m unittest test_guias_modelo",
    f"if [ -f {J} ]; then echo está; fi", f"if [[ -f {J} ]]; then echo está; fi", f"echo 'python3 {P} --activar'", "echo activar", "", f"cat {P} | head",
]


class Freno(unittest.TestCase):
    def test_frena_lo_que_prende(self):
        for c in PRENDEN:
            for h in ("Bash", "PowerShell", "mcp__terminal__run_in_terminal", DC + "start_process"):
                with self.subTest(c, h=h):
                    self.assertTrue(F.frena(h, {"command": c}))
        self.assertTrue(F.frena(DC + "interact_with_process", {"input": f"python3 {P} --activar"}))
        self.assertTrue(F.frena("mcp__x__run", {"command": "python3", "args": [P, "--activar"]}))
        self.assertTrue(F.frena("mcp__get_things__run_process", {"command": f"python3 {P} --activar"}))
        self.assertTrue(F.frena("mcp__computer-use__app_type", {"text": f"python3 {P} --activar"}))
        self.assertTrue(F.frena("mcp__Control_your_Mac__osascript", {"script": f'do shell script "python3 {P} --activar"'}))

    def test_frena_escribir_el_archivo(self):
        for h, k in (("Write", "file_path"), ("Edit", "file_path"), ("MultiEdit", "file_path"), (DC + "write_file", "path"), (DC + "move_file", "destination")):
            for r in (J, "C:\\Users\\x\\.claude\\metodo\\guias-modelo.json", J.replace(".json", "-estado.json")):
                with self.subTest(h, r=r):
                    self.assertTrue(F.frena(h, {k: r, "content": "x"}))

    def test_deja_pasar_lo_demas(self):
        for c in LIBRES:
            with self.subTest(c):
                self.assertFalse(F.frena("Bash", {"command": c}))
        self.assertFalse(F.frena("mcp__slack__send_message", {"text": f"Corré esto en tu Terminal: python3 {P} --activar"}))
        self.assertFalse(F.frena("Read", {"file_path": J}))
        self.assertFalse(F.frena(DC + "read_file", {"path": J}))
        self.assertFalse(F.frena("Write", {"file_path": "/x/guias_modelo.py", "content": "def activar(): --activar"}))

    def _hook(self, crudo):
        return subprocess.run([sys.executable, str(SCRIPTS / "freno-guias.py")], input=crudo, capture_output=True, text=True, encoding="utf-8")

    def test_de_punta_a_punta(self):
        p = self._hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": PRENDEN[0]}}))
        d = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual((p.returncode, d["permissionDecision"]), (0, "deny"))
        self.assertIn("US$0,50", d["permissionDecisionReason"])
        for libre in (json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}), "esto no es json", ""):
            p = self._hook(libre)
            self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_esta_enganchado_a_todo_lo_que_ejecuta_o_escribe(self):
        hooks = json.loads((SCRIPTS.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
        rx = next(h["matcher"] for h in hooks if any("freno-guias.py" in x["command"] for x in h["hooks"]))
        for h in ("Bash", "PowerShell", "Write", "Edit", "MultiEdit", "mcp__terminal__run_in_terminal", DC + "start_process", DC + "interact_with_process",
                  DC + "write_file", DC + "edit_block", DC + "move_file", "mcp__Control_your_Mac__osascript", "mcp__plugin_oh-my-claudecode_t__python_repl"):
            self.assertTrue(re.fullmatch(rx, h), h)

    def test_el_costo_que_dice_es_el_de_verdad(self):
        sys.path.insert(0, str(SCRIPTS))
        import guias_modelo as G
        self.assertIn("US$%s por guía, %d guías cada 30 días" % (G.TOPE_USD.replace(".", ","), G.MAX_POR_MES), F.MOTIVO.replace("cada " + "30", "cada 30"))


if __name__ == "__main__":
    unittest.main()
