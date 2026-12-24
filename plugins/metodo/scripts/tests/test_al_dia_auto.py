"""La puesta al día automática nunca deja de actualizar en silencio (al-dia-auto.sh).

Corre el lanzador REAL con un al-dia.sh falso al lado, en una carpeta de configuración temporal. Sin red.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


@unittest.skipIf(os.name == "nt", "en Windows el lanzador solo corre ajustes-windows.py")
@unittest.skipUnless(os.path.exists("/usr/bin/python3"), "el lanzador usa /usr/bin/python3")
class NuncaCalla(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        (self.d / "s").mkdir()
        (self.d / "bin").mkdir()
        self.lanzador = self.d / "s" / "al-dia-auto.sh"
        texto = (SCRIPTS / "al-dia-auto.sh").read_text(encoding="utf-8")
        self.assertIn("time.monotonic() + 1800", texto)
        self.texto = texto.replace("time.sleep(5)", "time.sleep(0.1)").replace("time.sleep(10)", "time.sleep(0.2)")
        self.lanzador.write_text(self.texto, encoding="utf-8")
        self.xcode(0)
        self.m = self.d / "cfg" / "metodo"

    def xcode(self, codigo):
        x = self.d / "bin" / "xcode-select"
        x.write_text("#!/bin/sh\nexit %d\n" % codigo)
        x.chmod(0o755)

    def falso(self, cuerpo):
        (self.d / "s" / "al-dia.sh").write_text('R="$CLAUDE_CONFIG_DIR/metodo/al-dia.resultado"\n' + cuerpo + "\n", encoding="utf-8")

    def abrir(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.d / "cfg"), METODO_SO_PRUEBA="Darwin",
                   PATH="%s:%s" % (self.d / "bin", os.environ["PATH"]))
        r = subprocess.run(["/bin/bash", str(self.lanzador)], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def corrida(self):
        """Abre, espera a que termine el segundo plano y devuelve lo que dice la apertura siguiente."""
        for f in ("al-dia.ultimo", "al-dia.visto"):
            if (self.m / f).exists():
                (self.m / f).unlink()
        self.abrir()
        fin = time.time() + 40
        while (self.m / "al-dia.corriendo").exists() and time.time() < fin:
            time.sleep(0.05)
        self.assertFalse((self.m / "al-dia.corriendo").exists(), "el candado quedó tomado")
        return self.abrir()

    def test_falla_sin_dejar_resultado_se_dice_con_su_motivo(self):
        self.falso('echo "✗ No encuentro Claude Code en esta Mac."; exit 1')
        self.assertIn("No encuentro Claude Code en esta Mac.", self.corrida())

    def test_tapa_un_ok_viejo(self):
        self.m.mkdir(parents=True)
        (self.m / "al-dia.resultado").write_text("ok 2026-01-01\n")
        self.falso("exit 3")
        self.assertIn("se cortó antes de terminar ✗", self.corrida())

    def test_bien_no_dice_nada(self):
        self.falso('echo "ok 2026-12-23" > "$R"')
        self.assertEqual(self.corrida(), "")

    def test_su_propio_falta_no_se_pisa(self):
        self.falso('echo "Falta: figma ✗" > "$R"; exit 1')
        self.assertIn("Falta: figma ✗", self.corrida())

    def test_sin_internet_calla_cuatro_veces_y_a_la_quinta_avisa(self):
        self.falso("exit 0")
        self.assertEqual([self.corrida() for _ in range(4)], [""] * 4)
        self.assertIn("hace 5 intentos", self.corrida())

    def test_una_buena_reinicia_la_cuenta(self):
        self.falso("exit 0")
        for _ in range(4):
            self.corrida()
        self.falso('echo "ok hoy" > "$R"')
        self.corrida()
        self.falso("exit 0")
        self.assertEqual(self.corrida(), "")

    def test_tope_de_tiempo_queda_dicho(self):
        self.lanzador.write_text(self.texto.replace("time.monotonic() + 1800", "time.monotonic() + 0.3"), encoding="utf-8")
        self.falso("sleep 30")
        self.abrir()
        fin = time.time() + 20
        while not (self.m / "al-dia.resultado").exists() and time.time() < fin:
            time.sleep(0.05)
        self.assertIn("no terminó en 30 minutos ✗", self.abrir())

    def test_sin_herramientas_de_apple_avisa_una_vez_por_semana(self):
        self.xcode(2)
        self.falso("exit 0")
        self.assertIn("faltan las herramientas de Apple ✗", self.abrir())
        self.assertEqual(self.abrir(), "")

    def candado(self, pid, minutos):
        c = self.m / "al-dia.corriendo"
        c.mkdir(parents=True)
        (c / "pid").write_text(str(pid))
        viejo = time.time() - minutos * 60
        os.utime(c, (viejo, viejo))
        return c

    def test_candado_viejo_con_el_numero_de_otro_programa_se_libera(self):
        self.falso('echo "ok hoy" > "$R"')
        otro = subprocess.Popen(["sleep", "60"])
        self.addCleanup(otro.wait)
        self.addCleanup(otro.kill)
        self.candado(otro.pid, 120)
        self.corrida()
        self.assertTrue((self.m / "al-dia.resultado").exists(), "no corrió: el candado quedó tomado")

    def test_candado_viejo_de_una_corrida_viva_con_ruta_larga_se_respeta(self):
        self.falso('echo "ok hoy" > "$R"')
        larga = self.d / ("carpeta-de-nombre-largo-" * 6)
        larga.mkdir()
        (larga / "al-dia.sh").write_text("sleep 60; :\n")
        viva = subprocess.Popen(["/bin/bash", str(larga / "al-dia.sh")], start_new_session=True)
        self.addCleanup(viva.wait)
        self.addCleanup(os.killpg, viva.pid, 9)
        c = self.candado(viva.pid, 120)
        self.abrir()
        time.sleep(0.5)
        self.assertTrue(c.exists())
        self.assertFalse((self.m / "al-dia.resultado").exists())

    def test_candado_reciente_de_un_proceso_vivo_se_respeta(self):
        self.falso('echo "ok hoy" > "$R"')
        c = self.candado(os.getpid(), 5)
        self.abrir()
        time.sleep(0.5)
        self.assertTrue(c.exists())
        self.assertFalse((self.m / "al-dia.resultado").exists())

    def test_si_no_puede_abrir_su_registro_lo_dice_y_suelta_el_candado(self):
        self.falso("exit 0")
        self.m.mkdir(parents=True)
        os.symlink(self.d / "otro", self.m / "al-dia.log")
        self.assertIn("no pudo empezar ✗", self.corrida())

    def test_un_enlace_plantado_no_pisa_otro_archivo(self):
        self.m.mkdir(parents=True)
        ajeno = self.d / "ajeno"
        ajeno.write_text("mío")
        for f in ("al-dia.resultado", "al-dia.sin-confirmar"):
            os.symlink(ajeno, self.m / f)
        self.falso("exit 0")
        self.corrida()
        self.assertEqual(ajeno.read_text(), "mío")


if __name__ == "__main__":
    unittest.main()
