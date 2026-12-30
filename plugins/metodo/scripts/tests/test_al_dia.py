"""Tests de F8 del security check 0.35.0: al-dia.sh fija las librerías de Python con sus dependencias y avisa los cambios de ajustes.

No corre al-dia.sh entero (tocaría ~/.zshrc, uv, Node, la configuración de Claude): recorta el bloque de Python y lo corre con un
«python3» falso que anota con qué lo llamaron. Sin red.

Correr desde la raíz del repo:
    python3 -m unittest discover -s plugins/metodo/scripts/tests -p "test_al_dia.py" -v
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
RAIZ = SCRIPTS.parent.parent.parent
AL_DIA = SCRIPTS / "al-dia.sh"
TEXTO = AL_DIA.read_text(encoding="utf-8")
CUATRO = {"pandas": "2.3.3", "openpyxl": "3.1.5", "requests": "2.32.5", "openai": "2.48.0"}

# «python3» falso: -c con version_info → sale según FAKE_VER; -c con importlib → 0 solo si ya «instaló»; -m pip → anota y «instala».
PY_FALSO = r"""#!/bin/bash
D="$(dirname "$0")"
if [ "$1" = "-c" ]; then
  case "$2" in
    *version_info*) [ "$FAKE_VER" = "3.9" ] && exit 0 || exit 1;;
    *importlib*) [ -f "$D/instalado" ] && exit 0 || exit 1;;
  esac
  exit 0
fi
if [ "$1" = "-m" ] && [ "$2" = "pip" ]; then
  printf '%s\n' "$@" > "$D/pip-args"
  prev=""; for a in "$@"; do [ "$prev" = "-r" ] && cp "$a" "$D/pip-req"; prev="$a"; done
  echo "salida de pip de prueba"
  [ -n "${FAKE_PIP_FALLA:-}" ] && exit 1
  touch "$D/instalado"; exit 0
fi
exit 0
"""


def bloque_python():
    ini = TEXTO.index("  local CPY=")
    fin = TEXTO.index('    rm -f "$RQ4"\n  fi\n', ini) + len('    rm -f "$RQ4"\n  fi\n')
    return TEXTO[ini:fin]


def heredoc_req():
    return TEXTO[TEXTO.index("<<'REQ'\n") + len("<<'REQ'\n"):TEXTO.index("\nREQ\n")].splitlines()


class AlDiaCopias(unittest.TestCase):
    def test_las_dos_copias_son_identicas(self):
        # El portal baja scripts/al-dia.sh y el paquete trae el de plugins/metodo: si difieren, el cliente corre otro código.
        self.assertEqual((RAIZ / "scripts" / "al-dia.sh").read_bytes(), AL_DIA.read_bytes())


@unittest.skipIf(os.name == "nt", "al-dia.sh es un script de bash (en Windows lo reemplaza ajustes-windows.py)")
class AlDiaPythonFijado(unittest.TestCase):
    def test_lista_con_version_y_huella_en_cada_linea(self):
        lineas = heredoc_req()
        self.assertGreaterEqual(len(lineas), 20)
        for l in lineas:
            self.assertRegex(l, r"^[a-z0-9][a-z0-9.-]*==[0-9][^ ]* (--hash=sha256:[0-9a-f]{64} ?)+$")
        nombres = {l.split("==")[0] for l in lineas}
        self.assertEqual(len(nombres), len(lineas), "paquete repetido")
        for k, v in CUATRO.items():
            self.assertIn(f"{k}=={v} ", "\n".join(lineas) + " ")
        # dependencias que antes quedaban sueltas
        for dep in ("numpy", "urllib3", "certifi", "pydantic", "httpx"):
            self.assertIn(dep, nombres)

    def test_las_cuatro_del_otro_python_son_las_de_la_lista(self):
        cuatro = re.search(r"printf '%s\\n' ((?:[a-z]+==[0-9.]+ ?)+) > \"\$RQ4\"", TEXTO).group(1).split()
        self.assertEqual(dict(x.split("==") for x in cuatro), CUATRO)

    def correr(self, ver, ya_instalado=False, pip_falla=False):
        d = Path(tempfile.mkdtemp())
        py = d / "python3"
        py.write_text(PY_FALSO)
        py.chmod(py.stat().st_mode | stat.S_IEXEC)
        if ya_instalado:
            (d / "instalado").touch()
        guion = ("f() {\n  local avisos=() falta=() PY=%s CC=%s HOME=%s x\n%s\n  for x in ${avisos[@]+\"${avisos[@]}\"}; do echo \"AVISO:$x\"; done\n"
                 "  for x in ${falta[@]+\"${falta[@]}\"}; do echo \"FALTA:$x\"; done\n}\nf\n") % (py, d / "cc", d, bloque_python())
        (d / "cc" / "metodo").mkdir(parents=True)
        env = {**os.environ, "FAKE_VER": ver, **({"FAKE_PIP_FALLA": "1"} if pip_falla else {})}
        r = subprocess.run(["/bin/bash", "-c", guion], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        args = (d / "pip-args").read_text().split("\n") if (d / "pip-args").exists() else None
        req = (d / "pip-req").read_text().splitlines() if (d / "pip-req").exists() else None
        self.log = d / "cc" / "metodo" / "al-dia-pip.log"
        return r.stdout, args, req

    def test_python_39_instala_con_huellas_todas_las_dependencias(self):
        out, args, req = self.correr("3.9")
        self.assertIn("--require-hashes", args)
        self.assertIn("--only-binary=:all:", args)
        self.assertEqual(req, heredoc_req())
        self.assertNotIn("AVISO:", out)
        self.assertNotIn("FALTA:", out)
        self.assertIn("salida de pip de prueba", self.log.read_text())     # L4: la salida de pip queda guardada

    def test_python_39_con_pip_que_falla_lo_dice(self):
        out, args, _ = self.correr("3.9", pip_falla=True)
        self.assertIn("--require-hashes", args)
        self.assertIn("FALTA:librerías de Python (detalle en cc/metodo/al-dia-pip.log)", out)

    def test_otro_python_instala_las_cuatro_y_avisa(self):
        out, args, req = self.correr("3.12")
        self.assertNotIn("--require-hashes", args)
        self.assertEqual(sorted(req), sorted(f"{k}=={v}" for k, v in CUATRO.items()))
        self.assertIn("AVISO:tu Python de Apple no es el 3.9", out)
        self.assertNotIn("FALTA:", out)

    def test_otro_python_con_pip_que_falla_no_dice_instalé(self):  # L3
        out, _, _ = self.correr("3.12", pip_falla=True)
        self.assertNotIn("AVISO:", out)
        self.assertIn("FALTA:librerías de Python (tu Python de Apple no es el 3.9 y pip falló", out)

    def test_ya_tenia_las_cuatro_pero_no_las_dependencias_fijadas_reinstala(self):  # L4
        # El control mira las 28 de la lista: el python3 falso responde «no» a cualquier control mientras no haya instalado.
        out, args, req = self.correr("3.9")
        self.assertIsNotNone(args)
        self.assertEqual(len(req), len(heredoc_req()))

    def test_ya_instaladas_no_llama_a_pip(self):
        out, args, _ = self.correr("3.9", ya_instalado=True)
        self.assertIsNone(args)
        self.assertNotIn("FALTA:", out)


def tramo(ini, fin):
    i = TEXTO.index(ini)
    return TEXTO[i:TEXTO.index(fin, i)]


@unittest.skipIf(os.name == "nt", "al-dia.sh es un script de bash (en Windows lo reemplaza ajustes-windows.py)")
class AlDiaPaquetesApagados(unittest.TestCase):
    """Un paquete que la persona apagó a propósito no es «Falta: … ✗» ni se vuelve a instalar (2026-12-25)."""

    metodo_apagado = False
    CLAUDE = r"""#!/bin/bash
