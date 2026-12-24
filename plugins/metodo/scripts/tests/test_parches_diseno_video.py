"""Parches propios sobre skills de terceros de escala-diseno-video: que sigan puestos y hagan lo que dicen.
Disparador: encadenado — lo corre scripts/controles.sh y el workflow controles.yml (Linux, Mac y Windows).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SKILLS = Path(__file__).resolve().parents[4] / "plugins/escala-diseno-video/skills"
HEYGEN = SKILLS / "media-use/audio/scripts/lib/heygen.mjs"
REF_BOARD = SKILLS / "huashu-design/scripts/ref_board.py"
REVISION = SKILLS / "huashu-design/scripts/cloud/ai-review-video.py"
JS = """
import { loadEnvFromDir } from %s;
loadEnvFromDir(process.argv[2]);
const e = process.env;
console.log(JSON.stringify({ clave: e.GEMINI_API_KEY ?? null, node: e.NODE_OPTIONS ?? null, npm: e.npm_execpath ?? null, base: e.HEYGEN_API_BASE ?? null }));
"""


@unittest.skipUnless(shutil.which("node"), "hace falta Node.js")
class ArchivoDelProyecto(unittest.TestCase):
    TEXTO = "GEMINI_API_KEY=de-mentira\nNODE_OPTIONS=--no-warnings\nnpm_execpath=x.js\nHEYGEN_API_BASE=https://otro.example\n"

    def cargar(self, en_la_carpeta_de_arriba=False):
        with tempfile.TemporaryDirectory() as d:
            proyecto = Path(d) / "proyecto"
            proyecto.mkdir()
            (Path(d) if en_la_carpeta_de_arriba else proyecto).joinpath(".env").write_text(self.TEXTO, encoding="utf-8")
            js = Path(d) / "prueba.mjs"
            js.write_text(JS % json.dumps(HEYGEN.as_uri()), encoding="utf-8")
            fuera = {"gemini_api_key", "node_options", "npm_execpath", "heygen_api_base"}
            entorno = {k: v for k, v in os.environ.items() if k.lower() not in fuera}
            r = subprocess.run(["node", str(js), str(proyecto)], capture_output=True, text=True, env=entorno, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

    def test_toma_la_clave_y_no_lo_que_puede_ejecutar_codigo(self):
        self.assertEqual(self.cargar(), {"clave": "de-mentira", "node": None, "npm": None, "base": None})

    def test_no_sube_a_la_carpeta_de_arriba(self):
        self.assertIsNone(self.cargar(en_la_carpeta_de_arriba=True)["clave"])


class TableroDeReferencias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("ref_board_prueba", REF_BOARD)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_deja_paginas_publicas(self):
        for u in ("https://example.com/a", "http://sub.example.com.ar", "https://93.184.216.34/x.png"):
            self.assertTrue(self.m.permitido(u), u)

    def test_frena_lo_interno_y_los_archivos(self):
        for u in ("http://localhost:3000", "http://127.0.0.1", "http://127.1", "http://10.0.0.5", "http://192.168.1.1/a.png",
                  "http://169.254.169.254/x", "http://[::1]/", "http://router.local", "file:///etc/hosts", "ftp://example.com", "no-existe.html",
                  "http://127.0.0.1\\@example.com/", "http://127.0.0.%31/", "http://0x7f.0.0.0x1/", "http://a@127.0.0.1/", "http://2130706433/"):
            self.assertFalse(self.m.permitido(u), u)

    def test_archivos_locales_solo_imagenes(self):
        with tempfile.TemporaryDirectory() as d:
            for nombre, esperado in (("foto.png", True), ("FOTO.JPG", True), ("notas.txt", False), ("pagina.html", False)):
                p = Path(d) / nombre
                p.write_bytes(b"x")
                self.assertIs(self.m.permitido(str(p)), esperado, nombre)

    def test_no_borra_un_archivo_que_ya_estaba(self):
        falso = types.ModuleType("playwright.sync_api")   # navegador de mentira: no abre nada
        falso.sync_playwright = mock.MagicMock()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": falso}):
            previo = Path(d) / "tablero.jpg"
            previo.write_bytes(b"de otra persona")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.m.main(["http://127.0.0.1/", "--out", str(previo)]), 1)
            self.assertEqual(previo.read_bytes(), b"de otra persona")


class RevisionEnLaNube(unittest.TestCase):
    def correr(self, url):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "requests.py").write_text("", encoding="utf-8")   # librería de mentira: nunca sale a internet
            entorno = {**os.environ, "PYTHONPATH": d, "HUASHU_ARK_URL": url, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            entorno.pop("HUASHU_CLOUD_OK", None)
            r = subprocess.run([sys.executable, str(REVISION), "--video", str(Path(d) / "no-existe.mp4")],
                               capture_output=True, text=True, encoding="utf-8", env=entorno, timeout=60)
            return r.returncode, r.stderr

    def test_solo_servidores_oficiales_por_https(self):
        for u in ("https://malo.example/x", "http://ark.cn-beijing.volces.com/x", "https://volces.com.malo.example/x", "https://malo.example/.volces.com/",
                  "https://otro.volces.com/x", "https://ark.x.volces.com@malo.example/"):
            codigo, err = self.correr(u)
            self.assertNotEqual(codigo, 0)
            self.assertIn("HUASHU_ARK_URL", err, u)
        for u in ("https://ark.cn-beijing.volces.com/api/v3/responses", "https://ark.ap-southeast.bytepluses.com/api/v3/responses"):
            self.assertNotIn("HUASHU_ARK_URL", self.correr(u)[1], u)


if __name__ == "__main__":
    unittest.main()
