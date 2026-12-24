"""C339: la carpeta con repositorio propio que vive adentro de otro repositorio NO se ignora.

Git trata lo ignorado como descartable: si una rama vieja guardó esa carpeta, pasar por esa rama la vacía sin avisar (también
lo que no se había guardado). Sin ignorar, git se niega solo. Repositorios temporales chicos, con git real."""
import contextlib
from datetime import date, timedelta
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import cierre_repo as CR  # noqa: E402
import delegar as D  # noqa: E402
import estructura as E  # noqa: E402
import estructura_consejo as C  # noqa: E402
import estructura_orden as O  # noqa: E402

MIO = "trabajo SIN GUARDAR\n"


def _git(cwd, *a, falla=False):
    r = subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    if not falla and r.returncode:
        raise AssertionError(f"git {a}: {r.stderr}")
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.td = Path(self._td.name).resolve()
        self.raiz = self.td / "proyectos"
        vacio = self.td / "gitconfig"
        vacio.write_text("", encoding="utf-8")
        nuevas = {"GIT_CONFIG_GLOBAL": str(vacio), "GIT_CONFIG_NOSYSTEM": "1", "CLAUDE_PLUGIN_DATA": str(self.td / "estado"),
                  "CLAUDE_CONFIG_DIR": str(self.td / "config"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                  "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        previas = {k: os.environ.get(k) for k in nuevas}
        os.environ.update(nuevas)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in previas.items()])

    def armar(self, gitignore, con_historia=True, hija="crm"):
        """`area` guardó `crm/` en su historia (queda en la rama «vieja»), después la soltó y `crm/` tiene su repositorio."""
        a, h = self.raiz / "area", self.raiz / "area" / hija
        h.mkdir(parents=True)
        _git(a, "init", "-q", "-b", "main")
        (a / "CLAUDE.md").write_text("# Area\nEquipo: sin PM (prueba)\n", encoding="utf-8")
        (h / "CLAUDE.md").write_text("# Crm\n", encoding="utf-8")
        (h / "codigo.txt").write_text("v1\n", encoding="utf-8")
        _git(a, "add", "--", "CLAUDE.md", *([hija] if con_historia else []))
        _git(a, "commit", "-q", "-m", "base")
        _git(a, "branch", "vieja")
        _git(h, "init", "-q", "-b", "main")
        _git(h, "add", "--", "CLAUDE.md", "codigo.txt")
        _git(h, "commit", "-q", "-m", "crm")
        if con_historia:
            _git(a, "rm", "-r", "-q", "--cached", hija)
        (a / ".gitignore").write_text(gitignore, encoding="utf-8")
        _git(a, "add", "--", ".gitignore")
        _git(a, "commit", "-q", "-m", "suelta crm")
        (h / "codigo.txt").write_text(MIO, encoding="utf-8")
        (h / "nuevo.txt").write_text(MIO, encoding="utf-8")
        return a

    def r8(self, a, nivel="area"):
        return [(t, m) for t, r, m in E.revisar_caja(a, nivel) if r == "R8"]

    def intacta(self, a, hija="crm"):
        return all((a / hija / f).is_file() and (a / hija / f).read_text(encoding="utf-8") == MIO for f in ("codigo.txt", "nuevo.txt"))


class TestElDano(Base):
    """El hecho en que se apoya la regla. Si git cambiara, esto avisa."""

    def test_ignorada_se_vacia_al_pasar_por_la_rama_vieja_y_sin_ignorar_no(self):
        a = self.armar("/crm/\n")
        _git(a, "checkout", "-q", "vieja")
        _git(a, "checkout", "-q", "main")
        self.assertFalse((a / "crm" / "codigo.txt").exists(), "git ya no pisa lo ignorado: revisar la regla")

    def test_sin_ignorar_git_se_niega(self):
        a = self.armar(".env\n")
        self.assertNotEqual(_git(a, "checkout", "-q", "vieja", falla=True).returncode, 0)
        self.assertTrue(self.intacta(a))