D="$(dirname "$0")"
[ "$2" = list ] && { cat "$D/lista"; exit 0; }
echo "$2 $3" >> "$D/llamadas"
"""

    def correr(self, apagados_antes="", d=None, corte=False):
        if d is None:
            d = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, d, True)
        self.d = d
        (d / "metodo").mkdir(exist_ok=True)
        py = d / "claude"
        py.write_text(self.CLAUDE)
        py.chmod(0o755)
        (d / "llamadas").touch()
        fila = "  ❯ %s@cat\n    Version: 1\n    Scope: user\n    Status: %s\n\n"
        sano = "" if self.metodo_apagado else fila % ("metodo", "✔ enabled")
        (d / "lista").write_text(sano + fila % ("apagado", "✘ disabled") + fila % ("roto", "✘ failed to load"))
        (d / "settings.json").write_text(json.dumps({"enabledPlugins": {
            "metodo@cat": not self.metodo_apagado, "apagado@cat": False, "apagado-sin-instalar@cat": False, "roto@cat": True}}))
        bloque = TEXTO[TEXTO.index("# Los que la persona apagó a propósito"):TEXTO.index('[ "$(/usr/bin/python3 -I', TEXTO.index("# 5a. Los paquetes que tenías apagados"))]
        final = ":" if corte else TEXTO[TEXTO.index("if [ ${#avisos[@]} -gt 0 ]; then   # novedades"):TEXTO.index('\n}\nmain "$@"')]
        guion = ("f() {\n  local falta=() nuevos=() avisos=() CC='%s' okp=0 apag='' p lista AUTO=0 AUTO_NUEVOS=1 INSTALADOS='' APAGADOS='%s' CAT=cat S='%s'\n"
                 "  local paquetes=(metodo apagado apagado-sin-instalar roto ausente)\n%s\n  echo \"OK:$okp APAGADOS:$apag\"\n"
                 "  for x in ${falta[@]+\"${falta[@]}\"}; do echo \"FALTA:$x\"; done\n"
                 "  for x in ${avisos[@]+\"${avisos[@]}\"}; do echo \"AVISO:$x\"; done\n{ %s\n} >/dev/null\n}\nf\n") % (d, apagados_antes, d / "settings.json", bloque, final)
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True,
                           env={"PATH": "%s:/usr/bin:/bin" % d, "HOME": str(d), "LANG": "en_US.UTF-8"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.splitlines(), (d / "llamadas").read_text()

    def test_apagado_a_proposito_no_falta_y_lo_roto_si(self):
        salida, llamadas = self.correr()
        self.assertEqual(salida, ["OK:1 APAGADOS:apagado, apagado-sin-instalar", "FALTA:roto", "FALTA:ausente",
                                  "AVISO:paquetes apagados: apagado, apagado-sin-instalar; si no los apagaste vos, pedile a Claude que los prenda"])
        self.assertNotIn("install apagado-sin-instalar@cat", llamadas)
        self.assertIn("install ausente@cat", llamadas)

    def test_metodo_apagado_y_sin_instalar_se_vuelve_a_instalar(self):
        self.metodo_apagado = True
        salida, llamadas = self.correr()
        self.assertIn("install metodo@cat", llamadas)
        self.assertIn("FALTA:metodo", salida)

    def test_al_cambiar_de_rama_se_reinstalan_para_dejarlos_como_estaban(self):
        salida, llamadas = self.correr("apagado-sin-instalar@cat")
        self.assertNotIn("FALTA:apagado-sin-instalar", salida)
        self.assertIn("install apagado-sin-instalar@cat", llamadas)
        self.assertIn("disable apagado-sin-instalar@cat", llamadas)

    def test_metodo_no_se_vuelve_a_apagar_al_cambiar_de_rama(self):
        self.metodo_apagado = True
        _, llamadas = self.correr("metodo@cat apagado@cat")
        self.assertNotIn("disable metodo@cat", llamadas)
        self.assertIn("disable apagado@cat", llamadas)

    def test_avisa_una_vez_por_cada_cambio_en_los_apagados(self):
        def avisos():
            return [x for x in self.correr(d=self.d)[0] if x.startswith("AVISO:")]
        self.correr()
        self.assertEqual(avisos(), [])                                     # nada cambió: no repite
        (self.d / "metodo" / "apagados.visto").write_text("apagado\n")
        self.assertEqual(len(avisos()), 1)                                 # uno más que la última vez: lo dice
        self.assertEqual(avisos(), [])

    def test_si_la_corrida_se_corta_la_proxima_lo_dice(self):
        def avisos(**k):
            return [x for x in self.correr(d=self.d, **k)[0] if x.startswith("AVISO:")]
        self.correr(corte=True)
        self.assertFalse((self.d / "metodo" / "apagados.visto").exists())
        self.assertEqual(len(avisos()), 1)
        self.assertIn("paquetes apagados: apagado", (self.d / "metodo" / "al-dia.aviso").read_text())
        self.assertEqual(avisos(), [])

    def test_el_registro_no_sigue_un_enlace(self):
        self.correr()
        visto, otro = self.d / "metodo" / "apagados.visto", self.d / "otro"
        otro.write_text("ajeno")
        visto.unlink()
        visto.symlink_to(otro)
        self.correr(d=self.d)
        self.assertEqual(otro.read_text(), "ajeno")
        self.assertFalse(visto.is_symlink())


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("plutil"), "al-dia.sh es de Mac: usa plutil")
class AlDiaAjustesL5(unittest.TestCase):
    """L5: settings.json se edita sobre una copia, se valida, queda una copia con fecha y se respeta el enlace simbólico."""
    BLOQUE = tramo("# 3. Actualización automática del catálogo y ajustes", "# 4. Conexión con GitHub") + \
        tramo("# 5c. Datos de uso de HyperFrames", "# 5d.")

    def correr(self, carpeta, settings):
        guion = ("f() {\n  local CAT=claude-catalogo S=%s avisos=() falta=() x\n  SR=''; AT=''\n%s\n"
                 "  for x in ${avisos[@]+\"${avisos[@]}\"}; do echo \"AVISO:$x\"; done\n"
                 "  for x in ${falta[@]+\"${falta[@]}\"}; do echo \"FALTA:$x\"; done\n}\nf\n") % (settings, self.BLOQUE)
        r = subprocess.run(["/bin/bash", "-c", guion], capture_output=True, text=True, cwd=carpeta, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_enlace_simbolico_copia_con_fecha_y_aviso(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            real = d / "real" / "settings.json"; real.parent.mkdir()
            original = json.dumps({"model": "sonnet", "env": {"OTRA": "x"},   # como lo deja `claude plugin marketplace add`
                                   "extraKnownMarketplaces": {"claude-catalogo": {"source": {"source": "github", "repo": "x/y"}}}})
            real.write_text(original)
            enlace = d / "cc" / "settings.json"; enlace.parent.mkdir(); enlace.symlink_to(real)
            out = self.correr(d, enlace)
            self.assertNotIn("FALTA:", out, out)
            self.assertTrue(enlace.is_symlink(), "el enlace tiene que seguir siendo un enlace")
            datos = json.loads(real.read_text())
            self.assertEqual(datos["env"]["FORCE_AUTOUPDATE_PLUGINS"], "1")
            self.assertEqual(datos["env"]["CLAUDE_CODE_ENABLE_TODO_TOOLS"], "1")
            self.assertEqual(datos["env"]["OTRA"], "x")
            self.assertTrue(datos["extraKnownMarketplaces"]["claude-catalogo"]["autoUpdate"])
            self.assertIn("mcp__ccd_session_mgmt__archive_session", datos["permissions"]["allow"])
            self.assertEqual(len(datos["permissions"]["deny"]), 38)
            copias = list(real.parent.glob("settings.json.antes-al-dia-*"))
            self.assertEqual(len(copias), 1, copias)                        # una sola copia por corrida, antes del primer cambio
            self.assertEqual(copias[0].read_text(), original)
            avisos = [l for l in out.splitlines() if l.startswith("AVISO:")]
            self.assertGreaterEqual(len(avisos), 5)                         # cada cambio queda en el aviso diario
            for a in avisos:
                self.assertIn("(copia de cómo estaba: %s)" % copias[0].name, a)
            self.assertEqual(list(d.rglob("*.tmp.*")), [])                  # no quedan temporales
            # segunda corrida: nada que cambiar, ni avisos ni copias nuevas
            out2 = self.correr(d, enlace)
            self.assertNotIn("AVISO:", out2)
            self.assertEqual(len(list(real.parent.glob("settings.json.antes-al-dia-*"))), 1)

    def test_conectores_repetidos_se_frenan_y_se_sueltan(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); cc = d / "cc"
            destino = cc / "plugins/cache/claude-catalogo/metodo/9.9.9/scripts"; destino.mkdir(parents=True)
            shutil.copy(Path(__file__).resolve().parents[1] / "conectores_repetidos.py", destino)
            s = cc / "settings.json"
            s.write_text(json.dumps({"deniedMcpServers": [{"serverName": "otro"}], "nota": "ñandú"}))

            reloj = [time.time() - 5000]

            def sesiones(n, *conectores):               # se suman a las anteriores, como en la vida real
                (cc / "projects/p").mkdir(parents=True, exist_ok=True)
                for i in range(n):
                    reloj[0] += 1
                    ruta = cc / ("projects/p/%d.jsonl" % reloj[0])
                    ruta.write_text(json.dumps({"attachment": {"type": "deferred_tools_delta", "addedNames": [
                        "mcp__%s__%s" % (c, f) for c in conectores for f in ("search_files", "read_file", "create_file")]}}) + "\n")
                    os.utime(ruta, (reloj[0], reloj[0]))

            def correr():
                with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(cc)}):
                    os.environ.pop("CONECTORES_REPETIDOS_OFF", None)
                    return self.correr(d, "%s CC=%s" % (s, cc))

            def frenados():
                return [e["serverName"] for e in json.loads(s.read_text()).get("deniedMcpServers", [])]
            paquete, cuenta, drive = "plugin_small-business_google-drive", "claude_ai_Google_Drive", "plugin:small-business:google-drive"
            sesiones(6, paquete)                        # tiene solo el del paquete: no se toca
            correr(); self.assertEqual(frenados(), ["otro"])
            sesiones(6, paquete, cuenta)                # los dos andando: se frena el del paquete
            out = correr(); self.assertEqual(frenados(), ["otro", drive])
            self.assertIn("AVISO:acomodé conectores repetidos", out)
            self.assertEqual(json.loads(s.read_text())["nota"], "ñandú")
            self.assertNotIn("conectores repetidos", correr())      # segunda corrida: nada
            sesiones(3, "otra_cosa")                    # pocas sesiones: todavía no se da por desconectado
            correr(); self.assertIn(drive, frenados())
            sesiones(2, "otra_cosa")                    # cinco sin verlo, aunque haya viejas con los dos: vuelve el del paquete
            correr(); self.assertEqual(frenados(), ["otro"])
            sesiones(6, paquete, cuenta)
            correr(); self.assertIn(drive, frenados())
            s.write_text(json.dumps(dict(json.loads(s.read_text()), deniedMcpServers=[])))   # la persona lo sacó a mano: se respeta
            correr(); self.assertEqual(frenados(), [])
            s.write_text(json.dumps(dict(json.loads(s.read_text()), deniedMcpServers=[{"serverName": drive}])))   # y lo puso ella
            sesiones(6, "otra_cosa")
            correr(); self.assertEqual(frenados(), [drive])         # ese freno es suyo: no se suelta

    def test_conectores_repetidos_con_estado_roto_o_apagado_no_tocan_nada(self):
        cr = Path(__file__).resolve().parents[1] / "conectores_repetidos.py"
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / "vigia").mkdir(); (d / "projects/p").mkdir(parents=True)
            s = d / "settings.json"; s.write_text("{}")
            (d / "projects/p/a.jsonl").write_text(json.dumps({"attachment": {"type": "deferred_tools_delta", "addedNames": [
                "mcp__%s__%s" % (c, f) for c in ("plugin_healthcare_PubMed", "claude_ai_PubMed") for f in ("search_articles", "get_full_text")]}}) + "\n")

            def pedir(**env):
                return subprocess.run([sys.executable, str(cr), "--cambios", str(s)], capture_output=True, text=True, timeout=60,
                                      env=dict(os.environ, CLAUDE_CONFIG_DIR=str(d), **env)).stdout.split()
            self.assertEqual(pedir(CONECTORES_REPETIDOS_OFF="0"), ["+plugin:healthcare:PubMed"])
            self.assertEqual(pedir(CONECTORES_REPETIDOS_OFF="1"), [])
            for roto in ("[1, {}", '["x"]', '{"plugin:pubmed:PubMed": 3}'):
                (d / "vigia/conectores-frenados.json").write_text(roto)
                self.assertEqual(pedir(CONECTORES_REPETIDOS_OFF="0"), ["+plugin:healthcare:PubMed"])
            estado = d / "vigia/conectores-frenados.json"
            estado.write_text('{"plugin:healthcare:PubMed": "puesto"}')
            s.write_text("{a medio escribir")               # no se lee: no cuenta como que la persona sacó el freno
            self.assertEqual(pedir(CONECTORES_REPETIDOS_OFF="0"), [])
            self.assertIn('"puesto"', estado.read_text())
            s.write_text('{"deniedMcpServers": "raro"}')
            self.assertEqual(pedir(CONECTORES_REPETIDOS_OFF="0"), [])
            r = subprocess.run([sys.executable, str(cr), "--aplicar", str(s), "+plugin:otro:ajeno"], timeout=60)
            self.assertEqual((r.returncode, s.read_text()), (1, '{"deniedMcpServers": "raro"}'))

    def test_archivo_roto_no_se_reemplaza(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            s = d / "settings.json"; s.write_text("{esto no es json")
            out = self.correr(d, s)
            self.assertEqual(s.read_text(), "{esto no es json")
            self.assertIn("FALTA:actualización de paquetes en la app", out)
            self.assertNotIn("AVISO:", out)
            self.assertEqual(list(d.glob("*.tmp.*")), [])

    def test_el_trap_borra_los_temporales_de_ajustes(self):
        linea = next(l for l in TEXTO.splitlines() if l.startswith("trap "))
        self.assertIn('"${AT:-}"', linea)
        self.assertIn('rm -f "$SR".tmp.*', linea)

    def test_no_queda_escritura_directa_de_settings(self):
        self.assertIsNone(re.search(r'plutil -(replace|insert|remove)[^|\n]*"\$S"', TEXTO))


@unittest.skipIf(os.name == "nt", "al-dia.sh es un script de bash (en Windows lo reemplaza ajustes-windows.py)")
class AlDiaConfiguracionAntigravity(unittest.TestCase):
    """C58 (revisión): al-dia NO escribe reglas en Antigravity; solo saca `git -C *` y avisa de las amplias, sin ejecutar agy."""
    BLOQUE = tramo("# Configuración de Antigravity: NO se le agrega ninguna regla.", "# 5h.")

    def setUp(self):
        self.d = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.d), True)
        self.agy = self.d / "bin" / "agy"; self.agy.parent.mkdir()
        self.marca = self.d / "AGY-SE-EJECUTO"
        self.agy.write_text("#!/bin/bash\ntouch %s\n" % self.marca); self.agy.chmod(0o755)
        self.conf = self.d / ".gemini" / "antigravity-cli" / "settings.json"

    def correr(self, agb=None, cwd=None):
        agb = str(self.agy) if agb is None else agb
        guion = ("f() {\n  local avisos=() falta=() HOME=%s AGB=%s T='' x\n%s\n"
                 "  for x in ${avisos[@]+\"${avisos[@]}\"}; do echo \"AVISO:$x\"; done\n"
                 "  for x in ${falta[@]+\"${falta[@]}\"}; do echo \"FALTA:$x\"; done\n}\nf\n") % (self.d, agb, self.BLOQUE)
        r = subprocess.run(["/bin/bash", "-c", guion], capture_output=True, text=True, timeout=60, cwd=cwd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.marca.exists(), "al-dia NO puede ejecutar agy (sin sesión abre el navegador)")
        return r.stdout

    def test_no_escribe_reglas_y_saca_git_C_una_vez(self):
        self.conf.parent.mkdir(parents=True)
        original = json.dumps({"model": "x", "permissions": {"allow": ["command(git -C *)", "command(wc -l README.md)"]}})
        self.conf.write_text(original)
        out = self.correr()
        datos = json.loads(self.conf.read_text())
        self.assertEqual(datos, {"model": "x", "permissions": {"allow": ["command(wc -l README.md)"]}})   # nada agregado
        copias = list(self.conf.parent.glob("settings.json.antes-al-dia-*"))
        self.assertEqual(len(copias), 1); self.assertEqual(copias[0].read_text(), original)
        avisos = [l for l in out.splitlines() if l.startswith("AVISO:")]
        self.assertEqual(len(avisos), 1, out)
        self.assertIn("saqué la regla «git -C *»", avisos[0])
        self.assertIn("copia de cómo estaba: %s" % copias[0].name, avisos[0])
        self.assertNotIn("FALTA:", out)
        self.assertEqual(list(self.conf.parent.glob(".settings.json.tmp.*")), [])
        out2 = self.correr()                                              # segunda corrida: nada que hacer ni avisar
        self.assertNotIn("AVISO:", out2); self.assertNotIn("FALTA:", out2)
        self.assertEqual(len(list(self.conf.parent.glob("settings.json.antes-al-dia-*"))), 1)

    def test_avisa_de_las_reglas_amplias_sin_tocarlas(self):
        self.conf.parent.mkdir(parents=True)
        amplias = ["read_url(*)", "command(*)", "command(git *)", "command(git -C*)", "command(git diff*)",
                   "command(git show*)", "command(git log*)", "command(ls*)",
                   # N1 de la segunda revisión
                   "read_file(/Users/x/Proyectos/**)", "read_file(~/notas)", "read_file(/Users/x/a.txt)",
                   "read_url(https://*.example.com)", "write_file(src/)", "command(python3 tarea.py)",
                   "command(node x.js)", "command(/bin/bash -c hola)", "command(regex:npm run .*)"]
        amplias += ["command", " READ_FILE ", "read_url()", "read_file(*)", "read_file(/*)",   # M-3: sin argumento, mayúsculas
                    "command(git log -1 --oneline)", "command(npm test)", "command(find . -name x)", "command(make)"]
        acotadas = ["command(wc -l README.md)", "command(ls -la)", "read_url(docs.python.org)", "read_file(src/app.py)"]
        original = json.dumps({"permissions": {"allow": amplias + acotadas}})
        self.conf.write_text(original)
        out = self.correr()
        self.assertEqual(self.conf.read_text(), original)                 # no se toca
        self.assertEqual(list(self.conf.parent.glob("settings.json.antes-al-dia-*")), [])
        avisos = [l for l in out.splitlines() if l.startswith("AVISO:")]
        self.assertEqual(len(avisos), 1, out)
        for r in amplias:
            self.assertIn(r.strip(), avisos[0])
        for r in acotadas:
            self.assertNotIn(r, avisos[0])
        self.assertIn("borralas de ~/.gemini/antigravity-cli/settings.json", avisos[0])

    def test_saca_git_C_y_avisa_de_las_demas_amplias(self):
        self.conf.parent.mkdir(parents=True)
        self.conf.write_text(json.dumps({"permissions": {"allow": ["command(git -C *)", "read_url(*)"]}}))
        out = self.correr()
        self.assertEqual(json.loads(self.conf.read_text())["permissions"]["allow"], ["read_url(*)"])
        avisos = [l for l in out.splitlines() if l.startswith("AVISO:")]
        self.assertEqual(len(avisos), 2, out)
        self.assertIn("read_url(*)", avisos[1]); self.assertNotIn("git -C", avisos[1])

    def test_enlace_simbolico_edita_el_archivo_real(self):
        real = self.d / "dotfiles" / "agy.json"; real.parent.mkdir()
        real.write_text(json.dumps({"permissions": {"allow": ["command(git -C *)"]}}))
        self.conf.parent.mkdir(parents=True); self.conf.symlink_to(real)
        out = self.correr()
        self.assertTrue(self.conf.is_symlink())
        self.assertEqual(json.loads(real.read_text())["permissions"]["allow"], [])
        self.assertIn("AVISO:Antigravity: saqué", out)

    def test_sin_configuracion_o_sin_agy_no_hace_nada(self):
        out = self.correr()
        self.assertFalse(self.conf.exists(), "no se crea la configuración: agy nunca se abrió")
        self.assertNotIn("AVISO:", out); self.assertNotIn("FALTA:", out)
        self.conf.parent.mkdir(parents=True); self.conf.write_text('{"permissions": {"allow": ["command(git -C *)"]}}')
        out = self.correr(agb="")
        self.assertEqual(self.conf.read_text(), '{"permissions": {"allow": ["command(git -C *)"]}}')
        self.assertNotIn("AVISO:", out)

    def test_configuracion_vacia_o_sin_permisos_no_hace_nada(self):
        self.conf.parent.mkdir(parents=True); self.conf.write_text('{"model": "x"}')
        out = self.correr()
        self.assertEqual(self.conf.read_text(), '{"model": "x"}')
        self.assertNotIn("AVISO:", out); self.assertNotIn("FALTA:", out)

    def test_configuracion_rota_no_se_toca(self):
        self.conf.parent.mkdir(parents=True); self.conf.write_text("{esto no es json")
        out = self.correr()
        self.assertEqual(self.conf.read_text(), "{esto no es json")
        self.assertIn("FALTA:configuración de Antigravity", out)
        self.assertEqual([x.name for x in self.conf.parent.iterdir()], ["settings.json"])

    def test_un_json_py_plantado_en_la_carpeta_no_se_ejecuta(self):
        planta = self.d / "proyecto-hostil"; planta.mkdir()
        testigo = self.d / "JSON-PLANTADO-SE-EJECUTO"
        (planta / "json.py").write_text("open(%r, 'w').write('x')\nfrom json import *\n" % str(testigo))
        # control: sin -I, el Python de Apple sí carga el json.py de la carpeta (si no, la prueba no probaría nada)
        subprocess.run(["/usr/bin/python3", "-", "x"], input="import json\n", text=True, cwd=planta, capture_output=True)
        self.assertTrue(testigo.exists(), "el control no cargó el json.py plantado: la prueba no sirve")
        testigo.unlink()
        self.conf.parent.mkdir(parents=True)
        self.conf.write_text(json.dumps({"permissions": {"allow": ["command(git -C *)"]}}))
        out = self.correr(cwd=planta)
        self.assertFalse(testigo.exists(), "al-dia cargó el json.py de la carpeta desde la que se corrió")
        self.assertIn("AVISO:Antigravity: saqué", out)

    def test_el_bloque_no_escribe_reglas_allow_ni_deny(self):
        # la única escritura de allow es filtrar (sacar git -C); deny no se toca
        self.assertEqual(re.findall(r'\["allow"\]\s*=.*', self.BLOQUE), ['["allow"] = [r for r in allow if r not in SACAR]'])
        self.assertNotRegex(self.BLOQUE, r'\.(append|extend|insert)\(|setdefault\(|"deny"')


@unittest.skipIf(os.name == "nt", "al-dia.sh es un script de bash (en Windows no instala Codex)")
class AlDiaCodexNuncaBaja(unittest.TestCase):
    """C332: CXV es un mínimo revisado. Con «codex», «npm» y «node» falsos, sin red."""
    BLOQUE = tramo("# 5f. Codex de OpenAI", "# 5g. Antigravity de Google")
    MINIMA = re.search(r"local CXV=([0-9]+\.[0-9]+\.[0-9]+) ", TEXTO).group(1)

    def setUp(self):
        self.d = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.d), True)
        self.bin = self.d / "falsos"; self.local = self.d / ".local" / "bin"; self.npmg = self.d / ".local" / "share" / "npm-global"
        for c in (self.bin, self.local, self.npmg / "bin"):
            c.mkdir(parents=True)
        self.programa(self.bin / "node", "exit 0")
        # npm falso: anota el pedido e «instala» un codex falso de esa versión donde diga --prefix
        self.programa(self.bin / "npm", """echo "$@" >> '%s/npm-pedidos'
