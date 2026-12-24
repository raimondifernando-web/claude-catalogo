"""Parches propios sobre skills de terceros de escala-diseno-video: que sigan puestos y hagan lo que dicen.
Disparador: encadenado — lo corre scripts/controles.sh y el workflow controles.yml (Linux, Mac y Windows).
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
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
    """ref_board.py arma el tablero solo con imágenes de la computadora: ninguna dirección, ningún navegador, nada de red."""
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("ref_board_prueba", REF_BOARD)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def correr(self, *args):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = self.m.main([str(a) for a in args])
        return codigo, salida.getvalue()

    def test_ninguna_direccion_pasa(self):
        for u in ("https://example.com/a.png", "http://127.0.0.1/a.png", "HTTP://127.0.0.1.nip.io/", "https://medium.com/@autor/nota",
                  "https://diseño.com/", "file:///etc/hosts", "ftp://example.com/a.png", "data:image/png;base64,AAAA", "javascript:alert(1)",
                  " https://example.com/a.png", "\\\\servidor\\carpeta\\a.png", "//servidor/carpeta/a.png", "\\/servidor/a.png", "\\\\?\\UNC\\servidor\\a.png"):
            with self.subTest(u), mock.patch.object(Path, "resolve", side_effect=AssertionError("miró el disco o la red")):
                with self.assertRaisesRegex(ValueError, "no abre direcciones web"):
                    self.m.imagen_local(u)

    def test_rutas_raras_no_revientan(self):
        for u in ("a" * 5000 + ".png", "https:/" + "a" * 5000, "a\0b.png", "no-existe.png", "", "."):
            with self.subTest(u[:20]), self.assertRaises(ValueError):
                self.m.imagen_local(u)

    def test_solo_imagenes(self):
        with tempfile.TemporaryDirectory() as d:
            for nombre, esperado in (("foto.png", True), ("FOTO 2.JPG", True), ("año.webp", True), ("notas.txt", False), ("pagina.html", False), ("dibujo.svg", False)):
                p = Path(d) / nombre
                p.write_bytes(b"x")
                with self.subTest(nombre):
                    if esperado:
                        self.assertEqual(self.m.imagen_local(str(p)), p.resolve())
                    else:
                        self.assertRaises(ValueError, self.m.imagen_local, str(p))

    def test_un_enlace_se_mira_por_lo_que_apunta(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "secreto.html").write_text("x", encoding="utf-8")
            try:
                (Path(d) / "foto.png").symlink_to(Path(d) / "secreto.html")
            except OSError:
                self.skipTest("esta Windows no deja crear enlaces")
            self.assertRaises(ValueError, self.m.imagen_local, str(Path(d) / "foto.png"))

    def test_no_carga_navegador_ni_red(self):
        import ast
        usa = set()
        for n in ast.walk(ast.parse(REF_BOARD.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Import):
                usa |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                usa.add(n.module.split(".")[0])
        self.assertEqual(usa, {"argparse", "re", "sys", "pathlib", "collections", "PIL"})

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "hace falta Pillow")
    def test_arma_el_tablero_y_no_pisa_nada_de_la_persona(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for n, tam in (("b-1.jpg", (800, 500)), ("b-2.png", (300, 2000)), ("tres.webp", (900, 900))):
                im = Image.new("RGB", tam, "white")
                im.paste("red", (20, 20, tam[0] // 2, tam[1] // 2))
                im.save(d / n)
            (d / "trampa.png").write_text("<script>location='http://127.0.0.1'</script>", encoding="utf-8")
            Image.new("RGB", (400, 400), "black").save(d / "negra.png")
            antes = {p.name: p.read_bytes() for p in d.iterdir()}
            codigo, salida = self.correr(d / "b-1.jpg", d / "b-2.png", d / "tres.webp", d / "trampa.png", d / "negra.png", "https://example.com/x.png", "--out", d / "b.jpg")
            self.assertEqual(codigo, 0, salida)
            self.assertEqual({n: (d / n).read_bytes() for n in antes}, antes)
            with Image.open(d / "b.jpg") as hoja:
                self.assertEqual(hoja.width, 1500)
                self.assertEqual(hoja.height, 20 + (1100 + 56) + (720 + 56))
            for texto in ("no abre direcciones web", "no es una imagen que se pueda leer", "casi un solo color"):
                self.assertIn(texto, salida)
            self.assertEqual(self.correr(d / "b-1.jpg", "--out", d / "b-1.jpg")[0], 2)   # la salida no puede ser una de las entradas
            self.assertEqual((d / "b-1.jpg").read_bytes(), antes["b-1.jpg"])

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "hace falta Pillow")
    def test_una_direccion_no_llega_a_la_red_interna(self):
        golpes = []

        class Interno(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                golpes.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), Interno)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with tempfile.TemporaryDirectory() as d:
            previo = Path(d) / "tablero.jpg"
            previo.write_bytes(b"de otra persona")
            self.assertEqual(self.correr("http://127.0.0.1:%d/a.png" % s.server_port, "--out", previo)[0], 1)
            self.assertEqual(previo.read_bytes(), b"de otra persona")
        self.assertEqual(golpes, [])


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
