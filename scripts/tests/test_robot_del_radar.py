"""El PR del robot del radar tiene que poder unirse: sus controles se piden con workflow_dispatch, que para GitHub no cuenta."""
import re
import subprocess
import unittest
from pathlib import Path

FLUJOS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


class Robot(unittest.TestCase):
    def test_cada_control_anota_su_resultado_real_solo_en_la_rama_del_robot(self):
        for nombre in ("controles", "zona-sensible"):
            with self.subTest(nombre):
                texto = (FLUJOS / (nombre + ".yml")).read_text(encoding="utf-8")
                antes, job = texto.split("\n  anotar-resultado:\n")
                self.assertNotRegex(antes, r"(?m)^\s*statuses:")                       # el permiso existe solo en este job
                self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/radar/auto'", job)
                self.assertIn("needs: [%s]" % nombre, job)
                self.assertIn("needs.%s.result" % nombre, job)
                self.assertIn("-f context=%s " % nombre, job)
                self.assertNotIn("actions/checkout", job)                              # con permiso de escribir no se trae código

    def test_solo_success_da_verde(self):
        for nombre in ("controles", "zona-sensible"):
            texto = (FLUJOS / (nombre + ".yml")).read_text(encoding="utf-8")
            linea = re.search(r"^\s*(estado=failure;.*)$", texto, re.M).group(1)
            for r, e in (("success", "success"), ("failure", "failure"), ("cancelled", "failure"), ("skipped", "failure"), ("", "failure")):
                p = subprocess.run(["bash", "-e", "-c", linea + '\necho "$estado"'], capture_output=True, text=True, env={"RESULTADO": r, "PATH": "/usr/bin:/bin"})
                self.assertEqual((p.returncode, p.stdout.strip()), (0, e), (nombre, r))

    def test_no_anota_un_commit_distinto_del_que_reviso(self):
        self.assertIn('[ "$head" = "$GITHUB_SHA" ] ||', (FLUJOS / "zona-sensible.yml").read_text(encoding="utf-8"))

    def test_la_rama_es_la_que_usa_el_robot(self):
        self.assertIn('rama="radar/auto"', (FLUJOS / "radar.yml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