[ -n "${FAKE_NPM_FALLA:-}" ] && exit 1
while [ $# -gt 0 ]; do case "$1" in --prefix) P="$2"; shift;; @openai/codex@*) V="${1##*@}";; esac; shift; done
mkdir -p "$P/bin" "$P/lib/node_modules/@openai/codex"
printf '{\\n  "name": "@openai/codex",\\n  "version": "%%s"\\n}\\n' "$V" > "$P/lib/node_modules/@openai/codex/package.json"
printf '#!/bin/bash\\n[ "$1" = --version ] && echo "codex-cli %%s"\\nexit 0\\n' "$V" > "$P/bin/codex"
chmod +x "$P/bin/codex" """ % self.d)

    @staticmethod
    def programa(ruta, cuerpo):
        ruta.write_text("#!/bin/bash\n%s\n" % cuerpo); ruta.chmod(0o755)

    def instalado(self, version, responde=True):
        """Codex puesto en la carpeta de siempre, con su enlace."""
        p = self.npmg / "lib" / "node_modules" / "@openai" / "codex"; p.mkdir(parents=True)
        (p / "package.json").write_text(json.dumps({"name": "@openai/codex", "version": version}, indent=2))
        self.programa(self.npmg / "bin" / "codex", '[ "$1" = --version ] && echo "codex-cli %s"\nexit 0' % version if responde else "exit 1")
        (self.local / "codex").symlink_to(self.npmg / "bin" / "codex")

    def correr(self, **extra):
        guion = ("set -u\nf() {\n  local avisos=() falta=() AYV='pedile a Claude que lo revise' HOME=%s NPMG=%s x\n%s\n"
                 "  for x in ${falta[@]+\"${falta[@]}\"}; do echo \"FALTA:$x\"; done\n}\nf\n") % (self.d, self.npmg, self.BLOQUE)
        env = {**os.environ, "PATH": "%s:%s:/usr/bin:/bin" % (self.local, self.bin), **extra}
        r = subprocess.run(["/bin/bash", "-c", guion], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        v = subprocess.run(["/bin/bash", "-c", "codex --version"], capture_output=True, text=True, env=env).stdout.strip()
        pedidos = self.d / "npm-pedidos"
        return r.stdout, v, pedidos.read_text().splitlines() if pedidos.exists() else []

    def test_mas_nueva_no_se_toca(self):
        mayor, medio, _ = self.MINIMA.split(".")
        for v in ("%s.%d.0" % (mayor, int(medio) + 1), "%s.%s.99" % (mayor, medio), "%d.0.0" % (int(mayor) + 1), "%s.%d.0-alpha.3" % (mayor, int(medio) + 1)):
            with self.subTest(v):
                self.setUp()
                self.instalado(v)
                self.assertEqual(self.correr(), ("", "codex-cli " + v, []))

    def test_igual_no_se_toca(self):
        self.instalado(self.MINIMA)
        self.assertEqual(self.correr(), ("", "codex-cli " + self.MINIMA, []))

    def test_vieja_sube_a_la_minima(self):
        for v in ("0.158.0", "0.99.0", "0.9.9"):      # 0.99 es menor que 0.177: se comparan números, no texto
            with self.subTest(v):
                self.setUp()
                self.instalado(v)
                out, queda, pedidos = self.correr()
                self.assertEqual((out, queda), ("", "codex-cli " + self.MINIMA))
                self.assertEqual(len(pedidos), 1)
                self.assertIn("--ignore-scripts", pedidos[0])
                self.assertTrue(pedidos[0].endswith("@openai/codex@" + self.MINIMA))

    def test_sin_codex_instala_la_minima_y_repetir_no_hace_nada(self):
        out, queda, pedidos = self.correr()
        self.assertEqual((out, queda, len(pedidos)), ("", "codex-cli " + self.MINIMA, 1))
        self.assertEqual(self.correr()[2], pedidos)

    def test_sin_red_no_rompe_lo_que_hay_y_lo_dice(self):
        self.instalado("0.158.0")
        out, queda, _ = self.correr(FAKE_NPM_FALLA="1")
        self.assertEqual((out, queda), ("FALTA:Codex\n", "codex-cli 0.158.0"))

    def test_mas_nueva_pero_rota_avisa_y_no_la_baja(self):
        self.instalado("9.0.0", responde=False)
        out, _, pedidos = self.correr()
        self.assertEqual(pedidos, [])
        self.assertIn("FALTA:Codex (está la 9.0.0, pero al escribir codex responde nada", out)

    def test_la_minima_rota_se_reinstala(self):
        self.instalado(self.MINIMA, responde=False)
        self.assertEqual(self.correr()[:2], ("", "codex-cli " + self.MINIMA))

    def test_una_copia_ajena_vieja_que_tapa_a_la_buena_se_avisa_sin_reinstalar(self):
        self.instalado("9.0.0")
        (self.local / "codex").unlink()
        self.programa(self.local / "codex", 'echo "codex-cli 0.158.0"')      # no es nuestro enlace: no se pisa
        out, queda, pedidos = self.correr()
        self.assertEqual((queda, pedidos), ("codex-cli 0.158.0", []))
        self.assertIn("está la 9.0.0, pero al escribir codex responde 0.158.0", out)

    def test_salidas_raras_no_confunden_ni_ejecutan_nada(self):
        marca = self.d / "EJECUTADO"
        for raro in ("aviso: node 22.1.0 es viejo\\ncodex-cli 9.0.0", "codex-cli 9.0.0 $(touch %s)" % marca):
            with self.subTest(raro):
                self.setUp()
                self.instalado("9.0.0")
                self.programa(self.npmg / "bin" / "codex", "printf '%%b\\n' '%s'" % raro)
                self.assertEqual(self.correr()[::2], ("", []))
        self.assertFalse(marca.exists())
        self.setUp()
        self.instalado("0.158.0")
        self.programa(self.npmg / "bin" / "codex", "echo 'codex-cli 99999999999999999999.1.1'")   # un número imposible no cuenta como versión
        self.assertEqual(self.correr()[1], "codex-cli " + self.MINIMA)

    def test_package_json_en_una_linea(self):
        self.instalado("9.0.0", responde=False)
        (self.npmg / "lib/node_modules/@openai/codex/package.json").write_text('{"license":"Apache-2.0","name":"@openai/codex","version":"9.0.0"}')
        self.assertEqual(self.correr()[2], [])

    def test_copia_vieja_de_otro_lado_no_baja_la_nueva_de_la_carpeta(self):
        self.instalado("9.0.0")
        (self.local / "codex").unlink()
        self.programa(self.bin / "codex", 'echo "codex-cli 0.150.0"')
        self.assertEqual(self.correr(), ("", "codex-cli 9.0.0", []))


class AlDiaPythonAislado(unittest.TestCase):
    """N3: ningún Python con código en línea carga módulos plantados en la carpeta desde la que se corre al-dia."""

    def test_toda_llamada_en_linea_lleva_menos_I(self):
        for archivo in (AL_DIA, SCRIPTS / "al-dia-auto.sh"):
            texto = archivo.read_text(encoding="utf-8")
            self.assertGreater(len(re.findall(r"/usr/bin/python3 -I (-c|-) ", texto)), 0, archivo.name)
            self.assertEqual(re.findall(r"/usr/bin/python3 (?!-I )(-c|-) ", texto), [], archivo.name)

    def test_el_python_con_librerias_corre_parado_en_la_raiz(self):
        self.assertIn('pyd() { ( cd / && "$PY" "$@" ); }', TEXTO)
        self.assertEqual(re.findall(r'"\$PY" -[cm]', TEXTO), [])


class AlDiaAvisaCambios(unittest.TestCase):
    def test_cambios_de_ajustes_y_permisos_van_al_aviso_diario(self):
        # En --auto el echo no lo ve nadie: tienen que quedar en avisos (al-dia.aviso, que se muestra al abrir sesión).
        self.assertRegex(TEXTO, r'\|\| ajustar "prendí la actualización automática de paquetes en la app \(FORCE_AUTOUPDATE_PLUGINS=1[^"]*" e_force')
        self.assertRegex(TEXTO, r'\|\| ajustar "prendí las herramientas de tareas \(CLAUDE_CODE_ENABLE_TODO_TOOLS=1[^"]*" e_tareas')
        self.assertRegex(TEXTO, r'\|\| ajustar "agregué a tu settings.json el permiso \$AP[^"]*" e_archivar')
        self.assertIn('avisos+=("$1${CAJ:+ (copia de cómo estaba: $CAJ)}")', TEXTO)


@unittest.skipIf(os.name == "nt", "al-dia.sh corre solo en Mac")
class AlDiaPaqueteQueSeSeparo(unittest.TestCase):
    """rubro-societario salió de rubro-finanzas-legal: quien tenía apagado aquel no lo recibe prendido; el resto sí lo recibe."""

    def correr(self, legal, societario=None, instalado=False, apagados="", autom=1, tenia="rubro-finanzas-legal"):
        ini = TEXTO.index("# Los que la persona apagó a propósito")
        bloque = TEXTO[ini:TEXTO.index("lista=$(claude plugin list 2>/dev/null)\nfor p in", TEXTO.index("else claude plugin install", ini))]
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "claude").write_text('#!/bin/bash\nD="$(dirname "$0")"\n[ "$2" = list ] && { cat "$D/lista"; exit 0; }\necho "$2 $3" >> "$D/llamadas"\n')
            (d / "claude").chmod(0o755)
            (d / "llamadas").touch()
            (d / "lista").write_text("  ❯ rubro-finanzas-legal@cat\n" + ("  ❯ rubro-societario@cat\n" if instalado else ""), encoding="utf-8")
            prendidos = {"rubro-finanzas-legal@cat": legal}
            if societario is not None:
                prendidos["rubro-societario@cat"] = societario
            (d / "settings.json").write_text(json.dumps({"enabledPlugins": prendidos}))
            guion = ("set -u\nfijo() { return 0; }\nf() {\n  local nuevos=() p lista AUTO=%d AUTO_NUEVOS=1 INSTALADOS='%s' APAGADOS='%s' CAT=cat S='%s'\n"
                     "  local paquetes=(rubro-finanzas-legal rubro-societario)\n%s\n  echo \"$APAGADOS\"\n}\nf\n") % (autom, tenia, apagados, d / "settings.json", bloque)
            r = subprocess.run(["/bin/bash", "-c", guion], capture_output=True, text=True, encoding="utf-8",
                               env={"PATH": "%s:/usr/bin:/bin" % d, "HOME": t, "LANG": "en_US.UTF-8"})
            self.assertEqual(r.returncode, 0, r.stderr)
            return (d / "llamadas").read_text().splitlines(), r.stdout.split()

    def test_quien_la_tenia_la_recibe_sin_hacer_nada(self):
        self.assertIn("install rubro-societario@cat", self.correr(True)[0])

    def test_quien_apago_el_paquete_de_origen_no_la_recibe(self):
        for autom in (0, 1):
            self.assertNotIn("install rubro-societario@cat", self.correr(False, autom=autom)[0])

    def test_quien_la_apago_antes_de_tenerla_no_la_recibe(self):
        self.assertNotIn("install rubro-societario@cat", self.correr(True, societario=False)[0])

    def test_quien_la_instalo_aparte_la_conserva_y_se_actualiza(self):
        self.assertIn("update rubro-societario@cat", self.correr(False, societario=True, instalado=True)[0])

    def test_al_cambiar_de_rama_vuelve_a_quedar_apagada(self):
        self.assertIn("rubro-societario@cat", self.correr(False, apagados="rubro-finanzas-legal@cat")[1])

    def test_al_cambiar_de_rama_quien_lo_tenia_prendido_lo_conserva(self):
        llamadas, apagados = self.correr(False, societario=True, apagados="rubro-finanzas-legal@cat", tenia="rubro-finanzas-legal rubro-societario")
        self.assertIn("install rubro-societario@cat", llamadas)
        self.assertNotIn("rubro-societario@cat", apagados)


@unittest.skipIf(os.name == "nt", "al-dia.sh corre solo en Mac")
class AlDiaSinNombres(unittest.TestCase):
    """Los avisos de una falla dicen qué hacer en ESTA computadora: nunca mandan a una persona por su nombre."""

    def aviso(self, buzon="", archivo=False):
        ini = TEXTO.index('local AYU=')
        pedazo = TEXTO[ini:TEXTO.index("; fi\n", ini) + len("; fi\n")]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "metodo").mkdir()
            if archivo:
                (Path(d) / "metodo" / "buzon.json").write_text("{}", encoding="utf-8")
            guion = 'f() { local CC="$1" BUZON="$2"\n' + pedazo + 'printf "%s|%s" "$AYU" "$AYV"; }\nf "$@"'
            r = subprocess.run(["/bin/bash", "-c", guion, "x", d, buzon], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split("|")

    def test_sin_buzon_se_le_pide_a_claude(self):
        # con --buzon pero todavía sin configurar, el buzón no existe: tampoco se manda ahí
        for caso in (self.aviso(), self.aviso(buzon="alguien/buzon")):
            for texto in caso:
                self.assertIn("pedile a claude", texto.lower())

    def test_con_buzon_va_por_el_buzon(self):
        for texto in self.aviso(archivo=True):
            self.assertIn("/metodo:buzon", texto)

    def test_ningun_aviso_nombra_a_una_persona(self):
        for archivo in ("al-dia.sh", "al-dia-auto.sh"):
            texto = (Path(__file__).resolve().parent.parent / archivo).read_text(encoding="utf-8")
            self.assertNotRegex(texto, "Fer" + r"(nando)?\b")

    def test_el_aviso_se_define_antes_de_usarse(self):
        self.assertLess(TEXTO.index("local AYU="), min(TEXTO.index("$AYU"), TEXTO.index("$AYV")))


if __name__ == "__main__":
    unittest.main()
