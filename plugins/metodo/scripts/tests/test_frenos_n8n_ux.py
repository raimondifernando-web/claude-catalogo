"""Pruebas de freno-n8n (py y sh) y freno-ux.py: bien, mal, entrada rota, Windows simulado, Bash y PowerShell.
Todo en carpetas temporales (CLAUDE_CONFIG_DIR falso).

    python3 -m unittest discover -s plugins/metodo/scripts/tests -p 'test_frenos_n8n_ux.py' -v
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
N8N, N8N_SH, UX = SCRIPTS / "freno-n8n.py", SCRIPTS / "freno-n8n.sh", SCRIPTS / "freno-ux.py"
CONECTOR, OFICIAL = "mcp__n8n-mcp__n8n_executions", "mcp__n8n-oficial__get_workflow_execution"
API = "https://x.app.n8n.cloud/api/v1/executions"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = self.tmp.name

    def correr(self, programa, entrada, env=None, cmd=None):
        e = {k: v for k, v in os.environ.items() if k not in ("FRENO_N8N", "FRENO_UX")}
        e.update({"CLAUDE_CONFIG_DIR": self.cfg, "PYTHONIOENCODING": "ascii"}, **(env or {}))
        texto = entrada if isinstance(entrada, str) else json.dumps(entrada)
        return subprocess.run(cmd or [sys.executable, str(programa)], input=texto, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=e, timeout=30)


def orden(herramienta, comando, **mas):
    return dict({"tool_name": herramienta, "tool_input": {"command": comando}, "cwd": "/casa/x/P", "session_id": "s1"}, **mas)


class FrenoN8n(Base):
    def decide(self, tool, inp, esperado):
        r = self.correr(N8N, {"tool_name": tool, "tool_input": inp})
        self.assertEqual(r.returncode, esperado, f"{inp} {r.stderr}")
        if esperado == 2:
            self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_conector(self):
        self.decide(CONECTOR, {"action": "list"}, 0)
        self.decide(CONECTOR, {"action": "list", "includeData": True}, 2)
        self.decide(CONECTOR, {"action": "get", "id": "1"}, 2)
        self.decide(CONECTOR, {"action": "get", "mode": "filtered", "nodeNames": ["Procesar"]}, 0)
        self.decide(CONECTOR, {"action": "get", "mode": "filtered", "nodeNames": ["Webhook"]}, 2)
        self.decide(CONECTOR, {"action": "get", "mode": "filtered", "nodeNames": ["Procesar"], "includeInputData": True}, 2)
        self.decide(CONECTOR, {"action": 7, "mode": []}, 2)
        self.decide(CONECTOR, "no soy un objeto", 2)
        self.decide(OFICIAL, {"id": "1"}, 0)
        self.decide(OFICIAL, {"includeData": True}, 2)
        self.decide(OFICIAL, {"includeData": True, "nodeNames": ["Procesar"]}, 0)
        self.decide(OFICIAL, {"includeData": True, "nodeNames": [1]}, 2)
        self.decide("mcp__otro__buscar", {"includeData": True}, 0)

    def test_nombres_de_nodo_y_preview(self):
        ver = lambda n: {"action": "get", "mode": "filtered", "nodeNames": [n]}
        for nombre in ("Transformar datos", "Information", "Chatwoot"):
            self.decide(CONECTOR, ver(nombre), 0)
        for nombre in ("On form submission", "When chat message received", "Webhook1", "formTrigger"):
            self.decide(CONECTOR, ver(nombre), 2)
        self.decide(CONECTOR, {"action": "get", "mode": "preview"}, 0)
        self.decide(CONECTOR, {"action": "get", "mode": "preview", "includeInputData": True}, 2)

    def test_el_mensaje_dice_la_salida(self):
        r = self.correr(N8N, {"tool_name": CONECTOR, "tool_input": {"action": "get", "id": "1"}})
        for texto in ('mode="filtered"', "nodeNames", "leer el flujo (no la ejecución)"):
            self.assertIn(texto, json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_base_en_varias_lineas_y_http_client(self):
        for c in ("psql n8n <<'F'\nselect *\nfrom execution_data;\nF", "mariadb n8n -e 'select * from execution_data'",
                  "pg_dump -t execution_data n8n",
                  "python3 -c \"import http.client; c.request('GET','/api/v1/executions?includeData=true')\""):
            with self.subTest(c=c):
                self.assertEqual(self.correr(N8N, orden("Bash", c)).returncode, 2)

    def test_bash_y_powershell(self):
        malas = [("Bash", f'curl -s "{API}?includeData=true"'),
                 ("Bash", f"curl -G {API}/12 --data-urlencode 'includeData=true'"),
                 ("Bash", 'curl "$N8N_URL/executions?includeData=$VER"'),
                 ("Bash", "curl https://x/rest/executions/99"),
                 ("Bash", "sqlite3 database.sqlite 'select * from execution_data'"),
                 ("PowerShell", f'Invoke-RestMethod -Uri "{API}?includeData=true"'),
                 ("PowerShell", f"irm {API} -Body @{{includeData=$true}}"),
                 ("PowerShell", f'curl.exe "{API}/5?includeData=1"')]
        buenas = [("Bash", f"curl -s {API}"), ("Bash", f'curl "{API}?includeData=false"'),
                  ("Bash", "grep -rn 'api/v1/executions?includeData=true' src"), ("Bash", "ls -la"),
                  ("PowerShell", f"irm {API} -Body @{{includeData=$false}}"), ("PowerShell", "Get-ChildItem"),
                  ("Bash", "curl https://otro.com/executions?includeData=true")]
        for tool, c in malas:
            with self.subTest(c=c):
                r = self.correr(N8N, orden(tool, c))
                self.assertEqual(r.returncode, 2)
                self.assertNotIn("x.app.n8n.cloud", r.stdout + r.stderr)
        for tool, c in buenas:
            with self.subTest(c=c):
                self.assertEqual(self.correr(N8N, orden(tool, c)).returncode, 0)

    def test_entrada_rota(self):
        self.assertEqual(self.correr(N8N, '{"tool_name": "' + CONECTOR).returncode, 2)
        self.assertEqual(self.correr(N8N, "{roto").returncode, 0)
        self.assertEqual(self.correr(N8N, "[1,2]").returncode, 0)
        self.assertEqual(self.correr(N8N, {"tool_name": "Bash", "tool_input": "raro"}).returncode, 0)

    def test_apagado(self):
        malo = {"tool_name": CONECTOR, "tool_input": {"action": "get"}}
        self.assertEqual(self.correr(N8N, malo, env={"FRENO_N8N": "0"}).returncode, 0)


@unittest.skipIf(os.name == "nt", "simula Windows desde Mac/Linux con bash")
class LanzadorN8n(Base):
    MALO = {"tool_name": CONECTOR, "tool_input": {"action": "get"}}

    def falsos(self, con_py):
        bin_ = Path(self.cfg) / "bin"
        bin_.mkdir()
        textos = {n: "#!/bin/bash\nexit 9\n" for n in ("python3", "python", "py")}
        if con_py:
            textos["py"] = f'#!/bin/bash\n[ "$1" = "-3" ] && shift\nexec "{sys.executable}" "$@"\n'
        for n, t in textos.items():
            (bin_ / n).write_text(t)
            (bin_ / n).chmod(stat.S_IRWXU)
        return {"PATH": f"{bin_}:/usr/bin:/bin", "METODO_SO_PRUEBA": "MINGW64_NT-10.0", "TMPDIR": self.cfg}

    def sh(self, entrada, env=None):
        return self.correr(None, entrada, env=env, cmd=["/bin/bash", str(N8N_SH)])

    def test_normal(self):
        self.assertEqual(self.sh(self.MALO).returncode, 2)
        self.assertEqual(self.sh(orden("Bash", "ls")).returncode, 0)

    def test_sale_antes_de_python_si_no_hay_nada_que_mirar(self):
        env = self.falsos(True)
        registro = Path(self.cfg) / "llamadas"
        py = Path(self.cfg) / "bin" / "py"
        py.write_text(py.read_text().replace("#!/bin/bash\n", f'#!/bin/bash\necho x >> "{registro}"\n'))
        self.assertEqual(self.sh(orden("Bash", "ls -la " + "a" * 200000), env).returncode, 0)
        self.assertFalse(registro.exists())
        self.assertEqual(self.sh(orden("Bash", f"CURL {API.upper()}?includeData=true"), env).returncode, 2)
        self.assertTrue(registro.exists())

    def test_windows_con_py_3(self):
        env = self.falsos(True)
        self.assertEqual(self.sh(self.MALO, env).returncode, 2)
        self.assertEqual(self.sh(orden("PowerShell", "Get-Date"), env).returncode, 0)

    def test_sin_python_frena_solo_lo_sospechoso(self):
        env = self.falsos(False)
        self.assertEqual(self.sh(self.MALO, env).returncode, 2)
        self.assertEqual(self.sh(orden("Bash", f"curl {API}?includeData=true"), env).returncode, 2)
        self.assertEqual(self.sh(orden("Bash", "ls"), env).returncode, 0)


class FrenoUx(Base):
    def frena(self, entrada, **kw):
        r = self.correr(UX, entrada, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return False
        sale = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(sale["permissionDecision"], "deny")
        self.assertIn("escala-desarrollo:frontend-developer", sale["permissionDecisionReason"])
        self.assertIn("frontend-design", sale["permissionDecisionReason"])
        return True

    def write(self, ruta, sid, **mas):
        return dict({"tool_name": "Write", "tool_input": {"file_path": ruta, "content": "x"}, "cwd": "/casa/x/P",
                     "session_id": sid}, **mas)

    def test_frena_una_sola_vez(self):
        self.assertTrue(self.frena(self.write("web/a.css", "u1")))
        self.assertFalse(self.frena(self.write("web/a.css", "u1")))
        self.assertFalse(self.frena(self.write("web/b.html", "u1")))

    def test_especialista_y_lo_que_no_es_pantalla(self):
        for tipo in ("frontend-developer", "escala-desarrollo:frontend-developer", "email-designer"):
            self.assertFalse(self.frena(self.write("web/a.css", "e", agent_type=tipo)))
        for ruta in ("src/app.py", "docs/a.html", "node_modules/x/a.css", "scripts/a.js"):
            self.assertFalse(self.frena(self.write(ruta, "n-" + ruta)), ruta)

    def test_rutas_de_windows(self):
        self.assertTrue(self.frena(self.write("C:\\Proyectos\\tienda\\Web\\app.js", "w1")))
        self.assertTrue(self.frena(self.write("src\\Panel.tsx", "w2", cwd="C:\\Proyectos\\t")))
        self.assertFalse(self.frena(self.write("C:\\Users\\a\\AppData\\Local\\Temp\\a.html", "w3")))
        self.assertFalse(self.frena(self.write("C:\\p\\node_modules\\a.css", "w4")))

    def test_retoques_con_tope(self):
        e = {"tool_name": "Edit", "tool_input": {"file_path": "web/a.css", "old_string": "a", "new_string": "b"},
             "cwd": "/casa/x/P", "session_id": "r"}
        self.assertEqual([self.frena(e) for _ in range(8)], [False] * 6 + [True, False])

    def test_bash_y_powershell(self):
        escriben = [("Bash", "echo x > web/a.css"), ("Bash", "cat n | tee -a web/a.html"),
                    ("Bash", "sed -i 's|a|b|' web/a.scss"), ("Bash", 'cp /x/a.css "mi web/a.css"'),
                    ("Bash", "cat > src/A.tsx <<'F'\nhola\nF"),
                    ("PowerShell", 'Set-Content -Path "web\\a.css" -Value x'), ("PowerShell", "$h | Out-File web\\i.html"),
                    ("PowerShell", "Copy-Item a.txt -Destination src\\A.vue -Force"), ("PowerShell", "'x' >> public\\m.js")]
        solo_leen = [("Bash", "cat web/a.css"), ("Bash", "cp web/a.css copia.txt"), ("Bash", "sed -n 1p web/a.css"),
                     ("PowerShell", "Get-Content web\\a.css | Set-Content nota.txt"), ("PowerShell", "Get-Content web\\a.css")]
        for i, (tool, c) in enumerate(escriben):
            with self.subTest(c=c):
                self.assertTrue(self.frena(orden(tool, c, session_id=f"b{i}")))
        for i, (tool, c) in enumerate(solo_leen):
            with self.subTest(c=c):
                self.assertFalse(self.frena(orden(tool, c, session_id=f"l{i}")))

    def test_borra_marcas_de_mas_de_30_dias(self):
        carpeta = Path(self.cfg) / "metodo" / "freno-ux-estado"
        carpeta.mkdir(parents=True)
        for nombre, dias in (("vieja.json", 40), ("nueva.json", 2), ("otra.txt", 40)):
            (carpeta / nombre).write_text("{}")
            t = time.time() - dias * 86400
            os.utime(carpeta / nombre, (t, t))
        self.frena(self.write("web/a.css", "marca"))
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["marca.json", "nueva.json", "otra.txt"])

    def test_roto_apagado_y_sin_poder_anotar_dejan_pasar(self):
        for mala in ("{roto", "[1]", '{"tool_name":"Edit","tool_input":"x"}'):
            r = self.correr(UX, mala)
            self.assertEqual((r.returncode, r.stdout), (0, ""), mala)
        self.assertFalse(self.frena(self.write("web/a.css", "z"), env={"FRENO_UX": "0"}))
        (Path(self.cfg) / "metodo").write_text("es un archivo, no una carpeta")
        self.assertFalse(self.frena(self.write("web/a.css", "z2")))


class Enganche(unittest.TestCase):
    def test_hooks_json(self):
        d = json.loads((SCRIPTS.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        grupos = {h["command"]: g.get("matcher") for g in d["hooks"]["PreToolUse"] for h in g["hooks"]}
        n8n = next(m for c, m in grupos.items() if "freno-n8n.sh" in c)
        for tool in ("Bash", "PowerShell", CONECTOR, OFICIAL):
            self.assertTrue(re.fullmatch(n8n, tool), tool)
        ux = next(m for c, m in grupos.items() if "freno-ux.py" in c)
        self.assertIn("PowerShell", ux)


if __name__ == "__main__":
    unittest.main()