class TestLoQueCreaElPrograma(Base):
    def test_el_gitignore_nuevo_protege_a_las_carpetas_de_adentro(self):
        """Recorrido completo: el .gitignore que escribe el programa, un dueño que cambia de rama y otra sesión en su copia."""
        hija = "crm"
        for nivel in ("empresa", "area"):
            with self.subTest(nivel):
                plan = {rel: cont for rel, cont, _ in E.plan_seguro(self.td / "no-existe", nivel)}
                self.raiz = self.td / f"raiz-{nivel}"
                a = self.armar(plan[".gitignore"])
                _git(a, "worktree", "add", "-q", str(self.td / f"copia-{nivel}"), "vieja")   # otra sesión sigue la rama vieja
                w = self.td / f"copia-{nivel}"
                (w / hija / "nuevo.txt").write_text("de la otra sesión\n", encoding="utf-8")
                _git(w, "add", "--", f"{hija}/nuevo.txt")
                _git(w, "commit", "-q", "-m", "sigue")
                for orden in (("checkout", "-q", "--detach", "vieja"), ("merge", "--no-edit", "vieja"), ("rebase", "vieja"), ("revert", "--no-edit", "HEAD")):
                    _git(a, *orden, falla=True)
                    _git(a, orden[0], "--abort", falla=True)
                    _git(a, "checkout", "-q", "main", falla=True)
                    self.assertTrue(self.intacta(a), f"{orden[0]} pisó la carpeta de adentro")

    def test_un_gitignore_con_fin_de_linea_de_windows_no_acusa_a_la_carpeta_segura(self):
        """Con CRLF, git lee una línea vacía como un patrón vacío que coincide con «crm/»: el control la daba por escondida."""
        a = self.raiz / "crlf"
        for c in ("", "crm", "otra"):
            (a / c).mkdir(parents=True, exist_ok=True)
            _git(a / c, "init", "-q", "-b", "main")
        (a / ".gitignore").write_bytes(b".env\r\n/otra/\r\n\r\n# nota\r\n")
        self.assertEqual(E._escondidas(a, ["crm", "otra"]), {"otra": ".gitignore"})
        import unicodedata
        (a / unicodedata.normalize("NFD", "diseño")).mkdir()
        with open(a / ".gitignore", "a", encoding="utf-8") as fh:
            fh.write(unicodedata.normalize("NFC", "/diseño/\n"))   # como se tipea
        if sys.platform == "darwin":   # solo Mac guarda la «ñ» en dos piezas y git la muestra en una
            self.assertIn(unicodedata.normalize("NFD", "diseño"), E._escondidas(a, [unicodedata.normalize("NFD", "diseño")]))
        self.assertIsNone(E.crear_nuevo(a, "nuevo.txt", "a\n\nb\n"))
        self.assertEqual((a / "nuevo.txt").read_bytes(), b"a\n\nb\n")   # lo que crea el programa, igual en todas las computadoras

    def test_completar_y_arreglar_no_ignoran_la_carpeta_de_adentro(self):
        for comando in ("completar", "arreglar"):
            with self.subTest(comando):
                a = self.raiz / comando
                (a / "crm").mkdir(parents=True)
                for c in (a, a / "crm"):
                    _git(c, "init", "-q", "-b", "main")
                (a / "crm" / "CLAUDE.md").write_text("# Crm\n", encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    if comando == "completar":
                        E.comando_completar(str(a), "empresa")
                    else:
                        E.comando_arreglar(str(a), raiz_arg=str(self.raiz), aplicar=True)
                self.assertTrue((a / ".gitignore").is_file())
                self.assertEqual(_git(a, "check-ignore", "-q", "crm/", falla=True).returncode, 1)
                self.assertEqual(self.r8(a, "empresa"), [])


class TestR8(Base):
    def test_la_configuracion_segura_no_da_nada(self):
        for historia in (True, False):
            with self.subTest(historia=historia):
                self.raiz = self.td / f"r{historia}"
                self.assertEqual(self.r8(self.armar(".env\n", historia)), [])

    def test_vuelta_a_mostrar_con_negacion_tambien_es_segura(self):
        self.assertEqual(self.r8(self.armar("/*/\n!/.claude/\n!/crm/\n")), [])

    def test_ignorada_con_historia_avisa_sin_rojo_y_no_toca_nada(self):
        for i, patron in enumerate(("/crm/\n", "/*/\n!/.claude/\n", "crm\n", "/crm/*\n", "crm/**\n")):
            with self.subTest(patron):
                self.raiz = self.td / f"p{i}"
                a = self.armar(patron)
                h = self.r8(a)
                self.assertEqual([t for t, _ in h], ["aviso"])
                self.assertIn("crm", h[0][1])
                self.assertIn("vacía", h[0][1])
                self.assertIn(".gitignore", h[0][1])
                self.assertTrue(self.intacta(a))
                self.assertEqual((a / ".gitignore").read_text(encoding="utf-8"), patron)
                c = C.consejo("R8", h[0][1], {})
                self.assertEqual(c["accion"], "sesion")
                self.assertGreater(c["rinde"], 85)   # primero que cualquier otro consejo: se pierde trabajo
                self.assertIn("no cambies de rama", c["conviene"].lower())
                self.assertIn("todas las ramas", c["conviene"])

    def test_dice_de_donde_sale_la_regla_que_la_esconde(self):
        a = self.armar(".env\n")
        (a / ".git" / "info").mkdir(exist_ok=True)
        (a / ".git" / "info" / "exclude").write_text("/crm/\n", encoding="utf-8")
        self.assertIn("info/exclude", self.r8(a)[0][1])

    def test_ignorada_sin_historia_se_dice_bajito(self):
        a = self.armar("/crm/\n", con_historia=False)
        h = self.r8(a)
        self.assertEqual([t for t, _ in h], ["aviso"])
        self.assertEqual(C.consejo("R8", h[0][1], {})["accion"], "nada")   # hoy no hay riesgo: al abrir sesión no molesta
        for fn, extra in ((E.comando_revisar, {"nivel_arg": "area"}), (E.comando_arreglar, {})):   # ni se pide arreglarlo
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                fn(carpeta_arg=str(a), raiz_arg=str(self.raiz), **extra)
            self.assertNotIn("no cambiar de rama", out.getvalue())

    def test_historia_que_solo_esta_en_otra_copia_o_en_github(self):
        a = self.armar("/crm/\n", con_historia=False)
        w = self.td / "copia"
        _git(a, "worktree", "add", "-q", "--detach", str(w))
        (w / "crm").mkdir()
        (w / "crm" / "x.txt").write_text("1\n", encoding="utf-8")
        _git(w, "add", "-f", "--", "crm/x.txt")
        _git(w, "commit", "-q", "-m", "suelto")
        self.assertEqual(C.consejo("R8", self.r8(a)[0][1], {})["accion"], "sesion")

    def test_si_no_se_puede_mirar_la_historia_no_dice_que_es_seguro(self):
        a = self.armar("/crm/\n", con_historia=False)
        original = E.ejecutar_git
        self.addCleanup(setattr, E, "ejecutar_git", original)
        E.ejecutar_git = lambda *x, **k: (None, "tiempo") if "rev-list" in x else original(*x, **k)
        h = self.r8(a)
        self.assertIn("no pude comprobar", h[0][1])
        self.assertNotEqual(C.consejo("R8", h[0][1], {})["accion"], "nada")

    def test_descarga_parcial_tampoco_es_segura(self):
        a = self.armar("/crm/\n")
        clon = self.td / "clon" / "area"
        _git(self.td, "clone", "-q", "--depth", "1", a.as_uri(), str(clon))
        (clon / "crm").mkdir()
        (clon / "crm" / "CLAUDE.md").write_text("# Crm\n", encoding="utf-8")
        self.assertIn("no pude comprobar", self.r8(clon)[0][1])

    def test_guardada_adentro_sigue_en_rojo(self):
        a = self.armar(".env\n")
        _git(a, "rm", "-q", "--cached", "--", ".gitignore")
        _git(a, "read-tree", "vieja")   # el repositorio de afuera vuelve a guardar los archivos de crm/
        h = self.r8(a)
        self.assertEqual([t for t, _ in h], ["error"])
        self.assertNotIn(".gitignore las ignora", h[0][1])

    def test_un_puntero_por_agregar_todo_se_marca_y_dice_como_sacarlo(self):
        a = self.armar(".env\n")
        _git(a, "add", "--", "crm")
        h = self.r8(a)
        self.assertEqual([t for t, _ in h], ["error"])
        self.assertIn("git rm --cached", h[0][1])

    def test_excepcion_escrita(self):
        a = self.armar("/crm/\n")
        (a / ".estructura-excepciones.json").write_text(
            '[{"regla": "R8", "ruta": "crm", "motivo": "no hay ramas viejas en uso", "fecha": "2026-12-22"}]', encoding="utf-8")
        self.assertEqual([t for t, _ in self.r8(a)], ["excepcion"])

    def _riesgo(self, a, nivel="area"):
        h = self.r8(a, nivel)
        return bool(h) and C.consejo("R8", h[0][1], {})["accion"] == "sesion"

    def test_la_guardo_con_otras_mayusculas(self):
        a = self.armar("/crm/\n", con_historia=False)
        blob = _git(a, "hash-object", "-w", "--", "CLAUDE.md").stdout.strip()
        _git(a, "update-index", "--add", "--cacheinfo", f"100644,{blob},CRM/codigo.txt")
        _git(a, "commit", "-q", "-m", "CRM")
        _git(a, "rm", "-q", "--cached", "--", "CRM/codigo.txt")
        _git(a, "commit", "-q", "-m", "suelta CRM")
        self.assertTrue(self._riesgo(a))

    def test_la_guardo_como_enlace(self):
        a = self.armar("/crm/\n", con_historia=False)
        blob = _git(a, "hash-object", "-w", "--", "CLAUDE.md").stdout.strip()
        _git(a, "update-index", "--add", "--cacheinfo", f"120000,{blob},crm")
        _git(a, "commit", "-q", "-m", "enlace")
        _git(a, "rm", "-q", "--cached", "--", "crm")
        _git(a, "commit", "-q", "-m", "suelta el enlace")
        self.assertTrue(self._riesgo(a))

    def test_un_puntero_viejo_no_es_riesgo(self):
        a = self.armar(".env\n", con_historia=False)
        _git(a, "add", "--", "crm")
        _git(a, "commit", "-q", "-m", "puntero")
        _git(a, "rm", "-q", "--cached", "--", "crm")
        (a / ".gitignore").write_text("/crm/\n", encoding="utf-8")
        _git(a, "commit", "-q", "-a", "-m", "suelta el puntero")
        self.assertFalse(self._riesgo(a))

    def test_historia_que_entro_y_salio_en_una_rama_ya_unida(self):
        """Sin --full-history, git simplifica y no muestra lo que una rama unida agregó y sacó."""
        a = self.armar("/crm/\n", con_historia=False)
        _git(a, "branch", "lado")
        w = self.td / "lado"
        _git(a, "worktree", "add", "-q", str(w), "lado")
        (w / "crm").mkdir()
        (w / "crm" / "x.txt").write_text("1\n", encoding="utf-8")
        _git(w, "add", "-f", "--", "crm/x.txt")
        _git(w, "commit", "-q", "-m", "entra")
        _git(w, "rm", "-q", "--", "crm/x.txt")
        _git(w, "commit", "-q", "-m", "sale")
        _git(a, "commit", "-q", "--allow-empty", "-m", "otra cosa")
        _git(a, "merge", "-q", "--no-edit", "lado")
        _git(a, "worktree", "remove", str(w))
        _git(a, "branch", "-d", "lado")
        self.assertTrue(self._riesgo(a))

    def test_un_nivel_mas_abajo_avisa_aunque_no_haya_cajas(self):
        a = self.armar("clientes/acme/\n", hija="clientes/acme")
        self.assertEqual(self.r8(a, "proyecto")[0][0], "aviso")
        self.assertIn("clientes/acme", self.r8(a, "proyecto")[0][1])
        self.assertTrue(self._riesgo(a, "proyecto"))

    def test_un_nivel_mas_abajo_seguro_o_sin_historia_no_dice_nada(self):
        for i, (ign, historia) in enumerate(((".env\n", True), ("clientes/acme/\n", False))):
            self.raiz = self.td / f"n{i}"
            self.assertEqual(self.r8(self.armar(ign, historia, hija="clientes/acme"), "proyecto"), [])

    def test_varias_escondidas_cuenta_solo_las_que_corren_riesgo(self):
        a = self.armar("/crm/\n/web/\n")
        (a / "web").mkdir()
        _git(a / "web", "init", "-q")
        h = [m for _t, m in self.r8(a)]
        self.assertIn("1 carpeta(s) con lo suyo adentro (crm)", h[0])
        self.assertIn("(web), aunque hoy sin riesgo", h[1])

    def test_nombre_con_corchetes_espacios_y_acentos(self):
        a = self.armar("/ra\\[r\\]o ñ/\n", hija="ra[r]o ñ")
        self.assertEqual(C.consejo("R8", self.r8(a)[0][1], {})["accion"], "sesion")


class TestElAvisoInsiste(unittest.TestCase):
    def test_vuelve_cada_semana_hasta_que_se_arregla_o_se_descarta(self):
        dia, memoria, vistas = date(2026, 12, 22), {}, 0
        c = C.consejo("R8", "esconde de git (.gitignore) 1 carpeta(s) con lo suyo adentro (crm), y alguna rama vieja sí la guardó", {})
        for semana in range(8):
            hoy = dia + timedelta(days=7 * semana)
            if C.toca_mostrar("R8:area", c["medida"], memoria, hoy, c["insiste"]):
                vistas += 1
                C.anotar_visto("R8:area", c["medida"], memoria, hoy)
        self.assertEqual(vistas, 8)
        self.assertFalse(C.toca_mostrar("R8:area", 1, memoria, hoy, True))
        self.assertTrue(C.toca_mostrar("R8:area", 2, memoria, hoy, True))   # se sumó otra carpeta: no espera la semana
        memoria["R8:area"]["descartado"] = hoy.isoformat()
        self.assertFalse(C.toca_mostrar("R8:area", 1, memoria, hoy + timedelta(days=30), True))


class TestLosProgramasQueCambianDeRama(Base):
    """Quien ya la tiene ignorada: ningún programa del paquete le pisa la carpeta por su cuenta."""

    def _con_github(self, a):
        o = self.td / "github.git"
        _git(self.td, "init", "-q", "--bare", "-b", "main", str(o))
        _git(a, "remote", "add", "origin", str(o))
        _git(a, "push", "-q", "-u", "origin", "main")
        _git(a, "remote", "set-head", "origin", "main")
        return o

    def test_el_avance_automatico_semanal_no_pisa(self):
        a = self.armar("/crm/\n")
        o = self._con_github(a)
        otra = self.td / "otra"
        _git(self.td, "clone", "-q", str(o), str(otra))
        (otra / "crm").mkdir()
        (otra / "crm" / "codigo.txt").write_text("de GitHub\n", encoding="utf-8")
        _git(otra, "add", "-f", "--", "crm/codigo.txt")
        _git(otra, "commit", "-q", "-m", "vuelve a guardar crm")
        _git(otra, "push", "-q", "origin", "main")
        _git(a, "fetch", "-q", "origin")
        h = next(x for x in O.todos(self.raiz) if x["tipo"] == "caja_atrasada")
        res = O.aplicar_uno(h)
        self.assertNotEqual(res["estado"], "aplicado")
        self.assertIn("crm/codigo.txt", res["motivo"])   # dice qué pisaría
        self.assertTrue(self.intacta(a))

    def test_volver_al_cerrar_no_pisa(self):
        a = self.armar("/crm/\n")
        self._con_github(a)
        _git(a, "push", "-q", "origin", "vieja")
        ok, txt = CR.volver(str(a), "vieja")
        self.assertFalse(ok, txt)
        self.assertTrue(self.intacta(a))
        self.assertEqual(_git(a, "branch", "--show-current").stdout.strip(), "main")


    def _deshacer(self, a, tipo, **extra):
        O.registrar(dict(id="x1", caja=str(a), nombre="area", tipo=tipo, grupo=1, estado="aplicado", fecha="2026-12-22T10:00:00", **extra))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = O.comando_deshacer("x1")
        return code, out.getvalue()

    def test_deshacer_no_pisa(self):
        a = self.armar("/crm/\n")
        cabeza = _git(a, "rev-parse", "HEAD").stdout.strip()
        antes = _git(a, "rev-parse", "vieja").stdout.strip()
        for tipo, extra in (("caja_atrasada", dict(commit=antes, cabeza_nueva=cabeza)), ("doc_vivo", dict(commit=cabeza))):
            with self.subTest(tipo):
                code, txt = self._deshacer(a, tipo, **extra)
                self.assertEqual(code, 1)
                self.assertIn({"caja_atrasada": "pisaría «crm/", "doc_vivo": "algo que el orden automático no escribe"}[tipo], txt)
                self.assertTrue(self.intacta(a))
                self.assertEqual(_git(a, "rev-parse", "HEAD").stdout.strip(), cabeza)

    def _pisaria_en_los_dos(self, repo, desde, hasta):
        u = importlib.util.spec_from_loader("unir", importlib.machinery.SourceFileLoader("unir", str(SCRIPTS_DIR / "unir-a-main")))
        res = [O.pisaria(repo, desde, hasta)]
        if os.name != "nt":   # unir-a-main no corre en Windows
            m = importlib.util.module_from_spec(u)
            u.loader.exec_module(m)
            res.append(m.pisaria(repo, desde, hasta))
        self.assertEqual(res, [res[0]] * len(res))   # las dos copias dicen lo mismo
        return res[0]

    def test_pisaria_no_frena_lo_que_git_reemplaza_sabiendo(self):
        """Enlace → carpeta, archivo → carpeta, carpeta → archivo y carpeta → enlace, todo guardado en git; y un puntero."""
        a = self.raiz / "caja"
        a.mkdir(parents=True)
        _git(a, "init", "-q", "-b", "main")
        (a / "base.txt").write_text("destino", encoding="utf-8")
        blob = _git(a, "hash-object", "-w", "--", "base.txt").stdout.strip()
        estados = {"enlace": f"120000,{blob},x", "archivo": f"100644,{blob},x", "carpeta": f"100644,{blob},x/a.md"}
        for nombre, info in estados.items():
            _git(a, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", "x")
            _git(a, "update-index", "--add", "--cacheinfo", info)
            _git(a, "commit", "-q", "-m", nombre)
            _git(a, "tag", nombre)
        for desde, hasta in (("enlace", "carpeta"), ("archivo", "carpeta"), ("carpeta", "archivo"), ("carpeta", "enlace")):
            with self.subTest(f"{desde} → {hasta}"):
                if desde == "enlace" and os.name == "nt":
                    continue
                _git(a, "checkout", "-q", "-f", desde)
                self.assertEqual(self._pisaria_en_los_dos(a, desde, hasta), [])
        _git(a, "checkout", "-q", "-f", "carpeta")
        (a / "x" / "suelto.txt").write_text(MIO, encoding="utf-8")
        self.assertEqual(self._pisaria_en_los_dos(a, "carpeta", "archivo"), ["x"])   # con algo sin guardar adentro, sí

    def test_pisaria_no_frena_por_un_puntero_que_agrego_otro(self):
        a = self.armar(".env\n")
        _git(a, "checkout", "-q", "-b", "con-puntero")
        _git(a, "add", "--", "crm")
        _git(a, "commit", "-q", "-m", "puntero")
        _git(a, "rm", "-q", "--cached", "--", "crm")
        _git(a, "commit", "-q", "-m", "lo saca")
        self.assertEqual(self._pisaria_en_los_dos(a, "HEAD", "con-puntero~1"), [])
        self.assertIn("crm/codigo.txt", self._pisaria_en_los_dos(a, "HEAD", "vieja"))

    def test_volver_repone_el_reanudar_si_antes_se_corto_a_mitad(self):
        a = self.raiz / "caja"
        r = a / CR.REANUDAR
        r.parent.mkdir(parents=True)
        _git(a, "init", "-q", "-b", "main")
        r.write_text("viejo\n", encoding="utf-8")
        _git(a, "add", "--", CR.REANUDAR)
        _git(a, "commit", "-q", "-m", "base")
        apartado = Path(str(r) + ".apartado")
        apartado.write_text("CIERRE NUEVO\n", encoding="utf-8")
        self.assertTrue(CR.volver(str(a), "main")[0])
        self.assertEqual(r.read_text(encoding="utf-8"), "CIERRE NUEVO\n")
        apartado.write_text("de otro corte\n", encoding="utf-8")   # y si ya hay uno escrito después, se conservan los dos
        CR.volver(str(a), "main")
        self.assertEqual(r.read_text(encoding="utf-8"), "CIERRE NUEVO\n")
        self.assertEqual(Path(str(r) + ".anterior").read_text(encoding="utf-8"), "de otro corte\n")

    def test_volver_con_el_reanudar_ignorado_sigue_andando(self):
        a = self.raiz / "caja"
        a.mkdir(parents=True)
        _git(a, "init", "-q", "-b", "main")
        r = a / CR.REANUDAR
        r.parent.mkdir(parents=True)
        r.write_text("viejo\n", encoding="utf-8")
        _git(a, "add", "-f", "--", CR.REANUDAR)
        _git(a, "commit", "-q", "-m", "base")
        self._con_github(a)
        _git(a, "checkout", "-q", "-b", "cierre/x")
        _git(a, "rm", "-q", "--cached", "--", CR.REANUDAR)
        (a / ".gitignore").write_text(".claude/prompts/\n", encoding="utf-8")
        _git(a, "add", "--", ".gitignore")
        _git(a, "commit", "-q", "-m", "cierre")
        _git(a, "push", "-q", "-u", "origin", "cierre/x")
        r.write_text("CIERRE NUEVO\n", encoding="utf-8")
        ok, txt = CR.volver(str(a))
        self.assertTrue(ok, txt)
        self.assertEqual(r.read_text(encoding="utf-8"), "CIERRE NUEVO\n")
        self.assertEqual([p.name for p in r.parent.iterdir()], ["REANUDAR.md"])


class TestDelegar(Base):
    def test_la_carpeta_con_su_repositorio_no_es_un_cambio_sin_guardar(self):
        a = self.armar(".env\n")
        self.assertIn("crm/", _git(a, "status", "--short").stdout)
        self.assertFalse(D.arbol_sucio(str(a)))   # si no, delegar empujaría a volver a ignorarla

    def test_lo_privado_de_esa_carpeta_se_ve_antes_de_mandarla_a_otra_ia(self):
        a = self.armar("nada\n")
        self.assertEqual(D.archivos_de_claves(str(a)), [])
        (a / "crm" / "servidor.pem").write_text("x\n", encoding="utf-8")
        self.assertEqual(D.archivos_de_claves(str(a)), ["crm/servidor.pem"])

    def test_tampoco_un_nivel_mas_abajo(self):
        self.assertFalse(D.arbol_sucio(str(self.armar(".env\n", hija="clientes/acme"))))

    def test_un_git_roto_no_esconde_archivos_sueltos(self):
        a = self.armar(".env\n")
        (a / "roto" / ".git").mkdir(parents=True)
        (a / "roto" / "x.txt").write_text("x\n", encoding="utf-8")
        self.assertTrue(D.arbol_sucio(str(a)))

    def test_lo_demas_sigue_contando(self):
        a = self.armar(".env\n")
        (a / "suelto.txt").write_text("x\n", encoding="utf-8")
        self.assertTrue(D.arbol_sucio(str(a)))
        (a / "suelto.txt").unlink()
        (a / "carpeta").mkdir()
        (a / "carpeta" / "x.txt").write_text("x\n", encoding="utf-8")
        self.assertTrue(D.arbol_sucio(str(a)))

    def test_un_puntero_agregado_cuenta(self):
        a = self.armar(".env\n")
        _git(a, "add", "--", "crm")
        self.assertTrue(D.arbol_sucio(str(a)))


sys.path.insert(0, str(Path(__file__).resolve().parent))
from _aparte import aparte  # noqa: E402

load_tests = aparte(__file__)   # archivo pesado: en el paquete entero corre en su propio proceso, a la par del resto

if __name__ == "__main__":
    unittest.main()
