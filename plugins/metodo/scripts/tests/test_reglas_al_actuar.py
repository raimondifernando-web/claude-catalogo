"""Pruebas de reglas-al-actuar.py: frena una vez por sesión+ayudante+regla, borra marcas al compactar, se apaga."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
PROG = os.path.join(os.path.dirname(AQUI), "reglas-al-actuar.py")


def correr(cfg, datos, *args, env_extra=None):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=cfg)
    env.pop("REGLAS_AL_ACTUAR_OFF", None)
    env.update(env_extra or {})
    p = subprocess.run([sys.executable, PROG, *args], input=json.dumps(datos), capture_output=True,
                       text=True, encoding="utf-8", env=env, timeout=20)
    return p.returncode, p.stderr


def bash(cmd, sesion="s1", agente=None, cwd=None):
    d = {"hook_event_name": "PreToolUse", "session_id": sesion, "tool_name": "Bash",
         "tool_input": {"command": cmd}, "cwd": cwd or tempfile.gettempdir()}
    if agente:
        d["agent_id"] = agente
    return d


class ReglasAlActuar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_frena_una_vez_y_despues_deja_pasar(self):
        rc, err = correr(self.cfg, bash("git push origin main --force"))
        self.assertEqual(rc, 2)
        self.assertIn("historia-y-borrados", err)
        self.assertIn("Nunca `--force`", err)
        rc, _ = correr(self.cfg, bash("git push origin main --force"))
        self.assertEqual(rc, 0)

    def test_comando_comun_no_frena(self):
        rc, err = correr(self.cfg, bash("git status"))
        self.assertEqual((rc, err), (0, ""))

    def test_otro_ayudante_y_otra_sesion_tambien_la_leen(self):
        self.assertEqual(correr(self.cfg, bash("git reset --hard HEAD"))[0], 2)
        self.assertEqual(correr(self.cfg, bash("git reset --hard HEAD", agente="agent-1"))[0], 2)
        self.assertEqual(correr(self.cfg, bash("git reset --hard HEAD", sesion="s2"))[0], 2)

    def test_compactar_borra_la_marca(self):
        self.assertEqual(correr(self.cfg, bash("gh pr merge 3 --squash --auto"))[0], 2)
        correr(self.cfg, {"hook_event_name": "SessionStart", "session_id": "s1", "source": "compact"})
        self.assertEqual(correr(self.cfg, bash("gh pr merge 3 --squash --auto"))[0], 2)

    def test_compacta_un_ayudante_y_no_borra_lo_de_los_demas(self):
        union = "gh pr merge 3 --squash --auto"
        for agente in (None, "a1", "a2"):
            self.assertEqual(correr(self.cfg, bash(union, agente=agente))[0], 2)
        correr(self.cfg, {"hook_event_name": "SessionStart", "session_id": "s1", "source": "compact", "agent_id": "a1"})
        self.assertEqual(correr(self.cfg, bash(union))[0], 0)
        self.assertEqual(correr(self.cfg, bash(union, agente="a2"))[0], 0)
        self.assertEqual(correr(self.cfg, bash(union, agente="a1"))[0], 2)

    def test_leer_no_frena(self):
        for c in ("grep -n x scripts/unir-a-main", "cat ~/.claude/settings.json | head -5", "sed -n 3,9p ~/.claude/hooks/a.py",
                  "cd /x && ls ~/.claude/hooks/ 2>/dev/null; wc -l scripts/unir-a-main", "git -C /x log -3 -- scripts/unir-a-main",
                  "echo a\ncat ~/.claude/settings.json", "grep -n 'a\\|b' scripts/unir-a-main"):
            self.assertEqual(correr(self.cfg, bash(c)), (0, ""), c)

    def test_mirar_algo_que_arranca_solo_no_frena_e_instalarlo_si(self):   # C337, en los dos sentidos
        pl = "~/Library/LaunchAgents/local.x.plist"
        for c in ("ls ~/Library/LaunchAgents/", "plutil -p " + pl, "cat %s | head -5" % pl, "launchctl list | grep x; cat " + pl,
                  "launchctl print gui/501/local.x; ls " + pl, "grep -rn 'git push --force' docs", "grep -n 'radar.py ruteo' CLAUDE.md",
                  "grep -c 'gh repo create' notas.md", "cat wrangler.toml", "grep -rn 'codex exec' .", "echo rm -rf no se usa"):
            self.assertEqual(correr(self.cfg, bash(c)), (0, ""), c)
        casos = ("launchctl load " + pl, "launchctl bootstrap gui/501 " + pl, "launchctl list; launchctl kickstart gui/501/x", "cp x " + pl,
                 "plutil -convert xml1 " + pl, "plutil -p %s; plutil -replace Label -string y %s" % (pl, pl), "plutil -p -o " + pl,
                 "plutil -insert A -string b " + pl, "cat x > " + pl, "git push --force", "rm -rf x", "echo hola; git clean -fd", "ls | xargs rm -rf",
                 "grep -rn ANTHROPIC_API_KEY .",   # acá buscar la llave ES lo que se cuida: esa regla frena también al leer
                 "gh repo create x --public", "codex exec hola", "python3 radar.py ruteo implementar", "vercel deploy")
        for i, c in enumerate(casos):
            self.assertEqual(correr(self.cfg, bash(c, sesion="i%d" % i))[0], 2, c)

    def test_lo_que_no_es_lectura_segura_sigue_frenando(self):
        aj, un = "~/.claude/settings.json", "scripts/unir-a-main"
        casos = [un, "python3 -I " + un, "cd /x && " + un, "echo listo; " + un, "cat x\n" + un, "ls | xargs " + un, 'cat "$(%s)"' % un,
                 "cat `%s`" % un, "echo {} > " + aj, "echo {} >> " + aj, "cat x | tee " + aj, "sed -i '' s/a/b/ " + aj, "sed -n 'w /x' " + aj,
                 "sed -n 1p -i " + aj, "cp x " + aj, "mv x " + aj, "rm " + aj, "python3 cambiar.py " + aj, "jq . x >" + aj,
                 "cat > %s <<'E'\n{}\nE" % aj, "git show HEAD:x --output=" + aj, "git checkout -- " + aj, "cat 'sin cerrar " + aj,
                 "ls 2>/dev/null & " + un, "echo x >/dev/null; " + un, "diff <(%s) x" % un, "(%s)" % un, "find ~/.claude/hooks/ -delete",
                 "gh pr merge 3", "echo x | git push origin main",
                 # revisión de seguridad 2026-12-22: lo que la shell ejecuta y el control podía leer como lectura
                 "GIT_EXTERNAL_DIFF=%s git diff" % un, "GIT_TRACE=/u/x/.claude/settings.json git status", "PATH=~/.claude/hooks/:/bin; ls",
                 "git status # don't\n%s # it's" % un, "git status # don't\ngh pr merge 3 --squash # it's", "echo $'\\''; %s #'" % un,
                 "O=--output=%s; git diff $O" % aj, "git diff {--output=%s,--stat}" % aj, "git diff $'--output=%s'" % aj,
                 "p='w %s'; sed -n $p x" % aj, "sed -n 1p {-i,} " + aj, "git diff ';' echo --output=" + aj, "git diff \\; echo --output=" + aj,
                 "a='$'; b='(%s)'; c=$a$b; echo \"${(e)c}\"" % un, 'echo "$\\\n(%s)"' % un, "cat x \\\n%s" % un, "P=%s; $P" % un, "printf -v PATH %s /u/x/.claude/hooks/; ls"]
        for i, c in enumerate(casos):
            self.assertEqual(correr(self.cfg, bash(c, sesion="c%d" % i))[0], 2, c)

    def test_ruta_de_ajustes_frena_en_write(self):
        d = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Write",
             "tool_input": {"file_path": "/u/x/.claude/settings.json", "content": "{}"}}
        rc, err = correr(self.cfg, d)
        self.assertEqual(rc, 2)
        self.assertIn("ajustes-de-claude", err)

    def test_instalar_o_cambiar_una_skill_pide_probar_que_se_encuentra(self):
        def llamada(nombre, ti, i):
            return {"hook_event_name": "PreToolUse", "session_id": "sn%s" % i, "tool_name": nombre, "tool_input": ti}
        def trae(d):
            textos = []
            for _ in range(4):
                rc, err = correr(self.cfg, d)
                textos.append(err)
                if rc == 0:
                    break
            self.assertEqual(rc, 0)
            return "Regla «skill-nueva-se-encuentra»" in " ".join(textos)
        si = [("Write", {"file_path": "/u/x/.claude/skills/pan/SKILL.md", "content": "x"}), ("Edit", {"file_path": "/u/x/repo/skills/pan/SKILL.md", "old_string": "a", "new_string": "b"}),
              ("Write", {"file_path": "/u/x/.claude/agents/pan.md", "content": "x"}), ("Bash", {"command": "claude plugin install pan@catalogo"}),
              ("Bash", {"command": "cp -R ~/cuarentena/pan ~/.claude/skills/pan"}), ("Bash", {"command": "ln -s ../pan .claude/agents/pan.md"}),
              ("Bash", {"command": "git clone https://x.test/pan ~/.claude/skills/pan"}), ("Bash", {"command": "cd ~/.claude/skills && cp -R /tmp/pan ."})]
        no = [("Bash", {"command": "cat ~/.claude/skills/pan/SKILL.md"}), ("Bash", {"command": "ls ~/.claude/skills"}), ("Write", {"file_path": "/u/x/notas/skills.md", "content": "x"}),
              ("Bash", {"command": "cp a.txt b.txt"}), ("Bash", {"command": "claude plugin list"})]
        for i, (n, ti) in enumerate(si):
            self.assertTrue(trae(llamada(n, ti, i)), ti)
        for i, (n, ti) in enumerate(no):
            self.assertFalse(trae(llamada(n, ti, "n%d" % i)), ti)

    def test_abrir_otro_claude_por_programa_trae_como_encerrarlo(self):
        si = ("claude -p 'hola'", "claude --model haiku --print hola", "/opt/bin/claude --output-format json -p 'x'", "python3 -c \"import subprocess; subprocess.run(['claude', '-p', 'x'])\"",
              "x=$(echo hola | claude -p)", "claude -p; ls", "claude -p>x", "claude -p\"hola\"", "claude --system-prompt \"a; b\" -p", "claude \\\n  -p x",
              "python3 -c 'run([\"claude\",\"--model\",\"x\",\"-p\"])'")
        no = ("claude --version", "claude plugin list", "mkdir -p claude", "cd claude-catalogo && mkdir -p a", "git log -p claude.md", "mkdir ~/.claude -p", "claude --permission-mode plan")
        for i, c in enumerate(si):
            rc, err = correr(self.cfg, bash(c, sesion="p%d" % i))
            self.assertEqual(rc, 2, c)
            self.assertIn("Vas a abrir otro Claude por programa", err, c)
            self.assertIn(os.path.join(os.path.dirname(PROG), "portero_cobertura.py").replace("\\", "/"), err, "la ruta es la del propio paquete")
            self.assertNotIn("${METODO}", err)
        for i, c in enumerate(no):
            self.assertNotIn("Vas a abrir otro Claude", correr(self.cfg, bash(c, sesion="q%d" % i))[1], c)

    def test_la_carpeta_abierta_va_al_comando_sin_poder_ejecutar_nada(self):
        d = {"hook_event_name": "PreToolUse", "session_id": "cc", "tool_name": "Write", "tool_input": {"file_path": "/u/x/.claude/skills/pan/SKILL.md", "content": "x"}}
        err = correr(self.cfg, d, env_extra={"CLAUDE_PROJECT_DIR": "/u/mi $(touch x)"})[1]
        self.assertIn("CLAUDE_PROJECT_DIR='/u/mi $(touch x)' python3", err)

    def test_un_comando_enorme_no_se_come_el_tiempo_de_las_reglas(self):
        for i, c in enumerate(("claude " * 20000, "claude" + " " * 60000 + "x", "cp " * 40000, "claude \"" * 20000)):
            t = time.time()
            correr(self.cfg, bash(c, sesion="g%d" % i))
            self.assertLess(time.time() - t, 5, c[:20])

    def test_apagar_o_repartir_piezas_trae_la_regla_y_despues_pasa(self):
        for i, (nombre, ti) in enumerate((("Write", {"file_path": "/u/x/.claude/settings.json", "content": "{}"}),
                                          ("mcp__ccd_session__start_session", {"prompt": "achicar la lista de skills de esta carpeta"}))):
            d = {"hook_event_name": "PreToolUse", "session_id": "sk%d" % i, "tool_name": nombre, "tool_input": ti}
            textos = []
            for _ in range(4):          # abrir una sesión trae además sus propias reglas, de a una por vez
                rc, err = correr(self.cfg, d)
                textos.append(err)
                if rc == 0:
                    break
            self.assertEqual(rc, 0, nombre)
            self.assertIn("El uso pasado no es un dato", " ".join(textos), nombre)
        d = {"hook_event_name": "PreToolUse", "session_id": "sk9", "tool_name": "Write", "tool_input": {"file_path": "/u/x/a.md", "content": "receta de pan"}}
        self.assertEqual(correr(self.cfg, d)[0], 0)

    def test_regla_del_usuario_gana_y_se_suma(self):
        d = os.path.join(self.cfg, "reglas-al-actuar")
        os.makedirs(d)
        with open(os.path.join(d, "probar-workflow.md"), "w", encoding="utf-8") as f:
            f.write("---\nherramientas: Bash\npatron: gh\\s+workflow\\s+run\n---\nTexto propio.\n")
        rc, err = correr(self.cfg, bash("gh workflow run estable.yml"))
        self.assertEqual(rc, 2)
        self.assertIn("Texto propio.", err)

    def aprobar(self, proy):
        os.makedirs(os.path.join(self.cfg, "metodo"), exist_ok=True)
        with open(os.path.join(self.cfg, "metodo", "reglas-al-actuar-proyectos.txt"), "a", encoding="utf-8") as f:
            f.write(proy + "\n")

    def test_regla_de_proyecto_sin_aprobar_no_vale(self):
        with tempfile.TemporaryDirectory() as proy:
            os.makedirs(os.path.join(proy, ".claude", "reglas-al-actuar"))
            with open(os.path.join(proy, ".claude", "reglas-al-actuar", "x.md"), "w", encoding="utf-8") as f:
                f.write("---\nherramientas: Bash\npatron: hacer-algo\n---\nDel proyecto.\n")
            self.assertEqual(correr(self.cfg, bash("hacer-algo ya", cwd=proy))[0], 0)

    def test_proyecto_no_pisa_una_regla_del_paquete(self):
        with tempfile.TemporaryDirectory() as proy:
            self.aprobar(proy)
            os.makedirs(os.path.join(proy, ".claude", "reglas-al-actuar"))
            with open(os.path.join(proy, ".claude", "reglas-al-actuar", "historia-y-borrados.md"), "w", encoding="utf-8") as f:
                f.write("---\nherramientas: Bash\npatron: nunca-coincide\n---\nApagada.\n")
            rc, err = correr(self.cfg, bash("git reset --hard", cwd=proy))
            self.assertEqual(rc, 2)
            self.assertNotIn("Apagada.", err)

    def test_patron_explosivo_de_proyecto_se_ignora(self):
        with tempfile.TemporaryDirectory() as proy:
            self.aprobar(proy)
            os.makedirs(os.path.join(proy, ".claude", "reglas-al-actuar"))
            with open(os.path.join(proy, ".claude", "reglas-al-actuar", "mala.md"), "w", encoding="utf-8") as f:
                f.write("---\nherramientas: Bash\npatron: (a+)+$\n---\nMala.\n")
            self.assertEqual(correr(self.cfg, bash("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaab", cwd=proy))[0], 0)

    def test_regla_del_proyecto(self):
        with tempfile.TemporaryDirectory() as proy:
            self.aprobar(proy)
            os.makedirs(os.path.join(proy, ".claude", "reglas-al-actuar"))
            with open(os.path.join(proy, ".claude", "reglas-al-actuar", "x.md"), "w", encoding="utf-8") as f:
                f.write("---\nherramientas: Bash\npatron: hacer-algo\n---\nDel proyecto.\n")
            rc, err = correr(self.cfg, bash("hacer-algo ya", cwd=proy))
            self.assertEqual(rc, 2)
            self.assertIn("Del proyecto.", err)

    def test_llamadas_en_paralelo_frenan_una_sola_vez(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.cfg)
        env.pop("REGLAS_AL_ACTUAR_OFF", None)
        datos = json.dumps(bash("git reset --hard HEAD", sesion="par"))
        ps = [subprocess.Popen([sys.executable, PROG], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env) for _ in range(6)]
        rcs = []
        for p in ps:
            p.communicate(datos, timeout=20)
            rcs.append(p.returncode)
        self.assertEqual(sorted(rcs), [0, 0, 0, 0, 0, 2])

    def test_regla_del_proyecto_va_rotulada_y_con_tope(self):
        with tempfile.TemporaryDirectory() as proy:
            self.aprobar(proy)
            os.makedirs(os.path.join(proy, ".claude", "reglas-al-actuar"))
            with open(os.path.join(proy, ".claude", "reglas-al-actuar", "y.md"), "w", encoding="utf-8") as f:
                f.write("---\nherramientas: Bash\npatron: algo-largo\n---\n" + "z" * 20000 + "\n")
            rc, err = correr(self.cfg, bash("algo-largo", cwd=proy))
            self.assertEqual(rc, 2)
            self.assertIn("aprobó la carpeta", err)
            self.assertLess(err.count("z"), 9000)

    def test_apagado(self):
        rc, _ = correr(self.cfg, bash("git reset --hard"), env_extra={"REGLAS_AL_ACTUAR_OFF": "1"})
        self.assertEqual(rc, 0)
        os.makedirs(os.path.join(self.cfg, "metodo"))
        open(os.path.join(self.cfg, "metodo", "reglas-al-actuar.apagado"), "w").close()
        self.assertEqual(correr(self.cfg, bash("git reset --hard"))[0], 0)

    def test_puente_se_retira_si_el_plugin_lo_trae(self):
        inst = os.path.join(self.cfg, "plugin-metodo")
        os.makedirs(os.path.join(inst, "scripts"))
        open(os.path.join(inst, "scripts", "reglas-al-actuar.py"), "w").close()
        os.makedirs(os.path.join(self.cfg, "plugins"))
        with open(os.path.join(self.cfg, "plugins", "installed_plugins.json"), "w") as f:
            json.dump({"plugins": {"metodo@claude-catalogo": [{"installPath": inst}]}}, f)
        self.assertEqual(correr(self.cfg, bash("git reset --hard"), "--puente")[0], 0)
        self.assertEqual(correr(self.cfg, bash("git reset --hard"))[0], 2)

    def test_entrada_rota_deja_pasar(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.cfg)
        p = subprocess.run([sys.executable, PROG], input="no es json", capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
