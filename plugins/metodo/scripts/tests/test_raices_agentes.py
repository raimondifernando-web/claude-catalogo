"""raices_agentes (vale en Windows: las rutas se comparan con «/»): sin archivo = solo ~/.claude/agents; con archivo lee rutas, comodines y comentarios; un enlace al kit no duplica;
buscar() encuentra en cualquier raíz; raiz_de() etiqueta personal / kit-pyme / proyecto:<carpeta>; RAICES_AGENTES manda.
Disparador: encadenado — python3 -m unittest discover -s scripts/tests."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # ~/.claude/scripts/tests → scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent))       # claude-skills-shared/scripts y el plugin (misma carpeta)
import raices_agentes as ra  # noqa: E402

AG = "---\nname: x\ndescription: x\n---\n"


class Raices(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.h = os.path.realpath(self.t.name)
        self.cd = os.path.join(self.h, ".claude")
        for d in (".claude/agents", ".claude/metodo", ".claude/kit-pyme/agents", "Proyectos/Uno/.claude/agents", "Proyectos/Dos/.claude/agents"):
            os.makedirs(os.path.join(self.h, d))
        self.w(".claude/agents/general.md")
        self.w(".claude/kit-pyme/agents/conciliador.md")
        self.w("Proyectos/Uno/.claude/agents/pm-uno.md")
        try:   # en Windows crear enlaces puede pedir permiso: sin enlace la prueba sigue valiendo
            os.symlink(os.path.join(self.h, ".claude/kit-pyme/agents"), os.path.join(self.h, "Proyectos/Uno/.claude/agents/kit-pyme"))
        except OSError:
            pass
        os.environ.pop("RAICES_AGENTES", None)

    def tearDown(self):
        os.environ.pop("RAICES_AGENTES", None)
        self.t.cleanup()

    def w(self, rel):
        with open(os.path.join(self.h, rel), "w", encoding="utf-8") as f:
            f.write(AG)

    def n(self, ruta):
        """Ruta con «/» y con el HOME temporal como «~», para comparar igual en Windows y en Mac."""
        return ruta.replace(self.h, "~").replace(os.sep, "/")

    def conf(self, texto):
        with open(os.path.join(self.h, ".claude/metodo/raices-agentes.txt"), "w", encoding="utf-8") as f:
            f.write(texto)

    def test_sin_archivo_solo_personal(self):
        self.assertEqual([self.n(x) for x in ra.raices(claude_dir=self.cd)], ["~/.claude/agents"])
        self.assertEqual([os.path.basename(x) for x in ra.archivos(claude_dir=self.cd)], ["general.md"])

    def test_archivo_con_comodines_y_comentarios(self):
        self.conf("# raíces\n~/.claude/agents\n~/.claude/kit-pyme/agents\n~/Proyectos/*/.claude/agents\n~/no-existe\n")
        r = [self.n(x) for x in ra.raices(claude_dir=self.cd)]
        self.assertEqual(r, ["~/.claude/agents", "~/.claude/kit-pyme/agents", "~/Proyectos/Dos/.claude/agents", "~/Proyectos/Uno/.claude/agents"])
        self.assertTrue(all(not x.startswith("/private") or self.h.startswith("/private") for x in ra.raices(claude_dir=self.cd)))  # sin resolver enlaces
        nombres = sorted(os.path.basename(x) for x in ra.archivos(claude_dir=self.cd))
        self.assertEqual(nombres, ["conciliador.md", "general.md", "pm-uno.md"])   # el enlace kit-pyme no duplica a conciliador

    def test_buscar_y_raiz_de(self):
        self.conf("~/.claude/agents\n~/.claude/kit-pyme/agents\n~/Proyectos/*/.claude/agents\n")
        self.assertTrue(self.n(ra.buscar("conciliador", claude_dir=self.cd)).endswith("kit-pyme/agents/conciliador.md"))
        self.assertTrue(self.n(ra.buscar("pm-uno", claude_dir=self.cd)).endswith("Uno/.claude/agents/pm-uno.md"))
        self.assertIsNone(ra.buscar("nadie", claude_dir=self.cd))
        self.assertEqual(ra.raiz_de(os.path.join(self.h, ".claude/agents/general.md"), claude_dir=self.cd), "personal")
        self.assertEqual(ra.raiz_de(os.path.join(self.h, ".claude/kit-pyme/agents/conciliador.md"), claude_dir=self.cd), "kit-pyme")
        self.assertEqual(ra.raiz_de(os.path.join(self.h, "Proyectos/Uno/.claude/agents/pm-uno.md"), claude_dir=self.cd), "proyecto:Uno")

    def test_variable_de_entorno_manda(self):
        self.conf("~/.claude/agents\n")
        os.environ["RAICES_AGENTES"] = os.path.join(self.h, "Proyectos/Dos/.claude/agents")
        self.assertEqual([self.n(x) for x in ra.raices(claude_dir=self.cd)], ["~/Proyectos/Dos/.claude/agents"])


class Paquetes(unittest.TestCase):
    """Agentes de paquetes instalados: caso real scrum-master en la raíz del paquete (campo `agents` del plugin.json)."""

    def setUp(self):
        import json
        self.t = tempfile.TemporaryDirectory()
        self.cd = os.path.join(os.path.realpath(self.t.name), ".claude")
        os.makedirs(os.path.join(self.cd, "agents"))
        os.makedirs(os.path.join(self.cd, "_archivo", "agents"))
        open(os.path.join(self.cd, "_archivo", "agents", "scrum-master.md"), "w").write(AG)   # la copia local archivada
        cache = os.path.join(self.cd, "plugins", "cache", "cat")
        # 1) voltagent-biz: agentes en la RAÍZ, declarados en plugin.json; una versión vieja que no debe aparecer
        biz = os.path.join(cache, "voltagent-biz", "1.0.4")
        vieja = os.path.join(cache, "voltagent-biz", "1.0.3")
        for d in (biz, vieja):
            os.makedirs(os.path.join(d, ".claude-plugin"))
        json.dump({"name": "voltagent-biz", "agents": ["./scrum-master.md"]}, open(os.path.join(biz, ".claude-plugin", "plugin.json"), "w"))
        open(os.path.join(biz, "scrum-master.md"), "w").write("---\nname: scrum-master\ndescription: x\n---\n")
        json.dump({"name": "voltagent-biz", "agents": ["./viejo.md"]}, open(os.path.join(vieja, ".claude-plugin", "plugin.json"), "w"))
        open(os.path.join(vieja, "viejo.md"), "w").write(AG)
        # 2) paquete sin `agents` declarado: se leen agents/*.md; nombre del plugin.json distinto de la clave
        omc = os.path.join(cache, "omc-fixed", "4.0")
        os.makedirs(os.path.join(omc, ".claude-plugin"))
        os.makedirs(os.path.join(omc, "agents"))
        json.dump({"name": "oh-my-claudecode"}, open(os.path.join(omc, ".claude-plugin", "plugin.json"), "w"))
        open(os.path.join(omc, "agents", "architect.md"), "w").write("---\nname: architect\n---\n")
        # 3) paquete desactivado en settings
        rub = os.path.join(cache, "rubro-x", "1.0")
        os.makedirs(os.path.join(rub, "agents"))
        open(os.path.join(rub, "agents", "contador.md"), "w").write(AG.replace("name: x", "name: contador"))
        os.makedirs(os.path.join(self.cd, "plugins"), exist_ok=True)
        json.dump({"version": 2, "plugins": {
            "voltagent-biz@cat": [{"scope": "user", "installPath": biz, "version": "1.0.4"}],
            "omc-fixed@cat": [{"scope": "user", "installPath": omc, "version": "4.0"}],
            "rubro-x@cat": [{"scope": "user", "installPath": rub, "version": "1.0"}],
            "borrado@cat": [{"scope": "user", "installPath": os.path.join(cache, "no-existe"), "version": "1"}],
        }}, open(os.path.join(self.cd, "plugins", "installed_plugins.json"), "w"))
        json.dump({"enabledPlugins": {"voltagent-biz@cat": True, "rubro-x@cat": False}}, open(os.path.join(self.cd, "settings.json"), "w"))
        os.environ.pop("RAICES_AGENTES", None)

    def tearDown(self):
        self.t.cleanup()

    def test_scrum_master_aparece_y_version_vieja_no(self):
        n = [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)]
        self.assertIn("voltagent-biz:scrum-master", n)
        self.assertNotIn("voltagent-biz:x", n)          # viejo.md (versión 1.0.3) no está instalado
        self.assertIn("oh-my-claudecode:architect", n)   # nombre del plugin.json, carpeta agents/ por defecto
        self.assertTrue(all(a["origen"] == "paquete" for a in ra.agentes_de_paquetes(claude_dir=self.cd)))

    def test_desactivado_se_excluye_o_se_marca(self):
        self.assertNotIn("rubro-x:contador", [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)])
        todos = {a["nombre"]: a["activo"] for a in ra.agentes_de_paquetes(claude_dir=self.cd, incluir_desactivados=True)}
        self.assertIs(todos.get("rubro-x:contador"), False)

    def test_buscar_con_paquetes_y_salida_vieja_intacta(self):
        self.assertIsNone(ra.buscar("scrum-master", claude_dir=self.cd))      # la salida de siempre no cambia
        self.assertEqual(ra.nombres(claude_dir=self.cd), [])
        r = ra.buscar_con_paquetes("scrum-master", claude_dir=self.cd)
        self.assertEqual([e for e, _ in r], ["voltagent-biz:scrum-master"])
        self.assertEqual(ra.buscar_con_paquetes("voltagent-biz:scrum-master", claude_dir=self.cd)[0][0], "voltagent-biz:scrum-master")
        self.assertEqual(ra.buscar_con_paquetes("nadie", claude_dir=self.cd), [])

    def test_instalacion_sin_agentes_propios(self):
        """Como en la máquina de un cliente: no existe <config>/agents; el buscador igual lista los de paquetes."""
        os.rmdir(os.path.join(self.cd, "agents"))
        self.assertEqual(ra.nombres(claude_dir=self.cd), [])
        self.assertIn("voltagent-biz:scrum-master", [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)])

    def test_agente_fuera_del_paquete_no_se_lee(self):
        import json
        biz = os.path.join(self.cd, "plugins", "cache", "cat", "voltagent-biz", "1.0.4")
        json.dump({"name": "voltagent-biz", "agents": ["./scrum-master.md", "../1.0.3/viejo.md"]},
                  open(os.path.join(biz, ".claude-plugin", "plugin.json"), "w"))
        n = [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)]
        self.assertIn("voltagent-biz:scrum-master", n)
        self.assertNotIn("voltagent-biz:x", n)

    def test_paquete_de_otro_proyecto_no_cuenta(self):
        import json
        ruta = os.path.join(self.cd, "plugins", "installed_plugins.json")
        d = json.load(open(ruta))
        d["plugins"]["voltagent-biz@cat"][0].update({"scope": "project", "projectPath": os.path.join(self.cd, "otro-proyecto")})
        json.dump(d, open(ruta, "w"))
        self.assertNotIn("voltagent-biz:scrum-master", [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)])

    def test_paquete_hostil_no_tira_el_listado(self):
        import json, io, contextlib
        cache = os.path.join(self.cd, "plugins", "cache", "cat")
        malo = os.path.join(cache, "malo", "1.0")
        os.makedirs(os.path.join(malo, ".claude-plugin"))
        open(os.path.join(malo, ".claude-plugin", "plugin.json"), "w").write("[" * 100000)   # anidado sin fin
        nulo = os.path.join(cache, "nulo", "1.0")
        os.makedirs(os.path.join(nulo, ".claude-plugin"))
        json.dump({"name": "nulo", "agents": ["./a\u0000b.md"]}, open(os.path.join(nulo, ".claude-plugin", "plugin.json"), "w"))
        raro = os.path.join(cache, "raro", "1.0")
        os.makedirs(os.path.join(raro, "agents"))
        open(os.path.join(raro, "agents", "ok.md"), "w").write("---\nname: \"mal\tnombre\x1b[31m\"\n---\n")
        ruta = os.path.join(self.cd, "plugins", "installed_plugins.json")
        d = json.load(open(ruta))
        for k, r in (("malo@cat", malo), ("nulo@cat", nulo), ("raro@cat", raro)):
            d["plugins"][k] = [{"scope": "user", "installPath": r}]
        json.dump(d, open(ruta, "w"))
        n = [a["nombre"] for a in ra.agentes_de_paquetes(claude_dir=self.cd)]
        self.assertIn("voltagent-biz:scrum-master", n)
        self.assertIn("raro:ok", n)                       # nombre con tabulador y escape: se usa el del archivo
        self.assertTrue(all("\t" not in x and "\x1b" not in x for x in n))
        # archivo de paquetes enorme: lista vacía, pero con aviso
        open(ruta, "w").write(" " * (4 * ra.MAX_BYTES + 10))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(ra.agentes_de_paquetes(claude_dir=self.cd), [])
        self.assertIn("supera", err.getvalue())

    def test_sin_installed_plugins_no_falla(self):
        os.remove(os.path.join(self.cd, "plugins", "installed_plugins.json"))
        self.assertEqual(ra.agentes_de_paquetes(claude_dir=self.cd), [])


if __name__ == "__main__":
    unittest.main()
