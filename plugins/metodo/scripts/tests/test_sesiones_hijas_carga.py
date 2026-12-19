"""sesiones_hijas.cargar (C326): guarda solo los campos usados y relee solo lo que cambió.

    python3 -m unittest discover -s plugins/metodo/scripts/tests -v
Todo con sesiones FALSAS en carpetas temporales; nunca toca las sesiones reales ni su caché.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))
import sesiones_hijas as sh  # noqa: E402

PESADO = {"remoteMcpServersConfig": {"x": "y" * 50000}, "promptAppendSnapshot": "z" * 1000, "enabledMcpTools": ["a"] * 100}


class Carga(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(os.path.realpath(self.tmp.name))
        self.raiz, self.cache = t / "ses", str(t / "cache" / "s.json")
        (self.raiz / "a" / "b").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def sesion(self, n, **extra):
        d = {"sessionId": f"local_{n}", "cliSessionId": f"cli{n}", "title": f"t{n}", "isArchived": False, "prs": [{"state": "OPEN"}],
             "spawnedFrom": {"sessionId": "local_madre"}, "lastActivityAt": 5, "worktreePath": "/w", **PESADO, **extra}
        f = self.raiz / "a" / "b" / f"local_{n}.json"
        f.write_text(json.dumps(d), encoding="utf-8")
        return f

    def test_guarda_solo_los_campos_usados(self):
        self.sesion(1)
        (s,) = sh.cargar(str(self.raiz), cache=False)
        self.assertEqual(set(s), {"sessionId", "cliSessionId", "title", "isArchived", "prs", "spawnedFrom", "lastActivityAt", "worktreePath"})
        self.assertNotIn("remoteMcpServersConfig", s)
        self.assertEqual(sh.padre_de(s), "local_madre")
        self.assertEqual(s["prs"][0]["state"], "OPEN")

    def test_campos_que_leen_los_programas_estan_en_la_lista(self):
        # si un programa del paquete empieza a leer otro campo de la sesión, esta lista lo recuerda
        for c in ("sessionId", "cliSessionId", "title", "cwd", "originCwd", "worktreePath", "spawnedFrom", "isArchived", "lineageDetached",
                  "lastActivityAt", "prs", "sideSessionReportOwed", "queuedSideSessionNotes", "steeredByRemoteClient",
                  "postTurnSummary", "postTurnSummaryFor", "lastAssistantUuid"):
            self.assertIn(c, sh.CAMPOS)

    def test_sin_id_o_con_json_roto_se_ignora(self):
        self.sesion(1)
        (self.raiz / "a" / "b" / "local_roto.json").write_text("{no es json", encoding="utf-8")
        (self.raiz / "a" / "b" / "local_sinid.json").write_text(json.dumps({"title": "x"}), encoding="utf-8")
        self.assertEqual([s["sessionId"] for s in sh.cargar(str(self.raiz), cache=self.cache)], ["local_1"])

    def test_la_segunda_vez_no_relee_los_archivos(self):
        for n in (1, 2, 3):
            self.sesion(n)
        self.assertEqual(len(sh.cargar(str(self.raiz), cache=self.cache)), 3)
        real = json.load

        def solo_cache(fh, *a, **k):  # la caché propia sí se lee con json.load; un archivo de sesión, no
            if str(fh.name) == self.cache:
                return real(fh, *a, **k)
            raise AssertionError("releyó " + str(fh.name))
        with mock.patch.object(sh.json, "load", side_effect=solo_cache):
            self.assertEqual(len(sh.cargar(str(self.raiz), cache=self.cache)), 3)

    def test_solo_relee_el_que_cambio_y_olvida_el_que_se_fue(self):
        f1, f2 = self.sesion(1), self.sesion(2)
        sh.cargar(str(self.raiz), cache=self.cache)
        self.sesion(1, title="nuevo")  # distinto contenido (y tamaño) → se relee
        f2.unlink()
        r = sh.cargar(str(self.raiz), cache=self.cache)
        self.assertEqual([(s["sessionId"], s["title"]) for s in r], [("local_1", "nuevo")])
        self.assertNotIn(str(f2), json.load(open(self.cache))["a"])
        self.assertTrue(f1.exists())

    def test_cache_rota_o_de_otra_version_se_rehace(self):
        self.sesion(1)
        os.makedirs(os.path.dirname(self.cache))
        for basura in ("{roto", json.dumps({"v": 0, "a": {"x": 1}}), json.dumps([1, 2])):
            Path(self.cache).write_text(basura, encoding="utf-8")
            self.assertEqual(len(sh.cargar(str(self.raiz), cache=self.cache)), 1)

    def test_sin_carpeta_de_sesiones_devuelve_lista_vacia(self):
        with mock.patch.object(sh, "carpeta_sesiones", return_value=None):
            self.assertEqual(sh.cargar(), [])

    def test_con_carpeta_a_mano_no_toca_la_cache_real(self):
        self.sesion(1)
        with tempfile.TemporaryDirectory() as cfg, mock.patch.dict(os.environ, {"CLAUDE_SESIONES_DIR": str(self.raiz), "CLAUDE_CONFIG_DIR": cfg}):
            self.assertEqual(len(sh.cargar()), 1)
            self.assertFalse(os.path.exists(os.path.join(cfg, "metodo")))

    def test_la_memoria_no_crece_con_el_peso_de_los_archivos(self):
        import tracemalloc
        for n in range(30):
            self.sesion(n)  # cada uno pesa ~50 KB, casi todo en el campo pesado
        tracemalloc.start()
        r = sh.cargar(str(self.raiz), cache=False)
        _, pico = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertEqual(len(r), 30)
        self.assertLess(pico, 400_000)  # entero serían 30 × ~60 KB = 1,8 MB solo en el campo pesado


if __name__ == "__main__":
    unittest.main()
