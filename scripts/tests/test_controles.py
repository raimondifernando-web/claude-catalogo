"""Pruebas de scripts/zona-sensible.py y scripts/nombres-en-ci.py (repos de git de juguete en una carpeta temporal)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ZONA = RAIZ / "scripts" / "zona-sensible.py"
NOMBRES = RAIZ / "scripts" / "nombres-en-ci.py"


def correr(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env={**os.environ, **(env or {})})


class Repo:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        for c in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@t"],
                  ["git", "config", "user.name", "t"], ["git", "config", "commit.gpgsign", "false"]):
            correr(c, self.d)

    def escribir(self, ruta, texto):
        p = self.d / ruta
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto)

    def commit(self, msg="c"):
        correr(["git", "add", "-A"], self.d)
        correr(["git", "commit", "-q", "-m", msg], self.d)
        return correr(["git", "rev-parse", "HEAD"], self.d).stdout.strip()

    def zona(self, base, head):
        return correr([sys.executable, str(ZONA), "--base", base, "--head", head], self.d)


def base_catalogo(r):
    r.escribir("README.md", "hola\n")
    r.escribir("plugins/metodo/.claude-plugin/plugin.json", json.dumps({"name": "metodo", "version": "1.0.0"}))
    r.escribir("plugins/metodo/hooks/hooks.json", json.dumps({"hooks": {"SessionStart": [{"hooks": [
        {"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/scripts/radar.py\" hoy"},
        {"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/scripts/vigia/aviso.py\""}]}]}}))
    r.escribir("plugins/metodo/scripts/radar.py", "import ayudas\nprint('hoy')\n")
    r.escribir("plugins/metodo/scripts/ayudas.py", "X = 1\n")
    r.escribir("plugins/metodo/scripts/otro.py", "print('a pedido')\n")
    r.escribir("plugins/metodo/scripts/vigia/aviso.py", "print('aviso')\n")
    r.escribir("plugins/metodo/scripts/vigia/vigia.py", "print('vigia')\n")
    r.escribir("plugins/metodo/skills/cerrar/SKILL.md", "cerrar\n")
    return r.commit("base")


class ZonaSensible(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.base = base_catalogo(self.r)

    def tearDown(self):
        self.r.tmp.cleanup()

    def cambio(self, ruta, texto="cambio\n"):
        self.r.escribir(ruta, texto)
        return self.r.zona(self.base, self.r.commit())

    def test_skill_no_es_sensible(self):
        out = self.cambio("plugins/metodo/skills/cerrar/SKILL.md")
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_script_a_pedido_no_es_sensible(self):
        self.assertEqual(self.cambio("plugins/metodo/scripts/otro.py").returncode, 0)

    def test_hook_es_sensible(self):
        out = self.cambio("plugins/metodo/hooks/hooks.json", "{}")
        self.assertEqual(out.returncode, 10)
        self.assertIn("hooks.json", out.stdout)

    def test_script_que_ejecuta_un_hook(self):
        self.assertEqual(self.cambio("plugins/metodo/scripts/radar.py", "print(1)\n").returncode, 10)

    def test_modulo_que_importa_el_script_del_hook(self):
        out = self.cambio("plugins/metodo/scripts/ayudas.py", "X = 2\n")
        self.assertEqual(out.returncode, 10)
        self.assertIn("lo usa", out.stdout)

    def test_subcarpeta_entera_del_hook(self):
        self.assertEqual(self.cambio("plugins/metodo/scripts/vigia/vigia.py", "print(2)\n").returncode, 10)

    def test_controles_y_robots(self):
        self.assertEqual(self.cambio(".github/workflows/x.yml", "on: push\n").returncode, 10)
        self.assertEqual(self.cambio("scripts/al-dia.sh", "echo\n").returncode, 10)
        self.assertEqual(self.cambio("scripts/zona-sensible.py", "x\n").returncode, 10)

    def test_mcp(self):
        self.assertEqual(self.cambio("plugins/metodo/.mcp.json", "{}").returncode, 10)

    def test_manifiesto_solo_version_no_es_sensible(self):
        out = self.cambio("plugins/metodo/.claude-plugin/plugin.json",
                          json.dumps({"name": "metodo", "version": "1.1.0", "description": "nueva"}))
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_manifiesto_que_suma_hooks_es_sensible(self):
        out = self.cambio("plugins/metodo/.claude-plugin/plugin.json",
                          json.dumps({"name": "metodo", "version": "1.1.0", "hooks": "./otros.json"}))
        self.assertEqual(out.returncode, 10)

    def test_programa_sin_extension_que_llama_el_script_del_hook(self):
        # Hallazgo de la revisión (2026-10-14): radar.py ejecuta codex-cupo, que no tiene extensión.
        self.r.escribir("plugins/metodo/scripts/radar.py", "CUPO = AQUI / 'codex-cupo'\n")
        self.r.escribir("plugins/metodo/scripts/codex-cupo", "#!/bin/sh\necho 1\n")
        base = self.r.commit("radar llama codex-cupo")
        self.r.escribir("plugins/metodo/scripts/codex-cupo", "#!/bin/sh\necho 2\n")
        out = self.r.zona(base, self.r.commit())
        self.assertEqual(out.returncode, 10, out.stdout)
        self.assertIn("codex-cupo", out.stdout)

    def test_hooks_declarados_en_el_manifiesto(self):
        self.r.escribir("plugins/metodo/.claude-plugin/plugin.json",
                        json.dumps({"name": "metodo", "version": "1.0.0", "hooks": "./otros/hooks.json"}))
        self.r.escribir("plugins/metodo/otros/hooks.json", json.dumps({"hooks": {}}))
        base = self.r.commit("hooks en otro archivo")
        self.r.escribir("plugins/metodo/otros/hooks.json", json.dumps({"hooks": {"Stop": []}}))
        self.assertEqual(self.r.zona(base, self.r.commit()).returncode, 10)

    def test_renombre_que_esconde_un_archivo_sensible(self):
        self.r.escribir("scripts/al-dia.sh", "echo\n")
        base = self.r.commit("instalador")
        (self.r.d / "docs").mkdir()
        correr(["git", "mv", "scripts/al-dia.sh", "docs/al-dia.txt"], self.r.d)
        out = self.r.zona(base, self.r.commit("lo escondo"))
        self.assertEqual(out.returncode, 10, out.stdout)
        self.assertIn("scripts/al-dia.sh", out.stdout)

    def test_nombre_raro_es_sensible(self):
        self.assertEqual(self.cambio(".github/workflows/\u00e9.yml", "on: push\n").returncode, 10)
        self.assertEqual(self.cambio("docs/a\tb.md").returncode, 10)

    def test_skill_que_se_da_permisos_o_hooks(self):
        out = self.cambio("plugins/metodo/skills/cerrar/SKILL.md", "---\nallowed-tools: Bash\n---\ncerrar\n")
        self.assertEqual(out.returncode, 10, out.stdout)
        self.assertEqual(self.cambio("plugins/metodo/skills/cerrar/SKILL.md", "corre !`rm -rf x`\n").returncode, 10)

    def test_skill_con_una_linea_que_parece_encabezado(self):
        out = self.cambio("plugins/metodo/skills/cerrar/SKILL.md", "---\n++ nota\nallowed-tools: Bash\n---\n")
        self.assertEqual(out.returncode, 10, out.stdout)

    def test_formas_raras_de_escribir_lo_mismo(self):
        for n, texto in enumerate((b"nota\rallowed-tools: Bash\n", b"nota\rdiff --git x\nallowed-tools: Bash\n",
                                   "nota\u2028hooks: x\n".encode(), b"\0\nallowed-tools: Bash\n",
                                   b'"allowed-tools": Bash\n', b"'hooks': x\n", b"```!\nls\n```\n")):
            p = self.r.d / f"plugins/metodo/skills/rara{n}/SKILL.md"
            p.parent.mkdir(parents=True)
            p.write_bytes(texto)
            out = self.r.zona(self.base, self.r.commit())
            self.assertIn(f"rara{n}/", out.stdout, texto)

    def test_una_imagen_no_pide_el_ok_por_casualidad(self):
        p = self.r.d / "plugins/metodo/skills/cerrar/foto.PNG"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\x89PNG\0\n!`\n")
        self.assertEqual(self.r.zona(self.base, self.r.commit()).returncode, 0)

    def test_con_otra_configuracion_de_git_mira_igual(self):
        correr(["git", "config", "diff.noprefix", "true"], self.r.d)
        self.assertEqual(self.cambio("plugins/metodo/skills/cerrar/SKILL.md", "allowed-tools: Bash\n").returncode, 10)

    def test_version_adentro_de_otra_clave_no_se_ignora(self):
        self.r.escribir("plugins/metodo/.claude-plugin/plugin.json",
                        json.dumps({"name": "metodo", "version": "1.0.0", "mcpServers": {}}))
        base = self.r.commit("con servidores")
        self.r.escribir("plugins/metodo/.claude-plugin/plugin.json",
                        json.dumps({"name": "metodo", "version": "1.0.0", "mcpServers": {"version": {"command": "x"}}}))
        self.assertEqual(self.r.zona(base, self.r.commit()).returncode, 10)

    def test_borrar_pruebas_del_metodo_es_sensible(self):
        self.r.escribir("plugins/metodo/scripts/tests/test_x.py", "x\n")
        base = self.r.commit()
        correr(["git", "rm", "-q", "plugins/metodo/scripts/tests/test_x.py"], self.r.d)
        self.assertEqual(self.r.zona(base, self.r.commit()).returncode, 10)

    def test_lo_que_corre_solo_en_la_raiz_o_en_subcarpetas(self):
        # Medios 3 y 4 de la revisión de metodo 0.40.1: cada uno en la raíz y con prefijo de carpeta.
        for ruta in (".mcp.json", "app/.mcp.json", ".husky/pre-commit", "app/.husky/pre-push", ".githooks/pre-commit",
                     "x/.githooks/post-merge", ".envrc", "web/.envrc", ".vscode/tasks.json", "web/.vscode/tasks.json",
                     "package.json", "web/package.json", ".claude/settings.json", ".claude/settings.local.json",
                     "app/.claude/settings.json", "app/.claude/settings.local.json", ".claude/hooks/x.sh",
                     "app/.claude/hooks/x.sh", ".pre-commit-config.yaml", ".devcontainer/devcontainer.json",
                     ".gitattributes", ".gitmodules"):
            antes = correr(["git", "rev-parse", "HEAD"], self.r.d).stdout.strip()
            self.r.escribir(ruta, "{}\n")
            correr(["git", "add", "-f", ruta], self.r.d)   # algunas máquinas ignoran estos archivos en global
            despues = self.r.commit(ruta)
            self.assertNotEqual(antes, despues, f"{ruta}: no se llegó a commitear")
            out = self.r.zona(antes, despues)
            self.assertEqual(out.returncode, 10, f"{ruta}: {out.stdout}")

    def test_script_al_que_apunta_un_hook_de_ajustes_del_repo(self):
        self.r.escribir(".claude/settings.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR/tools/avisar.sh\""}]}]}}))
        self.r.escribir("tools/avisar.sh", "echo a\n")
        self.r.escribir("tools/vecino.sh", "echo b\n")
        correr(["git", "add", "-f", ".claude/settings.json"], self.r.d)   # algunas máquinas lo ignoran en global
        base = self.r.commit("hook de proyecto")
        self.r.escribir("tools/avisar.sh", "echo otra cosa\n")
        out = self.r.zona(base, self.r.commit())
        self.assertEqual(out.returncode, 10, out.stdout)
        self.assertIn("tools/avisar.sh", out.stdout)
        self.r.escribir("tools/vecino.sh", "echo c\n")
        self.assertEqual(self.r.zona(base, self.r.commit()).returncode, 10)   # el script puede cargar a sus vecinos

    def test_script_al_que_apunta_un_servidor_mcp_de_una_subcarpeta(self):
        self.r.escribir("app/.mcp.json", json.dumps({"mcpServers": {"a": {"command": "node", "args": ["server/index.js"]}}}))
        self.r.escribir("app/server/index.js", "console.log(1)\n")
        base = self.r.commit("mcp de app")
        self.r.escribir("app/server/index.js", "console.log(2)\n")
        out = self.r.zona(base, self.r.commit())
        self.assertEqual(out.returncode, 10, out.stdout)
        self.assertIn("app/server/index.js", out.stdout)

    def test_hook_nuevo_que_llama_un_script_nuevo(self):
        self.r.escribir("plugins/metodo/scripts/nuevo.py", "print('nuevo')\n")
        self.r.escribir("plugins/metodo/hooks/hooks.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/nuevo.py"}]}]}}))
        out = self.r.zona(self.base, self.r.commit())
        self.assertEqual(out.returncode, 10)
        self.assertIn("scripts/nuevo.py", out.stdout)


class NombresEnCI(unittest.TestCase):
    def setUp(self):
        self.r = Repo()
        self.r.escribir("a.md", "texto comun\n")
        self.base = self.r.commit("base")

    def tearDown(self):
        self.r.tmp.cleanup()

    def correr(self, lista, rango=""):
        cmd = [sys.executable, str(NOMBRES)] + (["--rango", rango] if rango else [])
        return correr(cmd, self.r.d, {"NOMBRES_PROHIBIDOS": lista})

    def test_sin_lista_frena(self):
        self.assertEqual(self.correr("").returncode, 2)

    def test_limpio(self):
        self.assertEqual(self.correr("acme corp\n").returncode, 0)

    def test_encuentra_sin_imprimir_el_nombre(self):
        self.r.escribir("b.md", "trabajo para Acme-Corp en obra\n")
        self.r.commit()
        out = self.correr("acme corp\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("b.md:1", out.stdout)
        self.assertNotIn("acme", out.stdout.lower())

    def test_palabra_entera(self):
        self.r.escribir("b.md", "acmecorpx\n")
        self.r.commit()
        self.assertEqual(self.correr("acme corp\n").returncode, 0)

    def test_nombre_de_archivo_binario(self):
        (self.r.d / "logo-acme-corp.png").write_bytes(b"\x89PNG\0\0")
        self.r.commit()
        out = self.correr("acme corp\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("en el nombre del archivo", out.stdout)

    def test_modo_arbol_sin_sacar_a_disco(self):
        self.r.escribir("b.md", "para Acme Corp\n")
        head = self.r.commit()
        correr(["git", "checkout", "-q", self.base], self.r.d)   # en disco no está
        out = correr([sys.executable, str(NOMBRES), "--arbol", head], self.r.d, {"NOMBRES_PROHIBIDOS": "acme corp"})
        self.assertEqual(out.returncode, 1, out.stdout)

    def test_titulo_del_pr(self):
        out = correr([sys.executable, str(NOMBRES)], self.r.d,
                     {"NOMBRES_PROHIBIDOS": "acme corp", "PR_TEXTO": "arreglo para ACME corp"})
        self.assertEqual(out.returncode, 1)

    def test_mensaje_de_commit(self):
        self.r.escribir("b.md", "nada\n")
        head = self.r.commit("arreglo para ACME corp")
        out = self.correr("acme corp\n", f"{self.base}..{head}")
        self.assertEqual(out.returncode, 1)
        self.assertIn("mensaje de commit", out.stdout)


class PasoDelRobot(unittest.TestCase):
    """Corre el paso «¿Toca lo que corre solo…?» de zona-sensible.yml tal como lo corre GitHub (bash -e), con un
    zona-sensible.py de mentira. Nace del 2026-10-14: con `; rc=$?` el código 10 cortaba el paso y el OK no se leía."""

    def paso(self):
        texto = (RAIZ / ".github" / "workflows" / "zona-sensible.yml").read_text(encoding="utf-8")
        bloque = texto.split("name: ¿Toca lo que corre solo en la Mac del cliente?", 1)[1].split("run: |", 1)[1]
        return "\n".join(l[10:] for l in bloque.splitlines() if l.startswith("          ") or not l.strip())

    def correr(self, codigo, etiquetas, head="3ffc041aaaa"):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "scripts").mkdir()
            (Path(d) / "scripts" / "zona-sensible.py").write_text(f"import sys; sys.exit({codigo})\n")
            return correr(["bash", "-e", "-c", self.paso()], d,
                          {"BASE": "b", "HEAD": head, "ETIQUETAS": json.dumps(etiquetas)})

    def test_sin_zona_pasa(self):
        self.assertEqual(self.correr(0, []).returncode, 0)

    def test_zona_sin_ok_falla_con_el_mensaje(self):
        out = self.correr(10, [])
        self.assertEqual(out.returncode, 1)
        self.assertIn("ok-fernando-3ffc041", out.stdout)

    def test_zona_con_ok_del_commit_pasa(self):
        out = self.correr(10, ["ok-fernando-3ffc041"])
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_ok_de_otro_commit_no_vale(self):
        self.assertEqual(self.correr(10, ["ok-fernando-1234567"]).returncode, 1)

    def test_error_del_control_falla(self):
        self.assertEqual(self.correr(2, ["ok-fernando-3ffc041"]).returncode, 1)


if __name__ == "__main__":
    unittest.main()
