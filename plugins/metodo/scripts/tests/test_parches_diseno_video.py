"""Parches propios sobre skills de terceros de escala-diseno-video: que sigan puestos y hagan lo que dicen.
Disparador: encadenado — lo corre scripts/controles.sh y el workflow controles.yml (Linux, Mac y Windows).
"""
import contextlib
import http.server
import importlib.util
import io
import itertools
import json
import ntpath
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path, PureWindowsPath
from unittest import mock

socket.getfqdn = lambda nombre="": nombre or "localhost"      # el servidor de mentira pregunta el nombre de la máquina al abrirse: en las Mac de GitHub tarda 35 segundos

SKILLS = Path(__file__).resolve().parents[4] / "plugins/escala-diseno-video/skills"
HEYGEN = SKILLS / "media-use/audio/scripts/lib/heygen.mjs"
REF_BOARD = SKILLS / "huashu-design/scripts/ref_board.py"
REVISION = SKILLS / "huashu-design/scripts/cloud/ai-review-video.py"
try:
    import PIL
    PILLOW_13 = int(PIL.__version__.split(".")[0]) >= 13
except ImportError:
    PILLOW_13 = False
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
                  " https://example.com/a.png", "\\\\servidor\\carpeta\\a.png", "//servidor/carpeta/a.png", "\\/servidor/a.png", "\\\\?\\UNC\\servidor\\a.png",
                  "\\??\\UNC\\servidor\\c\\a.png", "/??/UNC/servidor/c/a.png", "\\\\.\\pipe\\a.png", " \\\\servidor\\a.png",
                  "\\.\\??\\UNC\\servidor\\c\\a.png", "\\a\\..\\??\\UNC\\servidor\\c\\a.png", "/./??/UNC/servidor/a.png", "\\GLOBAL??\\UNC\\servidor\\a.png"):
            with self.subTest(u), mock.patch.object(Path, "resolve", side_effect=AssertionError("miró el disco o la red")):
                with self.assertRaisesRegex(ValueError, "no abre direcciones web"):
                    self.m.imagen_local(u)
                with self.assertRaisesRegex(ValueError, "no abre direcciones web"):
                    self.m.sin_red(u)

    def test_ninguna_combinacion_llega_a_una_ruta_de_red(self):
        """Miles de rutas armadas con los trozos que usan estos trucos. Lo que el filtro deja pasar se resuelve como lo hace Windows (en GitHub,
        con la función real de Windows; no toca la red) y tiene que quedar en una unidad con letra o en la carpeta actual."""
        resolver = os.path.abspath if os.name == "nt" else ntpath.normpath
        trozos = ("\\", "/", ".", "..", "?", "??", "UNC", "GLOBAL", "s", " ", "C:")
        pasaron = 0
        for largo in range(1, 6):
            for partes in itertools.product(trozos, repeat=largo):
                ruta = "".join(partes) + "\\a.png"
                try:
                    p = self.m.sin_red(ruta)
                except ValueError:
                    continue
                pasaron += 1
                for forma in (str(PureWindowsPath(str(p))), resolver(str(PureWindowsPath(str(p)))), resolver(str(p))):
                    if forma.replace("\\", "/").startswith("//") or "?" in forma or not re.fullmatch("([A-Za-z]:)?", ntpath.splitdrive(forma)[0]):
                        self.fail("%r llegó como %r" % (ruta, forma))
        self.assertGreater(pasaron, 1000)   # que no pase todo por rechazar todo

    def test_las_rutas_normales_pasan(self):
        for u in ("refs/a.png", "./a.png", "../a b/año.png", "C:\\Users\\Ana Muñoz\\a.png", "D:/fotos/a.png", "/Users/ana/Captura 2026-12-24 a las 10.30.png", "a@2x.png", "ñ/diseño.jpg"):
            with self.subTest(u):
                self.assertEqual(self.m.sin_red(u), Path(u))

    def test_recorta_antes_de_agrandar(self):
        for (ancho, alto), esperado in (((1, 65000), (2, 1100)), ((800, 500), (500, 450)), ((300, 2000), (459, 1100)), ((65000, 1), (1, 1)), ((720, 1100), (1100, 1100))):
            with self.subTest((ancho, alto)):
                self.assertEqual(self.m.celda(ancho, alto), esperado)

    def test_ningun_texto_manda_a_capturar_un_sitio(self):
        carpeta = SKILLS / "huashu-design"
        for p in [*carpeta.glob("*.md"), *carpeta.glob("*.json"), *(carpeta / "references").rglob("*.md")]:
            texto = p.read_text(encoding="utf-8")
            with self.subTest(p.name):
                self.assertNotRegex(texto, r"(playwright screenshot|ref_board\.py)[^\n]{0,80}(https?://|<[^>\n]*(网址|URL|url))")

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
        self.assertEqual(usa, {"argparse", "ntpath", "os", "re", "sys", "pathlib", "collections", "PIL"})

    def con_pillow_de_mentira(self, version="13.0.0"):
        """Todo main() sin Pillow: así el «no pisa nada» se controla también en GitHub, que no lo instala."""
        class Imagen:
            def save(self, f, formato, quality):
                f.write(b"nueva")
        pil = types.ModuleType("PIL")
        pil.__version__ = version
        for cambio in (mock.patch.dict(sys.modules, {"PIL": pil}), mock.patch.object(self.m, "abrir", lambda ruta: Imagen()),
                       mock.patch.object(self.m, "mostly_blank", lambda ruta: False), mock.patch.object(self.m, "board", lambda shots: Imagen())):
            cambio.start()
            self.addCleanup(cambio.stop)

    def test_nunca_pisa_un_archivo(self):
        self.con_pillow_de_mentira()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for previos in (["board.jpg"], ["board-1.jpg"], ["Board-1.jpg"], ["board-2.jpg", "board-v2-1.jpg"]):
                with self.subTest(previos):
                    c = Path(tempfile.mkdtemp(dir=str(d)))
                    for n in previos + ["una.png", "otra.png"]:
                        (c / n).write_bytes(b"de la persona")
                    codigo, salida = self.correr(c / "una.png", c / previos[0], "--out", c / "board.jpg")
                    self.assertEqual(codigo, 0, salida)
                    self.assertEqual({n: (c / n).read_bytes() for n in previos + ["una.png", "otra.png"]}, dict.fromkeys(previos + ["una.png", "otra.png"], b"de la persona"))
                    self.assertEqual(sum(p.read_bytes() == b"nueva" for p in c.iterdir()), 3)   # dos sueltas y el tablero

    def test_si_el_archivo_aparece_justo_antes_tampoco_lo_pisa(self):
        self.con_pillow_de_mentira()
        with tempfile.TemporaryDirectory() as d:
            foto, tablero = Path(d) / "una.png", Path(d) / "board.jpg"
            foto.write_bytes(b"x")
            tablero.write_bytes(b"de la persona")
            with mock.patch.object(self.m, "nombres_libres", lambda out, n: (tablero, [Path(d) / "board-1.jpg"])):
                self.assertEqual(self.correr(foto, "--out", tablero)[0], 2)
            self.assertEqual(tablero.read_bytes(), b"de la persona")

    def test_la_salida_tampoco_va_a_la_red_ni_revienta(self):
        self.con_pillow_de_mentira()
        with tempfile.TemporaryDirectory() as d:
            foto = Path(d) / "una.png"
            foto.write_bytes(b"x")
            for out in ("\\\\192.168.1.5\\x\\b.jpg", "//192.168.1.5/x/b.jpg", "\\??\\UNC\\s\\b.jpg", "\\.\\??\\UNC\\s\\b.jpg", "https://example.com/b.jpg"):
                with self.subTest(out), mock.patch.object(Path, "mkdir", side_effect=AssertionError("tocó el disco o la red")):
                    codigo, salida = self.correr(foto, "--out", out)
                    self.assertEqual(codigo, 2)
                    self.assertIn("--out", salida)
            for out in (Path(d) / ("a" * 5000 + ".jpg"), Path(d) / "tablero.png", foto / "b.jpg"):
                with self.subTest(str(out)[-20:]):
                    self.assertNotEqual(self.correr(foto, "--out", out)[0], 0)
            self.assertEqual(self.correr(*[foto] * 41, "--out", Path(d) / "b.jpg")[0], 2)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["una.png"])

    def test_no_usa_un_pillow_con_la_falla_de_jpeg(self):
        self.con_pillow_de_mentira("12.3.0")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "una.jpg").write_bytes(b"x")
            with mock.patch.object(self.m, "abrir", side_effect=AssertionError("abrió la imagen")):
                codigo, salida = self.correr(Path(d) / "una.jpg", "--out", Path(d) / "b.jpg")
            self.assertEqual(codigo, 2)
            self.assertIn("Falta Pillow 13", salida)

    def test_una_direccion_no_llega_a_la_red_interna(self):
        self.con_pillow_de_mentira()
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
            self.assertEqual(self.correr("http://127.0.0.1:%d/a.png" % s.server_port, "--out", Path(d) / "b.jpg")[0], 1)
            self.assertEqual(list(Path(d).iterdir()), [])
        self.assertEqual(golpes, [])

    @unittest.skipUnless(PILLOW_13, "hace falta Pillow 13 (en GitHub no está: lo que no depende de él se prueba arriba)")
    def test_arma_el_tablero_de_verdad(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for n, tam in (("a.jpg", (800, 500)), ("b.png", (300, 2000)), ("c.webp", (900, 900)), ("tira.png", (1, 65000))):
                im = Image.new("RGB", tam, "white")
                im.paste("red", (0, 0, max(1, tam[0] // 2), max(1, tam[1] // 2)))
                im.save(d / n)
            (d / "trampa.png").write_text("<script>location='http://127.0.0.1'</script>", encoding="utf-8")
            Image.new("RGB", (400, 400), "black").save(d / "negra.png")
            antes = {p.name: p.read_bytes() for p in d.iterdir()}
            codigo, salida = self.correr(*[d / n for n in ("a.jpg", "b.png", "c.webp", "tira.png", "trampa.png", "negra.png")], "https://example.com/x.png", "--out", d / "t.jpg")
            self.assertEqual(codigo, 0, salida)
            self.assertEqual({n: (d / n).read_bytes() for n in antes}, antes)
            with Image.open(d / "t.jpg") as hoja:
                self.assertEqual(hoja.size, (1500, 20 + (1100 + 56) * 2))
            with mock.patch.object(self.m, "MAX_PIXELES", 1000):
                self.assertEqual(self.correr(d / "a.jpg", "--out", d / "otro.jpg")[0], 1)
            for texto in ("no abre direcciones web", "no se pudo leer o guardar (UnidentifiedImageError)", "casi un solo color"):
                self.assertIn(texto, salida)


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
